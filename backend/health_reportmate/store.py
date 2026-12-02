"""Database layer for Health ReportMate.

Isolated hr_* tables inside the existing MeiKural Sabha database (SQLite locally, PostgreSQL in production),
linked to the existing `users` table. Nothing in the existing schema is changed or deleted.

Migrations are numbered and tracked in settings('hrm_schema_version'), independently of the main app's
schema version, so upgrading this module can never trigger the main app's table rebuilds.
"""
import base64
import time
from contextlib import contextmanager

import db

from . import crypto

# INSERTs into these tables need the new row id on PostgreSQL (db.to_pg adds "RETURNING id").
HR_ID_TABLES = {"hr_members", "hr_reports", "hr_report_files", "hr_appointments", "hr_reminders", "hr_audit", "hr_shares", "hr_share_views"}
db.ID_TABLES.update(HR_ID_TABLES)

MIGRATIONS = [
    (1, """
CREATE TABLE IF NOT EXISTS hr_profiles(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  language TEXT NOT NULL DEFAULT 'en',
  offline_mode INTEGER NOT NULL DEFAULT 0,
  ai_consent_at REAL,
  privacy_ack_at REAL,
  enc_phone BLOB,
  pin_hash TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS hr_members(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, relation TEXT NOT NULL DEFAULT 'Family',
  age INTEGER, gender TEXT, is_self INTEGER NOT NULL DEFAULT 0, enc_phone BLOB,
  created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_hr_members_user ON hr_members(user_id);
CREATE TABLE IF NOT EXISTS hr_reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  member_id INTEGER NOT NULL REFERENCES hr_members(id) ON DELETE CASCADE,
  report_date TEXT NOT NULL, kind TEXT NOT NULL, level INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'text',
  enc_title BLOB NOT NULL, enc_text BLOB NOT NULL, enc_result BLOB NOT NULL,
  enc_file BLOB, file_mime TEXT NOT NULL DEFAULT '', file_size INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_hr_reports_user ON hr_reports(user_id, member_id, report_date);
CREATE TABLE IF NOT EXISTS hr_appointments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  member_id INTEGER NOT NULL REFERENCES hr_members(id) ON DELETE CASCADE,
  starts_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'upcoming', enc_data BLOB NOT NULL,
  created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_hr_appts_user ON hr_appointments(user_id, starts_at);
CREATE TABLE IF NOT EXISTS hr_reminders(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  member_id INTEGER NOT NULL REFERENCES hr_members(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, channel TEXT NOT NULL, due_at TEXT NOT NULL, repeat TEXT NOT NULL DEFAULT 'none',
  appointment_id INTEGER REFERENCES hr_appointments(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'pending', last_error TEXT, sent_at TEXT, attempts INTEGER NOT NULL DEFAULT 0,
  enc_data BLOB NOT NULL, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_hr_rem_due ON hr_reminders(status, due_at);
CREATE INDEX IF NOT EXISTS idx_hr_rem_user ON hr_reminders(user_id);
CREATE TABLE IF NOT EXISTS hr_audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  at REAL NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS idx_hr_audit_user ON hr_audit(user_id, at);
CREATE TABLE IF NOT EXISTS hr_shares(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  member_id INTEGER NOT NULL REFERENCES hr_members(id) ON DELETE CASCADE,
  camp_id INTEGER REFERENCES camps(id) ON DELETE SET NULL,
  token_hash TEXT NOT NULL UNIQUE, pin_hash TEXT NOT NULL, enc_scope BLOB NOT NULL,
  expires_at REAL NOT NULL, revoked_at REAL, failed INTEGER NOT NULL DEFAULT 0,
  views INTEGER NOT NULL DEFAULT 0, last_viewed_at REAL, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_hr_shares_user ON hr_shares(user_id);
CREATE TABLE IF NOT EXISTS hr_share_views(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  share_id INTEGER NOT NULL REFERENCES hr_shares(id) ON DELETE CASCADE,
  at REAL NOT NULL, ok INTEGER NOT NULL, ip TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS idx_hr_share_views ON hr_share_views(share_id);
"""),
    (2, """
CREATE TABLE IF NOT EXISTS hr_report_files(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  report_id INTEGER NOT NULL REFERENCES hr_reports(id) ON DELETE CASCADE,
  enc_blob BLOB NOT NULL, mime TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_hr_report_files ON hr_report_files(user_id, report_id);
"""),
]
SCHEMA_VERSION = MIGRATIONS[-1][0]
_LOCK_ID = 727212


def _pg(sql: str) -> str:
    q = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace("INTEGER", "BIGINT")
    return q.replace(" REAL", " DOUBLE PRECISION").replace("BLOB", "BYTEA")


def _version(con) -> int:
    row = con.execute("SELECT value FROM settings WHERE key='hrm_schema_version'").fetchone()
    return int(row["value"]) if row else 0


def _set(con, key, value):
    con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))
    con.execute("UPDATE settings SET value=? WHERE key=?", (value, key))


def migrate(con=None):
    """Apply pending migrations inside a transaction (all or nothing). Safe to call on every start.

    On PostgreSQL the lock is transaction-scoped (pg_advisory_xact_lock), never a session lock: pooled connections
    (Neon/Vercel, PgBouncer in transaction mode) would otherwise keep a session lock held on a pooled backend and
    every later cold start would wait on it forever. The key also differs from the old session-lock key (727202) so
    a lock leaked by an older deployment cannot block this one."""
    own = con is None
    con = con or db.connect()
    try:
        con.execute("BEGIN")
        try:
            if db.IS_PG:
                con.execute("SET LOCAL lock_timeout = '25s'")
                con.execute("SELECT pg_advisory_xact_lock(?)", (_LOCK_ID,))
            have = _version(con)
            for v, sql in MIGRATIONS:
                if v > have:
                    for stmt in [s.strip() for s in (_pg(sql) if db.IS_PG else sql).split(";") if s.strip()]:
                        con.execute(stmt)
                    _set(con, "hrm_schema_version", str(v))
            _check_key(con)
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    finally:
        if own:
            con.close()


