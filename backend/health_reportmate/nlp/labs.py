"""
Lab test extraction.
- Finds test name aliases, the value that follows, and (if printed) the lab's own reference range.
- Handles Indian formats: "2,50,000", "2.5 lakhs", "7.8 x10^3".
- Normalises WBC / platelets to cells per microlitre so trend graphs stay consistent.
Reference ranges are typical adult values; the lab's own printed range always wins.
"""
import re

# (key, display name, aliases, unit, {sex: (low, high)}, what it means, low tips, high tips, specialist, critical(low, high))
TESTS = [
    ("hba1c", "HbA1c (3-month sugar)", ["hba1c", "hb a1c", "glycated haemoglobin", "glycated hemoglobin", "glycosylated hemoglobin", "a1c"],
     "%", {"*": (4.0, 5.6)}, "your average blood sugar over the last 2–3 months",
     [], ["Cut down sugar, sweets, sweet drinks and white rice/maida", "Walk 30 minutes daily", "Ask your doctor about diabetes testing and follow-up"],
     "Diabetologist / Physician", (None, 10.0)),
    ("glucose_fasting", "Fasting blood sugar", ["fasting blood sugar", "fasting blood glucose", "fasting plasma glucose", "glucose fasting", "glucose (fasting)", "fbs", "fbg", "fpg", "blood sugar fasting", "blood sugar (fasting)"],
     "mg/dL", {"*": (70, 100)}, "the sugar in your blood after not eating overnight",
     ["Eat regular meals; do not skip breakfast", "If you feel shaky or sweaty, take something sweet and inform your doctor"],
     ["Reduce sugar and refined carbs (white rice, maida, sweets)", "Increase vegetables, whole grains and daily walking"],
     "Diabetologist / Physician", (54, 300)),
    ("glucose_pp", "Sugar after food (PP)", ["post prandial blood sugar", "postprandial blood sugar", "post prandial glucose", "postprandial glucose", "ppbs", "ppbg", "blood sugar pp", "glucose pp", "glucose (pp)"],
     "mg/dL", {"*": (70, 140)}, "the sugar in your blood about 2 hours after a meal",
     [], ["Eat smaller meals with more fibre", "Take a 10–15 minute walk after meals"],
     "Diabetologist / Physician", (54, 350)),
    ("glucose_random", "Random blood sugar", ["random blood sugar", "random blood glucose", "rbs"],
     "mg/dL", {"*": (70, 140)}, "the sugar in your blood at any time of the day",
     [], ["Reduce sugar and refined carbs", "Get a fasting sugar / HbA1c test"], "Physician", (54, 300)),
    ("hemoglobin", "Haemoglobin", ["haemoglobin", "hemoglobin", "hgb", "hb"],
     "g/dL", {"M": (13.0, 17.0), "F": (12.0, 15.5), "*": (12.0, 17.0)}, "the protein in red blood cells that carries oxygen",
     ["Eat iron-rich food: greens (spinach, drumstick leaves), dates, jaggery, pulses, ragi, eggs/meat if you eat them", "Have vitamin C (lemon, amla, guava) with meals to absorb iron", "Avoid tea/coffee right after meals", "Ask your doctor whether you need iron tablets"],
     ["Drink enough water", "Tell your doctor if you smoke or live at high altitude"],
     "Physician", (7.0, 20.0)),
    ("rbc", "Red blood cells (RBC)", ["rbc count", "red blood cell count", "total rbc", "rbc", "erythrocyte count"],
     "million/µL", {"M": (4.5, 5.5), "F": (3.8, 4.8), "*": (3.8, 5.5)}, "the number of oxygen-carrying red cells",
     ["Eat iron, B12 and folate-rich food"], [], "Physician", (None, None)),
    ("wbc", "White blood cells (WBC)", ["total leucocyte count", "total leukocyte count", "total wbc count", "wbc count", "tlc", "total count", "wbc", "white blood cell count", "white cell count"],
     "cells/µL", {"*": (4000, 11000)}, "the cells that fight infection",
     ["Avoid crowded places if you feel unwell", "Your doctor may repeat the test"],
     ["High WBC often means your body is fighting an infection", "Tell your doctor about any fever or pain"],
     "Physician", (2000, 30000)),
    ("platelets", "Platelets", ["platelet count", "platelets", "plt"],
     "cells/µL", {"*": (150000, 410000)}, "tiny cells that help blood to clot",
     ["Avoid painkillers like aspirin/ibuprofen unless your doctor says so", "Watch for unusual bruising or bleeding", "In fever season, ask your doctor about dengue testing"],
     ["Stay hydrated; your doctor may repeat the test"], "Physician", (50000, 1000000)),
    ("esr", "ESR", ["esr", "erythrocyte sedimentation rate"],
     "mm/hr", {"M": (0, 15), "F": (0, 20), "*": (0, 20)}, "a general marker of inflammation in the body",
     [], ["A raised ESR is non-specific; your doctor will look for the cause"], "Physician", (None, None)),
    ("hdl", "HDL (good cholesterol)", ["hdl cholesterol", "cholesterol hdl", "hdl-c", "hdl"],
     "mg/dL", {"M": (40, 200), "F": (50, 200), "*": (40, 200)}, "the 'good' cholesterol that protects the heart",
     ["Exercise regularly — it raises good cholesterol", "Use healthy fats: nuts, seeds, small amounts of oil", "Stop smoking"], [],
     "Physician / Cardiologist", (None, None)),
    ("ldl", "LDL (bad cholesterol)", ["ldl cholesterol", "cholesterol ldl", "ldl-c", "ldl"],
     "mg/dL", {"*": (0, 100)}, "the 'bad' cholesterol that can block blood vessels",
     [], ["Reduce fried food, ghee/vanaspati, bakery items and red meat", "Add oats, fruits, vegetables and pulses", "Walk at least 30 minutes a day"],
     "Physician / Cardiologist", (None, 190)),
    ("vldl", "VLDL", ["vldl cholesterol", "vldl"], "mg/dL", {"*": (2, 30)}, "a type of fat-carrying particle",
     [], ["Reduce sugar and fried food"], "Physician", (None, None)),
    ("triglycerides", "Triglycerides", ["triglycerides", "triglyceride", "tgl", "tg"],
     "mg/dL", {"*": (0, 150)}, "a type of fat in your blood, raised by sugar, alcohol and fried food",
     [], ["Cut sugar, sweets and alcohol", "Reduce fried and refined food", "Exercise regularly"],
     "Physician", (None, 500)),
    ("cholesterol", "Total cholesterol", ["total cholesterol", "cholesterol total", "serum cholesterol", "s. cholesterol", "cholesterol"],
     "mg/dL", {"*": (0, 200)}, "the total amount of cholesterol (fat) in your blood",
     [], ["Reduce fried food, ghee and bakery items", "Eat more fibre: oats, vegetables, fruits, pulses", "Exercise regularly"],
     "Physician / Cardiologist", (None, None)),
    ("creatinine", "Creatinine (kidney)", ["serum creatinine", "s. creatinine", "creatinine"],
     "mg/dL", {"M": (0.7, 1.3), "F": (0.5, 1.1), "*": (0.5, 1.3)}, "a waste product cleared by the kidneys, so it shows how well they work",
     [], ["Drink enough water unless your doctor limits fluids", "Avoid over-the-counter painkillers", "Control BP and sugar"],
     "Nephrologist / Physician", (None, 3.0)),
    ("urea", "Urea", ["blood urea", "serum urea", "urea"], "mg/dL", {"*": (15, 40)}, "a waste product cleared by the kidneys",
     [], ["Drink enough water", "Avoid very high-protein diets unless advised"], "Physician", (None, 100)),
    ("bun", "BUN", ["blood urea nitrogen", "bun"], "mg/dL", {"*": (7, 20)}, "a kidney waste marker",
     [], ["Drink enough water"], "Physician", (None, 50)),
    ("uric_acid", "Uric acid", ["uric acid", "serum uric acid"], "mg/dL", {"M": (3.5, 7.2), "F": (2.6, 6.0), "*": (2.6, 7.2)},
     "a waste product; high levels can cause gout (joint pain)",
     [], ["Drink more water", "Reduce red meat, organ meat, alcohol and sugary drinks"], "Physician", (None, None)),
    ("sgpt", "SGPT / ALT (liver)", ["sgpt", "alt", "alanine aminotransferase", "alanine transaminase"],
     "U/L", {"*": (7, 56)}, "a liver enzyme; high values mean the liver is irritated",
     [], ["Avoid alcohol", "Reduce oily food and sugar", "Lose weight gradually if overweight", "Don't take herbal/OTC medicines without advice"],
     "Gastroenterologist / Physician", (None, 500)),
    ("sgot", "SGOT / AST (liver)", ["sgot", "ast", "aspartate aminotransferase", "aspartate transaminase"],
     "U/L", {"*": (10, 40)}, "a liver/muscle enzyme",
     [], ["Avoid alcohol", "Reduce oily food"], "Physician", (None, 500)),
    ("bilirubin", "Total bilirubin", ["total bilirubin", "bilirubin total", "serum bilirubin", "bilirubin"],
     "mg/dL", {"*": (0.3, 1.2)}, "a yellow pigment; high levels cause jaundice (yellow eyes)",
     [], ["Rest, drink water and avoid alcohol", "See a doctor if eyes/urine turn yellow"], "Gastroenterologist", (None, 5.0)),
    ("alp", "Alkaline phosphatase", ["alkaline phosphatase", "alp"], "U/L", {"*": (44, 147)}, "an enzyme from liver and bones",
     [], ["Your doctor will check liver and bone health"], "Physician", (None, None)),
    ("albumin", "Albumin", ["serum albumin", "albumin"], "g/dL", {"*": (3.5, 5.0)}, "a protein made by the liver that keeps fluid in blood vessels",
     ["Include protein: dal, paneer, eggs, milk, pulses"], [], "Physician", (2.5, None)),
    ("tsh", "TSH (thyroid)", ["tsh", "thyroid stimulating hormone"], "µIU/mL", {"*": (0.4, 4.0)}, "the hormone that controls your thyroid gland",
     ["Low TSH can mean an overactive thyroid; your doctor will check T3/T4"], ["High TSH can mean an underactive thyroid (tiredness, weight gain)", "Take thyroid tablets on an empty stomach if prescribed"],
     "Endocrinologist / Physician", (0.1, 10.0)),
    ("vitamin_d", "Vitamin D", ["25-hydroxy vitamin d", "25-oh vitamin d", "vitamin d (25-oh)", "vitamin d 25-oh", "vitamin d, 25 hydroxy", "vitamin d3", "vitamin d", "vit d"],
     "ng/mL", {"*": (30, 100)}, "the vitamin that keeps bones and muscles strong",
     ["Get 15–20 minutes of morning sunlight on arms and face", "Eat eggs, fish, fortified milk", "Ask your doctor about vitamin D supplements"], ["Stop extra supplements unless your doctor says"],
     "Physician", (None, None)),
    ("vitamin_b12", "Vitamin B12", ["vitamin b12", "vit b12", "cyanocobalamin", "b12"], "pg/mL", {"*": (200, 900)}, "a vitamin needed for nerves and blood",
     ["Include milk, curd, paneer, eggs, fish", "Vegetarians often need B12 supplements — ask your doctor"], [], "Physician", (None, None)),
    ("sodium", "Sodium", ["serum sodium", "sodium", "na+"], "mmol/L", {"*": (135, 145)}, "a salt that controls water balance",
     ["Tell your doctor about vomiting, diarrhoea or water pills"], ["Drink enough water; reduce very salty food"], "Physician", (125, 155)),
    ("potassium", "Potassium", ["serum potassium", "potassium", "k+"], "mmol/L", {"*": (3.5, 5.1)}, "a mineral important for heart rhythm and muscles",
     ["Eat bananas, coconut water, oranges (if kidneys are normal)"], ["Avoid potassium supplements/salt substitutes unless advised"], "Physician", (3.0, 6.0)),
    ("calcium", "Calcium", ["serum calcium", "total calcium", "calcium"], "mg/dL", {"*": (8.5, 10.5)}, "a mineral for bones, nerves and muscles",
     ["Include milk, curd, ragi, sesame", "Check vitamin D"], ["Your doctor will check the cause"], "Physician", (7.0, 12.0)),
]

