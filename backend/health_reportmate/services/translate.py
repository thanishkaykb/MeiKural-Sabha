"""
Translation into Indian languages.

Google's free web translation (used by the deep-translator package) started showing a CAPTCHA in
Sept 2026, so it can no longer be relied on. Engines are tried in this order, per batch:
    1. Sarvam AI      (SARVAM_API_KEY; built for 22 Indian languages)
    2. Gemini         (GEMINI_API_KEY; already used for photos and chat)
    3. MyMemory       (free, no key; ~5,000 characters/day without an email)
    4. Google (free)  (kept as a last try; skipped automatically while it's blocked)
    5. Built-in phrasebook for the key sentences, otherwise English
An engine that fails is skipped for 10 minutes. Every translation is cached on disk, encrypted,
so anything translated once keeps working offline.
Only simplified, de-identified text is ever sent.
"""
import json
import os
import re
import threading
import time
import requests

from . import llm
from .phrasebook import PHRASES
from .. import i18n

# code: (English name, native name, browser speech code, Sarvam code)
LANGUAGES = {
    "en": ("English", "English", "en-IN", "en-IN"),
    "ta": ("Tamil", "தமிழ்", "ta-IN", "ta-IN"),
    "hi": ("Hindi", "हिन्दी", "hi-IN", "hi-IN"),
    "te": ("Telugu", "తెలుగు", "te-IN", "te-IN"),
    "kn": ("Kannada", "ಕನ್ನಡ", "kn-IN", "kn-IN"),
    "ml": ("Malayalam", "മലയാളം", "ml-IN", "ml-IN"),
    "bn": ("Bengali", "বাংলা", "bn-IN", "bn-IN"),
    "mr": ("Marathi", "मराठी", "mr-IN", "mr-IN"),
    "gu": ("Gujarati", "ગુજરાતી", "gu-IN", "gu-IN"),
    "pa": ("Punjabi", "ਪੰਜਾਬੀ", "pa-IN", "pa-IN"),
    "or": ("Odia", "ଓଡ଼ିଆ", "or-IN", "od-IN"),
    "ur": ("Urdu", "اردو", "ur-IN", "ur-IN"),
}

# ------------------------------------------------------------------ persistent encrypted cache
_cache, _lock, _dirty = {}, threading.Lock(), {"n": 0}


def _cache_path():
    from ..config import cache_dir
    return os.path.join(cache_dir(), "translations.bin")


def _load_cache():
    try:
        from ..crypto import cipher
        with open(_cache_path(), "rb") as f:
            _cache.update(json.loads(cipher().decrypt(f.read()).decode()))
    except Exception:
        pass


def _save_cache():
    """The cache only holds de-identified, simplified sentences; it is encrypted and is safe to lose
    (on serverless hosts it lives in temporary storage and is rebuilt as needed)."""
    try:
        from ..crypto import cipher
        with _lock:
            blob = cipher().encrypt(json.dumps(_cache, ensure_ascii=False).encode())
        tmp = _cache_path() + ".tmp"
        with open(tmp, "wb") as f:
            f.write(blob)
        os.replace(tmp, _cache_path())
    except Exception as e:
        print(f"[translate] cache save failed: {type(e).__name__}")


_cache_loaded = {"done": False}


def _ensure_cache():
    if not _cache_loaded["done"]:
        _cache_loaded["done"] = True
        _load_cache()


def _key(lang, text):
    return f"{lang}\t{text}"


# ------------------------------------------------------------------ engine health (circuit breaker)
class FormatError(Exception):
    """The engine answered but the result couldn't be matched line-by-line: retry smaller, don't disable it."""

_down_until, _last_error = {}, {}


def _usable(name):
    return time.time() >= _down_until.get(name, 0)


def _trip(name, err):
    _down_until[name] = time.time() + 600
    _last_error[name] = str(err)[:200]
    print(f"[translate] {name} unavailable for 10 min: {err}")


# ------------------------------------------------------------------ engines (each: list[str] -> list[str] same length)
def _sarvam(texts, lang, src="en"):
    key = os.environ.get("SARVAM_API_KEY", "").strip()
    out = []
    for t in texts:
        r = requests.post("https://api.sarvam.ai/translate", timeout=25, headers={"api-subscription-key": key},
                          json={"input": t[:1000], "source_language_code": "auto" if src == "auto" else LANGUAGES[src][3],
                                "target_language_code": LANGUAGES[lang][3], "model": "sarvam-translate:v1"})
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:120]}")
        out.append(r.json()["translated_text"])
    return out