def _check_key(con):
    """Store an encrypted check value the first time; afterwards make sure the configured key still matches."""
    try:
        crypto.cipher()
    except crypto.KeyError_:
        return  # reported per request by the router (503 with setup instructions)
    row = con.execute("SELECT value FROM settings WHERE key='hrm_key_check'").fetchone()
    if not row:
        _set(con, "hrm_key_check", base64.b64encode(crypto.new_check_value()).decode())
        return
    if not crypto.verify_check_value(base64.b64decode(row["value"])):
        raise crypto.KeyError_("The health encryption key does not match the one used for the stored health records. "
                               "Restore the previous HEALTH_ENCRYPTION_KEY (or add it to HEALTH_ENCRYPTION_OLD_KEYS).")


_ready = {"ok": False, "error": None}


def ensure_ready():
    """Run once per process; returns an error message (str) when the module cannot work, else None."""
    if _ready["ok"]:
        return None
    try:
        migrate()
        crypto.cipher()
        _ready["ok"], _ready["error"] = True, None
    except crypto.KeyError_ as e:
        _ready["error"] = str(e)
    return _ready["error"]


@contextmanager
def tx(con):
    """BEGIN … COMMIT, ROLLBACK on any error."""
    con.execute("BEGIN")
    try:
        yield con
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def audit(con, user_id, action, detail="", ip=""):
    """Health activity log, visible only to the citizen. Never holds report contents or values."""
    con.execute("INSERT INTO hr_audit(user_id,at,action,detail,ip) VALUES(?,?,?,?,?)",
                (user_id, time.time(), action, str(detail)[:200], ip or ""))


# ------------------------------------------------------------------ profile and members
def profile(con, user) -> dict:
    """The citizen's health profile; created (with their own 'Self' member) on first use."""
    p = con.execute("SELECT * FROM hr_profiles WHERE user_id=?", (user["id"],)).fetchone()
    if p:
        return dict(p)
    now = time.time()
    with tx(con):
        con.execute("INSERT OR IGNORE INTO hr_profiles(user_id,language,offline_mode,created_at,updated_at) VALUES(?,?,?,?,?)",
                    (user["id"], "en", 0, now, now))
        if not con.execute("SELECT 1 FROM hr_members WHERE user_id=? AND is_self=1", (user["id"],)).fetchone():
            g = {"female": "F", "male": "M"}.get(user["gender"])
            con.execute("INSERT INTO hr_members(user_id,name,relation,age,gender,is_self,created_at) VALUES(?,?,?,?,?,1,?)",
                        (user["id"], user["name"], "Self", None, g, now))
    audit(con, user["id"], "health_profile_created")
    return dict(con.execute("SELECT * FROM hr_profiles WHERE user_id=?", (user["id"],)).fetchone())


def member_view(m) -> dict:
    m = dict(m)
    return {"id": m["id"], "name": m["name"], "relation": m["relation"], "age": m["age"], "gender": m["gender"],
            "is_self": bool(m["is_self"]), "created_at": m["created_at"], "report_count": m.get("report_count", 0),
            "has_phone": bool(m.get("enc_phone"))}


def member_of(con, user_id, member_id):
    """Ownership check used by every endpoint that takes a member id."""
    try:
        mid = int(member_id)
    except (TypeError, ValueError):
        return None
    m = con.execute("SELECT * FROM hr_members WHERE id=? AND user_id=?", (mid, user_id)).fetchone()
    return dict(m) if m else None


def self_member(con, user_id):
    m = con.execute("SELECT * FROM hr_members WHERE user_id=? AND is_self=1", (user_id,)).fetchone()
    return dict(m) if m else None


def report_of(con, user_id, report_id):
    try:
        rid = int(report_id)
    except (TypeError, ValueError):
        return None
    r = con.execute("SELECT * FROM hr_reports WHERE id=? AND user_id=?", (rid, user_id)).fetchone()
    return dict(r) if r else None


def member_trends(con, user_id, member_id, date_from="", date_to=""):
    """{lab key: [{date, value, status, low, high, report_id}]} from this member's own reports, oldest first."""
    q = "SELECT id, report_date, enc_result FROM hr_reports WHERE member_id=? AND user_id=?"
    args = [member_id, user_id]
    if date_from:
        q += " AND report_date>=?"; args.append(date_from)
    if date_to:
        q += " AND report_date<=?"; args.append(date_to)
    series = {}
    for row in con.execute(q + " ORDER BY report_date, id", tuple(args)).fetchall():
        res = crypto.decrypt(row["enc_result"])
        for lab in res.get("labs", []):
            series.setdefault(lab["key"], []).append({"date": row["report_date"], "value": lab["value"], "status": lab["status"],
                                                      "low": lab["low"], "high": lab["high"], "report_id": row["id"]})
    return series


def delete_all(con, user_id):
    """User-requested deletion of every Health ReportMate record (the MeiKural Sabha account itself stays)."""
    with tx(con):
        for t in ("hr_share_views WHERE share_id IN (SELECT id FROM hr_shares WHERE user_id=?)", "hr_shares WHERE user_id=?",
                  "hr_reminders WHERE user_id=?", "hr_appointments WHERE user_id=?", "hr_report_files WHERE user_id=?",
                  "hr_reports WHERE user_id=?",
                  "hr_members WHERE user_id=?", "hr_audit WHERE user_id=?", "hr_profiles WHERE user_id=?"):
            con.execute("DELETE FROM " + t, (user_id,))
