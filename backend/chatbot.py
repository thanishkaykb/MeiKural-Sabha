"""Site assistant: the round chat button on every page (POST /api/chat).

Answers questions about the portal and about Tamil Nadu's districts, blocks and village panchayats using ONLY the data
this site holds: the PAI directory (pai.gov.in), the official figures in data/official_tn.json, details entered by
Panchayat officials, and counts of meetings, grievances and works recorded here. Nothing is made up:

  1. Retrieval (no AI, a few milliseconds): place names in the question are matched against the directory (exact,
     then spelling-tolerant), and the matching facts are collected from the database.
  2. If an AI key is set (GEMINI_API_KEY, or OPENAI_API_KEY; the same keys Health ReportMate uses), the AI writes a
     short answer in the visitor's language from those facts alone. Without a key, or if the AI fails, the page
     shows the same facts as cards with translated labels, so the assistant still works.

Privacy: citizens' personal data (names, phones, voter IDs, grievance texts, check-ins) never leaves the database
through this endpoint. Only aggregate counts, officials' names and designations, and the village details that
officials publish on the Panchayat page are used.
"""
import difflib
import json
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import db
from security import limiter

IST = timezone(timedelta(hours=5, minutes=30))
LANG_NAMES = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu", "kn": "Kannada", "ml": "Malayalam",
              "bn": "Bengali", "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi", "or": "Odia", "ur": "Urdu"}
OFFICIAL = Path(__file__).resolve().parent / "data" / "official_tn.json"

# Common spellings people type that differ from the PAI directory's spelling.
ALIASES = {
    "trichy": "Tiruchirappalli", "tiruchi": "Tiruchirappalli", "tiruchirapalli": "Tiruchirappalli", "thiruchirappalli": "Tiruchirappalli",
    "tuticorin": "Thoothukkudi", "thoothukudi": "Thoothukkudi", "tuticurin": "Thoothukkudi",
    "nilgiris": "The Nilgiris", "ooty": "The Nilgiris", "kanchipuram": "Kancheepuram", "kanchi": "Kancheepuram",
    "kanyakumari": "Kanniyakumari", "nagercoil": "Kanniyakumari", "villupuram": "Viluppuram", "vilupuram": "Viluppuram",
    "tiruvallur": "Thiruvallur", "tiruvarur": "Thiruvarur", "pudukottai": "Pudukkottai", "sivagangai": "Sivaganga",
    "tirupattur": "Tirupathur", "tiruppathur": "Tirupathur", "tirupur": "Tiruppur", "thiruvannamalai": "Tiruvannamalai",
    "kovai": "Coimbatore", "tanjore": "Thanjavur", "ramnad": "Ramanathapuram", "kallakurchi": "Kallakurichi",
    "tirunelvelli": "Tirunelveli", "nellai": "Tirunelveli", "dindugul": "Dindigul", "mayiladudurai": "Mayiladuthurai",
}
# District names in Tamil script, so Tamil questions find the place even without an AI key.
TA_DISTRICTS = {
    "அரியலூர்": "Ariyalur", "செங்கல்பட்டு": "Chengalpattu", "கோயம்புத்தூர்": "Coimbatore", "கோவை": "Coimbatore",
    "கடலூர்": "Cuddalore", "தருமபுரி": "Dharmapuri", "தர்மபுரி": "Dharmapuri", "திண்டுக்கல்": "Dindigul", "ஈரோடு": "Erode",
    "கள்ளக்குறிச்சி": "Kallakurichi", "காஞ்சிபுரம்": "Kancheepuram", "கன்னியாகுமரி": "Kanniyakumari", "கரூர்": "Karur",
    "கிருஷ்ணகிரி": "Krishnagiri", "மதுரை": "Madurai", "மயிலாடுதுறை": "Mayiladuthurai", "நாகப்பட்டினம்": "Nagapattinam",
    "நாமக்கல்": "Namakkal", "பெரம்பலூர்": "Perambalur", "புதுக்கோட்டை": "Pudukkottai", "இராமநாதபுரம்": "Ramanathapuram",
    "ராமநாதபுரம்": "Ramanathapuram", "இராணிப்பேட்டை": "Ranipet", "ராணிப்பேட்டை": "Ranipet", "சேலம்": "Salem",
    "சிவகங்கை": "Sivaganga", "தென்காசி": "Tenkasi", "தஞ்சாவூர்": "Thanjavur", "தஞ்சை": "Thanjavur", "நீலகிரி": "The Nilgiris",
    "தேனி": "Theni", "திருவள்ளூர்": "Thiruvallur", "திருவாரூர்": "Thiruvarur", "தூத்துக்குடி": "Thoothukkudi",
    "திருச்சிராப்பள்ளி": "Tiruchirappalli", "திருச்சி": "Tiruchirappalli", "திருநெல்வேலி": "Tirunelveli", "நெல்லை": "Tirunelveli",
    "திருப்பத்தூர்": "Tirupathur", "திருப்பூர்": "Tiruppur", "திருவண்ணாமலை": "Tiruvannamalai", "வேலூர்": "Vellore",
    "விழுப்புரம்": "Viluppuram", "விருதுநகர்": "Virudhunagar",
}
STOP = set("""a an the of in on at to for from and or is are was were be been what which who whom whose where when how why
tell me about give show list please my our your this that there here district districts block blocks village villages
panchayat panchayats gram grama sabha ward wards taluk union state tamil nadu people officials official score pai
rank grade best top worst many much number count details info information near""".split())

