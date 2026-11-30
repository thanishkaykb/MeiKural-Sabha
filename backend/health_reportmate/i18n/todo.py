import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
lang = sys.argv[1]; lo = int(sys.argv[2]) if len(sys.argv) > 2 else 0; hi = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
have = set()
import re
for f in os.listdir(os.path.join(HERE, "src")):
    if re.match(rf"^{lang}(\.p\d+)?\.tsv$", f):
        have |= {m.group(1) for m in (re.match(r"^(\d{4})[\t|]", ln) for ln in open(os.path.join(HERE, "src", f), encoding="utf-8")) if m}
rows = [ln.rstrip("\n").split("\t", 1) for ln in open(os.path.join(HERE, "catalog.tsv"), encoding="utf-8")]
todo = [r for r in rows if r[0] not in have]
print(f"# {len(todo)} to translate for {lang}", file=sys.stderr)
for i, en in todo[lo:hi]: print(f"{i}|{en}")
