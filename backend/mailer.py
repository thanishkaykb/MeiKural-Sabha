"""Outgoing email. Real delivery only; nothing is pretended.

Configure one or more of these (Vercel → Settings → Environment Variables). When several are set they are tried in
this order, and a later one is used only if an earlier one refuses or cannot be reached:

* Twilio SendGrid:     SENDGRID_API_KEY (starts with "SG."), SP_MAIL_FROM (a sender verified in SendGrid)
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
LAST_VIA = ""  # provider that sent the last single email
FALLBACK_REASON = ""  # why an earlier provider was skipped for it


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


def _sendgrid_key():
    k = _env("SENDGRID_API_KEY", "SP_SENDGRID_API_KEY", "TWILIO_SENDGRID_API_KEY", "SENDGRID_KEY", "SENDGRID")
    if k:
        return k
    for n, v in os.environ.items():  # any other spelling, as long as it holds a SendGrid key
        if "SENDGRID" in n.upper() and v.strip().startswith("SG."):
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


def _backends():
    """Every configured provider, in the order they are tried."""
    if os.environ.get("SP_MAIL_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return ["memory"]
    out = []
    if _sendgrid_key() and _from_env():  # SendGrid refuses any sender it has not verified, so it needs SP_MAIL_FROM
        out.append("sendgrid")
    if _resend_key():
        out.append("resend")
    if _smtp("HOST") and (_from_env() or "@" in _smtp("USER")):
        out.append("smtp")
    return out


def _backend():
    b = _backends()
    return b[0] if b else None


def status() -> dict:
    """What the admin page shows: provider, the one fixed sender address, and a warning when only test sending works."""
    kind = _backend()
    out = {"provider": kind or "none", "from": _sender() if kind else "", "warning": "", "fallbacks": _backends()[1:]}
    if kind == "resend" and not _from_env():
        out["warning"] = "test_sender"
    if _sendgrid_key() and not _from_env():
        out["warning"] = out["warning"] or "sendgrid_needs_sender"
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


def _sendgrid_post(payload, timeout):
    req = urllib.request.Request("https://api.sendgrid.com/v3/mail/send", method="POST", data=json.dumps(payload).encode(),
                                 headers={"Authorization": "Bearer " + _sendgrid_key(), "Content-Type": "application/json",
                                          "User-Agent": "meikural-sabha"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status >= 300:
                raise MailFailed(f"SendGrid returned HTTP {r.status}")
    except urllib.error.HTTPError as e:
        try:
            errs = json.loads(e.read().decode() or "{}").get("errors") or []
            msg = "; ".join(str(x.get("message") or "") for x in errs if isinstance(x, dict))
        except Exception:
            msg = ""
        raise MailFailed(f"SendGrid refused the email (HTTP {e.code}){': ' + msg[:300] if msg else ''}") from e


def _sg_from():
    f = _sender()
    if "<" in f:
        name, addr = f.split("<", 1)
        return {"email": addr.strip(" >"), "name": name.strip().strip('"') or "MeiKural Sabha"}
    return {"email": f, "name": "MeiKural Sabha"}


def configured() -> bool:
    return _backend() is not None


def provider() -> str:
    return _backend() or "none"


def _smtp_open(timeout):
    host, port = _smtp("HOST"), int(_smtp("PORT", "587"))
    ctx = ssl.create_default_context()
    if port == 465:
        s = smtplib.SMTP_SSL(host, port, context=ctx, timeout=timeout)
    else:
        s = smtplib.SMTP(host, port, timeout=timeout)
        s.starttls(context=ctx)
    if _smtp("USER"):
        s.login(_smtp("USER"), _smtp("PASSWORD") or _smtp("PASS"))
    return s


def _smtp_msg(sender, to, subject, text):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg.set_content(text)
    return msg


def _send_via(kind, to, subject, text):
    sender = _sender()
    if kind == "memory":
        OUTBOX.append({"to": to, "subject": subject, "text": text})
    elif kind == "sendgrid":
        _sendgrid_post({"personalizations": [{"to": [{"email": to}]}], "from": _sg_from(), "subject": subject,
                        "content": [{"type": "text/plain", "value": text}]}, 15)
    elif kind == "resend":
        _resend_post("https://api.resend.com/emails", {"from": sender, "to": [to], "subject": subject, "text": text}, 15)
    else:
        try:
            with _smtp_open(15) as s:
                s.send_message(_smtp_msg(sender, to, subject, text))
        except Exception as e:
            raise MailFailed(f"Could not send email ({type(e).__name__}).") from e


def send(to: str, subject: str, text: str):
    """One email. Tries each configured provider in turn; raises the first provider's reason if all of them fail."""
    kinds = _backends()
    if not kinds:
        raise MailNotConfigured("Email sending is not configured on this server.")
    global LAST_VIA, FALLBACK_REASON
    first = None
    for kind in kinds:
        try:
            _send_via(kind, to, subject, text)
            LAST_VIA, FALLBACK_REASON = kind, (str(first) if first else "")
            return
        except Exception as e:
            err = e if isinstance(e, MailFailed) else MailFailed(f"Could not send email ({type(e).__name__}).")
            first = first or err
            print(f"mail via {kind} failed: {err}", flush=True)
    raise first