SITE_GUIDE = """ABOUT THIS WEBSITE (MeiKural Sabha, an independent citizen platform; not a government website):
- Purpose: citizen-verified Gram Sabha meetings and Panchayat governance for Tamil Nadu village panchayats (PAI Theme 8, Good Governance).
- Sign in: with a mobile number or email address and a password ("Sign in" page). There is no Google sign-in. Citizens register themselves and choose their village panchayat; Panchayat officials get their account from the site administrator only (Administration → Add official) and must change the temporary password at first sign-in.
- Pages: Home; Panchayat & PAI (search any district, block or village panchayat, PAI 2.0 2023-24 and PAI 1.0 2022-23 scores, theme scores, rankings, village contacts, downloadable CSV reports); Gram Sabha (meetings of your panchayat, agenda, minutes, live room code while a meeting runs); Attendance check-in; Resolutions & budget; Works & social audit; Grievances; Health camps (with Health ReportMate, private medical reports explained in simple words); Women empowerment (schemes, helplines, Self-Help Groups); Mobile app (installable); Account; officials also have Meeting desk and Verification calls; the administrator has Administration.
- Attendance check-in: a citizen enters the room code shown at the meeting, their name, the LAST 4 DIGITS OF THEIR VOTER ID (EPIC) and their ward. Aadhaar is never asked. A person can check in only for their own ward; ward meetings admit only that ward. Officials can upload ward voter lists, which are then enforced. Photos are counted for headcount without facial recognition.
- Grievances: choose a category (if "Other", type the category), describe the problem, optionally add a photo and location; a 4-step tracker shows Submitted → Accepted → In progress → Resolved. Women's private grievances are visible only to officials.
- Languages: English, தமிழ் Tamil, हिन्दी Hindi, తెలుగు Telugu, ಕನ್ನಡ Kannada, മലയാളം Malayalam, বাংলা Bengali, मराठी Marathi, ગુજરાતી Gujarati, ਪੰਜਾਬੀ Punjabi, ଓଡ଼ିଆ Odia, اردو Urdu (menu at the top).
- Data sources: location list and PAI scores from pai.gov.in (Ministry of Panchayati Raj), 37 districts, 388 blocks and about 12,500 village panchayats of Tamil Nadu; state figures from the TN RD&PR Policy Note 2024-25 and MoPR documents; everything else (meetings, attendance, grievances, works, village contacts) is entered on this site by officials and citizens. Other states are not imported yet. Village panchayat LGD codes are not in the source.
- PAI grades: A+ Achiever (90+), A Front Runner (75-90), B Performer (60-75), C Aspirant (40-60), D Beginner (below 40)."""

_IDX = None
_IDX_LOCK = threading.Lock()
_OFFICIAL_TEXT = None
_NO_THINKING = True
_ANSWERS: dict = {}  # same question, same language, anonymous visitor: reuse the AI's answer for 10 minutes
HOWTO = r"\bhow\b(?! many| much)|sign ?in|log ?in|register|check ?in|password|website|\bsite\b|\bapp\b|\bpage\b|language|download|எப்படி|பதிவு|कैसे|लॉगिन"
STATE_WORDS = r"tamil\s*nadu|state|mgnreg|wage|finance|fund|grant|devolution|women rep|reservation|gram sabhas? (held|conducted)|தமிழ்நாடு|மாநில"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"[^0-9a-z\u0080-￿]+", " ", s).strip()


def squash(s: str) -> str:
    return norm(s).replace(" ", "")


def _index(con):
    """Every district, block and village panchayat name, keyed without spaces. Built once per process (~50 ms)."""
    global _IDX
    if _IDX is not None:
        return _IDX
    with _IDX_LOCK:
        if _IDX is not None:
            return _IDX
        rows = con.execute("SELECT id, name, block, block_id, district, district_id FROM gps").fetchall()
        dists, blocks, gps, keys = {}, {}, {}, {}
        for r in rows:
            dists.setdefault(r["district_id"], {"id": r["district_id"], "name": r["district"]})
            blocks.setdefault(r["block_id"], {"id": r["block_id"], "name": r["block"], "district_id": r["district_id"], "district": r["district"]})
            gps[r["id"]] = {"id": r["id"], "name": r["name"], "block_id": r["block_id"], "district_id": r["district_id"]}
        for d in dists.values():
            keys.setdefault(squash(d["name"]), []).append(("d", d["id"]))
        by_name = {d["name"]: d["id"] for d in dists.values()}
        for a, n in list(ALIASES.items()) + list(TA_DISTRICTS.items()):
            if n in by_name:
                keys.setdefault(squash(a), []).append(("d", by_name[n]))
        for b in blocks.values():
            keys.setdefault(squash(b["name"]), []).append(("b", b["id"]))
        for g in gps.values():
            keys.setdefault(squash(g["name"]), []).append(("g", g["id"]))
        if rows:
            _IDX = {"d": dists, "b": blocks, "g": gps, "keys": keys,
                    "names_db": sorted({squash(x["name"]) for x in list(dists.values()) + list(blocks.values())} | set(ALIASES)),
                    "names_g": sorted({squash(g["name"]) for g in gps.values()})}
        return _IDX or {"d": {}, "b": {}, "g": {}, "keys": {}, "names_db": [], "names_g": []}


