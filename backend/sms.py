"""Outgoing SMS to registered mobile numbers, sent free through an Android phone's own SIM. Real delivery only.

No paid SMS company is used. The panchayat installs a free SMS-gateway app on an Android phone with a SIM; the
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
import os
import re
import urllib.error
import urllib.request

OUTBOX = []  # test backend only
LAST_ERROR = ""
SMSGATE_DEFAULT = "https://api.sms-gate.app/3rdparty/v1/messages"
TEXTBEE_URL = "https://api.textbee.dev/api/v1/gateway/send-sms"
BATCH = 100
NAMES = {"smsgate": "SMSGate", "textbee": "textbee", "memory": "test outbox"}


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


def _backend():
    if os.environ.get("SP_SMS_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return "memory"
    u, p = _gate()
    if u and p:
        return "smsgate"
    if _env("TEXTBEE_API_KEY", "TEXTBEE_KEY"):
        return "textbee"
    return None


def configured() -> bool:
    return _backend() is not None


def daily_limit() -> int:
    try:
        return max(0, int(_env("SMS_DAILY_LIMIT", "SP_SMS_DAILY_LIMIT") or 100))
    except ValueError:
        return 100


def status() -> dict:
    kind = _backend()
    return {"provider": NAMES.get(kind, "none") if kind else "none", "daily_limit": daily_limit()}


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


def send_many(numbers, text):
    """Hand one text for many numbers to the phone. Returns (sent, failed); LAST_ERROR holds the reason after a failure."""
    global LAST_ERROR
    LAST_ERROR = ""
    kind = _backend()
    if not kind:
        raise SmsNotConfigured("SMS sending is not set up on this server.")
    nums = clean_numbers(numbers)
    if kind == "memory":
        OUTBOX.extend({"to": n, "text": text} for n in nums)
        return len(nums), 0
    sent = failed = 0
    name = NAMES[kind]
    for i in range(0, len(nums), BATCH):
        chunk = ["+91" + n for n in nums[i:i + BATCH]]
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
                failed += len(chunk)
                LAST_ERROR = f"{name} refused the SMS (HTTP {code}): " + _msg(body)
        except urllib.error.HTTPError as e:
            failed += len(chunk)
            try:
                LAST_ERROR = f"{name} refused the SMS (HTTP {e.code}): " + _msg(json.loads(e.read().decode() or "{}"))
            except Exception:  # noqa: BLE001
                LAST_ERROR = f"{name} refused the SMS (HTTP {e.code})."
            if e.code == 401:
                LAST_ERROR += " Check the username and password from the app's Home screen."
        except Exception as e:  # noqa: BLE001
            failed += len(chunk)
            LAST_ERROR = f"Could not reach {name} ({type(e).__name__})."
        if LAST_ERROR:
            print(f"sms: {LAST_ERROR}", flush=True)
    return sent, failed


def _msg(body):
    m = body.get("message") or body.get("error")
    if isinstance(m, list):
        m = " ".join(str(x) for x in m)
    return str(m or "no reason given")[:300]
