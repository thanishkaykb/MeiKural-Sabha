"""Location picker data: District → Block → Village Panchayat must load, cascade correctly and reject mismatches."""
import fnmatch
import os
import secrets
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("SP_ADMIN_PASSWORD", "AdminPass123")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}


@pytest.fixture(scope="module")
def c():
    with TestClient(main.app) as client:
        yield client


def setup_function(_):
    limiter.reset()


def _ignored(rel: str) -> bool:
    """Minimal .gitignore-style matcher, enough for the patterns used in .vercelignore."""
    parts = rel.split("/")
    for raw in (ROOT / ".vercelignore").read_text().splitlines():
        pat = raw.strip()
        if not pat or pat.startswith("#"):
            continue
        if pat.startswith("/"):
            if fnmatch.fnmatch(parts[0], pat[1:].rstrip("/")):
                return True
        elif any(fnmatch.fnmatch(p, pat.rstrip("/")) for p in parts):
            return True
    return False


def test_vercelignore_keeps_location_data():
    files = sorted((ROOT / "backend" / "data").glob("pai_*.json.gz"))
    assert files, "location/PAI data bundle missing from backend/data"
    for f in files:
        assert not _ignored(str(f.relative_to(ROOT))), f"{f.name} would be dropped from the Vercel upload"
    assert not _ignored("backend/main.py") and not _ignored("public/index.html")
    assert _ignored("data/sabha_pramaan.db") and _ignored("tests/test_api.py")


def test_cascade_and_counts(c):
    ds = c.get("/api/pai/districts").json()["districts"]
    assert len(ds) == 37 and len({d["id"] for d in ds}) == 37
    total_blocks = total_gps = 0
    for d in ds:
        bs = c.get(f"/api/pai/blocks?district_id={d['id']}").json()["blocks"]
        assert bs and len({b["id"] for b in bs}) == len(bs)
        total_blocks += len(bs)
        total_gps += sum(b["gps"] for b in bs)
    assert total_blocks == 388
    h = c.get("/api/health").json()
    assert h["locations"] == {"districts": 37, "blocks": 388, "gram_panchayats": total_gps}
    assert h["ok"] is True


def test_blocks_belong_to_district(c):
    d1, d2 = c.get("/api/pai/districts").json()["districts"][:2]
    b1 = c.get(f"/api/pai/blocks?district_id={d1['id']}").json()["blocks"][0]
    gps = c.get(f"/api/pai/gps?block_id={b1['id']}&district_id={d1['id']}").json()["gps"]
    assert gps and len({g["id"] for g in gps}) == len(gps)
    for g in gps[:5]:
        detail = c.get(f"/api/pai/gp/{g['id']}").json()["gp"]
        assert detail["block_id"] == b1["id"] and detail["district_id"] == d1["id"]
    assert c.get(f"/api/pai/gps?block_id={b1['id']}&district_id={d2['id']}").status_code == 404
    assert c.get("/api/pai/blocks?district_id=999999").status_code == 404


def test_register_rejects_mismatched_location(c):
    d1, d2 = c.get("/api/pai/districts").json()["districts"][:2]
    b1 = c.get(f"/api/pai/blocks?district_id={d1['id']}").json()["blocks"][0]
    gp = c.get(f"/api/pai/gps?block_id={b1['id']}").json()["gps"][0]
    body = {"name": "Loc Test", "mobile": "9876501234", "gender": "female", "ward": "1", "gp_id": gp["id"],
            "district_id": d2["id"], "block_id": b1["id"], "password": secrets.token_urlsafe(9) + "a9"}
    r = c.post("/api/auth/register", json=body, headers=H)
    assert r.status_code == 422 and "does not belong" in r.json()["detail"]
    body["district_id"] = d1["id"]
    assert TestClient(main.app).post("/api/auth/register", json=body, headers=H).status_code == 201


def test_empty_location_table_is_reported(c):
    # Simulate a server with no data: point the endpoint at an empty table via a failing probe.
    class Empty:
        def __init__(self, real): self.real = real
        def execute(self, sql, args=()):
            if sql.startswith("SELECT 1 FROM gps LIMIT 1"):
                return self.real.execute("SELECT 1 WHERE 1=0")
            return self.real.execute(sql, args)
        def close(self): self.real.close()
    real_connect = main.db.connect
    main.db.connect = lambda: Empty(real_connect())
    main._LOC_CACHE.clear()
    try:
        r = c.get("/api/pai/districts")
        assert r.status_code == 503 and "not loaded" in r.json()["detail"]
        assert "d" not in main._LOC_CACHE  # an error is never cached
    finally:
        main.db.connect = real_connect
    r = c.get("/api/pai/districts")
    assert r.status_code == 200 and "max-age" in r.headers["cache-control"]


def test_location_lists_are_cached_and_compressed(c):
    main._LOC_CACHE.clear()
    d = c.get("/api/pai/districts").json()["districts"][0]
    calls = []
    real_connect = main.db.connect
    main.db.connect = lambda: calls.append(1) or real_connect()
    try:
        for _ in range(3):
            assert c.get("/api/pai/districts").status_code == 200
    finally:
        main.db.connect = real_connect
    assert not calls  # served from memory, no database round trip
    r = c.get(f"/api/pai/blocks?district_id={d['id']}", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.json()["blocks"]
    assert c.get("/api/pai/blocks?district_id=999999").status_code == 404


def test_pai_csv_reports(c):
    d = c.get("/api/pai/districts").json()["districts"][0]
    r = c.get(f"/api/reports/pai.csv?scope=district&id={d['id']}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    import csv, io
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][:6] == ["state", "district_lgd_code", "district", "block_lgd_code", "block", "gram_panchayat"]
    assert len(rows) - 1 == d["gps"] and all(x[1] == str(d["id"]) for x in rows[1:])
    assert all(x[-3] == "NOT AVAILABLE FROM SOURCE" and "pai.gov.in" in x[-2] for x in rows[1:])
    state = c.get("/api/reports/pai.csv?scope=state")
    assert state.status_code == 200 and state.content.decode("utf-8-sig").count("\n") - 1 == c.get("/api/health").json()["locations"]["gram_panchayats"]
    assert c.get("/api/reports/pai.csv?scope=block&id=1").status_code == 404
    assert c.get("/api/data-sources").json()["sources"][0]["counts"]["districts"] == 37
