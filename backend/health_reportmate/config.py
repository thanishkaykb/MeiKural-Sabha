"""Settings for Health ReportMate, all from environment variables (never from a file committed to Git)."""
import os
from pathlib import Path

import db

MODULE_NAME = "Health ReportMate"
TAGLINE = "Your Health, Your Understanding"


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


MAX_UPLOAD_MB = _int("HRM_MAX_UPLOAD_MB", 10)
MAX_UPLOAD = MAX_UPLOAD_MB * 1024 * 1024
MAX_FILES_PER_REPORT = 12              # photos / files kept with one report
MAX_TEXT_CHARS = 60_000                 # pasted / extracted report text
SHARE_MAX_HOURS = 7 * 24
UNLOCK_HOURS = 12                       # optional Health PIN: how long one unlock lasts
CRON_SECRET = os.environ.get("CRON_SECRET", "").strip()


def scheduler_enabled() -> bool:
    """Background WhatsApp/SMS sender. Off on serverless hosts (Vercel), where a cron call replaces it."""
    v = os.environ.get("HRM_SCHEDULER", "").strip().lower()
    if v in ("0", "false", "no", "off"):
        return False
    if v in ("1", "true", "yes", "on"):
        return True
    return not db.ON_VERCEL and not os.environ.get("PYTEST_CURRENT_TEST")


def cache_dir() -> str:
    """Disposable cache (encrypted translations). Temporary storage is fine: nothing here is a record."""
    p = Path(db.DATA_DIR) / "health_cache"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)
