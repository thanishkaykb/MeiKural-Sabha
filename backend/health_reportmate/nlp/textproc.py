"""
Text processing primitives for radiology / lab reports.

Implements two classic techniques reviewed in Kulsoom et al., IEEE Access 2025:
  * Section segmentation (Indication / Technique / Comparison / Findings / Impression)
  * NegEx / ConText style assertion detection (present / absent / possible)
"""
import re

SECTION_PATTERNS = [
    ("indication", r"(clinical\s+(history|details|indication)|indication|history|reason\s+for\s+(exam|study))"),
    ("technique", r"(technique|procedure|protocol|method)"),
    ("comparison", r"(comparison|compared\s+with|prior\s+studies)"),
    ("findings", r"(findings|observations?|report|description)"),
    ("impression", r"(impression|conclusion|opinion|summary|diagnosis|final\s+diagnosis|remarks)"),
]
_HEADING = re.compile(
    r"^\s*(?P<h>" + "|".join(p for _, p in SECTION_PATTERNS) + r")\s*[:\-]\s*(?P<rest>.*)$",
    re.IGNORECASE,
)


def split_sections(text: str) -> dict:
    """Return {section_name: text}. Unlabelled text goes to 'body'."""
    sections, current = {"body": []}, "body"
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group("h")) < 40:
            head = m.group("h").lower()
            for name, pat in SECTION_PATTERNS:
                if re.fullmatch(pat, head, re.IGNORECASE):
                    current = name
                    break
            sections.setdefault(current, [])
            if m.group("rest").strip():
                sections[current].append(m.group("rest").strip())
        else:
            sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def split_sentences(text: str) -> list:
    text = re.sub(r"[ \t]+", " ", text)
    parts = re.split(r"(?<=[.;!?])\s+|\n+|(?<=\S)\s+(?=\d+\.\s)", text)
    return [p.strip(" -*•\t") for p in parts if p and len(p.strip(" -*•\t")) > 2]


# ---------------- NegEx / ConText (simplified) ----------------
PRE_NEG = [
    "no evidence of", "no signs of", "no sign of", "no obvious", "no definite", "no significant",
    "no focal", "no", "not", "without", "negative for", "absence of", "absent", "free of",
    "rules out", "ruled out", "nil", "neither", "nor",
]
POST_NEG = ["not seen", "not visualised", "not visualized", "is absent", "are absent", "ruled out",
            "not detected", "not identified", "not noted", "is not seen", "are not seen", "negative"]
UNCERTAIN = ["possible", "possibly", "probable", "probably", "likely",
             "suspicious for", "suspicious of", "cannot be ruled out", "can not be ruled out",
             "could represent", "may represent", "questionable", "? ", "differential", "r/o", "query"]
TERMINATORS = ["but", "however", "although", "except", "apart from", "with", "which", ";", ","]


def assertion(sentence: str, start: int, end: int) -> str:
    """Classify a matched term as 'present', 'absent' or 'possible'."""
    s = sentence.lower()
    before = s[:start]
    # stop the negation scope at the nearest terminator (ConText)
    cut = 0
    for t in TERMINATORS:
        idx = before.rfind(" " + t + " ") if t.isalpha() else before.rfind(t)
        if idx > cut:
            cut = idx
    window = before[cut:][-60:]
    after = s[end:end + 40]
    for u in UNCERTAIN:
        if u in window or u in after[:25]:
            return "possible"
    for n in PRE_NEG:
        if re.search(r"(^|\W)" + re.escape(n) + r"(\W|$)", window):
            return "absent"
    for n in POST_NEG:
        if after.strip().startswith(n) or (" " + n) in after[:20]:
            return "absent"
    return "present"


SEVERITY = [("severe", "severe"), ("gross", "severe"), ("marked", "severe"), ("massive", "severe"),
            ("moderate", "moderate"), ("mild", "mild"), ("minimal", "mild"), ("minor", "mild"),
            ("small", "mild"), ("trace", "mild"), ("grade i ", "mild"), ("grade 1", "mild"),
            ("grade ii", "moderate"), ("grade 2", "moderate"), ("grade iii", "severe"), ("grade 3", "severe")]


def severity_in(sentence: str) -> str:
    s = sentence.lower() + " "
    for word, sev in SEVERITY:
        if word in s:
            return sev
    return ""


def laterality_in(sentence: str) -> str:
    s = sentence.lower()
    if "bilateral" in s or "both" in s:
        return "on both sides"
    if re.search(r"\bright\b", s):
        return "on the right side"
    if re.search(r"\bleft\b", s):
        return "on the left side"
    return ""
