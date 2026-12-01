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
    assert "Reply in Tamil" in seen["system"] and "ONLY the FACTS" in seen["system"]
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
