"""The translated list values must cover exactly the fixed lists the server sends, in every language."""
import json
from pathlib import Path

import main

VALS = Path(__file__).resolve().parent.parent / "frontend_src" / "i18n_values"
LANGS = ["ta", "hi", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "ur"]


def test_value_lists_match_server():
    en = json.loads((VALS / "en.json").read_text(encoding="utf-8"))
    server = set(main.GRIEVANCE_CATEGORIES + main.DECISIONS + main.IMPL_STATUSES + main.CAMP_TYPES + main.AGENDA_SUBJECTS)
    server |= {h["name"] for h in main.HELPLINES} | {s["by"] for s in main.WOMEN_SCHEMES} | {s["what"] for s in main.WOMEN_SCHEMES}
    assert server <= set(en), sorted(server - set(en))


def test_every_language_has_every_value():
    n = len(json.loads((VALS / "en.json").read_text(encoding="utf-8")))
    for code in LANGS:
        tr = json.loads((VALS / f"{code}.json").read_text(encoding="utf-8"))
        assert len(tr) == n and all(isinstance(x, str) and x.strip() for x in tr), code
