"""Outgoing email. Real delivery only; nothing is pretended.

Configure ONE of these (Vercel → Settings → Environment Variables):

* Resend (HTTPS API):  SP_RESEND_API_KEY, SP_MAIL_FROM  (e.g. "MeiKural Sabha <no-reply@yourdomain.in>")
* Any SMTP server:     SP_SMTP_HOST, SP_SMTP_PORT (587 STARTTLS or 465 SSL), SP_SMTP_USER, SP_SMTP_PASSWORD, SP_MAIL_FROM

If neither is set, `configured()` is False and every send raises MailNotConfigured, so the API can say
plainly that email is unavailable. SP_MAIL_BACKEND=memory keeps messages in OUTBOX for automated tests
and is refused on Vercel.
"""
import json
import os
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage

OUTBOX = []  # test backend only


class MailNotConfigured(RuntimeError):
    pass


class MailFailed(RuntimeError):
    pass


def _backend():
    if os.environ.get("SP_MAIL_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return "memory"
    if os.environ.get("SP_RESEND_API_KEY") and os.environ.get("SP_MAIL_FROM"):
        return "resend"
    if os.environ.get("SP_SMTP_HOST") and os.environ.get("SP_MAIL_FROM"):
        return "smtp"
    return None


def configured() -> bool:
    return _backend() is not None


def provider() -> str:
    return _backend() or "none"


def send(to: str, subject: str, text: str):
    kind = _backend()
    if not kind:
        raise MailNotConfigured("Email sending is not configured on this server.")
    sender = os.environ.get("SP_MAIL_FROM", "MeiKural Sabha <no-reply@localhost>")
    if kind == "memory":
        OUTBOX.append({"to": to, "subject": subject, "text": text})
        return
    try:
        if kind == "resend":
            req = urllib.request.Request(
                "https://api.resend.com/emails", method="POST",
                data=json.dumps({"from": sender, "to": [to], "subject": subject, "text": text}).encode(),
                headers={"Authorization": "Bearer " + os.environ["SP_RESEND_API_KEY"], "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                if r.status >= 300:
                    raise MailFailed(f"Email provider returned HTTP {r.status}")
            return
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender, to, subject
        msg.set_content(text)
        host, port = os.environ["SP_SMTP_HOST"], int(os.environ.get("SP_SMTP_PORT", "587"))
        ctx = ssl.create_default_context()
        if port == 465:
            s = smtplib.SMTP_SSL(host, port, context=ctx, timeout=15)
        else:
            s = smtplib.SMTP(host, port, timeout=15)
            s.starttls(context=ctx)
        with s:
            if os.environ.get("SP_SMTP_USER"):
                s.login(os.environ["SP_SMTP_USER"], os.environ.get("SP_SMTP_PASSWORD", ""))
            s.send_message(msg)
    except MailFailed:
        raise
    except Exception as e:
        raise MailFailed(f"Could not send email ({type(e).__name__}).") from e