def find_places(idx, text: str):
    """Place mentions in the question: longest exact name first, then close spellings. Returns [(kind, id)]."""
    toks = norm(text).split()
    used, hits = [False] * len(toks), []  # hits: (first word, last word + 1, candidates)
    for n in (4, 3, 2, 1):
        for i in range(len(toks) - n + 1):
            if any(used[i:i + n]):
                continue
            key = "".join(toks[i:i + n])
            if len(key) < 3 or (n == 1 and toks[i] in STOP):
                continue
            if key in idx["keys"]:
                hits.append((i, i + n, idx["keys"][key]))
                for j in range(i, i + n):
                    used[j] = True
    for i, w in enumerate(toks):  # Tamil adds endings to names ("மதுரையில்" = in Madurai)
        if not used[i] and not w.isascii():
            for a in TA_DISTRICTS:
                if w.startswith(squash(a)):
                    hits.append((i, i + 1, idx["keys"][squash(a)]))
                    used[i] = True
                    break
    if not hits:  # spelling-tolerant pass on the words that are left
        for i, w in enumerate(toks):
            if w in STOP or len(w) < 5 or not w.isascii():
                continue
            m = difflib.get_close_matches(w, idx["names_db"], 1, 0.84) or difflib.get_close_matches(w, idx["names_g"], 1, 0.88)
            if m and idx["keys"].get(m[0]):
                hits.append((i, i + 1, idx["keys"][m[0]]))
    hits.sort()
    wants_gp = re.search(r"\b(village|villages|panchayat|ஊராட்சி|கிராமம்|गांव|पंचायत)\b", text, re.I)

    def preferred(h):
        """How a name reads on its own: district > block > village, unless the next word says otherwise."""
        start, end, c = h
        nxt = toks[end] if end < len(toks) else ""
        by = {k: [p for p in c if p[0] == k] for k in "dbg"}
        if nxt in ("block", "union", "blocks", "ஒன்றியம்") and by["b"]:
            return by["b"]
        if nxt in ("village", "panchayat", "gp", "ஊராட்சி") and by["g"]:
            return by["g"]
        if by["d"]:
            return by["d"]
        if by["b"] and not (wants_gp and by["g"] and len(hits) == 1):
            return by["b"]
        return by["g"]

    prefs = [preferred(h) for h in hits]
    out = []
    for n, (h, pref) in enumerate(zip(hits, prefs)):
        chosen = pref
        if pref and pref[0][0] != "d":  # "Nallur in Tiruppur": keep the readings inside a place named elsewhere
            ds = {i for m, q in enumerate(prefs) if m != n for k, i in q if k == "d"}
            bs = {i for m, q in enumerate(prefs) if m != n for k, i in q if k == "b"}
            inner = [p for p in h[2] if p[0] == "b" and idx["b"][p[1]]["district_id"] in ds
                     or p[0] == "g" and (idx["g"][p[1]]["district_id"] in ds or idx["g"][p[1]]["block_id"] in bs)]
            if inner and (ds or bs):
                chosen = [p for p in inner if p[0] == "g"] if wants_gp and any(p[0] == "g" for p in inner) else inner
        for p in chosen:
            if p not in out:
                out.append(p)
    # Drop a district/block that only served to locate a more specific place.
    spec = [p for p in out if p[0] in ("b", "g")]
    out = [p for p in out if not (
        p[0] == "d" and any((idx["b"][i]["district_id"] if k == "b" else idx["g"][i]["district_id"]) == p[1] for k, i in spec)
        or p[0] == "b" and any(idx["g"][i]["block_id"] == p[1] for k, i in spec if k == "g"))]
    return out[:12]


# ---------------------------------------------------------------- facts from the database
def _themes(raw, themes):
    if not raw:
        return None
    return {themes[i]: s for i, (s, _g) in enumerate(json.loads(raw)) if s is not None}


def _ist(ts):
    return datetime.fromtimestamp(ts, IST).strftime("%d %b %Y, %I:%M %p IST")


