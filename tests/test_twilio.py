"""Twilio SMS and WhatsApp, with the free phone gateway as fallbacks; password codes by SMS."""
import io
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import secrets

import pytest

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ["SP_ADMIN_MOBILE"] = "9000000001"
os.environ["SP_ADMIN_PASSWORD"] = "AdminPass123"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import mailer  # noqa: E402
import main  # noqa: E402
import sms  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}
NEW_PW = "Pw" + secrets.token_hex(5) + "9"  # made up per run, so no fixed password sits in the code
VARS = ["SP_SMTP_USER", "SMTP_USER", "RESEND_API_KEY", "SP_MAIL_FROM", "SP_MAIL_BACKEND", "SP_SMS_BACKEND", "SMSGATE_USERNAME",
        "SMSGATE_PASSWORD", "TEXTBEE_API_KEY", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER",
        "TWILIO_MESSAGING_SERVICE_SID", "SP_SMTP_HOST", "SMTP_HOST"]


@pytest.fixture(scope="module", autouse=True)
def app_client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    limiter.reset()
    for k in VARS:
        monkeypatch.delenv(k, raising=False)


class Resp:
    def __init__(self, status=201, body=b"{}"):
        self.status, self._b = status, body

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def twilio_env(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15550001111")


# ------------------------------------------------------------------ email
# ------------------------------------------------------------------ SMS
def test_twilio_request_and_fallback_to_phone_gateway(monkeypatch):
    twilio_env(monkeypatch)
    monkeypatch.setenv("SMSGATE_USERNAME", "u")
    monkeypatch.setenv("SMSGATE_PASSWORD", "p")
    assert sms.status()["provider"] == "Twilio" and sms.status()["fallbacks"] == ["SMSGate"]
    seen = []

    def fake(req, timeout=0):
        body = urllib.parse.parse_qs(req.data.decode())
        seen.append((req.full_url, body))
        if body["To"] == ["+918765432109"]:
            raise urllib.error.HTTPError(req.full_url, 400, "x", {}, io.BytesIO(b'{"code":21408,"message":"Permission to send an SMS has not been enabled"}'))
        return Resp(201)
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    gate = []
    monkeypatch.setattr(sms, "_post", lambda url, payload, headers: (gate.append(payload) or (202, {})))
    assert sms.send_many(["9876543210", "8765432109"], "Hello") == (2, 0)
    url, body = next(x for x in seen if x[1]["To"] == ["+919876543210"])
    assert url == "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json"
    assert body["From"] == ["+15550001111"] and body["Body"] == ["Hello"]
    assert gate == [{"textMessage": {"text": "Hello"}, "phoneNumbers": ["+918765432109"]}]
    assert "21408" in sms.FALLBACK_REASON


def test_twilio_messaging_service(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC1")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "t")
    monkeypatch.setenv("TWILIO_MESSAGING_SERVICE_SID", "MG9")
    sent = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: (sent.append(urllib.parse.parse_qs(req.data.decode())) or Resp()))
    assert sms.send_one("9876543210", "x") and sent[0]["MessagingServiceSid"] == ["MG9"] and "From" not in sent[0]


# ------------------------------------------------------------------ password reset by SMS code
def _register(c, mobile):
    d = c.get("/api/pai/districts").json()["districts"][1]
    b = c.get("/api/pai/blocks", params={"district_id": d["id"]}).json()["blocks"][0]
    g = c.get("/api/pai/gps", params={"block_id": b["id"]}).json()["gps"][0]["id"]
    r = c.post("/api/auth/register", headers=H, json={"name": "Selvi Raman", "mobile": mobile, "gender": "female", "ward": "1", "gp_id": g,
                                                       "district_id": d["id"], "block_id": b["id"], "password": "Villager123x"})
    assert r.status_code == 201, r.text


def _code():
    return sms.OUTBOX[-1]["text"][:6]


def test_reset_password_with_sms_code(monkeypatch):
    c = TestClient(main.app)
    assert c.post("/api/auth/password/forgot-sms", json={"mobile": "9876500001"}, headers=H).status_code == 503   # no SMS set up
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    sms.OUTBOX.clear()
    m = f"96{int(time.time()) % 100000000:08d}"
    _register(c, m)
    sms.OUTBOX.clear()
    r = c.post("/api/auth/password/forgot-sms", json={"mobile": m}, headers=H)
    assert r.status_code == 200 and sms.OUTBOX[-1]["to"] == m
    code = _code()
    assert code.isdigit()
    # an unknown number gets the same answer and no SMS
    n = len(sms.OUTBOX)
    assert c.post("/api/auth/password/forgot-sms", json={"mobile": "9123400000"}, headers=H).json() == r.json()
    assert len(sms.OUTBOX) == n
    wrong = "000000" if code != "000000" else "111111"
    assert c.post("/api/auth/password/reset-otp", json={"mobile": m, "code": wrong, "password": "NewPass1234x"}, headers=H).status_code == 400
    r = c.post("/api/auth/password/reset-otp", json={"mobile": m, "code": code, "password": "NewPass1234x"}, headers=H)
    assert r.status_code == 200, r.text
    assert "reset code" in sms.OUTBOX[-1]["text"]   # no second SMS to the phone that just proved itself
    assert c.post("/api/auth/password/reset-otp", json={"mobile": m, "code": code, "password": "Other1234xx"}, headers=H).status_code == 400  # used once
    assert TestClient(main.app).post("/api/auth/login", json={"mobile": m, "password": "NewPass1234x"}, headers=H).status_code == 200


def test_sms_code_stops_after_five_wrong_tries(monkeypatch):
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    c = TestClient(main.app)
    m = f"95{int(time.time()) % 100000000:08d}"
    _register(c, m)
    c.post("/api/auth/password/forgot-sms", json={"mobile": m}, headers=H)
    code = _code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert c.post("/api/auth/password/reset-otp", json={"mobile": m, "code": wrong, "password": "NewPass1234x"}, headers=H).status_code == 400
    assert c.post("/api/auth/password/reset-otp", json={"mobile": m, "code": code, "password": "NewPass1234x"}, headers=H).status_code == 400


def test_admin_test_sms(monkeypatch):
    a = TestClient(main.app)
    assert a.post("/api/auth/login", json={"mobile": "9000000001", "password": "AdminPass123", "portal": "admin"}, headers=H).status_code == 200
    assert a.post("/api/admin/sms-test", json={"to": "9876543210"}, headers=H).status_code == 400
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    sms.OUTBOX.clear()
    r = a.post("/api/admin/sms-test", json={"to": "9876543210"}, headers=H)
    assert r.status_code == 200 and sms.OUTBOX[-1]["to"] == "9876543210"


# ------------------------------------------------------------------ password reset code by email
def test_reset_password_with_emailed_code(monkeypatch):
    monkeypatch.setenv("SP_MAIL_BACKEND", "memory")
    mailer.OUTBOX.clear()
    c = TestClient(main.app)
    m = f"94{int(time.time()) % 100000000:08d}"
    em = f"code{m}@example.org"
    d = c.get("/api/pai/districts").json()["districts"][1]
    b = c.get("/api/pai/blocks", params={"district_id": d["id"]}).json()["blocks"][0]
    g = c.get("/api/pai/gps", params={"block_id": b["id"]}).json()["gps"][0]["id"]
    assert c.post("/api/auth/register", headers=H, json={"name": "Meena Raj", "mobile": m, "gender": "female", "ward": "1", "gp_id": g,
                  "district_id": d["id"], "block_id": b["id"], "email": em, "password": "Villager123x"}).status_code == 201
    mailer.OUTBOX.clear()
    assert c.post("/api/auth/password/forgot", json={"email": em}, headers=H).status_code == 200
    mail = mailer.OUTBOX[-1]
    code = mail["subject"][:6]
    assert code.isdigit() and code in mail["text"] and "#reset?token=" in mail["text"]   # code and link both work
    r = c.post("/api/auth/password/reset-otp", json={"email": em.upper(), "code": code, "password": NEW_PW}, headers=H)
    assert r.status_code == 200, r.text
    me = TestClient(main.app)
    assert me.post("/api/auth/login", json={"mobile": em, "password": NEW_PW}, headers=H).status_code == 200
    assert me.get("/api/auth/me").json()["user"]["email_verified"] is True   # the code proved the email


# ------------------------------------------------------------------ WhatsApp
def test_whatsapp_uses_approved_template_when_set(monkeypatch):
    twilio_env(monkeypatch)
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "+918000000000")
    assert sms.whatsapp_configured()
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: (seen.append(urllib.parse.parse_qs(req.data.decode())) or Resp()))
    assert sms.whatsapp_send_many(["9876543210"], "Gram Sabha tomorrow") == (1, 0)
    assert seen[-1]["From"] == ["whatsapp:+918000000000"] and seen[-1]["To"] == ["whatsapp:+919876543210"] and seen[-1]["Body"] == ["Gram Sabha tomorrow"]
    monkeypatch.setenv("TWILIO_WHATSAPP_CONTENT_SID", "HX123")
    sms.whatsapp_send_many(["9876543210"], "Hello")
    assert seen[-1]["ContentSid"] == ["HX123"] and json.loads(seen[-1]["ContentVariables"][0]) == {"1": "Hello"} and "Body" not in seen[-1]


