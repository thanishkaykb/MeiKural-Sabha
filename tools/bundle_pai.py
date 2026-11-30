"""Packs downloaded PAI data (data/pai/cache_<state>/) into backend/data/pai_<state>.json.gz,
which the app loads into its database on start-up.

    python tools/bundle_pai.py 33 "Tamil Nadu"
"""
import gzip
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_pai import FY, THEMES, handler  # noqa: E402


def main(state: int, state_name: str):
    cache = ROOT / "data" / "pai" / f"cache_{state}"
    tree_file = cache / "tree.json"
    if tree_file.exists():
        tree = json.loads(tree_file.read_text())
    else:
        import re
        tree = []
        for d_id, d_name in handler(f"/Handlers/Y_Lgd_Districts.ashx?SID={state}&YID=2"):
            blocks = handler(f"/Handlers/Y_LGD_Blocks.ashx?SID={state}&ZID={d_id}&YID=2")
            tree.append({"id": d_id, "name": re.sub(r"\s*\[\d+\]$", "", d_name),
                         "blocks": [{"id": b, "name": re.sub(r"\s*\[\d+\]$", "", n)} for b, n in blocks]})
        tree_file.write_text(json.dumps(tree, ensure_ascii=False))
    out = {"source": "Panchayat Advancement Index, Ministry of Panchayati Raj (pai.gov.in)", "state": state_name, "state_id": state,
           "themes": THEMES, "fetched_at": time.strftime("%Y-%m-%d"), "districts": tree, "years": {}}
    counts, missing = {}, 0
    for y, label in FY.items():
        yd = out["years"].setdefault(label, {})
        for d in tree:
            for b in d["blocks"]:
                f = cache / f"{y}_{d['id']}_{b['id']}.json"
                if f.exists():
                    rows = json.loads(f.read_text())
                    yd.setdefault(str(d["id"]), {})[str(b["id"])] = rows
                    counts[label] = counts.get(label, 0) + len(rows)
                else:
                    missing += 1
    dest = ROOT / "backend" / "data" / f"pai_{state}.json.gz"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(gzip.compress(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9))
    print(f"{dest}: {counts}, {missing} block-years missing, {dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "Tamil Nadu")
