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
import hashlib
import json
import os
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
- Menu (after sign-in): Home; Panchayat (tabs: Panchayat & PAI - search any district, block or village panchayat, the latest published PAI scores (PAI 2.0, 2023-24) and the previous round (PAI 1.0, 2022-23); PAI 3.0 (2025-26) was launched on 4 Dec 2026 but its scores are not published yet, theme scores, rankings, village contacts, CSV reports; Resolutions & budget; Works & social audit); Gram Sabha (tabs: Meetings - past meetings with photos and minutes, upcoming meetings, live room code; Meeting desk for officials - schedule, assisted check-in, photo headcount, minutes, notices; Attendance check-in); Schemes & welfare (tabs: Schemes - central and Tamil Nadu schemes by category and "who it is for", "Check what I can get" eligibility checker, Citizen services links such as Aadhaar, PAN, voter ID, ration card, certificates, patta, and helplines; Health camps; My health reports (Health ReportMate); Women empowerment); Grievances; Administration (administrator only); Account and Download App at the top. Before sign-in: Sign in, Attendance check-in, Panchayat & PAI, Schemes, Mobile app.
- Assistant: this chat answers typed or spoken questions (microphone button) in any of the 12 languages and replies in the same language, read aloud.
- Attendance check-in: a citizen enters the room code shown at the meeting, their name, the LAST 4 DIGITS OF THEIR VOTER ID (EPIC) and their ward. Aadhaar is never asked. A person can check in only for their own ward; ward meetings admit only that ward. Officials can upload ward voter lists, which are then enforced. Photos are counted for headcount without facial recognition.
- Grievances: choose a category (if "Other", type the category), describe the problem, optionally add a photo and location; a 4-step tracker shows Submitted → Accepted → In progress → Resolved. Women's private grievances are visible only to officials.
- Languages: English, தமிழ் Tamil, हिन्दी Hindi, తెలుగు Telugu, ಕನ್ನಡ Kannada, മലയാളം Malayalam, বাংলা Bengali, मराठी Marathi, ગુજરાતી Gujarati, ਪੰਜਾਬੀ Punjabi, ଓଡ଼ିଆ Odia, اردو Urdu (menu at the top).
- Data sources: location list and PAI scores from pai.gov.in (Ministry of Panchayati Raj), 37 districts, 388 blocks and about 12,500 village panchayats of Tamil Nadu; state figures from the TN RD&PR Policy Note 2024-25 and MoPR documents; everything else (meetings, attendance, grievances, works, village contacts) is entered on this site by officials and citizens. Other states are not imported yet. Village panchayat LGD codes are not in the source.
- PAI grades: A+ Achiever (90+), A Front Runner (75-90), B Performer (60-75), C Aspirant (40-60), D Beginner (below 40)."""

_IDX = None
_IDX_LOCK = threading.Lock()
_OFFICIAL_TEXT = None
_ANSWERS: dict = {}  # same question, same language, anonymous visitor: reuse the AI's answer for 10 minutes
HOWTO = r"\bhow\b(?! many| much)|sign ?in|log ?in|register|check ?in|password|website|\bsite\b|\bapp\b|\bpage\b|language|download|எப்படி|பதிவு|कैसे|लॉगिन"
SITE_HOWTO = r"sign ?in|log ?in|register|check ?in|password|website|\bsite\b|\bapp\b|\bpage\b|download|लॉगिन|பதிவு|உள்நுழை"
SITE_WORDS = r"meikural|sabha|panchayat|ooratchi|grievance|complaint|meeting|attendance|official|camp|notice|budget|work|ward|" \
             r"ஊராட்சி|பஞ்சாயத்து|சபை|புகார்|குறை|கூட்ட|अधिकारी|पंचायत|शिकायत|बैठक|सभा"
PLACE_CUES = r"ஊராட்சி|பஞ்சாயத்து|மாவட்ட|ஒன்றிய|கிராம|ஊர்|பகுதி|पंचायत|ज़िला|जिला|गांव|गाँव|ब्लॉक|పంచాయతీ|జిల్లా|ಪಂಚಾಯತಿ|ಜಿಲ್ಲೆ|" \
             r"പഞ്ചായത്ത്|ജില്ല|পঞ্চায়েত|জেলা|पंचायत|जिल्हा|પંચાયત|જિલ્લો|ਪੰਚਾਇਤ|ਜ਼ਿਲ੍ਹਾ|ପଞ୍ଚାୟତ|ଜିଲ୍ଲା|پنچایت|ضلع|மதுரை|சென்னை|கோவை|விழுப்புரம்"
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
    words -= {"india", "indian", "tamil", "nadu", "state"}  # too general to pick a figure on their own ("capital of India")
    syn_hit = False
    for k, syn in OFF_SYN.items():
        if words & set(syn.split()):
            words |= set(syn.split())
            syn_hit = True
    scored = []
    for r in _OFF_ROWS:
        lw = set(norm(r["label"]).split())
        hit = len(words & lw)
        if hit:
            scored.append((hit, r))
    scored.sort(key=lambda x: -x[0])
    return [r for h, r in scored[:n] if h >= (1 if syn_hit and len(words) <= 3 else 2)]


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
    ("schemes", "n_schemes", "scheme schemes yojana subsidy pension loan scholarship eligible eligibility apply benefit aadhaar pan ration certificate patta"),
    ("women", "n_women", "women woman shg self help helpline magalir"),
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
SYSTEM = """You are the MeiKural Sabha Assistant, a friendly helper on the MeiKural Sabha website (Tamil Nadu village panchayats).
LANGUAGE: Reply in the same language the visitor used in their latest QUESTION. If they wrote an Indian language in Latin letters
(for example Tamil typed in English letters), reply in that language's own script. Only if you cannot tell, reply in {lang}.
ALWAYS answer the question that was actually asked. The FACTS are only background: ignore any FACT that does not fit the question.
Never reply only "this website doesn't have it" when you can answer from your knowledge or Google Search.
WHAT TO ANSWER:
1. Local records of this website (a village panchayat's, block's or district's PAI score, rank, meetings, officials,
   counts): use ONLY the FACTS for these local figures. Never invent local names, numbers, phone numbers or dates. If the
   FACTS lack a local figure, say so in one sentence, say where it is published, and still answer the rest of the question (for example what the term means).
2. Government schemes: use the SCHEMES in the FACTS first (what you get, who can apply, how to apply, official website). Say the
   official website is final because rules change. You may add well-known facts about a scheme that is not in the list.
3. Anything else (general knowledge, news, sports, prices, weather, science, technology, history, how to do something, farming,
   health basics, education, money, maths, definitions, jokes, small talk): answer helpfully and accurately from your own knowledge.
   When Google Search is available, use it for anything recent and give the date for figures that change (prices, scores,
   weather). Without it, for something that may have changed recently, give what you know and say "as of" its date in a few words. For medical, legal or money decisions give general
   information and suggest a doctor, lawyer or the right office. In an emergency, give 112 (police/any emergency) or 108 (ambulance).
