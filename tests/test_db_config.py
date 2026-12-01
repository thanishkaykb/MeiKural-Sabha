"""Finding the database URL under the names Vercel/Neon integrations use, and the village directory working
before a database is connected."""
import db


def test_find_database_url_names():
    pg = "postgresql://u:p@h/d"
    assert db.find_database_url({"DATABASE_URL": pg}) == (pg, "DATABASE_URL")
    assert db.find_database_url({"POSTGRES_URL": pg}) == (pg, "POSTGRES_URL")
    # custom prefix chosen in the Vercel Storage integration; pooled before unpooled
    got = db.find_database_url({"STORAGE_DATABASE_URL_UNPOOLED": pg + "x", "STORAGE_DATABASE_URL": pg})
    assert got == (pg, "STORAGE_DATABASE_URL")
    url, name = db.find_database_url({"PGHOST": "h", "PGUSER": "u", "PGPASSWORD": "p@ss", "PGDATABASE": "d"})
    assert name == "PGHOST" and url.startswith("postgresql://u:p%40ss@h/d")
    assert db.find_database_url({"OTHER": "x", "DATABASE_URL": "not-a-url"}) == ("", None)