def gp_facts(con, gid, grade_of, themes):
    g = con.execute("SELECT * FROM gps WHERE id=?", (gid,)).fetchone()
    if not g:
        return None
    rank = {}
    if g["pai2"] is not None:
        for key, where, args in [("block", "block_id=?", (g["block_id"],)), ("district", "district_id=?", (g["district_id"],)), ("state", "1=1", ())]:
            r = con.execute(f"SELECT SUM(CASE WHEN pai2 > ? THEN 1 ELSE 0 END) above, COUNT(pai2) n FROM gps WHERE {where}",
                            (g["pai2"],) + args).fetchone()
            rank[key] = {"rank": int(r["above"] or 0) + 1, "of": int(r["n"] or 0)}
    info = con.execute("SELECT * FROM gp_info WHERE gp_id=?", (gid,)).fetchone()
    info = {k: info[k] for k in ("head_title", "head_name", "head_phone", "secretary_name", "secretary_phone", "email", "office_address",
                                 "office_hours", "lgd_code", "population", "households", "wards") if info[k] not in (None, "")} if info else {}
    now = time.time()
    officials = [dict(r) for r in con.execute("SELECT name, designation FROM users WHERE gp_id=? AND role='official' AND active=1 ORDER BY name", (gid,))]
    m = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN ends_at < ? THEN 1 ELSE 0 END) held FROM meetings WHERE gp_id=?", (now, gid)).fetchone()
    up = [{"title": r["title"], "kind": r["kind"], "when": _ist(r["starts_at"]), "venue": r["venue"], "ward": r["ward"] or None}
          for r in con.execute("SELECT title, kind, starts_at, venue, ward FROM meetings WHERE gp_id=? AND ends_at >= ? ORDER BY starts_at LIMIT 3", (gid, now))]
    last = con.execute("SELECT m.title, m.starts_at, (SELECT COUNT(*) FROM checkins c WHERE c.meeting_id=m.id) att FROM meetings m "
                       "WHERE m.gp_id=? AND m.ends_at < ? ORDER BY m.starts_at DESC LIMIT 1", (gid, now)).fetchone()
    gr = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) res FROM grievances WHERE gp_id=?", (gid,)).fetchone()
    wk = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN status='Completed' THEN 1 ELSE 0 END) done, SUM(sanctioned) sanc, SUM(spent) spent "
                     "FROM works WHERE gp_id=?", (gid,)).fetchone()
    camps = [{"title": r["title"], "type": r["camp_type"], "when": _ist(r["starts_at"]), "venue": r["venue"]}
             for r in con.execute("SELECT title, camp_type, starts_at, venue FROM camps WHERE gp_id=? AND cancelled=0 AND ends_at >= ? "
                                  "ORDER BY starts_at LIMIT 3", (gid, now))]
    citizens = con.execute("SELECT COUNT(*) FROM users WHERE gp_id=? AND role='citizen' AND active=1 AND deleted_at IS NULL", (gid,)).fetchone()[0]
    shg = con.execute("SELECT COUNT(*) n, SUM(members) mem FROM shgs WHERE gp_id=?", (gid,)).fetchone()
    res = con.execute("SELECT COUNT(*) FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE m.gp_id=?", (gid,)).fetchone()[0]
    gd = grade_of(g["pai2"])
    return {"type": "gp", "id": g["id"], "name": g["name"], "block": g["block"], "block_id": g["block_id"],
            "district": g["district"], "district_id": g["district_id"],
            "pai2": g["pai2"], "grade": gd["grade"] if gd else None, "grade_label": gd["label"] if gd else None,
            "pai1": g["pai1"], "rank": rank, "themes_pai2": _themes(g["pai2_themes"], themes), "info": info,
            "officials": officials, "registered_citizens": int(citizens),
            "meetings": {"recorded": int(m["n"] or 0), "held": int(m["held"] or 0), "upcoming": up,
                         "last": {"title": last["title"], "when": _ist(last["starts_at"]), "attendance_checkins": int(last["att"])} if last else None},
            "resolutions": int(res), "grievances": {"total": int(gr["n"] or 0), "resolved": int(gr["res"] or 0)},
            "works": {"total": int(wk["n"] or 0), "completed": int(wk["done"] or 0), "sanctioned_rs": wk["sanc"], "spent_rs": wk["spent"]},
            "upcoming_camps": camps, "shgs": {"groups": int(shg["n"] or 0), "members": int(shg["mem"] or 0)}}


def _top(con, where, args, n=5, worst=False):
    rows = con.execute(f"SELECT id, name, block, pai2 FROM gps WHERE {where} AND pai2 IS NOT NULL ORDER BY pai2 {'ASC' if worst else 'DESC'}, name LIMIT {n}", args)
    return [{"id": r["id"], "name": r["name"], "block": r["block"], "pai2": r["pai2"]} for r in rows]


def _activity(con, where, args):
    m = con.execute(f"SELECT COUNT(*) FROM meetings WHERE gp_id IN (SELECT id FROM gps WHERE {where})", args).fetchone()[0]
    o = con.execute(f"SELECT COUNT(*) FROM users WHERE role='official' AND active=1 AND gp_id IN (SELECT id FROM gps WHERE {where})", args).fetchone()[0]
    return {"meetings_recorded_here": int(m), "officials_registered_here": int(o)}


def block_facts(con, bid, grade_of):
    r = con.execute("SELECT block, district, district_id, COUNT(*) n, COUNT(pai2) scored, AVG(pai2) avg2, AVG(pai1) avg1 FROM gps "
                    "WHERE block_id=? GROUP BY block, district, district_id", (bid,)).fetchone()
    if not r:
        return None
    names = [x["name"] for x in con.execute("SELECT name FROM gps WHERE block_id=? ORDER BY name", (bid,))]
    grades = {}
    for x in con.execute("SELECT pai2 FROM gps WHERE block_id=? AND pai2 IS NOT NULL", (bid,)):
        k = grade_of(x["pai2"])["grade"]
        grades[k] = grades.get(k, 0) + 1
    return {"type": "block", "id": bid, "name": r["block"], "district": r["district"], "district_id": r["district_id"],
            "village_panchayats": int(r["n"]), "scored_pai2": int(r["scored"]),
            "avg_pai2": round(float(r["avg2"]), 2) if r["avg2"] is not None else None,
            "avg_pai1": round(float(r["avg1"]), 2) if r["avg1"] is not None else None, "grade_counts_pai2": grades,
            "top": _top(con, "block_id=?", (bid,)), "bottom": _top(con, "block_id=?", (bid,), 3, True),
            "village_panchayat_names": names, **_activity(con, "block_id=?", (bid,))}