_ALIAS_INDEX = []
for t in TESTS:
    for a in t[2]:
        _ALIAS_INDEX.append((a, t))
_ALIAS_INDEX.sort(key=lambda x: len(x[0]), reverse=True)
TEST_BY_KEY = {t[0]: t for t in TESTS}

NUM = r"(\d[\d,]*(?:\.\d+)?)"


def _num(s):
    s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _normalise(key, value, line):
    low = line.lower()
    if key in ("wbc", "platelets"):
        if "lakh" in low or "lac" in low:
            return value * 100000
        if value < 20 and key == "platelets":
            return value * 100000          # 2.5 -> lakhs
        if value < 1000:
            return value * 1000            # 7.8 x10^3/µL or 250 x10^3/µL
    return value


def _report_range(rest):
    m = re.search(NUM + r"\s*(?:-|–|to)\s*" + NUM, rest)
    if m:
        lo, hi = _num(m.group(1)), _num(m.group(2))
        if lo is not None and hi is not None and lo < hi:
            return lo, hi
    m = re.search(r"(<|less than|upto|up to)\s*" + NUM, rest, re.I)
    if m:
        return None, _num(m.group(2))
    m = re.search(r"(>|more than|greater than)\s*" + NUM, rest, re.I)
    if m:
        return _num(m.group(2)), None
    return None


