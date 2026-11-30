"""
Report analysis pipeline (rule-based, works fully offline).

  raw text
    -> section segmentation (Findings / Impression ...)
    -> lab extraction + reference ranges
    -> sentence split -> lexicon lookup -> NegEx/ConText assertion
    -> WHO ultrasound measurement checks
    -> critical-finding flags
    -> plain-language lines + suggestions
"""
import re
from .textproc import split_sections, split_sentences, assertion, severity_in, laterality_in
from .glossary import GLOSSARY, NORMAL_PHRASES, find_terms
from .labs import extract_labs, plain_sentence
from .measurements import check_measurements

DESCRIPTORS = {"increased echogenicity", "hypoechoic", "hyperechoic", "echogenic", "anechoic", "opacity", "opacities", "thickening"}

HEADLINES = {
    0: "Your report looks normal overall.",
    1: "Mostly fine. A few things are worth mentioning at your next doctor visit.",
    2: "Some results need a doctor's review soon.",
    3: "Important: some results may need urgent medical attention. Please contact your doctor today.",
}

MODALITIES = [
    ("Ultrasound", r"ultrasound|ultrasonograph|usg|sonograph|echotexture|echogenic"),
    ("CT scan", r"\bct\b|computed tomography|hounsfield"),
    ("MRI", r"\bmri\b|magnetic resonance|t1|t2 weighted|flair"),
    ("X-ray", r"x-?ray|radiograph|\bcxr\b|pa view|ap view"),
    ("Mammogram", r"mammo|bi-?rads"),
    ("Echo / ECG", r"echocardiograph|ejection fraction|\becg\b"),
]


def detect_modality(text):
    low = text.lower()
    for name, pat in MODALITIES:
        if re.search(pat, low):
            return name
    return ""


