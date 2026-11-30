"""
Report-aware health assistant.
  * With an LLM key: answers with strict guardrails, grounded on the (de-identified) report analysis.
  * Without: intent + lexicon based answers built from the analysis and trend data.
"""
import re
from datetime import date
from ..nlp.glossary import GLOSSARY, find_terms
from ..nlp.labs import TESTS, TEST_BY_KEY
from . import llm
from .translate import LANGUAGES

def _d(iso):
    try:
        return date.fromisoformat(iso).strftime("%d %b %Y")
    except Exception:
        return iso


DISCLAIMER = "This is general information, not a diagnosis. Please confirm with your doctor."

SYSTEM = """You are ReportMate, a kind assistant that explains medical lab and radiology reports to Indian patients and their families.
Rules:
- Use very simple words, short sentences, no jargon (explain any medical word you must use).
- Answer ONLY in {lang}. Keep numbers and units as digits.
- Base answers on the report data provided. If something is not in the report, say so.
- Never give a diagnosis with certainty, never prescribe medicines or doses. Suggest which kind of doctor to see when relevant.
- If anything sounds urgent (chest pain, breathlessness, bleeding, fainting, critical values), tell them to seek medical care immediately.
- Give practical Indian food / lifestyle suggestions when asked.
- Keep answers under 150 words. End with a one-line reminder to confirm with their doctor."""


def _context_text(result, trends, member):
    if not result:
        return "No report selected."
    lines = [f"Person: {member.get('relation','')} age {member.get('age') or 'unknown'}, sex {member.get('gender') or 'unknown'}",
             f"Report type: {result.get('modality') or result.get('report_type')}. Overall: {result['headline']}"]
    for l in result.get("labs", []):
        lines.append(f"- {l['name']}: {l['value']} {l['unit']} (range {l['low']}-{l['high']}) => {l['status']}")
    for e in result.get("impression", []) + [x for x in result.get("explanation", []) if "lab" not in x]:
        lines.append(f"- Finding: {e['source']} => {e['plain']}")
    if trends:
        for k, pts in trends.items():
            if len(pts) > 1:
                lines.append(f"- Trend {TEST_BY_KEY[k][1]}: " + ", ".join(f"{p['date']}: {p['value']}" for p in pts[-5:]))
    return "\n".join(lines)[:6000]


def answer(question_en, question_raw, lang, result, trends, member, history, allow_llm=True):
    """Returns (answer_text, already_in_target_language: bool, engine)."""
    if allow_llm and llm.available():
        ctx = _context_text(result, trends, member)
        ans = llm.complete(SYSTEM.format(lang=LANGUAGES.get(lang, ("English",))[0]),
                           f"REPORT DATA:\n{ctx}\n\nQUESTION: {question_raw}", history=history[-6:])
        if ans:
            return ans, True, "llm"
    return _rule_based(question_en, result, trends), False, "rules"


def _find_lab(q):
    ql = q.lower()
    for t in sorted(TESTS, key=lambda t: -max(len(a) for a in t[2])):
        names = t[2] + [t[1].lower()]
        extra = {"hemoglobin": ["blood count", "anemia", "anaemia"], "glucose_fasting": ["sugar", "diabetes"],
                 "cholesterol": ["cholesterol", "fat"], "vitamin_d": ["vitamin d"], "tsh": ["thyroid"],
                 "creatinine": ["kidney"], "sgpt": ["liver enzyme"], "platelets": ["platelet", "dengue"]}.get(t[0], [])
        for a in names + extra:
            if re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z])", ql):
                return t[0]
    return None


# Common Tamil / Hindi words -> English keywords, so spoken questions work even offline.
NATIVE_KEYWORDS = {
    "சர்க்கரை": "sugar", "சுகர்": "sugar", "शुगर": "sugar", "चीनी": "sugar", "शक्कर": "sugar",
    "சாப்பிட": "eat", "உணவு": "food", "क्या खा": "eat", "खाने": "eat", "खाएं": "eat", "खाऊं": "eat", "भोजन": "food",
    "மருத்துவ": "doctor", "டாக்டர்": "doctor", "डॉक्टर": "doctor", "चिकित्सक": "doctor",
    "கவலை": "serious", "ஆபத்து": "serious", "गंभीर": "serious", "खतरा": "serious", "ठीक": "okay", "சரியா": "okay",
    "குறை": "improving", "முன்னேற": "improving", "सुधर": "improving", "कम हो": "improving",
    "கொழுப்பு கல்லீரல்": "fatty liver", "फैटी लिवर": "fatty liver", "கொலஸ்ட்ரால்": "cholesterol", "कोलेस्ट्रॉल": "cholesterol",
    "தைராய்டு": "thyroid", "थायराइड": "thyroid", "ஹீமோகுளோபின்": "hemoglobin", "हीमोग्लोबिन": "hemoglobin",
    "வணக்கம்": "hello", "नमस्ते": "hello",
}

