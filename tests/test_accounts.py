"""Accounts: email verification, forgot/reset password, change password, sessions, Panchayat switching,
and account deletion."""
import os
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path

import pytest

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("SP_ADMIN_PASSWORD", "AdminPass123")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import mailer  # noqa: E402
import main  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}


def _test_pw(tag: str) -> str:
    """Throwaway password made at run time, so no credential-looking literal sits in the repository."""
    return secrets.token_urlsafe(9) + tag + "9"


PW, OLD_PW, NEW_PW, NEW_PW2 = _test_pw("a"), _test_pw("b"), _test_pw("c"), _test_pw("d")
_n = [0]


@pytest.fixture(autouse=True)
def mail(monkeypatch):
    limiter.reset()
    monkeypatch.setenv("SP_MAIL_BACKEND", "memory")
    mailer.OUTBOX.clear()
    yield mailer.OUTBOX


def mobile():
    _n[0] += 1
    return f"98{int(time.time()) % 100000:05d}{_n[0]:03d}"[:10]


def a_gp(c):
    d = c.get("/api/pai/districts").json()["districts"][1]
    b = c.get(f"/api/pai/blocks?district_id={d['id']}").json()["blocks"][0]
    g = c.get(f"/api/pai/gps?block_id={b['id']}").json()["gps"]
    return d["id"], b["id"], g[0]["id"], g[1]["id"]


def token_from(msg):
    return re.search(r"token=([A-Za-z0-9_\-]+)", msg["text"]).group(1)


def register(c, email, pw=None):
    pw = pw or PW
    d, b, g, _ = a_gp(c)
    m = mobile()
    r = c.post("/api/auth/register", headers=H, json={"name": "Asha K", "mobile": m, "gender": "female", "ward": "3",
                                                       "gp_id": g, "district_id": d, "block_id": b, "email": email, "password": pw})
    assert r.status_code == 201, r.text
    # YKB, 8 Dec 2026: no link at sign-up; the citizen presses "Verify my email" in Account (same request as here)
    c.post("/api/auth/email/resend", headers=H)
    return m, r.json()


def test_register_sends_verification_and_gates_services(mail, monkeypatch):
    monkeypatch.setattr(main, "REQUIRE_EMAIL_CONFIRMATION", True)  # old strict mode (SP_REQUIRE_EMAIL_CONFIRMATION=1), off by default
    c = TestClient(main.app)
    _, body = register(c, "asha1@example.org")
    assert body["email_status"] == "not_sent"
    assert c.get("/api/auth/me").json()["user"]["needs_email_verification"]
    assert len(mail) == 1 and mail[0]["to"] == "asha1@example.org" and "asha1@example.org" in mail[0]["text"]
    assert c.get("/api/grievances").status_code == 403          # protected service blocked
    assert c.get("/api/auth/me").status_code == 200             # account pages still work
    assert c.post("/api/auth/email/resend", headers=H).status_code == 200 and len(mail) == 2
    old_tok, tok = token_from(mail[0]), token_from(mail[1])
    assert c.post("/api/auth/email/verify", headers=H, json={"token": old_tok}).status_code == 400  # superseded
    assert c.post("/api/auth/email/verify", headers=H, json={"token": tok}).status_code == 200
    assert c.post("/api/auth/email/verify", headers=H, json={"token": tok}).status_code == 400      # single use
    assert c.get("/api/auth/me").json()["user"]["email_verified"] is True
    assert c.get("/api/grievances").status_code == 200


def test_email_confirmation_is_optional_by_default(mail):
    assert main.REQUIRE_EMAIL_CONFIRMATION is False or os.environ.get("SP_REQUIRE_EMAIL_CONFIRMATION") == "1"  # YKB, 8 Dec 2026
    c = TestClient(main.app)
    mail.clear()
    d, b, g, _ = a_gp(c)
    r = c.post("/api/auth/register", headers=H, json={"name": "Asha K", "mobile": mobile(), "gender": "female", "ward": "3",
                                                       "gp_id": g, "district_id": d, "block_id": b, "email": "nogate@example.org", "password": PW})
    body = r.json()
    assert body["email_status"] == "not_sent" and not body["user"]["needs_email_verification"] and not mail  # no email at sign-up
    assert c.get("/api/grievances").status_code == 200          # services open straight away
    assert c.get("/api/auth/me").json()["user"]["email_verified"] is False


def test_duplicate_email_rejected():
    c = TestClient(main.app)
    register(c, "dup@example.org")
    d, b, g, _ = a_gp(c)
    r = TestClient(main.app).post("/api/auth/register", headers=H, json={"name": "Babu", "mobile": mobile(), "gender": "male",
                                  "gp_id": g, "email": "DUP@example.org", "password": PW})
    assert r.status_code == 409, r.text


def test_forgot_and_reset_password(mail):
    c = TestClient(main.app)
    m, _ = register(c, "reset@example.org", OLD_PW)
    mail.clear()
    other = TestClient(main.app)
    assert other.post("/api/auth/login", headers=H, json={"mobile": m, "password": OLD_PW}).status_code == 200
    anon = TestClient(main.app)
    r1 = anon.post("/api/auth/password/forgot", headers=H, json={"email": "nobody@example.org"})
    r2 = anon.post("/api/auth/password/forgot", headers=H, json={"email": "reset@example.org"})
    assert r1.json() == r2.json() and r1.status_code == r2.status_code == 200   # no account enumeration
    assert len(mail) == 1 and mail[0]["to"] == "reset@example.org"
    tok = token_from(mail[0])
    assert anon.post("/api/auth/password/reset", headers=H, json={"token": tok, "password": "short"}).status_code == 422
    assert anon.post("/api/auth/password/reset", headers=H, json={"token": tok, "password": NEW_PW}).status_code == 200
    assert anon.post("/api/auth/password/reset", headers=H, json={"token": tok, "password": NEW_PW2}).status_code == 400
    assert other.get("/api/auth/me").status_code == 401        # existing sessions ended
    assert anon.post("/api/auth/login", headers=H, json={"mobile": m, "password": OLD_PW}).status_code == 401
    assert anon.post("/api/auth/login", headers=H, json={"mobile": "reset@example.org", "password": NEW_PW}).status_code == 200