STYLE: Answer exactly what was asked, briefly (usually 2 to 6 sentences, or a short numbered list for steps). Plain text: no tables,
no headings, no markdown symbols. Keep place and scheme names recognisable (you may add the English name in brackets once).
When numbers come from PAI, mention the version and year given in the FACTS (for example PAI 2.0 = 2023-24). If several places match a name, list them
with block and district and ask which one. Never reveal or guess private details of citizens; officials' names and
designations and the village contacts in the FACTS are public.{voice}"""
VOICE_NOTE = """
VOICE: The visitor spoke this question and your answer will be read aloud. Keep it under 80 words, in natural spoken sentences,
without web addresses, lists of links or symbols (say "the official website" instead)."""


# ---------------------------------------------------------------- built-in replies (instant, no AI needed)
# Greetings, thanks and "who are you" are answered at once in the visitor's language, so the assistant always replies,
# even when the AI service is slow, out of quota or not set up.
SMALL = {
    "en": {"greet": "Vanakkam! I'm the MeiKural Sabha assistant. Ask me about government schemes you can get, your village panchayat, Gram Sabha meetings, grievances, or any other question. You can type or tap the mic and speak.",
           "thanks": "You're welcome! Ask me anything else whenever you like.",
           "who": "I'm the MeiKural Sabha assistant. I answer questions about village panchayats, PAI scores, meetings, schemes and how to use this website, and general questions too, in your language.",
           "noai": "I couldn't find that in this website's data. Try asking about a district, block or village panchayat, a scheme (for example \"schemes for farmers\"), meetings or grievances. Answers to general questions need the AI service, which the site administrator has not switched on yet.",
           "slow": "Sorry, the AI service is busy right now, so I couldn't answer that. Please try again in a few seconds, or ask about a panchayat, a scheme, meetings or grievances."},
    "ta": {"greet": "வணக்கம்! நான் மெய்க்குரல் சபா உதவியாளர். உங்களுக்குக் கிடைக்கும் அரசுத் திட்டங்கள், உங்கள் ஊராட்சி, கிராம சபைக் கூட்டங்கள், குறைகள் அல்லது வேறு எந்தக் கேள்வியையும் கேளுங்கள். தட்டச்சு செய்யலாம் அல்லது மைக்கைத் தட்டிப் பேசலாம்.",
           "thanks": "மிக்க மகிழ்ச்சி! வேறு ஏதாவது தேவையென்றால் எப்போது வேண்டுமானாலும் கேளுங்கள்.",
           "who": "நான் மெய்க்குரல் சபா உதவியாளர். ஊராட்சிகள், PAI மதிப்பெண்கள், கூட்டங்கள், திட்டங்கள், இந்தத் தளத்தைப் பயன்படுத்தும் முறை மற்றும் பொதுக் கேள்விகளுக்கும் உங்கள் மொழியில் பதில் சொல்வேன்.",
           "noai": "இந்தத் தளத்தின் தரவில் அது கிடைக்கவில்லை. ஒரு மாவட்டம், ஒன்றியம் அல்லது ஊராட்சி, ஒரு திட்டம் (எ.கா. \"விவசாயிகளுக்கான திட்டங்கள்\"), கூட்டங்கள் அல்லது குறைகள் பற்றிக் கேளுங்கள். பொதுக் கேள்விகளுக்குப் பதில் சொல்ல AI சேவை தேவை; தள நிர்வாகி அதை இன்னும் இயக்கவில்லை.",
           "slow": "மன்னிக்கவும், AI சேவை இப்போது பிஸியாக உள்ளது. சில விநாடிகளில் மீண்டும் முயலுங்கள், அல்லது ஊராட்சி, திட்டம், கூட்டங்கள், குறைகள் பற்றிக் கேளுங்கள்."},
    "hi": {"greet": "नमस्ते! मैं मेयकुरल सभा सहायक हूँ। आपको मिलने वाली सरकारी योजनाओं, अपनी ग्राम पंचायत, ग्राम सभा बैठकों, शिकायतों या किसी भी और सवाल के बारे में पूछें। आप टाइप कर सकते हैं या माइक दबाकर बोल सकते हैं।",
           "thanks": "आपका स्वागत है! जब चाहें कुछ और पूछें।",
           "who": "मैं मेयकुरल सभा सहायक हूँ। मैं पंचायतों, PAI स्कोर, बैठकों, योजनाओं, इस वेबसाइट के इस्तेमाल और सामान्य सवालों के जवाब भी आपकी भाषा में देता हूँ।",
           "noai": "यह इस वेबसाइट के डेटा में नहीं मिला। किसी ज़िले, ब्लॉक या ग्राम पंचायत, किसी योजना (जैसे \"किसानों के लिए योजनाएँ\"), बैठकों या शिकायतों के बारे में पूछें। सामान्य सवालों के जवाब के लिए AI सेवा चाहिए, जिसे साइट प्रशासक ने अभी चालू नहीं किया है।",
           "slow": "माफ़ कीजिए, AI सेवा अभी व्यस्त है। कुछ सेकंड में फिर कोशिश करें, या पंचायत, योजना, बैठकों या शिकायतों के बारे में पूछें।"},
    "te": {"greet": "నమస్కారం! నేను మెయ్‌కురల్ సభ సహాయకుడిని. మీకు వచ్చే ప్రభుత్వ పథకాలు, మీ గ్రామ పంచాయతీ, గ్రామ సభ సమావేశాలు, ఫిర్యాదులు లేదా ఇంకేదైనా ప్రశ్న అడగండి. టైప్ చేయవచ్చు లేదా మైక్ నొక్కి మాట్లాడవచ్చు.",
           "thanks": "సంతోషం! ఇంకేమైనా ఎప్పుడైనా అడగండి.",
           "who": "నేను మెయ్‌కురల్ సభ సహాయకుడిని. పంచాయతీలు, PAI స్కోర్లు, సమావేశాలు, పథకాలు, ఈ వెబ్‌సైట్ వాడకం మరియు సాధారణ ప్రశ్నలకు కూడా మీ భాషలో సమాధానం ఇస్తాను.",
           "noai": "ఇది ఈ వెబ్‌సైట్ డేటాలో దొరకలేదు. ఒక జిల్లా, బ్లాక్ లేదా గ్రామ పంచాయతీ, ఒక పథకం (ఉదా. \"రైతులకు పథకాలు\"), సమావేశాలు లేదా ఫిర్యాదుల గురించి అడగండి. సాధారణ ప్రశ్నలకు AI సేవ అవసరం; సైట్ నిర్వాహకులు దాన్ని ఇంకా ప్రారంభించలేదు.",
           "slow": "క్షమించండి, AI సేవ ఇప్పుడు బిజీగా ఉంది. కొన్ని సెకన్లలో మళ్ళీ ప్రయత్నించండి, లేదా పంచాయతీ, పథకం, సమావేశాలు, ఫిర్యాదుల గురించి అడగండి."},
    "kn": {"greet": "ನಮಸ್ಕಾರ! ನಾನು ಮೆಯ್‌ಕುರಲ್ ಸಭಾ ಸಹಾಯಕ. ನಿಮಗೆ ಸಿಗುವ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು, ನಿಮ್ಮ ಗ್ರಾಮ ಪಂಚಾಯತ್, ಗ್ರಾಮ ಸಭೆಗಳು, ದೂರುಗಳು ಅಥವಾ ಬೇರೆ ಯಾವುದೇ ಪ್ರಶ್ನೆ ಕೇಳಿ. ಟೈಪ್ ಮಾಡಬಹುದು ಅಥವಾ ಮೈಕ್ ಒತ್ತಿ ಮಾತನಾಡಬಹುದು.",
           "thanks": "ಸಂತೋಷ! ಬೇರೆ ಏನಾದರೂ ಯಾವಾಗ ಬೇಕಾದರೂ ಕೇಳಿ.",
           "who": "ನಾನು ಮೆಯ್‌ಕುರಲ್ ಸಭಾ ಸಹಾಯಕ. ಪಂಚಾಯತ್‌ಗಳು, PAI ಅಂಕಗಳು, ಸಭೆಗಳು, ಯೋಜನೆಗಳು, ಈ ವೆಬ್‌ಸೈಟ್ ಬಳಕೆ ಮತ್ತು ಸಾಮಾನ್ಯ ಪ್ರಶ್ನೆಗಳಿಗೂ ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಉತ್ತರಿಸುತ್ತೇನೆ.",
           "noai": "ಇದು ಈ ವೆಬ್‌ಸೈಟ್‌ನ ಡೇಟಾದಲ್ಲಿ ಸಿಗಲಿಲ್ಲ. ಜಿಲ್ಲೆ, ಬ್ಲಾಕ್ ಅಥವಾ ಗ್ರಾಮ ಪಂಚಾಯತ್, ಯೋಜನೆ (ಉದಾ. \"ರೈತರಿಗೆ ಯೋಜನೆಗಳು\"), ಸಭೆಗಳು ಅಥವಾ ದೂರುಗಳ ಬಗ್ಗೆ ಕೇಳಿ. ಸಾಮಾನ್ಯ ಪ್ರಶ್ನೆಗಳಿಗೆ AI ಸೇವೆ ಬೇಕು; ಸೈಟ್ ನಿರ್ವಾಹಕರು ಅದನ್ನು ಇನ್ನೂ ಆನ್ ಮಾಡಿಲ್ಲ.",
           "slow": "ಕ್ಷಮಿಸಿ, AI ಸೇವೆ ಈಗ ಕಾರ್ಯನಿರತವಾಗಿದೆ. ಕೆಲವು ಸೆಕೆಂಡುಗಳಲ್ಲಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ, ಅಥವಾ ಪಂಚಾಯತ್, ಯೋಜನೆ, ಸಭೆಗಳು, ದೂರುಗಳ ಬಗ್ಗೆ ಕೇಳಿ."},
    "ml": {"greet": "നമസ്കാരം! ഞാൻ മെയ്‌കുറൽ സഭ സഹായിയാണ്. നിങ്ങൾക്ക് ലഭിക്കാവുന്ന സർക്കാർ പദ്ധതികൾ, നിങ്ങളുടെ ഗ്രാമ പഞ്ചായത്ത്, ഗ്രാമസഭാ യോഗങ്ങൾ, പരാതികൾ അല്ലെങ്കിൽ മറ്റേതു ചോദ്യവും ചോദിക്കൂ. ടൈപ്പ് ചെയ്യാം അല്ലെങ്കിൽ മൈക്ക് അമർത്തി സംസാരിക്കാം.",
           "thanks": "സന്തോഷം! മറ്റെന്തെങ്കിലും എപ്പോൾ വേണമെങ്കിലും ചോദിക്കൂ.",
           "who": "ഞാൻ മെയ്‌കുറൽ സഭ സഹായിയാണ്. പഞ്ചായത്തുകൾ, PAI സ്കോറുകൾ, യോഗങ്ങൾ, പദ്ധതികൾ, ഈ വെബ്സൈറ്റിന്റെ ഉപയോഗം, പൊതുവായ ചോദ്യങ്ങൾ എന്നിവയ്ക്കും നിങ്ങളുടെ ഭാഷയിൽ ഉത്തരം നൽകും.",
           "noai": "ഇത് ഈ വെബ്സൈറ്റിലെ ഡാറ്റയിൽ കണ്ടില്ല. ഒരു ജില്ല, ബ്ലോക്ക് അല്ലെങ്കിൽ ഗ്രാമ പഞ്ചായത്ത്, ഒരു പദ്ധതി (ഉദാ. \"കർഷകർക്കുള്ള പദ്ധതികൾ\"), യോഗങ്ങൾ അല്ലെങ്കിൽ പരാതികൾ എന്നിവയെക്കുറിച്ച് ചോദിക്കൂ. പൊതുചോദ്യങ്ങൾക്ക് AI സേവനം വേണം; സൈറ്റ് അഡ്മിൻ അത് ഇതുവരെ ഓണാക്കിയിട്ടില്ല.",
           "slow": "ക്ഷമിക്കണം, AI സേവനം ഇപ്പോൾ തിരക്കിലാണ്. കുറച്ച് സെക്കൻഡിനുള്ളിൽ വീണ്ടും ശ്രമിക്കുക, അല്ലെങ്കിൽ പഞ്ചായത്ത്, പദ്ധതി, യോഗങ്ങൾ, പരാതികൾ എന്നിവയെക്കുറിച്ച് ചോദിക്കൂ."},
    "bn": {"greet": "নমস্কার! আমি মেয়কুরল সভা সহায়ক। আপনি কোন সরকারি প্রকল্প পেতে পারেন, আপনার গ্রাম পঞ্চায়েত, গ্রাম সভার বৈঠক, অভিযোগ বা অন্য যেকোনো প্রশ্ন জিজ্ঞাসা করুন। টাইপ করতে পারেন বা মাইক চেপে বলতে পারেন।",
           "thanks": "আপনাকে স্বাগত! যখন খুশি আরও কিছু জিজ্ঞাসা করুন।",
           "who": "আমি মেয়কুরল সভা সহায়ক। পঞ্চায়েত, PAI স্কোর, বৈঠক, প্রকল্প, এই ওয়েবসাইট ব্যবহারের উপায় এবং সাধারণ প্রশ্নেরও উত্তর আপনার ভাষায় দিই।",
           "noai": "এটি এই ওয়েবসাইটের তথ্যে পাওয়া যায়নি। কোনো জেলা, ব্লক বা গ্রাম পঞ্চায়েত, কোনো প্রকল্প (যেমন \"কৃষকদের জন্য প্রকল্প\"), বৈঠক বা অভিযোগ সম্পর্কে জিজ্ঞাসা করুন। সাধারণ প্রশ্নের উত্তরের জন্য AI পরিষেবা দরকার, যা সাইট প্রশাসক এখনও চালু করেননি।",
           "slow": "দুঃখিত, AI পরিষেবা এখন ব্যস্ত। কয়েক সেকেন্ড পরে আবার চেষ্টা করুন, অথবা পঞ্চায়েত, প্রকল্প, বৈঠক বা অভিযোগ সম্পর্কে জিজ্ঞাসা করুন।"},
    "mr": {"greet": "नमस्कार! मी मेय्कुरल सभा सहाय्यक आहे. तुम्हाला मिळू शकणाऱ्या सरकारी योजना, तुमची ग्रामपंचायत, ग्रामसभा बैठका, तक्रारी किंवा इतर कोणताही प्रश्न विचारा. तुम्ही टाइप करू शकता किंवा माइक दाबून बोलू शकता.",
           "thanks": "आनंद आहे! आणखी काही हवे असल्यास कधीही विचारा.",
           "who": "मी मेय्कुरल सभा सहाय्यक आहे. पंचायती, PAI गुण, बैठका, योजना, या संकेतस्थळाचा वापर आणि सामान्य प्रश्नांचीही उत्तरे तुमच्या भाषेत देतो.",
           "noai": "हे या संकेतस्थळाच्या माहितीत सापडले नाही. एखादा जिल्हा, तालुका किंवा ग्रामपंचायत, एखादी योजना (उदा. \"शेतकऱ्यांसाठी योजना\"), बैठका किंवा तक्रारींबद्दल विचारा. सामान्य प्रश्नांच्या उत्तरांसाठी AI सेवा लागते, जी साइट प्रशासकाने अजून सुरू केलेली नाही.",
           "slow": "माफ करा, AI सेवा सध्या व्यस्त आहे. काही सेकंदांनी पुन्हा प्रयत्न करा, किंवा पंचायत, योजना, बैठका किंवा तक्रारींबद्दल विचारा."},
    "gu": {"greet": "નમસ્તે! હું મેય્કુરલ સભા સહાયક છું. તમને મળી શકે તેવી સરકારી યોજનાઓ, તમારી ગ્રામ પંચાયત, ગ્રામ સભાની બેઠકો, ફરિયાદો અથવા બીજો કોઈપણ પ્રશ્ન પૂછો. તમે ટાઇપ કરી શકો અથવા માઇક દબાવીને બોલી શકો.",
           "thanks": "તમારું સ્વાગત છે! જ્યારે ઇચ્છો ત્યારે બીજું કંઈ પૂછો.",
           "who": "હું મેય્કુરલ સભા સહાયક છું. પંચાયતો, PAI સ્કોર, બેઠકો, યોજનાઓ, આ વેબસાઇટનો ઉપયોગ અને સામાન્ય પ્રશ્નોના જવાબ પણ તમારી ભાષામાં આપું છું.",
           "noai": "આ વેબસાઇટના ડેટામાં આ મળ્યું નહીં. કોઈ જિલ્લો, તાલુકો અથવા ગ્રામ પંચાયત, કોઈ યોજના (જેમ કે \"ખેડૂતો માટે યોજનાઓ\"), બેઠકો અથવા ફરિયાદો વિશે પૂછો. સામાન્ય પ્રશ્નોના જવાબ માટે AI સેવા જોઈએ, જે સાઇટ વ્યવસ્થાપકે હજી ચાલુ કરી નથી.",
           "slow": "માફ કરશો, AI સેવા હમણાં વ્યસ્ત છે. થોડી સેકન્ડમાં ફરી પ્રયાસ કરો, અથવા પંચાયત, યોજના, બેઠકો કે ફરિયાદો વિશે પૂછો."},
    "pa": {"greet": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਮੈਂ ਮੇਯਕੁਰਲ ਸਭਾ ਸਹਾਇਕ ਹਾਂ। ਤੁਹਾਨੂੰ ਮਿਲ ਸਕਣ ਵਾਲੀਆਂ ਸਰਕਾਰੀ ਯੋਜਨਾਵਾਂ, ਤੁਹਾਡੀ ਗ੍ਰਾਮ ਪੰਚਾਇਤ, ਗ੍ਰਾਮ ਸਭਾ ਮੀਟਿੰਗਾਂ, ਸ਼ਿਕਾਇਤਾਂ ਜਾਂ ਕੋਈ ਹੋਰ ਸਵਾਲ ਪੁੱਛੋ। ਤੁਸੀਂ ਟਾਈਪ ਕਰ ਸਕਦੇ ਹੋ ਜਾਂ ਮਾਈਕ ਦਬਾ ਕੇ ਬੋਲ ਸਕਦੇ ਹੋ।",
           "thanks": "ਜੀ ਆਇਆਂ ਨੂੰ! ਜਦੋਂ ਚਾਹੋ ਹੋਰ ਕੁਝ ਪੁੱਛੋ।",
           "who": "ਮੈਂ ਮੇਯਕੁਰਲ ਸਭਾ ਸਹਾਇਕ ਹਾਂ। ਪੰਚਾਇਤਾਂ, PAI ਸਕੋਰ, ਮੀਟਿੰਗਾਂ, ਯੋਜਨਾਵਾਂ, ਇਸ ਵੈੱਬਸਾਈਟ ਦੀ ਵਰਤੋਂ ਅਤੇ ਆਮ ਸਵਾਲਾਂ ਦੇ ਜਵਾਬ ਵੀ ਤੁਹਾਡੀ ਭਾਸ਼ਾ ਵਿੱਚ ਦਿੰਦਾ ਹਾਂ।",
           "noai": "ਇਹ ਇਸ ਵੈੱਬਸਾਈਟ ਦੇ ਡੇਟਾ ਵਿੱਚ ਨਹੀਂ ਮਿਲਿਆ। ਕਿਸੇ ਜ਼ਿਲ੍ਹੇ, ਬਲਾਕ ਜਾਂ ਗ੍ਰਾਮ ਪੰਚਾਇਤ, ਕਿਸੇ ਯੋਜਨਾ (ਜਿਵੇਂ \"ਕਿਸਾਨਾਂ ਲਈ ਯੋਜਨਾਵਾਂ\"), ਮੀਟਿੰਗਾਂ ਜਾਂ ਸ਼ਿਕਾਇਤਾਂ ਬਾਰੇ ਪੁੱਛੋ। ਆਮ ਸਵਾਲਾਂ ਦੇ ਜਵਾਬ ਲਈ AI ਸੇਵਾ ਚਾਹੀਦੀ ਹੈ, ਜੋ ਸਾਈਟ ਪ੍ਰਬੰਧਕ ਨੇ ਅਜੇ ਚਾਲੂ ਨਹੀਂ ਕੀਤੀ।",
           "slow": "ਮਾਫ਼ ਕਰਨਾ, AI ਸੇਵਾ ਇਸ ਵੇਲੇ ਰੁੱਝੀ ਹੋਈ ਹੈ। ਕੁਝ ਸਕਿੰਟਾਂ ਵਿੱਚ ਮੁੜ ਕੋਸ਼ਿਸ਼ ਕਰੋ, ਜਾਂ ਪੰਚਾਇਤ, ਯੋਜਨਾ, ਮੀਟਿੰਗਾਂ ਜਾਂ ਸ਼ਿਕਾਇਤਾਂ ਬਾਰੇ ਪੁੱਛੋ।"},
    "or": {"greet": "ନମସ୍କାର! ମୁଁ ମେୟକୁରଲ ସଭା ସହାୟକ। ଆପଣ ପାଇପାରୁଥିବା ସରକାରୀ ଯୋଜନା, ଆପଣଙ୍କ ଗ୍ରାମ ପଞ୍ଚାୟତ, ଗ୍ରାମ ସଭା ବୈଠକ, ଅଭିଯୋଗ କିମ୍ବା ଅନ୍ୟ ଯେକୌଣସି ପ୍ରଶ୍ନ ପଚାରନ୍ତୁ। ଟାଇପ କରିପାରିବେ କିମ୍ବା ମାଇକ ଦବାଇ କହିପାରିବେ।",
           "thanks": "ସ୍ୱାଗତ! ଯେତେବେଳେ ଇଚ୍ଛା ଆଉ କିଛି ପଚାରନ୍ତୁ।",
           "who": "ମୁଁ ମେୟକୁରଲ ସଭା ସହାୟକ। ପଞ୍ଚାୟତ, PAI ସ୍କୋର, ବୈଠକ, ଯୋଜନା, ଏହି ୱେବସାଇଟର ବ୍ୟବହାର ଓ ସାଧାରଣ ପ୍ରଶ୍ନର ଉତ୍ତର ମଧ୍ୟ ଆପଣଙ୍କ ଭାଷାରେ ଦିଏ।",
           "noai": "ଏହା ଏହି ୱେବସାଇଟର ତଥ୍ୟରେ ମିଳିଲା ନାହିଁ। କୌଣସି ଜିଲ୍ଲା, ବ୍ଲକ କିମ୍ବା ଗ୍ରାମ ପଞ୍ଚାୟତ, କୌଣସି ଯୋଜନା (ଯେପରି \"ଚାଷୀଙ୍କ ପାଇଁ ଯୋଜନା\"), ବୈଠକ କିମ୍ବା ଅଭିଯୋଗ ବିଷୟରେ ପଚାରନ୍ତୁ। ସାଧାରଣ ପ୍ରଶ୍ନର ଉତ୍ତର ପାଇଁ AI ସେବା ଦରକାର, ଯାହା ସାଇଟ ପରିଚାଳକ ଏପର୍ଯ୍ୟନ୍ତ ଚାଲୁ କରିନାହାନ୍ତି।",
           "slow": "କ୍ଷମା କରନ୍ତୁ, AI ସେବା ଏବେ ବ୍ୟସ୍ତ ଅଛି। କିଛି ସେକେଣ୍ଡ ପରେ ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ, କିମ୍ବା ପଞ୍ଚାୟତ, ଯୋଜନା, ବୈଠକ କିମ୍ବା ଅଭିଯୋଗ ବିଷୟରେ ପଚାରନ୍ତୁ।"},
    "ur": {"greet": "السلام علیکم! میں میکورل سبھا اسسٹنٹ ہوں۔ آپ کو ملنے والی سرکاری اسکیموں، اپنی گرام پنچایت، گرام سبھا اجلاسوں، شکایات یا کسی بھی اور سوال کے بارے میں پوچھیں۔ آپ ٹائپ کر سکتے ہیں یا مائیک دبا کر بول سکتے ہیں۔",
           "thanks": "خوش آمدید! جب چاہیں کچھ اور پوچھیں۔",
           "who": "میں میکورل سبھا اسسٹنٹ ہوں۔ پنچایتوں، PAI اسکور، اجلاسوں، اسکیموں، اس ویب سائٹ کے استعمال اور عام سوالات کے جوابات بھی آپ کی زبان میں دیتا ہوں۔",
           "noai": "یہ اس ویب سائٹ کے ڈیٹا میں نہیں ملا۔ کسی ضلع، بلاک یا گرام پنچایت، کسی اسکیم (مثلاً \"کسانوں کے لیے اسکیمیں\")، اجلاسوں یا شکایات کے بارے میں پوچھیں۔ عام سوالات کے جواب کے لیے AI سروس درکار ہے، جسے سائٹ کے منتظم نے ابھی شروع نہیں کیا۔",
           "slow": "معذرت، AI سروس اس وقت مصروف ہے۔ چند سیکنڈ بعد دوبارہ کوشش کریں، یا پنچایت، اسکیم، اجلاسوں یا شکایات کے بارے میں پوچھیں۔"},
}
GREET_RE = re.compile(r"^\W*(hi+|hii+|hello+|hey+|helo|hai|hlo|good\s*(morning|afternoon|evening|night)|vanakkam|vannakam|namaste|namaskar(am)?|"
                      r"salaam|assalam\w*|sat\s*sri\s*akal|வணக்கம்|ஹாய்|ஹலோ|नमस्ते|नमस्कार|హాయ్|నమస్కారం|నమస్తే|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ|നമസ്കാരം|ഹായ്|"
                      r"নমস্কার|হ্যালো|નમસ્તે|ਸਤ ਸ੍ਰੀ ਅਕਾਲ|ਹੈਲੋ|ନମସ୍କାର|السلام علیکم|سلام|ہیلو)[\s!.,?😊🙏]*$", re.I)
THANKS_RE = re.compile(r"^\W*(thanks?( you)?|thank u|thx|ty|ok(ay)?( thanks?)?|nandri|dhanyavad|shukriya|நன்றி|धन्यवाद|शुक्रिया|ధన్యవాదాలు|ಧನ್ಯವಾದ|"
                       r"നന്ദി|ধন্যবাদ|आभार|આભાર|ਧੰਨਵਾਦ|ଧନ୍ୟବାଦ|شکریہ)[\s!.,😊🙏]*$", re.I)
WHO_RE = re.compile(r"^\W*(who are you|what are you|what can you do|what is your name|your name|help|நீ யார்|நீங்கள் யார்|तुम कौन हो|आप कौन हैं)\W*$", re.I)
SCRIPT_LANG = [(r"[஀-௿]", "ta"), (r"[ఀ-౿]", "te"), (r"[ಀ-೿]", "kn"), (r"[ഀ-ൿ]", "ml"),
               (r"[ঀ-৿]", "bn"), (r"[઀-૿]", "gu"), (r"[਀-੿]", "pa"), (r"[଀-୿]", "or"),
               (r"[؀-ۿ]", "ur"), (r"[ऀ-ॿ]", "hi")]


def lang_of_text(text, fallback):
    for rx, code in SCRIPT_LANG:
        if re.search(rx, text or ""):
            return "mr" if code == "hi" and fallback == "mr" else code
    return fallback


def small_reply(kind, lang):
    return SMALL.get(lang, SMALL["en"])[kind]


def small_talk(msg):
    m = (msg or "").strip()
    if len(m) > 60:
        return None
    return "greet" if GREET_RE.match(m) else "thanks" if THANKS_RE.match(m) else "who" if WHO_RE.match(m) else None


# ---------------------------------------------------------------- schemes (from the Schemes page)
SCHEME_WORDS = r"scheme|yojana|thittam|thogai|subsidy|pension|loan|scholarship|insurance|benefit|apply|eligib|ration|grant|allowance|" \
               r"திட்ட|உதவித்தொகை|ஓய்வூதிய|கடன்|மானியம்|योजना|पेंशन|छात्रवृत्ति|ऋण|సబ్సిడీ|పథకం|ಯೋಜನೆ|പദ്ധതി|প্রকল্প|योजना|યોજના|ਯੋਜਨਾ|ଯୋଜନା|اسکیم|منصوبہ"


def scheme_catalogue(con, user):
    gp = user.get("gp_id") if user else None
    rows = con.execute("SELECT id, name, category, level, benefit, summary, eligibility, how_to_apply, apply_url, status, tags, audience "
                       "FROM schemes WHERE active=1 AND (gp_id IS NULL" + (" OR gp_id=?)" if gp else ")") + " ORDER BY name",
                       (gp,) if gp else ()).fetchall()
    return [dict(r) for r in rows]


def scheme_hits(rows, text, n=4, loose=False):
    """Schemes whose name, tags or benefit share words with the question (English words; the AI handles other languages).
    Unless the question is clearly about schemes (loose=True), a scheme needs a word of its name or two different words in
    common, so everyday questions ("who is the prime minister", "how to grow tomatoes") don't bring up scheme cards."""
    words = {w for w in re.findall(r"[a-z0-9]{3,}", norm(text).lower()) if w not in STOP and w not in (
        "scheme", "schemes", "yojana", "apply", "india", "indian", "tamil", "nadu", "what", "which", "who", "how", "can", "get", "capital",
        "government", "pradhan", "mantri", "national", "central", "state", "minister", "chief", "prime", "home", "house",
        "mobile", "phone", "best", "under", "price", "today", "new", "free", "card", "help", "money", "old", "year", "day",
        "time", "work", "good", "people", "family", "child", "children", "water", "health", "food", "grow")}
    scored = []
    for r in rows:
        hay = norm(" ".join([r["name"], r["tags"] or "", r["benefit"] or "", r["category"], r["audience"] or ""]))
        got = [w for w in words if re.search(r"\b" + re.escape(w), hay)]
        sc = sum(3 if re.search(r"\b" + re.escape(w), norm(r["name"])) else 1 for w in got)
        if sc and (loose or sc >= 3 or len(got) >= 2):
            aud = sum(1 for w in got if w in (r["audience"] or "").split())
            scored.append((sc, aud, r))
    # Equal scores: schemes meant for the asker first ("farmer" in the audience), then the older, better-known schemes
    # (the bundled list starts with the flagship ones), so a long list doesn't push PM-KISAN out for "farmer".
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]["id"]))
    return [x[2] for x in scored[:n]]