def extract_labs(text: str, sex: str = "*"):
    results, seen = [], set()
    for line in text.splitlines():
        low = line.lower()
        taken = []
        for alias, t in _ALIAS_INDEX:
            key = t[0]
            if key in seen:
                continue
            for m in re.finditer(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z])", low):
                s, e = m.span()
                if any(not (e <= a or s >= b) for a, b in taken):
                    continue
                vm = re.match(r"[^0-9\n]{0,30}?" + NUM, low[e:])
                if not vm:
                    continue
                gap = vm.group(0)[: -len(vm.group(1))]
                if re.search(r"(range|ref|normal)", gap):
                    continue
                raw = _num(vm.group(1))
                if raw is None:
                    continue
                taken.append((s, e + vm.end()))
                rest = line[e + vm.end():]
                rr = _report_range(rest)
                value = _normalise(key, raw, line)
                rng = t[4].get(sex) or t[4]["*"]
                if rr:
                    lo, hi = rr
                    # scale the lab's range the same way as the value if units differ
                    if key in ("wbc", "platelets") and value != raw:
                        f = value / raw
                        lo = lo * f if lo is not None else None
                        hi = hi * f if hi is not None else None
                    # sanity check: ignore a printed range that is wildly off the value's scale
                    ref = hi if hi is not None else lo
                    if ref and 0.05 <= value / ref <= 20:
                        rng = (lo if lo is not None else 0, hi)
                results.append(_judge(t, value, rng))
                seen.add(key)
                break
    return results


