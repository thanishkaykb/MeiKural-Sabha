"""Storage: PostgreSQL when DATABASE_URL / POSTGRES_URL is set (Vercel, Neon, Supabase...),
otherwise a local SQLite file. The rest of the app writes SQLite-style SQL with ? placeholders;
this module translates it for Postgres."""
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
ON_VERCEL = bool(os.environ.get("VERCEL"))
_PG_PREFIXES = ("postgres://", "postgresql://")
# Names the Vercel / Neon / Supabase integrations use, pooled URLs first (best for serverless).
_DB_ENV_NAMES = ("DATABASE_URL", "POSTGRES_URL", "NEON_DATABASE_URL", "POSTGRES_PRISMA_URL", "SUPABASE_DB_URL",
                 "DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING", "NEON_DATABASE_URL_UNPOOLED")


def find_database_url(env=None):
    """Returns (url, env_var_name). Vercel's Neon integration can add a custom prefix to its variables
    (e.g. STORAGE_DATABASE_URL), so after the usual names any *_DATABASE_URL / *_POSTGRES_URL variable holding a
    postgres:// URL is accepted, and finally PGHOST/PGUSER/PGPASSWORD/PGDATABASE."""
    env = os.environ if env is None else env
    for name in _DB_ENV_NAMES:
        v = (env.get(name) or "").strip()
        if v.startswith(_PG_PREFIXES):
            return v, name
    cands = sorted(k for k, v in env.items() if (v or "").strip().startswith(_PG_PREFIXES)
                   and (k.endswith(("_DATABASE_URL", "_POSTGRES_URL", "_POSTGRES_PRISMA_URL")) or k.endswith("_URL")))
    cands.sort(key=lambda k: ("UNPOOLED" in k or "NON_POOLING" in k, k))  # pooled first
    if cands:
        return env[cands[0]].strip(), cands[0]
    if env.get("PGHOST") and env.get("PGUSER") and env.get("PGPASSWORD"):
        from urllib.parse import quote
        url = (f"postgresql://{quote(env['PGUSER'], safe='')}:{quote(env['PGPASSWORD'], safe='')}@{env['PGHOST']}"
               f"/{quote(env.get('PGDATABASE', 'postgres'), safe='')}?sslmode=require")
        return url, "PGHOST"
    return "", None


DATABASE_URL, DATABASE_URL_SOURCE = find_database_url()
IS_PG = DATABASE_URL.startswith(_PG_PREFIXES)
_default_dir = Path("/tmp/sabha-pramaan") if ON_VERCEL else Path(__file__).resolve().parent.parent / "data"
DATA_DIR = Path(os.environ.get("SP_DATA_DIR", _default_dir))
DB_PATH = DATA_DIR / "sabha_pramaan.db"
UPLOAD_DIR = DATA_DIR / "uploads"  # only used for photos saved by older versions

if IS_PG:
    import psycopg
    IntegrityError = (sqlite3.IntegrityError, psycopg.errors.IntegrityError)
    PG_ERRORS = (psycopg.Error,)
else:
    PG_ERRORS = ()
    IntegrityError = (sqlite3.IntegrityError,)


class Row(dict):
    """A dict that also allows row[0] like sqlite3.Row."""
    def __getitem__(self, k):
        if isinstance(k, int):
            return list(self.values())[k]
        return dict.__getitem__(self, k)


class Result:
    def __init__(self, cur, lastrowid=None, rows=None):
        self._cur, self.lastrowid, self._rows = cur, lastrowid, rows
        self.rowcount = cur.rowcount

    def fetchone(self):
        if self._rows is not None:
            return self._rows.pop(0) if self._rows else None
        return self._cur.fetchone()

    def fetchall(self):
        if self._rows is not None:
            r, self._rows = self._rows, []
            return r
        return self._cur.fetchall()

    def __iter__(self):
        return iter(self.fetchall())


ID_TABLES = {"users", "meetings", "checkins", "photos", "resolutions", "resolution_versions", "grievances",
             "grievance_messages", "camps", "camp_regs", "budget_lines", "scheme_funds", "documents", "works", "shgs",
             "audit", "suggestions", "user_gp_history", "user_notes"}

_cache = {}