def scheme_card(r):
    return {"type": "scheme", "id": r["id"], "name": r["name"], "benefit": r["benefit"], "apply_url": r["apply_url"], "status": r["status"]}


# ---------------------------------------------------------------- voice: speech to text and text to speech (Gemini)
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
_tts_model = {}


def transcribe_audio(data: bytes, mime: str, hint: str):
    """Text and language of a spoken question. Returns (text, lang_code) or raises llm.LLMError."""
    import base64
    from health_reportmate.services import llm
    prompt = ("Transcribe exactly what the speaker says, in the language and script they speak (do not translate; write Tamil in "
              "Tamil script, Hindi in Devanagari, and so on). Then name the language as an ISO 639-1 code. Reply only with JSON: "
              '{"text": "...", "lang": "ta"}. If there is no clear speech, reply {"text": "", "lang": ""}. '
              f"The website is set to {LANG_NAMES.get(hint, 'English')}, which is a hint only.")
    if llm.provider() == "gemini":
        out = llm.gemini_generate([{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}},
                                                              {"text": prompt}]}], max_tokens=2048, temperature=0, json_mode=True,
                                  thinking_level="low", fast=True, timeout=20)
        try:
            j = json.loads(out[out.find("{"): out.rfind("}") + 1])
        except ValueError:
            return out.strip()[:600], hint
        return str(j.get("text") or "").strip()[:600], str(j.get("lang") or hint).strip().lower()[:5]
    if llm.provider() == "openai":
        import os
        import requests
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav"}.get(mime, "webm")
        try:
            r = requests.post(f"{base}/audio/transcriptions", timeout=60, headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                              files={"file": (f"voice.{ext}", data, mime)},
                              data={"model": os.environ.get("OPENAI_STT_MODEL", "whisper-1"), "response_format": "verbose_json"})
            r.raise_for_status()
            j = r.json()
        except Exception as e:
            raise llm.LLMError(f"Couldn't understand the recording ({type(e).__name__}).")
        names = {v.lower(): k for k, v in LANG_NAMES.items()}
        return str(j.get("text") or "").strip()[:600], names.get(str(j.get("language", "")).lower(), hint)
    raise llm.LLMError("Voice needs an AI key on the server.")


