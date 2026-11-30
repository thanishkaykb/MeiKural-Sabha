"""
Organ-size checks for ultrasound reports.
Normal limits taken from the WHO / WFUMB "Manual of Diagnostic Ultrasound", 2nd ed.:
  * Liver: generally < 15 cm; > 20 cm = hepatomegaly               (Vol 1, ch. 7)
  * Common hepatic / bile duct: < 4 mm normal, 5 mm acceptable,
    >= 6 mm needs further investigation                            (Vol 1, ch. 8)
  * Gallbladder wall: < 3 mm; transverse < 4 cm, length < 10 cm      (Vol 1, ch. 8)
  * Adult kidney length: 9 - 12 cm, left-right difference <= 2 cm    (Vol 1, kidney chapter)
Spleen uses the widely used adult cut-off of 12-13 cm (not from the WHO text).
"""
import re

NUM = r"(\d+(?:\.\d+)?)"
UNIT = r"\s*(cm|mm)"


def _to_cm(v, unit):
    return v / 10 if unit == "mm" else v


def _first_measure(s):
    m = re.search(NUM + r"(?:\s*[x×*]\s*" + NUM + r")?" + UNIT, s)
    if not m:
        return None
    return _to_cm(float(m.group(1)), m.group(3).lower())


RULES = [
    # (organ regex, name, check(cm) -> (level, message) )
    (r"\bliver\b", "Liver size",
     lambda cm: (2, f"Liver measures {cm:g} cm, which is enlarged (normal usually under 15 cm; above 20 cm is enlarged).") if cm > 20
     else (1, f"Liver measures {cm:g} cm, a little above the usual size (under 15 cm).") if cm > 16
     else (0, f"Liver size {cm:g} cm is normal.")),
    (r"\b(cbd|common bile duct|common hepatic duct|chd)\b", "Bile duct",
     lambda cm: (2, f"Bile duct is {cm*10:g} mm wide — wider than normal (6 mm or more needs further checking).") if cm >= 0.6
     else (0, f"Bile duct width {cm*10:g} mm is normal.")),
    (r"gall ?bladder wall|gb wall", "Gallbladder wall",
     lambda cm: (2, f"Gallbladder wall is {cm*10:g} mm thick — thicker than normal (under 3 mm), which can happen with inflammation.") if cm >= 0.3
     else (0, f"Gallbladder wall {cm*10:g} mm is normal.")),
    (r"\bspleen\b", "Spleen size",
     lambda cm: (2, f"Spleen measures {cm:g} cm — larger than usual (about 12–13 cm).") if cm > 13
     else (0, f"Spleen size {cm:g} cm is normal.")),
    (r"\b(right|rt\.?)\s+kidney\b", "Right kidney",
     lambda cm: (1, f"Right kidney is {cm:g} cm — outside the usual adult length of 9–12 cm.") if (cm < 9 or cm > 12.5)
     else (0, f"Right kidney size {cm:g} cm is normal (9–12 cm).")),
    (r"\b(left|lt\.?)\s+kidney\b", "Left kidney",
     lambda cm: (1, f"Left kidney is {cm:g} cm — outside the usual adult length of 9–12 cm.") if (cm < 9 or cm > 12.5)
     else (0, f"Left kidney size {cm:g} cm is normal (9–12 cm).")),
]


def check_measurements(sentences):
    out, done = [], set()
    for s in sentences:
        low = s.lower()
        for pat, name, rule in RULES:
            if name in done:
                continue
            m = re.search(pat, low)
            if not m:
                continue
            cm = _first_measure(low[m.end():m.end() + 80])
            if cm is None or cm <= 0 or cm > 40:
                continue
            level, msg = rule(cm)
            out.append({"name": name, "value_cm": cm, "level": level, "plain": msg, "source": s})
            done.add(name)
    # kidney size difference (WHO: no more than 2 cm)
    r = next((x for x in out if x["name"] == "Right kidney"), None)
    l = next((x for x in out if x["name"] == "Left kidney"), None)
    if r and l and abs(r["value_cm"] - l["value_cm"]) > 2:
        out.append({"name": "Kidney size difference", "value_cm": abs(r["value_cm"] - l["value_cm"]), "level": 1,
                    "plain": "The two kidneys differ in length by more than 2 cm; your doctor may want to check this.",
                    "source": ""})
    return out
