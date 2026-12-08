"""Twilio SMS and Twilio SendGrid email, with Resend / SMTP and the free phone gateway as fallbacks; password codes by SMS."""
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
VARS = ["SENDGRID_API_KEY", "RESEND_API_KEY", "SP_MAIL_FROM", "SP_MAIL_BACKEND", "SP_SMS_BACKEND", "SMSGATE_USERNAME",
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
def test_sendgrid_first_then_resend_when_sendgrid_refuses(monkeypatch):
    monkeypatch.setenv("SENDGRID_API_KEY", "SG.abc")
    monkeypatch.setenv("RESEND_API_KEY", "re_x")
    monkeypatch.setenv("SP_MAIL_FROM", "MeiKural Sabha <no-reply@example.in>")
    assert mailer.provider() == "sendgrid" and mailer.status()["fallbacks"] == ["resend"]
    calls = []

    def fake(req, timeout=0):
        calls.append((req.full_url, json.loads(req.data)))
        if "sendgrid" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 403, "x", {}, io.BytesIO(b'{"errors":[{"message":"sender not verified"}]}'))
        return Resp(200)
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    mailer.send("a@example.org", "Hi", "Body")
    assert calls[0][0] == "https://api.sendgrid.com/v3/mail/send"
    assert calls[0][1]["from"] == {"email": "no-reply@example.in", "name": "MeiKural Sabha"}
    assert calls[1][0] == "https://api.resend.com/emails" and mailer.LAST_VIA == "resend" and "not verified" in mailer.FALLBACK_REASON
    calls.clear()
    assert mailer.send_many([{"to": f"p{i}@example.org", "subject": "N", "text": "T"} for i in range(3)]) == (3, 0)
    assert calls[0][0].endswith("/mail/send") and len(calls[0][1]["personalizations"]) == 3   # one request for the group
    assert calls[1][0].endswith("/emails/batch") and len(calls[1][1]) == 3


def test_sendgrid_needs_a_sender_address(monkeypatch):
    monkeypatch.setenv("SENDGRID_API_KEY", "SG.abc")
    assert not mailer.configured() and mailer.status()["warning"] == "sendgrid_needs_sender"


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