def test_health_reminder_whatsapp_uses_template(monkeypatch):
    from health_reportmate.services import notify
    monkeypatch.setenv("TWILIO_WHATSAPP_CONTENT_SID", "HX9")
    p = notify.SANDBOX_NUMBER
    data = sms.whatsapp_payload("whatsapp:" + p, "+919876543210", "Take your tablet")
    assert data["ContentSid"] == "HX9" and data["To"] == "whatsapp:+919876543210"
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15550001111")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC1")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "t")
    assert notify.channels()["sms"] is True   # the site's SMS number also works for health SMS


def _admin():
    a = TestClient(main.app)
    assert a.post("/api/auth/login", json={"mobile": "9000000001", "password": "AdminPass123", "portal": "admin"}, headers=H).status_code == 200
    return a


def _official(gp, om):
    r = _admin().post("/api/admin/officials", json={"name": "Remind Officer", "mobile": om, "gp_id": gp, "designation": "Special Officer",
                                                    "password": "TempPass123x"}, headers=H)
    assert r.status_code in (200, 201), r.text
    o = TestClient(main.app)
    o.post("/api/auth/login", json={"mobile": om, "password": "TempPass123x", "portal": "official"}, headers=H)
    o.post("/api/auth/password", json={"current": "TempPass123x", "new": "Officer123xy"}, headers=H)
    return o