# more languages: stems matched anywhere in the question (Telugu, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi, Odia, Urdu)
_MORE = {
    "sugar": ["షుగర్", "చక్కెర", "ಶುಗರ್", "ಸಕ್ಕರೆ", "ഷുഗർ", "പഞ്ചസാര", "ശർക്കര", "সুগার", "চিনি", "शुगर", "साखर", "સુગર", "ખાંડ", "ਸ਼ੂਗਰ", "ਖੰਡ", "ସୁଗାର", "ଚିନି", "شوگر", "چینی", "ذیابیطس"],
    "eat": ["ఏమి తిన", "తినాలి", "తినవ", "ఏం తిన", "ಏನು ತಿನ", "ತಿನ್ನ", "എന്ത് കഴിക", "കഴിക്ക", "কী খাব", "খাব", "খাওয়", "काय खाऊ", "काय खावे", "खावे", "શું ખાવ", "ખાવું", "ખાઉં", "ਕੀ ਖਾਵ", "ਖਾਣਾ", "ਖਾਵਾਂ", "କ'ଣ ଖାଇ", "କଣ ଖାଇ", "ଖାଇବି", "କଣ ଖାଉ", "کیا کھا", "کھانا", "کھاؤں"],
    "food": ["ఆహార", "ಆಹಾರ", "ഭക്ഷണ", "খাবার", "আহার", "आहार", "જમવ", "ખોરાક", "ਖੁਰਾਕ", "ଖାଦ୍ୟ", "غذا", "خوراک"],
    "doctor": ["డాక్టర్", "వైద్య", "ವೈದ್ಯ", "ಡಾಕ್ಟರ್", "ഡോക്ടർ", "ডাক্তার", "डॉक्टर", "ડૉક્ટર", "ડોક્ટર", "ਡਾਕਟਰ", "ଡାକ୍ତର", "ڈاکٹر", "طبیب"],
    "serious": ["తీవ్ర", "ప్రమాద", "ಗಂಭೀರ", "ಅಪಾಯ", "ഗുരുതര", "അപകട", "গুরুতর", "বিপজ্জনক", "ঝুঁকি", "गंभीर", "धोका", "ગંભીર", "જોખમ", "ਗੰਭੀਰ", "ਖ਼ਤਰ", "ଗମ୍ଭୀର", "ବିପଦ", "سنگین", "خطرن", "خطرہ"],
    "okay": ["సరిగా", "బాగుందా", "ಸರಿ", "ಚೆನ್ನಾಗಿ", "ശരിയാ", "ঠিক আছে", "ঠিক", "ठीक आहे", "बरोबर", "બરાબર", "ઠીક", "ਠੀਕ", "ଠିକ୍", "ٹھیک"],
    "improving": ["మెరుగ", "తగ్గ", "ಸುಧಾರ", "ಕಡಿಮೆ", "മെച്ചപ്പെ", "കുറ", "উন্নতি", "কমছে", "কমেছে", "सुधार", "कमी", "સુધાર", "ઘટ", "ਸੁਧਰ", "ਘਟ", "ଉନ୍ନତ", "କମ", "بہتر", "کم ہو"],
    "fatty liver": ["ఫ్యాటీ లివర్", "ಫ್ಯಾಟಿ ಲಿವರ್", "ഫാറ്റി ലിവർ", "ফ্যাটি লিভার", "फॅटी लिव्हर", "ફેટી લિવર", "ਫੈਟੀ ਲਿਵਰ", "ଫ୍ୟାଟି ଲିଭର", "فیٹی لیور"],
    "cholesterol": ["కొలెస్ట్రాల్", "ಕೊಲೆಸ್ಟ್ರಾಲ್", "കൊളസ്ട്രോൾ", "কোলেস্টেরল", "कोलेस्टेरॉल", "કોલેસ્ટ્રોલ", "ਕੋਲੈਸਟ੍ਰੋਲ", "କୋଲେଷ୍ଟେରଲ", "کولیسٹرول"],
    "thyroid": ["థైరాయిడ్", "ಥೈರಾಯ್ಡ್", "തൈറോയ്ഡ്", "থাইরয়েড", "थायरॉईड", "થાઇરોઇડ", "ਥਾਇਰਾਇਡ", "ଥାଇରଏଡ", "تھائرائیڈ"],
    "hemoglobin": ["హిమోగ్లోబిన్", "హీమోగ్లోబిన్", "ಹಿಮೋಗ್ಲೋಬಿನ್", "ഹീമോഗ്ലോബിൻ", "হিমোগ্লোবিন", "हिमोग्लोबिन", "હિમોગ્લોબિન", "ਹੀਮੋਗਲੋਬਿਨ", "ହିମୋଗ୍ଲୋବିନ", "ہیموگلوبن"],
    "hello": ["నమస్కారం", "హలో", "ನಮಸ್ಕಾರ", "ಹಲೋ", "നമസ്കാരം", "ഹലോ", "নমস্কার", "হ্যালো", "नमस्कार", "નમસ્તે", "હેલો", "ਸਤ ਸ੍ਰੀ ਅਕਾਲ", "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ", "ਹੈਲੋ", "ନମସ୍କାର", "ହାଲୋ", "السلام", "ہیلو", "آداب"],
}
for _v, _ks in _MORE.items():
    for _k in _ks:
        NATIVE_KEYWORDS.setdefault(_k, _v)


