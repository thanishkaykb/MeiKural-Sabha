"""Outgoing email. Real delivery only; nothing is pretended.

Configure ONE of these (Vercel → Settings → Environment Variables):

* Resend (HTTPS API):  SP_RESEND_API_KEY, SP_MAIL_FROM  (e.g. "MeiKural Sabha <no-reply@yourdomain.in>")
* Any SMTP server:     SP_SMTP_HOST, SP_SMTP_PORT (587 STARTTLS or 465 SSL), SP_SMTP_USER, SP_SMTP_PASSWORD, SP_MAIL_FROM

Common alternative names are accepted too, so a key pasted under Resend's own name works:
RESEND_API_KEY / RESEND_KEY / SP_RESEND_KEY, MAIL_FROM / EMAIL_FROM / RESEND_FROM, SMTP_HOST / SMTP_USER / ...
With a Resend key but no sender address, Resend's shared test sender (onboarding@resend.dev) is used; Resend
only lets that reach the Resend account owner's own email until a domain is verified, which `status()` says.

If neither is set, `configured()` is False and every send raises MailNotConfigured, so the API can say
plainly that email is unavailable. SP_MAIL_BACKEND=memory keeps messages in OUTBOX for automated tests
and is refused on Vercel.
"""
import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage

OUTBOX = []  # test backend only
LAST_ERROR = ""  # last provider refusal from send_many, shown to the sender


class MailNotConfigured(RuntimeError):
    pass


class MailFailed(RuntimeError):
    pass


TEST_SENDER = "MeiKural Sabha <onboarding@resend.dev>"


def _env(*names):
    for n in names:
        v = (os.environ.get(n) or "").strip().strip('"').strip("'").strip()
        if v:
            return v
    return ""


def _resend_key():
    k = _env("SP_RESEND_API_KEY", "RESEND_API_KEY", "SP_RESEND_KEY", "RESEND_KEY", "RESEND_API", "RESEND_TOKEN", "RESEND")
    if k:
        return k
    for n, v in os.environ.items():  # any other spelling, e.g. "Resend_Api_Key" or "SP_RESEND_APIKEY"
        if "RESEND" in n.upper() and v.strip().startswith("re_"):
            return v.strip()
    return ""


def _smtp(name, default=""):
    return _env("SP_SMTP_" + name, "SMTP_" + name) or default


def _from_env():
    return _env("SP_MAIL_FROM", "MAIL_FROM", "EMAIL_FROM", "RESEND_FROM", "SP_EMAIL_FROM", "SENDER_EMAIL", "FROM_EMAIL")


def _sender():
    f = _from_env()
    if f and "<" not in f and "@" in f:
        f = f"MeiKural Sabha <{f}>"
    if f:
        return f
    if _backend() == "resend":
        return TEST_SENDER
    if _backend() == "smtp" and "@" in _smtp("USER"):
        return f"MeiKural Sabha <{_smtp('USER')}>"
    return "MeiKural Sabha <no-reply@localhost>"


def _backend():
    if os.environ.get("SP_MAIL_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return "memory"
    if _resend_key():
        return "resend"
    if _smtp("HOST") and (_from_env() or "@" in _smtp("USER")):
        return "smtp"
    return None


def status() -> dict:
    """What the admin page shows: provider, the one fixed sender address, and a warning when only test sending works."""
    kind = _backend()
    out = {"provider": kind or "none", "from": _sender() if kind else "", "warning": ""}
    if kind == "resend" and not _from_env():
        out["warning"] = "test_sender"
    return out


def _resend_post(url, payload, timeout):
    req = urllib.request.Request(url, method="POST", data=json.dumps(payload).encode(),
                                 headers={"Authorization": "Bearer " + _resend_key(), "Content-Type": "application/json",
                                          "User-Agent": "meikural-sabha"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status >= 300:
                raise MailFailed(f"Email provider returned HTTP {r.status}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode() or "{}").get("message") or ""
        except Exception:
            msg = ""
        raise MailFailed(f"Resend refused the email (HTTP {e.code}){': ' + msg[:300] if msg else ''}") from e


def configured() -> bool:
    return _backend() is not None


def provider() -> str:
    return _backend() or "none"


def send(to: str, subject: str, text: str):
    kind = _backend()
    if not kind:
        raise MailNotConfigured("Email sending is not configured on this server.")
    sender = _sender()
    if kind == "memory":
        OUTBOX.append({"to": to, "subject": subject, "text": text})
        return
    try:
        if kind == "resend":
            _resend_post("https://api.resend.com/emails", {"from": sender, "to": [to], "subject": subject, "text": text}, 15)
            return
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, to, subject
        msg.set_content(text)
        host, port = _smtp("HOST"), int(_smtp("PORT", "587"))
        ctx = ssl.create_default_context()
        if port == 465:
            s = smtplib.SMTP_SSL(host, port, context=ctx, timeout=15)
        else:
            s = smtplib.SMTP(host, port, timeout=15)
            s.starttls(context=ctx)
        with s:
            if _smtp("USER"):
                s.login(_smtp("USER"), _smtp("PASSWORD") or _smtp("PASS"))
            s.send_message(msg)
    except MailFailed:
        raise
    except Exception as e:
        raise MailFailed(f"Could not send email ({type(e).__name__}).") from e


def send_many(messages):
    """Send several emails [{"to", "subject", "text"}]. Returns (sent, failed). Resend gets batches of 100 in one request
    each, SMTP reuses one connection, so a notice to a whole village fits in the hosting time limit."""
    kind = _backend()
    if not kind:
        raise MailNotConfigured("Email sending is not configured on this server.")
    msgs = [m for m in messages if m.get("to")]
    sender = _sender()
    sent = failed = 0
    global LAST_ERROR
    LAST_ERROR = ""
    if kind == "memory":
        OUTBOX.extend({"to": m["to"], "subject": m["subject"], "text": m["text"]} for m in msgs)
        return len(msgs), 0
    if kind == "resend":
        for i in range(0, len(msgs), 100):
            chunk = msgs[i:i + 100]
            try:
                _resend_post("https://api.resend.com/emails/batch",
                             [{"from": sender, "to": [m["to"]], "subject": m["subject"], "text": m["text"]} for m in chunk], 25)
                sent += len(chunk)
            except Exception as e:
                LAST_ERROR = str(e) if isinstance(e, MailFailed) else f"Could not send email ({type(e).__name__})."
                print(f"batch mail failed: {LAST_ERROR}", flush=True)
                failed += len(chunk)
        return sent, failed
    host, port = _smtp("HOST"), int(_smtp("PORT", "587"))
    ctx = ssl.create_default_context()
    try:
        s = smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) if port == 465 else smtplib.SMTP(host, port, timeout=20)
        with s:
            if port != 465:
                s.starttls(context=ctx)
            if _smtp("USER"):
                s.login(_smtp("USER"), _smtp("PASSWORD") or _smtp("PASS"))
            for m in msgs:
                msg = EmailMessage()
                msg["From"], msg["To"], msg["Subject"] = sender, m["to"], m["subject"]
                msg.set_content(m["text"])
                try:
                    s.send_message(msg); sent += 1
                except Exception:
                    failed += 1
    except Exception as e:
        LAST_ERROR = f"Could not connect to the email server ({type(e).__name__})."
        print(f"smtp failed: {type(e).__name__}", flush=True)
        failed += len(msgs) - sent
    return sent, failed