def test_gram_sabha_reminder_cron_sends_email_sms_and_whatsapp(monkeypatch):
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    sms.OUTBOX.clear(); sms.WA_OUTBOX.clear()
    c = TestClient(main.app)
    m = f"93{int(time.time()) % 100000000:08d}"
    _register(c, m)
    gp = c.get("/api/auth/me").json()["user"]["gp"]["id"]
    o = _official(gp, f"92{int(time.time()) % 100000000:08d}")
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Republic Day", "venue": "School hall", "quorum": 50,
                                         "starts_at": time.time() + 20 * 3600}, headers=H).json()["id"]
    assert TestClient(main.app).get("/api/cron/daily").status_code == 401
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    cron = lambda: TestClient(main.app).get("/api/cron/daily", headers={"Authorization": "Bearer s3cret"})
    j = cron().json()
    assert j["meetings_reminded"] >= 1
    assert any(x["to"] == m and "Gram Sabha" in x["text"] for x in sms.OUTBOX)
    assert any(x["to"] == m and "School hall" in x["text"] for x in sms.WA_OUTBOX)
    n = len(sms.WA_OUTBOX)
    cron()
    assert len(sms.WA_OUTBOX) == n   # once per meeting
    notices = c.get("/api/announcements").json()["announcements"]
    assert any(x["meeting_id"] == mid and x["whatsapped"] >= 1 for x in notices)


