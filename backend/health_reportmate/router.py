"""Health ReportMate HTTP API, mounted by backend/main.py at /api/hrm.

Every medical endpoint:
  * requires the existing MeiKural Sabha session cookie (no second login) and a *citizen* account,
  * filters every query by the signed-in user's id (no record can be reached by guessing an id: 404),
  * never returns or logs another person's data; officials and administrators have no access path,
  * sends nothing to external services (AI, online translation, online voice) without the citizen's consent.
Unsafe methods are already protected against CSRF by main.py (custom X-SP-Request header + SameSite=Strict cookie).
"""
import base64
import hashlib
import hmac
import io
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, Response as RawResponse
from pydantic import BaseModel, Field

import db
from security import hash_password, limiter, token_digest, verify_password

from . import config, crypto, i18n, store
from .nlp.analyzer import analyze
from .nlp.labs import TEST_BY_KEY
from .nlp.privacy import redact
from .services import chatbot, llm, notify, reminders, superplane
from .services import translate as translate_svc
from .services.translate import LANGUAGES, to_english, translate_many

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
UNLOCK_COOKIE = "sp_hrm_unlock"
SPECIALTIES = ["General physician", "Diabetologist", "Cardiologist", "Endocrinologist", "Gastroenterologist", "Nephrologist",
               "Chest physician", "Gynaecologist", "Orthopaedic doctor", "Neurologist", "Urologist", "Oncologist",
               "ENT specialist", "Dermatologist", "Paediatrician", "Ophthalmologist", "Psychiatrist", "Dentist"]
RELATIONS = ["Mother", "Father", "Wife", "Husband", "Son", "Daughter", "Grandmother", "Grandfather", "Sister", "Brother",
             "Other", "Family"]
DISCLAIMER = ("Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. "
              "Please confirm everything with your doctor. In an emergency call 108 or 112.")


def ist_now():
    return reminders.now_ist()


def ist_today():
    return ist_now().date()


