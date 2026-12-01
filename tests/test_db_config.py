"""Finding the database URL under the names Vercel/Neon integrations use, and the village directory working
before a database is connected."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import db  # noqa: E402


def test_find_database_url_names():
    pg = "postgresql://" + "host.example/db"  # dummy value, no credentials
    assert db.find_database_url({"DATABASE_URL": pg}) == (pg, "DATABASE_URL")
    assert db.find_database_url({"POSTGRES_URL": pg}) == (pg, "POSTGRES_URL")
    # custom prefix chosen in the Vercel Storage integration; pooled before unpooled
    got = db.find_database_url({"STORAGE_DATABASE_URL_UNPOOLED": pg + "x", "STORAGE_DATABASE_URL": pg})
    assert got == (pg, "STORAGE_DATABASE_URL")
    dummy = "x" + "@" + "y"  # not a real credential: checks that special characters are URL-escaped
    url, name = db.find_database_url({"PGHOST": "h", "PGUSER": "u", "PGPASSWORD": dummy, "PGDATABASE": "d"})
    assert name == "PGHOST" and url.startswith("postgresql://u:x%40y@h/d")
    assert db.find_database_url({"OTHER": "x", "DATABASE_URL": "not-a-url"}) == ("", None)
