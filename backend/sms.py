"""Outgoing SMS to registered mobile numbers. Real delivery only.

0. Twilio (paid, YKB asked for it on 8 Dec 2026) - tried first when set. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and
   either TWILIO_FROM_NUMBER (a Twilio number or a DLT-approved sender ID) or TWILIO_MESSAGING_SERVICE_SID.
   An API key may stand in for the auth token: TWILIO_API_KEY_SID + TWILIO_API_KEY_SECRET.
   Messages Twilio refuses are handed to the free phone gateway below, if that is also set.

The free options: the panchayat installs a free SMS-gateway app on an Android phone with a SIM; the
website hands each notice to that phone, and the phone sends the SMS from its own number on its own plan.

1. SMSGate (sms-gate.app, free and open source, Apache-2.0) - recommended, no message cap of its own.
   Set SMSGATE_USERNAME and SMSGATE_PASSWORD in Vercel (shown on the app's Home screen after "Cloud server" is on).
   SMSGATE_URL may point to a self-hosted server instead of the public one.
2. textbee (textbee.dev) - free plan: 50 SMS a day, 300 a month. Set TEXTBEE_API_KEY.

The phone must stay switched on, with mobile data or Wi-Fi, and the SIM plan's own SMS limit applies (many Indian
prepaid packs allow about 100 SMS a day). SMS_DAILY_LIMIT (default 100) stops the site from going past that.

SP_SMS_BACKEND=memory keeps messages in OUTBOX for automated tests and is refused on Vercel.
"""
import base64
import json
from concurrent.futures import ThreadPoolExecutor
import os
import re
import urllib.error
import urllib.parse
import urllib.request

OUTBOX = []  # test backend only
LAST_ERROR = ""
LAST_VIA = ""  # provider that sent the last message
FALLBACK_REASON = ""  # why an earlier provider was skipped last time
SMSGATE_DEFAULT = "https://api.sms-gate.app/3rdparty/v1/messages"
TEXTBEE_URL = "https://api.textbee.dev/api/v1/gateway/send-sms"
BATCH = 100
TWILIO_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
NAMES = {"twilio": "Twilio", "smsgate": "SMSGate", "textbee": "textbee", "memory": "test outbox"}


class SmsNotConfigured(RuntimeError):
    pass


def _env(*names):
    for n in names:
        v = (os.environ.get(n) or "").strip().strip('"').strip("'").strip()
        if v:
            return v
    return ""


def _gate():
    return _env("SMSGATE_USERNAME", "SMSGATE_USER", "SMS_GATE_USERNAME"), _env("SMSGATE_PASSWORD", "SMSGATE_PASS", "SMS_GATE_PASSWORD")


def _twilio():
    """(account sid, auth user, auth secret, sender params) or None."""
    sid = _env("TWILIO_ACCOUNT_SID", "TWILIO_SID", "SP_TWILIO_ACCOUNT_SID")
    key, secret = _env("TWILIO_API_KEY_SID", "TWILIO_API_KEY"), _env("TWILIO_API_KEY_SECRET", "TWILIO_API_SECRET")
    token = _env("TWILIO_AUTH_TOKEN", "TWILIO_TOKEN", "SP_TWILIO_AUTH_TOKEN")
    msid = _env("TWILIO_MESSAGING_SERVICE_SID", "TWILIO_MESSAGING_SID")
    frm = _env("TWILIO_FROM_NUMBER", "TWILIO_SMS_FROM", "TWILIO_PHONE_NUMBER", "TWILIO_FROM", "TWILIO_NUMBER", "TWILIO_SENDER_ID")
    user, pw = (key, secret) if key and secret else (sid, token)
    if not (sid and user and pw and (msid or frm)):
        return None
    return sid, user, pw, ({"MessagingServiceSid": msid} if msid else {"From": frm})


def _backends():
    """Every configured way to send, in the order they are tried."""
    if os.environ.get("SP_SMS_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return ["memory"]
    out = []
    if _twilio():
        out.append("twilio")
    u, p = _gate()
    if u and p:
        out.append("smsgate")
    if _env("TEXTBEE_API_KEY", "TEXTBEE_KEY"):
        out.append("textbee")
    return out


def _backend():
    b = _backends()
    return b[0] if b else None


def configured() -> bool:
    return _backend() is not None


def daily_limit() -> int:
    try:
        return max(0, int(_env("SMS_DAILY_LIMIT", "SP_SMS_DAILY_LIMIT") or 100))
    except ValueError:
        return 100


def status() -> dict:
    kind = _backend()
    return {"provider": NAMES.get(kind, "none") if kind else "none", "daily_limit": daily_limit(),
            "fallbacks": [NAMES[k] for k in _backends()[1:]]}


def clean_numbers(numbers):
    """10-digit Indian mobile numbers, each once."""
    out, seen = [], set()
    for n in numbers:
        d = re.sub(r"\D", "", str(n or ""))[-10:]
        if re.fullmatch(r"[6-9]\d{9}", d) and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def _post(url, payload, headers):
    req = urllib.request.Request(url, method="POST", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "accept": "application/json",
                                          "User-Agent": "meikural-sabha", **headers})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.status, json.loads(r.read().decode() or "{}")


