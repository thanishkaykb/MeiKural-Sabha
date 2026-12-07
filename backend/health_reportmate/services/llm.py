"""
Optional LLM layer. The app is fully functional without it.
Supports Google Gemini and any OpenAI-compatible endpoint (OpenAI, Groq, local Ollama).
Callers must pass de-identified text only (photos of reports are the one exception; see transcribe_image).
"""
import os
import time
import requests

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Tried in order when GEMINI_MODEL is not set or stops working (Google retires models regularly;
# gemini-2.5-flash shuts down on 16 Oct 2026). "gemini-flash-latest" always points at the current Flash model.
GEMINI_FALLBACKS = ["gemini-flash-latest", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
# Real-time chat: the fastest current models first ("Flash-Lite" answers in about a second; the full Flash models think
# longer). GEMINI_CHAT_MODEL overrides the first choice.
GEMINI_FAST = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-2.5-flash-lite", "gemini-flash-latest"]
_working_model = {}


def provider():
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return None


def available():
    return provider() is not None


class LLMError(Exception):
    """Carries a plain-language message that is safe to show the user."""


def _gemini_candidates():
    first = os.environ.get("GEMINI_MODEL", "").strip()
    out = [first] if first else []
    return out + [m for m in GEMINI_FALLBACKS if m != first]


def fast_candidates():
    first = os.environ.get("GEMINI_CHAT_MODEL", "").strip()
    return ([first] if first else []) + [m for m in GEMINI_FAST if m != first]


def _explain(status, body):
    msg = (body or "").lower()
    if status == 400 and ("api key" in msg or "api_key" in msg):
        return "Gemini rejected the API key. Copy it again from aistudio.google.com/apikey."
    if status == 403:
        return "This API key isn't allowed to use Gemini. Create a new key at aistudio.google.com/apikey."
    if status == 429:
        return "Gemini's free limit is used up for the moment. Wait a minute and try again."
    if status >= 500:
        return "Gemini is busy right now. Try again in a few seconds."
    return f"Gemini returned an error ({status})."


def _gen_config(model, base, thinking_level, thinking_budget):
    """generationConfig for one model. Gemini 3 and later take a thinking *level* and ignore or refuse the old
    sampling settings; Gemini 2.x takes a thinking *budget* (0 = answer straight away)."""
    cfg = dict(base)
    old = model.startswith("gemini-2")
    if not old:
        cfg.pop("temperature", None)
    if thinking_budget is not None and old:
        cfg["thinkingConfig"] = {"thinkingBudget": thinking_budget}
    elif thinking_level:
        cfg["thinkingConfig"] = {"thinkingBudget": 0 if thinking_level == "low" else 2048} if old else {"thinkingLevel": thinking_level}
    return cfg


def gemini_generate(contents, system=None, max_tokens=2048, temperature=0.3, key=None, json_mode=False, thinking_budget=None,
                    timeout=90, deadline=None, thinking_level=None, search=False, models=None, fast=False):
    """Call Gemini, trying current models in order. Returns text; raises LLMError with a readable message.
    thinking_level="low" keeps answers fast (real-time chat); search=True lets the model check Google Search
    for facts it is unsure of (current events, general knowledge). fast=True uses the quick chat models.
    The model that answered is remembered per key, so later calls skip retired models."""
    key = key or os.environ.get("GEMINI_API_KEY")
    slot = (key, "fast") if fast else key
    base = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if json_mode:
        base["responseMimeType"] = "application/json"
    candidates = models or ([_working_model[slot]] if slot in _working_model else fast_candidates() if fast else _gemini_candidates())
    last = "No Gemini model responded."
    for model in candidates:
        if deadline and time.time() > deadline - 3:  # the caller (a web request) cannot wait any longer
            raise LLMError("Gemini is busy right now. Try again in a few seconds.")
        body = {"contents": contents, "generationConfig": _gen_config(model, base, thinking_level, thinking_budget)}
        if system:
            body["system_instruction"] = {"parts": [{"text": system}]}
        if search:
            body["tools"] = [{"google_search": {}}]
        plain = False
        for attempt in range(3):
            try:
                left = timeout if not deadline else max(3, min(timeout, deadline - time.time()))
                r = requests.post(GEMINI_URL.format(model=model), headers={"x-goog-api-key": key}, json=body, timeout=left)
            except requests.Timeout:
                raise LLMError("Gemini is busy right now. Try again in a few seconds.")
            except requests.RequestException:
                raise LLMError("Couldn't reach Gemini. Check the internet connection and try again.")
            if r.status_code == 503 and attempt == 0 and not (deadline and time.time() > deadline - 6):
                time.sleep(1)
                continue
            # A setting this model doesn't accept (thinking, temperature, search): ask again with the plain request.
            if r.status_code == 400 and not plain and "api key" not in r.text.lower() and "api_key" not in r.text.lower():
                print(f"[llm] {model} refused the settings ({r.text[:160]}); retrying plainly", flush=True)
                plain = True
                body["generationConfig"] = {"maxOutputTokens": max_tokens * (1 if thinking_level is None else 3),
                                            **({"responseMimeType": "application/json"} if json_mode else {})}
                body.pop("tools", None)
                continue
            break
        if r.status_code == 404:                       # model retired or not available to this key: try the next
            last = f"Model {model} is not available."
            if _working_model.pop(slot, None) and not models:  # the remembered model was retired: try the whole list
                candidates.extend(m for m in (fast_candidates() if fast else _gemini_candidates()) if m not in candidates)
            continue
        if r.status_code in (429, 500, 502, 503, 504) and not models:
            candidates.extend(m for m in (fast_candidates() if fast else _gemini_candidates()) if m not in candidates)
        if r.status_code in (429, 500, 502, 503, 504) and model != candidates[-1]:  # busy or out of quota: the next model has its own
            last = _explain(r.status_code, r.text)
            continue
        if r.status_code != 200:
            raise LLMError(_explain(r.status_code, r.text))
        data = r.json()
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason")
            raise LLMError("Gemini declined to read this content." + (f" ({reason})" if reason else ""))
        parts = cands[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if not text:
            raise LLMError("Gemini returned an empty answer. Try again, or use a clearer photo.")
        if not models:
            _working_model[slot] = model
        return text
    raise LLMError(last + " The administrator can set GEMINI_MODEL to a current model from ai.google.dev/gemini-api/docs/models.")


def test_gemini_key(key):
    """Used by setup_ai.py. Returns the model name that works; raises LLMError otherwise."""
    gemini_generate([{"role": "user", "parts": [{"text": "Reply with the word OK."}]}], max_tokens=512, key=key)
    return _working_model[key]


def complete(system: str, user: str, history=None, max_tokens=2048):
    p = provider()
    history = history or []
    try:
        if p == "gemini":
            contents = [{"role": "user" if h["role"] == "user" else "model", "parts": [{"text": h["text"]}]} for h in history]
            contents.append({"role": "user", "parts": [{"text": user}]})
            return gemini_generate(contents, system=system, max_tokens=max_tokens)
        if p == "openai":
            return complete_openai(system, user, history, max_tokens=max_tokens)
    except Exception as e:
        print(f"[llm] {p} failed: {e}")
    return None


def complete_openai(system: str, user: str, history=None, max_tokens=2048, timeout=25):
    """One answer from an OpenAI-compatible service (OPENAI_API_KEY, optional OPENAI_BASE_URL / OPENAI_MODEL). Raises on failure."""
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    msgs = [{"role": "system", "content": system}]
    msgs += [{"role": "user" if h["role"] == "user" else "assistant", "content": h["text"]} for h in (history or [])]
    msgs.append({"role": "user", "content": user})
    r = requests.post(f"{base}/chat/completions", timeout=timeout,
                      headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                      json={"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "messages": msgs,
                            "temperature": 0.3, "max_tokens": max_tokens})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def transcribe_image(data: bytes, mime: str):
    """Read the text of a photographed report with a vision model.
    Returns text; raises LLMError with a message for the user if it can't."""
    import base64
    b64 = base64.b64encode(data).decode()
    prompt = ("Transcribe all text in this medical lab/radiology report exactly as printed. "
              "Keep one table row per line (test name, value, unit, reference range). "
              "If the image is not a medical report, reply only with NOT_A_REPORT. Output only the text.")
    p = provider()
    if p == "gemini":
        text = gemini_generate([{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": b64}}, {"text": prompt}]}],
                               max_tokens=8192, temperature=0)
    elif p == "openai":
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        try:
            r = requests.post(f"{base}/chat/completions", timeout=90,
                              headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                              json={"model": os.environ.get("OPENAI_VISION_MODEL", os.environ.get("OPENAI_MODEL", "gpt-4o-mini")),
                                    "messages": [{"role": "user", "content": [
                                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                                        {"type": "text", "text": prompt}]}], "max_tokens": 4000, "temperature": 0})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"].strip()
        except requests.RequestException as e:
            raise LLMError(f"The vision model couldn't read the photo ({type(e).__name__}).")
    else:
        raise LLMError("No AI key is set up for reading photos.")
    if "NOT_A_REPORT" in text[:40]:
        raise LLMError("This photo doesn't look like a medical report. Take a clear, straight photo of the printed report.")
    return text
