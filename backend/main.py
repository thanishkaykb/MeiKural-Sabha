"""MeiKural Sabha – API and web server.

Run locally (from the project folder):   uvicorn app:app --reload
"""
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sys as _sys
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response as RawResponse
from pydantic import BaseModel, Field, field_validator

_sys.path.insert(0, str(Path(__file__).resolve().parent))  # importable as "main" or "backend.main"

import db  # noqa: E402
import detector  # noqa: E402
import imaging  # noqa: E402
import mailer  # noqa: E402
import sms  # noqa: E402
from health_reportmate import config as hrm_config, store as hrm_store  # noqa: E402
from health_reportmate.router import create_router as hrm_router  # noqa: E402
from health_reportmate.services import reminders as hrm_reminders  # noqa: E402
from security import (CODE_WINDOW_SECONDS, DUMMY_HASH, current_window, hash_password, limiter,  # noqa: E402
                      meeting_code, new_session_token, password_problem, token_digest, verify_password)

FRONTEND = Path(__file__).resolve().parent.parent / "public"
IST = timezone(timedelta(hours=5, minutes=30))
SESSION_DAYS = 7
COOKIE = "sp_session"
MAX_FAILED, LOCK_MINUTES = 8, 5
MAX_FILE = 4 * 1024 * 1024
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$")
VERIFY_HOURS, RESET_MINUTES = 48, 30
LAST4_RE = re.compile(r"^\d{4}$")
GRADES = [(90, "A+", "Achiever"), (75, "A", "Front Runner"), (60, "B", "Performer"), (40, "C", "Aspirant"), (0, "D", "Beginner")]
THEMES = ["Poverty Free and Enhanced Livelihoods", "Healthy", "Child Friendly", "Water Sufficient", "Clean and Green",
          "Self-sufficient Infrastructure", "Socially Just and Socially Secured", "Good Governance", "Women Friendly"]
GRIEVANCE_CATEGORIES = ["Drinking water", "Street lights", "Roads & drainage", "Sanitation & waste", "Housing",
                        "MGNREGS wages & work", "Pensions & welfare", "Health", "Education & anganwadi",
                        "Women – private", "Gram Sabha conduct", "Corruption", "Other"]
GRIEVANCE_STATUSES = ["Submitted", "Accepted", "In progress", "Funding sanctioned", "Resolved", "Rejected", "Reopened"]
DECISIONS = ["Passed", "Passed with amendment", "Rejected", "Deferred"]
IMPL_STATUSES = ["Not started", "Forwarded", "Work started", "In progress", "Completed", "Dropped"]
WORK_STATUSES = ["Not started", "Ongoing", "Completed", "Abandoned"]
CAMP_TYPES = ["General health check-up", "Eye screening", "Dental", "Maternal & child health", "Immunisation",
              "Diabetes & BP screening", "Cancer screening", "Blood donation", "Women's health", "Skill training", "Other"]
AGENDA_SUBJECTS = [
    "Action taken report on previous resolutions", "Village Panchayat accounts and expenditure",
    "Panchayat budget and development plan (GPDP)", "PAI scores and data validation", "MGNREGS works and social audit",
    "Drinking water supply", "Sanitation and Swachh Bharat", "Roads, street lights and drainage",
    "Primary education and schools", "Health, nutrition and anganwadis", "Pensions and welfare schemes – beneficiary selection",
    "Housing schemes – beneficiary selection", "Women and child development", "Agriculture and water bodies",
]
WOMEN_SCHEMES = [  # verified official sources
    {"name": "Kalaignar Magalir Urimai Thogai", "by": "Government of Tamil Nadu",
     "what": "Rs 1,000 per month to eligible women heads of families.", "url": "https://kmut.tn.gov.in"},
    {"name": "Pudhumai Penn (Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme)", "by": "Government of Tamil Nadu",
     "what": "Rs 1,000 per month to girls from government schools who join higher education.", "url": "https://penkalvi.tn.gov.in"},
    {"name": "Pradhan Mantri Matru Vandana Yojana (PMMVY)", "by": "Ministry of Women and Child Development",
     "what": "Maternity benefit for pregnant women and lactating mothers; enrol through the anganwadi.", "url": "https://pmmvy.wcd.gov.in"},
    {"name": "Lakhpati Didi (DAY-NRLM)", "by": "Ministry of Rural Development",
     "what": "Helps Self-Help Group women reach a sustainable income of at least Rs 1 lakh a year.", "url": "https://lakhpatididi.gov.in"},
    {"name": "Mission Shakti – One Stop Centres", "by": "Ministry of Women and Child Development",
     "what": "Medical, legal, counselling and shelter support for women facing violence.", "url": "https://missionshakti.wcd.gov.in"},
    {"name": "Vidiyal Payanam", "by": "Government of Tamil Nadu",
     "what": "Free travel for women in Tamil Nadu government town buses.", "url": "https://www.tn.gov.in"},
    {"name": "Pradhan Mantri Ujjwala Yojana (PMUY)", "by": "Ministry of Petroleum and Natural Gas",
     "what": "Free LPG gas connection for women of poor households.", "url": "https://www.pmuy.gov.in"},
    {"name": "Sukanya Samriddhi Yojana", "by": "Ministry of Finance",
     "what": "Savings account for a girl child under 10 years, at post offices and banks, with tax-free interest.", "url": "https://www.nsiindia.gov.in"},
    {"name": "Beti Bachao Beti Padhao", "by": "Ministry of Women and Child Development",
     "what": "Campaign to protect the girl child and support her education.", "url": "https://wcd.gov.in"},
    {"name": "Pradhan Mantri Awas Yojana – Gramin (PMAY-G)", "by": "Ministry of Rural Development",
     "what": "Pucca house for rural families without one; the house is in the woman's name or joint name.", "url": "https://pmayg.nic.in"},
    {"name": "Stand-Up India", "by": "Ministry of Finance",
     "what": "Bank loans from Rs 10 lakh to Rs 1 crore for women starting a new enterprise.", "url": "https://www.standupmitra.in"},
]
HELPLINES = [{"name": "Women Helpline (24x7, toll-free)", "number": "181"}, {"name": "Emergency (police, fire, ambulance)", "number": "112"}]


def grade_of(score):
    if score is None:
        return None
    for lim, g, label in GRADES:
        if score >= lim:
            return {"grade": g, "label": label}


# ---------------------------------------------------------------- startup
def secret_key(con) -> bytes:
    env = os.environ.get("SP_SECRET")
    return env.encode() if env else db.get_setting(con, "code_secret", lambda: secrets.token_hex(32)).encode()


def admin_mobile() -> str:
    m = re.sub(r"[\s-]", "", os.environ.get("SP_ADMIN_MOBILE") or "9000000001")
    return m[-10:] if len(m) > 10 and m.lstrip("+").startswith(("91", "0")) else m


def _env_admin_passwords():
    """Every reasonable reading of SP_ADMIN_PASSWORD (as typed, trimmed, without pasted quotes)."""
    raw = os.environ.get("SP_ADMIN_PASSWORD")
    if not raw:
        return []
    out = {raw, raw.strip(), raw.strip().strip("'\"").strip()}
    return [x for x in out if x]


def env_admin_password_matches(given: str) -> bool:
    cands = _env_admin_passwords()
    if not cands or not given:
        return False
    tries = {given, given.strip()}
    ok = False
    for c in cands:
        for g in tries:
            ok |= hmac.compare_digest(c.encode(), g.encode())
    return ok


def sync_admin_from_env(con, password: str | None = None):
    """Make sure the administrator row exists and accepts SP_ADMIN_PASSWORD.

    The row used to be created only once, so an admin made before the Vercel variable was set (or with an
    older value) never picked up the new password. Now the variable always wins and clears any lock-out."""
    mobile = admin_mobile()
    cands = _env_admin_passwords()
    pw = password or (cands[-1] if cands else None)
    if not pw:
        return None
    u = con.execute("SELECT * FROM users WHERE mobile=?", (mobile,)).fetchone()
    now = time.time()
    if not u:
        con.execute("INSERT INTO users(name,mobile,gender,ward,role,designation,pw_hash,created_at,must_change_pw) VALUES(?,?,?,?,?,?,?,?,0)",
                    ("Administrator", mobile, "other", "", "admin", "Administrator", hash_password(pw), now))
    elif u["role"] != "admin" or not verify_password(pw, u["pw_hash"]) or u["locked_until"] or u["failed_logins"] \
            or u["must_change_pw"] or not u["active"] or u["deleted_at"] or not u["pw_login"]:
        con.execute("UPDATE users SET role='admin', pw_hash=?, must_change_pw=0, failed_logins=0, locked_until=0, active=1, "
                    "deleted_at=NULL, pw_login=1 WHERE id=?", (hash_password(pw), u["id"]))
    return con.execute("SELECT * FROM users WHERE mobile=?", (mobile,)).fetchone()


def ensure_admin(con):
    if os.environ.get("SP_ADMIN_PASSWORD", "").strip():
        sync_admin_from_env(con)
        return
    if con.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        return
    mobile = admin_mobile()
    pw = "Admin" + secrets.token_hex(4) + "9"
    con.execute("INSERT OR IGNORE INTO users(name,mobile,gender,ward,role,designation,pw_hash,created_at,must_change_pw) VALUES(?,?,?,?,?,?,?,?,?)",
                ("Administrator", mobile, "other", "", "admin", "Administrator", hash_password(pw), time.time(), 1))
    con.execute("UPDATE users SET role='admin' WHERE mobile=?", (mobile,))
    where = ""
    if not db.IS_PG and not db.ON_VERCEL:
        note = db.DATA_DIR / "FIRST_ADMIN_LOGIN.txt"
        note.write_text(f"Administrator login\nMobile: {mobile}\nPassword: {pw}\n\nYou will be asked to change it at first sign-in. Then delete this file.\n")
        where = f" (also saved in {note})"
    print(f"\n*** Administrator created. Mobile {mobile}, password {pw}{where} ***\n", flush=True)


_ready = False
_ready_lock = threading.Lock()


def config_error():
    if db.ON_VERCEL and not db.IS_PG:
        env = os.environ.get("VERCEL_ENV", "")
        return ("Database not connected" + (f" for this {env} deployment" if env else "") + ". In Vercel open "
                "Storage → your Neon database → Connect Project, tick this project and the "
                + (f"\"{env.capitalize()}\"" if env else "right") + " environment, then Deployments → Redeploy.")
    return None


def ensure_ready():
    global _ready
    if _ready:
        return
    with _ready_lock:
        if _ready:
            return
        db.init_db()
        con = db.connect()
        try:
            app.state.secret = secret_key(con)
            ensure_admin(con)
        finally:
            con.close()
        try:  # Health ReportMate tables (own migrations; never touches the tables above)
            hrm_store.ensure_ready()
        except Exception as e:  # never let the health module take down sign-up, villages and the rest of the site
            print(f"WARNING: Health ReportMate not ready yet ({type(e).__name__}: {e}); it retries on its next request.", flush=True)
        _ready = True


@asynccontextmanager
async def lifespan(_app):
    if not config_error():
        try:
            ensure_ready()
        except Exception as e:  # don't kill the whole server at start-up; each request retries and reports the reason
            print(f"WARNING: start-up database setup failed ({type(e).__name__}: {e}); will retry per request.", flush=True)
        if hrm_config.scheduler_enabled():
            hrm_reminders.start_scheduler()  # WhatsApp/SMS reminders (serverless hosts use /api/hrm/cron/reminders)
    yield


app = FastAPI(title="MeiKural Sabha API", version="3.0.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=1024)  # page and lists travel compressed (about a quarter of the size)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """Unexpected server errors come back as JSON with a short reason (never secrets or a stack trace), so the
    page can show what went wrong instead of a bare "Something went wrong" and the Vercel log names the cause."""
    import traceback
    traceback.print_exception(exc)
    reason = f"{type(exc).__name__}"
    if isinstance(exc, getattr(db, "PG_ERRORS", ())):
        reason += " (database)"
    return JSONResponse({"detail": f"Server error: {reason}. Please try again in a minute."}, status_code=500,
                        headers={"Cache-Control": "no-store"})


PUBLIC_LOCATION_PATHS = ("/api/pai/", "/api/reports/pai.csv")


def _site_csp():
    """The page's security policy, written into vercel.json by build_frontend.py (inline scripts allowed only by hash)."""
    try:
        conf = json.loads((Path(__file__).resolve().parent.parent / "vercel.json").read_text(encoding="utf-8"))
        for rule in conf.get("headers", []):
            if rule.get("source") == "/(.*)":
                for h in rule.get("headers", []):
                    if h.get("key") == "Content-Security-Policy":
                        return h["value"]
    except (OSError, ValueError, KeyError):
        pass
    return ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


SITE_CSP = _site_csp()
SITE_CSP_HTTP = SITE_CSP.replace("; upgrade-insecure-requests", "")  # plain http (a laptop on localhost) cannot upgrade
MAX_BODY = 6 * 1024 * 1024  # Vercel itself stops at 4.5 MB; this guards other hosts (Render, a laptop) from huge uploads
UNSAFE = ("POST", "PUT", "PATCH", "DELETE")


def _same_origin(request: Request) -> bool:
    """Writes must come from this site's own pages. Browsers always send Origin on cross-site POSTs, so a different
    Origin (or Referer) host means another website is trying to act for a signed-in visitor (CSRF)."""
    src = request.headers.get("origin") or request.headers.get("referer")
    if not src or src == "null":
        return True  # same-origin requests from older browsers, apps and tests send neither; the X-SP-Request header still applies
    from urllib.parse import urlsplit
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip().lower()
    return urlsplit(src).netloc.lower() == host


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    method = request.method
    err = config_error()
    # The village directory is public, read-only and shipped with the app, so it keeps working (from a temporary
    # copy) even before a database is connected; everything that stores data needs the real database.
    if err and path.startswith("/api/") and path not in ("/api/health", "/api/ping", "/api/chat", "/api/chat/voice", "/api/chat/speak", "/api/chat/translate") and not (
            method == "GET" and path.startswith(PUBLIC_LOCATION_PATHS)):
        return JSONResponse({"detail": err}, status_code=503)
    if path.startswith("/api/"):
        ip = client_ip(request)
        # Whole-site limits per address on top of the per-action ones (sign-in, sign-up, check-in, chat...): stops scripted floods.
        if not limiter.allow("api:" + ip, 600, 60) or (method in UNSAFE and not limiter.allow("apiw:" + ip, 90, 60)):
            return JSONResponse({"detail": "Too many requests. Please wait a minute and try again."}, status_code=429,
                                headers={"Retry-After": "60", "Cache-Control": "no-store"})
        if method in UNSAFE:
            if request.headers.get("x-sp-request") != "1":
                return JSONResponse({"detail": "Missing request header."}, status_code=403)
            if not _same_origin(request):
                return JSONResponse({"detail": "Requests from other websites are not accepted."}, status_code=403)
            try:
                size = int(request.headers.get("content-length") or 0)
            except ValueError:
                size = 0
            if size > MAX_BODY:
                return JSONResponse({"detail": "The upload is too large. Please send a smaller file (under 4 MB)."}, status_code=413)
    t0, qc = time.perf_counter(), [0]
    db.QCOUNT.set(qc)
    resp = await call_next(request)
    h = resp.headers
    if path.startswith("/api/"):  # speed check in the browser's Network tab: total time and database trips for this request
        h["Server-Timing"] = f'app;dur={(time.perf_counter() - t0) * 1000:.1f}, db;desc="{qc[0]} queries"'
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "same-origin"
    h["Permissions-Policy"] = "camera=(self), geolocation=(self), microphone=(self), payment=(), usb=()"  # mic: voice questions
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Cross-Origin-Resource-Policy"] = "same-origin"
    h["X-Permitted-Cross-Domain-Policies"] = "none"
    https = is_https(request)
    h["Content-Security-Policy"] = SITE_CSP if https else SITE_CSP_HTTP
    if https:
        h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    if "server" in h:
        del h["server"]
    if path.startswith("/api/"):
        h.setdefault("Cache-Control", "no-store")
    return resp


# ---------------------------------------------------------------- helpers
def get_db():
    ensure_ready()
    con = db.connect()
    try:
        yield con
    finally:
        con.close()


def client_ip(request: Request) -> str:
    """The visitor's address for rate limits and the audit log. On Vercel the platform sets x-real-ip /
    x-vercel-forwarded-for itself (a visitor cannot fake them); a visitor-supplied X-Forwarded-For is only used elsewhere."""
    for k in ("x-vercel-forwarded-for", "x-real-ip") if db.ON_VERCEL else ():
        v = request.headers.get(k)
        if v:
            return v.split(",")[0].strip()
    fwd = request.headers.get("x-forwarded-for")
    return (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")) or ""


def audit(con, request: Request, user, action: str, detail: str = "", gp_id=None):
    uid = user["id"] if user else None
    gp = gp_id if gp_id is not None else (user["gp_id"] if user else None)
    con.execute("INSERT INTO audit(at,user_id,gp_id,action,detail,ip) VALUES(?,?,?,?,?,?)",
                (time.time(), uid, gp, action, detail[:500], client_ip(request)))


def is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0] == "https"


def mask(mobile: str) -> str:
    return mobile[:2] + "******" + mobile[-2:] if mobile else ""


def gp_row(con, gp_id):
    if not gp_id:
        return None
    return con.execute("SELECT id, name, block, district, state, block_id, district_id FROM gps WHERE id=?", (gp_id,)).fetchone()


def public_user(con, u) -> dict:
    g = gp_row(con, u["gp_id"])
    return {"id": u["id"], "name": u["name"], "mobile": u["mobile"], "gender": u["gender"], "ward": u["ward"],
            "role": u["role"], "designation": u["designation"], "must_change_pw": bool(u["must_change_pw"]),
            "email": u.get("email"), "email_verified": bool(u.get("email_verified_at")), "needs_email_verification": needs_verification(u),
            "gp": dict(g) if g else None}


# YKB's rule (8 Dec 2026, latest): confirming an email is optional. Nobody is ever blocked; no link is sent at sign-up.
# A citizen confirms only by opening Account and pressing "Verify my email". SP_REQUIRE_EMAIL_CONFIRMATION=1 would
# bring back the old blocking mode (not used).
REQUIRE_EMAIL_CONFIRMATION = os.environ.get("SP_REQUIRE_EMAIL_CONFIRMATION", "").strip() == "1"


def needs_verification(u) -> bool:
    """True when a citizen's email is not yet confirmed and email sending works: they must open the emailed link first."""
    return bool(REQUIRE_EMAIL_CONFIRMATION and mailer.configured() and mailer.status()["warning"] != "test_sender"
                and u["role"] == "citizen" and u.get("email") and not u.get("email_verified_at"))


def current_user(request: Request, con=Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Please sign in.")
    row = con.execute("SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
                      (token_digest(token),)).fetchone()
    if not row or row["expires_at"] < time.time() or not row["active"]:
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    if needs_verification(row) and not request.url.path.startswith("/api/auth/"):
        raise HTTPException(403, "Please confirm your email address first. Open the link we emailed you, or resend it from Account settings.")
    return row


def optional_user(request: Request, con=Depends(get_db)):
    try:
        return current_user(request, con)
    except HTTPException:
        return None


def official(user=Depends(current_user)):
    if user["role"] not in ("official", "admin"):
        raise HTTPException(403, "Only Panchayat officials can do this.")
    return user


def admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Only the administrator can do this.")
    return user


def my_gp(user) -> int:
    if not user["gp_id"]:
        raise HTTPException(409, "Choose your village panchayat first (Panchayat page).")
    return user["gp_id"]


def own_meeting(con, user, mid):
    m = con.execute("SELECT * FROM meetings WHERE id=?", (mid,)).fetchone()
    if not m or (user["role"] != "admin" and m["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Meeting not found.")
    return m


def start_session(con, request: Request, response: Response, user_id: int):
    token = new_session_token()
    now = time.time()
    con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    con.execute("INSERT INTO sessions(token_hash,user_id,created_at,expires_at,ip,user_agent) VALUES(?,?,?,?,?,?)",
                (token_digest(token), user_id, now, now + SESSION_DAYS * 86400, client_ip(request), request.headers.get("user-agent", "")[:200]))
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict", secure=is_https(request), path="/")


def name_key(name: str) -> str:
    return re.sub(r"[^a-z\u0080-￿]", "", name.lower())


def sniff(data: bytes, allow=("pdf", "docx", "doc", "jpeg", "png")):
    """Returns (kind, mime) from the file's first bytes, never from its name."""
    if len(data) > MAX_FILE:
        raise HTTPException(422, "File is larger than 4 MB.")
    if not data:
        raise HTTPException(422, "The file is empty.")
    kind = None
    if data[:5] == b"%PDF-":
        kind = ("pdf", "application/pdf")
    elif data[:4] == b"PK\x03\x04":
        try:
            if "word/document.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist():
                kind = ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        except zipfile.BadZipFile:
            pass
    elif data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        kind = ("doc", "application/msword")
    elif data[:3] == b"\xff\xd8\xff":
        kind = ("jpeg", "image/jpeg")
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        kind = ("png", "image/png")
    if not kind or kind[0] not in allow:
        raise HTTPException(422, "Upload a " + " / ".join(a.upper() for a in allow) + " file.")
    return kind


def safe_name(name: str, ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", (name or "document").rsplit(".", 1)[0])[:60].strip() or "document"
    return f"{base}.{ext}"


def download(data, name, mime):
    return RawResponse(bytes(data), media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"})


def ist_day_bounds(ts=None):
    d = datetime.fromtimestamp(ts or time.time(), IST).replace(hour=0, minute=0, second=0, microsecond=0)
    return d.timestamp(), (d + timedelta(days=1)).timestamp()


# ---------------------------------------------------------------- schemas
Gender = Literal["female", "male", "other"]


def _mobile(v):
    v = (v or "").strip()
    if not MOBILE_RE.match(v):
        raise ValueError("Enter a valid 10-digit mobile number.")
    return v


def _clean(v):
    return " ".join(str(v).split())


def _email(v):
    v = (v or "").strip().lower()
    if not EMAIL_RE.match(v):
        raise ValueError("Enter a valid email address.")
    return v


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    mobile: str
    gender: Gender
    ward: str = Field(default="", max_length=20)
    gp_id: int
    district_id: Optional[int] = None  # optional: when sent, must be the parent of gp_id
    block_id: Optional[int] = None
    email: Optional[str] = Field(default=None, max_length=254)

    @field_validator("email")
    @classmethod
    def v_email(cls, v):
        return _email(v) if v and v.strip() else None
    password: str

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("name", "ward")
    @classmethod
    def v_clean(cls, v):
        return _clean(v)


class LoginIn(BaseModel):
    mobile: str = Field(max_length=254)  # mobile number or email address
    password: str = Field(max_length=128)
    portal: Literal["citizen", "official", "admin"] = "citizen"


class PasswordIn(BaseModel):
    current: str = Field(max_length=128)
    new: str


class MeIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    ward: Optional[str] = Field(default=None, max_length=20)
    gp_id: Optional[int] = None


class GpInfoIn(BaseModel):
    head_title: str = Field(default="", max_length=60)
    head_name: str = Field(default="", max_length=80)
    head_phone: str = Field(default="", max_length=15)
    secretary_name: str = Field(default="", max_length=80)
    secretary_phone: str = Field(default="", max_length=15)
    email: str = Field(default="", max_length=100)
    office_address: str = Field(default="", max_length=200)
    office_hours: str = Field(default="", max_length=100)
    lgd_code: str = Field(default="", max_length=20)
    population: Optional[int] = Field(default=None, ge=0, le=500000)
    households: Optional[int] = Field(default=None, ge=0, le=200000)
    wards: Optional[int] = Field(default=None, ge=0, le=60)

    @field_validator("head_phone", "secretary_phone")
    @classmethod
    def phone(cls, v):
        v = v.strip()
        if v and not re.match(r"^[0-9+\- ]{6,15}$", v):
            raise ValueError("Enter a valid phone number or leave it blank.")
        return v


class MeetingIn(BaseModel):
    kind: Literal["gram", "mahila", "special"] = "gram"
    occasion: str = Field(min_length=2, max_length=80)
    venue: str = Field(min_length=2, max_length=160)
    ward: str = Field(default="", max_length=20)
    chairperson: str = Field(default="", max_length=80)
    departments: str = Field(default="", max_length=300)
    agenda_items: list[str] = Field(default_factory=list, max_length=25)
    agenda_notes: str = Field(default="", max_length=1000)
    starts_at: float
    duration_minutes: int = Field(default=120, ge=15, le=600)
    quorum: Optional[int] = Field(default=None, ge=0, le=5000)
    venue_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    venue_lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("agenda_items")
    @classmethod
    def items(cls, v):
        out = []
        for x in v:
            x = _clean(str(x).replace("|", "/"))[:160]
            if x and x not in out:
                out.append(x)
        return out


class CheckinStartIn(BaseModel):
    code: str = Field(max_length=12)


def _voter_last4(v):
    v = (v or "").strip()
    if not LAST4_RE.match(v):
        raise ValueError("Enter the last 4 digits of your voter ID (EPIC) number.")
    return v


def _ward(v):
    v = re.sub(r"\s+", " ", (v or "").strip())[:20]
    if not v:
        raise ValueError("Choose your ward.")
    return v


class CheckinIn(BaseModel):
    token: str = Field(max_length=200)
    name: str = Field(min_length=2, max_length=80)
    voter_last4: str
    ward: str = Field(max_length=20)
    gender: Gender
    mobile: str
    phone_owner: Literal["own", "family", "borrowed"]

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("name")
    @classmethod
    def v_clean(cls, v):
        return _clean(v)

    @field_validator("voter_last4")
    @classmethod
    def v_last4(cls, v):
        return _voter_last4(v)

    @field_validator("ward")
    @classmethod
    def v_ward(cls, v):
        return _ward(v)


class DeskCheckinIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    voter_last4: str
    ward: str = Field(max_length=20)
    gender: Gender
    mobile: str

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("voter_last4")
    @classmethod
    def v_last4(cls, v):
        return _voter_last4(v)

    @field_validator("ward")
    @classmethod
    def v_ward(cls, v):
        return _ward(v)


class VerifyIn(BaseModel):
    status: Literal["verified", "not_attended", "unreachable", "wrong_number", "pending"]
    note: str = Field(default="", max_length=300)


class SuggestionIn(BaseModel):
    text: str = Field(min_length=5, max_length=300)


class SuggestionPatch(BaseModel):
    status: Literal["Open", "Accepted", "Declined"]


class BudgetLineIn(BaseModel):
    year: str = Field(pattern=r"^\d{4}-\d{2}$")
    kind: Literal["receipt", "expenditure"]
    head: str = Field(min_length=2, max_length=120)
    amount: float = Field(ge=0, le=1e10)
    notes: str = Field(default="", max_length=300)


class FundIn(BaseModel):
    year: str = Field(pattern=r"^\d{4}-\d{2}$")
    scheme: str = Field(min_length=2, max_length=120)
    opening: float = Field(default=0, ge=0, le=1e10)
    received: float = Field(default=0, ge=0, le=1e10)
    spent: float = Field(default=0, ge=0, le=1e10)


class WorkIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    scheme: str = Field(default="", max_length=100)
    ward: str = Field(default="", max_length=20)
    agency: str = Field(default="", max_length=120)
    sanctioned: float = Field(default=0, ge=0, le=1e10)
    start_date: str = Field(default="", max_length=10)
    end_date: str = Field(default="", max_length=10)


class WorkPatch(BaseModel):
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    status: Optional[str] = None
    spent: Optional[float] = Field(default=None, ge=0, le=1e10)
    end_date: Optional[str] = Field(default=None, max_length=10)
    name: Optional[str] = Field(default=None, min_length=3, max_length=160)
    scheme: Optional[str] = Field(default=None, max_length=100)
    ward: Optional[str] = Field(default=None, max_length=20)
    agency: Optional[str] = Field(default=None, max_length=120)
    sanctioned: Optional[float] = Field(default=None, ge=0, le=1e10)
    start_date: Optional[str] = Field(default=None, max_length=10)


class BudgetLinePatch(BaseModel):
    head: Optional[str] = Field(default=None, min_length=2, max_length=120)
    amount: Optional[float] = Field(default=None, ge=0, le=1e10)
    notes: Optional[str] = Field(default=None, max_length=300)
    kind: Optional[Literal["receipt", "expenditure"]] = None


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class GrievanceMsgIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class GrievanceActionIn(BaseModel):
    action: Literal["accept", "reject", "progress", "funding", "assign", "resolve", "note"]
    message: str = Field(default="", max_length=2000)
    assigned_to: str = Field(default="", max_length=100)
    expected_date: str = Field(default="", max_length=10)
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    funding_amount: Optional[float] = Field(default=None, ge=0, le=1e10)
    funding_source: str = Field(default="", max_length=120)
    funding_date: str = Field(default="", max_length=10)


class GrievanceFeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)
    reopen: bool = False


class CampIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    camp_type: str
    organiser: str = Field(min_length=2, max_length=120)
    venue: str = Field(min_length=2, max_length=160)
    starts_at: float
    duration_minutes: int = Field(default=240, ge=30, le=1440)
    capacity: int = Field(ge=1, le=10000)
    services: str = Field(default="", max_length=500)
    contact_phone: str = Field(default="", max_length=15)
    notes: str = Field(default="", max_length=500)


class Person(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    age: int = Field(ge=0, le=120)
    gender: Gender
    relation: Literal["Self", "Spouse", "Son", "Daughter", "Father", "Mother", "Grandparent", "Grandchild", "Sibling", "Other relative"]

    @field_validator("name")
    @classmethod
    def v_clean(cls, v):
        return _clean(v)


class CampRegIn(BaseModel):
    people: list[Person] = Field(min_length=1, max_length=10)


class WomenActivityIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    kind: str = Field(default="", max_length=60)
    held_on: str = Field(default="", max_length=10)
    description: str = Field(default="", max_length=1000)
    participants: int = Field(default=0, ge=0, le=100000)


class WomenSchemeIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    kind: str = Field(default="", max_length=60)
    description: str = Field(default="", max_length=1000)
    eligibility: str = Field(default="", max_length=500)
    benefit: str = Field(default="", max_length=500)
    how_to_apply: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=300)

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        v = v.strip()
        if v and not re.match(r"^https?://", v):
            raise ValueError("The link must start with http:// or https://")
        return v


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    body: str = Field(default="", max_length=1500)
    meeting_id: Optional[int] = None
    email: bool = True
    sms: bool = False
    whatsapp: bool = False
    # Who gets it: this village panchayat, or (administrator only) every village panchayat of its block or district
    scope: Literal["village", "block", "district"] = "village"
    event_at: Optional[float] = Field(default=None, ge=1.5e9, le=4e9)  # when the event happens (optional)


class ShgIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    activity: str = Field(default="", max_length=160)
    members: int = Field(default=0, ge=0, le=100)
    leader: str = Field(default="", max_length=80)
    contact: str = Field(default="", max_length=15)
    formed_year: Optional[int] = Field(default=None, ge=1980, le=2100)
    bank_linked: bool = False
    products: str = Field(default="", max_length=300)


class OfficialIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    mobile: str
    gender: Gender = "other"
    gp_id: Optional[int] = None
    designation: str = Field(min_length=2, max_length=80)
    role: Literal["official", "admin"] = "official"
    password: str
    email: str = Field(default="", max_length=254)

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("email")
    @classmethod
    def v_email(cls, v):
        return _email(v) if (v or "").strip() else ""


class UserPatch(BaseModel):
    role: Optional[Literal["citizen", "official", "admin"]] = None
    active: Optional[bool] = None
    gp_id: Optional[int] = None
    designation: Optional[str] = Field(default=None, max_length=80)
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    mobile: Optional[str] = None
    email: Optional[str] = Field(default=None, max_length=254)
    ward: Optional[str] = Field(default=None, max_length=20)

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v) if v is not None else v

    @field_validator("email")
    @classmethod
    def v_email(cls, v):
        return None if v is None else (_email(v) if v.strip() else "")


# ---------------------------------------------------------------- auth
@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, con=Depends(get_db)):
    if not limiter.allow("reg:" + client_ip(request), 10, 3600):
        raise HTTPException(429, "Too many sign-ups from this network. Try again later.")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    g = gp_row(con, body.gp_id)
    if not g:
        raise HTTPException(422, "Choose your village panchayat from the list.")
    if (body.block_id is not None and body.block_id != g["block_id"]) or (body.district_id is not None and body.district_id != g["district_id"]):
        raise HTTPException(422, "The selected village panchayat does not belong to the selected block and district.")
    if con.execute("SELECT 1 FROM users WHERE mobile=?", (body.mobile,)).fetchone():
        raise HTTPException(409, "An account with this mobile number already exists. Please sign in.")
    if body.email and con.execute("SELECT 1 FROM users WHERE email=?", (body.email,)).fetchone():
        raise HTTPException(409, "An account with this email already exists. Please sign in or reset your password.")
    now = time.time()
    uid = con.execute("INSERT INTO users(name,mobile,gender,ward,role,gp_id,pw_hash,created_at,last_login,email) VALUES(?,?,?,?,'citizen',?,?,?,?,?)",
                      (body.name, body.mobile, body.gender, body.ward, body.gp_id, hash_password(body.password), now, now, body.email)).lastrowid
    con.execute("INSERT INTO user_gp_history(user_id,gp_id,ward,from_at) VALUES(?,?,?,?)", (uid, body.gp_id, body.ward, now))
    u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    audit(con, request, u, "register", mask(body.mobile))
    email_status = "not_sent" if body.email else "none"  # confirming is optional: Account → Verify my email
    start_session(con, request, response, uid)
    return {"user": public_user(con, u), "email_status": email_status}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: Response, con=Depends(get_db)):
    if not limiter.allow("login:" + client_ip(request), 20, 600):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    ident = body.mobile.strip()
    if "@" not in ident:
        ident = re.sub(r"[\s-]", "", ident)
        if len(ident) > 10 and ident.lstrip("+").startswith(("91", "0")):
            ident = ident[-10:]  # +91 98765 43210 / 098765 43210 -> 9876543210
    if "@" not in ident and ident == admin_mobile() and env_admin_password_matches(body.password):
        # The password set in Vercel (SP_ADMIN_PASSWORD) always opens the admin account and clears any lock-out.
        u = sync_admin_from_env(con, body.password)
    elif "@" in ident:
        u = con.execute("SELECT * FROM users WHERE email=?", (ident.lower(),)).fetchone()
    else:
        u = con.execute("SELECT * FROM users WHERE mobile=?", (ident,)).fetchone()
    if u and (u["deleted_at"] or not u["pw_login"]):
        u = None  # deleted accounts cannot sign in
    now = time.time()
    if u and u["locked_until"] > now:
        raise HTTPException(423, f"Account locked after repeated wrong passwords. Try again in {int((u['locked_until'] - now) // 60) + 1} minute(s).")
    if not verify_password(body.password, u["pw_hash"] if u else DUMMY_HASH) or not u:
        if u:
            failed = u["failed_logins"] + 1
            lock = now + LOCK_MINUTES * 60 if failed >= MAX_FAILED else 0
            con.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?", (0 if lock else failed, lock, u["id"]))
            audit(con, request, u, "login_failed", "locked" if lock else f"attempt {failed}")
            if lock:
                raise HTTPException(423, f"Too many wrong passwords. Account locked for {LOCK_MINUTES} minutes.")
        raise HTTPException(401, "Mobile number / email or password is incorrect.")
    if not u["active"]:
        raise HTTPException(403, "This account has been disabled. Contact the Panchayat office.")
    if body.portal in ("official", "admin") and u["role"] == "citizen":
        raise HTTPException(403, "This is the login for Panchayat officials. Please use the Citizen login.")
    if body.portal == "official" and u["role"] == "admin":
        raise HTTPException(403, "This is the login for Panchayat officials. The administrator signs in on the Administrator tab.")
    if body.portal == "admin" and u["role"] == "official":
        raise HTTPException(403, "This is the Administrator login. Panchayat officials sign in on the Panchayat officials tab.")
    if body.portal == "citizen" and u["role"] != "citizen":
        raise HTTPException(403, "This account belongs to a Panchayat official. Please use the Officials login.")
    con.execute("UPDATE users SET failed_logins=0, locked_until=0, last_login=? WHERE id=?", (now, u["id"]))
    audit(con, request, u, "login", body.portal)
    start_session(con, request, response, u["id"])
    return {"user": public_user(con, u)}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, con=Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        con.execute("DELETE FROM sessions WHERE token_hash=?", (token_digest(token),))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(current_user), con=Depends(get_db)):
    return {"user": public_user(con, user)}


