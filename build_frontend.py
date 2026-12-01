"""Assemble public/index.html from frontend_src/ (styles, markup, QR library, translations, app script)."""
from pathlib import Path

src = Path(__file__).resolve().parent / "frontend_src"
html = (src / "head.html").read_text(encoding="utf-8") + (src / "body.html").read_text(encoding="utf-8")
fix = lambda s: s.replace("</script", "<\\/script")  # noqa: E731
qr = fix((src / "qrcode.js").read_text(encoding="utf-8"))
i18n = "\n".join((src / f).read_text(encoding="utf-8") for f in ["i18n_en.js", "i18n_ta.js", "i18n_hi.js", "i18n_ur.js", "i18n_more.js"])
# Complete packs for the other Indian languages (frontend_src/i18n_packs/<code>.json): merged over anything above.
import json as _json
for _f in sorted((src / "i18n_packs").glob("*.json")):
    _c = _f.stem
    i18n += f"\nI18N.{_c} = Object.assign(I18N.{_c} || {{}}, {_json.dumps(_json.loads(_f.read_text(encoding='utf-8')), ensure_ascii=False)});"
# Translations of fixed list values sent by the server (grievance categories, camp types, agenda items...):
# frontend_src/i18n_values/<code>.json is a list in the same order as en.json. The server keeps the English value.
_vals_en = _json.loads((src / "i18n_values" / "en.json").read_text(encoding="utf-8"))
for _f in sorted((src / "i18n_values").glob("*.json")):
    if _f.stem == "en":
        continue
    _tr = _json.loads(_f.read_text(encoding="utf-8"))
    if len(_tr) != len(_vals_en):
        raise SystemExit(f"{_f.name}: {len(_tr)} values, expected {len(_vals_en)} (same order as en.json)")
    i18n += f"\nI18N.{_f.stem}._v = {_json.dumps(dict(zip(_vals_en, _tr)), ensure_ascii=False)};"
# Language list order and the English name shown next to each native name ("தமிழ் - Tamil").
i18n += "\nconst LANG_ORDER = ['en','ta','hi','te','kn','ml','bn','mr','gu','pa','or','ur'];"
i18n += "\nObject.assign(I18N.en, {_en: 'English'}); Object.assign(I18N.ta, {_en: 'Tamil'}); Object.assign(I18N.hi, {_en: 'Hindi'}); Object.assign(I18N.ur, {_en: 'Urdu'});"
i18n = fix(i18n)
js = (src / "app.js").read_text(encoding="utf-8").rstrip()
# Health camps → "My health reports" (Health ReportMate in the portal): its code goes inside app.js's block scope,
# its translations of ReportMate's new labels (HRM_EXTRA) next to it, and its styles into the page's stylesheet.
assert js.endswith("}"), "app.js must end with the closing brace of its block"
js = fix(js[:-1] + "\n" + (src / "health" / "extra_i18n.js").read_text(encoding="utf-8") + "\n"
         + (src / "health_inapp.js").read_text(encoding="utf-8") + "\n}\n")
html = html.replace("</style>", (src / "health_inapp.css").read_text(encoding="utf-8") + "</style>", 1)
html = html.replace("/*QRLIB*/", qr, 1).replace("/*I18N*/", i18n, 1).replace("/*APPJS*/", js, 1)
html = html.replace("<title>Sabha Pramaan Portal</title>", "<title>Sabha Pramaan</title>", 1)
out = src.parent / "public" / "index.html"
out.write_text(html, encoding="utf-8")
print("wrote", out, len(html), "bytes")

# Health ReportMate now lives inside the portal (Health camps → My health reports). /health redirects there.
# The read-only consent-share page for doctors stays at /health-share.
(src.parent / "public" / "health-share.html").write_text((src / "health" / "share.html").read_text(encoding="utf-8"), encoding="utf-8")
print("wrote public/health-share.html")