def test_notify_villagers_on_whatsapp(monkeypatch):
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    c = TestClient(main.app)
    m = f"91{int(time.time()) % 100000000:08d}"
    _register(c, m)
    o = _official(c.get("/api/auth/me").json()["user"]["gp"]["id"], f"90{int(time.time()) % 100000000:08d}")
    sms.WA_OUTBOX.clear()
    j = o.post("/api/announcements", json={"title": "Water off Monday", "email": False, "sms": False, "whatsapp": True}, headers=H).json()
    assert j["whatsapp_available"] and j["whatsapped"] == len(sms.WA_OUTBOX) >= 1 and any(x["to"] == m for x in sms.WA_OUTBOX)


# ------------------------------------------------------------------ set-up check and delivery-aware test SMS
def test_messaging_check_lists_names_only(monkeypatch):
    twilio_env(monkeypatch)
    j = _admin().get("/api/admin/messaging-check").json()
    by = {v["name"]: v["ok"] for v in j["vars"]}
    assert by["TWILIO_ACCOUNT_SID"] and by["TWILIO_AUTH_TOKEN"] and by["TWILIO_FROM_NUMBER"] and not by["RESEND_API_KEY"]
    assert "AC123" not in json.dumps(j) and "tok" not in json.dumps(j).replace("TOKEN", "")


def test_admin_test_sms_shows_twilio_delivery_failure(monkeypatch):
    twilio_env(monkeypatch)
    monkeypatch.setattr("time.sleep", lambda s: None)

    def fake(req, timeout=0):
        if req.get_method() == "POST":
            return Resp(201, b'{"sid": "SM1"}')
        return Resp(200, b'{"status": "undelivered", "error_code": 30034, "error_message": "Unregistered sender"}')
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    r = _admin().post("/api/admin/sms-test", json={"to": "9876543210"}, headers=H)
    assert r.status_code == 502 and "30034" in r.json()["detail"] and "DLT" in r.json()["detail"]


def test_gmail_sender_with_resend_is_flagged_and_gmail_smtp_goes_first(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_x")
    monkeypatch.setenv("SP_MAIL_FROM", "someone@gmail.com")
    assert mailer.status()["warning"] == "public_sender"
    monkeypatch.setenv("SP_SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SP_SMTP_USER", "someone@gmail.com")
    assert mailer._backends() == ["smtp", "resend"]
    monkeypatch.setenv("SP_MAIL_FROM", "MeiKural Sabha <no-reply@meikural.in>")
    assert mailer._backends() == ["resend", "smtp"] and mailer.status()["warning"] == ""


def test_notice_reaches_citizens_and_officials_officials_first_under_cap(monkeypatch):
    monkeypatch.setenv("SP_SMS_BACKEND", "memory")
    monkeypatch.setenv("SP_MAIL_BACKEND", "memory")
    c = TestClient(main.app)
    m = f"89{int(time.time()) % 100000000:08d}"
    _register(c, m)
    gp = c.get("/api/auth/me").json()["user"]["gp"]["id"]
    om = f"88{int(time.time()) % 100000000:08d}"
    o = _official(gp, om)
    sms.OUTBOX.clear(); sms.WA_OUTBOX.clear()
    info = o.get("/api/announcements").json()
    assert info["officials"] >= 1
    j = o.post("/api/announcements", json={"title": "Ward meeting moved", "email": True, "sms": True, "whatsapp": True}, headers=H).json()
    to = [x["to"] for x in sms.OUTBOX]
    assert m in to and om in to and len(to) == len(set(to))               # citizen and official, each once
    assert {m, om} <= {x["to"] for x in sms.WA_OUTBOX}
    assert j["officials"] >= 1 and j["sms_recipients"] == len(to)
    # with room for only one SMS today, the official still gets it
    monkeypatch.setenv("SMS_DAILY_LIMIT", "1")
    monkeypatch.setattr(main, "_sms_sent_today", lambda con: 0)
    sms.OUTBOX.clear()
    j = o.post("/api/announcements", json={"title": "Second notice", "email": False, "sms": True}, headers=H).json()
    assert len(sms.OUTBOX) == 1 and j["sms_skipped"] >= 1
    first = sms.OUTBOX[0]["to"]
    role = main.db.connect().execute("SELECT role FROM users WHERE mobile=?", (first,)).fetchone()["role"]
    assert role != "citizen"