def to_pg(sql: str):
    """Returns (postgres_sql, adds_returning)."""
    if sql in _cache:
        return _cache[sql]
    q = sql.replace("%", "%%").replace("?", "%s")
    ignore = q.lstrip().upper().startswith("INSERT OR IGNORE")
    if ignore:
        q = re.sub(r"(?i)INSERT OR IGNORE", "INSERT", q, count=1) + " ON CONFLICT DO NOTHING"
    m = re.match(r"(?is)\s*INSERT\s+INTO\s+(\w+)", q)
    ret = bool(m and m.group(1) in ID_TABLES and "RETURNING" not in q.upper() and not ignore)
    if ret:
        q += " RETURNING id"
    _cache[sql] = (q, ret)
    return _cache[sql]


def _sqlite_row(cursor, values):
    return Row(zip([d[0] for d in cursor.description], values))


def _pg_row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(zip(names, values))


# Speed: opening a PostgreSQL connection to Neon (network + TLS + sign-in) costs 100-400 ms, more than most queries.
# A warm server keeps a few idle connections and hands them to the next request. Only connections that are idle (no open
# transaction) and were used in the last minute are reused; the pooler holds no session state of ours (no session locks or
# SET without LOCAL), so a reused connection behaves exactly like a new one.
import threading as _threading
_POOL: list = []
_POOL_LOCK = _threading.Lock()
POOL_MAX, POOL_IDLE_SECONDS = 4, 60


def _pg_open():
    with _POOL_LOCK:
        while _POOL:
            raw, at = _POOL.pop()
            if time.time() - at < POOL_IDLE_SECONDS and not raw.closed and not raw.broken \
                    and raw.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
                return raw
            try:
                raw.close()
            except Exception:
                pass
    return psycopg.connect(DATABASE_URL, autocommit=True, row_factory=_pg_row_factory, prepare_threshold=None, connect_timeout=10)


def _pg_release(raw):
    try:
        if not raw.closed and not raw.broken and raw.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
            with _POOL_LOCK:
                if len(_POOL) < POOL_MAX:
                    _POOL.append((raw, time.time()))
                    return
        raw.close()
    except Exception:
        try:
            raw.close()
        except Exception:
            pass


import contextvars as _cv
QCOUNT = _cv.ContextVar("qcount", default=None)  # per request: [queries] (for the Server-Timing header)


class Conn:
    def __init__(self):
        if IS_PG:
            self.raw = _pg_open()
        else:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            # autocommit; explicit BEGIN where needed. One connection per request.
            self.raw = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None, check_same_thread=False)
            self.raw.row_factory = _sqlite_row
            self.raw.execute("PRAGMA foreign_keys = ON")
            self.raw.execute("PRAGMA journal_mode = WAL")

    def execute(self, sql, params=()):
        c = QCOUNT.get()
        if c is not None:
            c[0] += 1
        if not IS_PG:
            cur = self.raw.execute(sql, params)
            return Result(cur, cur.lastrowid)
        q, ret = to_pg(sql)
        cur = self.raw.cursor()
        cur.execute(q, params)
        if ret:
            row = cur.fetchone()
            return Result(cur, row["id"] if row else None, [])
        return Result(cur)

    def executescript(self, script):
        if IS_PG:
            self.raw.execute(script)
        else:
            self.raw.executescript(script)

    def close(self):
        if IS_PG:
            raw, self.raw = self.raw, None
            if raw is not None:
                _pg_release(raw)
        else:
            self.raw.close()


def connect() -> Conn:
    return Conn()




SCHEMA_VERSION = 3

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gps(
  id INTEGER PRIMARY KEY AUTOINCREMENT, state TEXT NOT NULL, district_id INTEGER NOT NULL, district TEXT NOT NULL,
  block_id INTEGER NOT NULL, block TEXT NOT NULL, name TEXT NOT NULL,
  pai2 REAL, pai2_themes TEXT, pai1 REAL, pai1_themes TEXT, UNIQUE(block_id, name));
