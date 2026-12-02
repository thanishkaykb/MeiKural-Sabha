"""The SP_ADMIN_PASSWORD set in Vercel must always open the admin account, even when the admin row was
created earlier with another password and is locked out after wrong tries."""
import os
import secrets
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("SP_ADMIN_PASSWORD", "AdminPass123")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import db  # noqa: E402
import main  # noqa: E402
from security import hash_password, limiter  # noqa: E402

H = {"X-SP-Request": "1"}


def test_env_password_beats_old_hash_and_lockout(monkeypatch):
    limiter.reset()
    client = TestClient(main.app)
    client.get("/api/health")
    mob = main.admin_mobile()
    con = db.connect()
    try:  # an old admin row with a different password, already locked
        con.execute("UPDATE users SET pw_hash=?, locked_until=?, failed_logins=3, must_change_pw=1 WHERE mobile=?",
                    (hash_password(secrets.token_hex(8)), 9e12, mob))
    finally:
        con.close()
    new_pw = "Vercel" + secrets.token_hex(5)
    monkeypatch.setenv("SP_ADMIN_PASSWORD", f"  {new_pw} ")  # pasted with spaces
    bad = client.post("/api/auth/login", json={"mobile": mob, "password": "nope-" + secrets.token_hex(3), "portal": "official"}, headers=H)
    assert bad.status_code == 423  # wrong password still sees the lock
    r = client.post("/api/auth/login", json={"mobile": "+91 " + mob, "password": new_pw, "portal": "official"}, headers=H)
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert u["role"] == "admin" and not u.get("must_change_pw")
    assert client.get("/api/health").json()["admin_password_set"] is True
