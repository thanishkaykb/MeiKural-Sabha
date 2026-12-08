"""Site assistant (POST /api/chat): place matching, answers from real data only, AI path, privacy."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("SP_ADMIN_PASSWORD", "AdminPass123")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import chatbot  # noqa: E402
import main  # noqa: E402
from health_reportmate.services import llm  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}


@pytest.fixture(scope="module")
def c():
    with TestClient(main.app) as client:
        yield client


@pytest.fixture(autouse=True)
def no_ai(monkeypatch):
    limiter.reset()
    for k in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)


def ask(c, msg, **kw):
    r = c.post("/api/chat", json={"message": msg, **kw}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def kinds(d):
    return [(x["type"], x.get("name")) for x in d["cards"]]


def test_district_block_village_found(c):
    d = ask(c, "Tell me about Madurai district")
    assert kinds(d) == [("district", "Madurai")]
    card = d["cards"][0]
    assert card["blocks_count"] == 13 and card["village_panchayats"] > 400 and card["top"]
    assert d["answer"] is None and d["ai"] is False  # no key: data cards only
    assert kinds(ask(c, "how many villages in Melur block")) == [("block", "Melur")]
    g = ask(c, "Ponnankuppam in Gingee")["cards"][0]
    assert (g["type"], g["block"], g["district"]) == ("gp", "Gingee", "Viluppuram")
    assert g["rank"]["block"]["of"] > 0 and "themes_pai2" not in g


def test_spellings_and_tamil(c):
    assert kinds(ask(c, "trichy"))[0] == ("district", "Tiruchirappalli")
    assert kinds(ask(c, "Coimbtore district"))[0] == ("district", "Coimbatore")
    assert kinds(ask(c, "மதுரையில் எத்தனை ஊராட்சிகள்"))[0] == ("district", "Madurai")


def test_common_name_asks_which(c):
    d = ask(c, "Velur village")
    assert d["cards"][0]["type"] == "choices" and len(d["cards"][0]["items"]) > 3


def test_nothing_found_suggests_pages(c):
    d = ask(c, "how do I check in at the meeting?")
    assert d["cards"] == [] and d["pages"][0]["page"] == "checkin"


def test_state_question(c):
    d = ask(c, "best village panchayats in Tamil Nadu")
    s = d["cards"][0]
    assert s["type"] == "state" and s["districts_count"] == 37 and len(s["top"]) == 5


def test_follow_up_keeps_place(c):
    d = ask(c, "what is its PAI grade?", history=[{"role": "user", "text": "Ponnankuppam in Gingee"}, {"role": "bot", "text": "..."}])
    assert kinds(d) == [("gp", "Ponnankuppam")]


def test_ai_answer_uses_only_facts_and_language(c, monkeypatch):
    seen = {}

    def fake(contents, system=None, **kw):
        seen["system"], seen["prompt"] = system, contents[-1]["parts"][0]["text"]
        return "மதுரை மாவட்டத்தில் 13 ஒன்றியங்கள் உள்ளன."
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", fake)
    d = ask(c, "Madurai district blocks?", lang="ta")
    assert d["ai"] is True and d["answer"].startswith("மதுரை")
    assert "reply in Tamil" in seen["system"] and "use ONLY the FACTS" in seen["system"]
    assert "from your own knowledge" in seen["system"]  # any other question is answered, not refused
    assert '"name":"Madurai"' in seen["prompt"] and "Madurai East" in seen["prompt"]
    # Only what the question needs goes to the AI: no site guide or state figures for a district question (faster).
    assert "site_guide" not in seen["prompt"] and "official_tamil_nadu_figures" not in seen["prompt"]
    ask(c, "How do I check in?", lang="en")
    assert "Attendance check-in" in seen["prompt"]


def test_ai_failure_falls_back_to_cards(c, monkeypatch):
    def boom(*a, **kw):
        raise llm.LLMError("Gemini is busy right now.")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", boom)
    d = ask(c, "Madurai")
    assert d["answer"] is None and kinds(d) == [("district", "Madurai")]


def test_no_citizen_details_leak(c):
    gp = ask(c, "Ponnankuppam in Gingee")["cards"][0]["id"]
    r = c.post("/api/auth/register", headers=H, json={"name": "Private Person", "mobile": "9123409876", "gender": "female",
                                                     "password": "Secret#Pass123", "gp_id": gp, "ward": "1"})
    assert r.status_code == 201, r.text
    d = ask(c, "Ponnankuppam in Gingee")
    blob = str(d)
    assert "9123409876" not in blob and "Private Person" not in blob


def test_rate_limit(c):
    for _ in range(20):
        c.post("/api/chat", json={"message": "Madurai"}, headers=H)
    assert c.post("/api/chat", json={"message": "Madurai"}, headers=H).status_code == 429


def test_requires_header(c):
    assert c.post("/api/chat", json={"message": "Madurai"}).status_code == 403


def test_find_places_unit(c):
    con = main.db.connect()
    try:
        idx = chatbot._index(con)
    finally:
        con.close()
    names = lambda q: [(k, (idx["d"] if k == "d" else idx["b"] if k == "b" else idx["g"])[i]["name"]) for k, i in chatbot.find_places(idx, q)]  # noqa: E731
    assert names("Coimbatore and Erode") == [("d", "Coimbatore"), ("d", "Erode")]
    assert names("Salem block") == [("b", "Salem")]
    assert names("madurai east") == [("b", "Madurai East")]


def test_answers_focus_on_what_was_asked(c):
    focus = lambda q: [x.get("focus") for x in ask(c, q)["cards"]]  # noqa: E731
    assert focus("How many blocks are in Madurai district?") == [["blocks_count"]]
    assert focus("Which is the worst performing panchayat in Melur block?") == [["bottom"]]
    assert focus("What is the PAI score of Ponnankuppam in Gingee?") == [["pai", "rank"]]
    assert focus("Who is the secretary of Ponnankuppam in Gingee?") == [["secretary"]]
    assert focus("How many districts in Tamil Nadu?") == [["districts_count"]]
    d = ask(c, "List all villages in Melur block")["cards"][0]
    assert d["focus"] == ["list"] and len(d["village_panchayat_names"]) == d["village_panchayats"]
    assert "village_panchayat_names" not in ask(c, "Melur block")["cards"][0]


def test_state_figures_without_ai(c):
    d = ask(c, "MGNREGS wage rate")
    assert d["cards"][0]["type"] == "official" and "319" in d["cards"][0]["items"][0]["value"]
    m = ask(c, "Gram sabha minutes in Madurai district")["cards"][0]
    assert m["focus"] == ["meetings"] and m["gram_sabha_minutes"]["gps"] == 420


def test_howto_is_not_mixed_with_figures(c):
    d = ask(c, "How do I check in at a Gram Sabha?")
    assert d["cards"] == [] and d["pages"][0]["page"] == "checkin"
    assert ask(c, "How many blocks in Salem district?")["pages"] == []


def test_scheme_questions_get_scheme_cards(c):
    d = ask(c, "Which schemes can a farmer get?")
    names = [x["name"] for x in d["cards"] if x["type"] == "scheme"]
    assert names and any("KISAN" in n.upper() for n in names)
    card = next(x for x in d["cards"] if x["type"] == "scheme")
    assert card["id"] and card["benefit"]
    assert any(p.get("page") == "schemes" for p in d.get("pages", [])) or "schemes" in str(d)


def test_general_question_goes_to_ai_in_its_language(c, monkeypatch):
    seen = {}

    def fake(contents, system=None, **kw):
        seen["system"], seen["prompt"] = system, contents[-1]["parts"][0]["text"]
        return "भारत की राजधानी नई दिल्ली है।"
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", fake)
    d = ask(c, "भारत की राजधानी क्या है?", lang="en")
    assert d["ai"] is True and d["answer"].startswith("भारत")


def test_voice_needs_ai_key_and_checks_audio(c):
    r = c.post("/api/chat/voice", files={"audio": ("q.webm", b"x" * 100, "audio/webm")}, data={"lang": "ta"}, headers=H)
    assert r.status_code == 422  # too short
    r = c.post("/api/chat/voice", files={"audio": ("q.txt", b"x" * 5000, "text/plain")}, headers=H)
    assert r.status_code == 422  # not audio
    r = c.post("/api/chat/voice", files={"audio": ("q.webm", b"x" * 5000, "audio/webm")}, data={"lang": "ta"}, headers=H)
    assert r.status_code == 503  # no AI key: the page falls back to the browser's own speech recognition
    assert c.post("/api/chat/speak", json={"text": "வணக்கம்", "lang": "ta"}, headers=H).status_code == 503


def test_voice_question_answered_in_spoken_language(c, monkeypatch):
    seen = {}
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(chatbot, "transcribe_audio", lambda data, mime, hint: ("பிஎம் கிசான் திட்டம் என்ன?", "ta"))

    def fake(contents, system=None, **kw):
        seen["system"] = system
        return "பிஎம் கிசான் திட்டத்தில் ஆண்டுக்கு ₹6,000 கிடைக்கும்."
    monkeypatch.setattr(llm, "gemini_generate", fake)
    r = c.post("/api/chat/voice", files={"audio": ("q.webm", b"x" * 5000, "audio/webm")}, data={"lang": "en"}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["transcript"].startswith("பிஎம்") and d["lang"] == "ta" and d["answer"].startswith("பிஎம்")
    assert "reply in Tamil" in seen["system"]


def test_speak_returns_wav(c, monkeypatch):
    monkeypatch.setattr(chatbot, "speak", lambda text, lang: (b"RIFF0000WAVEfmt ", "audio/wav"))
    r = c.post("/api/chat/speak", json={"text": "Hello", "lang": "en"}, headers=H)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"


def test_always_replies_greetings_and_unknowns(c):
    for msg, lang, start in (("hi", "en", "Vanakkam"), ("Hello!", "ta", "வணக்கம்"), ("வணக்கம்", "en", "வணக்கம்"), ("thanks", "hi", "आपका")):
        d = ask(c, msg, lang=lang)
        assert d["answer"].startswith(start) and d["ms"] < 1000, msg
    d = ask(c, "what is the capital of india")  # no AI key: an honest reply, never an empty bubble
    assert d["answer"] and "AI" in d["answer"] and d["pages"]


def test_ai_timeout_still_replies(c, monkeypatch):
    def slow(*a, **kw):
        raise llm.LLMError("Gemini is busy right now. Try again in a few seconds.")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", slow)
    d = ask(c, "what is the capital of india")
    assert d["answer"] and d["ai"] is False and "busy" in d["answer"]


def test_gemini_fast_settings_and_plain_retry(monkeypatch):
    """Gemini 3 models get a low thinking level and no temperature; a refused setting is retried plainly, not failed."""
    sent = []

    class R:
        def __init__(self, code, body):
            self.status_code, self._b, self.text = code, body, str(body)

        def json(self):
            return self._b

    def post(url, headers=None, json=None, timeout=None):
        sent.append((url, __import__("copy").deepcopy(json)))
        if len(sent) == 1:
            return R(400, {"error": {"message": "Unknown name thinkingLevel"}})
        return R(200, {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})
    monkeypatch.setattr(llm.requests, "post", post)
    out = llm.gemini_generate([{"role": "user", "parts": [{"text": "hi"}]}], key="k", temperature=0.2, thinking_level="low",
                              search=True, models=["gemini-3.8-flash"])
    assert out == "OK" and len(sent) == 2
    first, second = sent[0][1], sent[1][1]
    assert first["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"} and "temperature" not in first["generationConfig"]
    assert first["tools"] == [{"google_search": {}}]
    assert "thinkingConfig" not in second["generationConfig"] and "tools" not in second
    sent.clear()
    llm.gemini_generate([{"role": "user", "parts": [{"text": "hi"}]}], key="k", thinking_level="low", models=["gemini-2.5-flash"])
    assert sent[0][1]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0} and sent[0][1]["generationConfig"]["temperature"] == 0.3


def test_general_question_small_prompt_with_search(c, monkeypatch):
    calls = []

    def fake(contents, system=None, **kw):
        calls.append((contents[-1]["parts"][0]["text"], kw))
        return "Answer."
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", fake)
    ask(c, "Who invented the telephone?")
    prompt, kw = calls[-1]
    # Fixed knowledge: the fast model answers at once, no Google Search round-trip
    assert kw.get("search") is False and kw.get("thinking_level") == "low" and kw.get("fast") is True
    assert "schemes_on_this_site" not in prompt and "site_guide" not in prompt and len(prompt) < 1500
    calls.clear()
    ask(c, "இன்று வானிலை எப்படி இருக்கும்?")  # Tamil, no place named: one AI call, no place-name extraction step
    assert len(calls) == 1 and calls[-1][1].get("search") is True  # weather changes: checked with Google Search
    calls.clear()
    ask(c, "schemes for farmers")
    assert calls[-1][1].get("search") is False and "schemes_on_this_site" in calls[-1][0]
    calls.clear()
    ask(c, "Who is the current chief minister of Tamil Nadu?")
    assert calls[-1][1].get("search") is True


def test_slow_search_is_hedged_with_a_plain_answer(c, monkeypatch):
    """A Google Search answer that takes too long does not hold the reply: a plain answer is asked for alongside."""
    import time as _t
    chatbot._ANSWERS.clear()

    def fake(contents, system=None, **kw):
        if kw.get("search"):
            _t.sleep(3)
            return "Slow searched answer."
        return "Quick answer."
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", fake)
    t0 = _t.time()
    out = chatbot.ai_complete("sys", "latest news on ISRO", [], search=True, hedge_after=0.5, budget=6)
    assert out == "Quick answer." and _t.time() - t0 < 2


def test_search_failure_gets_plain_answer_at_once(monkeypatch):
    def fake(contents, system=None, **kw):
        if kw.get("search"):
            raise llm.LLMError("search refused")
        return "Plain."
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "gemini_generate", fake)
    assert chatbot.ai_complete("sys", "today's gold price", [], search=True, hedge_after=5, budget=6) == "Plain."


def test_fast_models_skip_retired_and_busy(monkeypatch):
    """Chat uses Flash-Lite first; a retired (404) or out-of-quota (429) model moves on to the next and the one that
    answered is remembered."""
    seen = []

    class R:
        def __init__(self, code, body):
            self.status_code, self._b, self.text = code, body, str(body)

        def json(self):
            return self._b

    def post(url, headers=None, json=None, timeout=None):
        model = url.split("/models/")[1].split(":")[0]
        seen.append(model)
        if model == llm.GEMINI_FAST[0]:
            return R(404, {})
        if model == llm.GEMINI_FAST[1]:
            return R(429, {})
        return R(200, {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})
    monkeypatch.delenv("GEMINI_CHAT_MODEL", raising=False)
    monkeypatch.setattr(llm.requests, "post", post)
    llm._working_model.clear()
    assert llm.gemini_generate([{"role": "user", "parts": [{"text": "hi"}]}], key="k2", fast=True) == "OK"
    assert seen == llm.GEMINI_FAST[:3] and "lite" in seen[0]
    seen.clear()
    llm.gemini_generate([{"role": "user", "parts": [{"text": "hi"}]}], key="k2", fast=True)
    assert seen == [llm.GEMINI_FAST[2]]