def district_facts(con, did):
    r = con.execute("SELECT district, COUNT(*) n, COUNT(DISTINCT block_id) b, COUNT(pai2) scored, AVG(pai2) avg2, AVG(pai1) avg1 FROM gps "
                    "WHERE district_id=? GROUP BY district", (did,)).fetchone()
    if not r:
        return None
    blocks = [{"id": x["block_id"], "name": x["block"], "village_panchayats": int(x["n"]), "avg_pai2": round(float(x["a"]), 2) if x["a"] is not None else None}
              for x in con.execute("SELECT block_id, block, COUNT(*) n, AVG(pai2) a FROM gps WHERE district_id=? GROUP BY block_id, block ORDER BY block", (did,))]
    return {"type": "district", "id": did, "name": r["district"], "blocks_count": int(r["b"]), "village_panchayats": int(r["n"]),
            "scored_pai2": int(r["scored"]), "avg_pai2": round(float(r["avg2"]), 2) if r["avg2"] is not None else None,
            "avg_pai1": round(float(r["avg1"]), 2) if r["avg1"] is not None else None, "blocks": blocks,
            "top": _top(con, "district_id=?", (did,)), "bottom": _top(con, "district_id=?", (did,), 3, True),
            "gram_sabha_minutes": _sabhasaar(r["district"]), **_activity(con, "district_id=?", (did,))}


def _sabhasaar(district):
    """District-wise Gram Sabha minutes from MoPR's SabhaSaar annexure (official_tn.json)."""
    try:
        d = json.loads(OFFICIAL.read_text(encoding="utf-8"))
        v = d["gram_sabha"]["sabhasaar_districts"].get(district)
        return {**v, "as_on": d["sources"]["sabhasaar"].get("as_on"), "source": d["sources"]["sabhasaar"].get("title")} if v else None
    except Exception:
        return None


def state_facts(con):
    r = con.execute("SELECT COUNT(*) n, COUNT(DISTINCT block_id) b, COUNT(DISTINCT district_id) d, COUNT(pai2) scored, AVG(pai2) a FROM gps").fetchone()
    dists = [{"id": x["district_id"], "name": x["district"], "blocks": int(x["b"]), "village_panchayats": int(x["n"]),
              "avg_pai2": round(float(x["a"]), 2) if x["a"] is not None else None}
             for x in con.execute("SELECT district_id, district, COUNT(DISTINCT block_id) b, COUNT(*) n, AVG(pai2) a FROM gps "
                                  "GROUP BY district_id, district ORDER BY district")]
    return {"type": "state", "name": "Tamil Nadu", "districts_count": int(r["d"]), "blocks_count": int(r["b"]),
            "village_panchayats": int(r["n"]), "scored_pai2": int(r["scored"]),
            "avg_pai2": round(float(r["a"]), 2) if r["a"] is not None else None, "districts": dists,
            "top": _top(con, "1=1", ()), "bottom": _top(con, "1=1", (), 3, True), **_activity(con, "1=1", ())}


def official_items():
    """The state's official figures as (label, value, source title, source url) rows, for questions without a place."""
    try:
        d = json.loads(OFFICIAL.read_text(encoding="utf-8"))
    except Exception:
        return []
    src = d.get("sources", {})
    def row(label, value, key):
        s_ = src.get(key, {})
        return {"label": label, "value": value, "source": s_.get("title", ""), "url": s_.get("url", ""), "as_on": s_.get("as_on", "")}
    out = [row(a, b, d["works"]["src"]) for a, b in d.get("works", {}).get("items", [])]
    out += [row(a, b, d["finance"]["src"]) for a, b in d.get("finance", {}).get("items", [])]
    gs = d.get("gram_sabha", {})
    if gs.get("statutory_dates"):
        out.append(row("Mandatory Grama Sabha meetings a year in Tamil Nadu (dates)",
                       f"{len(gs['statutory_dates'])}: " + ", ".join(f"{n} ({md[3:]}/{md[:2]})" for md, n in gs["statutory_dates"]), gs.get("statutory_src", "policy")))
    if gs.get("sabhasaar_state"):
        st = gs["sabhasaar_state"]
        out.append(row("Village panchayats with Gram Sabha minutes on SabhaSaar", f"{st['with_minutes']:,} of {st['gps']:,}", "sabhasaar"))
    w = d.get("participation", {}).get("women_reps")
    if w:
        out.append(row("Women elected representatives in rural local bodies",
                       f"{w['share_pct']}%: {w['vp_presidents']:,} village panchayat presidents, {w['ward_members']:,} ward members", w["src"]))
    st = d.get("state_stats")
    if st:
        out += [row(a, b, st["src"]) for a, b in st.get("tn", [])]
        out += [row(f"India: {a}", b, st["src"]) for a, b in st.get("india", [])]
        out.append(row("Tamil Nadu rural local body elections", st["election"], st["src"]))
    f15 = d.get("finance", {}).get("fc15_state")
    if f15:
        out.append(row("15th Finance Commission grants to Tamil Nadu rural local bodies, 2020-26",
                       f"₹{f15['total']:,.2f} crore ({f15['share_pct']}% of India); 2024-25: ₹{f15['release_2024_25']:,.2f} crore released of ₹{f15['alloc_2024_25']:,.2f} crore", f15["src"]))
        out.append(row("14th Finance Commission grants to Tamil Nadu panchayats, 2015-20", f"₹{f15['fc14_total']:,.2f} crore ({f15['fc14_share_pct']}% of India)", f15["src"]))
    tn = gs.get("lpgs_tn")
    if tn:
        out.append(row("Why people in Tamil Nadu miss Gram Sabha (national study)",
                       "; ".join(f"{a} {b}%" for a, b, _ in tn["barriers"][:4]), tn["src"]))
        out.append(row("What Tamil Nadu respondents want to improve Gram Sabha participation",
                       "; ".join(f"{a} {b}%" for a, b in tn["measures"][:4]), tn["src"]))
        out.append(row("Cost of a Gram Sabha meeting in Tamil Nadu", tn["cost"], tn["src"]))
    nat = gs.get("lpgs_national")
    if nat:
        out += [row(f"Gram Sabha national study: {a}", f"{b}% of respondents", nat["src"]) for a, b in nat["kpis"]]
        out.append(row("Notice given before Gram Sabha meetings (national study)", "; ".join(f"{a} {b}%" for a, b in nat["notice"]), nat["src"]))
    return out