def _parse_json_list(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text).strip()
    data = json.loads(text)
    if isinstance(data, dict):                       # sometimes wrapped: {"translations": [...]}
        data = next((v for v in data.values() if isinstance(v, list)), None)
    return data


def _gemini(texts, lang, src="en"):
    to = LANGUAGES[lang][0]
    frm = "the source language" if src == "auto" else LANGUAGES[src][0]
    prompt = (f"Translate each string in this JSON array from {frm} into simple, everyday {to} that a patient's family "
              f"understands (use {to} script). Keep numbers, units, medicine names and doctor names unchanged. "
              f"Return ONLY a JSON array with exactly {len(texts)} strings, in the same order.\n\n"
              + json.dumps(texts, ensure_ascii=False))
    ans = llm.gemini_generate([{"role": "user", "parts": [{"text": prompt}]}], max_tokens=8192, temperature=0.2, json_mode=True)
    try:
        data = _parse_json_list(ans)
    except ValueError:
        raise FormatError("reply was not a JSON list")
    if not isinstance(data, list) or len(data) != len(texts):
        raise FormatError(f"expected {len(texts)} lines, got {len(data) if isinstance(data, list) else 'none'}")
    return [str(x) for x in data]


def _openai_llm(texts, lang, src="en"):
    to = LANGUAGES[lang][0]
    ans = llm.complete("You are a precise medical translator. Reply with a JSON array only.",
                       f"Translate each string into simple {to} ({to} script). Keep numbers and units. "
                       f"Return a JSON array of exactly {len(texts)} strings.\n" + json.dumps(texts, ensure_ascii=False),
                       max_tokens=4000)
    try:
        data = _parse_json_list(ans or "")
    except ValueError:
        raise FormatError("reply was not a JSON list")
    if not isinstance(data, list) or len(data) != len(texts):
        raise FormatError("line count mismatch")
    return [str(x) for x in data]


def _mymemory(texts, lang, src="en"):
    out = []
    email = os.environ.get("MYMEMORY_EMAIL", "").strip()     # optional: raises the free daily limit
    for t in texts:
        pieces = re.split(r"(?<=[.!?])\s+", t) if len(t) > 480 else [t]
        done = []
        for piece in pieces:
            params = {"q": piece[:480], "langpair": f"{'en' if src == 'auto' else src}|{lang}"}
            if email:
                params["de"] = email
            r = requests.get("https://api.mymemory.translated.net/get", params=params, timeout=20)
            j = r.json()
            txt = (j.get("responseData") or {}).get("translatedText") or ""
            if str(j.get("responseStatus")) != "200" or not txt or "MYMEMORY WARNING" in txt.upper():
                raise RuntimeError(j.get("responseDetails") or f"status {j.get('responseStatus')}")
            done.append(txt)
        out.append(" ".join(done))
    return out


def _google(texts, lang, src="en"):
    from deep_translator import GoogleTranslator
    tr = GoogleTranslator(source="auto" if src == "auto" else src, target=lang)
    out = [tr.translate(t) if t.strip() else t for t in texts]
    if any(o is None for o in out):
        raise RuntimeError("empty result")
    return out


def engines():
    """Engines usable right now, in order."""
    lst = []
    if os.environ.get("SARVAM_API_KEY", "").strip():
        lst.append(("sarvam", _sarvam))
    if llm.provider() == "gemini":
        lst.append(("gemini", _gemini))
    elif llm.provider() == "openai":
        lst.append(("llm", _openai_llm))
    lst.append(("mymemory", _mymemory))
    lst.append(("google", _google))
    return lst


def _run(fn, batch, lang, depth=0):
    """Call an engine; on a formatting slip, split the batch and retry (up to 3 levels)."""
    try:
        return fn(batch, lang)
    except FormatError:
        if len(batch) == 1 or depth >= 3:
            raise
        mid = len(batch) // 2
        return _run(fn, batch[:mid], lang, depth + 1) + _run(fn, batch[mid:], lang, depth + 1)