CREATE TABLE IF NOT EXISTS gp_info(
  gp_id INTEGER PRIMARY KEY REFERENCES gps(id) ON DELETE CASCADE,
  head_title TEXT NOT NULL DEFAULT '', head_name TEXT NOT NULL DEFAULT '', head_phone TEXT NOT NULL DEFAULT '',
  secretary_name TEXT NOT NULL DEFAULT '', secretary_phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
  office_address TEXT NOT NULL DEFAULT '', office_hours TEXT NOT NULL DEFAULT '', lgd_code TEXT NOT NULL DEFAULT '',
  population INTEGER, households INTEGER, wards INTEGER, updated_by INTEGER, updated_at REAL);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, mobile TEXT NOT NULL UNIQUE, gender TEXT NOT NULL, ward TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT 'citizen' CHECK(role IN ('citizen','official','admin')),
  designation TEXT NOT NULL DEFAULT '', gp_id INTEGER REFERENCES gps(id),
  pw_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, must_change_pw INTEGER NOT NULL DEFAULT 0,
  failed_logins INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, last_login REAL,
  email TEXT, email_verified_at REAL, google_sub TEXT, pw_login INTEGER NOT NULL DEFAULT 1, deleted_at REAL);
CREATE TABLE IF NOT EXISTS auth_tokens(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  purpose TEXT NOT NULL CHECK(purpose IN ('verify_email','reset_password')), data TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, expires_at REAL NOT NULL, used_at REAL);
CREATE TABLE IF NOT EXISTS user_gp_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  gp_id INTEGER REFERENCES gps(id), ward TEXT NOT NULL DEFAULT '', from_at REAL NOT NULL, to_at REAL);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at REAL NOT NULL, expires_at REAL NOT NULL, ip TEXT, user_agent TEXT);
CREATE TABLE IF NOT EXISTS meetings(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id),
  kind TEXT NOT NULL CHECK(kind IN ('gram','mahila','special')), title TEXT NOT NULL, occasion TEXT NOT NULL DEFAULT '',
  venue TEXT NOT NULL, ward TEXT NOT NULL DEFAULT '', agenda_items TEXT NOT NULL DEFAULT '', agenda_notes TEXT NOT NULL DEFAULT '',
  chairperson TEXT NOT NULL DEFAULT '', departments TEXT NOT NULL DEFAULT '',
  starts_at REAL NOT NULL, ends_at REAL NOT NULL, quorum INTEGER NOT NULL DEFAULT 0,
  venue_lat REAL, venue_lng REAL, created_by INTEGER REFERENCES users(id), created_at REAL NOT NULL,
  mom_text TEXT NOT NULL DEFAULT '', mom_file BLOB, mom_name TEXT NOT NULL DEFAULT '', mom_mime TEXT NOT NULL DEFAULT '',
  mom_by INTEGER REFERENCES users(id), mom_at REAL);
CREATE TABLE IF NOT EXISTS checkins(
  id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  name TEXT NOT NULL, name_key TEXT NOT NULL, aadhaar_last4 TEXT NOT NULL, mobile TEXT NOT NULL,
  phone_owner TEXT NOT NULL CHECK(phone_owner IN ('own','family','borrowed','desk')),
  gender TEXT NOT NULL, user_id INTEGER REFERENCES users(id), recorded_by INTEGER REFERENCES users(id),
  created_at REAL NOT NULL, ip TEXT NOT NULL DEFAULT '',
  verify_status TEXT NOT NULL DEFAULT 'pending', verify_note TEXT NOT NULL DEFAULT '', verified_by INTEGER, verified_at REAL,
  id_kind TEXT NOT NULL DEFAULT 'voter', ward TEXT NOT NULL DEFAULT '', roll_match INTEGER,
  UNIQUE(meeting_id, name_key, aadhaar_last4));
