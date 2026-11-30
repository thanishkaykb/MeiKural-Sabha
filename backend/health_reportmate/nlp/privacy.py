"""
De-identification: strip personal identifiers before text leaves the machine
(translation / LLM / TTS). Dates are kept because trends need them.
"""
import re

PATTERNS = [
    ("NAME", r"(?im)^(\s*(patient'?s?\s*name|name|pt\.?\s*name|ref(erred)?\.?\s*by|referring\s+(doctor|physician)|consultant|dr\.?\s*name)\s*[:\-]\s*)(.+?)(?=\s{2,}|\s+(age|sex|date|dob)\b|$)"),
    ("ID", r"(?im)^(\s*(uhid|mrn|mr\s*no|reg(istration)?\.?\s*no|patient\s*id|pid|ip\s*no|op\s*no|lab\s*no|sample\s*id|accession\s*no)\.?\s*[:\-]\s*)(.+)$"),
    ("ADDRESS", r"(?im)^(\s*(address|addr)\s*[:\-]\s*)(.+)$"),
    ("PHONE_LINE", r"(?im)^(\s*(phone|mobile|mob|contact|ph)\.?\s*(no\.?)?\s*[:\-]\s*)(.+)$"),
]
INLINE = [
    ("EMAIL", r"[\w.+-]+@[\w-]+\.[\w.]+"),
    ("AADHAAR", r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
    ("PHONE", r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"),
    ("HONORIFIC", r"\b(Mr|Mrs|Ms|Miss|Master|Smt|Shri|Sri|Kum|Dr)\.?\s+[A-Z][a-zA-Z]+(\s+[A-Z][a-zA-Z.]*){0,2}"),
]


def redact(text: str, extra_names=None):
    count = 0
    for label, pat in PATTERNS:
        text, n = re.subn(pat, lambda m: m.group(1) + f"[{label}]", text)
        count += n
    for label, pat in INLINE:
        text, n = re.subn(pat, f"[{label}]", text)
        count += n
    for name in extra_names or []:
        for part in [name] + [p for p in name.split() if len(p) > 2]:
            text, n = re.subn(r"\b" + re.escape(part) + r"\b", "[NAME]", text, flags=re.I)
            count += n
    return text, count
