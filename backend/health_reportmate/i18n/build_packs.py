"""
Merges i18n/src/<lang>.tsv (lines  id|translation  or  id<TAB>translation) with catalog.tsv into packs/<lang>.json
({English: translation}) and validates placeholders, tags and script. Usage: python i18n/build_packs.py [lang ...]
"""
import json, os, re, sys, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__))
LANGS = ["ta", "hi", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "ur"]
SCRIPT = {"ta": "TAMIL", "hi": "DEVANAGARI", "te": "TELUGU", "kn": "KANNADA", "ml": "MALAYALAM", "bn": "BENGALI",
          "mr": "DEVANAGARI", "gu": "GUJARATI", "pa": "GURMUKHI", "or": "ORIYA", "ur": "ARABIC"}
TAG = re.compile(r"</?(strong|code)>")
PH = re.compile(r"\{\d\}")


def load_catalog():
    cat = {}
    for ln in open(os.path.join(HERE, "catalog.tsv"), encoding="utf-8"):
        i, en = ln.rstrip("\n").split("\t", 1)
        cat[i] = en
    return cat


def load_src(lang):
    out = {}
    d = os.path.join(HERE, "src")
    files = sorted(f for f in os.listdir(d) if re.match(rf"^{lang}(\.p\d+)?\.tsv$", f))
    for f in files:
        for ln in open(os.path.join(d, f), encoding="utf-8"):
            m = re.match(r"^(\d{4})[\t|](.*)$", ln.rstrip("\n"))
            if m and m.group(2).strip():
                out[m.group(1)] = m.group(2).strip()
    return out


def build(lang, quiet=False):
    cat, src = load_catalog(), load_src(lang)
    pack, problems = {}, []
    for i, en in cat.items():
        tl = src.get(i)
        if not tl:
            continue
        if sorted(PH.findall(en)) != sorted(PH.findall(tl)):
            problems.append((i, "placeholders", en, tl)); continue
        if sorted(TAG.findall(en)) != sorted(TAG.findall(tl)):
            problems.append((i, "tags", en, tl)); continue
        letters = [c for c in tl if c.isalpha()]
        if letters and not re.search(r"[A-Za-z]{4,}", en) is None:
            pass
        native = sum(1 for c in letters if SCRIPT[lang] in unicodedata.name(c, ""))
        if len(letters) >= 12 and native / len(letters) < 0.3:
            problems.append((i, "script", en, tl))
        pack[en] = tl
    json.dump(pack, open(os.path.join(HERE, "packs", f"{lang}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    missing = [i for i in cat if i not in src]
    if not quiet:
        print(f"{lang}: {len(pack)}/{len(cat)} translated, {len(missing)} missing, {len(problems)} problems")
        for pr in problems[:12]: print("   ", pr)
    return len(missing)


if __name__ == "__main__":
    for lang in (sys.argv[1:] or LANGS):
        build(lang)