CREATE TABLE IF NOT EXISTS voter_rolls(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id) ON DELETE CASCADE, ward TEXT NOT NULL,
  epic_last4 TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', name_key TEXT NOT NULL DEFAULT '',
  uploaded_by INTEGER REFERENCES users(id), uploaded_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS photos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  sha256 TEXT NOT NULL, dhash TEXT NOT NULL, width INTEGER, height INTEGER, brightness REAL, sharpness REAL,
  taken_at REAL, lat REAL, lng REAL, distance_m REAL, person_count INTEGER NOT NULL, model TEXT NOT NULL DEFAULT '',
  boxes TEXT NOT NULL DEFAULT '[]', flags TEXT NOT NULL DEFAULT '', data BLOB,
  uploaded_by INTEGER REFERENCES users(id), uploaded_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS attendance_sheets(
  id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  name TEXT NOT NULL DEFAULT '', mime TEXT NOT NULL DEFAULT '', data BLOB, note TEXT NOT NULL DEFAULT '',
  uploaded_by INTEGER REFERENCES users(id), uploaded_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS resolutions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  number TEXT NOT NULL, subject TEXT NOT NULL, text TEXT NOT NULL, moved_by TEXT NOT NULL DEFAULT '',
  seconded_by TEXT NOT NULL DEFAULT '', decision TEXT NOT NULL, votes_for INTEGER, votes_against INTEGER, votes_abstain INTEGER,
  impl_status TEXT NOT NULL DEFAULT 'Not started', version INTEGER NOT NULL DEFAULT 1, hash TEXT NOT NULL,
  doc BLOB, doc_name TEXT NOT NULL DEFAULT '', doc_mime TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS resolution_versions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, resolution_id INTEGER NOT NULL REFERENCES resolutions(id) ON DELETE CASCADE,
  version INTEGER NOT NULL, snapshot TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL, changed_by INTEGER REFERENCES users(id), changed_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS budget_lines(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), year TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('receipt','expenditure')), head TEXT NOT NULL, amount REAL NOT NULL,
  notes TEXT NOT NULL DEFAULT '', updated_by INTEGER REFERENCES users(id), updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS scheme_funds(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), year TEXT NOT NULL, scheme TEXT NOT NULL,
  opening REAL NOT NULL DEFAULT 0, received REAL NOT NULL DEFAULT 0, spent REAL NOT NULL DEFAULT 0,
  updated_by INTEGER REFERENCES users(id), updated_at REAL, UNIQUE(gp_id, year, scheme));
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), category TEXT NOT NULL,
  title TEXT NOT NULL, year TEXT NOT NULL DEFAULT '', data BLOB NOT NULL, name TEXT NOT NULL, mime TEXT NOT NULL,
  sha256 TEXT NOT NULL, uploaded_by INTEGER REFERENCES users(id), uploaded_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS works(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), name TEXT NOT NULL,
  scheme TEXT NOT NULL DEFAULT '', ward TEXT NOT NULL DEFAULT '', agency TEXT NOT NULL DEFAULT '',
  sanctioned REAL NOT NULL DEFAULT 0, spent REAL NOT NULL DEFAULT 0, progress INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'Not started', start_date TEXT NOT NULL DEFAULT '', end_date TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id), updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS work_feedback(
  work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT NOT NULL DEFAULT '', at REAL NOT NULL,
  PRIMARY KEY(work_id, user_id));
CREATE TABLE IF NOT EXISTS grievances(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), ref TEXT NOT NULL UNIQUE,
  user_id INTEGER NOT NULL REFERENCES users(id), category TEXT NOT NULL, subject TEXT NOT NULL, details TEXT NOT NULL,
  private INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'Submitted', progress INTEGER NOT NULL DEFAULT 0,
  assigned_to TEXT NOT NULL DEFAULT '', funding_amount REAL, funding_source TEXT NOT NULL DEFAULT '', funding_date TEXT NOT NULL DEFAULT '',
  expected_date TEXT NOT NULL DEFAULT '', lat REAL, lng REAL, photo BLOB, photo_mime TEXT NOT NULL DEFAULT '',
  rating INTEGER, feedback TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL, resolved_at REAL,
  category_other TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS grievance_messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, grievance_id INTEGER NOT NULL REFERENCES grievances(id) ON DELETE CASCADE,
  author_id INTEGER REFERENCES users(id), author_role TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
  meta TEXT NOT NULL DEFAULT '{}', internal INTEGER NOT NULL DEFAULT 0, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS camps(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), title TEXT NOT NULL,
  camp_type TEXT NOT NULL, organiser TEXT NOT NULL, venue TEXT NOT NULL, starts_at REAL NOT NULL, ends_at REAL NOT NULL,
  capacity INTEGER NOT NULL, services TEXT NOT NULL DEFAULT '', contact_phone TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '', cancelled INTEGER NOT NULL DEFAULT 0, created_by INTEGER REFERENCES users(id), created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS camp_regs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, camp_id INTEGER NOT NULL REFERENCES camps(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL, name_key TEXT NOT NULL, age INTEGER NOT NULL,
  gender TEXT NOT NULL, relation TEXT NOT NULL, token TEXT NOT NULL, attended INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL,
  UNIQUE(camp_id, user_id, name_key));
