"""
Builds i18n/catalog.tsv  (id <TAB> English)  from  manual.txt  +  the lab / glossary / phrasebook data.
Existing ids never change; new strings are appended. Run from the backend folder:  python i18n/build_catalog.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from nlp import labs, glossary                     # noqa: E402
from services.phrasebook import ENGLISH            # noqa: E402

CATALOG = os.path.join(HERE, "catalog.tsv")


def wanted():
    out = []
    with open(os.path.join(HERE, "manual.txt"), encoding="utf-8") as f:
        out += [ln.rstrip("\n") for ln in f if ln.strip() and not ln.startswith("# ")]
    out += ENGLISH
    for t in labs.TESTS:
        key, name, aliases, unit, ranges, what, low_tips, high_tips, spec, crit = t
        out += [name, what, spec] + list(low_tips) + list(high_tips)
    for term, (short, meaning, lvl, doc) in glossary.GLOSSARY.items():
        out += [short, meaning, doc]
    return [x for x in out if x and x.strip()]


def load():
    cat = {}
    if os.path.exists(CATALOG):
        with open(CATALOG, encoding="utf-8") as f:
            for ln in f:
                i, en = ln.rstrip("\n").split("\t", 1)
                cat[en] = i
    return cat


def main():
    cat = load()
    nxt = max([int(i) for i in cat.values()] + [0]) + 1
    new = 0
    for en in wanted():
        if en not in cat:
            cat[en] = f"{nxt:04d}"
            nxt += 1
            new += 1
    with open(CATALOG, "w", encoding="utf-8") as f:
        for en, i in sorted(cat.items(), key=lambda kv: kv[1]):
            f.write(f"{i}\t{en}\n")
    print(f"catalog: {len(cat)} strings ({new} new)")


if __name__ == "__main__":
    main()
