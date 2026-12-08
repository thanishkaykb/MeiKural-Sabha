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
# Site assistant (round chat button): its labels in every language, kept in one file of their own.
for _c, _d in _json.loads((src / "i18n_chat.json").read_text(encoding="utf-8")).items():
    i18n += f"\nI18N.{_c} = Object.assign(I18N.{_c} || {{}}, {_json.dumps(_d, ensure_ascii=False)});"
# Password codes by SMS and the admin's test SMS (Twilio): their labels in every language, in one file of their own.
for _c, _d in _json.loads((src / "i18n_sms.json").read_text(encoding="utf-8")).items():
    i18n += f"\nI18N.{_c} = Object.assign(I18N.{_c} || {{}}, {_json.dumps(_d, ensure_ascii=False)});"
# Language list order and the English name shown next to each native name ("தமிழ் - Tamil").
i18n += "\nconst LANG_ORDER = ['en','ta','hi','te','kn','ml','bn','mr','gu','pa','or','ur'];"
i18n += "\nObject.assign(I18N.en, {_en: 'English'}); Object.assign(I18N.ta, {_en: 'Tamil'}); Object.assign(I18N.hi, {_en: 'Hindi'}); Object.assign(I18N.ur, {_en: 'Urdu'});"
# Only English is built into the page. Every other language is a separate, cached file (public/i18n-<code>.<hash>.js)
# that the page loads only when that language is chosen, so the first load is a fraction of the size.
import hashlib as _hl, subprocess as _sp
_dump = _sp.run(["node", "-e", "const fs=require('fs');eval(fs.readFileSync(0,'utf8')+';globalThis.__o={I18N,LANG_ORDER}');"
                 "process.stdout.write(JSON.stringify(__o))"], input=i18n, capture_output=True, text=True, check=True)
_all = _json.loads(_dump.stdout)
_packs, _order = _all["I18N"], _all["LANG_ORDER"]
# The site name inside other languages' sentences: write it in that language's script (brand_name).
for _c, _d in _packs.items():
    _b = _d.get("brand_name")
    if _c != "en" and _b:
        for _k, _v in list(_d.items()):
            if isinstance(_v, str) and "MeiKural Sabha" in _v and _k != "brand_name":
                _d[_k] = _v.replace("MeiKural Sabha", _b)
# Older hashed language files (i18n-xx.<hash>.js) are kept so a tab opened before a deploy still loads its language.
_files, _meta = {}, {}
for _c, _d in _packs.items():
    if _c == "en":
        continue
    _body = fix(f"Object.assign(I18N.{_c}, {_json.dumps(_d, ensure_ascii=False, separators=(',', ':'))}); I18N.{_c}._stub = 0;\n")
    # Fixed file name with the content hash as a query: a page left open across an update still finds its language
    # (it simply gets the newest file), and browsers fetch a fresh copy whenever the text changes.
    _name = f"i18n-{_c}.js"
    (src.parent / "public" / _name).write_text(_body, encoding="utf-8")
    _files[_c] = f"/{_name}?v={_hl.sha256(_body.encode()).hexdigest()[:10]}"
    _meta[_c] = {k: _d[k] for k in ("_name", "_en", "_locale", "_dir") if k in _d}
    _meta[_c]["_stub"] = 1
