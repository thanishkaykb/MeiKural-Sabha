"""Signed attendance sheet uploads, email set-up under common variable names, PAI round labels, chatbot routing."""
import io
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ["SP_ADMIN_MOBILE"] = "9000000001"
os.environ["SP_ADMIN_PASSWORD"] = "AdminPass123"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import chatbot  # noqa: E402
import mailer  # noqa: E402
import main  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}
MAIL_VARS = ["SP_RESEND_API_KEY", "RESEND_API_KEY", "SP_RESEND_KEY", "RESEND_KEY", "RESEND_API", "RESEND_TOKEN", "RESEND",
             "SP_MAIL_FROM", "MAIL_FROM", "EMAIL_FROM", "RESEND_FROM", "SP_EMAIL_FROM", "SENDER_EMAIL", "FROM_EMAIL",
             "SP_SMTP_HOST", "SMTP_HOST", "SP_SMTP_USER", "SMTP_USER", "SP_MAIL_BACKEND"]


@pytest.fixture(scope="module", autouse=True)
def app_client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    limiter.reset()
    for k in MAIL_VARS + ["GEMINI_API_KEY", "OPENAI_API_KEY"]:
        monkeypatch.delenv(k, raising=False)


def C():
    return TestClient(main.app)


def a_gp(c):
    d = c.get("/api/pai/districts").json()["districts"][2]
    b = c.get("/api/pai/blocks", params={"district_id": d["id"]}).json()["blocks"][0]
    return c.get("/api/pai/gps", params={"block_id": b["id"]}).json()["gps"][0]["id"]


def admin():
    c = C()
    assert c.post("/api/auth/login", json={"mobile": "9000000001", "password": "AdminPass123", "portal": "admin"}, headers=H).status_code == 200
    return c


def official(gp, mobile):
    r = admin().post("/api/admin/officials", json={"name": "Sheet Officer", "mobile": mobile, "gp_id": gp, "designation": "Special Officer",
                                                    "password": "Temp1234x"}, headers=H)
    assert r.status_code == 201, r.text
    o = C()
    assert o.post("/api/auth/login", json={"mobile": mobile, "password": "Temp1234x", "portal": "official"}, headers=H).status_code == 200
    assert o.post("/api/auth/password", json={"current": "Temp1234x", "new": "NewPass789"}, headers=H).status_code == 200
    return o


def jpeg():
    a = np.random.default_rng(3).integers(0, 255, (400, 300, 3), dtype=np.uint8)
    b = io.BytesIO(); Image.fromarray(a).save(b, "JPEG"); return b.getvalue()


# ------------------------------------------------------------------ attendance sheet
def test_signed_attendance_sheet_upload_view_delete():
    gp = a_gp(C())
    o = official(gp, "9333300001")
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Gram Sabha", "venue": "School", "quorum": 50, "starts_at": time.time() - 60}, headers=H).json()["id"]
    img = jpeg()
    r = o.post(f"/api/meetings/{mid}/sheets", files={"file": ("sheet.jpg", img, "image/jpeg")}, data={"note": "page 1 of 2"}, headers=H)
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    pdf = b"%PDF-1.4\n%test\n"
    assert o.post(f"/api/meetings/{mid}/sheets", files={"file": ("p2.pdf", pdf, "application/pdf")}, headers=H).status_code == 201
    assert o.post(f"/api/meetings/{mid}/sheets", files={"file": ("x.csv", b"ward,voter_id\n", "text/csv")}, headers=H).status_code == 422
    m = o.get(f"/api/meetings/{mid}").json()
    assert [s["note"] for s in m["sheets"]] == ["page 1 of 2", ""] and m["sheets"][0]["by_name"] == "Sheet Officer"
    got = o.get(f"/api/sheets/{sid}")
    assert got.status_code == 200 and got.content == img
    # another panchayat's official and citizens cannot see it
    other = official(gp + 1, "9333300002")
    assert other.get(f"/api/sheets/{sid}").status_code == 404
    assert C().get(f"/api/sheets/{sid}").status_code == 401
    assert o.delete(f"/api/sheets/{sid}", headers=H).status_code == 200
    assert len(o.get(f"/api/meetings/{mid}").json()["sheets"]) == 1