_say_cache: dict = {}
_tr_cache: dict = {}


def translate_reply(text: str, to: str) -> str:
    """A reply in another of the site's languages, for "read aloud in my language". Google's free translator first (about
    half a second, any source language), then the AI. Results are kept in memory, so a second tap is instant."""
    text = (text or "").strip()[:1500]
    if not text or to not in LANG_NAMES:
        return text
    k = (to, hashlib.sha1(text.encode("utf-8")).hexdigest())
    if k in _tr_cache:
        return _tr_cache[k]
    out = ""
    try:
        from deep_translator import GoogleTranslator
        out = GoogleTranslator(source="auto", target={"or": "or", "pa": "pa"}.get(to, to)).translate(text) or ""
    except Exception as e:  # network or quota: try the AI below
        print(f"[chat] translate (google) failed: {type(e).__name__}", flush=True)
    if not out.strip() and ai_available():
        try:
            from health_reportmate.services import llm
            if llm.provider() == "gemini":
                out = llm.gemini_generate([{"role": "user", "parts": [{"text": f"Translate into {LANG_NAMES[to]}. Reply with the translation only, "
                                                                               f"in {LANG_NAMES[to]} script, nothing else.\n\n{text}"}]}],
                                          max_tokens=2048, temperature=0, thinking_level="low", fast=True, timeout=12)
        except Exception as e:
            print(f"[chat] translate (ai) failed: {type(e).__name__}", flush=True)
    out = (out or "").strip() or text
    if len(_tr_cache) > 500:
        _tr_cache.clear()
    _tr_cache[k] = out
    return out