_j = lambda o: _json.dumps(o, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
i18n = fix(f"const I18N = {{en: {_j(_packs['en'])}}};\nObject.assign(I18N, {_j(_meta)});\n"
           f"const LANG_ORDER = {_j(_order)};\nconst LANG_FILES = {_j(_files)};\n"
           # Load the saved language's file before the app starts (same-origin, cached after the first visit).
           "(function () { var l; try { l = JSON.parse(localStorage.getItem('sp_lang')); } catch (e) {}\n"
           "  l = l || (navigator.language || 'en').slice(0, 2);\n"
           "  if (LANG_FILES[l]) document.write('<script src=\"' + LANG_FILES[l] + '\"><\\/script>'); })();\n"
           "function loadLang(l) { return new Promise(function (ok) { if (!I18N[l] || !I18N[l]._stub) return ok();\n"
           "  var s = document.createElement('script'); s.src = LANG_FILES[l]; s.onload = s.onerror = function () { ok(); };\n"
           "  document.head.appendChild(s); }); }")
js = (src / "app.js").read_text(encoding="utf-8").rstrip()
# Health camps → "My health reports" (Health ReportMate in the portal): its code goes inside app.js's block scope,
# its translations of ReportMate's new labels (HRM_EXTRA) next to it, and its styles into the page's stylesheet.
assert js.endswith("}"), "app.js must end with the closing brace of its block"
js = fix(js[:-1] + "\n" + (src / "health" / "extra_i18n.js").read_text(encoding="utf-8") + "\n"
         + (src / "health_inapp.js").read_text(encoding="utf-8") + "\n"
         + (src / "chat.js").read_text(encoding="utf-8") + "\n}\n")  # site assistant: round chat button on every page
html = html.replace("</style>", (src / "health_inapp.css").read_text(encoding="utf-8") + (src / "chat.css").read_text(encoding="utf-8") + "</style>", 1)
# Speed and security: the scripts are separate files (public/i18n-base.js = English + language loader, public/app.js = QR
# library + app) instead of being inside index.html. The page itself is then small, the scripts are cached by the browser
# until they change (the ?v= content hash changes the address), and the security policy can forbid inline scripts.
pub = src.parent / "public"
_tags = []
for _name, _body in (("i18n-base.js", i18n + "\n"), ("app.js", qr + "\n" + js + "\n")):
    (pub / _name).write_text(_body, encoding="utf-8")
    _tags.append(f'<script src="/{_name}?v={_hl.sha256(_body.encode()).hexdigest()[:10]}"></script>')
html = html.replace("<!--SCRIPTS-->", "\n".join(_tags), 1)
html = html.replace("<title>MeiKural Sabha Portal</title>", "<title>MeiKural Sabha</title>", 1)
out = pub / "index.html"
out.write_text(html, encoding="utf-8")
print("wrote", out, len(html), "bytes")

# Health ReportMate now lives inside the portal (Health camps → My health reports). /health redirects there.
# The read-only consent-share page for doctors stays at /health-share.
(src.parent / "public" / "health-share.html").write_text((src / "health" / "share.html").read_text(encoding="utf-8"), encoding="utf-8")
print("wrote public/health-share.html")

# Content-Security-Policy: scripts only from this site, plus the few small inline scripts by their exact hash (theme before
# first paint, font loader, the doctor-share page). Written into vercel.json (static pages) and read by the API (backend/main.py).
import base64 as _b64
import re as _re
_hashes = []
for _page in ("index.html", "health-share.html"):
    for _m in _re.finditer(r"<script>(.*?)</script>", (pub / _page).read_text(encoding="utf-8"), _re.S):
        _h = "'sha256-" + _b64.b64encode(_hl.sha256(_m.group(1).encode("utf-8")).digest()).decode() + "'"
        if _h not in _hashes:
            _hashes.append(_h)
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval' " + " ".join(_hashes) + "; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
       "img-src 'self' data: blob: https://tile.openstreetmap.org; media-src 'self' blob:; "
       "connect-src 'self' https://overpass-api.de https://fonts.googleapis.com https://fonts.gstatic.com; worker-src 'self' blob:; manifest-src 'self'; object-src 'none'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; upgrade-insecure-requests")
_vp = src.parent / "vercel.json"
_vc = _json.loads(_vp.read_text(encoding="utf-8"))
for _rule in _vc["headers"]:
    if _rule["source"] == "/(.*)":
        for _hd in _rule["headers"]:
            if _hd["key"] == "Content-Security-Policy":
                _hd["value"] = CSP
_vp.write_text(_json.dumps(_vc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
# Service worker: a new version name and the exact files to keep for offline use, so every deploy refreshes the cache.
_pre = ["/", "/manifest.webmanifest", "/icon.svg", "/icon-192.png", "/icon-512.png"] + [_m for _m in _re.findall(r'<script src="([^"]+)"', html)]
_sw = (src / "sw.js").read_text(encoding="utf-8")
_ver = _hl.sha256((html + _sw).encode()).hexdigest()[:10]
(pub / "sw.js").write_text(_sw.replace("__VERSION__", _ver).replace("__PRECACHE__", _json.dumps(_pre)), encoding="utf-8")
print("wrote public/sw.js", _ver)
print("updated vercel.json security policy:", len(_hashes), "inline script hashes")