def test_sheet_not_before_meeting_starts():
    o = official(a_gp(C()), "9333300003")
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Later", "venue": "Hall", "quorum": 50, "starts_at": time.time() + 9 * 86400}, headers=H).json()["id"]
    assert o.post(f"/api/meetings/{mid}/sheets", files={"file": ("s.jpg", jpeg(), "image/jpeg")}, headers=H).status_code == 409


# ------------------------------------------------------------------ email set-up
def test_resend_key_under_resends_own_name_is_accepted(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_123")
    st = mailer.status()
    assert mailer.configured() and st["provider"] == "resend"
    assert st["from"] == mailer.TEST_SENDER and st["warning"] == "test_sender"   # no sender address yet: Resend's test sender
    monkeypatch.setenv("MAIL_FROM", "notices@example.in")
    st = mailer.status()
    assert st["from"] == "MeiKural Sabha <notices@example.in>" and st["warning"] == ""
    cfg = C().get("/api/auth/config").json()
    assert cfg["email"] is True and cfg["email_from"] == "MeiKural Sabha <notices@example.in>"


def test_any_resend_spelling_and_quotes(monkeypatch):
    monkeypatch.setenv("Resend_Api_Key_Prod", "re_abc")
    assert mailer.provider() == "resend"
    monkeypatch.delenv("Resend_Api_Key_Prod")
    monkeypatch.setenv("SP_RESEND_API_KEY", '"re_quoted"')
    assert mailer._resend_key() == "re_quoted"


def test_admin_test_email(monkeypatch):
    a = admin()
    assert a.post("/api/admin/mail-test", json={"to": "me@example.org"}, headers=H).status_code == 400   # not set up
    monkeypatch.setenv("SP_MAIL_BACKEND", "memory")
    mailer.OUTBOX.clear()
    r = a.post("/api/admin/mail-test", json={"to": "me@example.org"}, headers=H)
    assert r.status_code == 200 and mailer.OUTBOX[-1]["to"] == "me@example.org"
    assert official(a_gp(C()), "9333300004").post("/api/admin/mail-test", json={"to": "x@example.org"}, headers=H).status_code == 403


def test_resend_refusal_reason_is_shown(monkeypatch):
    import urllib.error
    import urllib.request
    monkeypatch.setenv("RESEND_API_KEY", "re_x")

    def refuse(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"message": "The example.in domain is not verified."}'))
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(mailer.MailFailed, match="domain is not verified"):
        mailer.send("a@example.org", "s", "t")
    sent, failed = mailer.send_many([{"to": "a@example.org", "subject": "s", "text": "t"}])
    assert (sent, failed) == (0, 1) and "not verified" in mailer.LAST_ERROR


# ------------------------------------------------------------------ PAI rounds
def test_pai_rounds_and_pai3_status():
    c = C()
    meta = c.get("/api/pai/districts").json()["meta"]
    assert meta["latest"] == {"name": "PAI 2.0", "year": "2023-24"} and meta["previous"]["name"] == "PAI 1.0"
    assert meta["pai3"]["year"] == "2025-26" and meta["pai3"]["published"] is False
    gp = c.get(f"/api/pai/gp/{a_gp(c)}").json()
    assert gp["pai2"]["label"] == "PAI 2.0 (2023-24)" and gp["pai1"]["label"] == "PAI 1.0 (2022-23)"


# ------------------------------------------------------------------ chatbot
def test_everyday_questions_get_no_unrelated_cards(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    seen = {}

    def fake(system, user, history, max_tokens=700, search=False, budget=12):
        seen["search"] = search
        return "An answer."
    monkeypatch.setattr(chatbot, "ai_complete", fake)
    c = C()
    # Things that change (office holders, phone prices) are checked with Google Search; fixed knowledge is answered at once
    for q, srch in (("who is the prime minister of india", True), ("how to grow tomatoes at home", False),
                    ("best mobile phone under 20000", True)):
        d = c.post("/api/chat", json={"message": q}, headers=H).json()
        assert d["answer"] == "An answer." and d["cards"] == [] and seen["search"] is srch, (q, d)
    d = c.post("/api/chat", json={"message": "schemes for farmers"}, headers=H).json()
    assert any(x["type"] == "scheme" for x in d["cards"])


def test_general_question_without_ai_uses_wikipedia(monkeypatch):
    monkeypatch.setattr(chatbot, "web_lookup", lambda q, lang="en", budget=6: {"text": "Paris is the capital of France.",
                                                                              "source": "Source: Wikipedia – Paris (https://en.wikipedia.org/wiki/Paris)"})
    d = C().post("/api/chat", json={"message": "what is the capital of france"}, headers=H).json()
    assert d["answer"].startswith("Paris is the capital") and "wikipedia" in d["answer"].lower() and d["web"] is True


# ------------------------------------------------------------------ place names, admin desk
def test_village_names_have_no_serial_numbers():
    import db
    con = db.connect()
    names = [r["name"] for r in con.execute("SELECT name FROM gps")]
    assert names and not [n for n in names if __import__("re").match(r"^\s*(no\.?\s*)?\d", n, __import__("re").I)]
    assert "Kolathur (57)" in names and "Kolathur (23)" in names   # same name twice in one block: number after it
    assert db.clean_place("139-Thandalam") == "Thandalam" and db.clean_place("Ayakkaranpulam 1") == "Ayakkaranpulam 1"


def test_renamed_village_keeps_its_id():
    import db
    con = db.connect()
    g = con.execute("SELECT id, block_id FROM gps WHERE name='Thandalam (139)'").fetchone()
    con.execute("UPDATE gps SET name='139-Thandalam' WHERE id=?", (g["id"],))
    con.execute("DELETE FROM settings WHERE key LIKE 'pai_loaded:%'")
    db.load_pai(con)
    assert con.execute("SELECT name FROM gps WHERE id=?", (g["id"],)).fetchone()["name"] == "Thandalam (139)"
    assert not con.execute("SELECT 1 FROM gps WHERE name='139-Thandalam'").fetchone()


def test_admin_desk_lists_every_panchayats_meetings():
    c = C()
    o1, o2 = official(a_gp(c), "9333300011"), official(a_gp(c) + 5, "9333300012")
    for o in (o1, o2):
        assert o.post("/api/meetings", json={"kind": "gram", "occasion": "GS", "venue": "Hall", "quorum": 50, "starts_at": time.time() + 86400 * 8}, headers=H).status_code == 201
    ms = admin().get("/api/meetings?all=1").json()["meetings"]
    assert len({m["gp_id"] for m in ms}) >= 2 and all(m["gp_name"] for m in ms)
    assert all("gp_name" not in m for m in o1.get("/api/meetings?all=1").json()["meetings"])   # officials: own panchayat only


# ------------------------------------------------------------------ SMS notices and who gets them
import sms  # noqa: E402

_seq = [0]


def place(i=4):
    c = C()
    d = c.get("/api/pai/districts").json()["districts"][i]
    b = c.get("/api/pai/blocks", params={"district_id": d["id"]}).json()["blocks"][0]
    gs = c.get("/api/pai/gps", params={"block_id": b["id"]}).json()["gps"]
    return d["id"], b["id"], gs[0]["id"], gs[1]["id"]


def villager(d, b, g):
    _seq[0] += 1
    m = f"97{int(time.time()) % 10000:04d}{_seq[0]:04d}"
    c = C()
    r = c.post("/api/auth/register", headers=H, json={"name": "Valli Murugan", "mobile": m, "gender": "female", "ward": "2", "gp_id": g,
                                                       "district_id": d, "block_id": b, "email": f"v{m}@example.org", "password": "Villager123x"})
    assert r.status_code == 201, r.text
    return c, m


@pytest.fixture
def sms_box(monkeypatch):
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    sms.OUTBOX.clear()
    return sms.OUTBOX


def test_sms_notice_reaches_registered_phones_of_the_village(sms_box):
    d, b, g, g2 = place()
    _, m1 = villager(d, b, g)
    _, other = villager(d, b, g2)
    o = official(g, "9333300021")
    info = o.get("/api/announcements").json()
    assert info["sms_available"] and info["sms_recipients"] >= 2   # villager + the official
    r = o.post("/api/announcements", json={"title": "Water supply off on Monday", "body": "Tank cleaning.", "email": False, "sms": True}, headers=H)
    assert r.status_code == 201, r.text
    j = r.json()
    sent = {x["to"] for x in sms_box}
    assert m1 in sent and other not in sent and j["smsed"] == len(sent) and j["sms_failed"] == 0
    assert "Water supply off on Monday" in sms_box[0]["text"] and "Village Panchayat" in sms_box[0]["text"]


def test_sms_not_sent_when_not_ticked_or_not_set_up(sms_box, monkeypatch):
    d, b, g, _ = place()
    villager(d, b, g)
    o = official(g, "9333300022")
    assert o.post("/api/announcements", json={"title": "Only a banner", "email": False}, headers=H).json()["smsed"] == 0
    monkeypatch.delenv("SP_SMS_BACKEND")
    for k in ("SMSGATE_USERNAME", "SMSGATE_PASSWORD", "TEXTBEE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    j = o.post("/api/announcements", json={"title": "No SMS service yet", "email": False, "sms": True}, headers=H).json()
    assert j["smsed"] == 0 and j["sms_available"] is False and not sms_box


def test_only_admin_can_send_to_whole_block(sms_box):
    d, b, g, _ = place()
    o = official(g, "9333300023")
    assert o.post("/api/announcements", json={"title": "Block wide", "scope": "block", "email": False}, headers=H).status_code == 403


def test_admin_block_notice_reaches_every_village_of_the_block(sms_box):
    d, b, g, g2 = place(5)
    _, m1 = villager(d, b, g)
    c2, m2 = villager(d, b, g2)
    a = admin()
    assert a.patch("/api/auth/me", json={"gp_id": g}, headers=H).status_code == 200
    assert a.get("/api/announcements?scope=block").json()["sms_recipients"] >= 2
    r = a.post("/api/announcements", json={"title": "Block health camp", "scope": "block", "email": False, "sms": True,
                                            "event_at": time.time() + 86400 * 3}, headers=H)
    assert r.status_code == 201, r.text
    assert "Block" in r.json()["place"]
    sent = {x["to"] for x in sms_box}
    assert {m1, m2} <= sent
    # the banner shows up for a villager of the other panchayat in the block too
    assert any(n["title"] == "Block health camp" for n in c2.get("/api/notices/active").json()["notices"])


def test_sms_numbers_are_cleaned():
    assert sms.clean_numbers(["+91 98765 43210", "9876543210", "12345", "", None, "08765432109"]) == ["9876543210", "8765432109"]


def test_daily_sms_limit_protects_the_sim(sms_box, monkeypatch):
    d, b, g, _ = place(6)
    villager(d, b, g); villager(d, b, g)
    o = official(g, "9333300024")
    monkeypatch.setenv("SMS_DAILY_LIMIT", "1")
    monkeypatch.setattr(main, "_sms_sent_today", lambda con: 0)
    j = o.post("/api/announcements", json={"title": "Limit check", "email": False, "sms": True}, headers=H).json()
    assert j["smsed"] == 1 and j["sms_skipped"] >= 2 and len(sms_box) == 1


def test_smsgate_free_phone_gateway_request(monkeypatch):
    monkeypatch.delenv("SP_SMS_BACKEND", raising=False)
    monkeypatch.setenv("SMSGATE_USERNAME", "user1")
    monkeypatch.setenv("SMSGATE_PASSWORD", "pw1")
    calls = []
    monkeypatch.setattr(sms, "_post", lambda url, payload, headers: (calls.append((url, payload, headers)) or (202, {"state": "Pending"})))
    assert sms.configured() and sms.status()["provider"] == "SMSGate"
    assert sms.send_many(["9876543210", "8765432109"], "Hello") == (2, 0)
    url, payload, headers = calls[0]
    assert url.endswith("/3rdparty/v1/messages") and payload == {"textMessage": {"text": "Hello"}, "phoneNumbers": ["+919876543210", "+918765432109"]}
    assert headers["Authorization"].startswith("Basic ")