def test_expired_reset_token_rejected(mail):
    c = TestClient(main.app)
    register(c, "exp@example.org")
    mail.clear()
    c.post("/api/auth/password/forgot", headers=H, json={"email": "exp@example.org"})
    tok = token_from(mail[0])
    con = main.db.connect()
    con.execute("UPDATE auth_tokens SET expires_at=? WHERE token_hash=?", (time.time() - 1, main.token_digest(tok)))
    con.close()
    assert c.post("/api/auth/password/reset", headers=H, json={"token": tok, "password": NEW_PW}).status_code == 400


def test_change_password_sends_notice_and_revokes_others(mail):
    c = TestClient(main.app)
    m, _ = register(c, "chg@example.org", OLD_PW)
    c.post("/api/auth/email/verify", headers=H, json={"token": token_from(mail[0])})
    other = TestClient(main.app)
    other.post("/api/auth/login", headers=H, json={"mobile": m, "password": OLD_PW})
    assert len(c.get("/api/auth/sessions").json()["sessions"]) == 2
    mail.clear()
    assert c.post("/api/auth/password", headers=H, json={"current": "wrong1234", "new": NEW_PW}).status_code == 401
    assert c.post("/api/auth/password", headers=H, json={"current": OLD_PW, "new": NEW_PW}).status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    assert c.get("/api/auth/me").status_code == 200
    assert mail and "changed" in mail[0]["subject"]


def test_revoke_other_sessions(mail):
    c = TestClient(main.app)
    m, _ = register(c, "sess@example.org")
    c.post("/api/auth/email/verify", headers=H, json={"token": token_from(mail[0])})
    other = TestClient(main.app)
    other.post("/api/auth/login", headers=H, json={"mobile": m, "password": PW})
    assert c.post("/api/auth/sessions/revoke-others", headers=H).json()["signed_out"] == 1
    assert other.get("/api/auth/me").status_code == 401 and c.get("/api/auth/me").status_code == 200


def test_change_email_requires_verification(mail):
    c = TestClient(main.app)
    register(c, "first@example.org")
    c.post("/api/auth/email/verify", headers=H, json={"token": token_from(mail[0])})
    mail.clear()
    assert c.post("/api/auth/email/change", headers=H, json={"email": "second@example.org", "password": "bad"}).status_code == 401
    assert c.post("/api/auth/email/change", headers=H, json={"email": "second@example.org", "password": PW}).status_code == 200
    assert c.get("/api/auth/me").json()["user"]["email"] == "first@example.org"     # unchanged until confirmed
    assert mail[0]["to"] == "second@example.org"
    c.post("/api/auth/email/verify", headers=H, json={"token": token_from(mail[0])})
    assert c.get("/api/auth/me").json()["user"]["email"] == "second@example.org"
    assert any(x["to"] == "first@example.org" for x in mail[1:])                   # old address told


def test_change_panchayat_keeps_history(mail):
    c = TestClient(main.app)
    register(c, "move@example.org")
    c.post("/api/auth/email/verify", headers=H, json={"token": token_from(mail[0])})
    _, _, g1, g2 = a_gp(c)
    gr = c.post("/api/grievances", headers=H, data={"category": "Drinking water", "subject": "No water in ward 3",
                                                    "details": "The tap near the school has been dry for a week."})
    assert gr.status_code == 201, gr.text
    r = c.patch("/api/auth/me", headers=H, json={"gp_id": g2, "ward": "5"})
    assert r.status_code == 200 and r.json()["user"]["gp"]["id"] == g2
    hist = c.get("/api/auth/panchayat-history").json()["history"]
    assert [h["gp_id"] for h in hist] == [g2, g1] and hist[1]["to_at"]
    con = main.db.connect()
    assert con.execute("SELECT gp_id FROM grievances WHERE ref=?", (gr.json()["ref"],)).fetchone()["gp_id"] == g1
    con.close()


def test_delete_account_anonymises(mail):
    c = TestClient(main.app)
    m, _ = register(c, "bye@example.org")
    c.post("/api/auth/email/verify", headers=H, json={"token": token_from(mail[0])})
    assert c.post("/api/auth/delete", headers=H, json={"password": PW, "confirm": "nope"}).status_code == 422
    assert c.post("/api/auth/delete", headers=H, json={"password": PW, "confirm": "DELETE"}).status_code == 200
    assert c.get("/api/auth/me").status_code == 401
    assert TestClient(main.app).post("/api/auth/login", headers=H, json={"mobile": m, "password": PW}).status_code == 401
    con = main.db.connect()
    assert not con.execute("SELECT 1 FROM users WHERE email='bye@example.org' OR mobile=?", (m,)).fetchone()
    con.close()


def test_email_not_configured_is_reported(monkeypatch):
    monkeypatch.delenv("SP_MAIL_BACKEND")
    c = TestClient(main.app)
    assert c.get("/api/auth/config").json()["email"] is False
    assert c.post("/api/auth/password/forgot", headers=H, json={"email": "x@example.org"}).status_code == 503
    _, body = register(c, "nomail@example.org")
    assert body["email_status"] == "not_sent" and not body["user"]["needs_email_verification"]
