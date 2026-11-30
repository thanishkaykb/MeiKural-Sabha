"""Regression test: Vercel + Neon give the app pooled connections (PgBouncer, transaction mode).
A session-level pg_advisory_lock taken there stays held on a pooled backend after the request ends, and every
later cold start waits on it forever, so the District/Block/Village dropdowns time out and show "Retry".
Startup code must only use transaction-scoped locks (pg_advisory_xact_lock)."""
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"


def test_no_session_advisory_locks():
    for f in BACKEND.rglob("*.py"):
        src = f.read_text(encoding="utf-8")
        assert "pg_advisory_lock(" not in src, f"{f}: use pg_advisory_xact_lock inside BEGIN/COMMIT"
        assert "pg_advisory_unlock(" not in src, f"{f}: use pg_advisory_xact_lock inside BEGIN/COMMIT"