def create_router(get_db, current_user, client_ip):
    """Build the router with the host application's database and session dependencies (avoids circular imports)."""
    r = APIRouter(prefix="/api/hrm", tags=["Health ReportMate"])
    _due_tick = {"at": 0.0}

    # ------------------------------------------------------------------ access control
    def ready():
        err = store.ensure_ready()
        if err:
            raise HTTPException(503, err)

    def citizen(request: Request, user=Depends(current_user), con=Depends(get_db)):
        """The signed-in MeiKural Sabha citizen. Officials and administrators are refused on purpose."""
        if user["role"] != "citizen":
            raise HTTPException(403, "Health ReportMate holds personal medical records and is available only to citizen accounts. "
                                     "Panchayat officials and administrators have no access to anyone's medical reports.")
        ready()
        return user

    def unlocked_ok(request: Request, user, prof) -> bool:
        if not prof.get("pin_hash"):
            return True
        raw = request.cookies.get(UNLOCK_COOKIE, "")
        try:
            exp_s, sig = raw.split(".", 1)
            exp = int(exp_s)
        except ValueError:
            return False
        if exp < time.time():
            return False
        good = _unlock_sig(request, user["id"], exp)
        return hmac.compare_digest(sig, good)

    def ctx(request: Request, user=Depends(citizen), con=Depends(get_db)):
        """Citizen + health profile + an unlocked Health PIN (when the citizen has set one)."""
        prof = store.profile(con, user)
        if not unlocked_ok(request, user, prof):
            raise HTTPException(423, "Health ReportMate is locked. Enter your Health PIN to open it.")
        return {"user": user, "prof": prof, "con": con, "ip": client_ip(request)}

    def ai_allowed(c) -> bool:
        """External processing (AI, online translation, online voice) needs explicit consent and offline mode off."""
        p = c["prof"]
        return bool(p.get("ai_consent_at")) and not p.get("offline_mode")

    def messaging_allowed(c) -> bool:
        return not c["prof"].get("offline_mode")

    def lang_of(c, given=None):
        lang = given or c["prof"].get("language") or "en"
        return lang if lang in LANGUAGES else "en"

    def rate(c, what, limit, per):
        if not limiter.allow(f"hrm:{what}:{c['user']['id']}", limit, per):
            raise HTTPException(429, "Too many requests. Please wait a minute and try again.")

    def member_or_404(c, mid, msg="Family member not found."):
        m = store.member_of(c["con"], c["user"]["id"], mid)
        if not m:
            raise HTTPException(404, msg)
        return m

    def _unlock_sig(request: Request, uid: int, exp: int) -> str:
        session = token_digest(request.cookies.get("sp_session", ""))
        key = getattr(request.app.state, "secret", b"") or b""
        return hmac.new(key, f"{uid}:{session}:{exp}".encode(), hashlib.sha256).hexdigest()

    # ------------------------------------------------------------------ public: status and language packs
    @r.get("/status")
    def status():
        return {"module": config.MODULE_NAME, "tagline": config.TAGLINE,
                "ready": store.ensure_ready() is None, "problem": store.ensure_ready(),
                "llm": llm.provider(), "server_tts": _has("gtts"), "sarvam": bool(os.environ.get("SARVAM_API_KEY")),
                "translation": translate_svc.status()["engines"],
                "messaging": {k: v for k, v in notify.channels().items() if k in ("whatsapp", "sms")},
                "max_upload_mb": min(config.MAX_UPLOAD_MB, 4) if db.ON_VERCEL else config.MAX_UPLOAD_MB, "max_files": config.MAX_FILES_PER_REPORT, "disclaimer": DISCLAIMER,
                "languages": [{"code": k, "name": v[0], "native": v[1], "speech": v[2]} for k, v in LANGUAGES.items()]}

    @r.get("/pack/{lang}")
    def language_pack(lang: str):
        """Built-in translations of app text (no medical data), used offline by the browser."""
        if lang not in LANGUAGES or lang == "en":
            return {}
        return JSONResponse(i18n.pack_mapping(lang), headers={"Cache-Control": "public, max-age=3600"})

    # ------------------------------------------------------------------ profile, consent, Health PIN
    class MeIn(BaseModel):
        language: Optional[str] = None
        offline_mode: Optional[bool] = None
        external_consent: Optional[bool] = None
        privacy_ack: Optional[bool] = None

    def me_view(user, prof, locked=False):
        return {"name": user["name"], "first_name": (user["name"] or "").split(" ")[0], "language": prof.get("language") or "en",
                "offline_mode": bool(prof.get("offline_mode")), "external_consent": bool(prof.get("ai_consent_at")),
                "external_consent_at": prof.get("ai_consent_at"), "privacy_ack": bool(prof.get("privacy_ack_at")),
                "pin_set": bool(prof.get("pin_hash")), "locked": locked, "gp": bool(user["gp_id"])}

    @r.get("/me")
    def me(request: Request, user=Depends(citizen), con=Depends(get_db)):
        prof = store.profile(con, user)
        return me_view(user, prof, not unlocked_ok(request, user, prof))

    @r.put("/me")
    def update_me(body: MeIn, c=Depends(ctx)):
        con, uid, now = c["con"], c["user"]["id"], time.time()
        if body.language is not None:
            if body.language not in LANGUAGES:
                raise HTTPException(422, "Unknown language.")
            con.execute("UPDATE hr_profiles SET language=?, updated_at=? WHERE user_id=?", (body.language, now, uid))
        if body.offline_mode is not None:
            con.execute("UPDATE hr_profiles SET offline_mode=?, updated_at=? WHERE user_id=?", (int(body.offline_mode), now, uid))
            store.audit(con, uid, "offline_mode_" + ("on" if body.offline_mode else "off"), ip=c["ip"])
        if body.external_consent is not None:
            con.execute("UPDATE hr_profiles SET ai_consent_at=?, updated_at=? WHERE user_id=?", (now if body.external_consent else None, now, uid))
            store.audit(con, uid, "external_processing_consent_" + ("given" if body.external_consent else "withdrawn"), ip=c["ip"])
        if body.privacy_ack:
            con.execute("UPDATE hr_profiles SET privacy_ack_at=?, updated_at=? WHERE user_id=?", (now, now, uid))
        return me_view(c["user"], store.profile(con, c["user"]))

    class PinIn(BaseModel):
        pin: str = Field(min_length=4, max_length=12)
        current: Optional[str] = Field(default=None, max_length=12)

    def _pin_ok(p: str):
        if not re.fullmatch(r"\d{4,12}", p or ""):
            raise HTTPException(422, "The Health PIN must be 4 to 12 digits.")

    def _set_unlock(request, response, uid):
        exp = int(time.time() + config.UNLOCK_HOURS * 3600)
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0] == "https"
        response.set_cookie(UNLOCK_COOKIE, f"{exp}.{_unlock_sig(request, uid, exp)}", max_age=config.UNLOCK_HOURS * 3600,
                            httponly=True, samesite="strict", secure=secure, path="/api/hrm")

    @r.post("/pin")
    def set_pin(body: PinIn, request: Request, response: Response, user=Depends(citizen), con=Depends(get_db)):
        """Optional extra lock: even someone who gets into the MeiKural Sabha account cannot open health records."""
        prof = store.profile(con, user)
        _pin_ok(body.pin)
        if prof.get("pin_hash") and not verify_password(body.current or "", prof["pin_hash"]):
            raise HTTPException(401, "The current Health PIN is incorrect.")
        con.execute("UPDATE hr_profiles SET pin_hash=?, updated_at=? WHERE user_id=?", (hash_password(body.pin), time.time(), user["id"]))
        store.audit(con, user["id"], "health_pin_set", ip=client_ip(request))
        _set_unlock(request, response, user["id"])
        return {"ok": True}

    @r.post("/pin/remove")
    def remove_pin(body: PinIn, request: Request, response: Response, user=Depends(citizen), con=Depends(get_db)):
        prof = store.profile(con, user)
        if not prof.get("pin_hash") or not verify_password(body.pin, prof["pin_hash"]):
            raise HTTPException(401, "The Health PIN is incorrect.")
        con.execute("UPDATE hr_profiles SET pin_hash=NULL, updated_at=? WHERE user_id=?", (time.time(), user["id"]))
        store.audit(con, user["id"], "health_pin_removed", ip=client_ip(request))
        response.delete_cookie(UNLOCK_COOKIE, path="/api/hrm")
        return {"ok": True}

    @r.post("/unlock")
    def unlock(body: PinIn, request: Request, response: Response, user=Depends(citizen), con=Depends(get_db)):
        if not limiter.allow(f"hrm:unlock:{user['id']}", 5, 900):
            raise HTTPException(429, "Too many wrong PIN attempts. Try again in 15 minutes.")
        prof = store.profile(con, user)
        if not prof.get("pin_hash"):
            return {"ok": True}
        if not verify_password(body.pin, prof["pin_hash"]):
            store.audit(con, user["id"], "health_unlock_failed", ip=client_ip(request))
            raise HTTPException(401, "The Health PIN is incorrect.")
        store.audit(con, user["id"], "health_unlocked", ip=client_ip(request))
        _set_unlock(request, response, user["id"])
        return {"ok": True}

    @r.post("/lock")
    def lock(response: Response):
        response.delete_cookie(UNLOCK_COOKIE, path="/api/hrm")
        return {"ok": True}

    # ------------------------------------------------------------------ dashboard
    @r.get("/dashboard")
    def dashboard(member_id: Optional[int] = None, c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        if member_id is not None:
            member_or_404(c, member_id)
        where, args = "r.user_id=?", [uid]
        if member_id:
            where += " AND r.member_id=?"; args.append(member_id)
        reps = con.execute(f"SELECT r.id, r.member_id, r.report_date, r.kind, r.level, r.enc_title, m.name, m.relation, m.is_self "
                           f"FROM hr_reports r JOIN hr_members m ON m.id=r.member_id WHERE {where} ORDER BY r.report_date DESC, r.id DESC",
                           tuple(args)).fetchall()
        levels = [0, 0, 0, 0]
        for x in reps:
            levels[max(0, min(3, x["level"]))] += 1
        latest = [_report_row(x) for x in reps[:5]]
        attention = []
        for x in reps[:12]:
            if x["level"] >= 2:
                res = crypto.decrypt(con.execute("SELECT enc_result FROM hr_reports WHERE id=? AND user_id=?", (x["id"], uid)).fetchone()["enc_result"])
                attention.append({"report_id": x["id"], "title": crypto.decrypt(x["enc_title"]), "date": x["report_date"],
                                  "level": x["level"], "who": "Me" if x["is_self"] else x["name"],
                                  "items": (res.get("critical") or [])[:3] or [e["source"] for e in res.get("explanation", []) if e.get("level", 0) >= 2][:3]})
        now = reminders.fmt(ist_now())
        a_args = [uid, now] + ([member_id] if member_id else [])
        appts = con.execute("SELECT * FROM hr_appointments WHERE user_id=? AND status='upcoming' AND starts_at>=?"
                            + (" AND member_id=?" if member_id else "") + " ORDER BY starts_at LIMIT 3", tuple(a_args)).fetchall()
        rems = con.execute("SELECT kind, COUNT(*) n FROM hr_reminders WHERE user_id=? AND status='pending'"
                           + (" AND member_id=?" if member_id else "") + " GROUP BY kind", tuple([uid] + ([member_id] if member_id else []))).fetchall()
        members = con.execute("SELECT COUNT(*) FROM hr_members WHERE user_id=?", (uid,)).fetchone()[0]
        return {"report_count": len(reps), "levels": levels, "latest": latest, "attention": attention,
                "appointments": [_appt_out(a) for a in appts], "reminders": {x["kind"]: x["n"] for x in rems},
                "members": members, "external_consent": ai_allowed(c), "disclaimer": DISCLAIMER}

    # ------------------------------------------------------------------ family members
    class MemberIn(BaseModel):
        name: str = Field(min_length=1, max_length=80)
        relation: str = Field(default="Family", max_length=30)
        age: Optional[int] = Field(default=None, ge=0, le=120)
        gender: Optional[str] = Field(default=None, max_length=1)

    def _gender(g):
        g = (g or "").strip().upper()[:1]
        return g if g in ("M", "F", "O") else None

    @r.get("/members")
    def members(c=Depends(ctx)):
        rows = c["con"].execute("SELECT m.*, (SELECT COUNT(*) FROM hr_reports r WHERE r.member_id=m.id AND r.user_id=m.user_id) report_count "
                                "FROM hr_members m WHERE m.user_id=? ORDER BY m.is_self DESC, m.id", (c["user"]["id"],)).fetchall()
        return [store.member_view(m) for m in rows]

    @r.post("/members", status_code=201)
    def add_member(body: MemberIn, c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        if con.execute("SELECT COUNT(*) FROM hr_members WHERE user_id=?", (uid,)).fetchone()[0] >= 20:
            raise HTTPException(409, "You can keep up to 20 family profiles.")
        rel = body.relation if body.relation in RELATIONS else "Family"
        mid = con.execute("INSERT INTO hr_members(user_id,name,relation,age,gender,is_self,created_at) VALUES(?,?,?,?,?,0,?)",
                          (uid, " ".join(body.name.split()), rel, body.age, _gender(body.gender), time.time())).lastrowid
        store.audit(con, uid, "member_added", rel, c["ip"])
        return {"id": mid}

    @r.put("/members/{mid}")
    def edit_member(mid: int, body: MemberIn, c=Depends(ctx)):
        m = member_or_404(c, mid)
        rel = "Self" if m["is_self"] else (body.relation if body.relation in RELATIONS else "Family")
        c["con"].execute("UPDATE hr_members SET name=?, relation=?, age=?, gender=? WHERE id=? AND user_id=?",
                         (" ".join(body.name.split()), rel, body.age, _gender(body.gender), mid, c["user"]["id"]))
        store.audit(c["con"], c["user"]["id"], "member_updated", rel, c["ip"])
        return {"ok": True}

    @r.delete("/members/{mid}")
    def delete_member(mid: int, c=Depends(ctx)):
        m = member_or_404(c, mid)
        if m["is_self"]:
            raise HTTPException(409, "Your own profile can't be removed. To delete all your health data use Health privacy settings.")
        with store.tx(c["con"]):  # reports, appointments, reminders and shares go with the member (ON DELETE CASCADE, explicit here too)
            for t in ("hr_share_views WHERE share_id IN (SELECT id FROM hr_shares WHERE member_id=? AND user_id=?)",
                      "hr_shares WHERE member_id=? AND user_id=?", "hr_reminders WHERE member_id=? AND user_id=?",
                      "hr_appointments WHERE member_id=? AND user_id=?", "hr_reports WHERE member_id=? AND user_id=?",
                      "hr_members WHERE id=? AND user_id=?"):
                c["con"].execute("DELETE FROM " + t, (mid, c["user"]["id"]))
        store.audit(c["con"], c["user"]["id"], "member_deleted", m["relation"], c["ip"])
        return {"ok": True}

    # ------------------------------------------------------------------ reports
    @r.get("/samples")
    def samples(c=Depends(ctx)):
        """Example report texts, so a citizen can see how an explanation looks before adding their own."""
        out = []
        for f in sorted(os.listdir(SAMPLES)):
            if f.endswith(".txt"):
                with open(os.path.join(SAMPLES, f), encoding="utf-8") as fh:
                    out.append({"file": f, "text": fh.read()})
        return out

    PHOTO_ONLY = ("The photos are saved, but no test values could be read from them. Type the values in the text box, "
                  "add a clearer photo, or upload the lab's PDF.")

    async def _read_uploads(c, uploads, client_text: bool):
        """Read every uploaded file: returns (files [(blob, mime)], extracted text, first problem)."""
        out, texts, problem = [], [], None
        for up in uploads:
            if up is None or not up.filename:
                continue
            blob = await up.read(config.MAX_UPLOAD + 1)
            if len(blob) > config.MAX_UPLOAD:
                raise HTTPException(413, f"The file is larger than {config.MAX_UPLOAD_MB} MB.")
            kind, mime = sniff_upload(blob)
            out.append((blob, mime, kind))
            if kind == "image" and client_text:
                continue  # the photo was already read in the citizen's own browser (offline OCR); its text came with the form
            try:
                texts.append(extract_text(blob, kind, ai_allowed(c)))
            except ValueError as e:
                problem = problem or str(e)
        if len(out) > config.MAX_FILES_PER_REPORT:
            raise HTTPException(413, f"Up to {config.MAX_FILES_PER_REPORT} photos or files per report.")
        return out, "\n".join(t for t in texts if t), problem

    def _store_files(con, uid, rid, files):
        for blob, mime, _kind in files:
            con.execute("INSERT INTO hr_report_files(user_id,report_id,enc_blob,mime,size,created_at) VALUES(?,?,?,?,?,?)",
                        (uid, rid, crypto.encrypt_bytes(blob), mime, len(blob), time.time()))

    def _photo_only_result(gender, age):
        res = analyze("", gender, age)
        res["headline"] = PHOTO_ONLY
        res["suggestions"] = {"tips": [], "doctors": []}
        return res

    @r.post("/reports", status_code=201)
    async def add_report(request: Request, member_id: int = Form(...), title: str = Form(""), report_date: str = Form(""),
                         text: str = Form(""), ocr: str = Form(""), file: Optional[UploadFile] = File(None),
                         files: List[UploadFile] = File(default=[]), c=Depends(ctx)):
        rate(c, "upload", 60, 3600)
        member = member_or_404(c, member_id, "Choose whose report this is.")
        text = (text or "")[:config.MAX_TEXT_CHARS]
        stored, extracted, problem = await _read_uploads(c, ([file] if file is not None else []) + list(files or []), bool(ocr))
        text = (extracted + "\n" + text).strip()[:config.MAX_TEXT_CHARS]
        has_photo = any(k == "image" for _b, _m, k in stored)
        if len(text.strip()) < 15 and not has_photo:
            raise HTTPException(422, problem or "Paste the report text, or upload the report as a PDF or photo.")
        rdate = _valid_date(report_date)
        gender = (member.get("gender") or "*")[:1].upper()
        gender = gender if gender in ("M", "F") else "*"
        result = analyze(text, gender, member.get("age")) if text.strip() else None
        if result is None or result["report_type"] == "unknown":
            if not has_photo:
                raise HTTPException(422, problem or "I couldn't find lab values or scan findings in this text. Check that the full report was included.")
            result = _photo_only_result(gender, member.get("age"))   # keep the photos; values can be added later
        rdate = rdate or parse_date(text) or ist_today().isoformat()
        title = " ".join((title or "").split())[:120] or (f"{result['modality']} report" if result.get("modality")
                                                          else "Report photos" if result["report_type"] == "unknown" else "Blood test")
        source = "photo" if has_photo else (stored[0][2] if stored else "text")
        con, uid = c["con"], c["user"]["id"]
        with store.tx(con):
            rid = con.execute("INSERT INTO hr_reports(user_id,member_id,report_date,kind,level,source,enc_title,enc_text,enc_result,enc_file,file_mime,file_size,created_at)"
                              " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (uid, member["id"], rdate, result["report_type"], int(result.get("overall_level") or 0), source,
                               crypto.encrypt(title), crypto.encrypt(text), crypto.encrypt(result),
                               None, "", 0, time.time())).lastrowid
            _store_files(con, uid, rid, stored)
            store.audit(con, uid, "report_added", f"#{rid} ({source}, {len(stored)} files)", c["ip"])
        if result["report_type"] != "unknown":
            superplane.emit("report.added", superplane.report_event(rid, member, result), c["prof"])
        return {"id": rid, "level": result.get("overall_level"), "report_type": result["report_type"], "files": len(stored),
                "note": problem if result["report_type"] == "unknown" else None}

    # ------------------------------------------------------------------ photos and files of a report (add / view / remove any time)
    def _files_of(con, uid, rep):
        rows = [{"id": x["id"], "mime": x["mime"], "size": x["size"], "created_at": x["created_at"]} for x in con.execute(
            "SELECT id, mime, size, created_at FROM hr_report_files WHERE report_id=? AND user_id=? ORDER BY id", (rep["id"], uid)).fetchall()]
        if rep.get("enc_file"):  # a file saved before photos were kept separately
            rows.insert(0, {"id": 0, "mime": rep["file_mime"], "size": rep["file_size"], "created_at": rep["created_at"]})
        return rows

    @r.get("/reports/{rid}/files")
    def list_files(rid: int, c=Depends(ctx)):
        rep = report_or_404(c, rid)
        return _files_of(c["con"], c["user"]["id"], rep)

    @r.get("/reports/{rid}/files/{fid}")
    def get_file(rid: int, fid: int, download: int = 0, c=Depends(ctx)):
        rep = report_or_404(c, rid)
        if fid == 0 and rep.get("enc_file"):
            blob, mime = crypto.decrypt_bytes(rep["enc_file"]), rep["file_mime"]
        else:
            row = c["con"].execute("SELECT enc_blob, mime FROM hr_report_files WHERE id=? AND report_id=? AND user_id=?",
                                   (fid, rid, c["user"]["id"])).fetchone()
            if not row:
                raise HTTPException(404, "File not found.")
            blob, mime = crypto.decrypt_bytes(row["enc_blob"]), row["mime"]
        ext = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "text/plain": "txt"}.get(mime, "bin")
        disp = "attachment" if download or not mime.startswith("image/") else "inline"
        return RawResponse(blob, media_type=mime or "application/octet-stream",
                           headers={"Content-Disposition": f'{disp}; filename="report-{rid}-{fid}.{ext}"', "Cache-Control": "private, no-store"})

    @r.post("/reports/{rid}/files", status_code=201)
    async def add_files(rid: int, text: str = Form(""), ocr: str = Form(""), files: List[UploadFile] = File(default=[]), c=Depends(ctx)):
        """Add photos or files to a saved report. Text read from them is added and the report is explained again."""
        rate(c, "upload", 60, 3600)
        rep = report_or_404(c, rid)
        con, uid = c["con"], c["user"]["id"]
        stored, extracted, problem = await _read_uploads(c, list(files or []), bool(ocr))
        if not stored:
            raise HTTPException(422, "Choose a photo or file to add.")
        if len(_files_of(con, uid, rep)) + len(stored) > config.MAX_FILES_PER_REPORT:
            raise HTTPException(413, f"Up to {config.MAX_FILES_PER_REPORT} photos or files per report.")
        new_text = (extracted + "\n" + (text or "")).strip()
        reanalysed = False
        with store.tx(con):
            _store_files(con, uid, rid, stored)
            if new_text:
                old = crypto.decrypt(rep["enc_text"]) or ""
                combined = (old + "\n" + new_text).strip()[:config.MAX_TEXT_CHARS]
                m = store.member_of(con, uid, rep["member_id"]) or {}
                g = (m.get("gender") or "*")[:1].upper()
                res = analyze(combined, g if g in ("M", "F") else "*", m.get("age"))
                if res["report_type"] != "unknown":
                    con.execute("UPDATE hr_reports SET enc_text=?, enc_result=?, kind=?, level=? WHERE id=? AND user_id=?",
                                (crypto.encrypt(combined), crypto.encrypt(res), res["report_type"], int(res.get("overall_level") or 0), rid, uid))
                    reanalysed = True
                else:
                    con.execute("UPDATE hr_reports SET enc_text=? WHERE id=? AND user_id=?", (crypto.encrypt(combined), rid, uid))
            store.audit(con, uid, "report_files_added", f"#{rid} ({len(stored)})", c["ip"])
        return {"added": len(stored), "reanalysed": reanalysed, "note": None if reanalysed else problem}

    @r.delete("/reports/{rid}/files/{fid}")
    def delete_file(rid: int, fid: int, c=Depends(ctx)):
        rep = report_or_404(c, rid)
        con, uid = c["con"], c["user"]["id"]
        if fid == 0 and rep.get("enc_file"):
            con.execute("UPDATE hr_reports SET enc_file=NULL, file_mime='', file_size=0 WHERE id=? AND user_id=?", (rid, uid))
        elif not con.execute("DELETE FROM hr_report_files WHERE id=? AND report_id=? AND user_id=?", (fid, rid, uid)).rowcount:
            raise HTTPException(404, "File not found.")
        store.audit(con, uid, "report_file_removed", f"#{rid}", c["ip"])
        return {"ok": True}

    def _report_row(x):
        return {"id": x["id"], "title": crypto.decrypt(x["enc_title"]), "report_date": x["report_date"], "kind": x["kind"],
                "level": x["level"], "member_id": x["member_id"], "member_name": x["name"],
                "relation": "Self" if x["is_self"] else x["relation"]}

    @r.get("/reports")
    def list_reports(member_id: Optional[int] = None, c=Depends(ctx)):
        q = ("SELECT r.id, r.report_date, r.kind, r.level, r.member_id, r.enc_title, m.name, m.relation, m.is_self "
             "FROM hr_reports r JOIN hr_members m ON m.id=r.member_id WHERE r.user_id=?")
        args = [c["user"]["id"]]
        if member_id is not None:
            member_or_404(c, member_id)
            q += " AND r.member_id=?"; args.append(member_id)
        return [_report_row(x) for x in c["con"].execute(q + " ORDER BY r.report_date DESC, r.id DESC", tuple(args)).fetchall()]

    def report_or_404(c, rid):
        rep = store.report_of(c["con"], c["user"]["id"], rid)
        if not rep:
            raise HTTPException(404, "Report not found.")
        return rep

    @r.get("/reports/{rid}")
    def get_report(rid: int, lang: Optional[str] = None, c=Depends(ctx)):
        rep = report_or_404(c, rid)
        lang = lang_of(c, lang)
        res = crypto.decrypt(rep["enc_result"])
        store.audit(c["con"], c["user"]["id"], "report_viewed", f"#{rid}", c["ip"])
        texts = [res["headline"]] + [e["plain"] for e in res["explanation"]] + [e["plain"] for e in res["impression"]] \
            + res["suggestions"]["tips"] + res["critical"]
        tr, engine = translate_many(texts, lang, ai_allowed(c))
        i = 1
        n_exp, n_imp, n_tip = len(res["explanation"]), len(res["impression"]), len(res["suggestions"]["tips"])
        translated = {"headline": tr[0], "explanation": tr[i:i + n_exp], "impression": tr[i + n_exp:i + n_exp + n_imp],
                      "tips": tr[i + n_exp + n_imp:i + n_exp + n_imp + n_tip], "critical": tr[i + n_exp + n_imp + n_tip:]}
        trends = store.member_trends(c["con"], c["user"]["id"], rep["member_id"])
        prev = {}
        for lab in res["labs"]:
            pts = [p for p in trends.get(lab["key"], []) if p["date"] < rep["report_date"]]
            if pts:
                prev[lab["key"]] = pts[-1]
        retest = []
        for lab in res["labs"]:
            if lab["status"] != "normal" and lab["key"] in reminders.RETEST_MONTHS:
                due = datetime.fromisoformat(rep["report_date"]) + timedelta(days=round(30 * reminders.RETEST_MONTHS[lab["key"]]))
                if due.date() <= ist_today():
                    due = datetime.combine(ist_today() + timedelta(days=7), datetime.min.time())
                retest.append({"key": lab["key"], "name": lab["name"], "date": due.date().isoformat()})
        return {"id": rid, "title": crypto.decrypt(rep["enc_title"]), "report_date": rep["report_date"], "member_id": rep["member_id"],
                "source": rep["source"], "has_file": bool(rep["enc_file"]), "files": _files_of(c["con"], c["user"]["id"], rep), "result": res, "translated": translated, "lang": lang,
                "engine": engine, "previous": prev, "retest": retest, "disclaimer": DISCLAIMER}

    @r.get("/reports/{rid}/original")
    def original(rid: int, c=Depends(ctx)):
        rep = report_or_404(c, rid)
        text = crypto.decrypt(rep["enc_text"])
        m = store.member_of(c["con"], c["user"]["id"], rep["member_id"])
        names = [n for n in ((m or {}).get("name"), c["user"]["name"]) if n]
        red, n = redact(text, names)
        return {"original": text, "redacted": red, "removed": n}

    @r.get("/reports/{rid}/file")
    def original_file(rid: int, c=Depends(ctx)):
        rep = report_or_404(c, rid)
        if not rep["enc_file"]:
            raise HTTPException(404, "No uploaded file is stored for this report.")
        ext = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "text/plain": "txt"}.get(rep["file_mime"], "bin")
        store.audit(c["con"], c["user"]["id"], "report_file_downloaded", f"#{rid}", c["ip"])
        return RawResponse(crypto.decrypt_bytes(rep["enc_file"]), media_type=rep["file_mime"] or "application/octet-stream",
                           headers={"Content-Disposition": f'attachment; filename="report-{rid}.{ext}"', "Cache-Control": "private, no-store"})

    @r.delete("/reports/{rid}")
    def delete_report(rid: int, c=Depends(ctx)):
        report_or_404(c, rid)
        c["con"].execute("DELETE FROM hr_report_files WHERE report_id=? AND user_id=?", (rid, c["user"]["id"]))
        c["con"].execute("DELETE FROM hr_reports WHERE id=? AND user_id=?", (rid, c["user"]["id"]))
        store.audit(c["con"], c["user"]["id"], "report_deleted", f"#{rid}", c["ip"])
        return {"ok": True}

    # ------------------------------------------------------------------ trends and doctor visit summary
    @r.get("/trends")
    def trends(member_id: int, date_from: str = "", date_to: str = "", c=Depends(ctx)):
        member_or_404(c, member_id)
        series = store.member_trends(c["con"], c["user"]["id"], member_id, _valid_date(date_from) or "", _valid_date(date_to) or "")
        return {k: {"name": TEST_BY_KEY[k][1], "unit": TEST_BY_KEY[k][3], "points": v} for k, v in series.items() if k in TEST_BY_KEY}

    @r.get("/summary")
    def summary(member_id: int, c=Depends(ctx)):
        m = member_or_404(c, member_id)
        out = build_summary(c["con"], c["user"]["id"], m)
        store.audit(c["con"], c["user"]["id"], "summary_viewed", m["relation"], c["ip"])
        return out

    # ------------------------------------------------------------------ care: phones, appointments, reminders
    def _phone_of(con, uid, m):
        if m.get("enc_phone"):
            return crypto.decrypt(m["enc_phone"])
        if m["is_self"]:
            p = con.execute("SELECT enc_phone FROM hr_profiles WHERE user_id=?", (uid,)).fetchone()
            if p and p["enc_phone"]:
                return crypto.decrypt(p["enc_phone"])
            u = con.execute("SELECT mobile FROM users WHERE id=?", (uid,)).fetchone()
            return u["mobile"] if u else None
        return None

    @r.get("/care/settings")
    def care_settings(c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        mems = [dict(m) for m in con.execute("SELECT * FROM hr_members WHERE user_id=? ORDER BY is_self DESC, id", (uid,)).fetchall()]
        ch = notify.channels()
        return {"channels": {"whatsapp": ch["whatsapp"], "sms": ch["sms"], "sandbox_number": ch["sandbox_number"], "sandbox_code": ch["sandbox_code"]},
                "offline": bool(c["prof"].get("offline_mode")),
                "join_link": f"https://wa.me/{ch['sandbox_number'].lstrip('+')}?text=join%20{ch['sandbox_code']}" if ch["sandbox_code"] else None,
                "phones": [{"member_id": m["id"], "name": m["name"], "relation": "Self" if m["is_self"] else m["relation"],
                            "phone": notify.mask(notify.normalize_phone(_phone_of(con, uid, m)))} for m in mems],
                "specialties": SPECIALTIES}

    class PhoneIn(BaseModel):
        member_id: int
        phone: str = Field(default="", max_length=20)

    @r.put("/care/phone")
    def set_phone(body: PhoneIn, c=Depends(ctx)):
        m = member_or_404(c, body.member_id)
        raw = body.phone.strip()
        phone = notify.normalize_phone(raw) if raw else None
        if raw and not phone:
            raise HTTPException(422, "Enter a 10-digit Indian mobile number, or a full number starting with +.")
        blob = crypto.encrypt(phone) if phone else None
        if m["is_self"]:
            c["con"].execute("UPDATE hr_profiles SET enc_phone=? WHERE user_id=?", (blob, c["user"]["id"]))
        else:
            c["con"].execute("UPDATE hr_members SET enc_phone=? WHERE id=? AND user_id=?", (blob, m["id"], c["user"]["id"]))
        store.audit(c["con"], c["user"]["id"], "phone_saved" if phone else "phone_removed", m["relation"], c["ip"])
        return {"phone": notify.mask(phone)}

    class TestMsgIn(BaseModel):
        member_id: int
        channel: str = "whatsapp"

    @r.post("/care/test")
    def test_message(body: TestMsgIn, c=Depends(ctx)):
        rate(c, "testmsg", 5, 3600)
        m = member_or_404(c, body.member_id)
        if not messaging_allowed(c):
            raise HTTPException(409, "Offline mode is on, so no messages are sent. Turn it off in Health privacy settings first.")
        name = "you" if m["is_self"] else m["name"]
        try:
            notify.send(body.channel if body.channel in ("whatsapp", "sms") else "whatsapp", _phone_of(c["con"], c["user"]["id"], m),
                        f"MeiKural Sabha Health ReportMate: reminders are working. Appointment and medicine reminders for {name} will arrive here.")
        except notify.NotifyError as e:
            raise HTTPException(422, str(e))
        store.audit(c["con"], c["user"]["id"], "test_message", body.channel, c["ip"])
        return {"ok": True}

    def _appt_out(row):
        data = crypto.decrypt(row["enc_data"])
        return {"id": row["id"], "member_id": row["member_id"], "starts_at": row["starts_at"], "status": row["status"], **data}

    def _when(date_s, time_s):
        try:
            return reminders.parse(f"{date_s}T{time_s}")
        except Exception:
            return None

    class Remind(BaseModel):
        day_before: bool = True
        hours_before: bool = True
        channel: str = "app"

    class ApptIn(BaseModel):
        member_id: int
        date: str
        time: str
        doctor: str = Field(default="", max_length=200)
        specialty: str = Field(default="", max_length=200)
        hospital: str = Field(default="", max_length=200)
        address: str = Field(default="", max_length=200)
        doctor_phone: str = Field(default="", max_length=30)
        notes: str = Field(default="", max_length=200)
        report_ids: List[int] = []
        remind: Remind = Remind()

    @r.get("/appointments")
    def list_appointments(member_id: Optional[int] = None, c=Depends(ctx)):
        q, args = "SELECT * FROM hr_appointments WHERE user_id=?", [c["user"]["id"]]
        if member_id is not None:
            member_or_404(c, member_id)
            q += " AND member_id=?"; args.append(member_id)
        return [_appt_out(a) for a in c["con"].execute(q + " ORDER BY starts_at", tuple(args)).fetchall()]

    @r.post("/appointments", status_code=201)
    def add_appointment(body: ApptIn, c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        m = member_or_404(c, body.member_id, "Choose who the appointment is for.")
        when = _when(body.date, body.time)
        if not when:
            raise HTTPException(422, "Choose the appointment date and time.")
        now = ist_now()
        if when < now - timedelta(hours=1):
            raise HTTPException(422, "That time has already passed. Choose a future date and time.")
        if not (body.doctor.strip() or body.specialty.strip()):
            raise HTTPException(422, "Enter the doctor's name or choose a specialty.")
        data = {k: getattr(body, k).strip() for k in ("doctor", "specialty", "hospital", "address", "doctor_phone", "notes")}
        own = {x["id"] for x in con.execute("SELECT id FROM hr_reports WHERE user_id=? AND member_id=?", (uid, m["id"])).fetchall()}
        data["report_ids"] = [x for x in body.report_ids if x in own][:10]
        starts = reminders.fmt(when)
        channel = body.remind.channel
        if channel not in ("app", "whatsapp", "sms") or (channel != "app" and (not notify.channels()[channel] or not messaging_allowed(c))):
            channel = "app"
        made = []
        appt = {**{k: data[k] for k in ("doctor", "specialty", "hospital")}, "starts_at": starts}
        with store.tx(con):
            aid = con.execute("INSERT INTO hr_appointments(user_id,member_id,starts_at,enc_data,created_at) VALUES(?,?,?,?,?)",
                              (uid, m["id"], starts, crypto.encrypt(data), time.time())).lastrowid
            for flag, delta in (("day_before", timedelta(days=1)), ("hours_before", timedelta(hours=2))):
                due = when - delta
                if flag == "hours_before" and getattr(body.remind, flag) and due <= now < when - timedelta(minutes=35):
                    due = when - timedelta(minutes=30)   # booked less than 2 h ahead: remind 30 minutes before instead
                if getattr(body.remind, flag) and due > now:
                    reminders.create(con, uid, m["id"], "appointment", channel, reminders.fmt(due), {"appt": appt}, appointment_id=aid)
                    made.append(flag)
            store.audit(con, uid, "appointment_added", m["relation"], c["ip"])
        superplane.emit("appointment.added", {"appointment_id": aid, "starts_at": starts, "specialty": data["specialty"] or None,
                                              "reminders": made}, c["prof"])
        return {"id": aid, "reminders": made, "channel": channel}

    class StatusIn(BaseModel):
        status: str

    @r.patch("/appointments/{aid}")
    def update_appointment(aid: int, body: StatusIn, c=Depends(ctx)):
        if body.status not in ("upcoming", "done", "cancelled"):
            raise HTTPException(422, "Unknown status.")
        con, uid = c["con"], c["user"]["id"]
        with store.tx(con):
            n = con.execute("UPDATE hr_appointments SET status=? WHERE id=? AND user_id=?", (body.status, aid, uid)).rowcount
            if n and body.status != "upcoming":
                con.execute("UPDATE hr_reminders SET status='cancelled' WHERE appointment_id=? AND user_id=? AND status='pending'", (aid, uid))
        if not n:
            raise HTTPException(404, "Appointment not found.")
        return {"ok": True}

    @r.delete("/appointments/{aid}")
    def delete_appointment(aid: int, c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        with store.tx(con):
            con.execute("DELETE FROM hr_reminders WHERE appointment_id=? AND user_id=?", (aid, uid))
            n = con.execute("DELETE FROM hr_appointments WHERE id=? AND user_id=?", (aid, uid)).rowcount
        if not n:
            raise HTTPException(404, "Appointment not found.")
        store.audit(con, uid, "appointment_deleted", f"#{aid}", c["ip"])
        return {"ok": True}

    @r.get("/appointments/{aid}/ics")
    def appointment_ics(aid: int, c=Depends(ctx)):
        """Calendar file with alarms 1 day and 2 hours before: works on any phone with no account."""
        row = c["con"].execute("SELECT * FROM hr_appointments WHERE id=? AND user_id=?", (aid, c["user"]["id"])).fetchone()
        if not row:
            raise HTTPException(404, "Appointment not found.")
        a = _appt_out(row)
        m = store.member_of(c["con"], c["user"]["id"], a["member_id"]) or {"is_self": 1, "name": ""}
        start = reminders.parse(a["starts_at"])
        esc_ = lambda t: (t or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")  # noqa: E731
        who = "" if m["is_self"] else f" ({m['name']})"
        title = f"Doctor visit{who}: {a['doctor'] or a['specialty']}"
        desc = "Carry your reports and the Health ReportMate doctor visit summary." + (f"\n{a['notes']}" if a["notes"] else "")
        ics = "\r\n".join([
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MeiKural Sabha//Health ReportMate//EN", "CALSCALE:GREGORIAN",
            "BEGIN:VTIMEZONE", "TZID:Asia/Kolkata", "BEGIN:STANDARD", "DTSTART:19700101T000000", "TZOFFSETFROM:+0530",
            "TZOFFSETTO:+0530", "TZNAME:IST", "END:STANDARD", "END:VTIMEZONE", "BEGIN:VEVENT",
            f"UID:hrm-{aid}-{c['user']['id']}@sabhapramaan", "DTSTAMP:" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            "DTSTART;TZID=Asia/Kolkata:" + start.strftime("%Y%m%dT%H%M%S"),
            "DTEND;TZID=Asia/Kolkata:" + (start + timedelta(minutes=30)).strftime("%Y%m%dT%H%M%S"),
            f"SUMMARY:{esc_(title)}", f"LOCATION:{esc_(', '.join(x for x in (a['hospital'], a['address']) if x))}",
            f"DESCRIPTION:{esc_(desc)}",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc_(title)} tomorrow", "TRIGGER:-P1D", "END:VALARM",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc_(title)} in 2 hours", "TRIGGER:-PT2H", "END:VALARM",
            "END:VEVENT", "END:VCALENDAR", ""])
        return RawResponse(ics, media_type="text/calendar",
                           headers={"Content-Disposition": f'attachment; filename="appointment-{a["starts_at"][:10]}.ics"', "Cache-Control": "private, no-store"})

    class ReminderIn(BaseModel):
        member_id: int
        kind: str = "custom"
        title: str = Field(default="", max_length=120)
        note: str = Field(default="", max_length=200)
        date: str
        time: str
        repeat: str = "none"
        channel: str = "app"
        days: int = Field(default=0, ge=0, le=730)   # for how many days (medicine course); 0 = until deleted

    @r.get("/reminders")
    def list_reminders(member_id: Optional[int] = None, kind: Optional[str] = None, c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        q = ("SELECT r.*, m.name, m.relation, m.is_self FROM hr_reminders r JOIN hr_members m ON m.id=r.member_id "
             "WHERE r.user_id=? AND (r.status='pending' OR r.created_at>=?)")
        args = [uid, time.time() - 14 * 86400]
        if member_id is not None:
            member_or_404(c, member_id)
            q += " AND r.member_id=?"; args.append(member_id)
        if kind in ("appointment", "medicine", "test", "custom"):
            q += " AND r.kind=?"; args.append(kind)
        lang = lang_of(c)
        out = []
        for x in con.execute(q + " ORDER BY CASE WHEN r.status='pending' THEN 0 ELSE 1 END, r.due_at", tuple(args)).fetchall():
            data = crypto.decrypt(x["enc_data"])
            who = {"name": x["name"], "relation": "Self" if x["is_self"] else x["relation"]}
            out.append({"id": x["id"], "member_id": x["member_id"], "kind": x["kind"], "channel": x["channel"], "due_at": x["due_at"],
                        "repeat": x["repeat"], "status": x["status"], "error": x["last_error"], "sent_at": x["sent_at"],
                        "appointment_id": x["appointment_id"], "title": data.get("title", ""), "note": data.get("note", ""),
                        "until": data.get("until"), "phone": notify.normalize_phone(reminders.recipient_phone(con, dict(x), data)),
                        "preview": reminders.build_message(x["kind"], data, who, now=reminders.parse(x["due_at"]), lang=lang)})
        return out

    @r.post("/reminders", status_code=201)
    def add_reminder(body: ReminderIn, c=Depends(ctx)):
        con, uid = c["con"], c["user"]["id"]
        m = member_or_404(c, body.member_id, "Choose who the reminder is for.")
        if body.kind not in ("medicine", "test", "custom"):
            raise HTTPException(422, "Unknown reminder type.")
        title = " ".join(body.title.split())
        if not title:
            raise HTTPException(422, {"medicine": "Enter the medicine name.", "test": "Enter which test to repeat."}.get(body.kind, "Enter what to remind about."))
        when = _when(body.date, body.time)
        if not when:
            raise HTTPException(422, "Choose the date and time.")
        repeat = body.repeat if body.repeat in ("none", "daily", "weekly", "monthly") else "none"
        now = ist_now()
        if when <= now and repeat == "none":
            raise HTTPException(422, "That time has already passed. Choose a future time.")
        while when <= now:
            when = reminders.parse(reminders.next_due(reminders.fmt(when), repeat))
        if body.channel not in ("app", "whatsapp", "sms"):
            raise HTTPException(422, "Choose how to send the reminder: on screen, WhatsApp or SMS.")
        if body.channel != "app" and not notify.channels()[body.channel]:
            raise HTTPException(422, "WhatsApp/SMS isn't set up on this portal yet. Choose 'On screen'.")
        if body.channel != "app" and not messaging_allowed(c):
            raise HTTPException(422, "Offline mode is on, so WhatsApp/SMS can't be used. Choose 'On screen' or turn offline mode off.")
        if con.execute("SELECT COUNT(*) FROM hr_reminders WHERE user_id=? AND status='pending'", (uid,)).fetchone()[0] >= 200:
            raise HTTPException(409, "You have too many active reminders. Delete some first.")
        data = {"title": title, "note": " ".join(body.note.split())}
        if body.days and repeat != "none":
            data["until"] = (when + timedelta(days=body.days - 1)).date().isoformat()
        rid = reminders.create(con, uid, m["id"], body.kind, body.channel, reminders.fmt(when), data, repeat)
        store.audit(con, uid, "reminder_added", f"{body.kind} via {body.channel}", c["ip"])
        return {"id": rid, "due_at": reminders.fmt(when)}

    @r.post("/reminders/{rid}/send")
    def send_reminder_now(rid: int, c=Depends(ctx)):
        rate(c, "sendnow", 10, 3600)
        con = c["con"]
        rem = con.execute("SELECT * FROM hr_reminders WHERE id=? AND user_id=?", (rid, c["user"]["id"])).fetchone()
        if not rem:
            raise HTTPException(404, "Reminder not found.")
        if rem["channel"] == "app":
            raise HTTPException(422, "On-screen reminders appear at their time. Choose WhatsApp or SMS to send a message.")
        ok, info, _ = reminders.deliver(con, dict(rem))
        if ok and rem["status"] in ("failed", "missed"):
            con.execute("UPDATE hr_reminders SET status='sent', last_error=NULL, sent_at=? WHERE id=?", (reminders.fmt(ist_now()), rid))
        else:
            con.execute("UPDATE hr_reminders SET last_error=? WHERE id=?", (None if ok else info, rid))
        if not ok:
            raise HTTPException(422, info)
        return {"ok": True, "text": info}

    @r.delete("/reminders/{rid}")
    def delete_reminder(rid: int, c=Depends(ctx)):
        n = c["con"].execute("DELETE FROM hr_reminders WHERE id=? AND user_id=?", (rid, c["user"]["id"])).rowcount
        if not n:
            raise HTTPException(404, "Reminder not found.")
        return {"ok": True}

    @r.get("/reminders/due")
    def reminders_due(c=Depends(ctx)):
        # Serverless hosts have no background thread: while anyone has the app open, due WhatsApp/SMS reminders go out
        # from here too (at most once a minute per server instance). The cron endpoint does the same on a schedule.
        if (notify.channels()["whatsapp"] or notify.channels()["sms"]) and time.time() - _due_tick["at"] > 60:
            _due_tick["at"] = time.time()
            try:
                reminders.process_due(limit=20)
            except Exception:
                pass
        return reminders.app_due(c["con"], c["user"]["id"])

    @r.get("/reminders/{rid}/ics")
    def reminder_ics(rid: int, c=Depends(ctx)):
        """Calendar event with an alarm at the reminder time, repeating like the reminder (works with no WhatsApp/SMS set up)."""
        con, uid = c["con"], c["user"]["id"]
        x = con.execute("SELECT r.*, m.name, m.relation, m.is_self FROM hr_reminders r JOIN hr_members m ON m.id=r.member_id "
                        "WHERE r.id=? AND r.user_id=?", (rid, uid)).fetchone()
        if not x:
            raise HTTPException(404, "Reminder not found.")
        data = crypto.decrypt(x["enc_data"])
        who = {"name": x["name"], "relation": "Self" if x["is_self"] else x["relation"]}
        start = reminders.parse(x["due_at"])
        esc_ = lambda t: (t or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")  # noqa: E731
        if x["kind"] == "appointment":
            a = data["appt"]
            title = f"Doctor visit: {a.get('doctor') or a.get('specialty') or ''}"
        else:
            title = {"medicine": "Medicine", "test": "Repeat test"}.get(x["kind"], "Reminder") + ": " + data.get("title", "")
            if not x["is_self"]:
                title += f" ({x['name']})"
        rule = {"daily": "DAILY", "weekly": "WEEKLY", "monthly": "MONTHLY"}.get(x["repeat"])
        rrule = []
        if rule:
            rrule = ["RRULE:FREQ=" + rule + (";UNTIL=" + data["until"].replace("-", "") + "T235959" if data.get("until") else "")]
        desc = reminders.build_message(x["kind"], data, who, now=start, lang="en") + (f"\n{data['note']}" if data.get("note") else "")
        ics = "\r\n".join([
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MeiKural Sabha//Health ReportMate//EN", "CALSCALE:GREGORIAN",
            "BEGIN:VTIMEZONE", "TZID:Asia/Kolkata", "BEGIN:STANDARD", "DTSTART:19700101T000000", "TZOFFSETFROM:+0530",
            "TZOFFSETTO:+0530", "TZNAME:IST", "END:STANDARD", "END:VTIMEZONE", "BEGIN:VEVENT",
            f"UID:hrm-rem-{rid}-{uid}@sabhapramaan", "DTSTAMP:" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            "DTSTART;TZID=Asia/Kolkata:" + start.strftime("%Y%m%dT%H%M%S"),
            "DTEND;TZID=Asia/Kolkata:" + (start + timedelta(minutes=15)).strftime("%Y%m%dT%H%M%S"),
            *rrule, f"SUMMARY:{esc_(title)}", f"DESCRIPTION:{esc_(desc)}",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc_(title)}", "TRIGGER:PT0M", "END:VALARM",
            "END:VEVENT", "END:VCALENDAR", ""])
        return RawResponse(ics, media_type="text/calendar",
                           headers={"Content-Disposition": f'attachment; filename="reminder-{rid}.ics"', "Cache-Control": "private, no-store"})

    # ------------------------------------------------------------------ assistant, translation, voice
    class ChatIn(BaseModel):
        member_id: int
        message: str = Field(min_length=1, max_length=1000)
        report_id: Optional[int] = None
        lang: Optional[str] = None
        history: list = []

    @r.post("/chat")
    def chat(body: ChatIn, c=Depends(ctx)):
        rate(c, "chat", 40, 600)
        con, uid = c["con"], c["user"]["id"]
        lang = lang_of(c, body.lang)
        member = member_or_404(c, body.member_id, "Choose a family member first.")
        rid = body.report_id
        if rid is not None:
            rep = store.report_of(con, uid, rid)
            if not rep or rep["member_id"] != member["id"]:
                raise HTTPException(404, "Report not found.")
        else:
            row = con.execute("SELECT id FROM hr_reports WHERE member_id=? AND user_id=? ORDER BY report_date DESC, id DESC LIMIT 1",
                              (member["id"], uid)).fetchone()
            rid = row["id"] if row else None
            rep = store.report_of(con, uid, rid) if rid else None
        result = crypto.decrypt(rep["enc_result"]) if rep else None
        trends_data = store.member_trends(con, uid, member["id"])
        names = [n for n in (member["name"], c["user"]["name"]) if n]
        safe_q, _ = redact(body.message.strip(), names)          # names never go to an external model
        allow = ai_allowed(c)
        q_en = to_english(safe_q, lang, allow)
        history = [{"role": h.get("role"), "text": redact(str(h.get("text", ""))[:1000], names)[0]}
                   for h in (body.history or []) if isinstance(h, dict)][-6:]
        mview = {"relation": "Self" if member["is_self"] else member["relation"], "age": member["age"], "gender": member["gender"], "name": member["name"]}
        ans, in_lang, engine = chatbot.answer(q_en, safe_q, lang, result, trends_data, mview, history, allow_llm=allow)
        if engine == "rules" and chatbot.DISCLAIMER not in ans:
            ans = ans.rstrip() + " " + chatbot.DISCLAIMER          # every answer carries the "not a diagnosis" reminder
        if not in_lang and lang != "en":
            ans = translate_many([ans], lang, allow)[0][0]
        store.audit(con, uid, "assistant_question", engine, c["ip"])
        return {"answer": ans, "engine": engine, "report_id": rid, "disclaimer": DISCLAIMER}

    class TranslateIn(BaseModel):
        texts: List[str] = []
        lang: str = "en"

    @r.post("/translate")
    def translate_api(body: TranslateIn, c=Depends(ctx)):
        rate(c, "translate", 60, 600)
        texts = [redact(str(t)[:2000])[0] for t in body.texts][:150]
        out, engine = translate_many(texts, body.lang if body.lang in LANGUAGES else "en", ai_allowed(c))
        return {"texts": out, "engine": engine}

    @r.get("/tts")
    def tts(text: str = "", lang: str = "en", c=Depends(ctx)):
        """Spoken audio for languages the browser has no voice for (online, so it needs the citizen's consent)."""
        if not ai_allowed(c):
            raise HTTPException(403, "Online voice needs your consent for online services (Health privacy settings). Your browser's own voice is used when available.")
        rate(c, "tts", 60, 600)
        text, reasons = redact(text[:2500])[0], []
        if lang not in LANGUAGES:
            raise HTTPException(422, "Unknown language.")
        if lang != "or":
            try:
                from gtts import gTTS
                buf = io.BytesIO()
                gTTS(text=text, lang=lang).write_to_fp(buf)
                return RawResponse(buf.getvalue(), media_type="audio/mpeg", headers={"Cache-Control": "private, no-store"})
            except Exception as e:
                reasons.append(f"Google voice: {type(e).__name__}")
        key = os.environ.get("SARVAM_API_KEY", "").strip()
        if key:
            try:
                import requests
                r_ = requests.post("https://api.sarvam.ai/text-to-speech", timeout=40, headers={"api-subscription-key": key},
                                   json={"text": text[:480], "target_language_code": LANGUAGES[lang][3]})
                r_.raise_for_status()
                return RawResponse(base64.b64decode(r_.json()["audios"][0]), media_type="audio/wav", headers={"Cache-Control": "private, no-store"})
            except Exception as e:
                reasons.append(f"Sarvam voice: {type(e).__name__}")
        raise HTTPException(503, f"No voice available for {LANGUAGES[lang][0]} right now ({'; '.join(reasons) or 'no voice engine'}).")

    # ------------------------------------------------------------------ privacy: activity, export, deletion
    @r.get("/privacy/audit")
    def audit_log(c=Depends(ctx)):
        rows = c["con"].execute("SELECT action, detail, at FROM hr_audit WHERE user_id=? ORDER BY id DESC LIMIT 60", (c["user"]["id"],)).fetchall()
        return [dict(x) for x in rows]

    @r.get("/privacy/export")
    def export(c=Depends(ctx)):
        rate(c, "export", 10, 3600)
        con, uid = c["con"], c["user"]["id"]
        mem = [dict(m) for m in con.execute("SELECT * FROM hr_members WHERE user_id=?", (uid,)).fetchall()]
        for m in mem:
            m["phone"] = crypto.decrypt(m.pop("enc_phone")) if m.get("enc_phone") else None
        reps = []
        for x in con.execute("SELECT * FROM hr_reports WHERE user_id=? ORDER BY id", (uid,)).fetchall():
            reps.append({"id": x["id"], "member_id": x["member_id"], "title": crypto.decrypt(x["enc_title"]), "date": x["report_date"],
                         "source": x["source"], "text": crypto.decrypt(x["enc_text"]), "analysis": crypto.decrypt(x["enc_result"]),
                         "file": {"mime": x["file_mime"], "base64": base64.b64encode(crypto.decrypt_bytes(x["enc_file"])).decode()} if x["enc_file"] else None,
                         "files": [{"mime": f["mime"], "base64": base64.b64encode(crypto.decrypt_bytes(f["enc_blob"])).decode()}
                                   for f in con.execute("SELECT mime, enc_blob FROM hr_report_files WHERE report_id=? AND user_id=? ORDER BY id",
                                                        (x["id"], uid)).fetchall()]})
        appts = [_appt_out(a) for a in con.execute("SELECT * FROM hr_appointments WHERE user_id=?", (uid,)).fetchall()]
        rems = [{"kind": x["kind"], "channel": x["channel"], "due_at": x["due_at"], "repeat": x["repeat"], "status": x["status"],
                 "member_id": x["member_id"], **crypto.decrypt(x["enc_data"])} for x in con.execute("SELECT * FROM hr_reminders WHERE user_id=?", (uid,)).fetchall()]
        prof = c["prof"]
        data = {"exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z", "module": config.MODULE_NAME,
                "account": {"name": c["user"]["name"], "language": prof.get("language"), "offline_mode": bool(prof.get("offline_mode")),
                            "external_consent_at": prof.get("ai_consent_at")},
                "members": mem, "reports": reps, "appointments": appts, "reminders": rems}
        store.audit(con, uid, "data_exported", ip=c["ip"])
        return RawResponse(json.dumps(data, indent=2, ensure_ascii=False, default=str), media_type="application/json",
                           headers={"Content-Disposition": 'attachment; filename="health-reportmate-my-data.json"', "Cache-Control": "private, no-store"})

    class ConfirmIn(BaseModel):
        confirm: str

    @r.post("/privacy/delete")
    def delete_all(body: ConfirmIn, response: Response, c=Depends(ctx)):
        if body.confirm != "DELETE":
            raise HTTPException(422, "Type DELETE to confirm.")
        store.delete_all(c["con"], c["user"]["id"])
        response.delete_cookie(UNLOCK_COOKIE, path="/api/hrm")
        return {"ok": True}

    # ------------------------------------------------------------------ consent-based sharing (e.g. at a Panchayat health camp)
    class ShareIn(BaseModel):
        member_id: int
        report_ids: List[int] = Field(default_factory=list, max_length=20)
        include_summary: bool = True
        camp_id: Optional[int] = None
        recipient: str = Field(default="", max_length=80)
        hours: int = Field(default=24, ge=1, le=config.SHARE_MAX_HOURS)
        consent: bool = False

    def _share_view(con, s):
        scope = crypto.decrypt(s["enc_scope"])
        camp = con.execute("SELECT id, title, starts_at FROM camps WHERE id=?", (s["camp_id"],)).fetchone() if s["camp_id"] else None
        now = time.time()
        state = "revoked" if s["revoked_at"] else ("expired" if s["expires_at"] < now else "active")
        return {"id": s["id"], "member_id": s["member_id"], "recipient": scope.get("recipient", ""), "report_count": len(scope.get("report_ids", [])),
                "include_summary": scope.get("include_summary", False), "camp": dict(camp) if camp else None,
                "created_at": s["created_at"], "expires_at": s["expires_at"], "state": state, "views": s["views"],
                "last_viewed_at": s["last_viewed_at"]}

    @r.get("/shares")
    def list_shares(c=Depends(ctx)):
        rows = c["con"].execute("SELECT * FROM hr_shares WHERE user_id=? ORDER BY id DESC LIMIT 50", (c["user"]["id"],)).fetchall()
        return [_share_view(c["con"], s) for s in rows]

    @r.post("/shares", status_code=201)
    def create_share(body: ShareIn, request: Request, c=Depends(ctx)):
        rate(c, "share", 20, 3600)
        if not body.consent:
            raise HTTPException(422, "Please confirm that you agree to share the selected information.")
        con, uid = c["con"], c["user"]["id"]
        m = member_or_404(c, body.member_id)
        own = {x["id"] for x in con.execute("SELECT id FROM hr_reports WHERE user_id=? AND member_id=?", (uid, m["id"])).fetchall()}
        rids = [x for x in dict.fromkeys(body.report_ids) if x in own]
        if len(rids) != len(set(body.report_ids)):
            raise HTTPException(404, "Report not found.")
        if not rids and not body.include_summary:
            raise HTTPException(422, "Choose at least one report, or include the doctor visit summary.")
        if body.camp_id is not None:
            camp = con.execute("SELECT gp_id, ends_at, cancelled FROM camps WHERE id=?", (body.camp_id,)).fetchone()
            if not camp or camp["gp_id"] != c["user"]["gp_id"]:
                raise HTTPException(404, "Health camp not found.")
            if camp["cancelled"] or camp["ends_at"] < time.time() - 86400:
                raise HTTPException(409, "This health camp is over or cancelled.")
        token = crypto.random_token(24)
        pin = f"{int.from_bytes(os.urandom(4), 'big') % 1000000:06d}"
        scope = {"report_ids": rids, "include_summary": body.include_summary, "recipient": " ".join(body.recipient.split())}
        expires = time.time() + body.hours * 3600
        sid = con.execute("INSERT INTO hr_shares(user_id,member_id,camp_id,token_hash,pin_hash,enc_scope,expires_at,created_at) VALUES(?,?,?,?,?,?,?,?)",
                          (uid, m["id"], body.camp_id, token_digest(token), hash_password(pin), crypto.encrypt(scope), expires, time.time())).lastrowid
        store.audit(con, uid, "share_created", f"#{sid} {len(rids)} report(s), {body.hours} h", c["ip"])
        base = str(request.base_url).rstrip("/")
        return {"id": sid, "url": f"{base}/health-share#{token}", "token": token, "pin": pin, "expires_at": expires}

    @r.delete("/shares/{sid}")
    def revoke_share(sid: int, c=Depends(ctx)):
        n = c["con"].execute("UPDATE hr_shares SET revoked_at=? WHERE id=? AND user_id=? AND revoked_at IS NULL",
                             (time.time(), sid, c["user"]["id"])).rowcount
        if not n and not c["con"].execute("SELECT 1 FROM hr_shares WHERE id=? AND user_id=?", (sid, c["user"]["id"])).fetchone():
            raise HTTPException(404, "Share not found.")
        store.audit(c["con"], c["user"]["id"], "share_revoked", f"#{sid}", c["ip"])
        return {"ok": True}

    @r.get("/shares/{sid}/views")
    def share_views(sid: int, c=Depends(ctx)):
        if not c["con"].execute("SELECT 1 FROM hr_shares WHERE id=? AND user_id=?", (sid, c["user"]["id"])).fetchone():
            raise HTTPException(404, "Share not found.")
        return [dict(v) for v in c["con"].execute("SELECT at, ok, ip FROM hr_share_views WHERE share_id=? ORDER BY id DESC LIMIT 50", (sid,)).fetchall()]

    class OpenShareIn(BaseModel):
        pin: str = Field(min_length=4, max_length=12)

    @r.post("/shared/{token}")
    def open_share(token: str, body: OpenShareIn, request: Request, con=Depends(get_db)):
        """Read-only view for the health professional the citizen chose. Needs the link AND the PIN; every
        attempt is logged for the citizen; 5 wrong PINs revoke the link; nothing is shown after expiry."""
        ready()
        ip = client_ip(request)
        if not limiter.allow("hrm:shared:" + ip, 20, 600):
            raise HTTPException(429, "Too many attempts. Try again later.")
        s = con.execute("SELECT * FROM hr_shares WHERE token_hash=?", (token_digest(token[:100]),)).fetchone()
        if not s or s["revoked_at"] or s["expires_at"] < time.time():
            raise HTTPException(404, "This link is not valid. It may have expired or been withdrawn by the patient.")
        if not verify_password(body.pin, s["pin_hash"]):
            failed = s["failed"] + 1
            con.execute("UPDATE hr_shares SET failed=?" + (", revoked_at=?" if failed >= 5 else "") + " WHERE id=?",
                        (failed, time.time(), s["id"]) if failed >= 5 else (failed, s["id"]))
            con.execute("INSERT INTO hr_share_views(share_id,at,ok,ip) VALUES(?,?,0,?)", (s["id"], time.time(), ip))
            raise HTTPException(401, "Wrong PIN." + (" The link has been locked." if failed >= 5 else ""))
        con.execute("UPDATE hr_shares SET views=views+1, last_viewed_at=? WHERE id=?", (time.time(), s["id"]))
        con.execute("INSERT INTO hr_share_views(share_id,at,ok,ip) VALUES(?,?,1,?)", (s["id"], time.time(), ip))
        store.audit(con, s["user_id"], "share_opened", f"#{s['id']}", ip)
        scope = crypto.decrypt(s["enc_scope"])
        m = store.member_of(con, s["user_id"], s["member_id"])
        reports = []
        for rid in scope.get("report_ids", []):
            rep = store.report_of(con, s["user_id"], rid)
            if not rep or rep["member_id"] != s["member_id"]:
                continue
            res = crypto.decrypt(rep["enc_result"])
            reports.append({"title": crypto.decrypt(rep["enc_title"]), "date": rep["report_date"], "modality": res.get("modality"),
                            "level": res.get("overall_level", 0), "headline": res.get("headline"), "critical": res.get("critical", []),
                            "labs": [{k: lab[k] for k in ("name", "value", "unit", "low", "high", "status")} for lab in res.get("labs", [])],
                            "findings": [e["source"] for e in res.get("impression", [])] or
                                        [e["source"] for e in res.get("explanation", []) if e.get("level", 0) > 0 and "lab" not in e][:8]})
        camp = con.execute("SELECT title, starts_at, venue FROM camps WHERE id=?", (s["camp_id"],)).fetchone() if s["camp_id"] else None
        return {"patient": {"name": m["name"], "age": m["age"], "gender": m["gender"]} if m else None,
                "recipient": scope.get("recipient", ""), "camp": dict(camp) if camp else None, "expires_at": s["expires_at"],
                "reports": reports, "summary": build_summary(con, s["user_id"], m) if (m and scope.get("include_summary")) else None,
                "notice": "Shared by the patient for consultation only. Do not copy or store beyond care needs. Values are as printed by the lab."}

    # ------------------------------------------------------------------ cron (serverless hosts)
    @r.get("/cron/reminders")
    def cron_reminders(request: Request):
        """Sends due WhatsApp/SMS reminders. Called by Vercel Cron / an external scheduler with
        'Authorization: Bearer <CRON_SECRET>'. Not needed where the background scheduler runs."""
        secret = os.environ.get("CRON_SECRET", "").strip()
        given = request.headers.get("authorization", "")
        if not secret or not hmac.compare_digest(given, "Bearer " + secret):
            raise HTTPException(401, "Not allowed.")
        ready()
        return {"sent": reminders.process_due()}

    return r


# ---------------------------------------------------------------------- helpers (no request state)
def _has(mod):
    try:
        __import__(mod)
        return True
    except Exception:
        return False


def _valid_date(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = date.fromisoformat(s[:10])
    except ValueError:
        raise HTTPException(422, "Enter the date as YYYY-MM-DD.")
    if d.year < 1950 or d > ist_today() + timedelta(days=1):
        raise HTTPException(422, "The report date can't be in the future.")
    return d.isoformat()


def parse_date(text):
    m = re.search(r"(?:date|dated|reported|collected)[^\n\d]{0,25}(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", text, re.I)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            found = date(y, mo, d)
            if found <= ist_today():
                return found.isoformat()
        except ValueError:
            pass
    return ist_today().isoformat()


def sniff_upload(data: bytes):
    """File type from its first bytes (never from the name or the browser's claim)."""
    if not data:
        raise HTTPException(422, "The file is empty.")
    if data[:5] == b"%PDF-":
        return "pdf", "application/pdf"
    if data[:3] == b"\xff\xd8\xff":
        return "image", "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image", "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "image/webp"
    if b"\x00" not in data[:4096]:
        try:
            data[:200000].decode("utf-8")
            return "txt", "text/plain"
        except UnicodeDecodeError:
            pass
    raise HTTPException(422, "Upload a PDF, JPG, PNG or WEBP file (or a plain text file).")


def shrink_photo(data, mime):
    """Straighten (EXIF rotation) and downscale big phone photos before reading them."""
    try:
        from PIL import Image, ImageOps
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        if max(img.size) > 2200 or len(data) > 3_000_000:
            img.thumbnail((2200, 2200))
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=88)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        pass
    return data, mime


def extract_text(data: bytes, kind: str, allow_online: bool) -> str:
    if kind == "pdf":
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ValueError("This PDF is password-protected. Open it, save an unprotected copy, and upload that.")
            text = "\n".join((p.extract_text() or "") for p in reader.pages[:40])
        except ValueError:
            raise
        except Exception:
            raise ValueError("This PDF could not be read. Upload the lab's original PDF, a clear photo, or paste the text.")
        if len(text.strip()) > 20:
            return text
        raise ValueError("This PDF is a scanned image with no text inside. Take a clear photo of each page and upload the photo instead.")
    if kind == "image":
        try:  # 1) local OCR if Tesseract is installed on the server (nothing leaves the server)
            import pytesseract
            from PIL import Image
            text = pytesseract.image_to_string(Image.open(io.BytesIO(data)))
            if len(text.strip()) > 20:
                return text
        except Exception:
            pass
        if allow_online and llm.available():  # 2) vision model, only with the citizen's consent
            mime = "image/png" if data[:4] == b"\x89PNG" else ("image/webp" if data[:4] == b"RIFF" else "image/jpeg")
            small, mime = shrink_photo(data, mime)
            try:
                text = llm.transcribe_image(small, mime)
            except llm.LLMError as e:
                raise ValueError(str(e))
            if len(text.strip()) > 20 and "NOT_A_REPORT" not in text:
                return text
            raise ValueError("Couldn't find readable report text in this photo. Take it in good light, straight on, with the whole page in view.")
        if not allow_online and llm.available():
            raise ValueError("Reading photos uses an online AI service. Give consent for online services in Health privacy settings "
                             "(offline mode must be off), or paste the text / upload the lab's PDF instead.")
        raise ValueError("Photo reading isn't set up on this portal yet. Paste the report text or upload the lab's PDF instead.")
    return data.decode("utf-8", errors="ignore")


def build_summary(con, user_id, m):
    """Doctor-visit summary: latest value of every test with its previous value, plus recent scan conclusions."""
    rows = con.execute("SELECT id, enc_title, report_date, enc_result FROM hr_reports WHERE member_id=? AND user_id=? ORDER BY report_date, id",
                       (m["id"], user_id)).fetchall()
    labs, scans, doctors, critical = {}, [], [], []
    for row in rows:
        res = crypto.decrypt(row["enc_result"])
        title = crypto.decrypt(row["enc_title"])
        for lab in res["labs"]:
            prev = labs.get(lab["key"])
            labs[lab["key"]] = {**lab, "date": row["report_date"], "previous": {"value": prev["value"], "date": prev["date"]} if prev else None}
        if res["impression"] or res["report_type"] in ("radiology", "mixed"):
            scans.append({"title": title, "date": row["report_date"], "modality": res["modality"],
                          "impression": [e["source"] for e in res["impression"]] or [e["source"] for e in res["explanation"] if e["level"] > 0 and "lab" not in e][:5],
                          "level": res["overall_level"]})
        doctors += res["suggestions"]["doctors"]
    for v in labs.values():
        if v["level"] >= 3:
            critical.append(f"{v['name']} {v['value']:g} {v['unit']} on {v['date']}")
    order = sorted(labs.values(), key=lambda v: (-v["level"], v["name"]))
    return {"member": {"name": m["name"], "relation": "Self" if m["is_self"] else m["relation"], "age": m["age"], "gender": m["gender"]},
            "labs": order, "scans": scans[-4:][::-1], "doctors": list(dict.fromkeys(doctors))[:5], "critical": critical,
            "report_count": len(rows), "generated": ist_today().isoformat()}
