"""Outgoing SMS to registered mobile numbers (India). Real delivery only; nothing is pretended.

Provider: Fast2SMS (fast2sms.com). Set FAST2SMS_API_KEY in Vercel (Settings → Environment Variables), then redeploy.
* Without DLT registration the "Quick SMS" route (route=q) is used: the sender shows as a random number, Fast2SMS may
  review messages before delivery, and each SMS costs more than DLT SMS. A ₹100 recharge is needed before the first send.
* With DLT (a registered sender ID and an approved template), set FAST2SMS_SENDER_ID and FAST2SMS_TEMPLATE_ID too:
  the DLT route is then used, which is cheaper and shows the panchayat's sender name. The template must have one
  variable ({#var#}) that takes the whole notice text.

SP_SMS_BACKEND=memory keeps messages in OUTBOX for automated tests and is refused on Vercel.
"""
import json
import os
import re
import urllib.error
import urllib.request

OUTBOX = []  # test backend only
LAST_ERROR = ""
URL = "https://www.fast2sms.com/dev/bulkV2"
BATCH = 500


class SmsNotConfigured(RuntimeError):
    pass


def _env(*names):
    for n in names:
        v = (os.environ.get(n) or "").strip().strip('"').strip("'").strip()
        if v:
            return v
    return ""


# Names of the Vercel settings that may hold the Fast2SMS key (names only, never the key itself)
KEY_VARS = ("FAST2SMS_API_KEY", "SP_FAST2SMS_API_KEY", "FAST2SMS_KEY", "SP_SMS_API_KEY", "FAST2SMS")


def _key():
    return _env(*KEY_VARS)


def _backend():
    if os.environ.get("SP_SMS_BACKEND") == "memory" and not os.environ.get("VERCEL"):
        return "memory"
    return "fast2sms" if _key() else None


def configured() -> bool:
    return _backend() is not None


def status() -> dict:
    kind = _backend()
    dlt = bool(_env("FAST2SMS_SENDER_ID") and _env("FAST2SMS_TEMPLATE_ID"))
    return {"provider": kind or "none", "route": ("dlt" if dlt else "quick") if kind == "fast2sms" else ""}


def clean_numbers(numbers):
    """10-digit Indian mobile numbers, each once."""
    out, seen = [], set()
    for n in numbers:
        d = re.sub(r"\D", "", str(n or ""))[-10:]
        if re.fullmatch(r"[6-9]\d{9}", d) and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def send_many(numbers, text):
    """Send one text to many numbers. Returns (sent, failed); LAST_ERROR holds the provider's reason after a failure."""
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
    sender, template = _env("FAST2SMS_SENDER_ID"), _env("FAST2SMS_TEMPLATE_ID")
    for i in range(0, len(nums), BATCH):
        chunk = nums[i:i + BATCH]
        if sender and template:
            payload = {"route": "dlt", "sender_id": sender, "message": template, "variables_values": text[:500],
                       "numbers": ",".join(chunk), "flash": 0}
        else:
            payload = {"route": "q", "message": text, "numbers": ",".join(chunk), "flash": 0}
            if not text.isascii():
                payload["language"] = "unicode"
        req = urllib.request.Request(URL, method="POST", data=json.dumps(payload).encode(),
                                     headers={"authorization": _key(), "Content-Type": "application/json",
                                              "accept": "application/json", "User-Agent": "meikural-sabha"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                body = json.loads(r.read().decode() or "{}")
            if body.get("return") is True:
                sent += len(chunk)
            else:
                failed += len(chunk)
                LAST_ERROR = "Fast2SMS refused the SMS: " + _msg(body)
        except urllib.error.HTTPError as e:
            failed += len(chunk)
            try:
                LAST_ERROR = f"Fast2SMS refused the SMS (HTTP {e.code}): " + _msg(json.loads(e.read().decode() or "{}"))
            except Exception:
                LAST_ERROR = f"Fast2SMS refused the SMS (HTTP {e.code})."
        except Exception as e:  # noqa: BLE001
            failed += len(chunk)
            LAST_ERROR = f"Could not reach Fast2SMS ({type(e).__name__})."
        if LAST_ERROR:
            print(f"sms: {LAST_ERROR}", flush=True)
    return sent, failed


def _msg(body):
    m = body.get("message")
    if isinstance(m, list):
        m = " ".join(str(x) for x in m)
    return str(m or body.get("status_code") or "no reason given")[:300]
