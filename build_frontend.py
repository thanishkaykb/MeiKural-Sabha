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
