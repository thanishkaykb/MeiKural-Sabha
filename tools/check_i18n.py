"""Checks every language pack against English: no missing keys, same {placeholders}. Run: python tools/check_i18n.py"""
import json
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
js = (root / "public" / "index.html").read_text(encoding="utf-8")
# English is inside index.html; every other language is its own public/i18n-<code>.<hash>.js file.
node = r"""
const fs=require('fs'),path=require('path');const pub=process.argv[1];const h=fs.readFileSync(path.join(pub,'index.html'),'utf8');
const m=h.match(/const I18N = \{en:[\s\S]*?\nconst LANG_FILES = [^\n]*/);
eval(m[0].replace('const I18N','var I18N').replace('const LANG_ORDER','var LANG_ORDER').replace('const LANG_FILES','var LANG_FILES'));
for (const c in LANG_FILES) eval(fs.readFileSync(path.join(pub,LANG_FILES[c].slice(1).split('?')[0]),'utf8'));
process.stdout.write(JSON.stringify({I18N, LANG_ORDER}));
"""
data = json.loads(subprocess.check_output(["node", "-e", node, str(root / "public")]))
I18N, order = data["I18N"], data["LANG_ORDER"]
en = {k: v for k, v in I18N["en"].items() if not k.startswith("_")}
ph = lambda s: sorted(re.findall(r"\{\w+\}", str(s)))
bad = 0
for code in order:
    d = I18N.get(code)
    if d is None:
        print(code, "MISSING LANGUAGE"); bad += 1; continue
    miss = [k for k in en if k not in d]
    wrong = [k for k in en if k in d and ph(d[k]) != ph(en[k])]
    same = [k for k in en if k in d and code != "en" and d[k] == en[k] and re.search(r"[a-z]{4}", en[k])]
    print(f"{code:3} {d.get('_name','?')} - {d.get('_en','?')}: {len(en) - len(miss)}/{len(en)} keys"
          + (f", missing {miss[:8]}" if miss else "") + (f", placeholder mismatch {wrong}" if wrong else ""))
    bad += len(miss) + len(wrong) + (0 if d.get("_name") and d.get("_en") else 1)
sys.exit(1 if bad else 0)