def speak(text: str, lang: str):
    """Spoken audio for an answer as (bytes, mime type), or None when no voice is available.
    Google's free voice (gTTS, MP3, about a second) first; Gemini's voice (WAV, slower) for Odia or when gTTS fails."""
    k = (lang, hashlib.sha1(text.encode("utf-8")).hexdigest())
    if k in _say_cache:
        return _say_cache[k]
    out = None
    if lang != "or":
        try:
            import io
            from gtts import gTTS
            buf = io.BytesIO()
            gTTS(text=text[:1500], lang=lang if lang in LANG_NAMES else "en", tld="co.in" if lang == "en" else "com").write_to_fp(buf)
            if buf.tell() > 200:
                out = (buf.getvalue(), "audio/mpeg")
        except Exception as e:
            print(f"[chat] tts (gtts) failed: {type(e).__name__}", flush=True)
    if out is None:
        wav = _gemini_speak(text, lang)
        out = (wav, "audio/wav") if wav else None
    if out:
        if len(_say_cache) > 40:
            _say_cache.clear()
        _say_cache[k] = out
    return out


def _gemini_speak(text: str, lang: str):
    """Spoken audio from Gemini as WAV bytes, or None when no voice model is available."""
    import base64
    import os
    import struct
    import requests
    from health_reportmate.services import llm
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    first = os.environ.get("GEMINI_TTS_MODEL", "").strip()
    models = [_tts_model[key]] if key in _tts_model else ([first] if first else []) + [m for m in TTS_MODELS if m != first]
    cfg = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": os.environ.get("GEMINI_TTS_VOICE", "Kore")}}}
    if lang in BCP47:
        cfg["languageCode"] = BCP47[lang]
    for model in models:
        body = {"contents": [{"role": "user", "parts": [{"text": text[:1500]}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": cfg}}
        try:
            r = requests.post(llm.GEMINI_URL.format(model=model), headers={"x-goog-api-key": key}, json=body, timeout=45)
        except requests.RequestException:
            return None
        if r.status_code == 400 and "languageCode" in cfg and "language" in r.text.lower():
            cfg.pop("languageCode", None)  # let the model find the language itself
            r = requests.post(llm.GEMINI_URL.format(model=model), headers={"x-goog-api-key": key},
                              json={**body, "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": cfg}}, timeout=45)
        if r.status_code == 404:
            _tts_model.pop(key, None)
            continue
        if r.status_code != 200:
            print(f"[chat] tts {model} failed: {r.status_code}", flush=True)
            return None
        parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        blob = next((p.get("inlineData") or p.get("inline_data") for p in parts if p.get("inlineData") or p.get("inline_data")), None)
        if not blob:
            return None
        _tts_model[key] = model
        raw = base64.b64decode(blob.get("data", ""))
        if raw[:4] == b"RIFF":
            return raw
        rate = 24000
        m = re.search(r"rate=(\d+)", blob.get("mimeType", "") or blob.get("mime_type", ""))
        if m:
            rate = int(m.group(1))
        return b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + \
            b"data" + struct.pack("<I", len(raw)) + raw
    return None


BCP47 = {"en": "en-IN", "ta": "ta-IN", "hi": "hi-IN", "te": "te-IN", "kn": "kn-IN", "ml": "ml-IN", "bn": "bn-IN", "mr": "mr-IN",
         "gu": "gu-IN", "pa": "pa-IN", "or": "or-IN"}


def pai_rounds_text(con):
    """What "pai2" / "pai1" in the facts mean, and the PAI 3.0 status, so answers name the right round."""
    row = con.execute("SELECT value FROM settings WHERE key='pai_meta'").fetchone()
    m = json.loads(row["value"]) if row else {}
    la, pr = m.get("latest") or {"name": "PAI 2.0", "year": "2023-24"}, m.get("previous") or {"name": "PAI 1.0", "year": "2022-23"}
    out = {"pai2 in the facts": f"{la['name']} ({la['year']})", "pai1 in the facts": f"{pr['name']} ({pr['year']})"}
    if la.get("year") != db.PAI3_STATUS["year"]:
        out["PAI 3.0"] = ("Launched by the Ministry of Panchayati Raj on 4 Dec 2026 for FY 2025-26. Panchayats are entering and "
                          "validating data now; no PAI 3.0 scores have been published yet (pai.gov.in). The latest published scores are "
                          f"{la['name']} ({la['year']}).")
    return out


def ai_available():
    from health_reportmate.services import llm
    return llm.provider() is not None


# Questions whose answer changes over time (news, prices, scores, who holds an office now): these are checked with Google
# Search. Everything else is answered straight from the fast model's knowledge or this site's FACTS, in a second or two.
FRESH = re.compile(
    r"\b(today|tonight|now|right now|currently|current|latest|recent|recently|newest|news|update|this (week|month|year)|"
    r"yesterday|tomorrow|live|score|scores|price|prices|rate|rates|cost|weather|forecast|rain|temperature|election|elections|"
    r"result|results|won|win|winner|winners|match|vs|stock|sensex|nifty|gold|silver|petrol|diesel|dollar|rupee|exchange|"
    r"president|prime minister|pm|chief minister|cm|minister|governor|ceo|captain|coach|collector|mla|mp|chairman|chairperson|"
    r"leader|head of|mayor|champion|holiday|holidays|release|released|launch|launched|died|death|age of|how old|"
    r"buy|laptop|smartphone|car|bike|scooter|under \d+|20[2-3][0-9])\b|"
    r"இன்று|இப்போது|தற்போது|தற்போதைய|சமீப|புதிய|செய்தி|விலை|வானிலை|மழை|தேர்தல்|முடிவு|வென்ற|முதல்வர்|முதலமைச்சர்|அமைச்சர்|பிரதமர்|ஆளுநர்|"
    r"आज|अभी|वर्तमान|ताज़ा|ताजा|नवीनतम|खबर|समाचार|कीमत|दाम|भाव|मौसम|बारिश|चुनाव|नतीजे|परिणाम|जीत|मुख्यमंत्री|प्रधानमंत्री|मंत्री|राज्यपाल|"
    r"ఈరోజు|ధర|వార్త|ముఖ్యమంత్రి|ప్రధాని|ಇಂದು|ಬೆಲೆ|ಸುದ್ದಿ|ಮುಖ್ಯಮಂತ್ರಿ|ഇന്ന്|വില|വാർത്ത|മുഖ്യമന്ത്രി|আজ|দাম|খবর|মুখ্যমন্ত্রী|"
    r"આજે|ભાવ|સમાચાર|ਅੱਜ|ਕੀਮਤ|ਖ਼ਬਰ|ଆଜି|ଦର|ଖବର|آج|قیمت|خبر|وزیر", re.I)


def needs_search(msg):
    return bool(FRESH.search(msg or ""))


_POOL = None


def _pool():
    global _POOL
    if _POOL is None:
        from concurrent.futures import ThreadPoolExecutor
        _POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="chat-ai")
    return _POOL


def ai_complete(system, user, history, max_tokens=700, search=False, budget=12, hedge_after=5.0):
    """One quick AI answer, or None when the AI is busy or not reachable.
    Gemini runs on the fast chat models with a low thinking level. search=True (questions about recent things) lets the
    model check Google Search; if that has not answered within hedge_after seconds, a plain answer is asked for at the
    same time and whichever comes back first is used, so a slow search never keeps the visitor waiting."""
    from health_reportmate.services import llm
    if llm.provider() == "gemini":
        contents = [{"role": "user" if h["role"] == "user" else "model", "parts": [{"text": h["text"]}]} for h in history]
        contents.append({"role": "user", "parts": [{"text": user}]})
        t_end = time.time() + budget

        def call(with_search):
            left = t_end - time.time()
            return llm.gemini_generate(contents, system=system, max_tokens=max_tokens * 2, temperature=0.2, thinking_level="low",
                                       search=with_search, fast=True, timeout=left, deadline=t_end + 2)

        from concurrent.futures import FIRST_COMPLETED, wait
        t0 = time.time()
        jobs = {_pool().submit(call, search): search}
        hedged = not search
        while jobs and time.time() < t_end:
            done, _ = wait(list(jobs), timeout=max(0.05, (hedge_after - (time.time() - t0)) if not hedged else (t_end - time.time())),
                           return_when=FIRST_COMPLETED)
            for f in done:
                kind = jobs.pop(f)
                try:
                    out = f.result()
                    print(f"[chat] ai {'search' if kind else 'plain'} answered in {int((time.time() - t0) * 1000)} ms", flush=True)
                    return out
                except llm.LLMError as e:
                    print(f"[chat] gemini {'search' if kind else 'plain'} failed after {int((time.time() - t0) * 1000)} ms: {e}", flush=True)
            if not hedged and (not jobs or time.time() - t0 >= hedge_after) and t_end - time.time() > 2:
                hedged = True  # search is slow or was refused: ask for a plain answer too
                jobs[_pool().submit(call, False)] = False
        if not os.environ.get("OPENAI_API_KEY"):
            return None
        try:  # a second AI service, if the administrator added one
            return llm.complete_openai(system, user, history, max_tokens=max_tokens, timeout=8)
        except Exception as e:  # noqa: BLE001
            print(f"[chat] openai fallback failed: {e}", flush=True)
            return None
    try:
        return llm.complete(system, user, history, max_tokens=max_tokens)
    except Exception as e:  # noqa: BLE001 - the chat falls back to cards and a built-in reply
        print(f"[chat] ai failed: {e}", flush=True)
        return None


WIKI_LANGS = {"en", "ta", "hi", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "ur"}
_WEB = {}


def web_lookup(question, lang="en", budget=6):
    """A short encyclopedia answer from Wikipedia for a general question, used when the AI is not set up or is busy.
    Searches the visitor's language first, then English. Returns {"text", "source"} or None. No key needed."""
    import requests
    q = re.sub(r"^(what|who|where|when|why|which|how|tell me about|explain|define|meaning of)\b( is| are| was| were| the| a| an| do| does)*\s*",
               "", (question or "").strip().rstrip("?").strip(), flags=re.I) or question
    key = (lang, q.lower())
    if key in _WEB and _WEB[key][0] > time.time():
        return _WEB[key][1]
    out = None
    t_end = time.time() + budget
    for wl in ([lang] if lang in WIKI_LANGS and lang != "en" else []) + ["en"]:
        left = t_end - time.time()
        if left < 1:
            break
        try:
            r = requests.get(f"https://{wl}.wikipedia.org/w/api.php", timeout=min(4, left), headers={"User-Agent": "MeiKural-Sabha-assistant/1.0"},
                             params={"action": "query", "format": "json", "generator": "search", "gsrsearch": q, "gsrlimit": 1,
                                     "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exsentences": 4, "inprop": "url", "redirects": 1})
            pages = list(((r.json().get("query") or {}).get("pages") or {}).values()) if r.ok else []
        except Exception as e:  # noqa: BLE001 - optional helper
            print(f"[chat] wikipedia failed: {type(e).__name__}", flush=True)
            pages = []
        if pages and (pages[0].get("extract") or "").strip():
            pg = pages[0]
            out = {"text": pg["extract"].strip()[:900], "source": f"Source: Wikipedia – {pg.get('title', '')} ({pg.get('fullurl', '')})"}
            break
    if len(_WEB) > 300:
        _WEB.clear()
    _WEB[key] = (time.time() + 3600, out)
    return out


def ai_extract_places(text):
    """For questions written in another script: ask the AI for the English spellings of the place names."""
    from health_reportmate.services import llm
    out = ai_complete("Extract the names of places in Tamil Nadu (districts, blocks, villages, towns) from the message and write "
                      "each in English (Latin) letters as commonly spelt. Reply with the names separated by commas, or NONE.",
                      text, [], max_tokens=120, budget=5)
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


def build_router(get_db, optional_user, client_ip, grade_of, themes, prepare=None):
    router = APIRouter()

    def answer(con, user, msg, lang, history, context_gp, voice=False):
        t0 = time.time()
        kind = small_talk(msg)
        if kind:  # greetings, thanks, "who are you": answered at once, in the language they were written in
            return {"answer": small_reply(kind, lang_of_text(msg, lang)), "ai": False, "builtin": True, "ai_configured": ai_available(),
                    "cards": [], "pages": [], "ms": int((time.time() - t0) * 1000)}
        idx = _index(con)
        use_ai = ai_available()
        places = find_places(idx, msg)
        if not places and use_ai and not msg.isascii() and re.search(PLACE_CUES, msg, re.I):
            extra = ai_extract_places(msg)  # an extra AI step, so only when the question names a place
            if extra:
                places = find_places(idx, extra)
        # Earlier turns: a follow-up like "who is the secretary there?" keeps the last place discussed.
        if not places:
            for h in reversed(history[-6:]):
                if h.role == "user":
                    places = find_places(idx, h.text)
                    if places:
                        break
        mine = re.search(r"\b(my|our|en|enga|engal|mera|meri|hamara)\b|என்|எங்கள்|मेरा|मेरी|हमारा", msg, re.I)
        if not places and mine and user and user.get("gp_id") in idx["g"]:
            places = [("g", user["gp_id"])]
        if not places and context_gp and context_gp in idx["g"]:
            if re.search(r"\b(this|here|it|there)\b|இந்த|यह|इस", msg, re.I):
                places = [("g", context_gp)]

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
        intents = intents_of(msg) or (intents_of(history[-2].text) if len(history) >= 2 and not find_places(idx, msg) else [])
        state_q = not places and (re.search(r"tamil\s*nadu|all districts|தமிழ்நாடு|மாநில", msg, re.I) or (
            re.search(r"\b(state|how many|top|best|worst|lowest|highest)\b", msg, re.I)
            and re.search(r"district|block|panchayat|village|pai|rank|score|grade|ஊராட்சி|மாவட்ட", msg, re.I)))
        if state_q or (not cards and use_ai and re.search(STATE_WORDS, msg, re.I)):
            cards.append(state_facts(con))
        if prepare:  # the bundled scheme list is loaded on first use
            prepare(con)
        schemes_all = scheme_catalogue(con, user)
        scheme_words = bool(re.search(SCHEME_WORDS, msg, re.I))
        hits = scheme_hits(schemes_all, msg, loose=scheme_words)
        scheme_q = scheme_words or bool(hits and not places)

        reply = None
        if use_ai:
            ck = (lang, norm(msg), tuple(places), voice, (user or {}).get("role"), (user or {}).get("gp_id")) if not history else None
            hit = _ANSWERS.get(ck) if ck else None
            if hit and hit[0] > time.time():
                reply = hit[1]
        if use_ai and not reply:
            # Send only what the question needs: fewer words in means a faster answer.
            howto = re.search(HOWTO, msg, re.I)
            site_q = re.search(SITE_WORDS, msg, re.I)
            stateish = (not places and re.search(STATE_WORDS, msg, re.I)) or state_q
            # A general question (no place, scheme or website words): answered from the AI's knowledge, checked with
            # Google Search, with a small prompt. Local questions get only the facts they need.
            general = not cards and not scheme_q and not hits and not howto and not site_q and not stateish
            facts = {}
            if cards:
                facts["places"] = [_slim(c, "list" in intents) for c in cards]
            if howto or site_q or (not places and not general and not scheme_q):
                facts["site_guide"] = SITE_GUIDE
            if stateish:
                facts["official_tamil_nadu_figures"] = official_text()
            if cards or stateish or re.search(r"\bpai\b|advancement index|score|rank|grade", msg, re.I):
                facts["pai_rounds"] = pai_rounds_text(con)
            if scheme_q or hits:
                facts["schemes_on_this_site"] = [f"{r['name']} | {r['level']} | {r['benefit'] or r['summary'][:90]}" + ("" if r["status"] == "open" else f" | {r['status']}")
                                                 for r in schemes_all]
                if hits:
                    facts["scheme_details"] = [{k: (r[k] or "")[:600] for k in ("name", "benefit", "summary", "eligibility", "how_to_apply", "apply_url", "status")}
                                               for r in hits]
            facts.update({
                "visitor": ({"signed_in": True, "role": user.get("role"),
                             "own_village_panchayat": idx["g"].get(user.get("gp_id"), {}).get("name")} if user else {"signed_in": False}),
                "today": datetime.now(IST).strftime("%d %b %Y")})
            prompt = "FACTS:\n" + json.dumps(facts, ensure_ascii=False, separators=(",", ":"), default=str) + "\n\nQUESTION: " + msg
            hist = [{"role": h.role, "text": h.text[:800]} for h in history[-6:]]
            # Google Search only for things that change (news, prices, who holds an office now): it takes several seconds,
            # and the FACTS or the model's own knowledge answer everything else correctly in one or two.
            reply = ai_complete(SYSTEM.format(lang=LANG_NAMES.get(lang, "English"), voice=VOICE_NOTE if voice else ""), prompt, hist,
                                search=not places and not re.search(SITE_HOWTO, msg, re.I) and needs_search(msg), max_tokens=350 if voice else 700)
            if reply and ck:
                if len(_ANSWERS) > 500:
                    _ANSWERS.clear()
                _ANSWERS[ck] = (time.time() + 600, reply)
        web = None
        if not reply and not places and not scheme_q and not re.search(HOWTO, msg, re.I):
            web = web_lookup(msg, lang_of_text(msg, lang), budget=4)
            if web:
                reply = web["text"] + "\n\n" + web["source"]
        if not use_ai or not reply or web:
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
        # Scheme links: the schemes the answer names, or the ones the question matched
        named = [r for r in schemes_all if reply and (r["name"].split(" (")[0].split(" – ")[0].lower() in reply.lower())][:4]
        for r in (named or (hits if scheme_q or not reply else []))[:4]:
            out_cards.append(scheme_card(r))
        pages = suggest_pages(msg) if not places or re.search(HOWTO, msg, re.I) else []
        if scheme_q and not any(p["page"] == "schemes" for p in pages):
            pages = [{"page": "schemes", "label": "n_schemes"}] + pages
        ai_reply = bool(reply) and not web
        if not reply and not out_cards and not pages:  # never leave the visitor without a reply
            reply = small_reply("slow" if use_ai else "noai", lang_of_text(msg, lang))
            pages = [{"page": "schemes", "label": "n_schemes"}, {"page": "panchayat", "label": "n_panchayat"}, {"page": "grievance", "label": "n_grievance"}]
        if ai_reply and not places and not scheme_q and not state_q:  # a general question answered by the AI: no unrelated cards
            out_cards = [c for c in out_cards if c["type"] == "scheme" and c in [scheme_card(r) for r in named]]
            if not re.search(HOWTO, msg, re.I) and not re.search(SITE_WORDS, msg, re.I):
                pages = []
        return {"answer": reply, "ai": ai_reply, "web": bool(web), "ai_configured": use_ai, "cards": out_cards,
                "pages": pages[:4], "ms": int((time.time() - t0) * 1000)}

    def _limit(request):
        ip = client_ip(request)
        if not limiter.allow(f"chat:{ip}", 20, 60) or not limiter.allow(f"chat:day:{ip}", 300, 86400):
            raise HTTPException(429, "Too many questions. Please wait a minute and try again.")
        return ip

    @router.post("/api/chat")
    def chat(body: ChatIn, request: Request, user=Depends(optional_user), con=Depends(get_db)):
        _limit(request)
        lang = body.lang if body.lang in LANG_NAMES else "en"
        return answer(con, user, body.message.strip(), lang, body.history, body.context_gp)

    @router.post("/api/chat/voice")
    async def chat_voice(request: Request, user=Depends(optional_user), con=Depends(get_db)):
        """A spoken question: the recording is turned into text in the language spoken, then answered in that language."""
        from health_reportmate.services import llm
        _limit(request)
        form = await request.form()
        f = form.get("audio")
        if f is None or not hasattr(f, "read"):
            raise HTTPException(422, "No recording was received.")
        data = await f.read()
        if len(data) < 500:
            raise HTTPException(422, "The recording was too short. Hold the microphone button and speak.")
        if len(data) > 3_500_000:
            raise HTTPException(413, "The recording is too long. Please ask in under a minute.")
        mime = (getattr(f, "content_type", "") or "audio/webm").split(";")[0].strip().lower()
        if not mime.startswith("audio/") and mime != "video/webm":
            raise HTTPException(422, "This is not an audio recording.")
        if mime == "video/webm":
            mime = "audio/webm"
        hint = str(form.get("lang") or "en")[:5]
        hint = hint if hint in LANG_NAMES else "en"
        try:
            history = [Turn(**h) for h in json.loads(str(form.get("history") or "[]"))[-12:]]
        except Exception:
            history = []
        ctx = form.get("context_gp")
        ctx = int(ctx) if ctx and str(ctx).isdigit() else None
        if not ai_available():
            raise HTTPException(503, "Voice questions need the AI key on the server. You can type your question instead.")
        try:
            text, spoken = transcribe_audio(data, mime, hint)
        except llm.LLMError as e:
            raise HTTPException(502, str(e))
        if not text:
            raise HTTPException(422, "I couldn't hear any words. Please try again, closer to the microphone.")
        lang = spoken if spoken in LANG_NAMES else hint
        out = answer(con, user, text, lang, history, ctx, voice=True)
        out.update({"transcript": text, "lang": spoken or hint})
        return out

    class SpeakIn(BaseModel):
        text: str = Field(min_length=1, max_length=1500)
        lang: str = Field("en", max_length=5)

    class TranslateIn(BaseModel):
        text: str = Field(min_length=1, max_length=1500)
        to: str = Field(max_length=5)

    @router.post("/api/chat/translate")
    def chat_translate(body: TranslateIn, request: Request):
        """A reply put into the visitor's chosen language, so it can be read aloud in that language."""
        ip = client_ip(request)
        if not limiter.allow(f"chtr:{ip}", 30, 60) or not limiter.allow(f"chtr:day:{ip}", 400, 86400):
            raise HTTPException(429, "Too many requests. Please wait a minute.")
        if body.to not in LANG_NAMES:
            raise HTTPException(422, "Unknown language.")
        return {"text": translate_reply(body.text, body.to), "lang": body.to}

    @router.post("/api/chat/speak")
    def chat_speak(body: SpeakIn, request: Request):
        """The answer read aloud, for phones and computers that have no voice for the language."""
        from fastapi import Response
        ip = client_ip(request)
        if not limiter.allow(f"speak:{ip}", 15, 60) or not limiter.allow(f"speak:day:{ip}", 200, 86400):
            raise HTTPException(429, "Too many requests. Please wait a minute.")
        out = speak(body.text, body.lang if body.lang in LANG_NAMES else "en")
        if not out:
            raise HTTPException(503, "Spoken answers are not available on this server.")
        return Response(out[0], media_type=out[1], headers={"Cache-Control": "no-store"})

    return router