CREATE TABLE IF NOT EXISTS shgs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), name TEXT NOT NULL,
  activity TEXT NOT NULL DEFAULT '', members INTEGER NOT NULL DEFAULT 0, leader TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '', formed_year INTEGER, bank_linked INTEGER NOT NULL DEFAULT 0, products TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id), updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS women_activities(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), title TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT '', held_on TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '',
  participants INTEGER NOT NULL DEFAULT 0, created_by INTEGER REFERENCES users(id), created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS women_schemes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '', eligibility TEXT NOT NULL DEFAULT '',
  benefit TEXT NOT NULL DEFAULT '', how_to_apply TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id), created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS announcements(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER NOT NULL REFERENCES gps(id), title TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '', meeting_id INTEGER, emailed INTEGER NOT NULL DEFAULT 0,
  created_by INTEGER REFERENCES users(id), created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS user_notes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, kind TEXT NOT NULL,
  title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', ref TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, read_at REAL);
CREATE INDEX IF NOT EXISTS user_notes_user ON user_notes(user_id, read_at);
CREATE TABLE IF NOT EXISTS alert_reads(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, k TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(user_id, k));
CREATE TABLE IF NOT EXISTS suggestions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id), text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS suggestion_votes(
  suggestion_id INTEGER NOT NULL REFERENCES suggestions(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY(suggestion_id, user_id));
CREATE TABLE IF NOT EXISTS schemes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, gp_id INTEGER REFERENCES gps(id) ON DELETE CASCADE, slug TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL, category TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'Central', department TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '', benefits TEXT NOT NULL DEFAULT '', eligibility TEXT NOT NULL DEFAULT '',
  documents TEXT NOT NULL DEFAULT '', how_to_apply TEXT NOT NULL DEFAULT '', apply_url TEXT NOT NULL DEFAULT '',
  source_url TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER REFERENCES users(id), updated_by INTEGER REFERENCES users(id), created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS scheme_applications(
  id INTEGER PRIMARY KEY AUTOINCREMENT, scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, gp_id INTEGER REFERENCES gps(id),
  note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'Submitted', reply TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, updated_by INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS text_tr(
  lang TEXT NOT NULL, src_hash TEXT NOT NULL, text TEXT NOT NULL, PRIMARY KEY(lang, src_hash));
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, user_id INTEGER, gp_id INTEGER, action TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS idx_gps_block ON gps(block_id);
CREATE INDEX IF NOT EXISTS idx_gps_district ON gps(district_id);
CREATE INDEX IF NOT EXISTS idx_meet_gp ON meetings(gp_id);
CREATE INDEX IF NOT EXISTS idx_checkins_meeting ON checkins(meeting_id);
CREATE INDEX IF NOT EXISTS idx_griev_gp ON grievances(gp_id);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google ON users(google_sub) WHERE google_sub IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_tokens_user ON auth_tokens(user_id);
CREATE INDEX IF NOT EXISTS idx_gp_hist_user ON user_gp_history(user_id);
CREATE INDEX IF NOT EXISTS idx_roll_gp ON voter_rolls(gp_id, epic_last4);
CREATE INDEX IF NOT EXISTS idx_sheets_meeting ON attendance_sheets(meeting_id);
"""

# Tables of earlier versions that held sample records; removed when upgrading to version 3.
OLD_TABLES = ["suggestion_votes", "suggestions", "work_feedback", "camp_regs", "camps", "grievance_updates",
              "grievance_messages", "grievances", "resolution_versions", "resolutions", "photos", "checkins", "meetings",
              "budget", "budget_lines", "scheme_funds", "works", "shgs", "reps", "committees", "documents"]

# Tamil Nadu Grama Sabha quorum by Village Panchayat population (G.O. Ms. No. 130, RD&PR, 25.09.2006)
QUORUM_TABLE = [(500, 50), (3000, 100), (10000, 200), (None, 300)]


def quorum_for(population) -> int:
    try:
        p = int(population)
    except (TypeError, ValueError):
        return 0
    for limit, q in QUORUM_TABLE:
        if limit is None or p <= limit:
            return q
    return 300


def pg_schema() -> str:
    q = SCHEMA.replace("PRAGMA foreign_keys = ON;", "")
    q = q.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace("INTEGER", "BIGINT")
    return q.replace(" REAL", " DOUBLE PRECISION").replace("BLOB", "BYTEA")


def _version(con) -> int:
    # Check for the table first instead of catching the error: on PostgreSQL a failed query would abort the
    # surrounding init transaction.
    if not _has_table(con, "settings"):
        return 2 if _has_table(con, "meetings") else 0
    row = con.execute("SELECT value FROM settings WHERE key='schema_version'").fetchone()
    return int(row["value"]) if row else (2 if _has_table(con, "meetings") else 0)


def _has_table(con, name) -> bool:
    if IS_PG:
        return bool(con.execute("SELECT 1 FROM information_schema.tables WHERE table_name=?", (name,)).fetchone())
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def _cols(con, table):
    if IS_PG:
        return {r["column_name"] for r in con.execute("SELECT column_name FROM information_schema.columns WHERE table_name=?", (table,))}
    return {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}


def _init_fingerprint():
    """Changes whenever the schema code or a bundled data file changes: then the full set-up runs once, otherwise a
    cold start needs one query instead of dozens (each a network round trip to the database)."""
    import hashlib
    h = hashlib.sha256(Path(__file__).read_bytes())
    for f in sorted(PAI_DIR.glob("pai_*.json.gz")):
        h.update(f"{f.name}:{f.stat().st_size}".encode())
    return h.hexdigest()[:20]


def init_db():
    con = connect()
    fp = _init_fingerprint()
    try:
        try:
            row = con.execute("SELECT value FROM settings WHERE key='init_fp'").fetchone()
            if row and row["value"] == fp:
                return
        except Exception:  # first start: no settings table yet
            if IS_PG:
                con.close()
                con = connect()
        if IS_PG:
            # Transaction-scoped lock, never a session lock: Neon/Vercel hand out pooled connections (PgBouncer in
            # transaction mode), where a session lock stays held on a pooled backend after the request ends and every
            # later cold start waits on it forever (the location dropdowns then time out and show "Retry").
            # The key differs from the old session-lock key so a lock leaked by an older deployment cannot block this one.
            con.execute("BEGIN")
            con.execute("SET LOCAL lock_timeout = '25s'")
            con.execute(f"SELECT pg_advisory_xact_lock({PG_INIT_LOCK})")
        _init_schema(con)
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('init_fp',?)", (fp,))
        con.execute("UPDATE settings SET value=? WHERE key='init_fp'", (fp,))
        if IS_PG:
            con.execute("COMMIT")
    except BaseException:
        if IS_PG:
            try:
                con.execute("ROLLBACK")
            except Exception:
                pass
        raise
    finally:
        con.close()


PG_INIT_LOCK = 727211


def _init_schema(con):
    if _version(con) < SCHEMA_VERSION:
        for t in OLD_TABLES:  # earlier versions only held sample data in these tables
            con.execute(f"DROP TABLE IF EXISTS {t}" + (" CASCADE" if IS_PG else ""))
        if _has_table(con, "settings"):
            con.execute("DELETE FROM settings WHERE key IN ('profile')")
    if _has_table(con, "users"):  # keep accounts; add the new columns
        have = _cols(con, "users")
        for c, typ in [("designation", "TEXT NOT NULL DEFAULT ''"), ("gp_id", "INTEGER"), ("must_change_pw", "INTEGER NOT NULL DEFAULT 0"),
                       ("email", "TEXT"), ("email_verified_at", "REAL"), ("google_sub", "TEXT"),
                       ("pw_login", "INTEGER NOT NULL DEFAULT 1"), ("deleted_at", "REAL")]:
            if c not in have:
                con.execute(f"ALTER TABLE users ADD COLUMN {c} {typ.replace('INTEGER', 'BIGINT').replace('REAL', 'DOUBLE PRECISION') if IS_PG else typ}")
    # Columns added after version 3 (additive, so no data is dropped). Old check-ins took Aadhaar digits (id_kind 'aadhaar');
    # new ones take the last 4 digits of the voter ID (EPIC) plus the ward, in the same last-4 column.
    for table, c, typ in [("checkins", "id_kind", "TEXT NOT NULL DEFAULT 'aadhaar'"), ("checkins", "ward", "TEXT NOT NULL DEFAULT ''"),
                          ("checkins", "roll_match", "INTEGER"), ("grievances", "category_other", "TEXT NOT NULL DEFAULT ''")]:
        if _has_table(con, table) and c not in _cols(con, table):
            con.execute(f"ALTER TABLE {table} ADD COLUMN {c} {typ.replace('INTEGER', 'BIGINT') if IS_PG else typ}")
    if _has_table(con, "audit") and "gp_id" not in _cols(con, "audit"):
        con.execute("ALTER TABLE audit ADD COLUMN gp_id " + ("BIGINT" if IS_PG else "INTEGER"))
    con.executescript(pg_schema() if IS_PG else SCHEMA)
    # Meeting record kept by officials (people / officials who attended), additive.
    for table, c, typ in [("meetings", "attended_count", "INTEGER"), ("meetings", "officials_count", "INTEGER"),
                          ("meetings", "officials_present", "TEXT NOT NULL DEFAULT ''"),
                          # notices: optional event time, so the site shows "Upcoming event" until it has passed
                          ("announcements", "event_at", "REAL"),
                          # notices: SMS count and who it went to (village / block / district and that id)
                          ("announcements", "smsed", "INTEGER NOT NULL DEFAULT 0"),
                          ("announcements", "whatsapped", "INTEGER NOT NULL DEFAULT 0"), ("meetings", "reminded_at", "REAL"),
                          ("announcements", "scope", "TEXT NOT NULL DEFAULT 'village'"), ("announcements", "scope_id", "INTEGER"),
                          # photo headcount: where the location came from, the official's checked count and reason
                          ("photos", "loc_source", "TEXT NOT NULL DEFAULT ''"), ("photos", "loc_accuracy", "REAL"),
                          ("photos", "auto_count", "INTEGER"), ("photos", "manual_count", "INTEGER"),
                          ("photos", "manual_note", "TEXT NOT NULL DEFAULT ''"), ("photos", "manual_by", "INTEGER"),
                          ("photos", "manual_at", "REAL"),
                          # schemes: headline benefit, who it is for, eligibility rules (JSON) for the checker, status, date
                          ("schemes", "benefit", "TEXT NOT NULL DEFAULT ''"), ("schemes", "audience", "TEXT NOT NULL DEFAULT ''"),
                          ("schemes", "rules", "TEXT NOT NULL DEFAULT ''"), ("schemes", "status", "TEXT NOT NULL DEFAULT 'open'"),
                          ("schemes", "updated_on", "TEXT NOT NULL DEFAULT ''")]:
        if c not in _cols(con, table):
            con.execute(f"ALTER TABLE {table} ADD COLUMN {c} {typ.replace('INTEGER', 'BIGINT').replace('REAL', 'DOUBLE PRECISION') if IS_PG else typ}")
    con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
    con.execute("UPDATE settings SET value=? WHERE key='schema_version'", (str(SCHEMA_VERSION),))
    load_pai(con, in_tx=IS_PG)


PAI_DIR = Path(__file__).resolve().parent / "data"
# PAI rounds by reporting year. PAI 3.0 (FY 2025-26) was launched by the Ministry of Panchayati Raj on 4 Dec 2026; its
# data is being entered and validated, and no scores were published as of 6 Dec 2026 (pai.gov.in lists 2023-24 and 2022-23
# only). When a data file with "2025-26" arrives (tools/fetch_pai.py --years 3), it becomes the latest round automatically.
PAI_ROUNDS = {"2022-23": "PAI 1.0", "2023-24": "PAI 2.0", "2025-26": "PAI 3.0"}
PAI3_STATUS = {"name": "PAI 3.0", "year": "2025-26", "launched": "2026-12-04", "published": False,
               "checked_on": "2026-12-06", "portal": "https://pai.gov.in"}


_NUM_PREFIX = re.compile(r"^\s*(?:no\.?\s*)?\d+(?:[a-z](?=[\s.,\-]))?\s*[.,\-]?\s*(?=[A-Za-z])", re.I)
NAME_FIXES = {"Veng0du": "Vengodu"}  # typing slips in the source


def clean_place(name: str) -> str:
    """Village panchayat names as people say them: the source puts serial numbers in front of some
    ("57. Kolathur", "139-Thandalam", "No. 2kariyamanickam"). Numbers that are part of a name stay
    ("Ayakkaranpulam 1", "Nilaiyur 2 Bit")."""
    n = NAME_FIXES.get(name.strip(), name.strip())
    c = _NUM_PREFIX.sub("", n).strip()
    c = c[:1].upper() + c[1:] if c else n
    return re.sub(r"\s+", " ", c) or n


def clean_block_names(raw_names):
    """{raw: shown} for one block. When two panchayats in the same block have the same name once the
    numbers are removed (two "Kolathur"s), the number goes after the name in brackets so they stay apart."""
    out, seen = {}, {}
    for r in raw_names:
        seen.setdefault(clean_place(r).lower(), []).append(r)
    for r in raw_names:
        c = clean_place(r)
        if len(seen[c.lower()]) > 1 and c != r.strip():
            m = re.match(r"^\s*(?:no\.?\s*)?(\d+(?:[a-z](?=[\s.,\-]))?)", r, re.I)
            c = f"{c} ({m.group(1)})" if m else r.strip()
        out[r] = c
    return out


def load_pai(con, in_tx=False):
    """Loads official PAI scores (downloaded from pai.gov.in by tools/fetch_pai.py) into the gps table.
    in_tx: the caller already holds an open transaction (PostgreSQL init), so do not BEGIN/COMMIT here."""
    import gzip
    import json
    files = sorted(PAI_DIR.glob("pai_*.json.gz"))
    if not files:
        print(f"WARNING: no PAI/location data files in {PAI_DIR}; district/block/village lists will be empty.", flush=True)
    for f in files:
        stamp = f"{f.name}:{f.stat().st_size}:names2"  # names2: serial numbers taken off village names
        if con.execute("SELECT 1 FROM settings WHERE key=? AND value=?", ("pai_loaded:" + f.name, stamp)).fetchone():
            continue
        data = json.loads(gzip.decompress(f.read_bytes()).decode("utf-8"))
        state = data.get("state", "Tamil Nadu")
        years = data["years"]
        order = sorted((y for y in years if years[y]), reverse=True)  # newest round first, e.g. 2025-26, 2023-24
        latest, prev = (order + [None, None])[:2]
        y2, y1 = years.get(latest, {}) if latest else {}, years.get(prev, {}) if prev else {}
        rounds = {"latest": {"name": PAI_ROUNDS.get(latest, "PAI " + str(latest)), "year": latest} if latest else None,
                  "previous": {"name": PAI_ROUNDS.get(prev, "PAI " + str(prev)), "year": prev} if prev else None}
        recs = []
        for d in data["districts"]:
            for b in d["blocks"]:
                rows = {}
                for r in y2.get(str(d["id"]), {}).get(str(b["id"]), []):
                    rows.setdefault(r["gp"], {})["p2"] = r
                for r in y1.get(str(d["id"]), {}).get(str(b["id"]), []):
                    rows.setdefault(r["gp"], {})["p1"] = r
                shown = clean_block_names(list(rows))
                for raw, new in shown.items():  # rename rows loaded earlier in place, so ids (users, meetings) stay
                    if raw != new and not con.execute("SELECT 1 FROM gps WHERE block_id=? AND name=?", (b["id"], new)).fetchone():
                        con.execute("UPDATE gps SET name=? WHERE block_id=? AND name=?", (new, b["id"], raw))
                rows = {shown[k]: v for k, v in rows.items()}
                for name, v in rows.items():
                    p2, p1 = v.get("p2"), v.get("p1")
                    recs.append((state, d["id"], d["name"], b["id"], b["name"], name,
                                 p2["overall"] if p2 else None, json.dumps(p2["themes"]) if p2 else None,
                                 p1["overall"] if p1 else None, json.dumps(p1["themes"]) if p1 else None))
        if not in_tx:
            con.execute("BEGIN")
        for i in range(0, len(recs), 300):  # batched upsert: fast even over a remote database connection
            chunk = recs[i:i + 300]
            con.execute("INSERT INTO gps(state,district_id,district,block_id,block,name,pai2,pai2_themes,pai1,pai1_themes) VALUES "
                        + ",".join(["(?,?,?,?,?,?,?,?,?,?)"] * len(chunk))
                        + " ON CONFLICT(block_id, name) DO UPDATE SET pai2=excluded.pai2, pai2_themes=excluded.pai2_themes,"
                          " pai1=excluded.pai1, pai1_themes=excluded.pai1_themes, district=excluded.district, block=excluded.block",
                        tuple(v for r in chunk for v in r))
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", ("pai_loaded:" + f.name, stamp))
        con.execute("UPDATE settings SET value=? WHERE key=?", (stamp, "pai_loaded:" + f.name))
        meta = json.dumps({"source": data["source"], "fetched_at": data["fetched_at"], **rounds})
        con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('pai_meta',?)", (meta,))
        con.execute("UPDATE settings SET value=? WHERE key='pai_meta'", (meta,))
        if not in_tx:
            con.execute("COMMIT")


def get_setting(con, key: str, factory) -> str:
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if row:
        return row["value"]
    con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, factory()))
    return con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()["value"]
