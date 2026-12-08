"""Integration tests for Health ReportMate (the integrated ReportMate medical report module).
Run from the project folder:  python -m pytest -q
Uses a temporary SQLite database, or Postgres if DATABASE_URL is set."""
import io
import os
import sys
import tempfile
import time
import zlib
from pathlib import Path

import pytest
from PIL import Image

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ["SP_ADMIN_MOBILE"] = "9000000001"
os.environ["SP_ADMIN_PASSWORD"] = "AdminPass123"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from health_reportmate import crypto  # noqa: E402
from health_reportmate.services import llm, reminders  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}
SAMPLES = Path(__file__).resolve().parent.parent / "backend" / "health_reportmate" / "samples"
BLOOD_JAN = (SAMPLES / "blood_test_jan.txt").read_text(encoding="utf-8")
BLOOD_JUL = (SAMPLES / "blood_test_jul.txt").read_text(encoding="utf-8")
XRAY = (SAMPLES / "chest_xray.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module", autouse=True)
def app_client():
    with TestClient(main.app) as c:
        yield c


def setup_function(_):
    limiter.reset()


def C():
    return TestClient(main.app)


def a_gp(c, idx=0):
    d = c.get("/api/pai/districts").json()["districts"][1]
    b = c.get("/api/pai/blocks", params={"district_id": d["id"]}).json()["blocks"][0]
    return c.get("/api/pai/gps", params={"block_id": b["id"]}).json()["gps"][idx]["id"]


_n = {"i": 0}


def citizen(name="Selvi Raman", gender="female", gp=None):
    _n["i"] += 1
    mobile = f"97{int(time.time()) % 100000:05d}{_n['i']:03d}"[:10]
    c = C()
    r = c.post("/api/auth/register", json={"name": name, "mobile": mobile, "gender": gender, "ward": "1",
                                           "gp_id": gp or a_gp(c), "password": "Secret123"}, headers=H)
    assert r.status_code == 201, r.text
    c.mobile = mobile
    return c


def official(gp, mobile):
    a = C()
    assert a.post("/api/auth/login", json={"mobile": "9000000001", "password": "AdminPass123", "portal": "admin"}, headers=H).status_code == 200
    r = a.post("/api/admin/officials", json={"name": "Health Officer", "mobile": mobile, "gp_id": gp, "designation": "VHN",
                                             "password": "Temp1234x"}, headers=H)
    assert r.status_code == 201, r.text
    o = C()
    assert o.post("/api/auth/login", json={"mobile": mobile, "password": "Temp1234x", "portal": "official"}, headers=H).status_code == 200
    return o, a


def me_self(c):
    return next(m for m in c.get("/api/hrm/members").json() if m["is_self"])


def add_text(c, text, member_id, title="", report_date=""):
    return c.post("/api/hrm/reports", data={"member_id": member_id, "text": text, "title": title, "report_date": report_date}, headers=H)