def _is_normal_sentence(s):
    low = " " + s.lower() + " "
    return any(re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", low) for p in NORMAL_PHRASES)


def _sentence_line(sentence):
    """Turn one findings sentence into a plain-language line, or None."""
    terms = find_terms(sentence)
    if not terms:
        if _is_normal_sentence(sentence):
            subject = re.split(r"\b(is|are|appears?|shows?|measures?|measuring)\b", sentence, maxsplit=1, flags=re.I)[0].strip(" :.-")
            subject = subject[:60] if subject else "This part"
            return {"source": sentence, "plain": f"{subject}: looks normal.", "level": 0, "terms": []}
        return None
    present, absent, possible = [], [], []
    for term, s, e in terms:
        a = assertion(sentence, s, e)
        (present if a == "present" else absent if a == "absent" else possible).append(term)
    if present and not possible and _is_normal_sentence(sentence) and all(GLOSSARY[t][2] <= 1 for t in present):
        return {"source": sentence, "plain": f"{GLOSSARY[present[0]][0][0].upper() + GLOSSARY[present[0]][0][1:]}: looks normal.", "level": 0, "terms": []}
    sev = severity_in(sentence)
    side = laterality_in(sentence)
    parts, level = [], 0
    for t in present:
        short, meaning, lvl, _ = GLOSSARY[t]
        if lvl == 0 and _is_normal_sentence(sentence):
            continue
        adj = f"{sev} " if sev and lvl > 0 and t not in DESCRIPTORS else ""
        parts.append(f"{adj.capitalize()}{short if adj else short[0].upper() + short[1:]}{(' ' + side) if side and lvl > 0 else ''}: {meaning}")
        eff = lvl
        if sev == "mild" and lvl in (2,) and t not in ("fracture",):
            eff = 1
        level = max(level, eff)
    for t in possible:
        short, meaning, lvl, _ = GLOSSARY[t]
        parts.append(f"Possible {short} (not certain): {meaning} The doctor may order more tests to confirm.")
        level = max(level, min(lvl, 2) if lvl < 3 else 2)
    if absent and not present and not possible:
        names = ", ".join(dict.fromkeys(GLOSSARY[t][0] for t in absent))
        return {"source": sentence, "plain": f"Good news: no sign of {names}.", "level": 0, "terms": [], "negated": absent}
    if not parts:
        return {"source": sentence, "plain": "This part looks normal.", "level": 0, "terms": present}
    return {"source": sentence, "plain": " ".join(parts), "level": level, "terms": present + possible}


def analyze(text: str, sex: str = "*", age=None) -> dict:
    text = text.replace("\r", "")
    sections = split_sections(text)
    labs = extract_labs(text, sex or "*")
    modality = detect_modality(text)

    narrative_src = "\n".join(sections.get(k, "") for k in ("findings", "impression")) or sections.get("body", "")
    # drop lines that are pure lab rows so they aren't double-explained
    narrative_lines = [ln for ln in narrative_src.splitlines() if not re.search(r"\d+(\.\d+)?\s*(mg/dl|g/dl|u/l|%|mmol|/cumm|/µl|/ul|lakhs?)", ln.lower())]
    sentences = split_sentences("\n".join(narrative_lines))

    findings = []
    for s in sentences:
        line = _sentence_line(s)
        if line:
            findings.append(line)
    measures = check_measurements(sentences) if modality in ("Ultrasound", "CT scan", "") else []

    impression_lines = []
    if sections.get("impression"):
        for s in split_sentences(sections["impression"]):
            ln = _sentence_line(s)
            if ln:
                impression_lines.append(ln)

    lab_lines = [{"source": f"{l['name']}: {l['value']:g} {l['unit']}", "plain": plain_sentence(l), "level": l["level"], "lab": l["key"]} for l in labs]
    meas_lines = [{"source": m["source"], "plain": m["plain"], "level": m["level"]} for m in measures if m["level"] > 0]

    explanation = lab_lines + [f for f in findings if f not in impression_lines] + meas_lines
    all_levels = [x["level"] for x in explanation + impression_lines] or [0]
    overall = max(all_levels)

    critical = []
    for l in labs:
        if l["level"] >= 3:
            critical.append(f"{l['name']} is at a level that needs prompt medical attention ({l['value']:g} {l['unit']}).")
    for f in findings + impression_lines:
        if f["level"] >= 3:
            critical.append(f["plain"].split(":")[0] + " was reported.")
    critical = list(dict.fromkeys(critical))

    rtype = "lab" if labs and not findings else "radiology" if findings and not labs else "mixed" if labs else "unknown"
    return {
        "report_type": rtype,
        "modality": modality,
        "overall_level": overall,
        "headline": HEADLINES[overall],
        "sections": {k: v for k, v in sections.items() if k != "body"},
        "labs": labs,
        "measurements": measures,
        "impression": impression_lines,
        "explanation": explanation,
        "critical": critical,
        "suggestions": build_suggestions(labs, findings + impression_lines, measures, overall),
        "abnormal_count": sum(1 for x in explanation + impression_lines if x["level"] > 0),
    }


def build_suggestions(labs, findings, measures, overall):
    tips, doctors = [], []
    for l in labs:
        if l["level"] > 0:
            tips.extend(l["tips"])
            if l["specialist"]:
                doctors.append(l["specialist"])
    for f in findings:
        for t in f.get("terms", []):
            if GLOSSARY[t][2] > 0 and GLOSSARY[t][3]:
                doctors.append(GLOSSARY[t][3])
    names = {k for f in findings for k in f.get("terms", [])}
    if names & {"fatty liver", "hepatic steatosis", "fatty infiltration", "increased echogenicity"}:
        tips += ["Avoid alcohol completely", "Reduce sugar, sweets and fried food", "Aim for 30–45 minutes of brisk walking daily", "Lose 5–10% of body weight if overweight"]
    if names & {"renal calculus", "nephrolithiasis", "calculus", "calculi"}:
        tips += ["Drink 2.5–3 litres of water a day unless your doctor limits fluids", "Reduce salt and packaged food"]
    if names & {"cholelithiasis", "gallstone"}:
        tips += ["Eat smaller, low-fat meals", "Seek care if you get severe pain in the upper right tummy, fever or yellow eyes"]
    if names & {"consolidation", "pneumonia", "infiltrate", "opacity", "opacities"}:
        tips += ["Take the full course of any antibiotics your doctor prescribes", "Rest, drink warm fluids, and seek care quickly if breathing becomes difficult"]
    if names & {"cardiomegaly"}:
        tips += ["Check your blood pressure regularly", "Your doctor may advise an ECG or echo test", "Limit salt in food"]
    if names & {"disc bulge", "spondylosis", "degenerative", "osteophyte"}:
        tips += ["Keep a good posture and avoid lifting heavy weights", "Gentle back-strengthening exercises (ask a physiotherapist)"]
    if overall >= 3:
        tips.insert(0, "Contact your doctor or visit the hospital today with this report.")
    elif overall == 2:
        tips.insert(0, "Book a doctor appointment in the next few days and carry this report.")
    elif overall == 1:
        tips.insert(0, "Mention these results at your next routine check-up.")
    else:
        tips.insert(0, "Keep up your healthy habits and repeat routine tests as your doctor advises.")
    return {"tips": list(dict.fromkeys(tips))[:10], "doctors": list(dict.fromkeys(doctors))[:4]}
