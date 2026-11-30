"""Password hashing, session tokens, meeting codes and rate limiting.

Only the Python standard library is used, so there is nothing extra to install:
- passwords: scrypt (memory-hard KDF) with a random 16-byte salt per user
- sessions: random 256-bit tokens; only their SHA-256 hash is stored in the database
- meeting codes: HMAC-SHA256 of (meeting id, 15-minute window) with a server secret
"""
import base64
import hashlib
import hmac
import os
import secrets
import threading
import time
from collections import defaultdict, deque

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1
CODE_WINDOW_SECONDS = 15 * 60


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(
        SCRYPT_N, SCRYPT_R, SCRYPT_P,
        base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_b64, dk_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
        dk = hashlib.scrypt(password.encode(), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


# A fixed dummy hash so that logins for unknown numbers take as long as real ones
DUMMY_HASH = hash_password(secrets.token_hex(8))


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_problem(pw: str):
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if len(pw) > 128:
        return "Password is too long."
    if not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
        return "Password must contain at least one letter and one number."
    return None


def meeting_code(secret: bytes, meeting_id: int, window: int) -> str:
    mac = hmac.new(secret, f"{meeting_id}:{window}".encode(), hashlib.sha256).digest()
    return str(100000 + int.from_bytes(mac[:8], "big") % 900000)


def current_window(now: float = None) -> int:
    return int((now or time.time()) // CODE_WINDOW_SECONDS)


class RateLimiter:
    """Sliding-window limiter kept in memory (per process)."""

    def __init__(self):
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, per_seconds: int) -> bool:
        now = time.time()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - per_seconds:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()
