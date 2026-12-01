"""Encryption of every stored medical field (report text, analysis, files, appointments, reminders, phones).

Fernet = AES-128-CBC + HMAC-SHA256, from the `cryptography` package (as in the original ReportMate).

Key management, in order of preference:
  1. HEALTH_ENCRYPTION_KEY       a Fernet key (44 characters). Recommended for every deployment.
     HEALTH_ENCRYPTION_OLD_KEYS  optional, comma-separated previous keys: still readable, so keys can be rotated.
  2. SP_SECRET                   if no dedicated key is set, a key is derived from it with HKDF-SHA256.
                                 Stable as long as SP_SECRET does not change.
  3. Local development only (SQLite, not on Vercel): a key file generated once in the data folder.
  4. Otherwise (e.g. Vercel with no key set): a key generated once and kept in the database settings table
     (hrm_db_key), so the module works straight after deploy. It is weaker than a separate key, because the key
     sits next to the data; setting HEALTH_ENCRYPTION_KEY later keeps old records readable (the stored key is
     still accepted for reading).
A check value is stored in the database, so a wrong or changed key is detected at start-up instead of
silently writing records that could never be read back together.
"""
import base64
import json
import os
import secrets
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import db

_lock = threading.Lock()
_state = {"cipher": None, "source": None}
CHECK_PLAINTEXT = b"sabha-pramaan/health-reportmate/key-check/v1"


class KeyError_(RuntimeError):
    """Raised when no usable encryption key is configured."""


def _derive(secret: str) -> bytes:
    raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"sabha-pramaan-health-reportmate",
               info=b"fernet-key/v1").derive(secret.encode())
    return base64.urlsafe_b64encode(raw)


def _local_key() -> bytes:
    p = Path(db.DATA_DIR) / "health_encryption.key"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_bytes(Fernet.generate_key())
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    return p.read_bytes().strip()


def _build():
    primary, source = None, None
    env = os.environ.get("HEALTH_ENCRYPTION_KEY", "").strip()
    if env:
        primary, source = env.encode(), "HEALTH_ENCRYPTION_KEY"
    elif os.environ.get("SP_SECRET", "").strip():
        primary, source = _derive(os.environ["SP_SECRET"].strip()), "derived from SP_SECRET"
    elif not db.IS_PG and not db.ON_VERCEL:
        primary, source = _local_key(), "local key file"
    else:
        try:
            primary, source = _db_key(create=True).encode(), "stored in the database"
        except Exception as e:  # no database reachable: report it per request instead of failing the whole site
            raise KeyError_("Health ReportMate could not reach the database to set up encryption "
                            f"({type(e).__name__}). Please try again in a minute.") from e
    keys = [Fernet(primary)]
    for k in os.environ.get("HEALTH_ENCRYPTION_OLD_KEYS", "").split(","):
        if k.strip():
            keys.append(Fernet(k.strip().encode()))
    if source != "stored in the database":
        try:  # records written before a dedicated key was set stay readable
            old = _db_key(create=False)
            if old and old.encode() != primary:
                keys.append(Fernet(old.encode()))
        except Exception:
            pass
    return MultiFernet(keys), source


def _db_key(create: bool):
    """The fallback key kept in the settings table (generated on first use when create=True)."""
    con = db.connect()
    try:
        if create:
            return db.get_setting(con, "hrm_db_key", lambda: Fernet.generate_key().decode())
        row = con.execute("SELECT value FROM settings WHERE key='hrm_db_key'").fetchone()
        return row["value"] if row else None
    finally:
        con.close()


def cipher() -> MultiFernet:
    if _state["cipher"] is None:
        with _lock:
            if _state["cipher"] is None:
                _state["cipher"], _state["source"] = _build()
    return _state["cipher"]


def key_source() -> str:
    try:
        cipher()
    except KeyError_:
        return "missing"
    return _state["source"]


def reset():
    """For tests: forget the cached key."""
    _state["cipher"] = _state["source"] = None


def encrypt(obj) -> bytes:
    return cipher().encrypt(json.dumps(obj, ensure_ascii=False).encode())


def decrypt(blob):
    if blob is None:
        return None
    return json.loads(cipher().decrypt(bytes(blob)).decode())


def encrypt_bytes(data: bytes) -> bytes:
    return cipher().encrypt(bytes(data))


def decrypt_bytes(blob) -> bytes:
    return cipher().decrypt(bytes(blob))


def new_check_value() -> bytes:
    return cipher().encrypt(CHECK_PLAINTEXT)


def verify_check_value(blob) -> bool:
    try:
        return cipher().decrypt(bytes(blob)) == CHECK_PLAINTEXT
    except InvalidToken:
        return False


def generate_key() -> str:
    return Fernet.generate_key().decode()


def random_token(n=24) -> str:
    return secrets.token_urlsafe(n)