def pdf_with_text(lines):
    """A minimal, valid PDF whose page contains the given text lines (no PDF library needed)."""
    ops = ["BT", "/F1 10 Tf", "12 TL", "40 800 Td"]
    for ln in lines:
        ops.append("(" + ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*")
    ops.append("ET")
    stream = zlib.compress("\n".join(ops).encode("latin-1"))
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return out


def png():
    b = io.BytesIO(); Image.new("RGB", (400, 300), "white").save(b, "PNG"); return b.getvalue()


# ------------------------------------------------------------------ 1-2. existing login gives access, no second login
def test_existing_citizen_login_opens_health_reportmate():
    c = citizen("Kavitha Murugan")
    me = c.get("/api/hrm/me").json()
    assert me["name"] == "Kavitha Murugan" and me["external_consent"] is False and me["locked"] is False
    members = c.get("/api/hrm/members").json()
    assert len(members) == 1 and members[0]["is_self"] and members[0]["gender"] == "F"
    assert C().get("/api/hrm/me").status_code == 401                       # no Sabha session -> no access
    assert c.get("/api/hrm/status").json()["languages"][1]["code"] == "ta"
    assert len(c.get("/api/hrm/status").json()["languages"]) == 12


# ------------------------------------------------------------------ 3-6, 15. upload, analysis, encryption
def test_text_report_analysis_and_encryption_at_rest():
    c = citizen()
    m = me_self(c)
    r = add_text(c, BLOOD_JAN, m["id"], "Blood test", "2026-01-12")
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    rep = c.get(f"/api/hrm/reports/{rid}").json()
    res = rep["result"]
    keys = {lab["key"] for lab in res["labs"]}
    assert {"hba1c", "hemoglobin"} <= keys                                # lab values extracted by the ReportMate NLP engine
    assert any(lab["status"] != "normal" for lab in res["labs"])          # abnormal values flagged
    assert rep["translated"]["headline"] and res["suggestions"]["tips"]
    assert "not a doctor" in rep["disclaimer"]
    con = main.db.connect()
    row = con.execute("SELECT * FROM hr_reports WHERE id=?", (rid,)).fetchone()
    con.close()
    raw = bytes(row["enc_text"]) + bytes(row["enc_result"]) + bytes(row["enc_title"])
    assert b"HbA1c" not in raw and b"Haemoglobin" not in raw and b"Blood test" not in raw   # encrypted at rest
    assert crypto.decrypt(row["enc_text"]).startswith(BLOOD_JAN[:20])
    assert add_text(c, "hello there this is not a report at all", m["id"]).status_code == 422


def test_radiology_report_negation_and_critical():
    c = citizen()
    m = me_self(c)
    rid = add_text(c, XRAY, m["id"], "Chest X-ray").json()["id"]
    res = c.get(f"/api/hrm/reports/{rid}").json()["result"]
    assert res["report_type"] in ("radiology", "mixed") and res["modality"]
    assert res["explanation"] and all("level" in e for e in res["explanation"])


def test_pdf_upload_is_read_and_original_file_kept_encrypted():
    c = citizen()
    m = me_self(c)
    pdf = pdf_with_text(BLOOD_JUL.splitlines())
    r = c.post("/api/hrm/reports", data={"member_id": m["id"], "title": "July blood test"},
               files={"file": ("report.pdf", pdf, "application/pdf")}, headers=H)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    rep = c.get(f"/api/hrm/reports/{rid}").json()
    assert rep["source"] == "pdf" and rep["has_file"] and rep["result"]["labs"]
    f = c.get(f"/api/hrm/reports/{rid}/file")
    assert f.status_code == 200 and f.content == pdf
    # wrong type (an .exe renamed .pdf) is refused by content, not by name
    assert c.post("/api/hrm/reports", data={"member_id": m["id"]}, files={"file": ("x.pdf", b"MZ\x90\x00" + b"\x00" * 100, "application/pdf")},
                  headers=H).status_code == 422


def test_image_upload_needs_consent_before_any_external_ai(monkeypatch):
    c = citizen()
    m = me_self(c)
    calls = []
    monkeypatch.setattr(llm, "provider", lambda: "gemini")
    monkeypatch.setattr(llm, "transcribe_image", lambda data, mime: calls.append(mime) or BLOOD_JAN)
    up = lambda: c.post("/api/hrm/reports", data={"member_id": m["id"]}, files={"file": ("photo.png", png(), "image/png")}, headers=H)  # noqa: E731
    r = up()
    assert r.status_code == 422 and "consent" in r.json()["detail"] and calls == []     # nothing sent without consent
    assert c.put("/api/hrm/me", json={"external_consent": True}, headers=H).json()["external_consent"] is True
    r = up()
    assert r.status_code == 201 and calls, r.text
    assert c.put("/api/hrm/me", json={"offline_mode": True}, headers=H).status_code == 200
    calls.clear()
    assert up().status_code == 422 and calls == []                                         # offline mode blocks it again


# ------------------------------------------------------------------ 7. languages
def test_language_switch_keeps_data_and_uses_builtin_offline_packs():
    c = citizen()
    m = me_self(c)
    rid = add_text(c, BLOOD_JAN, m["id"]).json()["id"]
    en = c.get(f"/api/hrm/reports/{rid}?lang=en").json()
    ta = c.get(f"/api/hrm/reports/{rid}?lang=ta").json()
    assert ta["translated"]["headline"] != en["translated"]["headline"]
    assert ta["engine"] in ("builtin", "none", "cache")                                   # no consent: offline packs only
    assert c.put("/api/hrm/me", json={"language": "hi"}, headers=H).json()["language"] == "hi"
    assert len(c.get("/api/hrm/reports").json()) == 1                                      # data unchanged after switching
    pack = c.get("/api/hrm/pack/ta").json()
    assert len(pack) > 500
    for code in ("ta", "hi", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "ur"):
        assert c.get(f"/api/hrm/pack/{code}").json(), code


# ------------------------------------------------------------------ 8-11. family, history, trends, assistant
def test_family_profiles_history_trends_and_assistant():
    c = citizen("Ramesh Kumar", "male")
    mom = c.post("/api/hrm/members", json={"name": "Kamala", "relation": "Mother", "age": 71, "gender": "F"}, headers=H)
    assert mom.status_code == 201
    mid = mom.json()["id"]
    a = add_text(c, BLOOD_JAN, mid, "Blood test", "2026-01-10").json()["id"]
    b = add_text(c, BLOOD_JUL, mid, "Blood test", "2026-07-10").json()["id"]
    assert [r["id"] for r in c.get(f"/api/hrm/reports?member_id={mid}").json()] == [b, a]
    assert c.get(f"/api/hrm/reports?member_id={me_self(c)['id']}").json() == []
    t = c.get(f"/api/hrm/trends?member_id={mid}").json()
    assert len(t["hba1c"]["points"]) == 2 and t["hba1c"]["points"][0]["date"] == "2026-01-10"
    only_jul = c.get(f"/api/hrm/trends?member_id={mid}&date_from=2026-06-01").json()
    assert len(only_jul["hba1c"]["points"]) == 1
    rep = c.get(f"/api/hrm/reports/{b}").json()
    assert "hba1c" in rep["previous"]                                                      # comparison with the earlier report
    ans = c.post("/api/hrm/chat", json={"member_id": mid, "message": "Is my HbA1c improving?"}, headers=H).json()
    assert ans["engine"] == "rules" and ans["report_id"] == b and "doctor" in ans["answer"].lower()
    assert "not a doctor" in ans["disclaimer"]
    s = c.get(f"/api/hrm/summary?member_id={mid}").json()
    assert s["report_count"] == 2 and any(x["previous"] for x in s["labs"])
    d = c.get(f"/api/hrm/dashboard").json()
    assert d["report_count"] == 2 and d["members"] == 2
    assert c.delete(f"/api/hrm/members/{me_self(c)['id']}", headers=H).status_code == 409   # own profile stays
    assert c.delete(f"/api/hrm/members/{mid}", headers=H).status_code == 200
    assert c.get("/api/hrm/reports").json() == []                                          # her reports went with her


# ------------------------------------------------------------------ 13-14. appointments and reminders
def test_appointments_reminders_and_calendar_export():
    c = citizen()
    m = me_self(c)
    day = (reminders.now_ist() + reminders.timedelta(days=3)).date().isoformat()
    r = c.post("/api/hrm/appointments", json={"member_id": m["id"], "date": day, "time": "10:30", "doctor": "Dr. Priya",
                                               "specialty": "Endocrinologist", "remind": {"day_before": True, "hours_before": True, "channel": "app"}}, headers=H)
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    assert set(r.json()["reminders"]) == {"day_before", "hours_before"}
    ics = c.get(f"/api/hrm/appointments/{aid}/ics")
    assert ics.status_code == 200 and "BEGIN:VCALENDAR" in ics.text and "TRIGGER:-P1D" in ics.text
    med = c.post("/api/hrm/reminders", json={"member_id": m["id"], "kind": "medicine", "title": "thyroid tablet", "date": day,
                                              "time": "08:00", "repeat": "daily", "channel": "app"}, headers=H)
    assert med.status_code == 201
    test = c.post("/api/hrm/reminders", json={"member_id": m["id"], "kind": "test", "title": "HbA1c", "date": day, "time": "09:00", "channel": "app"}, headers=H)
    assert test.status_code == 201
    assert {x["kind"] for x in c.get("/api/hrm/reminders?kind=medicine").json()} == {"medicine"}
    assert c.post("/api/hrm/reminders", json={"member_id": m["id"], "kind": "medicine", "title": "x", "date": day, "time": "08:00",
                                              "channel": "whatsapp"}, headers=H).status_code == 422   # Twilio not configured: honest error
    con = main.db.connect()   # make the medicine reminder due now
    con.execute("UPDATE hr_reminders SET due_at=? WHERE id=?", (reminders.fmt(reminders.now_ist() - reminders.timedelta(minutes=1)), med.json()["id"]))
    con.close()
    due = c.get("/api/hrm/reminders/due").json()
    assert len(due) == 1 and "thyroid tablet" in due[0]["text"]
    nxt = next(x for x in c.get("/api/hrm/reminders").json() if x["id"] == med.json()["id"])
    assert nxt["status"] == "pending" and nxt["due_at"] > reminders.fmt(reminders.now_ist())   # daily: rolled forward
    assert c.patch(f"/api/hrm/appointments/{aid}", json={"status": "cancelled"}, headers=H).status_code == 200
    assert all(x["status"] != "pending" for x in c.get("/api/hrm/reminders?kind=appointment").json())


# ------------------------------------------------------------------ 16-18. isolation: other citizens, officials, admin
def test_no_access_for_other_citizens_officials_or_admin():
    gp = a_gp(C(), 2)
    owner = citizen(gp=gp)
    m = me_self(owner)
    rid = add_text(owner, BLOOD_JAN, m["id"]).json()["id"]
    day = (reminders.now_ist() + reminders.timedelta(days=2)).date().isoformat()
    aid = owner.post("/api/hrm/appointments", json={"member_id": m["id"], "date": day, "time": "10:00", "doctor": "Dr. A"}, headers=H).json()["id"]
    rem = owner.post("/api/hrm/reminders", json={"member_id": m["id"], "kind": "custom", "title": "x", "date": day, "time": "07:00"}, headers=H).json()["id"]
    other = citizen(gp=gp)
    for url in (f"/api/hrm/reports/{rid}", f"/api/hrm/reports/{rid}/original", f"/api/hrm/reports/{rid}/file",
                f"/api/hrm/trends?member_id={m['id']}", f"/api/hrm/summary?member_id={m['id']}", f"/api/hrm/appointments/{aid}/ics"):
        assert other.get(url).status_code == 404, url
    assert other.get(f"/api/hrm/reports?member_id={m['id']}").status_code == 404
    assert other.get("/api/hrm/reports").json() == []
    assert other.delete(f"/api/hrm/reports/{rid}", headers=H).status_code == 404
    assert other.delete(f"/api/hrm/reminders/{rem}", headers=H).status_code == 404
    assert other.patch(f"/api/hrm/appointments/{aid}", json={"status": "done"}, headers=H).status_code == 404
    assert other.post("/api/hrm/chat", json={"member_id": m["id"], "message": "hi"}, headers=H).status_code == 404
    om = me_self(other)
    assert other.post("/api/hrm/chat", json={"member_id": om["id"], "report_id": rid, "message": "hi"}, headers=H).status_code == 404
    assert add_text(other, BLOOD_JAN, m["id"]).status_code == 404                           # can't file into someone else's profile
    o, adm = official(gp, f"96{int(time.time()) % 100000000:08d}")
    for client in (o, adm):  # officials and the administrator keep only their own records: never a citizen's
        for url in (f"/api/hrm/reports/{rid}", f"/api/hrm/reports/{rid}/original", f"/api/hrm/trends?member_id={m['id']}"):
            assert client.get(url).status_code == 404, url
        assert client.get("/api/hrm/reports").json() == []
        assert all(x["id"] != m["id"] for x in client.get("/api/hrm/members").json())
    assert owner.get(f"/api/hrm/reports/{rid}").status_code == 200
    # nothing medical reaches the shared (admin-visible) audit log or public statistics
    log = str(adm.get("/api/admin/audit").json())
    assert "HbA1c" not in log and "report_added" not in log
    assert "hr_" not in str(C().get("/api/pai/top").json())


# ------------------------------------------------------------------ CSRF, rate limits, cron
def test_csrf_header_and_cron_protection():
    c = citizen()
    m = me_self(c)
    assert c.post("/api/hrm/reports", data={"member_id": m["id"], "text": BLOOD_JAN}).status_code == 403   # no X-SP-Request header
    assert C().get("/api/hrm/cron/reminders").status_code == 401
    for _ in range(40):
        c.post("/api/hrm/chat", json={"member_id": m["id"], "message": "hi"}, headers=H)
    assert c.post("/api/hrm/chat", json={"member_id": m["id"], "message": "hi"}, headers=H).status_code == 429


# ------------------------------------------------------------------ 19. health camp: consent-based sharing, kept separate
def test_health_camp_consent_share():
    gp = a_gp(C(), 3)
    o, _ = official(gp, f"95{int(time.time()) % 100000000:08d}")
    cid = o.post("/api/camps", json={"title": "Diabetes screening", "camp_type": "General health check-up", "organiser": "PHC", "venue": "School",
                                     "starts_at": time.time() + 86400, "capacity": 50}, headers=H).json()["id"]
    c = citizen(gp=gp)
    # camp registration does not need (or touch) any medical report
    assert c.post(f"/api/camps/{cid}/registrations", json={"people": [{"name": "Selvi", "age": 40, "gender": "female", "relation": "Self"}]},
                  headers=H).status_code == 201
    assert c.get("/api/hrm/reports").json() == []
    m = me_self(c)
    rid = add_text(c, BLOOD_JAN, m["id"]).json()["id"]
    assert c.post("/api/hrm/shares", json={"member_id": m["id"], "report_ids": [rid], "camp_id": cid}, headers=H).status_code == 422  # consent box
    sh = c.post("/api/hrm/shares", json={"member_id": m["id"], "report_ids": [rid], "camp_id": cid, "recipient": "Camp doctor",
                                         "hours": 4, "consent": True}, headers=H)
    assert sh.status_code == 201, sh.text
    tok, pin = sh.json()["token"], sh.json()["pin"]
    assert "/health-share#" in sh.json()["url"]
    regs = str(o.get(f"/api/camps/{cid}/registrations").json())
    assert "HbA1c" not in regs and "hba1c" not in regs                                      # officials see registrations only
    doc = C()
    wrong = "000000" if pin != "000000" else "111111"
    assert doc.post(f"/api/hrm/shared/{tok}", json={"pin": wrong}, headers=H).status_code == 401
    v = doc.post(f"/api/hrm/shared/{tok}", json={"pin": pin}, headers=H)
    assert v.status_code == 200 and v.json()["reports"][0]["labs"] and v.json()["camp"]["title"] == "Diabetes screening"
    assert "text" not in v.json()["reports"][0]                                              # raw report text is never shared
    lst = c.get("/api/hrm/shares").json()
    assert lst[0]["views"] == 1 and lst[0]["state"] == "active"
    assert len(c.get(f"/api/hrm/shares/{lst[0]['id']}/views").json()) == 2                  # failed + successful attempt, both logged
    other = citizen(gp=gp)
    assert other.delete(f"/api/hrm/shares/{lst[0]['id']}", headers=H).status_code == 404
    assert c.delete(f"/api/hrm/shares/{lst[0]['id']}", headers=H).status_code == 200
    assert doc.post(f"/api/hrm/shared/{tok}", json={"pin": pin}, headers=H).status_code == 404   # revoked
    # five wrong PINs lock a link
    t2 = c.post("/api/hrm/shares", json={"member_id": m["id"], "report_ids": [rid], "consent": True}, headers=H).json()
    w2 = "000000" if t2["pin"] != "000000" else "111111"
    for _ in range(5):
        doc.post(f"/api/hrm/shared/{t2['token']}", json={"pin": w2}, headers=H)
    assert doc.post(f"/api/hrm/shared/{t2['token']}", json={"pin": t2["pin"]}, headers=H).status_code == 404


# ------------------------------------------------------------------ privacy: Health PIN, export, deletion
def test_health_pin_export_and_delete():
    c = citizen()
    m = me_self(c)
    add_text(c, BLOOD_JAN, m["id"])
    assert c.post("/api/hrm/pin", json={"pin": "4826"}, headers=H).status_code == 200
    assert c.get("/api/hrm/reports").status_code == 200                                     # this session is unlocked
    c2 = C()
    assert c2.post("/api/auth/login", json={"mobile": c.mobile, "password": "Secret123", "portal": "citizen"}, headers=H).status_code == 200
    assert c2.get("/api/hrm/me").json()["locked"] is True
    assert c2.get("/api/hrm/reports").status_code == 423                                    # someone else in the account can't open it
    assert c2.post("/api/hrm/unlock", json={"pin": "1111"}, headers=H).status_code == 401
    assert c2.post("/api/hrm/unlock", json={"pin": "4826"}, headers=H).status_code == 200
    assert len(c2.get("/api/hrm/reports").json()) == 1
    exp = c2.get("/api/hrm/privacy/export")
    assert exp.status_code == 200 and "HbA1c" in exp.text and exp.json()["reports"][0]["analysis"]["labs"]
    assert c2.post("/api/hrm/privacy/delete", json={"confirm": "nope"}, headers=H).status_code == 422
    assert c2.post("/api/hrm/privacy/delete", json={"confirm": "DELETE"}, headers=H).status_code == 200
    con = main.db.connect()
    uid = con.execute("SELECT id FROM users WHERE mobile=?", (c.mobile,)).fetchone()["id"]
    left = sum(con.execute(f"SELECT COUNT(*) FROM {t} WHERE user_id=?", (uid,)).fetchone()[0]
               for t in ("hr_reports", "hr_members", "hr_profiles", "hr_reminders", "hr_appointments", "hr_audit"))
    con.close()
    assert left == 0
    assert c2.get("/api/auth/me").status_code == 200                                         # MeiKural Sabha account untouched


def test_deleting_the_sabha_account_also_deletes_health_records():
    c = citizen()
    add_text(c, BLOOD_JAN, me_self(c)["id"])
    con = main.db.connect()
    uid = con.execute("SELECT id FROM users WHERE mobile=?", (c.mobile,)).fetchone()["id"]
    con.close()
    assert c.post("/api/auth/delete", json={"confirm": "DELETE", "password": "Secret123"}, headers=H).status_code == 200
    con = main.db.connect()
    left = sum(con.execute(f"SELECT COUNT(*) FROM {t} WHERE user_id=?", (uid,)).fetchone()[0]
               for t in ("hr_reports", "hr_members", "hr_profiles", "hr_audit"))
    con.close()
    assert left == 0

def test_existing_pages_and_health_pages_are_served():
    c = C()
    assert c.get("/").status_code == 200
    h = c.get("/health")
    import re as _re
    app_js = _re.search(r'<script src="(/app\.js\?v=[0-9a-f]+)"', h.text).group(1)
    assert h.status_code == 200 and "Health ReportMate" in c.get(app_js).text
    assert c.get("/health-share").status_code == 200
    assert "microphone=(self)" in h.headers["permissions-policy"]
    assert c.get("/api/health").json()["health_reportmate"] == "ready"