_OFF_ROWS = None
OFF_SYN = {"wage": "wage salary pay daily coolie", "mgnregs": "mgnrega mgnregs nrega 100 days job card employment",
           "grama sabha": "gram grama sabha meetings dates mandatory", "women": "women woman female reservation"}


def official_matches(text, n=3):
    global _OFF_ROWS
    if _OFF_ROWS is None:
        _OFF_ROWS = official_items()
    words = {w for w in norm(text).split() if len(w) >= 3 and w not in STOP or w in ("sabha", "gram", "grama")}
    for k, syn in OFF_SYN.items():
        if words & set(syn.split()):
            words |= set(syn.split())
    scored = []
    for r in _OFF_ROWS:
        lw = set(norm(r["label"]).split())
        hit = len(words & lw)
        if hit:
            scored.append((hit, r))
    scored.sort(key=lambda x: -x[0])
    return [r for h, r in scored[:n] if h >= (2 if len(words) > 3 else 1)]


def official_text():
    global _OFFICIAL_TEXT
    if _OFFICIAL_TEXT is None:
        try:
            _OFFICIAL_TEXT = json.dumps(json.loads(OFFICIAL.read_text(encoding="utf-8")), ensure_ascii=False, separators=(",", ":"))
        except Exception:
            _OFFICIAL_TEXT = ""
    return _OFFICIAL_TEXT


# ---------------------------------------------------------------- what the question asks for
# Each intent: words in English, Tamil, Hindi (and common romanised Tamil). The card then shows only those facts.
INTENTS = {
    "score": r"\bpai\b|score|grade|rank|ranking|perform|index|மதிப்பெண்|தரம்|தரவரிசை|स्कोर|रैंक|ग्रेड",
    "secretary": r"secretar|\bsecy\b|செயலர்|செயலாளர்|सचिव",
    "head": r"president|\bhead\b|sarpanch|thalaivar|special officer|leader|chairman|தலைவர்|தனி அலுவலர்|सरपंच|प्रधान|मुखिया",
    "officials": r"official|officer|staff|\bwho\b|அலுவலர்|அதிகாரி|யார்|अधिकारी|कौन",
    "contact": r"contact|phone|mobile|call\b|address|office|email|timing|hours|தொலைபேசி|முகவரி|அலுவலகம்|फोन|पता|कार्यालय|संपर्क",
    "population": r"population|households|people|families|மக்கள்தொகை|குடும்ப|जनसंख्या|परिवार",
    "wards": r"\bwards?\b|வார்டு|वार्ड",
    "meetings": r"meeting|sabha|minutes|agenda|கூட்டம்|சபை|बैठक|सभा",
    "grievance": r"grievance|complain|problem|issue|குறை|புகார்|शिकायत",
    "works": r"\bworks?\b|project|mgnrega|scheme|construction|பணி|திட்ட|कार्य|योजना",
    "count_districts": r"how many districts|number of districts|எத்தனை மாவட்ட|कितने (ज़िले|जिले)",
    "count_blocks": r"how many blocks|number of blocks|blocks count|எத்தனை ஒன்றிய|कितने ब्लॉक",
    "count_gps": r"how many (village|panchayat|gp)|number of (village|panchayat)|எத்தனை (ஊராட்சி|கிராம)|कितनी (ग्राम|पंचायत)|कितने गांव",
    "top": r"\btop\b|best|highest|leading|சிறந்த|முதல்|सर्वश्रेष्ठ|सबसे अच्छ|शीर्ष",
    "bottom": r"worst|lowest|poor|bottom|weak|least|குறைந்த|மோசம்|सबसे कम|सबसे खराब",
    "list": r"\blist\b|names|all (the )?(village|panchayat|block)s|which (village|panchayat|block)s?|பட்டியல்|பெயர்கள்|सूची|नाम",
    "average": r"average|\bavg\b|mean|சராசரி|औसत",
}
_INTENT_RE = {k: re.compile(v, re.I) for k, v in INTENTS.items()}
GP_FOCUS = {"score": ["pai", "rank"], "secretary": ["secretary"], "head": ["head"], "officials": ["head", "secretary", "officials"],
            "contact": ["head", "secretary", "office", "email"], "population": ["population", "households"], "wards": ["wards"],
            "meetings": ["meetings", "upcoming", "last"], "grievance": ["grievances"], "works": ["works"]}
AREA_FOCUS = {"count_districts": ["districts_count"], "count_blocks": ["blocks_count"], "count_gps": ["gps"], "top": ["top"], "bottom": ["bottom"], "score": ["average", "top"],
              "average": ["average"], "list": ["list"], "meetings": ["meetings"], "officials": ["officials"]}