def _judge(t, value, rng):
    key, name, _, unit, _, what, low_tips, high_tips, spec, crit = t
    lo, hi = rng
    status, level = "normal", 0
    if lo is not None and value < lo:
        status = "low"
        level = 1 if value >= lo * 0.85 else 2
    elif hi is not None and value > hi:
        status = "high"
        level = 1 if value <= hi * 1.15 else 2
    if crit[0] is not None and value < crit[0]:
        level = 3
    if crit[1] is not None and value > crit[1]:
        level = 3
    if key == "hdl" and status == "high":
        status, level = "normal", 0          # high HDL is good
    return {
        "key": key, "name": name, "value": round(value, 2), "unit": unit,
        "low": round(lo, 2) if lo is not None else None, "high": round(hi, 2) if hi is not None else None, "status": status, "level": level, "what": what,
        "tips": low_tips if status == "low" else high_tips if status == "high" else [],
        "specialist": spec if level else "",
    }


def plain_sentence(lab):
    v = f"{lab['value']:g} {lab['unit']}"
    rng = ""
    if lab["low"] in (0, None) and lab["high"] is not None:
        rng = f" (normal is below {lab['high']:g})"
    elif lab["low"] is not None and lab["high"] is not None:
        rng = f" (normal is {lab['low']:g} to {lab['high']:g})"
    elif lab["high"] is not None:
        rng = f" (normal is below {lab['high']:g})"
    elif lab["low"] is not None:
        rng = f" (normal is above {lab['low']:g})"
    base = f"{lab['name']} is {v}{rng}. It measures {lab['what']}."
    if lab["status"] == "normal":
        return base + " Your value is normal."
    word = "lower" if lab["status"] == "low" else "higher"
    if lab["level"] >= 3:
        return base + f" Your value is much {word} than normal — please contact a doctor today."
    if lab["level"] == 2:
        return base + f" Your value is clearly {word} than normal; show this to your doctor soon."
    return base + f" Your value is slightly {word} than normal."
