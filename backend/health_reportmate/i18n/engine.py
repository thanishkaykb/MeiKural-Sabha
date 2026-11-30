"""
Offline translation engine.

A language pack is a JSON file  {english_text: translated_text}  in i18n/packs/<lang>.json.
English keys may contain placeholders {0} {1} ... (templates). Everything the app can say in English
is in the pack, so a language works with no internet and no API key.

Matching order for a piece of text (see Pack.translate):
  1. exact text            "Reports"                       -> "रिपोर्ट"
  2. template              "Hello, {0}"  with "Hello, Asha"  -> the translated template with "Asha" filled in
                           (each captured part is itself translated when it is a known phrase)
  3. "Label: body"         both halves known
  4. several sentences     split into sentences; known runs are translated, the rest left as is
  5. lists                 "a; b; c"  /  "a, b, c"  /  "a · b"
Unknown text (for example a doctor's own words in a report) is returned unchanged, and the caller
may then hand it to an online engine.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PACKS = os.path.join(HERE, "packs")
LANG_CODES = ["ta", "hi", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "ur"]

_PH = re.compile(r"\{(\d)\}")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'‘(])")
_SEVERITY = ("mild", "moderate", "severe")
_SIDES = ("on the right side", "on the left side", "on both sides")
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_DATE = re.compile(r"^(\d{1,2}) (%s) (\d{4})$" % "|".join(_MONTHS))
_NOLETTER = re.compile(r"^[^A-Za-z]*$")
_NOISE = re.compile(r"\b(am|pm)\b", re.I)                 # "10:00 am" counts as a number, not text


def _split_sentences(s):
    out, last = [], 0
    for m in _SENT.finditer(s):
        piece = s[last:m.start()]
        if re.search(r"\b(Dr|Mr|Mrs|Ms|vs|approx)\.$", piece):      # not a sentence end
            continue
        out.append(piece)
        last = m.end()
    out.append(s[last:])
    return out


class Pack:
    def __init__(self, mapping):
        self.map = mapping
        self.exact, self.lower, self.templates = {}, {}, []
        for en, tl in mapping.items():
            if not tl:
                continue
            if _PH.search(en):
                parts = _PH.split(en)                      # literal, idx, literal, idx, ... literal
                rx = "".join(re.escape(p) if i % 2 == 0 else "(.+?)" for i, p in enumerate(parts))
                order = [int(x) for x in parts[1::2]]
                self.templates.append((len("".join(parts[0::2])), re.compile("^" + rx + "$", re.S), order, tl))
            else:
                self.exact[en] = tl
                self.lower.setdefault(en[:1].lower() + en[1:], tl)
        self.templates.sort(key=lambda t: -t[0])

    # --------------------------------------------------------------- pieces
    def _exact(self, s):
        return self.exact.get(s) or self.lower.get(s[:1].lower() + s[1:])

    def _template(self, s, depth):
        for lit, rx, order, tl in self.templates:
            m = rx.match(s)
            if not m:
                continue
            if any(_split_sentences(g)[1:] for g in m.groups()):          # a capture must stay inside one sentence
                continue
            if lit < 8 and rx.pattern.startswith("^(.+?)") and any(", " in g or "; " in g for g in m.groups()):   # "{0} (high)" must not swallow a whole list
                continue
            vals = {}
            for pos, idx in enumerate(order):
                vals[idx] = self._walk(m.group(pos + 1), depth + 1)[0]
            return _PH.sub(lambda mm: vals.get(int(mm.group(1)), ""), tl)
        return None

    def _label(self, s, depth):
        """'Mild fatty liver on the right side'  ->  'fat in the liver (mild, right side)' in the target language."""
        sev = side = None
        core = s
        m = re.match(r"^(mild|moderate|severe)\s+(.*)$", core, re.I)
        if m:
            sev, core = m.group(1).lower(), m.group(2)
        for sd in _SIDES:
            if core.endswith(" " + sd):
                side, core = sd, core[:-len(sd) - 1]
                break
        if sev is None and side is None:
            return None
        base = self._exact(core) or self._template(core, depth)
        if not base:
            return None
        extras = [self._exact(x) or x for x in (sev, side) if x]
        return f"{base} ({', '.join(extras)})"

    def _date(self, s):
        m = _DATE.match(s)
        if m:
            mon = self._exact(m.group(2))
            return f"{m.group(1)} {mon} {m.group(3)}" if mon else None
        return None

    def _atom(self, s, depth):
        r = self._exact(s) or self._template(s, depth) or self._label(s, depth) or self._date(s)
        if r:
            return r
        m = re.match(r"^(the|a|an|both)\s+(.+)$", s, re.I)          # "The liver" -> "liver"
        if m:
            return self._exact(m.group(2)) or self._template(m.group(2), depth)
        return None

    def _label_body(self, s, depth):
        if ": " not in s:
            return None
        left, right = s.split(": ", 1)
        l = self._atom(left, depth)
        if not l:
            return None
        r, known = self._walk(right, depth + 1)
        return f"{l}: {r}" if known else None

    def _sentences(self, s, depth):
        sents = _split_sentences(s)
        if len(sents) < 2:
            return None
        n = len(sents)
        best = [None] * (n + 1)                      # best[i] = (cost, list of pieces) covering sents[:i]
        best[0] = (0, [])
        for i in range(n):
            if best[i] is None:
                continue
            for j in range(i + 1, n + 1):
                span = " ".join(sents[i:j])
                piece = self._atom(span, depth) or self._label_body(span, depth)
                if piece is None and j == i + 1:
                    piece, cost = span, 1.5          # unknown single sentence: keep English, penalised
                elif piece is None:
                    continue
                else:
                    cost = 1
                cand = (best[i][0] + cost, best[i][1] + [(piece, cost != 1.5)])
                if best[j] is None or cand[0] < best[j][0]:
                    best[j] = cand
        pieces = best[n][1]
        known = all(k for _, k in pieces)
        return " ".join(p for p, _ in pieces), known

    def _lists(self, s, depth):
        for sep in ("; ", ", ", " · ", " — ", " / "):
            if sep not in s:
                continue
            parts = s.split(sep)
            n = len(parts)
            best = [None] * (n + 1)                           # best[i] = (cost, [(text, known)]) for parts[:i]
            best[0] = (0, [])
            for i in range(n):
                if best[i] is None:
                    continue
                for j in range(i + 1, n + 1):
                    span = sep.join(parts[i:j])
                    if j == i + 1:
                        r, k = self._walk(span, depth + 1)
                        cost = 1 if k else 1.5
                    else:
                        r = self._atom(span, depth) or self._label_body(span, depth)
                        if r is None:
                            continue
                        k, cost = True, 1
                    cand = (best[i][0] + cost, best[i][1] + [(r, k)])
                    if best[j] is None or cand[0] < best[j][0]:
                        best[j] = cand
            pieces = best[n][1]
            known_n = sum(1 for _, k in pieces if k)
            need = 1 if sep in (" — ", " · ") else max(1, len(pieces) // 2 + (1 if len(pieces) == 2 else 0))
            if known_n >= need:
                return sep.join(r for r, _ in pieces), all(k for _, k in pieces)
        return None

    # --------------------------------------------------------------- main
    def _walk(self, text, depth=0):
        if depth > 6:
            return text, False
        stripped = text.strip()
        if not stripped or _NOLETTER.match(_NOISE.sub("", stripped)):
            return text, True                                    # numbers, dates, symbols
        lead = text[:len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()):]
        s = re.sub(r"\s+", " ", stripped)
        r = self._atom(s, depth)
        if r:
            return lead + r + trail, True
        # leading symbols such as "▲ ", "✓ ", "← "
        m = re.match(r"^([^A-Za-z0-9]+)(.+)$", s, re.S)
        if m:
            res, known = self._walk(m.group(2), depth + 1)
            if known:
                return lead + m.group(1) + res + trail, True
        r = self._label_body(s, depth)
        if r:
            return lead + r + trail, True
        r = self._sentences(s, depth)
        if r and any(r[0] != x for x in [s]):
            return lead + r[0] + trail, r[1]
        r = self._lists(s, depth)
        if r:
            return lead + r[0] + trail, r[1]
        return text, False

    def translate(self, text):
        """Returns (translated_text, fully_known)."""
        return self._walk(text)


_packs = {}


def has_pack(lang):
    return os.path.exists(os.path.join(PACKS, f"{lang}.json"))


def pack_mapping(lang):
    p = get_pack(lang)
    return p.map if p else {}


def get_pack(lang):
    if lang in _packs:
        return _packs[lang]
    path = os.path.join(PACKS, f"{lang}.json")
    pack = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                pack = Pack(json.load(f))
        except Exception as e:
            print(f"[i18n] could not load {path}: {e}")
    _packs[lang] = pack
    return pack


def tr(lang, text):
    """Translate with the built-in pack. Returns (text, fully_known). English / unknown language -> unchanged."""
    p = get_pack(lang) if lang != "en" else None
    if not p or not text:
        return text, lang == "en"
    return p.translate(text)


def fmt(lang, template, *args):
    """Translate a template that has {0}{1}.. placeholders, filling in args (already in the target language)."""
    p = get_pack(lang) if lang != "en" else None
    t = (p.exact.get(template) or p.map.get(template)) if p else None
    t = t or template
    return _PH.sub(lambda m: str(args[int(m.group(1))]) if int(m.group(1)) < len(args) else "", t)