def _twilio_one(number, text):
    """One SMS through Twilio's Messages API. Returns '' when accepted, else the reason."""
    sid, user, pw, sender = _twilio()
    auth = base64.b64encode(f"{user}:{pw}".encode()).decode()
    data = urllib.parse.urlencode({"To": number, "Body": text, **sender}).encode()
    req = urllib.request.Request(TWILIO_URL.format(sid=sid), method="POST", data=data,
                                 headers={"Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded",
                                          "User-Agent": "meikural-sabha"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return "" if 200 <= r.status < 300 else f"Twilio refused the SMS (HTTP {r.status})."
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
            why = f"{body.get('message') or 'no reason given'}" + (f" (Twilio error {body['code']})" if body.get("code") else "")
        except Exception:  # noqa: BLE001
            why = "no reason given"
        return f"Twilio refused the SMS (HTTP {e.code}): {why[:300]}"
    except Exception as e:  # noqa: BLE001
        return f"Could not reach Twilio ({type(e).__name__})."


def _many_via(kind, nums, text):
    """Send with one provider. Returns (sent, numbers that failed, reason)."""
    if kind == "memory":
        OUTBOX.extend({"to": n, "text": text} for n in nums)
        return len(nums), [], ""
    if kind == "twilio":  # one request per number; a few at a time so a village fits in the time limit
        with ThreadPoolExecutor(max_workers=8) as ex:
            errs = list(ex.map(lambda n: _twilio_one("+91" + n, text), nums))
        failed = [n for n, e in zip(nums, errs) if e]
        return len(nums) - len(failed), failed, next((e for e in errs if e), "")
    sent, failed, err = 0, [], ""
    name = NAMES[kind]
    for i in range(0, len(nums), BATCH):
        part = nums[i:i + BATCH]
        chunk = ["+91" + n for n in part]
        try:
            if kind == "smsgate":
                u, p = _gate()
                auth = base64.b64encode(f"{u}:{p}".encode()).decode()
                code, body = _post(_env("SMSGATE_URL") or SMSGATE_DEFAULT,
                                   {"textMessage": {"text": text}, "phoneNumbers": chunk},
                                   {"Authorization": "Basic " + auth})
            else:
                code, body = _post(TEXTBEE_URL, {"recipients": chunk, "message": text},
                                   {"x-api-key": _env("TEXTBEE_API_KEY", "TEXTBEE_KEY")})
            if 200 <= code < 300:
                sent += len(chunk)
            else:
                failed += part
                err = f"{name} refused the SMS (HTTP {code}): " + _msg(body)
        except urllib.error.HTTPError as e:
            failed += part
            try:
                err = f"{name} refused the SMS (HTTP {e.code}): " + _msg(json.loads(e.read().decode() or "{}"))
            except Exception:  # noqa: BLE001
                err = f"{name} refused the SMS (HTTP {e.code})."
            if e.code == 401:
                err += " Check the username and password from the app's Home screen."
        except Exception as e:  # noqa: BLE001
            failed += part
            err = f"Could not reach {name} ({type(e).__name__})."
    return sent, failed, err


def send_many(numbers, text):
    """Send one text to many numbers. Returns (sent, failed); LAST_ERROR holds the first reason after a failure.
    Numbers the first provider refuses are handed to the next configured one."""
    global LAST_ERROR, LAST_VIA, FALLBACK_REASON
    LAST_ERROR = LAST_VIA = FALLBACK_REASON = ""
    kinds = _backends()
    if not kinds:
        raise SmsNotConfigured("SMS sending is not set up on this server.")
    left = clean_numbers(numbers)
    sent = 0
    for kind in kinds:
        if not left:
            break
        n, left, err = _many_via(kind, left, text)
        sent += n
        if n:
            LAST_VIA = NAMES[kind]
        if err:
            LAST_ERROR = LAST_ERROR or err
            print(f"sms via {kind}: {err}", flush=True)
    if not left:
        FALLBACK_REASON, LAST_ERROR = LAST_ERROR, ""
    return sent, len(left)


def send_one(number, text) -> bool:
    """One SMS, e.g. a password code. True when a provider accepted it."""
    return send_many([number], text)[0] == 1


def _msg(body):
    m = body.get("message") or body.get("error")
    if isinstance(m, list):
        m = " ".join(str(x) for x in m)
    return str(m or "no reason given")[:300]


# ---------------------------------------------------------------- WhatsApp (Twilio)
# TWILIO_ACCOUNT_SID + TWILIO_AUTH_TOKEN, and TWILIO_WHATSAPP_FROM (your WhatsApp sender, e.g. whatsapp:+9180xxxxxxx) or,
# for testing, TWILIO_SANDBOX_CODE (Twilio's sandbox +14155238886; each phone must first send "join <code>" to it).
# WhatsApp only lets a business start a conversation with a Meta-approved template. Set TWILIO_WHATSAPP_CONTENT_SID to a
# template whose body has one variable, e.g. "MeiKural Sabha: {{1}}", and every message is sent through it.
WA_SANDBOX = "whatsapp:+14155238886"


def _wa():
    sid = _env("TWILIO_ACCOUNT_SID", "TWILIO_SID", "SP_TWILIO_ACCOUNT_SID")
    key, secret = _env("TWILIO_API_KEY_SID", "TWILIO_API_KEY"), _env("TWILIO_API_KEY_SECRET", "TWILIO_API_SECRET")
    token = _env("TWILIO_AUTH_TOKEN", "TWILIO_TOKEN", "SP_TWILIO_AUTH_TOKEN")
    user, pw = (key, secret) if key and secret else (sid, token)
    frm = _env("TWILIO_WHATSAPP_FROM", "TWILIO_WHATSAPP_NUMBER") or (WA_SANDBOX if _env("TWILIO_SANDBOX_CODE") else "")
    if not (sid and user and pw and frm):
        return None
    return sid, user, pw, frm if frm.startswith("whatsapp:") else "whatsapp:" + frm


def whatsapp_configured() -> bool:
    if os.environ.get("SP_SMS_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return True
    return _wa() is not None


def whatsapp_daily_limit() -> int:
    try:
        return max(0, int(_env("WHATSAPP_DAILY_LIMIT", "SP_WHATSAPP_DAILY_LIMIT") or 200))
    except ValueError:
        return 200


WA_OUTBOX = []  # test backend only
WA_LAST_ERROR = ""


def whatsapp_payload(frm, to, text):
    """Twilio form fields for one WhatsApp message: through the approved template when one is set, else free text."""
    content = _env("TWILIO_WHATSAPP_CONTENT_SID", "TWILIO_CONTENT_SID")
    data = {"From": frm, "To": "whatsapp:" + to}
    if content:
        data.update({"ContentSid": content, "ContentVariables": json.dumps({"1": text[:1000]})})
    else:
        data["Body"] = text[:1500]
    return data


def _wa_one(number, text):
    sid, user, pw, frm = _wa()
    auth = base64.b64encode(f"{user}:{pw}".encode()).decode()
    req = urllib.request.Request(TWILIO_URL.format(sid=sid), method="POST",
                                 data=urllib.parse.urlencode(whatsapp_payload(frm, number, text)).encode(),
                                 headers={"Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded",
                                          "User-Agent": "meikural-sabha"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return "" if 200 <= r.status < 300 else f"Twilio refused the WhatsApp message (HTTP {r.status})."
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
            why = f"{body.get('message') or 'no reason given'}" + (f" (Twilio error {body['code']})" if body.get("code") else "")
        except Exception:  # noqa: BLE001
            why = "no reason given"
        return f"Twilio refused the WhatsApp message (HTTP {e.code}): {why[:300]}"
    except Exception as e:  # noqa: BLE001
        return f"Could not reach Twilio ({type(e).__name__})."


def whatsapp_send_many(numbers, text):
    """One text to many WhatsApp numbers (Indian mobiles). Returns (sent, failed); WA_LAST_ERROR holds the first reason."""
    global WA_LAST_ERROR
    WA_LAST_ERROR = ""
    nums = clean_numbers(numbers)
    if os.environ.get("SP_SMS_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        WA_OUTBOX.extend({"to": n, "text": text} for n in nums)
        return len(nums), 0
    if not _wa():
        raise SmsNotConfigured("WhatsApp sending is not set up on this server.")
    with ThreadPoolExecutor(max_workers=8) as ex:
        errs = list(ex.map(lambda n: _wa_one("+91" + n, text), nums))
    WA_LAST_ERROR = next((e for e in errs if e), "")
    if WA_LAST_ERROR:
        print(f"whatsapp: {WA_LAST_ERROR}", flush=True)
    failed = sum(1 for e in errs if e)
    return len(nums) - failed, failed


# ---------------------------------------------------------------- set-up check and test (admin page)
def setup_check() -> list:
    """Which messaging settings the server can see (names only, never values), so a missing or misspelt variable shows."""
    has = lambda *n: bool(_env(*n))  # noqa: E731
    return [
        {"name": "TWILIO_ACCOUNT_SID", "ok": has("TWILIO_ACCOUNT_SID", "TWILIO_SID", "SP_TWILIO_ACCOUNT_SID")
         and _env("TWILIO_ACCOUNT_SID", "TWILIO_SID", "SP_TWILIO_ACCOUNT_SID").startswith("AC")},
        {"name": "TWILIO_AUTH_TOKEN", "ok": has("TWILIO_AUTH_TOKEN", "TWILIO_TOKEN", "SP_TWILIO_AUTH_TOKEN", "TWILIO_API_KEY_SECRET")},
        {"name": "TWILIO_FROM_NUMBER", "ok": has("TWILIO_FROM_NUMBER", "TWILIO_SMS_FROM", "TWILIO_PHONE_NUMBER", "TWILIO_FROM",
                                                 "TWILIO_NUMBER", "TWILIO_SENDER_ID", "TWILIO_MESSAGING_SERVICE_SID")},
        {"name": "TWILIO_WHATSAPP_FROM", "ok": has("TWILIO_WHATSAPP_FROM", "TWILIO_WHATSAPP_NUMBER", "TWILIO_SANDBOX_CODE")},
        {"name": "TWILIO_WHATSAPP_CONTENT_SID", "ok": has("TWILIO_WHATSAPP_CONTENT_SID", "TWILIO_CONTENT_SID"), "optional": True},
        {"name": "CRON_SECRET", "ok": has("CRON_SECRET")},
    ]


# Twilio error codes seen when an SMS to India is accepted but never delivered, in plain words
DELIVERY_REASONS = {
    "30003": "The phone is switched off or out of coverage.",
    "30004": "The number has blocked messages (DND or blocked sender).",
    "30005": "The number does not exist.",
    "30006": "The number cannot receive SMS (landline or unreachable network).",
    "30007": "The mobile network filtered it as spam. In India, SMS needs a DLT-registered sender ID and template.",
    "30008": "The network could not deliver it (unknown reason).",
    "30032": "Toll-free number not verified.",
    "30034": "Blocked: the sender is not registered. In India, register your sender ID and template on DLT and add them to Twilio.",
    "21608": "This is a Twilio trial account: it can only text numbers verified in the Twilio console. Verify the number or upgrade the account.",
    "21408": "Twilio is not allowed to send SMS to India on this account. Turn India on in Twilio → Messaging → Settings → Geo permissions.",
    "21211": "The phone number is not valid.",
    "21606": "The 'from' number cannot send SMS. Use an SMS-capable Twilio number or a Messaging Service.",
    "21659": "The 'from' number is not a Twilio number on this account.",
    "20003": "Twilio rejected the Account SID or Auth Token.",
}


def _explain(text):
    for code, why in DELIVERY_REASONS.items():
        if code in (text or ""):
            return f"{text} — {why}"
    return text


def twilio_test(number, text, wait=(2.5, 3.5, 4.0)) -> dict:
    """Send one SMS through Twilio and follow its delivery status for a few seconds, so the admin sees the real result."""
    import time as _t
    if not _twilio():
        return {"ok": False, "error": "Twilio SMS is not fully set up (see the list above)."}
    sid, user, pw, sender = _twilio()
    auth = base64.b64encode(f"{user}:{pw}".encode()).decode()
    hdr = {"Authorization": "Basic " + auth, "User-Agent": "meikural-sabha"}
    req = urllib.request.Request(TWILIO_URL.format(sid=sid), method="POST",
                                 data=urllib.parse.urlencode({"To": "+91" + number, "Body": text, **sender}).encode(),
                                 headers={**hdr, "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            msid = json.loads(r.read().decode() or "{}").get("sid")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
            msg = f"Twilio error {body.get('code')}: {body.get('message')}"
        except Exception:  # noqa: BLE001
            msg = f"Twilio refused the SMS (HTTP {e.code})."
        return {"ok": False, "error": _explain(msg)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"Could not reach Twilio ({type(e).__name__})."}
    status = "queued"
    for pause in wait:
        _t.sleep(pause)
        try:
            with urllib.request.urlopen(urllib.request.Request(TWILIO_URL.format(sid=sid).replace(".json", f"/{msid}.json"),
                                                               headers=hdr), timeout=15) as r:
                j = json.loads(r.read().decode() or "{}")
        except Exception:  # noqa: BLE001
            break
        status = j.get("status") or status
        if status in ("failed", "undelivered"):
            return {"ok": False, "status": status, "error": _explain(f"Twilio error {j.get('error_code')}: {j.get('error_message') or status}")}
        if status == "delivered":
            break
    return {"ok": True, "status": status}