def _chunks(texts, max_items=25, max_chars=2500):
    batch, size = [], 0
    for t in texts:
        if batch and (len(batch) >= max_items or size + len(t) > max_chars):
            yield batch
            batch, size = [], 0
        batch.append(t)
        size += len(t)
    if batch:
        yield batch


def _pack(lang, t):
    """Built-in pack result for one text: (translated, fully_known)."""
    return i18n.tr(lang, t)


def _needs_help(text):
    """Is this leftover text something an online engine could usefully translate (real English words)?"""
    return len(re.findall(r"[A-Za-z]{3,}", text)) >= 3


def translate_many(texts, lang, allow_online=True):
    """Returns (translated_list, engine). engine: none | builtin | cache | <engine name> | partial | failed.
    The built-in pack (i18n/packs) answers first, offline. Only text it does not fully know goes to online engines."""
    _ensure_cache()
    texts = list(texts)
    if lang == "en" or lang not in LANGUAGES or not texts:
        return texts, "none"
    phrase = PHRASES.get(lang, {})
    packed = {t: _pack(lang, t) for t in dict.fromkeys(texts)}

    def lookup(t):
        c = _cache.get(_key(lang, t))
        if c:
            return c
        res, known = packed[t]
        if known or res != t:
            return res
        return phrase.get(t)

    leftover = [t for t in dict.fromkeys(texts) if t.strip() and not packed[t][1] and _needs_help(t)]
    if not leftover:
        return [lookup(t) or t for t in texts], "builtin"
    if not allow_online:
        return [lookup(t) or t for t in texts], "builtin"

    todo = [t for t in leftover if _key(lang, t) not in _cache]
    used, missing = set(), 0
    for batch in _chunks(todo):
        done = False
        for name, fn in engines():
            if not _usable(name):
                continue
            try:
                res = _run(fn, batch, lang)
            except FormatError as e:
                print(f"[translate] {name} gave an unusable reply for this batch: {e}")
                continue
            except Exception as e:
                _trip(name, e)
                continue
            with _lock:
                for src_t, dst_t in zip(batch, res):
                    if dst_t and dst_t.strip():
                        _cache[_key(lang, src_t)] = dst_t
            _dirty["n"] += len(batch)
            used.add(name)
            done = True
            break
        if not done:
            missing += len(batch)
    if _dirty["n"]:
        _dirty["n"] = 0
        _save_cache()
    out = [lookup(t) or t for t in texts]
    if not todo:
        return out, "cache"
    if missing == len(todo):
        return out, "failed"
    if missing:
        return out, "partial"
    return out, "+".join(sorted(used))


def translate_one(text, lang, allow_online=True):
    return translate_many([text], lang, allow_online)[0][0]


def to_english(text, lang="auto", allow_online=True):
    """Translate a user's question (any Indian language) into English for the rule-based assistant."""
    if not allow_online or text.isascii():
        return text
    src = lang if lang in LANGUAGES and lang != "en" else "auto"
    for name, fn in engines():
        if not _usable(name) or name == "mymemory" and src == "auto":
            continue
        try:
            if name == "sarvam":
                key = os.environ.get("SARVAM_API_KEY", "").strip()
                r = requests.post("https://api.sarvam.ai/translate", timeout=20, headers={"api-subscription-key": key},
                                  json={"input": text[:1000], "source_language_code": "auto", "target_language_code": "en-IN",
                                        "model": "sarvam-translate:v1"})
                r.raise_for_status()
                return r.json()["translated_text"]
            if name == "gemini":
                return llm.gemini_generate([{"role": "user", "parts": [{"text":
                        "Translate this into English. Reply with the translation only:\n" + text}]}], max_tokens=1024, temperature=0)
            if name == "mymemory":
                r = requests.get("https://api.mymemory.translated.net/get", params={"q": text[:480], "langpair": f"{src}|en"}, timeout=15)
                t = (r.json().get("responseData") or {}).get("translatedText")
                if t:
                    return t
            if name == "google":
                from deep_translator import GoogleTranslator
                return GoogleTranslator(source="auto", target="en").translate(text) or text
        except Exception as e:
            _trip(name, e)
    return text


def status():
    return {"engines": [n for n, _ in engines()],
            "down": {n: _last_error.get(n, "") for n in _down_until if not _usable(n)},
            "cached": len(_cache)}
