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
js = fix((src / "app.js").read_text(encoding="utf-8"))
html = html.replace("/*QRLIB*/", qr, 1).replace("/*I18N*/", i18n, 1).replace("/*APPJS*/", js, 1)
html = html.replace("<title>Sabha Pramaan Portal</title>", "<title>Sabha Pramaan</title>", 1)
out = src.parent / "public" / "index.html"
out.write_text(html, encoding="utf-8")
print("wrote", out, len(html), "bytes")

# Health ReportMate: a separate page at /health (same origin and sign-in cookie as the portal) and the
# read-only consent-share page at /health-share.
hsrc = src / "health"
hcss = (hsrc / "styles.css").read_text(encoding="utf-8")
hjs = fix("\n".join((p if p.parent == src else hsrc / p.name).read_text(encoding="utf-8") for p in [
    src / "qrcode.js", hsrc / "extra_i18n.js", hsrc / "i18n.js", hsrc / "core.js",
    hsrc / "views_reports.js", hsrc / "views_care.js", hsrc / "views_privacy.js"]))
hhtml = (hsrc / "head.html").read_text(encoding="utf-8").replace("/*HRMCSS*/", hcss, 1).replace("/*HRMJS*/", hjs, 1)
(src.parent / "public" / "health.html").write_text(hhtml, encoding="utf-8")
print("wrote public/health.html", len(hhtml), "bytes")
(src.parent / "public" / "health-share.html").write_text((hsrc / "share.html").read_text(encoding="utf-8"), encoding="utf-8")
print("wrote public/health-share.html")