def _rule_based(q, result, trends):
    ql = q.lower().strip()
    if not ql.isascii():
        ql += " " + " ".join(v for k, v in NATIVE_KEYWORDS.items() if k in ql)
    if not result:
        return "Please open or upload a report first, then ask me about it. You can type or use the mic. " + DISCLAIMER
    labs = {l["key"]: l for l in result.get("labs", [])}
    abnormal = [l for l in result.get("labs", []) if l["status"] != "normal"]
    sug = result.get("suggestions", {})

    if re.search(r"^(hi|hello|hey|vanakkam|namaste|namaskar)\b", ql) or (not q.isascii() and " hello" in ql and len(ql) < 40):
        return "Hello! Ask me anything about this report, for example: 'Is my sugar okay?', 'What should I eat?', or 'Which doctor should I see?'"

    if re.search(r"\b(trend|improv|better|worse|previous|last time|compared|progress|change)", ql):
        key = _find_lab(ql)
        keys = [key] if key else [k for k in trends if len(trends[k]) > 1]
        msgs = []
        for k in keys:
            pts = trends.get(k, [])
            if len(pts) > 1:
                a, b = pts[-2], pts[-1]
                d = b["value"] - a["value"]
                word = "went up" if d > 0 else "went down" if d < 0 else "stayed the same"
                trend_word = ""
                if b["status"] == "normal" and a["status"] != "normal":
                    trend_word = " It is now back in the normal range — good progress!"
                elif b["status"] != "normal":
                    trend_word = f" It is still {b['status']}."
                msgs.append(f"{TEST_BY_KEY[k][1]} {word} from {a['value']:g} ({_d(a['date'])}) to {b['value']:g} ({_d(b['date'])}).{trend_word}")
        if msgs:
            return " ".join(msgs[:5]) + " See the Trends tab for the full graph."
        return "I need at least two reports of the same test to compare. Upload an older report to see the trend."

    key = _find_lab(ql)
    if key and key in labs:
        l = labs[key]
        from ..nlp.labs import plain_sentence
        extra = (" Tips: " + "; ".join(l["tips"][:3]) + ".") if l["tips"] else ""
        return plain_sentence(l) + extra + " " + DISCLAIMER
    if key:
        return f"This report does not include {TEST_BY_KEY[key][1]}. " + DISCLAIMER

    terms = find_terms(ql)
    if terms:
        t = terms[0][0]
        short, meaning, lvl, doc = GLOSSARY[t]
        return f"'{t}' means {short}. {meaning}" + (f" Usually seen by: {doc}." if doc else "") + " " + DISCLAIMER

    if re.search(r"\b(eat|food|diet|avoid|drink|lifestyle|exercise|what should i do|tips?)\b", ql):
        tips = sug.get("tips", [])[1:6] or sug.get("tips", [])
        return "Here is what can help: " + "; ".join(tips) + ". " + DISCLAIMER

    if re.search(r"\b(doctor|specialist|consult|hospital|whom|who should)\b", ql):
        docs = sug.get("doctors", [])
        if docs:
            return f"You can show this report to: {', '.join(docs)}. {sug.get('tips', [''])[0]}"
        return "Your report looks normal; a routine visit to your family doctor is enough."

    if re.search(r"\b(normal|okay|ok|fine|serious|worr|danger|bad|safe|summary|explain|mean)", ql):
        msg = result["headline"]
        if result.get("critical"):
            msg += " Urgent points: " + " ".join(result["critical"])
        if abnormal:
            msg += " Values outside normal: " + ", ".join(f"{l['name']} ({l['status']})" for l in abnormal[:6]) + "."
        findings = [e["plain"].split(":")[0] for e in result.get("impression", []) if e["level"] > 0]
        if findings:
            msg += " Main findings: " + ", ".join(findings[:4]) + "."
        return msg + " " + DISCLAIMER

    return ("I can explain values (e.g. 'what is HbA1c?'), findings (e.g. 'what is fatty liver?'), food tips, "
            "which doctor to see, or how your results changed over time. " + DISCLAIMER)