def _many_via(kind, msgs):
    """Send msgs with one provider. Returns (number sent, the messages that failed, reason)."""
    sender = _sender()
    if kind == "memory":
        OUTBOX.extend({"to": m["to"], "subject": m["subject"], "text": m["text"]} for m in msgs)
        return len(msgs), [], ""
    sent, failed, err = 0, [], ""
    if kind == "sendgrid":
        groups = {}  # SendGrid sends one subject and text to up to 1000 people per request
        for m in msgs:
            groups.setdefault((m["subject"], m["text"]), []).append(m)
        for (subject, text), ms in groups.items():
            for i in range(0, len(ms), 1000):
                chunk = ms[i:i + 1000]
                try:
                    _sendgrid_post({"personalizations": [{"to": [{"email": m["to"]}]} for m in chunk], "from": _sg_from(),
                                    "subject": subject, "content": [{"type": "text/plain", "value": text}]}, 25)
                    sent += len(chunk)
                except Exception as e:
                    err = str(e) if isinstance(e, MailFailed) else f"Could not send email ({type(e).__name__})."
                    failed += chunk
        return sent, failed, err
    if kind == "resend":
        for i in range(0, len(msgs), 100):
            chunk = msgs[i:i + 100]
            try:
                _resend_post("https://api.resend.com/emails/batch",
                             [{"from": sender, "to": [m["to"]], "subject": m["subject"], "text": m["text"]} for m in chunk], 25)
                sent += len(chunk)
            except Exception as e:
                err = str(e) if isinstance(e, MailFailed) else f"Could not send email ({type(e).__name__})."
                failed += chunk
        return sent, failed, err
    i = 0
    try:
        with _smtp_open(20) as s:
            for i, m in enumerate(msgs):
                try:
                    s.send_message(_smtp_msg(sender, m["to"], m["subject"], m["text"])); sent += 1
                except Exception:
                    failed.append(m)
            i = len(msgs)
    except Exception as e:
        err = f"Could not connect to the email server ({type(e).__name__})."
        failed += msgs[i:]
    return sent, failed, err


def send_many(messages):
    """Send several emails [{"to", "subject", "text"}]. Returns (sent, failed). Messages a provider refuses are handed to
    the next configured one, so a SendGrid outage falls back to Resend or SMTP. Batches keep a notice to a whole village
    inside the hosting time limit."""
    kinds = _backends()
    if not kinds:
        raise MailNotConfigured("Email sending is not configured on this server.")
    global LAST_ERROR
    LAST_ERROR = ""
    left = [m for m in messages if m.get("to")]
    sent = 0
    for kind in kinds:
        if not left:
            break
        n, left, err = _many_via(kind, left)
        sent += n
        if err:
            LAST_ERROR = LAST_ERROR or err
            print(f"batch mail via {kind} failed: {err}", flush=True)
    if not left:
        LAST_ERROR = ""
    return sent, len(left)