def intents_of(text):
    out = [k for k, r in _INTENT_RE.items() if r.search(text)]
    if "officials" in out and ("secretary" in out or "head" in out):
        out.remove("officials")  # "who is the secretary?" asks for the secretary only
    if "score" in out and ("top" in out or "bottom" in out):
        out.remove("score")  # "worst performing panchayat" asks for the bottom list
    return out


def focus_for(card, intents):
    table = GP_FOCUS if card["type"] == "gp" else AREA_FOCUS
    out = []
    for i in intents:
        for f in table.get(i, []):
            if f not in out:
                out.append(f)
    return out


# ---------------------------------------------------------------- pages to suggest when no AI key is set
PAGE_WORDS = [  # (page, nav label key, words)
    ("checkin", "n_checkin", "checkin attendance voter epic room code attend"),
    ("meetings", "n_meetings", "meeting meetings gram sabha agenda minutes mom schedule"),
    ("grievance", "n_grievance", "grievance complaint complain problem issue water road light drainage"),
    ("health", "n_health", "health camp camps medical report reportmate doctor"),
    ("women", "n_women", "women woman shg self help scheme schemes helpline magalir"),
    ("records", "n_records", "resolution resolutions budget fund funds money expenditure"),
    ("works", "n_works", "work works audit social mgnregs construction"),
    ("login", "n_login", "login sign register account password otp email mobile"),
    ("panchayat", "n_panchayat", "pai score rank grade village panchayat district block report csv download"),
    ("app", "n_app", "app install mobile android phone"),
]


def suggest_pages(text):
    words = set(norm(text).replace("check in", "checkin").split())
    out = [{"page": p, "label": k} for p, k, w in PAGE_WORDS if words & set(w.split())]
    return out[:3]


# ---------------------------------------------------------------- AI answer
SYSTEM = """You are the help assistant of the MeiKural Sabha website. Answer the visitor's question using ONLY the FACTS below.
Rules:
- Never invent names, numbers, dates, phone numbers or places. If the FACTS do not contain the answer, say plainly that this website does not have that information yet, and, if useful, which page or official source could have it.
- Answer exactly what was asked and nothing else: if the question asks for one fact (a secretary, a score, a count), give that fact in one or two sentences. Do not describe other facts unless asked. No preamble, no closing offer.
- Reply in {lang}. Keep place names recognisable (you may write them in {lang} script with the English spelling in brackets once).
- When numbers come from PAI, mention the year (PAI 2.0 = 2023-24, PAI 1.0 = 2022-23). "Recorded on this site" figures only cover what officials and citizens entered here.
- Never reveal or guess private details of citizens. Officials' names and designations and the village contacts in the FACTS are public.
- If the question is unrelated to this website, Tamil Nadu panchayats or local governance, say briefly that you can only help with this website and panchayat information.
- If several places match a name, list them (with block and district) and ask which one.
- Plain text only, no markdown tables, no headings."""


def ai_available():
    from health_reportmate.services import llm
    return llm.provider() is not None


def ai_complete(system, user, history, max_tokens=900):
    from health_reportmate.services import llm
    if llm.provider() == "gemini":
        global _NO_THINKING
        contents = [{"role": "user" if h["role"] == "user" else "model", "parts": [{"text": h["text"]}]} for h in history]
        contents.append({"role": "user", "parts": [{"text": user}]})
        if _NO_THINKING:
            try:  # answer straight away: no "thinking" step, which keeps the reply fast
                return llm.gemini_generate(contents, system=system, max_tokens=max_tokens, temperature=0.2, thinking_budget=0)
            except llm.LLMError as e:
                print(f"[chat] gemini without thinking failed: {e}", flush=True)
                if "busy" in str(e) or "limit" in str(e) or "reach" in str(e):
                    return None
                _NO_THINKING = False  # this model insists on thinking: stop asking for it
        try:
            return llm.gemini_generate(contents, system=system, max_tokens=max_tokens * 3, temperature=0.2)
        except llm.LLMError as e:
            print(f"[chat] gemini failed: {e}", flush=True)
            return None
    return llm.complete(system, user, history, max_tokens=max_tokens)


def ai_extract_places(text):
    """For questions written in another script: ask the AI for the English spellings of the place names."""
    from health_reportmate.services import llm
    out = ai_complete("Extract the names of places in Tamil Nadu (districts, blocks, villages, towns) from the message and write "
                      "each in English (Latin) letters as commonly spelt. Reply with the names separated by commas, or NONE.",
                      text, [], max_tokens=120)
    if not out or "NONE" in out.upper()[:6]:
        return ""
    return out.strip()[:300]


def _slim(card, wants_list=False):
    """The facts sent to the AI: everything except ids and long lists it doesn't need."""
    c = {k: v for k, v in card.items() if k not in ("id", "block_id", "district_id")}
    if card["type"] == "block" and not wants_list:
        c.pop("village_panchayat_names", None)
    if card["type"] == "state" and not wants_list:
        c["districts"] = [{"name": d["name"], "village_panchayats": d["village_panchayats"]} for d in c.get("districts", [])]
    if card["type"] == "district" and not wants_list:
        c["blocks"] = [b["name"] for b in c.get("blocks", [])]
    return c


# ---------------------------------------------------------------- API
class Turn(BaseModel):
    role: Literal["user", "bot"]
    text: str = Field(max_length=2000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=600)
    lang: str = Field("en", max_length=5)
    history: List[Turn] = Field(default_factory=list, max_length=12)
    context_gp: Optional[int] = None  # the village open on the visitor's screen, if any


