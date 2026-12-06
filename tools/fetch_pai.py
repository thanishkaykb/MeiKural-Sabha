"""Download official Panchayat Advancement Index (PAI) scores from pai.gov.in
(Ministry of Panchayati Raj) for every Gram Panchayat of a State, block by block.

Usage:
    python tools/fetch_pai.py 33            # 33 = Tamil Nadu (PAI portal state id)
    python tools/fetch_pai.py 33 --years 2 1

Writes data/pai/pai_<state>.json, which backend loads into the database.
Year id 3 = PAI 3.0 (FY 2025-26, not published as of 6 Dec 2026), 2 = PAI 2.0 (FY 2023-24), 1 = PAI 1.0 (FY 2022-23).
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BASE = "https://pai.gov.in"
PAGE = BASE + "/PS/Public/TW-GP-New.aspx?s={y}"
P = "ctl00$ctl00$CPHRootMidContent$CPHMidContent$StateDistrictBlockGP$"
FY = {3: "2025-26", 2: "2023-24", 1: "2022-23"}  # 3 = PAI 3.0: listed by pai.gov.in only once its scores are published
THEMES = ["Poverty Free and Enhanced Livelihoods", "Healthy", "Child Friendly", "Water Sufficient", "Clean and Green",
          "Self-sufficient Infrastructure", "Socially Just and Socially Secured", "Good Governance", "Women Friendly"]

import threading
_local = threading.local()


def _opener():
    if not hasattr(_local, "op"):
        _local.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        _local.op.addheaders = [("User-Agent", "Mozilla/5.0 (compatible; SabhaPramaan PAI importer)")]
    return _local.op


def get(url, data=None, tries=5):
    for i in range(tries):
        try:
            with _opener().open(url, data=data, timeout=180) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # network hiccup: wait and retry
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


def handler(path):
    return json.loads(get(BASE + path))["rows"]


def hidden_fields(html):
    out = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', html):
        t = m.group(0)
        n, v = re.search(r'name="([^"]+)"', t), re.search(r'value="([^"]*)"', t)
        if n:
            out[n.group(1)] = v.group(1) if v else ""
    return out


def cells(row):
    return [re.sub(r"\s+", " ", re.sub("<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


def num(x):
    try:
        return round(float(x), 2)
    except ValueError:
        return None


def grade(x):
    return x.split(" - ")[0].strip() if x else None


def fetch_block(year, state, dist, block, form):
    f = dict(form)
    f.update({P + "ddl_State": str(state), P + "ddl_District": str(dist), P + "ddl_Block": str(block),
              P + "hdn_StateID": str(state), P + "hdn_DistrictID": str(dist), P + "hdn_BlockID": str(block),
              P + "hdn_FYID": str(year), P + "btnSubmit": "Search"})
    html = get(PAGE.format(y=year), urllib.parse.urlencode(f).encode())
    out = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        c = cells(r)
        if len(c) < 5 or c[0] in ("", "State Name"):
            continue
        rec = {"gp": c[3], "overall": num(c[4]), "themes": []}
        for i in range(9):
            j = 5 + 2 * i
            rec["themes"].append([num(c[j]) if j < len(c) else None, grade(c[j + 1]) if j + 1 < len(c) else None])
        out.append(rec)
    return out, hidden_fields(html) or form


def main():
    from concurrent.futures import ThreadPoolExecutor, as_completed
    ap = argparse.ArgumentParser()
    ap.add_argument("state", type=int)
    ap.add_argument("--years", type=int, nargs="+", default=[2, 1])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "pai"))
    a = ap.parse_args()
    out = Path(a.out); cache = out / f"cache_{a.state}"
    cache.mkdir(parents=True, exist_ok=True)
    districts = handler(f"/Handlers/Y_Lgd_Districts.ashx?SID={a.state}&YID={a.years[0]}")
    tree = []
    for d_id, d_name in districts:
        blocks = handler(f"/Handlers/Y_LGD_Blocks.ashx?SID={a.state}&ZID={d_id}&YID={a.years[0]}")
        tree.append({"id": d_id, "name": re.sub(r"\s*\[\d+\]$", "", d_name),
                     "blocks": [{"id": b, "name": re.sub(r"\s*\[\d+\]$", "", n)} for b, n in blocks]})
    jobs = [(y, d["id"], b["id"], f"{d['name']}/{b['name']}") for y in a.years for d in tree for b in d["blocks"]]

    def work(job):
        y, d_id, b_id, label = job
        f = cache / f"{y}_{d_id}_{b_id}.json"
        if f.exists():
            return label, y, len(json.loads(f.read_text())), True
        if not hasattr(_local, "form"):
            _local.form = {}
        if y not in _local.form:
            _local.form[y] = hidden_fields(get(PAGE.format(y=y)))
        rows, _local.form[y] = fetch_block(y, a.state, d_id, b_id, _local.form[y])
        f.write_text(json.dumps(rows, ensure_ascii=False))
        return label, y, len(rows), False

    done = 0
    with ThreadPoolExecutor(a.workers) as ex:
        for fut in as_completed([ex.submit(work, j) for j in jobs]):
            try:
                label, y, n, cached = fut.result()
                done += 1
                print(f"[{done}/{len(jobs)}] {FY[y]} {label}: {n} GPs{' (cached)' if cached else ''}", flush=True)
            except Exception as e:
                print("ERROR", e, flush=True)
    result = {"source": "Panchayat Advancement Index, Ministry of Panchayati Raj (pai.gov.in)", "state_id": a.state,
              "themes": THEMES, "fetched_at": time.strftime("%Y-%m-%d"), "districts": tree, "years": {}}
    missing = 0
    for y in a.years:
        yd = result["years"].setdefault(FY[y], {})
        for d in tree:
            for b in d["blocks"]:
                f = cache / f"{y}_{d['id']}_{b['id']}.json"
                if f.exists():
                    yd.setdefault(str(d["id"]), {})[str(b["id"])] = json.loads(f.read_text())
                else:
                    missing += 1
    path = out / f"pai_{a.state}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    total = sum(len(v) for yy in result["years"].values() for dd in yy.values() for v in dd.values())
    print(f"Saved {path}: {total} GP-year records, {missing} blocks missing (re-run to fill)")


if __name__ == "__main__":
    sys.exit(main())
