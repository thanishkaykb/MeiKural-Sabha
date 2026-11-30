"""Assemble public/index.html from frontend_src/ (styles, markup, QR library, translations, app script)."""
from pathlib import Path

src = Path(__file__).resolve().parent / "frontend_src"
html = (src / "head.html").read_text(encoding="utf-8") + (src / "body.html").read_text(encoding="utf-8")
fix = lambda s: s.replace("</script", "<\\/script")  # noqa: E731
qr = fix((src / "qrcode.js").read_text(encoding="utf-8"))
i18n = fix("\n".join((src / f).read_text(encoding="utf-8") for f in ["i18n_en.js", "i18n_ta.js", "i18n_hi.js", "i18n_ur.js", "i18n_more.js"]))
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