def build_router(get_db, optional_user, client_ip, grade_of, themes):
    router = APIRouter()

    @router.post("/api/chat")
    def chat(body: ChatIn, request: Request, user=Depends(optional_user), con=Depends(get_db)):
        ip = client_ip(request)
        if not limiter.allow(f"chat:{ip}", 20, 60) or not limiter.allow(f"chat:day:{ip}", 300, 86400):
            raise HTTPException(429, "Too many questions. Please wait a minute and try again.")
        t0 = time.time()
        lang = body.lang if body.lang in LANG_NAMES else "en"
        msg = body.message.strip()
        idx = _index(con)
        use_ai = ai_available()
        places = find_places(idx, msg)
        if not places and use_ai and not msg.isascii():
            extra = ai_extract_places(msg)
            if extra:
                places = find_places(idx, extra)
        # Earlier turns: a follow-up like "who is the secretary there?" keeps the last place discussed.
        if not places:
            for h in reversed(body.history[-6:]):
                if h.role == "user":
                    places = find_places(idx, h.text)
                    if places:
                        break
        mine = re.search(r"\b(my|our|en|enga|engal|mera|meri|hamara)\b|என்|எங்கள்|मेरा|मेरी|हमारा", msg, re.I)
        if not places and mine and user and user.get("gp_id") in idx["g"]:
            places = [("g", user["gp_id"])]
        if not places and body.context_gp and body.context_gp in idx["g"]:
            if re.search(r"\b(this|here|it|there)\b|இந்த|यह|इस", msg, re.I):
                places = [("g", body.context_gp)]

        cards, gp_ids = [], [i for k, i in places if k == "g"]
        if len(gp_ids) > 3:  # a common name in many blocks: ask which one
            cards.append({"type": "choices", "name": idx["g"][gp_ids[0]]["name"],
                          "items": [{"id": i, "name": idx["g"][i]["name"], "block": idx["b"][idx["g"][i]["block_id"]]["name"],
                                     "district": idx["d"][idx["g"][i]["district_id"]]["name"]} for i in gp_ids]})
            places = [p for p in places if p[0] != "g"]
        for kind, pid in places[:4]:
            f = (gp_facts(con, pid, grade_of, themes) if kind == "g" else block_facts(con, pid, grade_of) if kind == "b"
                 else district_facts(con, pid))
            if f:
                cards.append(f)
        intents = intents_of(msg) or (intents_of(body.history[-2].text) if len(body.history) >= 2 and not find_places(idx, msg) else [])
        state_q = not places and re.search(r"tamil\s*nadu|state|all districts|how many|top|best|worst|lowest|highest|தமிழ்நாடு|மாநில", msg, re.I)
        if state_q or (not cards and use_ai):
            cards.append(state_facts(con))

        answer = None
        if use_ai:
            ck = (lang, norm(msg), tuple(places)) if not body.history and not user else None
            hit = _ANSWERS.get(ck) if ck else None
            if hit and hit[0] > time.time():
                answer = hit[1]
        if use_ai and not answer:
            # Send only what the question needs: fewer words in means a faster answer.
            howto = not cards or re.search(HOWTO, msg, re.I)
            facts = {"places": [_slim(c, "list" in intents) for c in cards]}
            if howto or not places:
                facts["site_guide"] = SITE_GUIDE
            if (not places and not howto) or re.search(STATE_WORDS, msg, re.I):
                facts["official_tamil_nadu_figures"] = official_text()
            facts.update({
                     "visitor": ({"signed_in": True, "role": user.get("role"),
                                  "own_village_panchayat": idx["g"].get(user.get("gp_id"), {}).get("name")} if user else {"signed_in": False}),
                     "today": datetime.now(IST).strftime("%d %b %Y")})
            prompt = "FACTS:\n" + json.dumps(facts, ensure_ascii=False, separators=(",", ":"), default=str) + "\n\nQUESTION: " + msg
            hist = [{"role": h.role, "text": h.text[:800]} for h in body.history[-6:]]
            answer = ai_complete(SYSTEM.format(lang=LANG_NAMES[lang]), prompt, hist)
            if answer and ck:
                if len(_ANSWERS) > 500:
                    _ANSWERS.clear()
                _ANSWERS[ck] = (time.time() + 600, answer)
        if not use_ai or not answer:
            cards = [c for c in cards if c["type"] != "state" or state_q]
            if not places and not re.search(HOWTO, msg, re.I):
                rows = official_matches(msg)
                if rows:
                    cards.insert(0, {"type": "official", "name": "Tamil Nadu", "items": rows})
        out_cards = []
        for c in cards:  # what the page shows: the cards, minus long lists
            c = dict(c)
            c.pop("themes_pai2", None)
            if c["type"] not in ("choices", "official"):
                c["focus"] = focus_for(c, intents)
            if "list" not in c.get("focus", []):
                c.pop("village_panchayat_names", None)
                if c["type"] == "state":
                    c.pop("districts", None)
            out_cards.append(c)
        pages = suggest_pages(msg) if not places or re.search(HOWTO, msg, re.I) else []
        return {"answer": answer, "ai": bool(answer), "ai_configured": use_ai, "cards": out_cards,
                "pages": pages, "ms": int((time.time() - t0) * 1000)}

    return router