@app.patch("/api/auth/me")
def update_me(body: MeIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    if body.gp_id is not None:
        if user["role"] == "official":
            raise HTTPException(403, "Officials are attached to their Panchayat by the administrator.")
        if not gp_row(con, body.gp_id):
            raise HTTPException(422, "Unknown village panchayat.")
        if body.gp_id != user["gp_id"]:
            # Keep history: old grievances, check-ins and camp registrations stay linked to the old panchayat.
            now = time.time()
            con.execute("UPDATE user_gp_history SET to_at=? WHERE user_id=? AND to_at IS NULL", (now, user["id"]))
            con.execute("INSERT INTO user_gp_history(user_id,gp_id,ward,from_at) VALUES(?,?,?,?)",
                        (user["id"], body.gp_id, _clean(body.ward) if body.ward is not None else user["ward"], now))
            audit(con, request, user, "panchayat_changed", f"{user['gp_id']} -> {body.gp_id}")
        con.execute("UPDATE users SET gp_id=? WHERE id=?", (body.gp_id, user["id"]))
    if body.name:
        con.execute("UPDATE users SET name=? WHERE id=?", (_clean(body.name), user["id"]))
    if body.ward is not None:
        con.execute("UPDATE users SET ward=? WHERE id=?", (_clean(body.ward), user["id"]))
    u = con.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    audit(con, request, u, "profile_updated")
    return {"user": public_user(con, u)}


@app.post("/api/auth/password")
def change_password(body: PasswordIn, request: Request, response: Response, user=Depends(current_user), con=Depends(get_db)):
    if not verify_password(body.current, user["pw_hash"]):
        raise HTTPException(401, "Current password is incorrect.")
    problem = password_problem(body.new)
    if problem:
        raise HTTPException(422, problem)
    if body.new == body.current:
        raise HTTPException(422, "Choose a new password that is different from the current one.")
    con.execute("UPDATE users SET pw_hash=?, must_change_pw=0 WHERE id=?", (hash_password(body.new), user["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    start_session(con, request, response, user["id"])
    audit(con, request, user, "password_changed")
    notify(user, "Your MeiKural Sabha password was changed",
           "The password for your MeiKural Sabha account was just changed and other devices were signed out.\n\n"
           "If you did not do this, reset your password at once using 'Forgot password' on the sign-in page.",
           # No SMS when an official swaps the admin's temporary password at first sign-in: nothing to warn about.
           sms_text="" if user["must_change_pw"] else "Your MeiKural Sabha password was just changed. Not you? Use 'Forgot password' at once.")
    return {"ok": True}


# ---------------------------------------------------------------- account: email, password reset, sessions
def public_url(request: Request) -> str:
    """Base URL for links in emails. Never taken from the Host header in production."""
    env = os.environ.get("SP_PUBLIC_URL", "").strip().rstrip("/")
    if env:
        return env
    prod = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
    if prod:
        return "https://" + prod
    return str(request.base_url).rstrip("/")


def new_token(con, user_id: int, purpose: str, minutes: int, data: str = "") -> str:
    tok = secrets.token_urlsafe(32)
    now = time.time()
    con.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (now - 86400,))
    con.execute("UPDATE auth_tokens SET used_at=? WHERE user_id=? AND purpose=? AND used_at IS NULL", (now, user_id, purpose))
    con.execute("INSERT INTO auth_tokens(token_hash,user_id,purpose,data,created_at,expires_at) VALUES(?,?,?,?,?,?)",
                (token_digest(tok), user_id, purpose, data, now, now + minutes * 60))
    return tok


def take_token(con, tok: str, purpose: str):
    """Single use: marks the token used and returns its row, or raises."""
    now = time.time()
    row = con.execute("SELECT * FROM auth_tokens WHERE token_hash=? AND purpose=?", (token_digest(tok or ""), purpose)).fetchone()
    if not row or row["used_at"] or row["expires_at"] < now:
        raise HTTPException(400, "This link is invalid or has expired. Please request a new one.")
    cur = con.execute("UPDATE auth_tokens SET used_at=? WHERE token_hash=? AND used_at IS NULL", (now, row["token_hash"]))
    if cur.rowcount != 1:
        raise HTTPException(400, "This link has already been used.")
    return row


def notify(user, subject: str, text: str, to: Optional[str] = None, sms_text: str = ""):
    """Best-effort security notice by email, and by SMS when sms_text is given; never blocks the action that triggered it."""
    addr = to or (user.get("email") if hasattr(user, "get") else None)
    if addr and mailer.configured():
        try:
            mailer.send(addr, subject, f"Hello {user['name']},\n\n{text}\n\n– MeiKural Sabha")
        except Exception as e:
            print(f"notify failed: {type(e).__name__}", flush=True)
    mobile = user["mobile"] if sms_text and "mobile" in user.keys() else ""
    if mobile and sms.configured():
        try:
            sms.send_one(mobile, sms_text + " – MeiKural Sabha")
        except Exception as e:
            print(f"notify sms failed: {type(e).__name__}", flush=True)


def send_verification(con, request: Request, user, email: str) -> str:
    """Returns 'sent', 'not_configured' or 'failed'."""
    if not mailer.configured():
        return "not_configured"
    tok = new_token(con, user["id"], "verify_email", VERIFY_HOURS * 60, email)
    link = f"{public_url(request)}/#verify?token={tok}"
    try:
        mailer.send(email, "Confirm your email for MeiKural Sabha",
                    f"Hello {user['name']},\n\nYour MeiKural Sabha account was created for the email address {email}.\n\n"
                    f"Confirm this address by opening the link below (valid for {VERIFY_HOURS} hours):\n{link}\n\n"
                    "If you did not create this account, ignore this email.\n\n– MeiKural Sabha")
        return "sent"
    except Exception as e:
        print(f"verification mail failed: {e}", flush=True)
        request.state.mail_error = str(e)[:300] if isinstance(e, mailer.MailFailed) else ""
        return "failed"


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ForgotIn(BaseModel):
    email: str = Field(max_length=254)


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(max_length=128)


class EmailChangeIn(BaseModel):
    email: str = Field(max_length=254)
    password: Optional[str] = Field(default=None, max_length=128)


class DeleteIn(BaseModel):
    password: Optional[str] = Field(default=None, max_length=128)
    confirm: str = Field(max_length=20)


def check_password(user, password: Optional[str]):
    """Sensitive changes need the current password."""
    if not password or not verify_password(password, user["pw_hash"]):
        raise HTTPException(401, "Current password is incorrect.")


@app.get("/api/auth/config")
def auth_config():
    ms = mailer.status()
    return {"email": mailer.configured(), "email_provider": ms["provider"], "email_from": ms["from"], "email_warning": ms["warning"],
            "sms": sms.configured(), "sms_provider": sms.status()["provider"],
            "email_fallbacks": ms.get("fallbacks", []), "sms_fallbacks": sms.status()["fallbacks"],
            "whatsapp": sms.whatsapp_configured()}


@app.get("/api/admin/messaging-check")
def admin_messaging_check(user=Depends(admin)):
    """For the admin's System status card: which email/SMS/WhatsApp variables this deployment can see (never their values)."""
    return {"vars": mailer.setup_check() + sms.setup_check(), "email_warning": mailer.status()["warning"]}


class SmsTestIn(BaseModel):
    to: str = Field(max_length=20)


@app.post("/api/admin/sms-test")
def admin_sms_test(body: SmsTestIn, request: Request, user=Depends(admin), con=Depends(get_db)):
    """Send one test SMS so the administrator sees at once whether Twilio (or the phone gateway) accepts it."""
    if not limiter.allow("smstest:" + str(user["id"]), 5, 3600):
        raise HTTPException(429, "Too many test messages. Try again later.")
    if not sms.configured():
        raise HTTPException(400, "SMS sending is not set up on this server yet.")
    nums = sms.clean_numbers([body.to])
    if not nums:
        raise HTTPException(422, "Enter a 10-digit mobile number.")
    text = "Test SMS from MeiKural Sabha. If you can read this, SMS notices and password codes work."
    if sms.status()["provider"] == "Twilio":  # follow Twilio's delivery report, so a DLT or trial block shows here
        r = sms.twilio_test(nums[0], text)
        audit(con, request, user, "sms_test", f"{nums[0]} {'ok ' + r.get('status', '') if r['ok'] else r['error'][:300]}", None)
        if not r["ok"]:
            raise HTTPException(502, r["error"])
        return {"ok": True, "provider": "Twilio", "status": r.get("status"), "fallback_reason": ""}
    if not sms.send_one(nums[0], text):
        raise HTTPException(502, sms.LAST_ERROR or "The SMS could not be sent.")
    audit(con, request, user, "sms_test", nums[0], None)
    return {"ok": True, "provider": sms.LAST_VIA, "fallback_reason": sms.FALLBACK_REASON}


class MailTestIn(BaseModel):
    to: str = Field(max_length=254)

    @field_validator("to")
    @classmethod
    def v_to(cls, v):
        return _email(v)


@app.post("/api/admin/mail-test")
def admin_mail_test(body: MailTestIn, request: Request, user=Depends(admin), con=Depends(get_db)):
    """Send one test email so the administrator sees at once whether Resend/SMTP accepts it, with the provider's own reason."""
    if not limiter.allow("mailtest:" + str(user["id"]), 10, 3600):
        raise HTTPException(429, "Too many test emails. Try again later.")
    if not mailer.configured():
        raise HTTPException(400, "Email sending is not set up on this server yet.")
    try:
        mailer.send(body.to, "MeiKural Sabha test email",
                    "This is a test email from MeiKural Sabha. If you can read it, notices to villagers can be emailed.\n\n– MeiKural Sabha")
    except mailer.MailFailed as e:
        raise HTTPException(502, str(e))
    audit(con, request, user, "mail_test", body.to, None)
    return {"ok": True, "from": mailer.status()["from"], "provider": mailer.LAST_VIA, "fallback_reason": mailer.FALLBACK_REASON}


@app.post("/api/auth/email/verify")
def verify_email(body: TokenIn, request: Request, con=Depends(get_db)):
    if not limiter.allow("verify:" + client_ip(request), 30, 3600):
        raise HTTPException(429, "Too many attempts. Try again later.")
    row = take_token(con, body.token, "verify_email")
    email = row["data"]
    clash = con.execute("SELECT id FROM users WHERE email=? AND id<>?", (email, row["user_id"])).fetchone()
    if clash:
        raise HTTPException(409, "This email address is already used by another account.")
    u = con.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
    old = u["email"]
    con.execute("UPDATE users SET email=?, email_verified_at=? WHERE id=?", (email, time.time(), row["user_id"]))
    audit(con, request, u, "email_verified", email)
    if old and old != email:
        notify(u, "Your MeiKural Sabha email was changed", f"The email for your account was changed from {old} to {email}. "
               "If you did not do this, contact the Panchayat office.", to=old)
    return {"ok": True, "email": email}


@app.post("/api/auth/email/resend")
def resend_verification(request: Request, user=Depends(current_user), con=Depends(get_db)):
    if not limiter.allow("resend:" + str(user["id"]), 3, 3600):
        raise HTTPException(429, "You can resend the email 3 times an hour. Check your spam folder.")
    pending = con.execute("SELECT data FROM auth_tokens WHERE user_id=? AND purpose='verify_email' AND used_at IS NULL ORDER BY created_at DESC",
                          (user["id"],)).fetchone()
    email = (pending and pending["data"]) or (user["email"] if not user["email_verified_at"] else None)
    if not email:
        raise HTTPException(409, "Your email address is already confirmed.")
    status = send_verification(con, request, user, email)
    if status == "not_configured":
        raise HTTPException(503, "Email sending is not configured on this server yet.")
    if status == "failed":
        why = getattr(request.state, "mail_error", "")
        raise HTTPException(502, "The email could not be sent." + (f" {why}" if why else " Please try again later."))
    return {"ok": True, "email": email}


@app.post("/api/auth/email/change")
def change_email(body: EmailChangeIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    try:
        email = _email(body.email)
    except ValueError as e:
        raise HTTPException(422, str(e))
    check_password(user, body.password)
    if con.execute("SELECT 1 FROM users WHERE email=? AND id<>?", (email, user["id"])).fetchone():
        raise HTTPException(409, "This email address is already used by another account.")
    if not mailer.configured():
        raise HTTPException(503, "Email sending is not configured on this server yet.")
    if not user["email"]:  # first email on an older mobile-only account: store it now, unverified
        con.execute("UPDATE users SET email=? WHERE id=?", (email, user["id"]))
    status = send_verification(con, request, user, email)
    if status != "sent":
        raise HTTPException(502, "The confirmation email could not be sent. Please try again later.")
    audit(con, request, user, "email_change_requested", email)
    return {"ok": True, "pending_email": email}


@app.post("/api/auth/password/forgot")
def forgot_password(body: ForgotIn, request: Request, con=Depends(get_db)):
    """Always answers the same way, so it cannot be used to find out which emails have accounts."""
    if not limiter.allow("forgot:" + client_ip(request), 5, 900):
        raise HTTPException(429, "Too many requests. Try again in a few minutes.")
    if not mailer.configured():
        raise HTTPException(503, "Password reset by email is not available on this server yet. Contact the Panchayat office.")
    generic = {"ok": True, "message": "If an account uses this email, a reset code and link have been sent."}
    email = (body.email or "").strip().lower()
    if not EMAIL_RE.match(email) or not limiter.allow("forgot-addr:" + email, 3, 3600):
        return generic
    u = con.execute("SELECT * FROM users WHERE email=? AND active=1 AND deleted_at IS NULL", (email,)).fetchone()
    if u:
        tok = new_token(con, u["id"], "reset_password", RESET_MINUTES)
        code = new_reset_code(con, u["id"])
        try:
            mailer.send(email, f"{code} is your MeiKural Sabha password reset code",
                        f"Hello {u['name']},\n\nSomeone asked to reset the password for the MeiKural Sabha account using {email}.\n\n"
                        f"Your reset code is {code} (valid {OTP_MINUTES} minutes). Type it on the 'Forgot password' page.\n\n"
                        f"Or open this link within {RESET_MINUTES} minutes to choose a new password (it works once):\n"
                        f"{public_url(request)}/#reset?token={tok}\n\nIf this was not you, ignore this email; your password is unchanged. "
                        "Never share the code with anyone.\n\n– MeiKural Sabha")
            audit(con, request, u, "password_reset_requested")
        except Exception as e:
            print(f"reset mail failed: {e}", flush=True)
            audit(con, request, u, "password_reset_email_failed", str(e)[:400])  # the admin sees why in the audit log
    return generic


@app.post("/api/auth/password/reset")
def reset_password(body: ResetIn, request: Request, con=Depends(get_db)):
    if not limiter.allow("reset:" + client_ip(request), 20, 3600):
        raise HTTPException(429, "Too many attempts. Try again later.")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    row = take_token(con, body.token, "reset_password")
    u = con.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
    if not u or not u["active"] or u["deleted_at"]:
        raise HTTPException(400, "This account is not active.")
    # The reset link proved ownership of the email, so it is also confirmed.
    con.execute("UPDATE users SET pw_hash=?, pw_login=1, must_change_pw=0, failed_logins=0, locked_until=0, "
                "email_verified_at=COALESCE(email_verified_at, ?) WHERE id=?", (hash_password(body.password), time.time(), u["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    audit(con, request, u, "password_reset")
    notify(u, "Your MeiKural Sabha password was reset", "Your password was reset and all devices were signed out. "
           "If you did not do this, contact the Panchayat office.",
           sms_text="Your MeiKural Sabha password was reset. Not you? Contact the Panchayat office.")
    return {"ok": True}


# Password reset by a code sent in an SMS (Twilio, or the free phone gateway), for accounts with only a mobile number.
OTP_MINUTES, OTP_TRIES = 10, 5


class ForgotSmsIn(BaseModel):
    mobile: str = Field(max_length=20)


class ResetOtpIn(BaseModel):
    mobile: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=254)
    code: str = Field(min_length=6, max_length=6)
    password: str = Field(max_length=128)


def _otp_digest(uid: int, salt: str, code: str) -> str:
    return token_digest(f"otp:{uid}:{salt}:{code}")


def new_reset_code(con, uid: int) -> str:
    """A fresh 6-digit password reset code (sent by SMS or email). Earlier unused codes stop working; an emailed link stays."""
    code, salt, now = f"{secrets.randbelow(10**6):06d}", secrets.token_hex(8), time.time()
    con.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (now - 86400,))
    con.execute("UPDATE auth_tokens SET used_at=? WHERE user_id=? AND purpose='reset_password' AND used_at IS NULL "
                "AND data LIKE 'sms_otp|%'", (now, uid))
    con.execute("INSERT INTO auth_tokens(token_hash,user_id,purpose,data,created_at,expires_at) VALUES(?,?,?,?,?,?)",
                (_otp_digest(uid, salt, code), uid, "reset_password", f"sms_otp|{salt}|0", now, now + OTP_MINUTES * 60))
    return code


@app.post("/api/auth/password/forgot-sms")
def forgot_password_sms(body: ForgotSmsIn, request: Request, con=Depends(get_db)):
    """Texts a 6-digit code. Always answers the same way, so it cannot be used to find out which numbers have accounts."""
    if not limiter.allow("forgot-sms:" + client_ip(request), 5, 900):
        raise HTTPException(429, "Too many requests. Try again in a few minutes.")
    if not sms.configured():
        raise HTTPException(503, "Password reset by SMS is not available on this server yet. Contact the Panchayat office.")
    generic = {"ok": True, "minutes": OTP_MINUTES,
               "message": f"If an account uses this mobile number, a 6-digit code has been sent by SMS. It is valid for {OTP_MINUTES} minutes."}
    mobile = re.sub(r"\D", "", body.mobile or "")[-10:]
    if not MOBILE_RE.match(mobile) or not limiter.allow("forgot-sms-num:" + mobile, 3, 3600):
        return generic
    u = con.execute("SELECT * FROM users WHERE mobile=? AND active=1 AND deleted_at IS NULL", (mobile,)).fetchone()
    if u:
        code = new_reset_code(con, u["id"])
        try:
            if sms.send_one(mobile, f"{code} is your MeiKural Sabha password reset code. Valid {OTP_MINUTES} min. "
                                    "Do not share it with anyone."):
                audit(con, request, u, "password_reset_sms_requested", f"via {sms.LAST_VIA}")
            else:
                print(f"reset sms failed: {sms.LAST_ERROR}", flush=True)
                audit(con, request, u, "password_reset_sms_failed", sms.LAST_ERROR[:400])  # the admin sees why in the audit log
        except Exception as e:
            print(f"reset sms failed: {type(e).__name__}", flush=True)
    return generic


@app.post("/api/auth/password/reset-otp")
def reset_password_otp(body: ResetOtpIn, request: Request, con=Depends(get_db)):
    if not limiter.allow("reset-otp:" + client_ip(request), 20, 3600):
        raise HTTPException(429, "Too many attempts. Try again later.")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    bad = HTTPException(400, "The code is wrong or has expired. Please request a new one.")
    mobile, email = re.sub(r"\D", "", body.mobile or "")[-10:], (body.email or "").strip().lower()
    if email and EMAIL_RE.match(email):
        u = con.execute("SELECT * FROM users WHERE email=? AND active=1 AND deleted_at IS NULL", (email,)).fetchone()
    else:
        u = con.execute("SELECT * FROM users WHERE mobile=? AND active=1 AND deleted_at IS NULL", (mobile,)).fetchone() \
            if MOBILE_RE.match(mobile) else None
    now = time.time()
    row = u and con.execute("SELECT * FROM auth_tokens WHERE user_id=? AND purpose='reset_password' AND used_at IS NULL "
                            "AND expires_at>=? AND data LIKE 'sms_otp|%' ORDER BY created_at DESC", (u["id"], now)).fetchone()
    if not row:
        raise bad
    _, salt, tries = row["data"].split("|")
    if int(tries) >= OTP_TRIES:  # a wrong code five times ends this code, so it cannot be guessed
        con.execute("UPDATE auth_tokens SET used_at=? WHERE token_hash=?", (now, row["token_hash"]))
        raise bad
    if not hmac.compare_digest(row["token_hash"], _otp_digest(u["id"], salt, (body.code or "").strip())):
        con.execute("UPDATE auth_tokens SET data=? WHERE token_hash=?", (f"sms_otp|{salt}|{int(tries) + 1}", row["token_hash"]))
        raise bad
    cur = con.execute("UPDATE auth_tokens SET used_at=? WHERE token_hash=? AND used_at IS NULL", (now, row["token_hash"]))
    if cur.rowcount != 1:
        raise bad
    # A code that arrived by email also proves the email address, so it counts as confirmed.
    con.execute("UPDATE users SET pw_hash=?, pw_login=1, must_change_pw=0, failed_logins=0, locked_until=0"
                + (", email_verified_at=COALESCE(email_verified_at, ?)" if email else "") + " WHERE id=?",
                (hash_password(body.password), now, u["id"]) if email else (hash_password(body.password), u["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    audit(con, request, u, "password_reset", "by emailed code" if email else "by SMS code")
    notify(u, "Your MeiKural Sabha password was reset", "Your password was reset with a one-time code, and all "
           "devices were signed out. If you did not do this, contact the Panchayat office.")
    return {"ok": True}


@app.get("/api/auth/sessions")
def list_sessions(request: Request, user=Depends(current_user), con=Depends(get_db)):
    mine = token_digest(request.cookies.get(COOKIE, ""))
    rows = con.execute("SELECT token_hash, created_at, expires_at, ip, user_agent FROM sessions WHERE user_id=? AND expires_at>? ORDER BY created_at DESC",
                       (user["id"], time.time())).fetchall()
    return {"sessions": [{"id": r["token_hash"][:16], "created_at": r["created_at"], "expires_at": r["expires_at"],
                          "ip": r["ip"], "device": (r["user_agent"] or "")[:120], "current": r["token_hash"] == mine} for r in rows]}


@app.post("/api/auth/sessions/revoke-others")
def revoke_other_sessions(request: Request, user=Depends(current_user), con=Depends(get_db)):
    mine = token_digest(request.cookies.get(COOKIE, ""))
    n = con.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (user["id"], mine)).rowcount
    audit(con, request, user, "sessions_revoked", str(n))
    return {"ok": True, "signed_out": n}


@app.delete("/api/auth/sessions/{sid}")
def revoke_session(sid: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
    if not re.fullmatch(r"[0-9a-f]{16}", sid):
        raise HTTPException(404, "Session not found.")
    n = con.execute("DELETE FROM sessions WHERE user_id=? AND token_hash LIKE ?", (user["id"], sid + "%")).rowcount
    return {"ok": bool(n)}


@app.get("/api/auth/panchayat-history")
def panchayat_history(user=Depends(current_user), con=Depends(get_db)):
    rows = con.execute("SELECT h.gp_id, h.ward, h.from_at, h.to_at, g.name, g.block, g.district FROM user_gp_history h "
                       "LEFT JOIN gps g ON g.id=h.gp_id WHERE h.user_id=? ORDER BY h.from_at DESC", (user["id"],)).fetchall()
    return {"history": [dict(r) for r in rows]}


@app.post("/api/auth/delete")
def delete_account(body: DeleteIn, request: Request, response: Response, user=Depends(current_user), con=Depends(get_db)):
    """Citizens can delete their own account. Personal details are erased; grievances and attendance records stay
    (they belong to the Panchayat's public record) but are no longer linked to a name, phone or email."""
    if user["role"] != "citizen":
        raise HTTPException(403, "Official and administrator accounts are closed by the administrator.")
    if body.confirm != "DELETE":
        raise HTTPException(422, "Type DELETE to confirm.")
    check_password(user, body.password)
    email = user["email"]
    hrm_store.delete_all(con, user["id"])  # the citizen's own medical records go with the account
    con.execute("UPDATE users SET name='Deleted user', mobile=?, email=NULL, email_verified_at=NULL, google_sub=NULL, "
                "pw_hash=?, pw_login=0, active=0, ward='', deleted_at=? WHERE id=?",
                (f"deleted-{user['id']}", hash_password(secrets.token_hex(16)), time.time(), user["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    con.execute("DELETE FROM auth_tokens WHERE user_id=?", (user["id"],))
    audit(con, request, user, "account_deleted")
    response.delete_cookie(COOKIE, path="/")
    if email:
        notify(user, "Your MeiKural Sabha account was deleted", "Your account and personal details were deleted as you asked.", to=email)
    return {"ok": True}



# ---------------------------------------------------------------- PAI directory (public)
_META_CACHE = {"at": 0.0, "v": None}


def pai_meta(con):
    """Source, retrieval date, which PAI rounds the scores are (latest / previous) and whether PAI 3.0 scores are out.
    Kept in memory for 10 minutes (it changes only when a new PAI data file is deployed)."""
    if _META_CACHE["v"] is not None and time.time() - _META_CACHE["at"] < 600:
        return json.loads(_META_CACHE["v"])
    v = _pai_meta_db(con)
    if v is not None:
        _META_CACHE.update(at=time.time(), v=json.dumps(v))
    return v


def _pai_meta_db(con):
    row = con.execute("SELECT value FROM settings WHERE key='pai_meta'").fetchone()
    if not row:
        return None
    m = json.loads(row["value"])
    m.setdefault("latest", {"name": "PAI 2.0", "year": "2023-24"})  # stored before rounds were recorded
    m.setdefault("previous", {"name": "PAI 1.0", "year": "2022-23"})
    m["pai3"] = dict(db.PAI3_STATUS, published=bool(m.get("latest") and m["latest"].get("year") == db.PAI3_STATUS["year"]))
    return m


def pai_labels(con):
    """("PAI 2.0 (2023-24)", "PAI 1.0 (2022-23)", latest year, previous year) for reports."""
    m = pai_meta(con) or {}
    la, pr = m.get("latest") or {"name": "PAI 2.0", "year": "2023-24"}, m.get("previous") or {"name": "PAI 1.0", "year": "2022-23"}
    return f"{la['name']} ({la['year']})", f"{pr['name']} ({pr['year']})", la["year"], pr["year"]


def themes_of(raw):
    if not raw:
        return None
    t = json.loads(raw)
    return [{"theme": THEMES[i], "score": s, "grade": g} for i, (s, g) in enumerate(t)]


LOCATIONS_MISSING = ("Location data is not loaded on this server (backend/data/pai_*.json.gz was not deployed). "
                     "The administrator must redeploy with the data file included.")


def location_counts(con):
    r = con.execute("SELECT COUNT(DISTINCT district_id) d, COUNT(DISTINCT block_id) b, COUNT(*) g FROM gps").fetchone()
    return {"districts": int(r["d"] or 0), "blocks": int(r["b"] or 0), "gram_panchayats": int(r["g"] or 0)}


# The village directory never changes while the server runs (it is loaded once from backend/data/pai_*.json.gz), so
# the lists are kept in memory after the first request and the browser and Vercel's CDN may keep them too: a district,
# block or village list then arrives in milliseconds without waking the database. Errors are never cached.
_LOC_CACHE: dict = {}
_LOC_LOCK = threading.Lock()


def _loc_headers():
    if db.IS_PG:  # the real database: ids are permanent, so the CDN may serve them for a day (and refresh in the background)
        return {"Cache-Control": "public, max-age=3600, s-maxage=86400, stale-while-revalidate=604800"}
    return {"Cache-Control": "public, max-age=300"}  # temporary copy (no database yet): keep it short


def _loc(key, build):
    body = _LOC_CACHE.get(key)
    if body is None:
        ensure_ready()
        con = db.connect()
        try:
            body = json.dumps(build(con), separators=(",", ":"), ensure_ascii=False).encode()
        finally:
            con.close()
        with _LOC_LOCK:
            if len(_LOC_CACHE) > 3000:  # searches are open-ended; keep memory bounded
                _LOC_CACHE.clear()
            _LOC_CACHE[key] = body
    return RawResponse(body, media_type="application/json", headers=_loc_headers())


def _avg(v):
    return round(float(v), 2) if v is not None else None


@app.get("/api/pai/districts")
def pai_districts():
    def build(con):
        if not con.execute("SELECT 1 FROM gps LIMIT 1").fetchone():
            raise HTTPException(503, LOCATIONS_MISSING)
        rows = con.execute("SELECT district_id id, district name, COUNT(*) gps, AVG(pai2) avg2, AVG(pai1) avg1 FROM gps "
                           "GROUP BY district_id, district ORDER BY district").fetchall()
        return {"districts": [dict(r, avg2=_avg(r["avg2"]), avg1=_avg(r["avg1"])) for r in rows], "meta": pai_meta(con)}
    return _loc("d", build)


@app.get("/api/pai/blocks")
def pai_blocks(district_id: int):
    def build(con):
        rows = con.execute("SELECT block_id id, block name, COUNT(*) gps, AVG(pai2) avg2, AVG(pai1) avg1 FROM gps WHERE district_id=? "
                           "GROUP BY block_id, block ORDER BY block", (district_id,)).fetchall()
        if not rows:
            raise HTTPException(404, "District not found.")
        return {"blocks": [dict(r, avg2=_avg(r["avg2"]), avg1=_avg(r["avg1"])) for r in rows]}
    return _loc(("b", district_id), build)


@app.get("/api/pai/gps")
def pai_gps(block_id: int, district_id: Optional[int] = None):
    def build(con):
        rows = con.execute("SELECT id, name, pai2, pai1, pai2_themes, district_id FROM gps WHERE block_id=? ORDER BY name",
                           (block_id,)).fetchall()
        if not rows or (district_id is not None and rows[0]["district_id"] != district_id):
            raise HTTPException(404, "Block not found in the selected district.")
        out = []
        for r in rows:
            t = json.loads(r["pai2_themes"]) if r["pai2_themes"] else None
            out.append({"id": r["id"], "name": r["name"], "pai2": r["pai2"], "pai1": r["pai1"], "grade": grade_of(r["pai2"]),
                        "governance": t[7][0] if t else None})
        return {"gps": out}
    return _loc(("g", block_id, district_id), build)


@app.get("/api/pai/search")
def pai_search(q: str):
    q = q.strip().lower()
    if len(q) < 2:
        return {"gps": []}
    return _loc(("s", q[:60]), lambda con: {"gps": [dict(r) for r in con.execute(
        "SELECT id, name, block, district, pai2 FROM gps WHERE LOWER(name) LIKE ? ORDER BY name LIMIT 30",
        (f"%{q[:60]}%",)).fetchall()]})


def _avg_themes(con, where, args):
    rows = con.execute(f"SELECT pai2_themes FROM gps WHERE {where} AND pai2_themes IS NOT NULL", args).fetchall()
    if not rows:
        return None
    sums, n = [0.0] * 9, [0] * 9
    for r in rows:
        for i, (s, _) in enumerate(json.loads(r["pai2_themes"])):
            if s is not None:
                sums[i] += s
                n[i] += 1
    return [round(sums[i] / n[i], 2) if n[i] else None for i in range(9)]


_GROUP_CACHE: dict = {}


def _group_stats(con, kind, gid):
    """PAI scores of one block / district / the state, kept in memory (the directory never changes while the server runs):
    sorted scores for ranks, the average, and the theme averages. One query per group per server start instead of 11 per page."""
    import bisect  # noqa: F401  (used by callers through the sorted list)
    k = (kind, gid)
    st = _GROUP_CACHE.get(k)
    if st is not None:
        return st
    col = {"block": "block_id", "district": "district_id", "state": "state"}[kind]
    rows = con.execute(f"SELECT pai2{', pai2_themes' if kind != 'state' else ''} FROM gps WHERE {col}=?", (gid,)).fetchall()
    scores = sorted(float(r["pai2"]) for r in rows if r["pai2"] is not None)
    tav = None
    if kind != "state":
        sums, n = [0.0] * 9, [0] * 9
        for r in rows:
            if r["pai2_themes"]:
                for i, (sc, _) in enumerate(json.loads(r["pai2_themes"])):
                    if sc is not None:
                        sums[i] += sc
                        n[i] += 1
        tav = [round(sums[i] / n[i], 2) if n[i] else None for i in range(9)] if any(n) else None
    st = {"scores": scores, "avg": round(sum(scores) / len(scores), 2) if scores else None, "themes": tav}
    if len(_GROUP_CACHE) > 2000:
        _GROUP_CACHE.clear()
    _GROUP_CACHE[k] = st
    return st


def _rank_in(st, score):
    import bisect
    return {"rank": len(st["scores"]) - bisect.bisect_right(st["scores"], score) + 1, "of": len(st["scores"]), "avg": st["avg"]}


@app.get("/api/pai/gp/{gp_id}")
def pai_gp(gp_id: int, con=Depends(get_db)):
    g = con.execute("SELECT * FROM gps WHERE id=?", (gp_id,)).fetchone()
    if not g:
        raise HTTPException(404, "Village panchayat not found.")
    blk, dst = _group_stats(con, "block", g["block_id"]), _group_stats(con, "district", g["district_id"])
    rank = {}
    if g["pai2"] is not None:
        rank = {"block": _rank_in(blk, g["pai2"]), "district": _rank_in(dst, g["pai2"]), "state": _rank_in(_group_stats(con, "state", g["state"]), g["pai2"])}
    info = con.execute("SELECT * FROM gp_info WHERE gp_id=?", (gp_id,)).fetchone()
    info = {k: info[k] for k in info.keys() if k not in ("gp_id", "updated_by")} if info else None
    labels = pai_labels(con)
    return {"gp": {k: g[k] for k in ("id", "name", "block", "district", "state", "block_id", "district_id")},
            "pai2": {"year": labels[2], "label": labels[0], "overall": g["pai2"], "grade": grade_of(g["pai2"]), "themes": themes_of(g["pai2_themes"])},
            "pai1": {"year": labels[3], "label": labels[1], "overall": g["pai1"], "grade": grade_of(g["pai1"]), "themes": themes_of(g["pai1_themes"])},
            "rank": rank, "block_theme_avg": blk["themes"], "district_theme_avg": dst["themes"],
            "info": info, "quorum": db.quorum_for(info["population"]) if info and info.get("population") else None,
            "officials": [dict(r) for r in con.execute("SELECT name, designation FROM users WHERE gp_id=? AND role='official' AND active=1 ORDER BY name", (gp_id,))],
            "meta": pai_meta(con)}


def _fmt_d(ts):
    return datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d") if ts else ""


def _activity_by_gp(con, where, args):
    """Site activity per village panchayat (counts only, no personal details), for the downloadable reports."""
    ids = [r[0] for r in con.execute(f"SELECT id FROM gps WHERE {where}", args)]
    out = {i: {} for i in ids}
    if not ids:
        return out
    scope = f"gp_id IN (SELECT id FROM gps WHERE {where})"
    q = [
        ("meetings_held", f"SELECT gp_id, COUNT(*) n FROM meetings WHERE {scope} AND starts_at<=? GROUP BY gp_id", args + (time.time(),)),
        ("gram_sabhas", f"SELECT gp_id, COUNT(*) n FROM meetings WHERE {scope} AND kind='gram' AND starts_at<=? GROUP BY gp_id", args + (time.time(),)),
        ("mahila_sabhas", f"SELECT gp_id, COUNT(*) n FROM meetings WHERE {scope} AND kind='mahila' AND starts_at<=? GROUP BY gp_id", args + (time.time(),)),
        ("attendance", f"SELECT m.gp_id, COUNT(*) n FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.{scope} "
                       "AND c.verify_status<>'not_attended' GROUP BY m.gp_id", args),
        ("women_attendance", f"SELECT m.gp_id, COUNT(*) n FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.{scope} "
                             "AND c.verify_status<>'not_attended' AND c.gender='female' GROUP BY m.gp_id", args),
        ("resolutions", f"SELECT m.gp_id, COUNT(*) n FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE m.{scope} GROUP BY m.gp_id", args),
        ("works", f"SELECT gp_id, COUNT(*) n FROM works WHERE {scope} GROUP BY gp_id", args),
        ("works_completed", f"SELECT gp_id, COUNT(*) n FROM works WHERE {scope} AND status='Completed' GROUP BY gp_id", args),
        ("works_sanctioned_rs", f"SELECT gp_id, SUM(sanctioned) n FROM works WHERE {scope} GROUP BY gp_id", args),
        ("works_spent_rs", f"SELECT gp_id, SUM(spent) n FROM works WHERE {scope} GROUP BY gp_id", args),
        ("grievances", f"SELECT gp_id, COUNT(*) n FROM grievances WHERE {scope} GROUP BY gp_id", args),
        ("grievances_resolved", f"SELECT gp_id, COUNT(*) n FROM grievances WHERE {scope} AND status='Resolved' GROUP BY gp_id", args),
        ("health_camps", f"SELECT gp_id, COUNT(*) n FROM camps WHERE {scope} AND cancelled=0 GROUP BY gp_id", args),
        ("shgs", f"SELECT gp_id, COUNT(*) n FROM shgs WHERE {scope} GROUP BY gp_id", args),
        ("registered_citizens", f"SELECT gp_id, COUNT(*) n FROM users WHERE {scope} AND role='citizen' AND active=1 GROUP BY gp_id", args),
    ]
    for key, sql, a in q:
        for r in con.execute(sql, a):
            if r["gp_id"] in out:
                out[r["gp_id"]][key] = round(float(r["n"]), 2) if key.endswith("_rs") else int(r["n"])
    return out


ACTIVITY_COLS = ["registered_citizens", "meetings_held", "gram_sabhas", "mahila_sabhas", "attendance", "women_attendance", "resolutions",
                 "works", "works_completed", "works_sanctioned_rs", "works_spent_rs", "grievances", "grievances_resolved", "health_camps", "shgs"]


def _ranks(con):
    """PAI 2.0 rank of every scored village panchayat in its block, district and the state."""
    rows = con.execute("SELECT id, block_id, district_id, state, pai2 FROM gps WHERE pai2 IS NOT NULL").fetchall()
    out = {}
    for key, col in (("block", "block_id"), ("district", "district_id"), ("state", "state")):
        groups = {}
        for r in rows:
            groups.setdefault(r[col], []).append(r)
        for g in groups.values():
            g.sort(key=lambda r: -r["pai2"])
            for i, r in enumerate(g):
                above = i
                while above > 0 and g[above - 1]["pai2"] == r["pai2"]:
                    above -= 1
                out.setdefault(r["id"], {})[key] = (above + 1, len(g))
    return out


def _gp_report(con, g, meta):
    """Everything the site holds about one village panchayat, section by section (opens in Excel or Google Sheets)."""
    S = []
    add = S.append
    gid = g["id"]
    add(["MeiKural Sabha – village panchayat report"])
    add(["Village panchayat", g["name"]]); add(["Block", g["block"]]); add(["District", g["district"]]); add(["State", g["state"]])
    add(["Report generated", datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")])
    add(["PAI source", meta.get("source", ""), "retrieved on", meta.get("fetched_at", "")])
    add([])
    add(["PANCHAYAT PROFILE"])
    info = con.execute("SELECT * FROM gp_info WHERE gp_id=?", (gid,)).fetchone()
    add(["District LGD code", g["district_id"]]); add(["Block LGD code", g["block_id"]])
    labels = [("lgd_code", "Village panchayat LGD code"), ("head_title", "Head title"), ("head_name", "President / head"),
              ("secretary_name", "Panchayat secretary"), ("office_address", "Office address"), ("office_hours", "Office hours"),
              ("email", "Office email"), ("population", "Population"), ("households", "Households"), ("wards", "Wards")]
    for k, lab in labels:
        v = info[k] if info else None
        add([lab, "" if v in (None, "") else v] + ([] if v not in (None, "") else ["not entered yet by the panchayat"]))
    if info and info["population"]:
        add(["Gram Sabha quorum (from population)", db.quorum_for(info["population"])])
    add([])
    add(["PANCHAYAT ADVANCEMENT INDEX (PAI)"])
    rk = _ranks(con).get(gid, {})
    L2, L1 = pai_labels(con)[:2]
    if not (meta.get("pai3") or {}).get("published"):
        add(["PAI 3.0 (2025-26)", "not published yet by the Ministry of Panchayati Raj (launched 4 Dec 2026; data entry and validation under way)"])
    add([f"Overall {L2}", "" if g["pai2"] is None else g["pai2"], (grade_of(g["pai2"]) or {}).get("grade", "")])
    add([f"Overall {L1}", "" if g["pai1"] is None else g["pai1"], (grade_of(g["pai1"]) or {}).get("grade", "")])
    for key, lab in (("block", "Rank in block"), ("district", "Rank in district"), ("state", "Rank in state")):
        if key in rk:
            add([lab, rk[key][0], "of", rk[key][1]])
    add([])
    bavg = _avg_themes(con, "block_id=?", (g["block_id"],)) or [None] * 9
    davg = _avg_themes(con, "district_id=?", (g["district_id"],)) or [None] * 9
    savg = _avg_themes(con, "state=?", (g["state"],)) or [None] * 9
    t2 = json.loads(g["pai2_themes"]) if g["pai2_themes"] else [[None, None]] * 9
    t1 = json.loads(g["pai1_themes"]) if g["pai1_themes"] else [[None, None]] * 9
    add(["Theme", f"{L2} score", "Grade", "Block average", "District average", "State average", f"{L1} score", "Change"])
    for i, th in enumerate(THEMES):
        s2, s1 = t2[i][0], t1[i][0]
        add([f"{i + 1}. {th}", "" if s2 is None else s2, (grade_of(s2) or {}).get("grade", ""), bavg[i] if bavg[i] is not None else "",
             davg[i] if davg[i] is not None else "", savg[i] if savg[i] is not None else "", "" if s1 is None else s1,
             "" if s1 is None or s2 is None else round(s2 - s1, 2)])
    add([])

    def section(title, head, sql, args, fmt, empty="None recorded on this website yet."):
        add([title])
        rows = con.execute(sql, args).fetchall()
        add(head)
        for r in rows:
            add(fmt(r))
        if not rows:
            add([empty])
        add([])

    section("OFFICIALS ON THIS WEBSITE", ["Name", "Designation"],
            "SELECT name, designation FROM users WHERE gp_id=? AND role='official' AND active=1 ORDER BY name", (gid,),
            lambda r: [r["name"], r["designation"]])
    section("GRAM SABHA, MAHILA SABHA AND SPECIAL MEETINGS",
            ["Date", "Type", "Title", "Occasion", "Venue", "Chairperson", "Quorum needed", "Attendance", "Women", "Quorum met", "Minutes recorded"],
            "SELECT m.*, (SELECT COUNT(*) FROM checkins c WHERE c.meeting_id=m.id AND c.verify_status<>'not_attended') att, "
            "(SELECT COUNT(*) FROM checkins c WHERE c.meeting_id=m.id AND c.verify_status<>'not_attended' AND c.gender='female') wom "
            "FROM meetings m WHERE m.gp_id=? ORDER BY m.starts_at DESC", (gid,),
            lambda r: [_fmt_d(r["starts_at"]), {"gram": "Grama Sabha", "mahila": "Mahila Sabha", "special": "Special"}.get(r["kind"], r["kind"]),
                       r["title"], r["occasion"], r["venue"], r["chairperson"], r["quorum"], r["att"], r["wom"],
                       ("Yes" if r["att"] >= r["quorum"] else "No") if r["quorum"] and r["starts_at"] <= time.time() else "",
                       "Yes" if (r["mom_text"] or r["mom_name"]) else "No"])
    section("RESOLUTIONS", ["Meeting date", "Number", "Subject", "Decision", "Votes for", "Against", "Abstain", "Implementation", "Version"],
            "SELECT r.*, m.starts_at FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE m.gp_id=? ORDER BY m.starts_at DESC, r.number", (gid,),
            lambda r: [_fmt_d(r["starts_at"]), r["number"], r["subject"], r["decision"], r["votes_for"] if r["votes_for"] is not None else "",
                       r["votes_against"] if r["votes_against"] is not None else "", r["votes_abstain"] if r["votes_abstain"] is not None else "",
                       r["impl_status"], r["version"]])
    section("BUDGET (RECEIPTS AND EXPENDITURE)", ["Year", "Type", "Head", "Amount (Rs)", "Notes"],
            "SELECT * FROM budget_lines WHERE gp_id=? ORDER BY year DESC, kind DESC, head", (gid,),
            lambda r: [r["year"], r["kind"].title(), r["head"], r["amount"], r["notes"]])
    section("SCHEME FUNDS", ["Year", "Scheme", "Opening (Rs)", "Received (Rs)", "Spent (Rs)", "Balance (Rs)"],
            "SELECT * FROM scheme_funds WHERE gp_id=? ORDER BY year DESC, scheme", (gid,),
            lambda r: [r["year"], r["scheme"], r["opening"], r["received"], r["spent"], round(r["opening"] + r["received"] - r["spent"], 2)])
    section("WORKS AND SOCIAL AUDIT",
            ["Work", "Scheme", "Ward", "Agency", "Sanctioned (Rs)", "Spent (Rs)", "Progress %", "Status", "Start", "End", "Citizen rating (avg of 5)", "Ratings"],
            "SELECT w.*, (SELECT AVG(rating) FROM work_feedback f WHERE f.work_id=w.id) avg_r, "
            "(SELECT COUNT(*) FROM work_feedback f WHERE f.work_id=w.id) n_r FROM works w WHERE w.gp_id=? ORDER BY w.updated_at DESC", (gid,),
            lambda r: [r["name"], r["scheme"], r["ward"], r["agency"], r["sanctioned"], r["spent"], r["progress"], r["status"], r["start_date"],
                       r["end_date"], round(float(r["avg_r"]), 1) if r["avg_r"] is not None else "", r["n_r"]])
    section("GRIEVANCES (COUNTS ONLY, NO NAMES)", ["Category", "Status", "Number"],
            "SELECT category, status, COUNT(*) n FROM grievances WHERE gp_id=? GROUP BY category, status ORDER BY category, status", (gid,),
            lambda r: [r["category"], r["status"], r["n"]])
    section("HEALTH CAMPS", ["Date", "Camp", "Type", "Organiser", "Venue", "Capacity", "Registered", "Attended", "Cancelled"],
            "SELECT c.*, (SELECT COUNT(*) FROM camp_regs x WHERE x.camp_id=c.id) reg, "
            "(SELECT COUNT(*) FROM camp_regs x WHERE x.camp_id=c.id AND x.attended=1) att FROM camps c WHERE c.gp_id=? ORDER BY c.starts_at DESC", (gid,),
            lambda r: [_fmt_d(r["starts_at"]), r["title"], r["camp_type"], r["organiser"], r["venue"], r["capacity"], r["reg"], r["att"],
                       "Yes" if r["cancelled"] else "No"])
    section("SELF-HELP GROUPS", ["Name", "Activity", "Members", "Formed", "Bank linked", "Products"],
            "SELECT * FROM shgs WHERE gp_id=? ORDER BY name", (gid,),
            lambda r: [r["name"], r["activity"], r["members"], r["formed_year"] or "", "Yes" if r["bank_linked"] else "No", r["products"]])
    section("WOMEN EMPOWERMENT ACTIVITIES", ["Date", "Activity", "Type", "Participants"],
            "SELECT * FROM women_activities WHERE gp_id=? ORDER BY held_on DESC", (gid,),
            lambda r: [r["held_on"], r["title"], r["kind"], r["participants"]])
    section("SCHEME HELP REQUESTS (COUNTS ONLY)", ["Scheme", "Status", "Number"],
            "SELECT s.name, a.status, COUNT(*) n FROM scheme_applications a JOIN schemes s ON s.id=a.scheme_id WHERE a.gp_id=? "
            "GROUP BY s.name, a.status ORDER BY s.name", (gid,),
            lambda r: [r["name"], r["status"], r["n"]])
    section("NOTICES TO VILLAGERS", ["Date", "Title"],
            "SELECT created_at, title FROM announcements WHERE gp_id=? ORDER BY created_at DESC LIMIT 100", (gid,),
            lambda r: [_fmt_d(r["created_at"]), r["title"]])
    add(["Note: Meri Panchayat (meripanchayat.gov.in) does not offer data that servers can read, so profile details come from what the panchayat"
         " enters on this website. PAI figures are the official Ministry of Panchayati Raj scores."])
    return S


@app.get("/api/reports/pai.csv")
def report_pai_csv(scope: Literal["state", "district", "block", "gp"] = "district", id: Optional[int] = None, con=Depends(get_db)):
    """Downloadable reports: one village panchayat in full (profile, PAI by theme, meetings, resolutions, budget, works,
    grievance counts, camps, SHGs), or every village panchayat of a block, district or the state with PAI, ranks and activity."""
    import csv
    where, args, label = "1=1", (), "tamil-nadu"
    if scope in ("district", "block", "gp"):
        if id is None:
            raise HTTPException(422, "Choose a district or block.")
        col = {"district": "district_id", "block": "block_id", "gp": "id"}[scope]
        where, args = f"{col}=?", (id,)
    rows = con.execute(f"SELECT * FROM gps WHERE {where} ORDER BY district, block, name", args).fetchall()
    if not rows:
        raise HTTPException(404, "No records for this selection.")
    if scope != "state":
        label = re.sub(r"[^a-z0-9]+", "-", (rows[0]["district"] if scope == "district" else rows[0]["district"] + "-" + rows[0]["block"]
                                            + ("-" + rows[0]["name"] if scope == "gp" else "")).lower()).strip("-")
    meta = pai_meta(con) or {}
    buf = io.StringIO()
    w = csv.writer(buf)
    if scope == "gp":
        for line in _gp_report(con, rows[0], meta):
            w.writerow(line)
        name = f"panchayat-report-{label}.csv"
    else:
        ranks, act = _ranks(con), _activity_by_gp(con, where, args)
        lgd = {r["gp_id"]: r["lgd_code"] for r in con.execute(f"SELECT gp_id, lgd_code FROM gp_info WHERE gp_id IN (SELECT id FROM gps WHERE {where})", args)}
        L2, L1, y2, y1 = pai_labels(con)
        c2, c1 = L2.split(" (")[0].lower().replace(" ", "").replace(".0", ""), L1.split(" (")[0].lower().replace(" ", "").replace(".0", "")
        y2c, y1c = y2.replace("-", "_"), y1.replace("-", "_")
        w.writerow(["state", "district_lgd_code", "district", "block_lgd_code", "block", "gram_panchayat",
                    f"{c2}_overall_{y2c}", f"{c2}_grade", "rank_in_block", "rank_in_district", "rank_in_state"]
                   + [f"{c2}_{i + 1}_{t}" for i, t in enumerate(THEMES)]
                   + [f"{c1}_overall_{y1c}", f"{c1}_grade", f"change_{c1}_to_{c2}"] + [f"{c1}_{i + 1}_{t}" for i, t in enumerate(THEMES)]
                   + ACTIVITY_COLS + ["gp_lgd_code", "source", "retrieved_on"])
        for r in rows:
            t2 = json.loads(r["pai2_themes"]) if r["pai2_themes"] else [[None, None]] * 9
            t1 = json.loads(r["pai1_themes"]) if r["pai1_themes"] else [[None, None]] * 9
            rk, a = ranks.get(r["id"], {}), act.get(r["id"], {})
            w.writerow([r["state"], r["district_id"], r["district"], r["block_id"], r["block"], r["name"],
                        "" if r["pai2"] is None else r["pai2"], (grade_of(r["pai2"]) or {}).get("grade", "")]
                       + [f"{rk[k][0]} of {rk[k][1]}" if k in rk else "" for k in ("block", "district", "state")]
                       + ["" if x[0] is None else x[0] for x in t2]
                       + ["" if r["pai1"] is None else r["pai1"], (grade_of(r["pai1"]) or {}).get("grade", ""),
                          "" if r["pai1"] is None or r["pai2"] is None else round(r["pai2"] - r["pai1"], 2)]
                       + ["" if x[0] is None else x[0] for x in t1]
                       + [a.get(k, 0) for k in ACTIVITY_COLS] + [lgd.get(r["id"]) or "NOT AVAILABLE FROM SOURCE", meta.get("source", ""), meta.get("fetched_at", "")])
        name = f"pai-{scope}-{label}.csv"
    data = "\ufeff" + buf.getvalue()  # BOM so Excel opens Tamil text correctly
    return RawResponse(data.encode("utf-8"), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@app.get("/api/data-sources")
def data_sources(con=Depends(get_db)):
    """What data the site holds, where it came from and how fresh it is."""
    meta = pai_meta(con) or {}
    c = location_counts(con)
    scored = con.execute("SELECT COUNT(*) FROM gps WHERE pai2 IS NOT NULL").fetchone()[0]
    return {"sources": [
        {"category": "Location hierarchy (Tamil Nadu: district, block, village panchayat)", "status": "IMPLEMENTED",
         "source": meta.get("source"), "retrieved_on": meta.get("fetched_at"), "counts": c,
         "identifiers": "District and block LGD codes as published by pai.gov.in; village panchayat LGD codes not in this source."},
        {"category": "Panchayat Advancement Index", "status": "IMPLEMENTED", "source": meta.get("source"),
         "retrieved_on": meta.get("fetched_at"), "reporting_years": [f"{r['year']} ({r['name']})" for r in (meta.get("latest"), meta.get("previous")) if r],
         "pai3": meta.get("pai3"),
         "counts": {"scored_pai2": int(scored), "gram_panchayats": c["gram_panchayats"]}},
        {"category": "Other states", "status": "PENDING", "note": "Not yet imported."},
        {"category": "Meri Panchayat (profile, representatives, funds, plans, works, assets, meetings, notices, audit)",
         "status": "PENDING", "note": "Integration options not yet investigated from an environment that can reach the portal."},
        {"category": "TNRD databases (Tamil Nadu cross-check, Tamil names)", "status": "PENDING",
         "note": "Not yet downloaded and reconciled."},
        {"category": "Panchayat details entered by authorised officials", "status": "IMPLEMENTED",
         "note": "Shown as entered by the Panchayat, with the date; never presented as government-portal data."},
    ]}


@app.get("/api/pai/top")
def pai_top(district_id: Optional[int] = None, block_id: Optional[int] = None, theme: int = -1, con=Depends(get_db)):
    where, args = "pai2 IS NOT NULL", ()
    if block_id:
        where, args = where + " AND block_id=?", (block_id,)
    elif district_id:
        where, args = where + " AND district_id=?", (district_id,)
    rows = con.execute(f"SELECT id, name, block, district, pai2, pai2_themes FROM gps WHERE {where}", args).fetchall()
    def score(r):
        if theme < 0 or theme > 8:
            return r["pai2"]
        return json.loads(r["pai2_themes"])[theme][0] or 0
    rows = sorted(rows, key=score, reverse=True)
    dist = {}
    for r in rows:
        g = grade_of(r["pai2"])["grade"]
        dist[g] = dist.get(g, 0) + 1
    return {"top": [{"id": r["id"], "name": r["name"], "block": r["block"], "district": r["district"], "score": score(r)} for r in rows[:10]],
            "bottom": [{"id": r["id"], "name": r["name"], "block": r["block"], "district": r["district"], "score": score(r)} for r in rows[-5:][::-1]],
            "grades": dist, "count": len(rows)}


@app.put("/api/gp/{gp_id}/info")
def save_gp_info(gp_id: int, body: GpInfoIn, request: Request, user=Depends(official), con=Depends(get_db)):
    if user["role"] != "admin" and user["gp_id"] != gp_id:
        raise HTTPException(403, "You can only edit your own Panchayat's details.")
    if not gp_row(con, gp_id):
        raise HTTPException(404, "Village panchayat not found.")
    v = body.model_dump()
    cols = list(v.keys())
    if con.execute("SELECT 1 FROM gp_info WHERE gp_id=?", (gp_id,)).fetchone():
        con.execute("UPDATE gp_info SET " + ", ".join(f"{c}=?" for c in cols) + ", updated_by=?, updated_at=? WHERE gp_id=?",
                    tuple(v[c] for c in cols) + (user["id"], time.time(), gp_id))
    else:
        con.execute(f"INSERT INTO gp_info(gp_id,{','.join(cols)},updated_by,updated_at) VALUES(?,{','.join('?' * len(cols))},?,?)",
                    (gp_id,) + tuple(v[c] for c in cols) + (user["id"], time.time()))
    audit(con, request, user, "gp_info_updated", "", gp_id)
    return {"ok": True, "quorum": db.quorum_for(body.population) if body.population else None}


# ---------------------------------------------------------------- meetings & integrity
def meeting_stats(con, m) -> dict:
    agg = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN gender='female' THEN 1 ELSE 0 END) w, "
                      "SUM(CASE WHEN phone_owner IN ('borrowed','desk') THEN 1 ELSE 0 END) a, "
                      "SUM(CASE WHEN verify_status='verified' THEN 1 ELSE 0 END) v, "
                      "SUM(CASE WHEN verify_status='not_attended' THEN 1 ELSE 0 END) na, "
                      "SUM(CASE WHEN verify_status IN ('unreachable','wrong_number') THEN 1 ELSE 0 END) un "
                      "FROM checkins WHERE meeting_id=?", (m["id"],)).fetchone()
    n, w = int(agg["n"] or 0), int(agg["w"] or 0)
    photos = con.execute("SELECT id, person_count, auto_count, manual_count, manual_note, flags, lat, lng, distance_m, taken_at, uploaded_at, model, "
                         "loc_source FROM photos WHERE meeting_id=? ORDER BY id", (m["id"],)).fetchall()
    est = max((p["person_count"] for p in photos), default=None)
    now = time.time()
    status = "upcoming" if now < m["starts_at"] else ("live" if now <= m["ends_at"] else "completed")
    return {"id": m["id"], "gp_id": m["gp_id"], "kind": m["kind"], "title": m["title"], "occasion": m["occasion"], "venue": m["venue"],
            "ward": m["ward"], "chairperson": m["chairperson"], "departments": m["departments"],
            "agenda_items": [x for x in (m["agenda_items"] or "").split("|") if x], "agenda_notes": m["agenda_notes"],
            "starts_at": m["starts_at"], "ends_at": m["ends_at"], "quorum": m["quorum"], "status": status,
            "notice_days": round((m["starts_at"] - m["created_at"]) / 86400, 1),
            "venue_lat": m["venue_lat"], "venue_lng": m["venue_lng"],
            "attended_count": m.get("attended_count"), "officials_count": m.get("officials_count"),
            "officials_present": m.get("officials_present") or "",
            "checkins": n, "women": w, "assisted": int(agg["a"] or 0), "photo_estimate": est, "photo_count": len(photos),
            "verified": int(agg["v"] or 0), "not_attended": int(agg["na"] or 0), "unreachable": int(agg["un"] or 0),
            "quorum_met": (n >= m["quorum"]) if m["quorum"] else None,
            "women_quorum_met": (w * 3 >= m["quorum"]) if m["quorum"] else None,
            "has_mom": bool(m["mom_text"] or m["mom_name"]), "mom_name": m["mom_name"],
            "sheets": [dict(r) for r in con.execute(
                "SELECT s.id, s.name, s.mime, s.note, s.uploaded_at, u.name by_name FROM attendance_sheets s "
                "LEFT JOIN users u ON u.id=s.uploaded_by WHERE s.meeting_id=? ORDER BY s.id", (m["id"],)).fetchall()],
            "_photos": photos}


def _photo_view(p) -> dict:
    return {"id": p["id"], "person_count": p["person_count"], "auto_count": p["auto_count"] if p["auto_count"] is not None else p["person_count"],
            "manual_count": p["manual_count"], "manual_note": p["manual_note"] or "", "model": p["model"], "lat": p["lat"], "lng": p["lng"],
            "distance_m": p["distance_m"], "taken_at": p["taken_at"], "uploaded_at": p["uploaded_at"], "loc_source": p["loc_source"] or "",
            "flags": [f for f in (p["flags"] or "").split("|") if f]}


def integrity(con, m) -> dict:
    s = meeting_stats(con, m)
    photos = s.pop("_photos")
    if s["status"] == "upcoming":
        return {"score": None, "risk": "Not started", "reasons": [{"level": "warn", "text": "The meeting has not started yet."}]}
    score, R = 100, []
    if s["photo_estimate"] is None:
        score -= 25; R.append(("bad", "No meeting photos uploaded, so attendance cannot be cross-checked (−25)."))
    else:
        R.append(("ok", f"Headcount from photos: {s['photo_estimate']} people (highest across {s['photo_count']} photo(s))."))
        for p in photos:
            if p["manual_count"] is not None and p["auto_count"] is not None and p["manual_count"] != p["auto_count"]:
                R.append(("warn", f"Photo #{p['id']}: automatic count {p['auto_count']} was checked by an official and set to {p['manual_count']} ({p['manual_note']})."))
        hi, lo = max(s["photo_estimate"], s["checkins"]), min(s["photo_estimate"], s["checkins"])
        gap = (hi - lo) / hi if hi else 0
        if gap > 0.25:
            score -= 30; R.append(("bad", f"Check-ins ({s['checkins']}) and photo headcount differ by {gap:.0%} (−30)."))
        elif gap > 0.10:
            score -= 15; R.append(("warn", f"Check-ins ({s['checkins']}) and photo headcount differ by {gap:.0%} (−15)."))
        else:
            R.append(("ok", f"Check-ins ({s['checkins']}) match the photo headcount within {gap:.0%}."))
    if s["quorum"]:
        if s["checkins"] < s["quorum"]:
            score -= 15; R.append(("bad", f"Quorum of {s['quorum']} not reached (−15)."))
        else:
            R.append(("ok", f"Quorum of {s['quorum']} reached."))
        need = -(-s["quorum"] // 3)
        if s["women"] < need:
            score -= 10; R.append(("warn", f"{s['women']} women attended; at least one-third of the quorum ({need}) is required (−10)."))
        else:
            R.append(("ok", f"Women's attendance ({s['women']}) meets one-third of the quorum."))
    if s["kind"] == "gram":
        if s["notice_days"] < 7:
            score -= 10; R.append(("warn", f"Announced {max(0, s['notice_days']):.1f} days ahead; 7 clear days' notice is required (−10)."))
        else:
            R.append(("ok", f"Announced {s['notice_days']:.0f} days ahead."))
    if s["checkins"]:
        share = s["assisted"] / s["checkins"]
        if share > 0.20:
            score -= 10; R.append(("warn", f"{share:.0%} of check-ins used a borrowed phone or the assisted desk (−10)."))
    called = s["verified"] + s["not_attended"] + s["unreachable"]
    if called:
        bad = s["not_attended"] / called
        if called >= 5 and bad > 0.10:
            score -= 20; R.append(("bad", f"Verification calls: {s['not_attended']} of {called} people said they did not attend (−20)."))
        else:
            R.append(("ok", f"Verification calls: {s['verified']} of {called} confirmed attendance."))
    f = {"dup": 0, "time": 0, "far": 0, "q": 0}
    for p in photos:
        fl = p["flags"]
        f["dup"] += "duplicate" in fl; f["time"] += "outside meeting" in fl; f["far"] += "from the venue" in fl
        f["q"] += any(k in fl for k in ("Blurry", "Low light", "Low resolution"))
    if f["dup"]:
        score -= 20; R.append(("bad", f"{f['dup']} photo(s) look like a reused image (−20)."))
    if f["time"]:
        score -= min(20, 10 * f["time"]); R.append(("bad", f"{f['time']} photo(s) have a camera time outside the meeting."))
    if f["far"]:
        score -= 10; R.append(("bad", f"{f['far']} photo(s) were taken more than 1 km from the venue (−10)."))
    if f["q"]:
        score -= 5; R.append(("warn", f"{f['q']} photo(s) are blurry, dark or low resolution (−5)."))
    if not s["has_mom"] and s["status"] == "completed":
        score -= 5; R.append(("warn", "Minutes of meeting not uploaded yet (−5)."))
    edited = con.execute("SELECT COUNT(*) FROM resolutions WHERE meeting_id=? AND version>1", (m["id"],)).fetchone()[0]
    if edited:
        score -= 5; R.append(("warn", f"{edited} resolution(s) were amended after recording; see version history (−5)."))
    score = max(0, score)
    return {"score": score, "risk": "Low" if score >= 75 else ("Medium" if score >= 55 else "High"),
            "reasons": [{"level": a, "text": b} for a, b in R],
            "note": "The score shows what needs review. It never declares a meeting fraudulent."}


@app.get("/api/meetings")
def list_meetings(all: int = 0, user=Depends(current_user), con=Depends(get_db)):
    """Meetings of the user's panchayat. The administrator can ask for every panchayat's meetings (all=1)."""
    everywhere = bool(all) and user["role"] == "admin"
    if everywhere:
        rows = con.execute("SELECT * FROM meetings ORDER BY starts_at DESC LIMIT 400").fetchall()
        places = {r["id"]: r for r in con.execute(
            "SELECT id, name, block, district FROM gps WHERE id IN (SELECT DISTINCT gp_id FROM meetings)").fetchall()}
    else:
        rows = con.execute("SELECT * FROM meetings WHERE gp_id=? ORDER BY starts_at DESC", (my_gp(user),)).fetchall()
    out = []
    for m in rows:
        s = meeting_stats(con, m); photos = s.pop("_photos")
        if everywhere:
            g = places.get(m["gp_id"])
            s["gp_name"], s["block"], s["district"] = (g["name"], g["block"], g["district"]) if g else ("", "", "")
        s["integrity"] = integrity(con, m)["score"]
        if s["status"] != "upcoming":  # past meetings show their photos and minutes right on the Gram Sabha page
            s["photos"] = [_photo_view(p) for p in photos]
            mt = (m["mom_text"] or "").strip()
            s["mom_excerpt"] = mt[:600] + ("…" if len(mt) > 600 else "")
            s["mom_long"] = len(mt) > 600
        out.append(s)
    return {"meetings": out, "agenda_subjects": AGENDA_SUBJECTS}


@app.post("/api/meetings", status_code=201)
def create_meeting(body: MeetingIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if body.starts_at < time.time() - 3600:
        raise HTTPException(422, "Start time cannot be in the past.")
    info = con.execute("SELECT population FROM gp_info WHERE gp_id=?", (gp,)).fetchone()
    quorum = body.quorum if body.quorum is not None else (db.quorum_for(info["population"]) if info and info["population"] else None)
    if quorum is None and body.kind == "gram":
        raise HTTPException(422, "Enter the quorum, or add the Panchayat's population on the Panchayat page so it is calculated.")
    title = {"gram": "Grama Sabha", "mahila": "Mahila Sabha", "special": "Special Grama Sabha"}[body.kind] + " – " + body.occasion
    mid = con.execute(
        "INSERT INTO meetings(gp_id,kind,title,occasion,venue,ward,chairperson,departments,agenda_items,agenda_notes,starts_at,ends_at,quorum,venue_lat,venue_lng,created_by,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (gp, body.kind, title, body.occasion, body.venue, body.ward, body.chairperson, body.departments, "|".join(body.agenda_items),
         body.agenda_notes, body.starts_at, body.starts_at + body.duration_minutes * 60, quorum or 0, body.venue_lat, body.venue_lng,
         user["id"], time.time())).lastrowid
    audit(con, request, user, "meeting_created", f"#{mid} {title}")
    return {"id": mid}


@app.get("/api/meetings/{mid}")
def meeting_detail(mid: int, user=Depends(current_user), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    s = meeting_stats(con, m)
    photos = s.pop("_photos")
    s["integrity"] = integrity(con, m)
    s["mom_text"] = m["mom_text"]
    s["photos"] = [_photo_view(p) for p in photos]
    prev = con.execute("SELECT id, title, starts_at FROM meetings WHERE gp_id=? AND kind=? AND starts_at<? ORDER BY starts_at DESC LIMIT 1",
                       (m["gp_id"], m["kind"], m["starts_at"])).fetchone()
    s["previous"] = dict(prev) if prev else None
    cb = con.execute("SELECT name, designation FROM users WHERE id=?", (m["created_by"],)).fetchone() if m["created_by"] else None
    s["created_by"] = (cb["name"] + (f" ({cb['designation']})" if cb["designation"] else "")) if cb else ""
    s["action_taken"] = [dict(r) for r in con.execute("SELECT number, subject, decision, impl_status FROM resolutions WHERE meeting_id=? ORDER BY id", (prev["id"],))] if prev else []
    s["resolutions"] = [dict(r) for r in con.execute("SELECT id, number, subject, decision, impl_status, version FROM resolutions WHERE meeting_id=? ORDER BY id", (mid,))]
    return s


@app.get("/api/live-codes")
def live_codes(user=Depends(official), con=Depends(get_db)):
    """Attendance codes of the meetings in progress right now, for the big code panel that opens by itself on officials'
    and administrators' screens when a meeting starts. Citizens never get the code: they type what is shown in the hall."""
    now = time.time()
    q = ("SELECT m.id, m.kind, m.title, m.occasion, m.venue, m.starts_at, m.ends_at, g.name gp_name, g.block "
         "FROM meetings m LEFT JOIN gps g ON g.id=m.gp_id WHERE m.starts_at<=? AND m.ends_at>=?")
    args = [now, now]
    if user["role"] != "admin":
        q += " AND m.gp_id=?"; args.append(user["gp_id"] or -1)
    rows = con.execute(q + " ORDER BY m.starts_at DESC LIMIT 12", args).fetchall()
    win, left = current_window(now), int(CODE_WINDOW_SECONDS - now % CODE_WINDOW_SECONDS)
    out = []
    for r in rows:
        n = con.execute("SELECT COUNT(*) n FROM checkins WHERE meeting_id=?", (r["id"],)).fetchone()["n"]
        out.append({**dict(r), "code": meeting_code(app.state.secret, r["id"], win), "expires_in": left, "checkins": int(n or 0)})
    nxt = con.execute("SELECT MIN(starts_at) t FROM meetings WHERE starts_at>?" + ("" if user["role"] == "admin" else " AND gp_id=?"),
                      [now] + ([] if user["role"] == "admin" else [user["gp_id"] or -1])).fetchone()["t"]
    return {"meetings": out, "window_seconds": CODE_WINDOW_SECONDS, "next_start": nxt}


@app.get("/api/meetings/{mid}/code")
def live_code(mid: int, user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    now = time.time()
    if not (m["starts_at"] <= now <= m["ends_at"]):
        raise HTTPException(409, "The code is shown only while the meeting is in progress.")
    return {"code": meeting_code(app.state.secret, mid, current_window(now)), "expires_in": int(CODE_WINDOW_SECONDS - now % CODE_WINDOW_SECONDS)}


@app.post("/api/meetings/{mid}/mom")
async def upload_mom(mid: int, request: Request, file: Optional[UploadFile] = File(None), text: str = Form(""),
                     user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if time.time() < m["starts_at"]:
        raise HTTPException(409, "Minutes can be added once the meeting has started.")
    text = text.strip()[:50000]
    data = await file.read(MAX_FILE + 1) if file is not None else b""
    if not data and not text:
        raise HTTPException(422, "Upload the minutes as a PDF or Word file, or paste the text.")
    sets, args = ["mom_text=?", "mom_by=?", "mom_at=?"], [text or m["mom_text"], user["id"], time.time()]
    if data:
        kind, mime = sniff(data, ("pdf", "docx", "doc"))
        sets += ["mom_file=?", "mom_name=?", "mom_mime=?"]
        args += [data, safe_name(file.filename, kind), mime]
    con.execute(f"UPDATE meetings SET {', '.join(sets)} WHERE id=?", tuple(args) + (mid,))
    audit(con, request, user, "mom_saved", f"meeting #{mid}" + (" file" if data else "") + (" text" if text else ""))
    return {"ok": True}


# Signed paper attendance sheet (names, numbers, signatures): photos or a scanned PDF kept as extra proof of who attended.
SHEETS_PER_MEETING = 20


@app.post("/api/meetings/{mid}/sheets", status_code=201)
async def upload_sheet(mid: int, request: Request, file: UploadFile = File(...), note: str = Form(""),
                       user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if time.time() < m["starts_at"] - 3600:
        raise HTTPException(409, "The signed attendance sheet can be added once the meeting has started.")
    if con.execute("SELECT COUNT(*) FROM attendance_sheets WHERE meeting_id=?", (mid,)).fetchone()[0] >= SHEETS_PER_MEETING:
        raise HTTPException(409, f"This meeting already has {SHEETS_PER_MEETING} sheet pages. Remove one to add another.")
    data = await file.read(MAX_FILE + 1)
    kind, mime = sniff(data, ("jpeg", "png", "pdf"))
    sid = con.execute("INSERT INTO attendance_sheets(meeting_id,name,mime,data,note,uploaded_by,uploaded_at) VALUES(?,?,?,?,?,?,?)",
                      (mid, safe_name(file.filename or "attendance-sheet", kind), mime, data, _clean(note)[:200], user["id"], time.time())).lastrowid
    audit(con, request, user, "attendance_sheet_added", f"meeting #{mid}", m["gp_id"])
    return {"id": sid}


@app.get("/api/sheets/{sid}")
def get_sheet(sid: int, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT s.*, m.gp_id FROM attendance_sheets s JOIN meetings m ON m.id=s.meeting_id WHERE s.id=?", (sid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Sheet not found.")
    return download(r["data"], r["name"], r["mime"])


@app.delete("/api/sheets/{sid}")
def delete_sheet(sid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT s.id, s.meeting_id, m.gp_id FROM attendance_sheets s JOIN meetings m ON m.id=s.meeting_id WHERE s.id=?", (sid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Sheet not found.")
    con.execute("DELETE FROM attendance_sheets WHERE id=?", (sid,))
    audit(con, request, user, "attendance_sheet_removed", f"meeting #{r['meeting_id']}", r["gp_id"])
    return {"ok": True}


@app.get("/api/meetings/{mid}/mom/file")
def get_mom(mid: int, user=Depends(current_user), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if not m["mom_file"]:
        raise HTTPException(404, "No minutes file uploaded for this meeting.")
    return download(m["mom_file"], m["mom_name"], m["mom_mime"])


@app.post("/api/meetings/{mid}/photos", status_code=201)
async def upload_photo(mid: int, request: Request, file: UploadFile = File(...), taken_hint: Optional[float] = Form(None),
                       lat: Optional[float] = Form(None), lng: Optional[float] = Form(None), accuracy: Optional[float] = Form(None),
                       user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if time.time() < m["starts_at"] - 1800:
        raise HTTPException(409, "Photos can be uploaded once the meeting has started.")
    if con.execute("SELECT COUNT(*) FROM photos WHERE meeting_id=?", (mid,)).fetchone()[0] >= 8:
        raise HTTPException(409, "A meeting can have at most 8 photos.")
    if not detector.available():
        raise HTTPException(503, "Automatic headcount is not available on this server.")
    data = await file.read(imaging.MAX_BYTES + 1)
    existing = [(r["id"], r["sha256"], r["dhash"]) for r in con.execute(
        "SELECT p.id, p.sha256, p.dhash FROM photos p JOIN meetings m ON m.id=p.meeting_id WHERE m.gp_id=?", (m["gp_id"],))]
    g = con.execute("SELECT name, block, district FROM gps WHERE id=?", (m["gp_id"],)).fetchone()
    label = f"{g['name']}, {g['block']}, {g['district']}" if g else ""
    try:
        jpeg, rep = imaging.analyse(data, m["starts_at"], m["ends_at"], existing, taken_hint, (m["venue_lat"], m["venue_lng"]),
                                    (lat, lng, accuracy), label)
    except imaging.PhotoError as e:
        raise HTTPException(422, str(e))
    now = time.time()
    pid = con.execute(
        "INSERT INTO photos(meeting_id,sha256,dhash,width,height,brightness,sharpness,taken_at,lat,lng,distance_m,person_count,model,boxes,flags,data,uploaded_by,uploaded_at,"
        "loc_source,loc_accuracy,auto_count) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (mid, rep["sha256"], rep["dhash"], rep["width"], rep["height"], rep["brightness"], rep["sharpness"], rep["taken_at"],
         rep["lat"], rep["lng"], rep["distance_m"], rep["count"], rep["model"], json.dumps(rep["boxes"]), "|".join(rep["flags"]),
         jpeg, user["id"], now, rep["loc_source"], rep["loc_accuracy"], rep["count"])).lastrowid
    audit(con, request, user, "photo_uploaded", f"meeting #{mid} photo #{pid}: {rep['count']} people (automatic)", m["gp_id"])
    return {"id": pid, "person_count": rep["count"], "auto_count": rep["count"], "boxes": rep["boxes"], "width": rep["width"], "height": rep["height"],
            "flags": rep["flags"], "model": rep["model"], "lat": rep["lat"], "lng": rep["lng"], "distance_m": rep["distance_m"],
            "taken_at": rep["taken_at"], "uploaded_at": now, "loc_source": rep["loc_source"], "place": label}


class PhotoCountIn(BaseModel):
    count: int = Field(ge=0, le=100000)
    note: str = Field(min_length=3, max_length=300)


@app.patch("/api/photos/{pid}/count")
def correct_photo_count(pid: int, body: PhotoCountIn, request: Request, user=Depends(official), con=Depends(get_db)):
    """An official checks the automatic count against the photo and records the right number, with a reason.
    The automatic number is kept, and both are shown."""
    p = con.execute("SELECT p.id, p.meeting_id, p.person_count, p.auto_count, m.gp_id FROM photos p JOIN meetings m ON m.id=p.meeting_id WHERE p.id=?", (pid,)).fetchone()
    if not p or (user["role"] != "admin" and p["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Photo not found.")
    auto = p["auto_count"] if p["auto_count"] is not None else p["person_count"]
    con.execute("UPDATE photos SET auto_count=?, manual_count=?, manual_note=?, manual_by=?, manual_at=?, person_count=? WHERE id=?",
                (auto, body.count, _clean(body.note), user["id"], time.time(), body.count, pid))
    audit(con, request, user, "photo_count_checked", f"photo #{pid}: automatic {auto} -> checked {body.count} ({body.note.strip()})", p["gp_id"])
    return {"ok": True, "person_count": body.count, "auto_count": auto}


@app.delete("/api/photos/{pid}")
def delete_photo(pid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    p = con.execute("SELECT p.id, p.meeting_id, m.gp_id FROM photos p JOIN meetings m ON m.id=p.meeting_id WHERE p.id=?", (pid,)).fetchone()
    if not p or (user["role"] != "admin" and p["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Photo not found.")
    con.execute("DELETE FROM photos WHERE id=?", (pid,))
    audit(con, request, user, "photo_removed", f"meeting #{p['meeting_id']} photo #{pid}", p["gp_id"])
    return {"ok": True}


class MeetingRecordIn(BaseModel):
    attended_count: Optional[int] = Field(default=None, ge=0, le=100000)
    officials_count: Optional[int] = Field(default=None, ge=0, le=1000)
    officials_present: str = Field(default="", max_length=600)


@app.patch("/api/meetings/{mid}/record")
def meeting_record(mid: int, body: MeetingRecordIn, request: Request, user=Depends(official), con=Depends(get_db)):
    """Officials record how many people and officials attended; citizens see it on the meeting page."""
    m = own_meeting(con, user, mid)
    if time.time() < m["starts_at"]:
        raise HTTPException(409, "Minutes can be added once the meeting has started.")
    con.execute("UPDATE meetings SET attended_count=?, officials_count=?, officials_present=? WHERE id=?",
                (body.attended_count, body.officials_count, _clean(body.officials_present), mid))
    audit(con, request, user, "meeting_record", f"#{mid} people {body.attended_count} officials {body.officials_count}", m["gp_id"])
    return {"ok": True}


@app.get("/api/photos/{pid}")
def get_photo(pid: int, thumb: int = 0, user=Depends(current_user), con=Depends(get_db)):  # proof photos: officials and citizens of the panchayat
    p = con.execute("SELECT p.data, m.gp_id FROM photos p JOIN meetings m ON m.id=p.meeting_id WHERE p.id=?", (pid,)).fetchone()
    if not p or (user["role"] != "admin" and p["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Photo not found.")
    data = bytes(p["data"])
    if thumb:  # small copy for the past-meetings gallery
        from PIL import Image as _Im
        im = _Im.open(io.BytesIO(data)); im.thumbnail((480, 480)); buf = io.BytesIO(); im.convert("RGB").save(buf, "JPEG", quality=78)
        data = buf.getvalue()
    return RawResponse(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


# ---------------------------------------------------------------- attendance check-in (public)
def _checkin_token(mid, exp):
    sig = hmac.new(app.state.secret, f"checkin:{mid}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{mid}.{exp}.{sig}"


def _wards_of(con, gp_id):
    """Ward numbers of a panchayat: 1..N from the official's Panchayat details, plus any ward in an uploaded voter list."""
    info = con.execute("SELECT wards FROM gp_info WHERE gp_id=?", (gp_id,)).fetchone()
    n = int(info["wards"]) if info and info["wards"] else 0
    wards = [str(i) for i in range(1, min(n, 60) + 1)]
    for r in con.execute("SELECT DISTINCT ward FROM voter_rolls WHERE gp_id=?", (gp_id,)):
        if r["ward"] not in wards:
            wards.append(r["ward"])
    return sorted(wards, key=lambda w: (0, int(w)) if w.isdigit() else (1, w))


def _has_roll(con, gp_id) -> bool:
    return bool(con.execute("SELECT 1 FROM voter_rolls WHERE gp_id=? LIMIT 1", (gp_id,)).fetchone())


@app.post("/api/checkin/start")
def checkin_start(body: CheckinStartIn, request: Request, con=Depends(get_db)):
    if not limiter.allow("cstart:" + client_ip(request), 20, 900):
        raise HTTPException(429, "Too many attempts. Ask the attendance desk for help.")
    code = re.sub(r"\D", "", body.code)
    now, w = time.time(), current_window()
    for m in con.execute("SELECT m.*, g.name gp_name, g.block, g.district FROM meetings m JOIN gps g ON g.id=m.gp_id WHERE m.starts_at<=? AND m.ends_at>=?", (now, now)):
        if code in (meeting_code(app.state.secret, m["id"], w), meeting_code(app.state.secret, m["id"], w - 1)):
            exp = int(now + 20 * 60)
            return {"token": _checkin_token(m["id"], exp), "meeting": m["title"], "kind": m["kind"], "occasion": m["occasion"], "venue": m["venue"],
                    "panchayat": f"{m['gp_name']}, {m['block']}, {m['district']}",
                    "meeting_ward": m["ward"] or "", "wards": _wards_of(con, m["gp_id"]), "voter_list": _has_roll(con, m["gp_id"])}
    raise HTTPException(422, "This room code is not valid right now. Check the code shown at the meeting.")


def _check_voter(con, m, ward, last4, name):
    """A voter may only check in for their own ward: a ward meeting (Ward/Area Sabha) admits only that ward, and when the
    Panchayat has uploaded its ward voter lists, the voter ID digits must be on the list of the ward chosen.
    Returns roll_match: 1 matched the list, None no list uploaded."""
    if m["ward"] and ward.strip().lower() != m["ward"].strip().lower():
        raise HTTPException(403, f"This meeting is for Ward {m['ward']} only. Voters of other wards cannot check in here.")
    wards = _wards_of(con, m["gp_id"])
    if wards and ward not in wards:
        raise HTTPException(422, "Choose your ward from the list.")
    if not _has_roll(con, m["gp_id"]):
        return None
    rows = con.execute("SELECT ward, name_key FROM voter_rolls WHERE gp_id=? AND epic_last4=?", (m["gp_id"], last4)).fetchall()
    here = [r for r in rows if r["ward"] == ward]
    if not here:
        other = sorted({r["ward"] for r in rows})
        if other:
            raise HTTPException(403, f"This voter ID is on the voter list of Ward {', '.join(other)}, not Ward {ward}. "
                                     "You can check in only for your own ward.")
        raise HTTPException(403, f"No voter in Ward {ward} of this Panchayat has a voter ID ending {last4}. "
                                 "Check the digits, or go to the assisted attendance desk.")
    return 1


def _add_checkin(con, request, m, name, last4, ward, gender, mobile, owner, user_id, recorded_by):
    mid = m["id"]
    match = _check_voter(con, m, ward, last4, name)
    if con.execute("SELECT COUNT(*) FROM checkins WHERE meeting_id=? AND mobile=?", (mid, mobile)).fetchone()[0] >= 6:
        raise HTTPException(409, "This phone number has already been used for 6 people at this meeting.")
    if con.execute("SELECT 1 FROM checkins WHERE meeting_id=? AND id_kind='voter' AND ward=? AND aadhaar_last4=? AND name_key=?",
                   (mid, ward, last4, name_key(name))).fetchone():
        raise HTTPException(409, "This person is already checked in to this meeting.")
    try:
        cid = con.execute("INSERT INTO checkins(meeting_id,name,name_key,aadhaar_last4,id_kind,ward,roll_match,mobile,phone_owner,gender,user_id,recorded_by,created_at,ip)"
                          " VALUES(?,?,?,?,'voter',?,?,?,?,?,?,?,?,?)",
                          (mid, name, name_key(name), last4, ward, match, mobile, owner, gender, user_id, recorded_by, time.time(), client_ip(request))).lastrowid
    except db.IntegrityError:
        raise HTTPException(409, "This person is already checked in to this meeting.")
    return cid


@app.post("/api/checkin", status_code=201)
def checkin(body: CheckinIn, request: Request, user=Depends(optional_user), con=Depends(get_db)):
    if not limiter.allow("checkin:" + client_ip(request), 40, 900):
        raise HTTPException(429, "Too many check-ins from this network. Use the assisted desk.")
    try:
        mid, exp, sig = body.token.split(".")
        mid, exp = int(mid), int(exp)
    except ValueError:
        raise HTTPException(422, "Start again by entering the room code.")
    if not hmac.compare_digest(_checkin_token(mid, exp), body.token) or exp < time.time():
        raise HTTPException(422, "This check-in has expired. Enter the room code again.")
    m = con.execute("SELECT * FROM meetings WHERE id=?", (mid,)).fetchone()
    if not m or time.time() > m["ends_at"] + 600:
        raise HTTPException(409, "The meeting has ended.")
    cid = _add_checkin(con, request, m, body.name, body.voter_last4, body.ward, body.gender, body.mobile, body.phone_owner,
                       user["id"] if user else None, None)
    audit(con, request, user, "checkin", f"meeting #{mid} check-in #{cid} ward {body.ward}", m["gp_id"])
    return {"ok": True, "receipt": f"SP-{mid}-{cid:05d}", "meeting": m["title"], "kind": m["kind"], "occasion": m["occasion"], "at": time.time(),
            "name": body.name, "ward": body.ward, "masked_voter_id": "XXXXXX" + body.voter_last4}


@app.get("/api/checkin/mine")
def my_checkins(user=Depends(current_user), con=Depends(get_db)):
    rows = con.execute("SELECT c.id, c.created_at, c.name, c.verify_status, m.title, m.kind, m.occasion, m.starts_at FROM checkins c JOIN meetings m ON m.id=c.meeting_id "
                       "WHERE c.user_id=? OR c.mobile=? ORDER BY c.created_at DESC LIMIT 50", (user["id"], user["mobile"])).fetchall()
    return {"checkins": [dict(r) for r in rows]}


@app.post("/api/meetings/{mid}/desk", status_code=201)
def desk_checkin(mid: int, body: DeskCheckinIn, request: Request, user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if not (m["starts_at"] <= time.time() <= m["ends_at"]):
        raise HTTPException(409, "The assisted desk works only while the meeting is in progress.")
    cid = _add_checkin(con, request, m, _clean(body.name), body.voter_last4, body.ward, body.gender, body.mobile, "desk", None, user["id"])
    audit(con, request, user, "desk_checkin", f"meeting #{mid} check-in #{cid} ward {body.ward}")
    return {"ok": True, "receipt": f"SP-{mid}-{cid:05d}"}


@app.get("/api/calls")
def call_list(meeting_id: Optional[int] = None, status: str = "", user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    q = ("SELECT c.id, c.name, c.mobile, c.aadhaar_last4, c.id_kind, c.ward, c.roll_match, c.gender, c.phone_owner, c.created_at, c.verify_status, c.verify_note, c.verified_at, "
         "m.id meeting_id, m.title, m.ends_at FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.gp_id=? AND m.ends_at<?")
    args = [gp, time.time()]
    if meeting_id:
        q += " AND m.id=?"; args.append(meeting_id)
    if status:
        q += " AND c.verify_status=?"; args.append(status)
    rows = con.execute(q + " ORDER BY m.ends_at DESC, c.id LIMIT 500", tuple(args)).fetchall()
    meetings = [dict(r) for r in con.execute("SELECT id, title, starts_at, ends_at FROM meetings WHERE gp_id=? AND ends_at<? ORDER BY starts_at DESC", (gp, time.time()))]
    return {"calls": [_id_view(r) for r in rows], "meetings": meetings}


def _id_view(r):
    d = dict(r)
    last4 = d.pop("aadhaar_last4", "")
    d["id_masked"] = ("Voter ID XXXXXX" if d.get("id_kind") == "voter" else "Aadhaar XXXX XXXX ") + last4
    return d


# ---------------------------------------------------------------- ward voter lists (for voter-ID check-in)
@app.get("/api/voter-roll")
def voter_roll_summary(user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    rows = con.execute("SELECT ward, COUNT(*) n, MAX(uploaded_at) at FROM voter_rolls WHERE gp_id=? GROUP BY ward", (gp,)).fetchall()
    wards = sorted([dict(r) for r in rows], key=lambda r: (0, int(r["ward"])) if r["ward"].isdigit() else (1, r["ward"]))
    return {"wards": wards, "total": sum(r["n"] for r in wards), "ward_list": _wards_of(con, gp)}


@app.post("/api/voter-roll", status_code=201)
async def upload_voter_roll(request: Request, file: UploadFile = File(...), replace: bool = Form(True),
                            user=Depends(official), con=Depends(get_db)):
    """CSV with columns ward, voter_id (EPIC number, or just its last 4 digits) and name, one row per voter, as in the
    ward-wise electoral roll. Only the last 4 digits of each voter ID are kept."""
    import csv
    gp = my_gp(user)
    raw = await file.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise HTTPException(413, "The file is larger than 4 MB. Upload one ward at a time.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    rdr = csv.reader(io.StringIO(text))
    head = [h.strip().lower() for h in next(rdr, [])]

    def col(*names):
        for i, h in enumerate(head):
            if any(n in h for n in names):
                return i
        return None
    iw, iv, iname = col("ward"), col("epic", "voter"), col("name")
    if iw is None or iv is None:
        raise HTTPException(422, "The first row must name the columns: ward, voter_id, name.")
    recs, bad = [], 0
    for row in rdr:
        try:
            ward = re.sub(r"\s+", " ", row[iw].strip())[:20]
            digits = re.sub(r"\D", "", row[iv])
            name = _clean(row[iname])[:80] if iname is not None and iname < len(row) else ""
        except IndexError:
            bad += 1; continue
        if not ward or len(digits) < 4:
            bad += 1; continue
        recs.append((gp, ward, digits[-4:], name, name_key(name) if name else "", user["id"], time.time()))
    if not recs:
        raise HTTPException(422, "No voter rows found. Each row needs a ward and a voter ID.")
    if len(recs) > 50000:
        raise HTTPException(422, "Too many rows for one upload.")
    if replace:
        for w in {r[1] for r in recs}:
            con.execute("DELETE FROM voter_rolls WHERE gp_id=? AND ward=?", (gp, w))
    for i in range(0, len(recs), 300):
        chunk = recs[i:i + 300]
        con.execute("INSERT INTO voter_rolls(gp_id,ward,epic_last4,name,name_key,uploaded_by,uploaded_at) VALUES "
                    + ",".join(["(?,?,?,?,?,?,?)"] * len(chunk)), tuple(v for r in chunk for v in r))
    audit(con, request, user, "voter_roll_uploaded", f"{len(recs)} voters, wards {', '.join(sorted({r[1] for r in recs}))}")
    return {"added": len(recs), "skipped": bad}


@app.delete("/api/voter-roll")
def delete_voter_roll(ward: str, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    n = con.execute("DELETE FROM voter_rolls WHERE gp_id=? AND ward=?", (gp, ward.strip())).rowcount
    audit(con, request, user, "voter_roll_removed", f"ward {ward} ({n})")
    return {"removed": n}


@app.patch("/api/checkins/{cid}/verify")
def verify_checkin(cid: int, body: VerifyIn, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT c.id, m.gp_id FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE c.id=?", (cid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Check-in not found.")
    con.execute("UPDATE checkins SET verify_status=?, verify_note=?, verified_by=?, verified_at=? WHERE id=?",
                (body.status, body.note.strip(), user["id"], time.time(), cid))
    audit(con, request, user, "checkin_verified", f"#{cid} {body.status}")
    return {"ok": True}


# ---------------------------------------------------------------- agenda suggestions
@app.get("/api/meetings/{mid}/suggestions")
def suggestions(mid: int, user=Depends(current_user), con=Depends(get_db)):
    own_meeting(con, user, mid)
    rows = con.execute("SELECT s.id, s.text, s.status, s.created_at, u.name author, "
                       "(SELECT COUNT(*) FROM suggestion_votes v WHERE v.suggestion_id=s.id) votes, "
                       "(SELECT COUNT(*) FROM suggestion_votes v WHERE v.suggestion_id=s.id AND v.user_id=?) mine "
                       "FROM suggestions s JOIN users u ON u.id=s.user_id WHERE s.meeting_id=? ORDER BY votes DESC, s.created_at", (user["id"], mid)).fetchall()
    return {"suggestions": [dict(r) for r in rows]}


@app.post("/api/meetings/{mid}/suggestions", status_code=201)
def add_suggestion(mid: int, body: SuggestionIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if m["starts_at"] <= time.time():
        raise HTTPException(409, "Suggestions close when the meeting starts.")
    if con.execute("SELECT COUNT(*) FROM suggestions WHERE meeting_id=? AND user_id=?", (mid, user["id"])).fetchone()[0] >= 3:
        raise HTTPException(409, "You can suggest up to 3 agenda items per meeting.")
    sid = con.execute("INSERT INTO suggestions(meeting_id,user_id,text,status,created_at) VALUES(?,?,?,'Open',?)", (mid, user["id"], _clean(body.text), time.time())).lastrowid
    con.execute("INSERT INTO suggestion_votes(suggestion_id,user_id) VALUES(?,?)", (sid, user["id"]))
    audit(con, request, user, "agenda_suggested", f"meeting #{mid}")
    return {"id": sid}


@app.post("/api/suggestions/{sid}/vote")
def vote_suggestion(sid: int, user=Depends(current_user), con=Depends(get_db)):
    s = con.execute("SELECT meeting_id FROM suggestions WHERE id=?", (sid,)).fetchone()
    if not s:
        raise HTTPException(404, "Suggestion not found.")
    own_meeting(con, user, s["meeting_id"])
    if con.execute("DELETE FROM suggestion_votes WHERE suggestion_id=? AND user_id=?", (sid, user["id"])).rowcount:
        return {"voted": False}
    con.execute("INSERT INTO suggestion_votes(suggestion_id,user_id) VALUES(?,?)", (sid, user["id"]))
    return {"voted": True}


@app.patch("/api/suggestions/{sid}")
def moderate_suggestion(sid: int, body: SuggestionPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    sg = con.execute("SELECT * FROM suggestions WHERE id=?", (sid,)).fetchone()
    if not sg:
        raise HTTPException(404, "Suggestion not found.")
    m = own_meeting(con, user, sg["meeting_id"])
    con.execute("UPDATE suggestions SET status=? WHERE id=?", (body.status, sid))
    if body.status == "Accepted":
        items = [x for x in (m["agenda_items"] or "").split("|") if x]
        t = sg["text"].replace("|", "/")[:160]
        if t not in items:
            con.execute("UPDATE meetings SET agenda_items=? WHERE id=?", ("|".join(items + [t]), m["id"]))
    audit(con, request, user, "agenda_suggestion", f"#{sid} {body.status}")
    return {"ok": True}


# ---------------------------------------------------------------- resolutions (tamper-evident)
RES_FIELDS = ["number", "subject", "text", "moved_by", "seconded_by", "decision", "votes_for", "votes_against", "votes_abstain", "impl_status"]


def _snap(d) -> str:
    return json.dumps({k: d.get(k) for k in RES_FIELDS}, sort_keys=True, ensure_ascii=False)


def _chain(prev, snap) -> str:
    return hashlib.sha256((prev + snap).encode("utf-8")).hexdigest()


def _opt_int(v):
    v = (v or "").strip()
    if not v:
        return None
    if not v.isdigit() or int(v) > 100000:
        raise HTTPException(422, "Vote counts must be whole numbers.")
    return int(v)


@app.get("/api/resolutions")
def list_resolutions(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    rows = con.execute("SELECT r.id, r.meeting_id, r.number, r.subject, r.text, r.moved_by, r.seconded_by, r.decision, r.votes_for, r.votes_against, "
                       "r.votes_abstain, r.impl_status, r.version, r.hash, r.doc_name, r.updated_at, m.title meeting, m.starts_at "
                       "FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE m.gp_id=? ORDER BY m.starts_at DESC, r.id", (gp,)).fetchall()
    return {"resolutions": [dict(r) for r in rows], "decisions": DECISIONS, "impl_statuses": IMPL_STATUSES}


@app.post("/api/resolutions", status_code=201)
async def add_resolution(request: Request, meeting_id: int = Form(...), subject: str = Form(...), text: str = Form(...),
                         moved_by: str = Form(""), seconded_by: str = Form(""), decision: str = Form(...),
                         votes_for: str = Form(""), votes_against: str = Form(""), votes_abstain: str = Form(""),
                         impl_status: str = Form("Not started"), file: Optional[UploadFile] = File(None),
                         user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, meeting_id)
    if time.time() < m["starts_at"]:
        raise HTTPException(409, "Resolutions are recorded at or after the meeting.")
    subject, text = _clean(subject)[:200], text.strip()[:5000]
    if len(subject) < 3 or len(text) < 5:
        raise HTTPException(422, "Enter the subject and the full text of the resolution.")
    if decision not in DECISIONS or impl_status not in IMPL_STATUSES:
        raise HTTPException(422, "Choose the decision and status from the list.")
    n = con.execute("SELECT COUNT(*) FROM resolutions WHERE meeting_id=?", (meeting_id,)).fetchone()[0] + 1
    d = {"number": f"R-{n:02d}", "subject": subject, "text": text, "moved_by": _clean(moved_by)[:80], "seconded_by": _clean(seconded_by)[:80],
         "decision": decision, "votes_for": _opt_int(votes_for), "votes_against": _opt_int(votes_against),
         "votes_abstain": _opt_int(votes_abstain), "impl_status": impl_status}
    doc = await file.read(MAX_FILE + 1) if file is not None else b""
    dk = sniff(doc) if doc else None
    snap = _snap(d); h = _chain("0" * 64, snap); now = time.time()
    con.execute("BEGIN")
    rid = con.execute("INSERT INTO resolutions(meeting_id," + ",".join(RES_FIELDS) + ",version,hash,doc,doc_name,doc_mime,updated_at)"
                      " VALUES(?" + ",?" * len(RES_FIELDS) + ",1,?,?,?,?,?)",
                      (meeting_id,) + tuple(d[k] for k in RES_FIELDS) + (h, doc or None, safe_name(file.filename, dk[0]) if dk else "", dk[1] if dk else "", now)).lastrowid
    con.execute("INSERT INTO resolution_versions(resolution_id,version,snapshot,reason,prev_hash,hash,changed_by,changed_at) VALUES(?,1,?,?,?,?,?,?)",
                (rid, snap, "Recorded", "0" * 64, h, user["id"], now))
    con.execute("COMMIT")
    audit(con, request, user, "resolution_added", f"#{rid} {d['number']}")
    return {"id": rid, "hash": h}


class ResolutionPatch(BaseModel):
    reason: str = Field(min_length=5, max_length=300)
    subject: Optional[str] = Field(default=None, max_length=200)
    text: Optional[str] = Field(default=None, max_length=5000)
    decision: Optional[str] = None
    impl_status: Optional[str] = None


@app.patch("/api/resolutions/{rid}")
def update_resolution(rid: int, body: ResolutionPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT r.*, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Resolution not found.")
    d = {k: r[k] for k in RES_FIELDS}
    if body.subject:
        d["subject"] = _clean(body.subject)
    if body.text:
        d["text"] = body.text.strip()
    if body.decision:
        if body.decision not in DECISIONS:
            raise HTTPException(422, "Unknown decision.")
        d["decision"] = body.decision
    if body.impl_status:
        if body.impl_status not in IMPL_STATUSES:
            raise HTTPException(422, "Unknown status.")
        d["impl_status"] = body.impl_status
    snap = _snap(d)
    if snap == _snap({k: r[k] for k in RES_FIELDS}):
        return {"version": r["version"], "hash": r["hash"]}
    text_changed = (d["subject"], d["text"], d["decision"]) != (r["subject"], r["text"], r["decision"])
    version = r["version"] + (1 if text_changed else 0)
    h = _chain(r["hash"], snap); now = time.time()
    con.execute("BEGIN")
    con.execute("UPDATE resolutions SET subject=?, text=?, decision=?, impl_status=?, version=?, hash=?, updated_at=? WHERE id=?",
                (d["subject"], d["text"], d["decision"], d["impl_status"], version, h, now, rid))
    con.execute("INSERT INTO resolution_versions(resolution_id,version,snapshot,reason,prev_hash,hash,changed_by,changed_at) VALUES(?,?,?,?,?,?,?,?)",
                (rid, version, snap, _clean(body.reason), r["hash"], h, user["id"], now))
    con.execute("COMMIT")
    audit(con, request, user, "resolution_updated", f"#{rid} v{version}: {body.reason}")
    return {"version": version, "hash": h}


@app.get("/api/resolutions/{rid}/history")
def resolution_history(rid: int, user=Depends(current_user), con=Depends(get_db)):
    r = con.execute("SELECT r.hash, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Resolution not found.")
    rows = con.execute("SELECT v.version, v.snapshot, v.reason, v.prev_hash, v.hash, v.changed_at, u.name changed_by FROM resolution_versions v "
                       "LEFT JOIN users u ON u.id=v.changed_by WHERE v.resolution_id=? ORDER BY v.id", (rid,)).fetchall()
    ok, prev = True, "0" * 64
    hist = []
    for v in rows:
        good = v["prev_hash"] == prev and _chain(prev, v["snapshot"]) == v["hash"]
        ok = ok and good
        prev = v["hash"]
        hist.append({"version": v["version"], "data": json.loads(v["snapshot"]), "reason": v["reason"], "hash": v["hash"],
                     "changed_at": v["changed_at"], "changed_by": v["changed_by"], "valid": good})
    return {"history": hist, "chain_valid": ok and prev == r["hash"]}


@app.get("/api/resolutions/{rid}/document")
def resolution_doc(rid: int, user=Depends(current_user), con=Depends(get_db)):
    r = con.execute("SELECT r.doc, r.doc_name, r.doc_mime, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or not r["doc"] or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "No document attached.")
    return download(r["doc"], r["doc_name"], r["doc_mime"])


# ---------------------------------------------------------------- budget, funds, documents
@app.get("/api/budget")
def budget(year: str = "", user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    years = sorted({r["year"] for r in con.execute("SELECT year FROM budget_lines WHERE gp_id=? UNION SELECT year FROM scheme_funds WHERE gp_id=? "
                                                   "UNION SELECT year FROM documents WHERE gp_id=? AND year<>''", (gp, gp, gp))}, reverse=True)
    y = year if year in years else (years[0] if years else "")
    lines = [dict(r) for r in con.execute("SELECT id, kind, head, amount, notes, updated_at FROM budget_lines WHERE gp_id=? AND year=? ORDER BY kind, amount DESC", (gp, y))]
    funds = [dict(r, balance=round(r["opening"] + r["received"] - r["spent"], 2)) for r in
             con.execute("SELECT id, scheme, opening, received, spent, updated_at FROM scheme_funds WHERE gp_id=? AND year=? ORDER BY received DESC", (gp, y))]
    docs = [dict(r) for r in con.execute("SELECT id, category, title, year, name, sha256, uploaded_at FROM documents WHERE gp_id=? ORDER BY uploaded_at DESC", (gp,))]
    rec = sum(l["amount"] for l in lines if l["kind"] == "receipt")
    exp = sum(l["amount"] for l in lines if l["kind"] == "expenditure")
    return {"years": years, "year": y, "lines": lines, "funds": funds, "documents": docs,
            "totals": {"receipts": round(rec, 2), "expenditure": round(exp, 2), "surplus": round(rec - exp, 2)}}


@app.post("/api/budget/lines", status_code=201)
def add_budget_line(body: BudgetLineIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    lid = con.execute("INSERT INTO budget_lines(gp_id,year,kind,head,amount,notes,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                      (gp, body.year, body.kind, _clean(body.head), body.amount, body.notes.strip(), user["id"], time.time())).lastrowid
    audit(con, request, user, "budget_line_added", f"{body.year} {body.kind} {body.head} ₹{body.amount}")
    return {"id": lid}


@app.delete("/api/budget/lines/{lid}")
def delete_budget_line(lid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT * FROM budget_lines WHERE id=?", (lid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("DELETE FROM budget_lines WHERE id=?", (lid,))
    audit(con, request, user, "budget_line_deleted", f"{r['year']} {r['kind']} {r['head']} ₹{r['amount']}")
    return {"ok": True}


@app.patch("/api/budget/lines/{lid}")
def edit_budget_line(lid: int, body: BudgetLinePatch, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT * FROM budget_lines WHERE id=?", (lid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("UPDATE budget_lines SET head=?, amount=?, notes=?, kind=? WHERE id=?",
                (_clean(body.head) if body.head is not None else r["head"], body.amount if body.amount is not None else r["amount"],
                 _clean(body.notes) if body.notes is not None else r["notes"], body.kind or r["kind"], lid))
    audit(con, request, user, "budget_line_edited", f"#{lid} {r['year']} {r['head']}", r["gp_id"])
    return {"ok": True}


@app.delete("/api/budget/funds/{fid}")
def delete_fund(fid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT * FROM scheme_funds WHERE id=?", (fid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("DELETE FROM scheme_funds WHERE id=?", (fid,))
    audit(con, request, user, "fund_deleted", f"{r['year']} {r['scheme']}", r["gp_id"])
    return {"ok": True}


@app.delete("/api/documents/{did}")
def delete_document(did: int, request: Request, user=Depends(official), con=Depends(get_db)):
    d = con.execute("SELECT id, gp_id, title, category FROM documents WHERE id=?", (did,)).fetchone()
    if not d or (user["role"] != "admin" and d["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Document not found.")
    con.execute("DELETE FROM documents WHERE id=?", (did,))
    audit(con, request, user, "document_deleted", f"#{did} {d['category']}: {d['title']}", d["gp_id"])
    return {"ok": True}


@app.delete("/api/resolutions/{rid}")
def delete_resolution(rid: int, request: Request, reason: str = "", user=Depends(official), con=Depends(get_db)):
    """Remove a resolution recorded by mistake. The removal and its reason stay in the audit log."""
    r = con.execute("SELECT r.id, r.number, r.subject, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Resolution not found.")
    if len(reason.strip()) < 5:
        raise HTTPException(422, "Give the reason for the change (at least 5 characters).")
    con.execute("DELETE FROM resolution_versions WHERE resolution_id=?", (rid,))
    con.execute("DELETE FROM resolutions WHERE id=?", (rid,))
    audit(con, request, user, "resolution_deleted", f"{r['number']} {r['subject']} – reason: {_clean(reason)[:200]}", r["gp_id"])
    return {"ok": True}


@app.post("/api/budget/funds")
def save_fund(body: FundIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    now = time.time()
    if not con.execute("UPDATE scheme_funds SET opening=?, received=?, spent=?, updated_by=?, updated_at=? WHERE gp_id=? AND year=? AND scheme=?",
                       (body.opening, body.received, body.spent, user["id"], now, gp, body.year, _clean(body.scheme))).rowcount:
        con.execute("INSERT INTO scheme_funds(gp_id,year,scheme,opening,received,spent,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (gp, body.year, _clean(body.scheme), body.opening, body.received, body.spent, user["id"], now))
    audit(con, request, user, "fund_saved", f"{body.year} {body.scheme}")
    return {"ok": True}


@app.post("/api/documents", status_code=201)
async def upload_document(request: Request, category: str = Form(...), title: str = Form(...), year: str = Form(""),
                          file: UploadFile = File(...), user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if category not in ("Budget", "Accounts", "Audit report", "GPDP", "Other"):
        raise HTTPException(422, "Choose a document category.")
    if year and not re.match(r"^\d{4}-\d{2}$", year):
        raise HTTPException(422, "Year must look like 2025-26.")
    data = await file.read(MAX_FILE + 1)
    kind, mime = sniff(data, ("pdf", "docx", "doc", "jpeg", "png"))
    did = con.execute("INSERT INTO documents(gp_id,category,title,year,data,name,mime,sha256,uploaded_by,uploaded_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (gp, category, _clean(title)[:150], year, data, safe_name(file.filename, kind), mime, hashlib.sha256(data).hexdigest(), user["id"], time.time())).lastrowid
    audit(con, request, user, "document_uploaded", f"#{did} {category}: {title}")
    return {"id": did}


@app.get("/api/documents/{did}")
def get_document(did: int, user=Depends(current_user), con=Depends(get_db)):
    d = con.execute("SELECT * FROM documents WHERE id=?", (did,)).fetchone()
    if not d or (user["role"] != "admin" and d["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Document not found.")
    return download(d["data"], d["name"], d["mime"])


# ---------------------------------------------------------------- works & social audit
@app.get("/api/works")
def works(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    rows = [dict(r) for r in con.execute(
        "SELECT w.*, (SELECT AVG(rating) FROM work_feedback f WHERE f.work_id=w.id) avg_rating, "
        "(SELECT COUNT(*) FROM work_feedback f WHERE f.work_id=w.id) ratings, "
        "(SELECT rating FROM work_feedback f WHERE f.work_id=w.id AND f.user_id=?) my_rating FROM works w WHERE w.gp_id=? ORDER BY w.updated_at DESC",
        (user["id"], gp))]
    for w in rows:
        w["avg_rating"] = round(float(w["avg_rating"]), 1) if w["avg_rating"] is not None else None
    return {"works": rows, "statuses": WORK_STATUSES}


@app.post("/api/works", status_code=201)
def add_work(body: WorkIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    wid = con.execute("INSERT INTO works(gp_id,name,scheme,ward,agency,sanctioned,start_date,end_date,created_by,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.name), _clean(body.scheme), _clean(body.ward), _clean(body.agency), body.sanctioned,
                       body.start_date, body.end_date, user["id"], time.time())).lastrowid
    audit(con, request, user, "work_added", f"#{wid} {body.name}")
    return {"id": wid}


@app.patch("/api/works/{wid}")
def update_work(wid: int, body: WorkPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    w = con.execute("SELECT * FROM works WHERE id=?", (wid,)).fetchone()
    if not w or (user["role"] != "admin" and w["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Work not found.")
    if body.status is not None and body.status not in WORK_STATUSES:
        raise HTTPException(422, "Unknown status.")
    progress = w["progress"] if body.progress is None else body.progress
    status = body.status or ("Completed" if progress == 100 else ("Ongoing" if progress > 0 and w["status"] == "Not started" else w["status"]))
    spent = w["spent"] if body.spent is None else body.spent
    con.execute("UPDATE works SET progress=?, status=?, spent=?, end_date=?, updated_at=? WHERE id=?",
                (progress, status, spent, body.end_date if body.end_date is not None else w["end_date"], time.time(), wid))
    for col in ("name", "scheme", "ward", "agency", "start_date"):
        val = getattr(body, col)
        if val is not None:
            con.execute(f"UPDATE works SET {col}=? WHERE id=?", (_clean(val), wid))
    if body.sanctioned is not None:
        con.execute("UPDATE works SET sanctioned=? WHERE id=?", (body.sanctioned, wid))
    audit(con, request, user, "work_updated", f"#{wid} {progress}% {status} spent ₹{spent}")
    return {"ok": True}


@app.delete("/api/works/{wid}")
def delete_work(wid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    w = con.execute("SELECT * FROM works WHERE id=?", (wid,)).fetchone()
    if not w or (user["role"] != "admin" and w["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Work not found.")
    con.execute("DELETE FROM work_feedback WHERE work_id=?", (wid,))
    con.execute("DELETE FROM works WHERE id=?", (wid,))
    audit(con, request, user, "work_deleted", f"#{wid} {w['name']}", w["gp_id"])
    return {"ok": True}


@app.post("/api/works/{wid}/feedback", status_code=201)
def work_feedback(wid: int, body: FeedbackIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    w = con.execute("SELECT gp_id FROM works WHERE id=?", (wid,)).fetchone()
    if not w or w["gp_id"] != user["gp_id"]:
        raise HTTPException(404, "Work not found.")
    now = time.time()
    if not con.execute("UPDATE work_feedback SET rating=?, comment=?, at=? WHERE work_id=? AND user_id=?", (body.rating, body.comment.strip(), now, wid, user["id"])).rowcount:
        con.execute("INSERT INTO work_feedback(work_id,user_id,rating,comment,at) VALUES(?,?,?,?,?)", (wid, user["id"], body.rating, body.comment.strip(), now))
    audit(con, request, user, "work_rated", f"#{wid} {body.rating}/5")
    return {"ok": True}


@app.get("/api/works/{wid}/feedback")
def work_feedback_list(wid: int, user=Depends(current_user), con=Depends(get_db)):
    w = con.execute("SELECT gp_id FROM works WHERE id=?", (wid,)).fetchone()
    if not w or (user["role"] != "admin" and w["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Work not found.")
    rows = con.execute("SELECT f.rating, f.comment, f.at, u.name FROM work_feedback f JOIN users u ON u.id=f.user_id WHERE f.work_id=? ORDER BY f.at DESC", (wid,)).fetchall()
    return {"feedback": [dict(r) for r in rows]}


# ---------------------------------------------------------------- grievances
def _griev(con, user, ref):
    g = con.execute("SELECT * FROM grievances WHERE ref=?", (ref.strip().upper(),)).fetchone()
    if not g:
        raise HTTPException(404, "No grievance with that reference number.")
    is_off = user["role"] == "admin" or (user["role"] == "official" and g["gp_id"] == user["gp_id"])
    if g["user_id"] != user["id"] and not is_off:
        raise HTTPException(404, "No grievance with that reference number.")
    return g, is_off


GRIEVANCE_STAGES = ["Submitted", "Accepted", "In progress", "Resolved"]


def _stage_of(status):
    """Where a grievance is on the citizen's tracker: Submitted -> Accepted -> In progress -> Resolved."""
    return {"Funding sanctioned": "In progress", "Reopened": "In progress", "Rejected": "Submitted"}.get(status, status) \
        if status in GRIEVANCE_STATUSES else "Submitted"


def _gview(g, owner=None):
    d = {k: g[k] for k in ("id", "ref", "category", "category_other", "subject", "details", "private", "status", "progress", "assigned_to", "funding_amount",
                           "funding_source", "funding_date", "expected_date", "lat", "lng", "rating", "feedback", "created_at", "updated_at", "resolved_at")}
    d["has_photo"] = bool(g["photo_mime"])
    d["delete_until"] = g["created_at"] + GRIEVANCE_UNDO_SECONDS
    d["stage"] = GRIEVANCE_STAGES.index(_stage_of(g["status"]))
    if "gp_name" in g.keys():
        d["panchayat"] = f"{g['gp_name']}, {g['gp_block']}, {g['gp_district']}"
    if owner:
        d["owner"], d["owner_mobile"] = owner
    return d


@app.post("/api/grievances", status_code=201)
async def new_grievance(request: Request, category: str = Form(...), subject: str = Form(...), details: str = Form(...),
                        category_other: str = Form(""), private: str = Form(""),
                        lat: Optional[float] = Form(None), lng: Optional[float] = Form(None), photo: Optional[UploadFile] = File(None),
                        user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    if category not in GRIEVANCE_CATEGORIES:
        raise HTTPException(422, "Choose a category from the list.")
    category_other = _clean(category_other)[:80] if category == "Other" else ""
    if category == "Other" and len(category_other) < 3:
        raise HTTPException(422, "You chose 'Other': type what the grievance is about.")
    subject, details = _clean(subject)[:150], details.strip()[:3000]
    if len(subject) < 4 or len(details) < 10:
        raise HTTPException(422, "Give a short subject and describe the problem (at least 10 characters).")
    if not limiter.allow(f"griev:{user['id']}", 10, 86400):
        raise HTTPException(429, "Daily limit reached. Visit the Panchayat office.")
    pdata, pmime = None, ""
    if photo is not None:
        raw = await photo.read(MAX_FILE + 1)
        if raw:
            _, pmime = sniff(raw, ("jpeg", "png"))
            pdata = raw
    if lat is not None and not (-90 <= lat <= 90 and lng is not None and -180 <= lng <= 180):
        lat = lng = None
    now = time.time()
    priv = int(category.startswith("Women") or private.lower() in ("1", "true", "on", "yes"))
    # Every grievance is assigned the moment it is submitted, so the citizen sees who handles it and by when.
    assignee, due = _default_assignee(con, gp), (datetime.now(IST) + timedelta(days=GRIEVANCE_DAYS)).strftime("%Y-%m-%d")
    for _ in range(5):
        ref = "SP" + datetime.now(IST).strftime("%y") + "-" + secrets.token_hex(3).upper()
        try:
            gid = con.execute("INSERT INTO grievances(gp_id,ref,user_id,category,category_other,subject,details,private,lat,lng,photo,photo_mime,created_at,updated_at,assigned_to,expected_date)"
                              " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (gp, ref, user["id"], category, category_other, subject, details, priv, lat, lng, pdata, pmime, now, now, assignee, due)).lastrowid
            break
        except db.IntegrityError:
            continue
    else:
        raise HTTPException(500, "Could not create a reference number. Try again.")
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,at) VALUES(?,?,'citizen','status',?,?)",
                (gid, user["id"], "Submitted", now))
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,meta,at) VALUES(?,NULL,'official','assign','',?,?)",
                (gid, json.dumps({"assigned_to": assignee, "expected_date": due, "auto": True}), now))
    audit(con, request, user, "grievance_created", ref)
    return {"ref": ref, "private": bool(priv), "assigned_to": assignee, "expected_date": due, "delete_until": now + GRIEVANCE_UNDO_SECONDS}


GRIEVANCE_DAYS = 30           # target date shown at once; the official can change it
GRIEVANCE_UNDO_SECONDS = 300  # a citizen may withdraw a grievance within 5 minutes of submitting it


def _default_assignee(con, gp):
    """The panchayat's own official on this site (President first, then Secretary, then anyone), else the Secretary's office."""
    r = con.execute("SELECT name, designation FROM users WHERE role='official' AND gp_id=? AND deleted_at IS NULL AND active=1 ORDER BY "
                    "CASE designation WHEN 'Village Panchayat President' THEN 0 WHEN 'Special Officer' THEN 1 WHEN 'Panchayat Secretary' THEN 2 ELSE 3 END, id LIMIT 1",
                    (gp,)).fetchone()
    if r:
        return f"{r['name']} ({r['designation']})" if r["designation"] else r["name"]
    g = con.execute("SELECT name FROM gps WHERE id=?", (gp,)).fetchone()
    return f"Panchayat Secretary, {g['name']} Village Panchayat" if g else "Panchayat Secretary"


class GrievanceDeleteIn(BaseModel):
    reason: str = Field("", max_length=300)


@app.delete("/api/grievances/{ref}")
def delete_grievance(ref: str, request: Request, body: Optional[GrievanceDeleteIn] = None, reason: str = "",
                     user=Depends(current_user), con=Depends(get_db)):
    """The citizen can take back a grievance within 5 minutes. The administrator can delete any grievance (spam, duplicate,
    abusive...) with a reason; the citizen then gets a notice on the website/app and, if they have an email, an email."""
    g = con.execute("SELECT id, user_id, created_at, subject, ref FROM grievances WHERE ref=?", (ref.strip().upper(),)).fetchone()
    admin = user["role"] == "admin"
    if not g or (g["user_id"] != user["id"] and not admin):
        raise HTTPException(404, "No grievance with that reference number.")
    why = ((body.reason if body else "") or reason or "").strip()[:300]
    if g["user_id"] != user["id"]:
        if len(why) < 3:
            raise HTTPException(422, "Please give a reason. The citizen will see it.")
    elif time.time() - g["created_at"] > GRIEVANCE_UNDO_SECONDS and not admin:
        raise HTTPException(409, "A grievance can only be deleted within 5 minutes of submitting it. Add a message instead.")
    con.execute("DELETE FROM grievance_messages WHERE grievance_id=?", (g["id"],))
    con.execute("DELETE FROM grievances WHERE id=?", (g["id"],))
    audit(con, request, user, "grievance_deleted", f"{g['ref']}" + (f": {why}" if why else ""))
    if g["user_id"] != user["id"]:
        title = f"Your grievance {g['ref']} was removed"
        text = f"\u201c{g['subject']}\u201d was removed by the administrator. Reason: {why}"
        # Stored as subject + reason; the page words the notice in the visitor's language.
        con.execute("INSERT INTO user_notes(user_id,kind,title,body,ref,created_at) VALUES(?,?,?,?,?,?)",
                    (g["user_id"], "grievance_deleted", g["subject"], why, g["ref"], time.time()))
        owner = con.execute("SELECT * FROM users WHERE id=?", (g["user_id"],)).fetchone()
        if owner:
            notify(owner, f"MeiKural Sabha: {title}", text + "\n\nYou can raise it again on the Grievances page if the problem is still there.")
    return {"ok": True}


@app.get("/api/me/notes")
def my_notes(user=Depends(current_user), con=Depends(get_db)):
    """Personal notices for this account (for example: the administrator removed your grievance). Newest first."""
    rows = con.execute("SELECT id, kind, title, body, ref, created_at, read_at FROM user_notes WHERE user_id=? "
                       "ORDER BY id DESC LIMIT 30", (user["id"],)).fetchall()
    return {"notes": [dict(r) for r in rows]}


@app.post("/api/me/notes/{note_id}/read")
def read_note(note_id: int, user=Depends(current_user), con=Depends(get_db)):
    con.execute("UPDATE user_notes SET read_at=? WHERE id=? AND user_id=? AND read_at IS NULL", (time.time(), note_id, user["id"]))
    return {"ok": True}


# ---------------------------------------------------------------- the bell: every alert for this account in one list
# YKB (8 Dec 2026): alerts and notifications get their own place, a bell with an unread count. One request gathers the
# personal notices, grievance updates, upcoming meetings and camps, village notices and the person's own health
# reminders (only "a medicine reminder is due", never what it is for). Read marks are kept per account (alert_reads).
ALERT_DAYS = 30


def _alerts(con, user):
    now, uid, gp, role = time.time(), user["id"], user["gp_id"], user["role"]
    since = now - ALERT_DAYS * 86400
    out = []
    add = lambda key, kind, at, **kw: out.append({"key": key, "kind": kind, "at": at, **kw})  # noqa: E731
    for r in con.execute("SELECT id, kind, title, body, ref, created_at, read_at FROM user_notes WHERE user_id=? AND created_at>=? "
                         "ORDER BY id DESC LIMIT 30", (uid, since)):
        add(f"n:{r['id']}", r["kind"] if r["kind"] == "grievance_deleted" else "note", r["created_at"], title=r["title"], body=r["body"],
            ref=r["ref"], note=r["id"], read=bool(r["read_at"]))
    if role == "citizen":  # replies and status changes from officials on my grievances
        for r in con.execute(
                "SELECT m.id, m.kind, m.body, m.meta, m.at, g.ref, g.subject, g.status FROM grievance_messages m JOIN grievances g ON g.id=m.grievance_id "
                "WHERE g.user_id=? AND m.author_role<>'citizen' AND m.internal=0 AND m.at>=? ORDER BY m.at DESC LIMIT 30", (uid, since)):
            add(f"g:{r['id']}", "grievance_update", r["at"], ref=r["ref"], title=r["subject"], body=r["body"], status=r["status"], what=r["kind"],
                link="#grievance?ref=" + r["ref"])
    else:  # officials and the administrator: new grievances, and citizens' new messages on them
        gw, ga = ("g.gp_id=?", (gp,)) if role != "admin" or gp else ("1=1", ())
        for r in con.execute(f"SELECT g.ref, g.subject, g.category, g.created_at FROM grievances g WHERE {gw} AND g.created_at>=? "
                             "ORDER BY g.created_at DESC LIMIT 20", (*ga, now - 14 * 86400)):
            add(f"gn:{r['ref']}", "grievance_new", r["created_at"], ref=r["ref"], title=r["subject"], body=r["category"], link="#grievance?ref=" + r["ref"])
        for r in con.execute(
                f"SELECT m.id, m.body, m.at, g.ref, g.subject FROM grievance_messages m JOIN grievances g ON g.id=m.grievance_id "
                f"WHERE {gw} AND m.author_role='citizen' AND m.at>=? ORDER BY m.at DESC LIMIT 20", (*ga, now - 14 * 86400)):
            add(f"g:{r['id']}", "grievance_reply", r["at"], ref=r["ref"], title=r["subject"], body=r["body"], link="#grievance?ref=" + r["ref"])
    if gp:
        for r in con.execute("SELECT id, kind, title, occasion, venue, starts_at, ends_at FROM meetings WHERE gp_id=? AND ends_at>=? AND starts_at<=? "
                             "ORDER BY starts_at LIMIT 5", (gp, now, now + 7 * 86400)):
            add(f"m:{r['id']}", "meeting_live" if r["starts_at"] <= now else "meeting", min(r["starts_at"], now), title=r["title"], body=r["venue"],
                event_at=r["starts_at"], link="#meetings")
        for r in con.execute("SELECT id, title, camp_type, venue, starts_at FROM camps WHERE gp_id=? AND cancelled=0 AND ends_at>=? AND starts_at<=? "
                             "ORDER BY starts_at LIMIT 5", (gp, now, now + 7 * 86400)):
            add(f"c:{r['id']}", "camp", min(r["starts_at"], now), title=r["title"], body=r["venue"], event_at=r["starts_at"], link="#health")
        for r in con.execute(f"SELECT {_NOTICE_COLS} FROM announcements a LEFT JOIN users u ON u.id=a.created_by "
                             f"WHERE {_NOTICE_AREA} AND (a.created_at>=? OR a.event_at>=?) ORDER BY a.created_at DESC LIMIT 20",
                             (gp, gp, gp, since, now)):
            add(f"a:{r['id']}", "notice", r["created_at"], title=r["title"], body=r["body"], event_at=r["event_at"], notice=r["id"],
                by=r["by_name"] or "", link="#home")
    try:  # the person's own Health ReportMate reminders due in the next day (what they are for stays private)
        soon = datetime.now(IST).replace(tzinfo=None)
        for r in con.execute("SELECT id, kind, due_at FROM hr_reminders WHERE user_id=? AND status='pending' ORDER BY due_at LIMIT 20", (uid,)):
            due = hrm_reminders.parse(r["due_at"])
            if -12 * 3600 <= (due - soon).total_seconds() <= 24 * 3600:
                add(f"h:{r['id']}:{r['due_at']}", "health_" + (r["kind"] if r["kind"] in ("medicine", "test", "appointment") else "reminder"),
                    min(due.replace(tzinfo=IST).timestamp(), now), event_at=due.replace(tzinfo=IST).timestamp(), link="#hrm")
    except Exception:
        pass
    keys = [x["key"] for x in out]
    read = set()
    for i in range(0, len(keys), 200):
        part = keys[i:i + 200]
        if part:
            read |= {r[0] for r in con.execute(f"SELECT k FROM alert_reads WHERE user_id=? AND k IN ({','.join('?' * len(part))})", (uid, *part))}
    for x in out:
        x["read"] = x.get("read") or x["key"] in read
    out.sort(key=lambda x: -x["at"])
    return out[:60]


@app.get("/api/me/alerts")
def my_alerts(user=Depends(current_user), con=Depends(get_db)):
    items = _alerts(con, user)
    return {"alerts": items, "unread": sum(1 for x in items if not x["read"])}


class AlertsReadIn(BaseModel):
    keys: list[str] = Field(default_factory=list, max_length=100)
    all: bool = False


@app.post("/api/me/alerts/read")
def read_alerts(body: AlertsReadIn, user=Depends(current_user), con=Depends(get_db)):
    keys = [x["key"] for x in _alerts(con, user)] if body.all else [k[:80] for k in body.keys if k]
    now = time.time()
    for k in dict.fromkeys(keys):
        con.execute("INSERT OR IGNORE INTO alert_reads(user_id,k,at) VALUES(?,?,?)", (user["id"], k, now))
        if k.startswith("n:") and k[2:].isdigit():
            con.execute("UPDATE user_notes SET read_at=? WHERE id=? AND user_id=? AND read_at IS NULL", (now, int(k[2:]), user["id"]))
    con.execute("DELETE FROM alert_reads WHERE user_id=? AND at<?", (user["id"], now - 90 * 86400))
    return {"ok": True}


@app.get("/api/grievances")
def grievances(scope: str = "mine", status: str = "", category: str = "", gp_id: Optional[int] = None,
                user=Depends(current_user), con=Depends(get_db)):
    if scope == "all":
        if user["role"] not in ("official", "admin"):
            raise HTTPException(403, "Only officials can see all grievances.")
        q = ("SELECT g.*, u.name owner, u.mobile owner_mobile, p.name gp_name, p.block gp_block, p.district gp_district "
             "FROM grievances g JOIN users u ON u.id=g.user_id JOIN gps p ON p.id=g.gp_id WHERE 1=1")
        args, where = [], ""
        if user["role"] == "admin":  # the administrator sees every panchayat, or one chosen with gp_id
            if gp_id:
                where = " AND g.gp_id=?"; args.append(gp_id)
        else:
            where = " AND g.gp_id=?"; args.append(my_gp(user))
        cargs = list(args)
        q += where
        if status:
            q += " AND g.status=?"; args.append(status)
        if category:
            q += " AND g.category=?"; args.append(category)
        rows = con.execute(q + " ORDER BY (g.status IN ('Resolved','Rejected')), g.created_at DESC LIMIT 500", tuple(args)).fetchall()
        counts = {r["status"]: r["n"] for r in con.execute("SELECT g.status, COUNT(*) n FROM grievances g WHERE 1=1" + where + " GROUP BY g.status", tuple(cargs))}
        return {"grievances": [_gview(r, (r["owner"], r["owner_mobile"])) for r in rows], "counts": counts,
                "statuses": GRIEVANCE_STATUSES, "categories": GRIEVANCE_CATEGORIES, "all_panchayats": user["role"] == "admin" and not gp_id}
    rows = con.execute("SELECT * FROM grievances WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    return {"grievances": [_gview(r) for r in rows], "categories": GRIEVANCE_CATEGORIES, "stages": GRIEVANCE_STAGES}


@app.get("/api/grievances/{ref}")
def grievance_detail(ref: str, user=Depends(current_user), con=Depends(get_db)):
    g, is_off = _griev(con, user, ref)
    q = "SELECT m.kind, m.body, m.meta, m.internal, m.at, m.author_role, u.name author FROM grievance_messages m LEFT JOIN users u ON u.id=m.author_id WHERE m.grievance_id=?"
    if not is_off:
        q += " AND m.internal=0"
    msgs = [dict(r, meta=json.loads(r["meta"] or "{}")) for r in con.execute(q + " ORDER BY m.id", (g["id"],))]
    owner = con.execute("SELECT name, mobile FROM users WHERE id=?", (g["user_id"],)).fetchone()
    return {"grievance": _gview(g, (owner["name"], owner["mobile"]) if is_off else None), "messages": msgs,
            "can_manage": is_off, "is_owner": g["user_id"] == user["id"], "statuses": GRIEVANCE_STATUSES, "stages": GRIEVANCE_STAGES}


@app.get("/api/grievances/{ref}/photo")
def grievance_photo(ref: str, user=Depends(current_user), con=Depends(get_db)):
    g, _ = _griev(con, user, ref)
    if not g["photo"]:
        raise HTTPException(404, "No photo attached.")
    return RawResponse(bytes(g["photo"]), media_type=g["photo_mime"], headers={"Cache-Control": "private, no-store"})


@app.post("/api/grievances/{ref}/messages", status_code=201)
def grievance_message(ref: str, body: GrievanceMsgIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    g, is_off = _griev(con, user, ref)
    role = "official" if (is_off and g["user_id"] != user["id"]) else "citizen"
    now = time.time()
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,at) VALUES(?,?,?,?,?,?)",
                (g["id"], user["id"], role, "message", body.body.strip(), now))
    con.execute("UPDATE grievances SET updated_at=? WHERE id=?", (now, g["id"]))
    audit(con, request, user, "grievance_message", g["ref"])
    return {"ok": True}


@app.post("/api/grievances/{ref}/action")
def grievance_action(ref: str, body: GrievanceActionIn, request: Request, user=Depends(official), con=Depends(get_db)):
    g, is_off = _griev(con, user, ref)
    if not is_off:
        raise HTTPException(403, "Only officials of this Panchayat can act on it.")
    now, a, meta, sets = time.time(), body.action, {}, {}
    msg = body.message.strip()
    if a == "accept":
        sets["status"] = "Accepted"
        if body.assigned_to: sets["assigned_to"] = _clean(body.assigned_to); meta["assigned_to"] = sets["assigned_to"]
        if body.expected_date: sets["expected_date"] = body.expected_date; meta["expected_date"] = body.expected_date
    elif a == "reject":
        if len(msg) < 5:
            raise HTTPException(422, "Give the reason for rejecting the grievance.")
        sets["status"] = "Rejected"
    elif a == "progress":
        if body.progress is None:
            raise HTTPException(422, "Enter the progress in percent.")
        sets["progress"] = body.progress; meta["progress"] = body.progress
        sets["status"] = "In progress" if g["status"] not in ("Funding sanctioned",) else g["status"]
        if body.expected_date: sets["expected_date"] = body.expected_date; meta["expected_date"] = body.expected_date
    elif a == "funding":
        if body.funding_amount is None or not body.funding_source.strip():
            raise HTTPException(422, "Enter the amount sanctioned and the fund source.")
        sets.update(status="Funding sanctioned", funding_amount=body.funding_amount, funding_source=_clean(body.funding_source), funding_date=body.funding_date)
        meta.update(amount=body.funding_amount, source=sets["funding_source"], date=body.funding_date)
    elif a == "assign":
        if not body.assigned_to.strip():
            raise HTTPException(422, "Enter who the grievance is assigned to.")
        sets["assigned_to"] = _clean(body.assigned_to); meta["assigned_to"] = sets["assigned_to"]
    elif a == "resolve":
        if len(msg) < 5:
            raise HTTPException(422, "Describe what was done to resolve it.")
        sets.update(status="Resolved", progress=100, resolved_at=now)
    if g["status"] in ("Resolved", "Rejected") and a not in ("note", "accept"):
        raise HTTPException(409, f"This grievance is {g['status'].lower()}. Accept it again first if it needs more work.")
    if sets:
        sets["updated_at"] = now
        con.execute("UPDATE grievances SET " + ", ".join(f"{k}=?" for k in sets) + " WHERE id=?", tuple(sets.values()) + (g["id"],))
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,meta,internal,at) VALUES(?,?,?,?,?,?,?,?)",
                (g["id"], user["id"], "official", a, msg, json.dumps(meta), 1 if a == "note" else 0, now))
    audit(con, request, user, "grievance_" + a, g["ref"])
    return {"ok": True, "status": sets.get("status", g["status"])}


@app.post("/api/grievances/{ref}/feedback")
def grievance_feedback(ref: str, body: GrievanceFeedbackIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    g, _ = _griev(con, user, ref)
    if g["user_id"] != user["id"]:
        raise HTTPException(403, "Only the person who raised it can give feedback.")
    if g["status"] != "Resolved":
        raise HTTPException(409, "Feedback can be given once the grievance is resolved.")
    if g["rating"]:  # YKB's rule (9 Dec 2026): feedback on a grievance can be given only once
        raise HTTPException(409, "Feedback has already been given for this grievance. It can be given only once.")
    now = time.time()
    status = g["status"]
    if body.reopen:
        if now - (g["resolved_at"] or now) > 15 * 86400:
            raise HTTPException(409, "Grievances can be reopened within 15 days of resolution. Please raise a new one.")
        status = "Reopened"
    con.execute("UPDATE grievances SET rating=?, feedback=?, status=?, updated_at=? WHERE id=?", (body.rating, body.comment.strip(), status, now, g["id"]))
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,meta,at) VALUES(?,?,'citizen',?,?,?,?)",
                (g["id"], user["id"], "reopen" if body.reopen else "feedback", body.comment.strip(), json.dumps({"rating": body.rating}), now))
    audit(con, request, user, "grievance_feedback", f"{g['ref']} {body.rating}/5{' reopened' if body.reopen else ''}")
    return {"ok": True, "status": status}


# ---------------------------------------------------------------- health camps
def _camp_view(r, now, day0, day1):
    when = "past" if r["ends_at"] < now else ("today" if r["starts_at"] < day1 and r["ends_at"] >= day0 else "upcoming")
    return dict(r, when=when)


@app.get("/api/camps")
def camps(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    now = time.time(); d0, d1 = ist_day_bounds(now)
    rows = con.execute("SELECT c.id, c.title, c.camp_type, c.organiser, c.venue, c.starts_at, c.ends_at, c.capacity, c.services, c.contact_phone, c.notes, c.cancelled, "
                       "(SELECT COUNT(*) FROM camp_regs r WHERE r.camp_id=c.id) registered FROM camps c WHERE c.gp_id=? ORDER BY c.starts_at DESC", (gp,)).fetchall()
    mine = {}
    for r in con.execute("SELECT r.id, r.camp_id, r.name, r.age, r.gender, r.relation, r.token, r.attended FROM camp_regs r JOIN camps c ON c.id=r.camp_id "
                         "WHERE r.user_id=? AND c.gp_id=? ORDER BY r.id", (user["id"], gp)):
        mine.setdefault(r["camp_id"], []).append(dict(r))
    return {"camps": [dict(_camp_view(r, now, d0, d1), mine=mine.get(r["id"], [])) for r in rows], "types": CAMP_TYPES}


HV_MIN_PEOPLE = 5  # report results are shown only from this many people up, so no one can be singled out


@app.get("/api/health/village")
def village_health(user=Depends(current_user), con=Depends(get_db)):
    """Counts only (no names, ages of individuals or report contents) for the village health dashboard."""
    gp = my_gp(user)
    now = time.time()
    camps = con.execute("SELECT COUNT(*) n FROM camps WHERE gp_id=? AND cancelled=0 AND starts_at<=?", (gp, now)).fetchone()["n"]
    regs = con.execute("SELECT r.gender, r.age, r.attended FROM camp_regs r JOIN camps c ON c.id=r.camp_id WHERE c.gp_id=? AND c.cancelled=0",
                       (gp,)).fetchall()
    bands = [("0–17", 0, 17), ("18–44", 18, 44), ("45–59", 45, 59), ("60+", 60, 200)]
    out = {"camps_held": camps, "registered": len(regs), "attended": sum(1 for r in regs if r["attended"]),
           "gender": {g: sum(1 for r in regs if r["gender"] == g) for g in ("female", "male", "other")},
           "ages": [[b, sum(1 for r in regs if r["age"] is not None and lo <= r["age"] <= hi)] for b, lo, hi in bands],
           "people_with_reports": 0, "levels": None, "min_people": HV_MIN_PEOPLE}
    try:  # latest report level per person (family member) among citizens of this panchayat
        rows = con.execute(
            "SELECT r.member_id, r.level, r.report_date, r.id FROM hr_reports r JOIN users u ON u.id=r.user_id "
            "WHERE u.gp_id=? AND u.deleted_at IS NULL", (gp,)).fetchall()
    except Exception:
        rows = []
    latest = {}
    for r in rows:
        k = r["member_id"]
        if k not in latest or (r["report_date"], r["id"]) > (latest[k]["report_date"], latest[k]["id"]):
            latest[k] = r
    out["people_with_reports"] = len(latest)
    if len(latest) >= HV_MIN_PEOPLE:
        lv = [0, 0, 0, 0]
        for r in latest.values():
            lv[max(0, min(3, int(r["level"] or 0)))] += 1
        out["levels"] = lv
    return out


@app.post("/api/camps", status_code=201)
def add_camp(body: CampIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if body.camp_type not in CAMP_TYPES:
        raise HTTPException(422, "Choose the camp type from the list.")
    cid = con.execute("INSERT INTO camps(gp_id,title,camp_type,organiser,venue,starts_at,ends_at,capacity,services,contact_phone,notes,created_by,created_at)"
                      " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.title), body.camp_type, _clean(body.organiser), _clean(body.venue), body.starts_at,
                       body.starts_at + body.duration_minutes * 60, body.capacity, body.services.strip(), body.contact_phone.strip(),
                       body.notes.strip(), user["id"], time.time())).lastrowid
    audit(con, request, user, "camp_created", f"#{cid} {body.title}")
    return {"id": cid}


@app.post("/api/camps/{cid}/cancel")
def cancel_camp(cid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    c = con.execute("SELECT * FROM camps WHERE id=?", (cid,)).fetchone()
    if not c or (user["role"] != "admin" and c["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Camp not found.")
    con.execute("UPDATE camps SET cancelled=1 WHERE id=?", (cid,))
    audit(con, request, user, "camp_cancelled", f"#{cid}")
    return {"ok": True}


@app.post("/api/camps/{cid}/registrations", status_code=201)
def register_camp(cid: int, body: CampRegIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    c = con.execute("SELECT * FROM camps WHERE id=?", (cid,)).fetchone()
    if not c or c["gp_id"] != user["gp_id"]:
        raise HTTPException(404, "Camp not found.")
    if c["cancelled"]:
        raise HTTPException(409, "This camp has been cancelled.")
    if c["ends_at"] < time.time():
        raise HTTPException(409, "This camp is over.")
    have = con.execute("SELECT COUNT(*) FROM camp_regs WHERE camp_id=? AND user_id=?", (cid, user["id"])).fetchone()[0]
    if have + len(body.people) > 10:
        raise HTTPException(409, "You can register up to 10 family members for one camp.")
    taken = con.execute("SELECT COUNT(*) FROM camp_regs WHERE camp_id=?", (cid,)).fetchone()[0]
    if taken + len(body.people) > c["capacity"]:
        raise HTTPException(409, f"Only {max(0, c['capacity'] - taken)} place(s) left.")
    out = []
    con.execute("BEGIN")
    try:
        for p in body.people:
            n = con.execute("SELECT COUNT(*) FROM camp_regs WHERE camp_id=?", (cid,)).fetchone()[0] + 1
            token = f"C{cid}-{n:04d}"
            con.execute("INSERT INTO camp_regs(camp_id,user_id,name,name_key,age,gender,relation,token,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                        (cid, user["id"], p.name, name_key(p.name), p.age, p.gender, p.relation, token, time.time()))
            out.append({"name": p.name, "token": token})
        con.execute("COMMIT")
    except db.IntegrityError:
        con.execute("ROLLBACK")
        raise HTTPException(409, "One of these people is already registered for this camp.")
    audit(con, request, user, "camp_registered", f"#{cid}: {len(out)} people")
    return {"registered": out}


@app.delete("/api/camps/registrations/{rid}")
def cancel_registration(rid: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
    r = con.execute("SELECT r.*, c.gp_id FROM camp_regs r JOIN camps c ON c.id=r.camp_id WHERE r.id=?", (rid,)).fetchone()
    is_off = user["role"] == "admin" or (user["role"] == "official" and r and r["gp_id"] == user["gp_id"])
    if not r or (r["user_id"] != user["id"] and not is_off):
        raise HTTPException(404, "Registration not found.")
    con.execute("DELETE FROM camp_regs WHERE id=?", (rid,))
    audit(con, request, user, "camp_registration_cancelled", f"{r['token']}")
    return {"ok": True}


@app.get("/api/camps/{cid}/registrations")
def camp_registrations(cid: int, user=Depends(official), con=Depends(get_db)):
    c = con.execute("SELECT gp_id FROM camps WHERE id=?", (cid,)).fetchone()
    if not c or (user["role"] != "admin" and c["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Camp not found.")
    rows = con.execute("SELECT r.id, r.token, r.name, r.age, r.gender, r.relation, r.attended, u.name registered_by, u.mobile FROM camp_regs r "
                       "JOIN users u ON u.id=r.user_id WHERE r.camp_id=? ORDER BY r.id", (cid,)).fetchall()
    return {"registrations": [dict(r, mobile=mask(r["mobile"])) for r in rows]}


@app.post("/api/camps/registrations/{rid}/attended")
def mark_attended(rid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT r.id, r.attended, c.gp_id FROM camp_regs r JOIN camps c ON c.id=r.camp_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Registration not found.")
    con.execute("UPDATE camp_regs SET attended=? WHERE id=?", (0 if r["attended"] else 1, rid))
    return {"attended": not r["attended"]}


# ---------------------------------------------------------------- women empowerment
@app.get("/api/women")
def women(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    now = time.time()
    g = con.execute(  # the panchayat and all its counts in one round trip
        "SELECT g.pai2_themes, g.block_id, g.district_id, "
        "(SELECT COUNT(*) FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.gp_id=g.id AND m.kind IN ('gram','special')) n, "
        "(SELECT COUNT(*) FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.gp_id=g.id AND m.kind IN ('gram','special') AND c.gender='female') w, "
        "(SELECT COUNT(*) FROM grievances x WHERE x.gp_id=g.id AND x.private=1) wn, "
        "(SELECT COUNT(*) FROM grievances x WHERE x.gp_id=g.id AND x.private=1 AND x.status='Resolved') wr "
        "FROM gps g WHERE g.id=?", (gp,)).fetchone()
    n, w = (int(g["n"] or 0), int(g["w"] or 0)) if g else (0, 0)
    wg = {"n": g["wn"], "r": g["wr"]} if g else {"n": 0, "r": 0}
    mahila = [dict(r) for r in con.execute("SELECT id, title, venue, starts_at, ends_at FROM meetings WHERE gp_id=? AND kind='mahila' ORDER BY starts_at DESC", (gp,))]
    shgs = [dict(r) for r in con.execute("SELECT * FROM shgs WHERE gp_id=? ORDER BY name", (gp,))]
    t9 = json.loads(g["pai2_themes"])[8] if g and g["pai2_themes"] else None
    trainings = [dict(r) for r in con.execute("SELECT id, title, camp_type, venue, starts_at, ends_at FROM camps WHERE gp_id=? AND camp_type IN ('Skill training','Women''s health') AND cancelled=0 AND ends_at>=? ORDER BY starts_at", (gp, now))]
    return {"attendance": n, "women": w, "women_share": round(100 * w / n) if n else None,
            "mahila_sabhas": mahila, "mahila_held": sum(1 for x in mahila if x["starts_at"] <= now),
            "women_grievances": int(wg["n"] or 0), "women_grievances_resolved": int(wg["r"] or 0),
            "shgs": shgs, "shg_members": sum(s["members"] for s in shgs),
            "pai_women": {"score": t9[0], "grade": t9[1]} if t9 else None,
            "block_avg": (_group_stats(con, "block", g["block_id"])["themes"] or [None] * 9)[8] if g else None,
            "district_avg": (_group_stats(con, "district", g["district_id"])["themes"] or [None] * 9)[8] if g else None,
            "trainings": trainings, "schemes": WOMEN_SCHEMES, "helplines": HELPLINES,
            "trend": _women_trend(con, gp),
            "activities": [dict(r) for r in con.execute("SELECT id, title, kind, held_on, description, participants FROM women_activities WHERE gp_id=? ORDER BY held_on DESC, id DESC LIMIT 100", (gp,))],
            "local_schemes": [dict(r) for r in con.execute("SELECT id, name, kind, description, eligibility, benefit, how_to_apply, url FROM women_schemes WHERE gp_id=? ORDER BY id DESC", (gp,))]}


def _women_trend(con, gp):
    """Women and total check-ins at the last 8 held gram / special / mahila sabhas, oldest first (only meetings with check-ins)."""
    rows = con.execute(
        "SELECT m.id, m.kind, m.occasion, m.title, m.starts_at, COUNT(c.id) n, SUM(CASE WHEN c.gender='female' THEN 1 ELSE 0 END) w "
        "FROM meetings m JOIN checkins c ON c.meeting_id=m.id WHERE m.gp_id=? AND m.starts_at<=? "
        "GROUP BY m.id, m.kind, m.occasion, m.title, m.starts_at ORDER BY m.starts_at DESC LIMIT 8", (gp, time.time())).fetchall()
    return [{"id": r["id"], "kind": r["kind"], "occasion": r["occasion"], "title": r["title"], "starts_at": r["starts_at"],
             "total": int(r["n"] or 0), "women": int(r["w"] or 0)} for r in reversed(rows)]


def _gp_owned(con, user, table, rid):
    r = con.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    return r


@app.post("/api/women/activities", status_code=201)
def add_women_activity(body: WomenActivityIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if body.held_on and not re.match(r"^\d{4}-\d{2}-\d{2}$", body.held_on):
        raise HTTPException(422, "Enter a valid date.")
    aid = con.execute("INSERT INTO women_activities(gp_id,title,kind,held_on,description,participants,created_by,created_at) VALUES(?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.title), _clean(body.kind), body.held_on, body.description.strip(), body.participants, user["id"], time.time())).lastrowid
    audit(con, request, user, "women_activity_added", body.title, gp)
    return {"id": aid}


@app.delete("/api/women/activities/{aid}")
def delete_women_activity(aid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = _gp_owned(con, user, "women_activities", aid)
    con.execute("DELETE FROM women_activities WHERE id=?", (aid,))
    audit(con, request, user, "women_activity_removed", r["title"], r["gp_id"])
    return {"ok": True}


@app.post("/api/women/schemes", status_code=201)
def add_women_scheme(body: WomenSchemeIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    sid = con.execute("INSERT INTO women_schemes(gp_id,name,kind,description,eligibility,benefit,how_to_apply,url,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.name), _clean(body.kind), body.description.strip(), body.eligibility.strip(), body.benefit.strip(),
                       body.how_to_apply.strip(), body.url, user["id"], time.time())).lastrowid
    audit(con, request, user, "women_scheme_added", body.name, gp)
    return {"id": sid}


@app.delete("/api/women/schemes/{sid}")
def delete_women_scheme(sid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = _gp_owned(con, user, "women_schemes", sid)
    con.execute("DELETE FROM women_schemes WHERE id=?", (sid,))
    audit(con, request, user, "women_scheme_removed", r["name"], r["gp_id"])
    return {"ok": True}


# ---------------------------------------------------------------- notices to villagers
ANNOUNCE_EMAIL_CAP = 5000  # per notice and channel; anyone past it is counted as skipped and shown to the sender


def _fmt_ist(ts) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%d %b %Y, %I:%M %p IST")


def _scope_where(con, gp, scope):
    """(SQL on users.gp_id, args, label, scope_id) for a notice to a village panchayat, its block or its district."""
    g = con.execute("SELECT id, name, block, block_id, district, district_id FROM gps WHERE id=?", (gp,)).fetchone()
    if scope == "block" and g:
        return "gp_id IN (SELECT id FROM gps WHERE block_id=?)", (g["block_id"],), f"{g['block']} Block", g["block_id"]
    if scope == "district" and g:
        return "gp_id IN (SELECT id FROM gps WHERE district_id=?)", (g["district_id"],), f"{g['district']} District", g["district_id"]
    return "gp_id=?", (gp,), (f"{g['name']} Village Panchayat" if g else "Your Village Panchayat"), gp


def _scope_for(user, scope):
    if scope != "village" and user["role"] != "admin":
        raise HTTPException(403, "Only the administrator can send a notice to a whole block or district.")
    return scope


def _notice_recipients(con, gp, count=False, scope="village", kind="email"):
    """Everyone registered in the area with an email address (kind=email) or a mobile number (kind=sms): every citizen
    and every Panchayat official / administrator of that area (YKB, 8 Dec 2026). Officials come first, so a daily cap
    never leaves them out. Each address or number appears once."""
    where, args, _, _ = _scope_where(con, gp, scope)
    col = "email" if kind == "email" else "mobile"
    q = f"FROM users WHERE {where} AND deleted_at IS NULL AND active=1 AND {col} IS NOT NULL AND {col}<>''"
    if count:
        return con.execute("SELECT COUNT(*) " + q, args).fetchone()[0]
    rows = con.execute(f"SELECT name, role, {col} " + q + " ORDER BY CASE WHEN role='citizen' THEN 1 ELSE 0 END, id", args).fetchall()
    out, seen = [], set()
    for r in rows:
        key = (r[col] or "").strip().lower() if kind == "email" else re.sub(r"\D", "", r[col] or "")[-10:]
        if key and key not in seen:
            seen.add(key)
            out.append(r)
    return out


def _officials_count(con, gp, scope="village"):
    where, args, _, _ = _scope_where(con, gp, scope)
    return con.execute(f"SELECT COUNT(*) FROM users WHERE {where} AND deleted_at IS NULL AND active=1 AND role<>'citizen'", args).fetchone()[0]


_NOTICE_COLS = ("a.id, a.gp_id, a.title, a.body, a.meeting_id, a.emailed, a.smsed, a.whatsapped, a.scope, a.event_at, a.created_at, "
                "u.name by_name, u.designation by_designation")
_NOTICE_AREA = ("(a.gp_id=? OR (a.scope='block' AND a.scope_id=(SELECT block_id FROM gps WHERE id=?)) "
                "OR (a.scope='district' AND a.scope_id=(SELECT district_id FROM gps WHERE id=?)))")


@app.get("/api/announcements")
def list_announcements(scope: str = "village", user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    scope = scope if scope in ("village", "block", "district") and user["role"] == "admin" else "village"
    rows = con.execute(f"SELECT {_NOTICE_COLS} FROM announcements a LEFT JOIN users u ON u.id=a.created_by "
                       f"WHERE {_NOTICE_AREA} ORDER BY a.created_at DESC LIMIT 50", (gp, gp, gp)).fetchall()
    return {"announcements": [dict(r) for r in rows], "email_available": mailer.configured(), "sms_available": sms.configured(),
            "whatsapp_available": sms.whatsapp_configured(),
            "email_recipients": _notice_recipients(con, gp, count=True, scope=scope),
            "sms_recipients": _notice_recipients(con, gp, count=True, scope=scope, kind="sms"),
            "officials": _officials_count(con, gp, scope),
            "scope_label": _scope_where(con, gp, scope)[2], "can_widen": user["role"] == "admin"}


@app.get("/api/notices/active")
def active_notices(user=Depends(current_user), con=Depends(get_db)):
    """Notices to show as a banner when someone opens the site: those for their panchayat (or its whole block or
    district) sent in the last 30 days, and any whose event has not happened yet."""
    if not user["gp_id"]:
        return {"notices": []}
    now, gp = time.time(), user["gp_id"]
    rows = con.execute(f"SELECT {_NOTICE_COLS} FROM announcements a LEFT JOIN users u ON u.id=a.created_by "
                       f"WHERE {_NOTICE_AREA} AND (a.created_at>=? OR a.event_at>=?) "
                       "ORDER BY COALESCE(a.event_at, a.created_at) LIMIT 10", (gp, gp, gp, now - 30 * 86400, now)).fetchall()
    return {"notices": [dict(r) for r in rows if not (r["event_at"] and r["event_at"] < now - 86400)]}


def _sms_sent_today(con) -> int:
    start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return int(con.execute("SELECT COALESCE(SUM(smsed),0) FROM announcements WHERE created_at>=?", (start,)).fetchone()[0] or 0)


def _sms_text(place, title, text, when, link):
    """One short SMS: place, title, time, a little of the message and the link (Unicode SMS parts hold 70 characters)."""
    body = f"{place}: {title}" + (f" | {when}" if when else "")
    rest = text.replace("\n", " ").strip()
    if rest:
        body += " | " + (rest[:160] + ("…" if len(rest) > 160 else ""))
    return body + f" | {link} – MeiKural Sabha"


@app.post("/api/announcements", status_code=201)
def add_announcement(body: AnnouncementIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    scope = _scope_for(user, body.scope)
    event_at = body.event_at
    if body.meeting_id is not None:
        m = con.execute("SELECT gp_id, starts_at FROM meetings WHERE id=?", (body.meeting_id,)).fetchone()
        if not m or m["gp_id"] != gp:
            raise HTTPException(404, "Meeting not found.")
        event_at = event_at or m["starts_at"]
    title, text = _clean(body.title), body.body.strip()
    sign = (user["name"] + (f", {user['designation']}" if user["designation"] else "")) if user["role"] != "admin" else "Administrator, MeiKural Sabha"
    r = send_notice(con, gp, scope, title, text, event_at, public_url(request), sign, body.meeting_id, user["id"],
                    email=body.email, sms_on=body.sms, wa_on=body.whatsapp)
    audit(con, request, user, "announcement_sent", f"{body.title} ({r['place']}; emailed {r['emailed']}, failed {r['failed']}; "
          f"sms {r['smsed']}, failed {r['sms_failed']}; whatsapp {r['whatsapped']}, failed {r['wa_failed']})", gp)
    return r


def _wa_sent_today(con) -> int:
    start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return int(con.execute("SELECT COALESCE(SUM(whatsapped),0) FROM announcements WHERE created_at>=?", (start,)).fetchone()[0] or 0)


def send_notice(con, gp, scope, title, text, event_at, link, sign, meeting_id, by, email=True, sms_on=False, wa_on=False):
    """Save a notice and send it by email, SMS and WhatsApp to everyone registered in the area. Used by officials'
    'Notify villagers' and by the automatic Gram Sabha reminders."""
    _, _, place, scope_id = _scope_where(con, gp, scope)
    when_s = _fmt_ist(event_at) if event_at else ""
    emailed = failed = smsed = sms_failed = whatsapped = wa_failed = 0
    email_error = sms_error = wa_error = ""
    rcpts = _notice_recipients(con, gp, scope=scope) if email else []
    email_total, email_skipped = len(rcpts), max(0, len(rcpts) - ANNOUNCE_EMAIL_CAP)
    rcpts = rcpts[:ANNOUNCE_EMAIL_CAP]
    if rcpts and mailer.configured():
        when = f"When: {when_s}\n\n" if event_at else ""
        msgs = [{"to": r["email"], "subject": f"{place}: {title}",
                 "text": f"Vanakkam {r['name']},\n\n{title}\n\n{when}{text}\n\nSee all notices: {link}/#home\n\n– {sign}\n{place}\n\n"
                         f"You get this because you registered with this email on MeiKural Sabha in {place}."} for r in rcpts]
        try:
            emailed, failed = mailer.send_many(msgs)
        except Exception as e:
            print(f"announce mail failed: {type(e).__name__}", flush=True)
            failed = len(msgs)
        email_error = mailer.LAST_ERROR if failed else ""
    short = _sms_text(place, title, text, when_s, link)
    phones = _notice_recipients(con, gp, scope=scope, kind="sms") if sms_on else []
    sms_total, sms_skipped = len(phones), 0
    if phones and sms.configured():
        # The SIM plan / Twilio budget allows only so many SMS a day: stay under SMS_DAILY_LIMIT (all notices, today in India)
        left = max(0, sms.daily_limit() - _sms_sent_today(con))
        if len(phones) > left:
            sms_skipped, phones = len(phones) - left, phones[:left]
        try:
            smsed, sms_failed = sms.send_many([r["mobile"] for r in phones], short)
        except Exception as e:  # noqa: BLE001
            print(f"announce sms failed: {type(e).__name__}", flush=True)
            sms_failed = len(phones)
        sms_error = sms.LAST_ERROR if sms_failed else ""
    wa = _notice_recipients(con, gp, scope=scope, kind="sms") if wa_on else []
    wa_total, wa_skipped = len(wa), 0
    if wa and sms.whatsapp_configured():
        left = max(0, sms.whatsapp_daily_limit() - _wa_sent_today(con))
        if len(wa) > left:
            wa_skipped, wa = len(wa) - left, wa[:left]
        when = f"\nWhen: {when_s}" if when_s else ""
        try:
            whatsapped, wa_failed = sms.whatsapp_send_many([r["mobile"] for r in wa], f"*{place}*\n{title}{when}\n\n{text}\n\n{link}\n– {sign}".strip())
        except Exception as e:  # noqa: BLE001
            print(f"announce whatsapp failed: {type(e).__name__}", flush=True)
            wa_failed = len(wa)
        wa_error = sms.WA_LAST_ERROR if wa_failed else ""
    aid = con.execute("INSERT INTO announcements(gp_id,title,body,meeting_id,emailed,smsed,whatsapped,scope,scope_id,created_by,created_at,event_at) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      (gp, title, text, meeting_id, emailed, smsed, whatsapped, scope, scope_id, by, time.time(), event_at)).lastrowid
    return {"id": aid, "emailed": emailed, "failed": failed, "recipients": email_total, "email_skipped": email_skipped,
            "email_available": mailer.configured(), "officials": _officials_count(con, gp, scope),
            "email_error": email_error, "smsed": smsed, "sms_failed": sms_failed, "sms_recipients": sms_total,
            "sms_available": sms.configured(), "sms_error": sms_error, "sms_skipped": sms_skipped,
            "sms_daily_limit": sms.daily_limit(), "place": place,
            "whatsapped": whatsapped, "wa_failed": wa_failed, "wa_recipients": wa_total, "wa_error": wa_error, "wa_skipped": wa_skipped, "wa_daily_limit": sms.whatsapp_daily_limit(),
            "email_cap": ANNOUNCE_EMAIL_CAP,
            "whatsapp_available": sms.whatsapp_configured()}


# ---------------------------------------------------------------- automatic Gram Sabha reminders (Vercel Cron, daily)
def remind_meetings(con, link: str, now: Optional[float] = None) -> int:
    """Remind every registered citizen and official of the panchayat of each meeting that starts in the next 36 hours, once per meeting, by email,
    SMS and WhatsApp (whichever are set up). Returns how many meetings were reminded."""
    now = now or time.time()
    rows = con.execute("SELECT * FROM meetings WHERE starts_at>? AND starts_at<=? AND reminded_at IS NULL ORDER BY starts_at",
                       (now, now + 36 * 3600)).fetchall()
    n = 0
    for m in rows:
        # claim it first, so two cron calls at once never remind twice
        if con.execute("UPDATE meetings SET reminded_at=? WHERE id=? AND reminded_at IS NULL", (now, m["id"])).rowcount != 1:
            continue
        kind = {"gram": "Gram Sabha", "mahila": "Mahila Sabha", "special": "Special Gram Sabha"}.get(m["kind"], "Gram Sabha")
        title = f"Reminder: {kind} meeting" + (f" ({m['occasion']})" if m["occasion"] else "")
        text = f"Venue: {m['venue']}" + (f", ward {m['ward']}" if m["ward"] else "") + ". Please attend and check in on MeiKural Sabha."
        try:
            send_notice(con, m["gp_id"], "village", title, text, m["starts_at"], link, "MeiKural Sabha", m["id"], None,
                        email=True, sms_on=True, wa_on=True)
            n += 1
        except Exception as e:  # noqa: BLE001
            print(f"meeting reminder {m['id']} failed: {type(e).__name__}", flush=True)
    return n


@app.get("/api/cron/daily")
def cron_daily(request: Request, con=Depends(get_db)):
    """Vercel Cron calls this once a day (vercel.json) with 'Authorization: Bearer <CRON_SECRET>': Gram Sabha reminders,
    then any due Health ReportMate medicine/appointment reminders (WhatsApp/SMS)."""
    secret = os.environ.get("CRON_SECRET", "").strip()
    if not secret or not hmac.compare_digest(request.headers.get("authorization", ""), "Bearer " + secret):
        raise HTTPException(401, "Not allowed.")
    meetings = remind_meetings(con, public_url(request))
    try:
        health = hrm_reminders.process_due()
    except Exception as e:  # noqa: BLE001
        print(f"health reminders failed: {type(e).__name__}", flush=True)
        health = 0
    return {"meetings_reminded": meetings, "health_reminders_sent": health}


@app.delete("/api/announcements/{aid}")
def delete_announcement(aid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = _gp_owned(con, user, "announcements", aid)
    con.execute("DELETE FROM announcements WHERE id=?", (aid,))
    audit(con, request, user, "announcement_removed", r["title"], r["gp_id"])
    return {"ok": True}


@app.post("/api/shgs", status_code=201)
def add_shg(body: ShgIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    sid = con.execute("INSERT INTO shgs(gp_id,name,activity,members,leader,contact,formed_year,bank_linked,products,created_by,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.name), _clean(body.activity), body.members, _clean(body.leader), body.contact.strip(), body.formed_year,
                       int(body.bank_linked), body.products.strip(), user["id"], time.time())).lastrowid
    audit(con, request, user, "shg_added", body.name)
    return {"id": sid}


@app.delete("/api/shgs/{sid}")
def delete_shg(sid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    s = con.execute("SELECT * FROM shgs WHERE id=?", (sid,)).fetchone()
    if not s or (user["role"] != "admin" and s["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("DELETE FROM shgs WHERE id=?", (sid,))
    audit(con, request, user, "shg_removed", s["name"])
    return {"ok": True}


# ---------------------------------------------------------------- government schemes (every login)
SCHEME_CATEGORIES = ["Agriculture & farmers", "Housing, water & sanitation", "Health", "Women & children", "Education & scholarships",
                     "Jobs & skills", "Business & self-employment", "Pensions & social security", "Banking & insurance",
                     "Food & ration", "Energy & LPG", "Persons with disabilities", "Fisheries & animal husbandry",
                     "SC/ST, backward classes & minorities", "Village development", "Other"]
SCHEME_FIELDS = ("name", "category", "level", "department", "summary", "benefits", "eligibility", "documents", "how_to_apply", "apply_url",
                 "source_url", "tags", "benefit", "audience", "status", "updated_on")
SCHEME_STATUSES = ["open", "automatic", "announced", "closed"]
SCHEME_AUDIENCE = ["farmer", "women", "student", "youth", "elderly", "disability", "worker", "poor", "sc_st", "business", "children", "fisher",
                   "everyone"]
RULE_KEYS = {"age_min": int, "age_max": int, "income_max": int, "gender": str, "area": str, "tn_only": bool, "bpl": bool,
             "occupations": list, "categories": list}
APP_STATUSES = ["Submitted", "In review", "Documents needed", "Forwarded", "Approved", "Rejected"]
_schemes_seeded = {"done": False}


def seed_schemes(con):
    """Bundle the government scheme list (backend/data/schemes.json) into the database once per version of the file.
    A scheme an official or the administrator removed or edited is not brought back or overwritten."""
    if _schemes_seeded["done"]:
        return
    f = db.PAI_DIR / "schemes.json"
    try:
        raw = f.read_bytes()
    except OSError:
        _schemes_seeded["done"] = True
        return
    try:  # the bundled translations are part of the version: a new translation file is loaded even if the list is unchanged
        tr_raw = (db.PAI_DIR / "schemes_tr.json").read_bytes()
    except OSError:
        tr_raw = b""
    stamp = hashlib.sha256(raw + tr_raw).hexdigest()[:16]
    row = con.execute("SELECT value FROM settings WHERE key='schemes_seed'").fetchone()
    if row and row["value"] == stamp:
        _schemes_seeded["done"] = True
        return
    data = json.loads(raw.decode("utf-8"))
    have = {r["slug"]: r for r in con.execute("SELECT id, slug, updated_by FROM schemes WHERE slug<>''")}
    now = time.time()
    cols = ("name", "category", "level", "department", "summary", "benefits", "eligibility", "documents", "how_to_apply", "apply_url",
            "source_url", "tags", "benefit", "audience", "rules", "status", "updated_on")
    for x in data["schemes"]:
        vals = [json.dumps(x.get("rules") or {}, separators=(",", ":")) if k == "rules" else x.get(k, "" if k != "status" else "open")
                for k in cols]
        old = have.get(x["slug"])
        if old is None:
            con.execute(f"INSERT INTO schemes(gp_id,slug,{','.join(cols)},active,created_at,updated_at) VALUES(NULL,?,{','.join('?' * len(cols))},1,?,?)",
                        (x["slug"], *vals, now, now))
        elif old["updated_by"] is None:  # a newer version of a bundled scheme nobody here has edited: bring it up to date
            con.execute(f"UPDATE schemes SET {', '.join(k + '=?' for k in cols)}, updated_at=? WHERE id=?", (*vals, now, old["id"]))
    try:  # translations made in advance, so scheme names, summaries and benefits show in every language without waiting.
        # Checked by hand, so they replace any machine translation stored earlier. Many rows per query (fast on Neon).
        bundled = json.loads(tr_raw.decode("utf-8")) if tr_raw else {}
        rows = [(lang, hashlib.sha1(src.encode("utf-8")).hexdigest(), dst) for lang, pairs in bundled.items()
                for src, dst in pairs.items() if src and dst]
        for i in range(0, len(rows), 200):
            part = rows[i:i + 200]
            con.execute("INSERT INTO text_tr(lang,src_hash,text) VALUES " + ",".join(["(?,?,?)"] * len(part))
                        + " ON CONFLICT(lang, src_hash) DO UPDATE SET text=excluded.text", [v for r in part for v in r])
    except ValueError:
        pass
    con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('schemes_seed',?)", (stamp,))
    con.execute("UPDATE settings SET value=? WHERE key='schemes_seed'", (stamp,))
    con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('schemes_checked_on',?)", (data.get("checked_on", ""),))
    con.execute("UPDATE settings SET value=? WHERE key='schemes_checked_on'", (data.get("checked_on", ""),))
    _schemes_seeded["done"] = True


def translate_texts(con, texts, lang):
    """Scheme text in the visitor's language. Translations are made once (online engines of Health ReportMate) and kept
    in the database; if no engine is reachable the English text is shown."""
    texts = list(texts)
    if lang == "en" or not texts:
        return texts, True
    key = lambda t: hashlib.sha1(t.encode("utf-8")).hexdigest()  # noqa: E731
    got = {}
    uniq = [t for t in dict.fromkeys(texts) if t and t.strip()]
    for i in range(0, len(uniq), 50):
        part = uniq[i:i + 50]
        rows = con.execute(f"SELECT src_hash, text FROM text_tr WHERE lang=? AND src_hash IN ({','.join('?' * len(part))})",
                           (lang, *[key(t) for t in part])).fetchall()
        by = {r["src_hash"]: r["text"] for r in rows}
        for t in part:
            if key(t) in by:
                got[t] = by[key(t)]
    todo = [t for t in uniq if t not in got]
    complete = True
    if todo:
        try:
            from health_reportmate.services import translate as _tr
            res, engine = _tr.translate_many(todo, lang)
            for src, dst in zip(todo, res):
                if dst and dst != src:
                    got[src] = dst
                    con.execute("INSERT OR IGNORE INTO text_tr(lang,src_hash,text) VALUES(?,?,?)", (lang, key(src), dst))
                else:
                    complete = False
        except Exception as e:
            print(f"scheme translate failed: {type(e).__name__}", flush=True)
            complete = False
    return [got.get(t, t) for t in texts], complete


def _scheme_scope(user):
    """Schemes shown: the state-wide list plus those the person's panchayat added."""
    gp = user["gp_id"] if user else None
    return ("s.active=1 AND (s.gp_id IS NULL" + (" OR s.gp_id=?)" if gp else ")"), (gp,) if gp else ())


def _scheme_row(con, user, sid, edit=False):
    r = con.execute("SELECT s.*, g.name gp_name FROM schemes s LEFT JOIN gps g ON g.id=s.gp_id WHERE s.id=?", (sid,)).fetchone()
    if not r:
        raise HTTPException(404, "Scheme not found.")
    if r["gp_id"] and (not user or (user["role"] != "admin" and r["gp_id"] != user["gp_id"])):
        raise HTTPException(404, "Scheme not found.")
    if not edit and not r["active"] and not (user and user["role"] in ("official", "admin")):
        raise HTTPException(404, "Scheme not found.")
    return r


class SchemeIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=2, max_length=60)
    level: str = Field(default="Central", max_length=40)
    department: str = Field(default="", max_length=200)
    summary: str = Field(min_length=10, max_length=400)
    benefits: str = Field(min_length=5, max_length=3000)
    eligibility: str = Field(default="", max_length=3000)
    documents: str = Field(default="", max_length=1500)
    how_to_apply: str = Field(default="", max_length=2000)
    apply_url: str = Field(default="", max_length=400)
    source_url: str = Field(default="", max_length=400)
    tags: str = Field(default="", max_length=300)
    benefit: str = Field(default="", max_length=140)
    audience: str = Field(default="", max_length=200)
    status: Literal["open", "automatic", "announced", "closed"] = "open"
    updated_on: str = Field(default="", max_length=10)
    rules: dict = Field(default_factory=dict)
    panchayat_only: bool = False

    @field_validator("audience")
    @classmethod
    def _aud(cls, v):
        return " ".join(a for a in (v or "").split() if a in SCHEME_AUDIENCE)

    @field_validator("rules")
    @classmethod
    def _rules(cls, v):
        out = {}
        for k, typ in RULE_KEYS.items():
            if k in (v or {}) and v[k] not in (None, "", []):
                x = v[k]
                if typ is int:
                    x = int(x)
                    if not 0 <= x <= 100000000:
                        raise ValueError(f"{k} is out of range")
                elif typ is bool:
                    x = bool(x)
                elif typ is list:
                    x = [str(i)[:20] for i in x][:12]
                else:
                    x = str(x)[:20]
                out[k] = x
        return out

    @field_validator("apply_url", "source_url")
    @classmethod
    def _url(cls, v):
        v = (v or "").strip()
        if v and not re.match(r"^https://[^\s<>\"']{4,}$", v):
            raise ValueError("Links must start with https://")
        return v


@app.get("/api/schemes")
def list_schemes(lang: str = "en", user=Depends(optional_user), con=Depends(get_db)):
    seed_schemes(con)
    where, args = _scheme_scope(user)
    rows = [dict(r) for r in con.execute(
        "SELECT s.id, s.gp_id, s.name, s.category, s.level, s.department, s.summary, s.apply_url, s.tags, s.updated_at, s.benefit, s.audience, "
        "s.rules, s.status, s.updated_on, g.name gp_name "
        f"FROM schemes s LEFT JOIN gps g ON g.id=s.gp_id WHERE {where} ORDER BY s.category, s.name", args)]
    for r in rows:
        r["rules"] = _rules_of(r["rules"])
    out = {"schemes": rows, "categories": SCHEME_CATEGORIES, "audience": SCHEME_AUDIENCE, "statuses": SCHEME_STATUSES, "checked_on": db.get_setting(con, "schemes_checked_on", lambda: ""),
           "can_edit": bool(user and user["role"] in ("official", "admin"))}
    if lang != "en" and lang.isalpha() and len(lang) == 2:  # already translated names / summaries only (fast); the page asks for the rest
        key = lambda t: hashlib.sha1(t.encode("utf-8")).hexdigest()  # noqa: E731
        want = list({key(t) for r in rows for t in (r["name"], r["summary"], r["benefit"]) if t})
        have = {}
        for i in range(0, len(want), 400):  # only the texts on this page, not every translation ever stored
            part = want[i:i + 400]
            have.update((r["src_hash"], r["text"]) for r in con.execute(
                f"SELECT src_hash, text FROM text_tr WHERE lang=? AND src_hash IN ({','.join('?' * len(part))})", (lang, *part)))
        for r in rows:
            r["name_tr"] = have.get(key(r["name"])); r["summary_tr"] = have.get(key(r["summary"]))
            r["benefit_tr"] = have.get(key(r["benefit"])) if r["benefit"] else None
    if user and user["role"] in ("official", "admin"):
        out["hidden"] = [dict(r) for r in con.execute(
            "SELECT s.id, s.name, s.category, s.gp_id FROM schemes s WHERE s.active=0" + ("" if user["role"] == "admin" else " AND (s.gp_id IS NULL OR s.gp_id=?)")
            + " ORDER BY s.name", () if user["role"] == "admin" else (user["gp_id"],))]
    if user:
        out["mine"] = [dict(r) for r in con.execute("SELECT a.scheme_id, a.status FROM scheme_applications a WHERE a.user_id=?", (user["id"],))]
    return out


# ---------------------------------------------------------------- translate anything people typed
# YKB's rule (8 Dec 2026): when the language is changed, everything on the page is shown in that language, including what
# citizens and officials typed (grievance updates, messages, notices, suggestions...). Any source language, to any of the
# 12. Each text is translated once and kept in the database (text_tr, key "auto:"), so the next visitor gets it instantly.
UT_LANGS = {"en", "ta", "hi", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "ur"}
UT_NAMES = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu", "kn": "Kannada", "ml": "Malayalam", "bn": "Bengali",
            "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi", "or": "Odia", "ur": "Urdu"}


UT_SCRIPTS = {"ta": re.compile(r"[\u0B80-\u0BFF]"), "hi": re.compile(r"[\u0900-\u097F]"), "te": re.compile(r"[\u0C00-\u0C7F]"),
              "kn": re.compile(r"[\u0C80-\u0CFF]"), "ml": re.compile(r"[\u0D00-\u0D7F]"), "bn": re.compile(r"[\u0980-\u09FF]"),
              "gu": re.compile(r"[\u0A80-\u0AFF]"), "pa": re.compile(r"[\u0A00-\u0A7F]"), "or": re.compile(r"[\u0B00-\u0B7F]"),
              "ur": re.compile(r"[\u0600-\u06FF]")}
_UT_DOWN = {}  # engine -> time until which it is skipped (it refused or timed out a moment ago)
_UT_ERR = {}   # engine -> last error, for the administrator's translation check


def _ut_src(t):
    """The script a text is written in ('en' for Latin)."""
    return next((k for k, rx in UT_SCRIPTS.items() if rx.search(t)), "en")


def _ut_trip(name, e, secs=120):
    _UT_DOWN[name] = time.time() + secs
    _UT_ERR[name] = f"{type(e).__name__}: {str(e)[:160]}"
    print(f"[translate] {name}: {_UT_ERR[name]}", flush=True)


def _gtx_tr(text, lang):
    """Google's public translate endpoint (translate.googleapis.com, client=gtx): fast, any source language, long texts
    by POST. Different from the page deep-translator reads, so one being refused does not stop the other."""
    import requests
    r = requests.post("https://translate.googleapis.com/translate_a/single", params={"client": "gtx", "sl": "auto", "tl": lang, "dt": "t"},
                      data={"q": text}, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    j = r.json()
    return "".join(seg[0] for seg in (j[0] or []) if seg and seg[0])


def _google_tr(text, lang):
    from deep_translator import GoogleTranslator
    return GoogleTranslator(source="auto", target=lang).translate(text) or ""


def _sarvam_tr(text, lang):
    """Sarvam (made for Indian languages), only when SARVAM_API_KEY is set."""
    from health_reportmate.services import translate as _tr
    if not os.environ.get("SARVAM_API_KEY", "").strip() or lang not in _tr.LANGUAGES:
        return ""
    src = _ut_src(text)
    return _tr._sarvam([text[:1000]], lang, src if src in _tr.LANGUAGES else "auto")[0] or ""


def _ai_one(text, lang, until):
    """The AI (Gemini), one text at a time, plain text back (no JSON to get cut off)."""
    from health_reportmate.services import llm
    if llm.provider() != "gemini":
        return ""
    return llm.gemini_generate([{"role": "user", "parts": [{"text":
        f"Translate the text below into {UT_NAMES[lang]}, in {UT_NAMES[lang]} script, in simple everyday words. Keep person names, "
        "place names, numbers, dates, amounts and reference codes as they are. Reply with the translation only.\n\n" + text}]}],
        max_tokens=8192, temperature=0, thinking_level="low", fast=True, timeout=25, deadline=until).strip()


def _mymemory_tr(text, lang):
    """Free MyMemory, last of all (small daily allowance)."""
    from health_reportmate.services import translate as _tr
    src = _ut_src(text)
    if src == lang or (src == "hi" and lang == "mr"):
        return ""
    return _tr._mymemory([text], lang, src)[0] or ""


UT_ENGINES = [("google", _gtx_tr), ("google-web", _google_tr), ("sarvam", _sarvam_tr), ("ai", None), ("mymemory", _mymemory_tr)]


def _ut_good(src, dst, lang):
    """A real translation: not empty, not the same text back, and (for a non-English target) mostly in that script."""
    d = (dst or "").strip()
    if not d or d == src.strip():
        return False
    rx = UT_SCRIPTS["hi" if lang == "mr" else lang] if lang != "en" else None
    if rx is not None:  # names, amounts and codes may stay in English letters, but most of it must be in the chosen script
        own, latin = len(rx.findall(d)), len(re.findall(r"[A-Za-z]", d))
        return own > 0 and own * 3 >= latin
    return True


def _ut_translate_one(t, lang, until):
    """One text through the engines in order, skipping any that failed a moment ago. Returns (translation or "", engine)."""
    for name, fn in UT_ENGINES:
        if time.time() > until - 2:
            break
        if _UT_DOWN.get(name, 0) > time.time():
            continue
        try:
            d = _ai_one(t[:4500], lang, until) if name == "ai" else fn(t[:4500], lang)
        except Exception as e:
            _ut_trip(name, e, 300 if name == "mymemory" else 90)
            continue
        if _ut_good(t, d, lang):
            return d.strip(), name
        _UT_ERR[name] = "gave back text that was not in the chosen language"
    return "", ""


def translate_any(con, texts, lang, budget=40):
    """[(text) ...] -> translations in `lang` (the text itself when it cannot be translated right now; the page tries
    again later). Every text is tried at the same time through Google's public endpoint, then Google's web page, Sarvam,
    the AI (Gemini) and MyMemory, within `budget` seconds. Only real translations (in the chosen script) are kept, and
    an old saved "translation" that is the text itself is ignored and removed, so nothing stays stuck in English."""
    key = lambda t: hashlib.sha1(("auto:" + t).encode("utf-8")).hexdigest()  # noqa: E731
    uniq = [t for t in dict.fromkeys(texts) if t and t.strip()]
    got, bad = {}, []
    for i in range(0, len(uniq), 50):
        part = uniq[i:i + 50]
        for r in con.execute(f"SELECT src_hash, text FROM text_tr WHERE lang=? AND src_hash IN ({','.join('?' * len(part))})",
                             (lang, *[key(t) for t in part])).fetchall():
            got[r["src_hash"]] = r["text"]
    out = {}
    for t in uniq:
        if key(t) in got:
            if _ut_good(t, got[key(t)], lang):
                out[t] = got[key(t)]
            else:
                bad.append(key(t))
    for k in bad:
        con.execute("DELETE FROM text_tr WHERE lang=? AND src_hash=?", (lang, k))
    todo = [t for t in uniq if t not in out]
    if todo:
        from concurrent.futures import ThreadPoolExecutor
        until = time.time() + budget
        with ThreadPoolExecutor(max_workers=min(10, len(todo))) as ex:
            res = list(ex.map(lambda t: _ut_translate_one(t, lang, until), todo))
        for t, (d, _) in zip(todo, res):
            if d:
                out[t] = d
                con.execute("INSERT OR IGNORE INTO text_tr(lang,src_hash,text) VALUES(?,?,?)", (lang, key(t), d))
    return [out.get(t, t) for t in texts]


@app.get("/api/admin/translate-check")
def admin_translate_check(lang: str = "ta", user=Depends(admin)):
    """For the administrator: which translators answer from the server right now, and the last error of each."""
    if lang not in UT_LANGS or lang == "en":
        raise HTTPException(422, "Unknown language.")
    sample = "The repair work on the drinking water pipeline is nearing completion. Thank you for your patience."
    rows = []
    for name, fn in UT_ENGINES:
        t0 = time.time()
        try:
            d = _ai_one(sample, lang, time.time() + 25) if name == "ai" else fn(sample, lang)
            ok = _ut_good(sample, d, lang)
            rows.append({"engine": name, "ok": ok, "ms": int((time.time() - t0) * 1000), "text": (d or "")[:200],
                         "error": "" if ok else "not translated"})
        except Exception as e:
            rows.append({"engine": name, "ok": False, "ms": int((time.time() - t0) * 1000), "text": "", "error": f"{type(e).__name__}: {str(e)[:160]}"})
    return {"lang": lang, "engines": rows, "last_errors": _UT_ERR}


class TranslateIn(BaseModel):
    texts: list[str] = Field(max_length=80)
    to: str = Field(max_length=5)


@app.post("/api/translate")
def translate_api(body: TranslateIn, request: Request, con=Depends(get_db)):
    """Text shown on a page (typed by citizens and officials) in the chosen language. Up to 80 texts, 12,000 characters."""
    if body.to not in UT_LANGS:
        raise HTTPException(422, "Unknown language.")
    texts = [str(t)[:4500] for t in body.texts]
    if sum(len(t) for t in texts) > 12000:
        raise HTTPException(413, "Too much text at once.")
    if not limiter.allow("utr:" + client_ip(request), 90, 60) or not limiter.allow("utr:day:" + client_ip(request), 3000, 86400):
        raise HTTPException(429, "Too many requests. Wait a minute.")
    return {"texts": translate_any(con, texts, body.to), "to": body.to}


@app.post("/api/schemes/translate")
def translate_schemes(body: dict, request: Request, user=Depends(optional_user), con=Depends(get_db)):
    lang = str(body.get("lang", ""))[:2]
    ids = [int(i) for i in (body.get("ids") or [])[:12] if str(i).isdigit()]
    if not lang.isalpha() or not ids:
        return {"items": []}
    if not limiter.allow("str:" + client_ip(request), 120, 600):
        raise HTTPException(429, "Too many requests. Wait a minute.")
    rows = [_scheme_row(con, user, i) for i in ids]
    texts = [t for r in rows for t in (r["name"], r["summary"], r["benefit"] or r["name"])]
    tr, _ = translate_texts(con, texts, lang)
    return {"items": [{"id": r["id"], "name_tr": tr[3 * k], "summary_tr": tr[3 * k + 1], "benefit_tr": tr[3 * k + 2] if r["benefit"] else None}
                      for k, r in enumerate(rows)]}


@app.get("/api/schemes/{sid}")
def scheme_detail(sid: int, lang: str = "en", user=Depends(optional_user), con=Depends(get_db)):
    seed_schemes(con)
    r = dict(_scheme_row(con, user, sid))
    if lang != "en" and lang.isalpha() and len(lang) == 2:
        keys = ["name", "summary", "benefits", "eligibility", "documents", "how_to_apply", "department", "benefit"]
        tr, complete = translate_texts(con, [r[k] for k in keys], lang)
        r["tr"] = dict(zip(keys, tr)); r["tr_complete"] = complete
    r["rules"] = _rules_of(r["rules"])
    r["can_edit"] = bool(user and user["role"] in ("official", "admin"))
    if user:
        a = con.execute("SELECT id, status, reply, note, created_at, updated_at FROM scheme_applications WHERE scheme_id=? AND user_id=? ORDER BY id DESC LIMIT 1",
                        (sid, user["id"])).fetchone()
        r["my_application"] = dict(a) if a else None
    r.pop("created_by", None); r.pop("updated_by", None)
    return r


def _rules_of(raw):
    try:
        v = json.loads(raw) if raw else {}
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def _scheme_values(body: SchemeIn):
    v = body.model_dump()
    v["rules"] = json.dumps(v.get("rules") or {}, separators=(",", ":"))
    for k in ("name", "category", "level", "department", "tags", "benefit", "updated_on"):
        v[k] = _clean(v[k])
    for k in ("summary", "benefits", "eligibility", "documents", "how_to_apply"):
        v[k] = v[k].strip()
    return v


@app.post("/api/schemes", status_code=201)
def add_scheme(body: SchemeIn, request: Request, user=Depends(official), con=Depends(get_db)):
    v = _scheme_values(body)
    # Officials' schemes are for their own panchayat unless they choose the state-wide list; the administrator decides.
    gp = (user["gp_id"] if body.panchayat_only else None)
    if body.panchayat_only and not gp:
        raise HTTPException(409, "Choose your village panchayat first (Panchayat page).")
    now = time.time()
    sid = con.execute("INSERT INTO schemes(gp_id,slug,name,category,level,department,summary,benefits,eligibility,documents,how_to_apply,apply_url,"
                      "source_url,tags,benefit,audience,rules,status,updated_on,active,created_by,updated_by,created_at,updated_at) "
                      "VALUES(?,'',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)",
                      (gp, v["name"], v["category"], v["level"], v["department"], v["summary"], v["benefits"], v["eligibility"], v["documents"],
                       v["how_to_apply"], v["apply_url"], v["source_url"], v["tags"], v["benefit"], v["audience"], v["rules"], v["status"],
                       v["updated_on"], user["id"], user["id"], now, now)).lastrowid
    audit(con, request, user, "scheme_added", v["name"], gp)
    return {"id": sid}


@app.put("/api/schemes/{sid}")
def edit_scheme(sid: int, body: SchemeIn, request: Request, user=Depends(official), con=Depends(get_db)):
    r = _scheme_row(con, user, sid, edit=True)
    v = _scheme_values(body)
    gp = r["gp_id"]  # an official's edit keeps where the scheme is shown; the administrator can move it
    if user["role"] == "admin":
        gp = user["gp_id"] if body.panchayat_only and user["gp_id"] else None
    con.execute("UPDATE schemes SET name=?, category=?, level=?, department=?, summary=?, benefits=?, eligibility=?, documents=?, how_to_apply=?, "
                "apply_url=?, source_url=?, tags=?, benefit=?, audience=?, rules=?, status=?, updated_on=?, gp_id=?, updated_by=?, updated_at=? WHERE id=?",
                (v["name"], v["category"], v["level"], v["department"], v["summary"], v["benefits"], v["eligibility"], v["documents"],
                 v["how_to_apply"], v["apply_url"], v["source_url"], v["tags"], v["benefit"], v["audience"], v["rules"], v["status"],
                 v["updated_on"], gp, user["id"], time.time(), sid))
    audit(con, request, user, "scheme_edited", v["name"], r["gp_id"])
    return {"ok": True}


@app.delete("/api/schemes/{sid}")
def delete_scheme(sid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    """Hides the scheme (it can be restored from the hidden list); the administrator can remove it for good with ?purge=1."""
    r = _scheme_row(con, user, sid, edit=True)
    purge = request.query_params.get("purge") == "1" and user["role"] == "admin"
    if purge:
        con.execute("DELETE FROM schemes WHERE id=?", (sid,))
    else:
        con.execute("UPDATE schemes SET active=0, updated_by=?, updated_at=? WHERE id=?", (user["id"], time.time(), sid))
    audit(con, request, user, "scheme_deleted" if purge else "scheme_hidden", r["name"], r["gp_id"])
    return {"ok": True}


@app.post("/api/schemes/{sid}/restore")
def restore_scheme(sid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = _scheme_row(con, user, sid, edit=True)
    con.execute("UPDATE schemes SET active=1, updated_by=?, updated_at=? WHERE id=?", (user["id"], time.time(), sid))
    audit(con, request, user, "scheme_restored", r["name"], r["gp_id"])
    return {"ok": True}


class SchemeApplyIn(BaseModel):
    note: str = Field(default="", max_length=1000)


@app.post("/api/schemes/{sid}/apply", status_code=201)
def apply_scheme(sid: int, body: SchemeApplyIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    """Ask the Panchayat office for help applying. The official application is still made on the scheme's own portal."""
    r = _scheme_row(con, user, sid)
    if not user["gp_id"]:
        raise HTTPException(409, "Choose your village panchayat first (Panchayat page).")
    if con.execute("SELECT 1 FROM scheme_applications WHERE scheme_id=? AND user_id=? AND status NOT IN ('Approved','Rejected')", (sid, user["id"])).fetchone():
        raise HTTPException(409, "You have already asked for help with this scheme. The Panchayat office will reply here.")
    now = time.time()
    aid = con.execute("INSERT INTO scheme_applications(scheme_id,user_id,gp_id,note,status,created_at,updated_at) VALUES(?,?,?,?,'Submitted',?,?)",
                      (sid, user["id"], user["gp_id"], body.note.strip(), now, now)).lastrowid
    audit(con, request, user, "scheme_help_requested", r["name"], user["gp_id"])
    return {"id": aid}


@app.get("/api/scheme-applications")
def scheme_applications(all_gps: int = 0, user=Depends(current_user), con=Depends(get_db)):
    q = ("SELECT a.id, a.scheme_id, a.note, a.status, a.reply, a.created_at, a.updated_at, s.name scheme, s.apply_url, "
         "u.name citizen, u.mobile, u.email, u.ward, g.name gp FROM scheme_applications a JOIN schemes s ON s.id=a.scheme_id "
         "JOIN users u ON u.id=a.user_id LEFT JOIN gps g ON g.id=a.gp_id ")
    if user["role"] == "citizen":
        rows = con.execute(q + "WHERE a.user_id=? ORDER BY a.updated_at DESC", (user["id"],)).fetchall()
    elif user["role"] == "admin" and (all_gps or not user["gp_id"]):
        rows = con.execute(q + "ORDER BY a.updated_at DESC LIMIT 500").fetchall()
    else:
        rows = con.execute(q + "WHERE a.gp_id=? ORDER BY a.updated_at DESC LIMIT 500", (my_gp(user),)).fetchall()
    out = [dict(r) for r in rows]
    if user["role"] == "citizen":
        for r in out:
            r.pop("mobile"); r.pop("email")
    return {"applications": out, "statuses": APP_STATUSES}


class SchemeAppPatch(BaseModel):
    status: Literal["Submitted", "In review", "Documents needed", "Forwarded", "Approved", "Rejected"]
    reply: str = Field(default="", max_length=1000)


@app.patch("/api/scheme-applications/{aid}")
def update_scheme_application(aid: int, body: SchemeAppPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    a = con.execute("SELECT * FROM scheme_applications WHERE id=?", (aid,)).fetchone()
    if not a or (user["role"] != "admin" and a["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("UPDATE scheme_applications SET status=?, reply=?, updated_at=?, updated_by=? WHERE id=?",
                (body.status, body.reply.strip() or a["reply"], time.time(), user["id"], aid))
    audit(con, request, user, "scheme_application_updated", f"#{aid} {body.status}", a["gp_id"])
    return {"ok": True}


# ---------------------------------------------------------------- official figures (bundled from government sources)
_OFFICIAL = None


def official_data():
    global _OFFICIAL
    if _OFFICIAL is None:
        try:
            _OFFICIAL = json.loads((db.PAI_DIR / "official_tn.json").read_text("utf-8"))
        except (OSError, ValueError):
            _OFFICIAL = {}
    return _OFFICIAL


def statutory_sabhas(year=None):
    """Tamil Nadu's six mandatory Grama Sabha dates for a year, with whether each date has passed (India time)."""
    today = datetime.now(IST).date()
    year = year or today.year
    out = []
    for md, occasion in official_data().get("gram_sabha", {}).get("statutory_dates", []):
        d = datetime.strptime(f"{year}-{md}", "%Y-%m-%d").date()
        out.append({"date": d.isoformat(), "occasion": occasion, "passed": d <= today})
    return out


@app.get("/api/official")
def official_figures(gp_id: Optional[int] = None, district: str = "", con=Depends(get_db)):
    """Official figures for the dashboards. They come from government publications bundled with the app (each figure
    carries its source); the gram-panchayat's own meetings, check-ins and works are the records entered here."""
    data = official_data()
    if not data:
        return {"available": False}
    gp = None
    if gp_id:
        gp = con.execute("SELECT id, name, block, district, pai2_themes FROM gps WHERE id=?", (gp_id,)).fetchone()
        if gp:
            district = gp["district"]
    gs = data["gram_sabha"]
    year = datetime.now(IST).year
    sched = statutory_sabhas(year)
    if gp:  # mark statutory dates for which this panchayat recorded a Grama Sabha in the app (within 3 days)
        days = [datetime.strptime(s_["date"], "%Y-%m-%d").replace(tzinfo=IST).timestamp() for s_ in sched]
        held = [r[0] for r in con.execute("SELECT starts_at FROM meetings WHERE gp_id=? AND kind IN ('gram','special') AND starts_at BETWEEN ? AND ?",
                                          (gp["id"], min(days) - 3 * 86400, max(days) + 4 * 86400))] if days else []
        for s_, day in zip(sched, days):  # one query for the whole year's dates
            s_["recorded"] = any(day - 3 * 86400 <= t_ <= day + 4 * 86400 for t_ in held)
    nxt = next((x for x in sched if not x["passed"]), None) or next(iter(statutory_sabhas(year + 1)), None)
    dist = gs.get("sabhasaar_districts", {}).get(district) if district else None
    themes = json.loads(gp["pai2_themes"]) if gp and gp["pai2_themes"] else None
    return {"available": True, "state": data["state"], "compiled_on": data["compiled_on"], "sources": data["sources"],
            "district": district or None,
            "gram_sabha": {"per_year": len(sched), "year": year, "schedule": sched, "next": nxt,
                           "due_so_far": sum(1 for x in sched if x["passed"]), "note": gs["statutory_note"], "note_src": gs["statutory_src"],
                           "monitoring_app": gs["monitoring_app"], "sabhasaar_state": gs["sabhasaar_state"],
                           "sabhasaar_india": gs["sabhasaar_india"], "sabhasaar_district": dist, "events": gs["events"],
                           "lpgs_national": gs.get("lpgs_national"), "lpgs_tn": gs.get("lpgs_tn")},
            "state_stats": data.get("state_stats"),
            "participation": data["participation"], "works": data["works"], "finance": data["finance"],
            "pai_governance": {"score": themes[7][0], "grade": themes[7][1]} if themes else None,
            "pai_women": {"score": themes[8][0], "grade": themes[8][1]} if themes else None}


# ---------------------------------------------------------------- home dashboard
@app.get("/api/home")
def home(user=Depends(current_user), con=Depends(get_db)):
    if not user["gp_id"]:
        return {"gp": None}
    gp = user["gp_id"]; now = time.time()
    g = con.execute("SELECT id, name, block, district, pai2, pai1, pai2_themes FROM gps WHERE id=?", (gp,)).fetchone()
    nxt = con.execute("SELECT * FROM meetings WHERE gp_id=? AND ends_at>=? ORDER BY starts_at LIMIT 1", (gp, now)).fetchone()
    t = json.loads(g["pai2_themes"]) if g["pai2_themes"] else None
    out = {"gp": {"id": g["id"], "name": g["name"], "block": g["block"], "district": g["district"], "pai2": g["pai2"], "pai1": g["pai1"],
                  "grade": grade_of(g["pai2"]), "governance": t[7] if t else None},
           "next_meeting": None}
    c = con.execute("SELECT (SELECT COUNT(*) FROM camps WHERE gp_id=? AND ends_at>=? AND cancelled=0) camps, "
                    "(SELECT COUNT(*) FROM works WHERE gp_id=?) works, "
                    "(SELECT COUNT(*) FROM grievances WHERE user_id=? AND status NOT IN ('Resolved','Rejected')) mine, "
                    "(SELECT COUNT(*) FROM grievances WHERE gp_id=? AND status NOT IN ('Resolved','Rejected')) open_all",
                    (gp, now, gp, user["id"], gp)).fetchone()  # one database trip for all the counts
    out.update(camps_upcoming=int(c["camps"] or 0), works=int(c["works"] or 0), my_open_grievances=int(c["mine"] or 0))
    if nxt:
        s = meeting_stats(con, nxt); s.pop("_photos"); out["next_meeting"] = s
    out["notices"] = [dict(r) for r in con.execute(
        f"SELECT a.id, a.title, a.body, a.meeting_id, a.event_at, a.created_at FROM announcements a WHERE {_NOTICE_AREA} "
        "AND (a.created_at>=? OR a.event_at>=?) ORDER BY a.created_at DESC LIMIT 5", (gp, gp, gp, now - 60 * 86400, now))]
    if user["role"] != "citizen":
        out["open_grievances"] = int(c["open_all"] or 0)
    out["meta"] = pai_meta(con)
    return out


# ---------------------------------------------------------------- admin
@app.get("/api/admin/users")
def admin_users(q: str = "", role: str = "", gp_id: Optional[int] = None, user=Depends(admin), con=Depends(get_db)):
    return {"users": _users_query(con, q, role, gp_id, 500)}


def _users_query(con, q, role, gp_id, limit):
    like = f"%{q.strip().lower()}%"
    sql = ("SELECT u.id, u.name, u.mobile, u.email, u.gender, u.ward, u.role, u.designation, u.active, u.created_at, u.last_login, u.locked_until, "
           "u.gp_id, g.name gp, g.block, g.district FROM users u LEFT JOIN gps g ON g.id=u.gp_id "
           "WHERE u.deleted_at IS NULL AND (LOWER(u.name) LIKE ? OR u.mobile LIKE ? OR LOWER(COALESCE(u.email,'')) LIKE ?)")
    args = [like, like, like]
    if role in ("citizen", "official", "admin"):
        sql += " AND u.role=?"; args.append(role)
    if gp_id:
        sql += " AND u.gp_id=?"; args.append(gp_id)
    return [dict(r) for r in con.execute(sql + f" ORDER BY u.created_at DESC LIMIT {int(limit)}", tuple(args))]


def _csv(rows, cols, name):
    import csv
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow([("" if r.get(c) is None else (datetime.fromtimestamp(r[c], IST).strftime("%Y-%m-%d %H:%M") if c in ("at", "created_at", "last_login") and r[c] else r[c])) for c in cols])
    return RawResponse(("\ufeff" + buf.getvalue()).encode("utf-8"), media_type="text/csv; charset=utf-8",
                       headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@app.get("/api/admin/users.csv")
def admin_users_csv(q: str = "", role: str = "", gp_id: Optional[int] = None, user=Depends(admin), con=Depends(get_db)):
    rows = _users_query(con, q, role, gp_id, 100000)
    return _csv(rows, ["id", "name", "mobile", "email", "role", "designation", "gp", "block", "district", "ward", "active", "created_at", "last_login"], "users.csv")


@app.delete("/api/admin/users/{uid}")
def admin_delete_user(uid: int, request: Request, user=Depends(admin), con=Depends(get_db)):
    """Removes an account: it can no longer sign in and disappears from lists. Records it made (check-ins, grievances,
    meetings) stay, because they are part of the panchayat's public record."""
    if uid == user["id"]:
        raise HTTPException(409, "You cannot delete your own account here.")
    u = con.execute("SELECT * FROM users WHERE id=? AND deleted_at IS NULL", (uid,)).fetchone()
    if not u:
        raise HTTPException(404, "User not found.")
    if u["mobile"] == admin_mobile():
        raise HTTPException(409, "The main administrator account (set in Vercel) cannot be deleted.")
    con.execute("UPDATE users SET deleted_at=?, active=0, email=NULL, mobile=? WHERE id=?", (time.time(), f"del{uid}-{u['mobile']}"[:20], uid))
    con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    audit(con, request, user, "user_deleted", f"user #{uid} {u['name']} ({u['role']})", u["gp_id"])
    return {"ok": True}


@app.post("/api/admin/officials", status_code=201)
def create_official(body: OfficialIn, request: Request, user=Depends(admin), con=Depends(get_db)):
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    if body.role == "official" and not gp_row(con, body.gp_id):
        raise HTTPException(422, "Choose the village panchayat this official works for.")
    if con.execute("SELECT 1 FROM users WHERE mobile=?", (body.mobile,)).fetchone():
        raise HTTPException(409, "An account with this mobile number already exists. Change its role from the user list instead.")
    if body.email and con.execute("SELECT 1 FROM users WHERE email=?", (body.email,)).fetchone():
        raise HTTPException(409, "An account with this email already exists.")
    uid = con.execute("INSERT INTO users(name,mobile,gender,role,designation,gp_id,pw_hash,must_change_pw,created_at,email,email_verified_at) VALUES(?,?,?,?,?,?,?,1,?,?,?)",
                      (_clean(body.name), body.mobile, body.gender, body.role, _clean(body.designation), body.gp_id, hash_password(body.password), time.time(),
                       body.email or None, time.time() if body.email else None)).lastrowid
    audit(con, request, user, "official_created", f"user #{uid} {body.designation}", body.gp_id)
    return {"id": uid}


@app.patch("/api/admin/users/{uid}")
def admin_update_user(uid: int, body: UserPatch, request: Request, user=Depends(admin), con=Depends(get_db)):
    if uid == user["id"] and (body.role or body.active is not None):
        raise HTTPException(409, "You cannot change your own role or status.")
    u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        raise HTTPException(404, "User not found.")
    if body.gp_id is not None:
        if not gp_row(con, body.gp_id):
            raise HTTPException(422, "Unknown village panchayat.")
        con.execute("UPDATE users SET gp_id=? WHERE id=?", (body.gp_id, uid))
    if body.role:
        if body.role == "official" and not (body.gp_id or u["gp_id"]):
            raise HTTPException(422, "Attach the official to a village panchayat first.")
        con.execute("UPDATE users SET role=? WHERE id=?", (body.role, uid))
    if body.designation is not None:
        con.execute("UPDATE users SET designation=? WHERE id=?", (_clean(body.designation), uid))
    if body.name is not None:
        con.execute("UPDATE users SET name=? WHERE id=?", (_clean(body.name), uid))
    if body.ward is not None:
        con.execute("UPDATE users SET ward=? WHERE id=?", (_clean(body.ward), uid))
    if body.mobile is not None and body.mobile != u["mobile"]:
        if u["mobile"] == admin_mobile():
            raise HTTPException(409, "The main administrator's mobile number comes from Vercel (SP_ADMIN_MOBILE).")
        if con.execute("SELECT 1 FROM users WHERE mobile=? AND id<>?", (body.mobile, uid)).fetchone():
            raise HTTPException(409, "An account with this mobile number already exists.")
        con.execute("UPDATE users SET mobile=? WHERE id=?", (body.mobile, uid))
    if body.email is not None and (body.email or None) != u["email"]:
        if body.email and con.execute("SELECT 1 FROM users WHERE email=? AND id<>?", (body.email, uid)).fetchone():
            raise HTTPException(409, "An account with this email already exists.")
        # set by the administrator, so it counts as confirmed
        con.execute("UPDATE users SET email=?, email_verified_at=? WHERE id=?", (body.email or None, time.time() if body.email else None, uid))
    if body.active is not None:
        con.execute("UPDATE users SET active=?, locked_until=0, failed_logins=0 WHERE id=?", (int(body.active), uid))
        if not body.active:
            con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    audit(con, request, user, "user_updated", f"user #{uid} {body.model_dump(exclude_none=True)}")
    return {"ok": True}


@app.post("/api/admin/users/{uid}/reset-password")
def admin_reset_password(uid: int, request: Request, user=Depends(admin), con=Depends(get_db)):
    if not con.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
        raise HTTPException(404, "User not found.")
    temp = "Temp" + secrets.token_hex(3) + "7"
    con.execute("UPDATE users SET pw_hash=?, must_change_pw=1, failed_logins=0, locked_until=0 WHERE id=?", (hash_password(temp), uid))
    con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    audit(con, request, user, "password_reset", f"user #{uid}")
    return {"temporary_password": temp}


@app.get("/api/admin/overview")
def admin_overview(gp_id: Optional[int] = None, user=Depends(admin), con=Depends(get_db)):
    """Everything recorded in the portal, across all panchayats (or one, with gp_id): meetings, attendance check-ins,
    grievances, resolutions, budget lines, scheme funds, documents and works."""
    w, a = ("", ()) if not gp_id else (" AND m.gp_id=?", (gp_id,))
    wg, ag = ("", ()) if not gp_id else (" AND x.gp_id=?", (gp_id,))
    now = time.time()
    # all the counts in one round trip to the database (each query costs a network hop to Neon)
    gw = " AND gp_id=?" if gp_id else ""
    parts = [
        ("panchayats_active", "SELECT COUNT(DISTINCT gp_id) FROM users WHERE gp_id IS NOT NULL AND role='official'" + gw, a),
        ("citizens", "SELECT COUNT(*) FROM users WHERE role='citizen' AND deleted_at IS NULL" + gw, a),
        ("meetings_held", "SELECT COUNT(*) FROM meetings m WHERE m.starts_at<=?" + w, (now,) + a),
        ("meetings_upcoming", "SELECT COUNT(*) FROM meetings m WHERE m.starts_at>?" + w, (now,) + a),
        ("checkins", "SELECT COUNT(*) FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE 1=1" + w, a),
        ("women", "SELECT COUNT(*) FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE c.gender='female'" + w, a),
        ("grievances_open", "SELECT COUNT(*) FROM grievances x WHERE x.status NOT IN ('Resolved','Rejected')" + wg, ag),
        ("grievances_resolved", "SELECT COUNT(*) FROM grievances x WHERE x.status='Resolved'" + wg, ag),
        ("resolutions", "SELECT COUNT(*) FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE 1=1" + w, a),
        ("documents", "SELECT COUNT(*) FROM documents x WHERE 1=1" + wg, ag),
        ("works", "SELECT COUNT(*) FROM works x WHERE 1=1" + wg, ag),
    ]
    row = con.execute("SELECT " + ", ".join(f"({q}) {k}" for k, q, _ in parts), tuple(v for _, _, args in parts for v in args)).fetchone()
    totals = {k: int(row[k] or 0) for k, _, _ in parts}
    meetings = [dict(r) for r in con.execute(
        "SELECT m.id, m.kind, m.title, m.ward, m.starts_at, m.ends_at, m.quorum, g.name gp, g.block, g.district, "
        "(SELECT COUNT(*) FROM checkins c WHERE c.meeting_id=m.id) checkins, "
        "(SELECT COUNT(*) FROM checkins c WHERE c.meeting_id=m.id AND c.gender='female') women "
        "FROM meetings m JOIN gps g ON g.id=m.gp_id WHERE 1=1" + w + " ORDER BY m.starts_at DESC LIMIT 100", a)]
    checkins = [_id_view(r) for r in con.execute(
        "SELECT c.id, c.name, c.mobile, c.gender, c.aadhaar_last4, c.id_kind, c.ward, c.roll_match, c.phone_owner, c.verify_status, c.created_at, "
        "m.title meeting, g.name gp FROM checkins c JOIN meetings m ON m.id=c.meeting_id JOIN gps g ON g.id=m.gp_id WHERE 1=1" + w
        + " ORDER BY c.created_at DESC LIMIT 200", a)]
    grievances = [dict(r) for r in con.execute(
        "SELECT x.ref, x.category, x.category_other, x.subject, x.status, x.progress, x.private, x.created_at, x.updated_at, u.name owner, g.name gp "
        "FROM grievances x JOIN users u ON u.id=x.user_id JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg
        + " ORDER BY (x.status IN ('Resolved','Rejected')), x.updated_at DESC LIMIT 200", ag)]
    resolutions = [dict(r) for r in con.execute(
        "SELECT r.id, r.number, r.subject, r.decision, r.impl_status, r.version, r.doc_name, r.updated_at, m.title meeting, m.starts_at, g.name gp "
        "FROM resolutions r JOIN meetings m ON m.id=r.meeting_id JOIN gps g ON g.id=m.gp_id WHERE 1=1" + w + " ORDER BY r.updated_at DESC LIMIT 200", a)]
    budget = [dict(r) for r in con.execute(
        "SELECT x.year, g.name gp, SUM(CASE WHEN x.kind='receipt' THEN x.amount ELSE 0 END) receipts, "
        "SUM(CASE WHEN x.kind='expenditure' THEN x.amount ELSE 0 END) expenditure, COUNT(*) lines "
        "FROM budget_lines x JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg + " GROUP BY x.year, g.name ORDER BY x.year DESC, g.name LIMIT 200", ag)]
    funds = [dict(r) for r in con.execute(
        "SELECT x.year, x.scheme, x.opening, x.received, x.spent, g.name gp FROM scheme_funds x JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg
        + " ORDER BY x.year DESC, g.name, x.scheme LIMIT 300", ag)]
    documents = [dict(r) for r in con.execute(
        "SELECT x.id, x.category, x.title, x.year, x.name, x.uploaded_at, g.name gp FROM documents x JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg
        + " ORDER BY x.uploaded_at DESC LIMIT 200", ag)]
    works = [dict(r) for r in con.execute(
        "SELECT x.id, x.name, x.scheme, x.status, x.progress, x.sanctioned, x.spent, g.name gp FROM works x JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg
        + " ORDER BY x.updated_at DESC LIMIT 200", ag)]
    notices = [dict(r) for r in con.execute(
        "SELECT x.id, x.title, x.body, x.emailed, x.event_at, x.created_at, u.name by_name, g.name gp FROM announcements x "
        "LEFT JOIN users u ON u.id=x.created_by JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg + " ORDER BY x.created_at DESC LIMIT 200", ag)]
    scheme_apps = [dict(r) for r in con.execute(
        "SELECT x.id, x.status, x.note, x.reply, x.created_at, s.name scheme, u.name citizen, g.name gp FROM scheme_applications x "
        "JOIN schemes s ON s.id=x.scheme_id JOIN users u ON u.id=x.user_id LEFT JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg
        + " ORDER BY x.updated_at DESC LIMIT 200", ag)]
    camps = [dict(r) for r in con.execute(
        "SELECT x.id, x.title, x.camp_type, x.venue, x.starts_at, x.cancelled, g.name gp FROM camps x JOIN gps g ON g.id=x.gp_id WHERE 1=1" + wg
        + " ORDER BY x.starts_at DESC LIMIT 200", ag)]
    totals["notices"] = len(notices); totals["scheme_requests"] = len(scheme_apps)
    gp = gp_row(con, gp_id) if gp_id else None
    return {"scope": dict(gp) if gp else None, "totals": totals, "meetings": meetings, "checkins": checkins, "grievances": grievances,
            "resolutions": resolutions, "budget": budget, "funds": funds, "documents": documents, "works": works,
            "notices": notices, "scheme_apps": scheme_apps, "camps": camps}


@app.get("/api/admin/audit")
def audit_log(q: str = "", user=Depends(admin), con=Depends(get_db)):
    return {"audit": _audit_query(con, q, 500)}


def _audit_query(con, q, limit):
    like = f"%{q.strip().lower()}%"
    rows = con.execute("SELECT a.at, a.action, a.detail, a.ip, u.name, g.name gp FROM audit a LEFT JOIN users u ON u.id=a.user_id "
                       "LEFT JOIN gps g ON g.id=a.gp_id WHERE (LOWER(a.action) LIKE ? OR LOWER(a.detail) LIKE ? OR LOWER(COALESCE(u.name,'')) LIKE ? "
                       f"OR LOWER(COALESCE(g.name,'')) LIKE ?) ORDER BY a.id DESC LIMIT {int(limit)}", (like, like, like, like)).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/audit.csv")
def audit_csv(q: str = "", user=Depends(admin), con=Depends(get_db)):
    return _csv(_audit_query(con, q, 100000), ["at", "name", "action", "detail", "gp", "ip"], "audit-log.csv")


@app.get("/api/ping")
def ping():
    """Tiny request the page sends before a slow action (opening the chat): wakes this server and its database connection."""
    if config_error():
        return {"ok": False}
    con = None
    try:
        ensure_ready()
        con = db.connect()
        con.execute("SELECT 1").fetchone()
    except Exception:
        return {"ok": False}
    finally:
        if con is not None:
            con.close()
    return {"ok": True}


@app.get("/api/health")
def health():
    problem, counts, db_ms = config_error(), None, None
    if not problem:
        try:
            ensure_ready()
            con = db.connect()
            try:
                counts = location_counts(con)
                t0 = time.perf_counter()
                con.execute("SELECT 1").fetchone()
                db_ms = round((time.perf_counter() - t0) * 1000, 1)
            finally:
                con.close()
            if not counts["gram_panchayats"]:
                problem = LOCATIONS_MISSING
        except Exception as e:  # report, don't crash the health check
            problem = f"Database error: {type(e).__name__}"
    return {"ok": problem is None, "database": "postgres" if db.IS_PG else "sqlite", "problem": problem,
            "database_variable": db.DATABASE_URL_SOURCE, "vercel_env": os.environ.get("VERCEL_ENV"),
            # one round trip to the database, in ms: above ~30 ms the server and the database are probably in different regions
            "db_roundtrip_ms": db_ms, "server_region": os.environ.get("VERCEL_REGION"),
            # names only (never values), to see which storage variables this deployment received
            "storage_variables": sorted(k for k in os.environ if any(w in k for w in ("DATABASE", "POSTGRES", "NEON", "PGHOST"))),
            "locations": counts, "pai_files": sorted(f.name for f in db.PAI_DIR.glob("pai_*.json.gz")),
            "headcount_model": detector.available(),
            # true/false only, never the value: tells whether this deployment received SP_ADMIN_PASSWORD
            "admin_password_set": bool(os.environ.get("SP_ADMIN_PASSWORD", "").strip()),
            "health_reportmate": _hrm_status()}


def _hrm_status():
    if not _ready:
        return "not started"
    try:
        err = hrm_store.ensure_ready()
    except Exception as e:
        return f"error: {type(e).__name__}"
    return "ready" if err is None else f"error: {err[:160]}"


# ---------------------------------------------------------------- site assistant (round chat button on every page)
from chatbot import build_router as chat_router  # noqa: E402
app.include_router(chat_router(get_db=get_db, optional_user=optional_user, client_ip=client_ip, grade_of=grade_of, themes=THEMES,
                               prepare=seed_schemes))


# ---------------------------------------------------------------- Health ReportMate (citizen medical reports module)
app.include_router(hrm_router(get_db=get_db, current_user=current_user, client_ip=client_ip))


@app.get("/health")
def health_reportmate_page():
    """Health ReportMate lives in the portal now: Health camps → My health reports."""
    return RedirectResponse("/#hrm", status_code=307)


@app.get("/health-share")
def health_share_page():
    return FileResponse(FRONTEND / "health-share.html", media_type="text/html",
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


# ---------------------------------------------------------------- frontend files
STATIC = {"manifest.webmanifest": "application/manifest+json", "sw.js": "application/javascript", "icon.svg": "image/svg+xml",
          "icon-192.png": "image/png", "icon-512.png": "image/png", "index.html": "text/html"}


@app.get("/")
def index():
    f = FRONTEND / "index.html"
    if not f.exists():
        return RedirectResponse("/index.html", status_code=307)
    return FileResponse(f, media_type="text/html", headers={"Cache-Control": "no-cache"})


OCR_FILES = {"tesseract.min.js": "application/javascript", "worker.min.js": "application/javascript",
             "tesseract-core-lstm.wasm.js": "application/javascript", "tesseract-core-simd-lstm.wasm.js": "application/javascript",
             "eng.traineddata.gz": "application/octet-stream"}


@app.get("/ocr/{name}")
def ocr_file(name: str):
    """In-browser photo reading (Tesseract.js) for Health reports. On Vercel these are served as static files."""
    f = FRONTEND / "ocr" / name
    if name in OCR_FILES and f.exists():
        return FileResponse(f, media_type=OCR_FILES[name], headers={"Cache-Control": "public, max-age=604800"})
    raise HTTPException(404, "Not found")


@app.get("/{name}")
def static_file(name: str):
    f = FRONTEND / name
    if (re.fullmatch(r"i18n-([a-z]{2}|base)\.js", name) or name == "app.js") and f.exists():  # scripts; ?v=<hash> changes with content  # language file; its name changes with its content
        return FileResponse(f, media_type="application/javascript", headers={"Cache-Control": "public, max-age=31536000, immutable"})
    if name in STATIC and f.exists():
        headers = {"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"} if name == "sw.js" else {}
        return FileResponse(f, media_type=STATIC[name], headers=headers)
    raise HTTPException(404, "Not found")
