"""
Outgoing reminders over WhatsApp or SMS using Twilio's REST API (no SDK needed).

WhatsApp (recommended for India, free while testing):
  Twilio Sandbox. Each recipient must first send "join <code>" to the sandbox number.
  Free-form messages are allowed for 24 h after the recipient last messaged the sandbox,
  and the sandbox session expires 3 days after joining.
SMS:
  Commercial SMS to Indian numbers needs TRAI DLT registration (takes days). Without it,
  Twilio uses an international route: one-way, random sender ID, delivery not guaranteed.
"""
import os
import re
import time
import requests

SANDBOX_NUMBER = "+14155238886"
API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

ERRORS = {
    "63015": "This number hasn't joined the WhatsApp sandbox yet (or joined over 3 days ago). "
             "From that phone, send the join message shown on the Care page, then try again.",
    "63016": "WhatsApp only allows these messages within 24 hours of the person last messaging the sandbox. "
             "From that phone, send any message (e.g. 'hi') to the sandbox number, then try again.",
    "21608": "Twilio trial accounts can only text verified numbers. Verify this number in the Twilio console, or use WhatsApp.",
    "21211": "This phone number isn't valid. Use a 10-digit Indian mobile number.",
    "21614": "This number can't receive SMS. Use WhatsApp instead.",
    "20003": "Twilio rejected the Account SID or Auth Token. The portal administrator needs to check the Twilio settings.",
    "21606": "The SMS 'from' number isn't an SMS-capable Twilio number. The portal administrator needs to check TWILIO_SMS_FROM.",
    "21408": "Twilio isn't allowed to send SMS to India on this account. Enable India in Twilio's SMS geo permissions, or use WhatsApp.",
    "21610": "This person has replied STOP to the sandbox, so Twilio blocks messages to them. They should send START, then the join message again.",
    "21212": "The 'from' number isn't valid. Leave TWILIO_WHATSAPP_FROM as whatsapp:+14155238886 for the sandbox.",
    "63007": "Twilio can't send WhatsApp from this number. Open Messaging → Try it out → Send a WhatsApp message in the Twilio Console once to activate the sandbox.",
    "63018": "Too many messages too quickly. Wait a minute and try again.",
    "63038": "The Twilio sandbox's daily message limit is used up. Try again tomorrow.",
    "20404": "Twilio couldn't find this account. The portal administrator needs to check the Twilio settings.",
}


class NotifyError(Exception):
    """Readable reason. transient=True means it may work if tried again shortly (network, rate limit, Twilio busy)."""
    def __init__(self, msg, transient=False):
        super().__init__(msg)
        self.transient = transient


def normalize_phone(raw):
    """'98765 43210' / '098765-43210' / '+91 98765 43210' -> '+919876543210'. Returns None if invalid."""
    if not raw:
        return None
    digits = re.sub(r"[^\d+]", "", str(raw))
    if digits.startswith("+"):
        return digits if 10 <= len(digits) - 1 <= 15 else None
    digits = digits.lstrip("0")
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    return None


def mask(phone):
    return phone[:3] + " ••••• " + phone[-3:] if phone and len(phone) > 7 else ""


def _sms_from():
    for n in ("TWILIO_SMS_FROM", "TWILIO_FROM_NUMBER", "TWILIO_PHONE_NUMBER"):
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""


def _creds():
    return os.environ.get("TWILIO_ACCOUNT_SID", "").strip(), os.environ.get("TWILIO_AUTH_TOKEN", "").strip()


def channels():
    sid, tok = _creds()
    ok = bool(sid and tok)
    return {
        "whatsapp": ok,
        "sms": ok and bool(_sms_from()),
        "sandbox_number": os.environ.get("TWILIO_WHATSAPP_FROM", SANDBOX_NUMBER).replace("whatsapp:", ""),
        "sandbox_code": os.environ.get("TWILIO_SANDBOX_CODE", "").strip(),
        "account": (sid[:4] + "…" + sid[-4:]) if ok and len(sid) > 8 else "",
        "sms_from": _sms_from(),
    }


def send(channel, to_phone, body):
    """Send one message. Returns Twilio message SID; raises NotifyError with a readable reason."""
    sid, tok = _creds()
    if not (sid and tok):
        raise NotifyError("WhatsApp/SMS isn't set up. Ask the portal administrator to set up Twilio.")
    to = normalize_phone(to_phone)
    if not to:
        raise NotifyError("No valid phone number for this person. Add one under Medicine reminders → WhatsApp & SMS.")
    if channel == "whatsapp":
        import sms as _site_sms  # the site's own Twilio helper: uses the approved template (TWILIO_WHATSAPP_CONTENT_SID) if set
        frm = os.environ.get("TWILIO_WHATSAPP_FROM", SANDBOX_NUMBER)
        data = _site_sms.whatsapp_payload(frm if frm.startswith("whatsapp:") else "whatsapp:" + frm, to, body)
    elif channel == "sms":
        frm = _sms_from()
        if not frm:
            raise NotifyError("SMS needs TWILIO_SMS_FROM (a Twilio number) in the server settings. WhatsApp works without it.")
        data = {"From": frm, "To": to, "Body": body[:600]}
    else:
        raise NotifyError(f"Unknown channel {channel}.")
    try:
        r = requests.post(API.format(sid=sid), data=data, auth=(sid, tok), timeout=20)
    except requests.RequestException:
        raise NotifyError("Couldn't reach Twilio. Check the internet connection and try again.", transient=True)
    if r.status_code in (200, 201):
        msid = r.json().get("sid")
        _confirm(sid, tok, msid)
        return msid
    try:
        j = r.json()
    except ValueError:
        raise NotifyError(f"Twilio returned an error ({r.status_code}).", transient=r.status_code >= 500)
    code = str(j.get("code", ""))
    raise NotifyError(ERRORS.get(code, f"Twilio error {code}: {(j.get('message') or '')[:160]}"),
                      transient=r.status_code >= 500 or r.status_code == 429 or code == "63018")


def _confirm(sid, tok, msid, wait=(2.5, 3.5)):
    """WhatsApp failures (not joined, outside 24h window) are often reported a few seconds after
    Twilio accepts the message. Check the status briefly so we don't report a silent failure as sent."""
    if not msid:
        return
    url = API.format(sid=sid).replace(".json", f"/{msid}.json")
    for pause in wait:
        time.sleep(pause)
        try:
            j = requests.get(url, auth=(sid, tok), timeout=15).json()
        except Exception:
            return                                   # can't check; assume accepted
        status = j.get("status")
        if status in ("failed", "undelivered"):
            code = str(j.get("error_code") or "")
            raise NotifyError(ERRORS.get(code, f"Message not delivered (Twilio error {code or status})."))
        if status in ("sent", "delivered", "read"):
            return


def verify(sid, token):
    """Check an Account SID + Auth Token against Twilio. Raises NotifyError with a readable reason."""
    try:
        r = requests.get(f"https://api.twilio.com/2010-04-01/Accounts/{sid}.json", auth=(sid, token), timeout=15)
    except requests.RequestException:
        raise NotifyError("Couldn't reach Twilio. Check the internet connection.")
    if r.status_code in (401, 403):
        raise NotifyError("Twilio rejected that Account SID or Auth Token. Copy both again from the Twilio Console home page "
                          "(click 'Show' next to Auth Token). If your browser filled in your ReportMate email or password, clear them first.")
    if r.status_code == 404:
        raise NotifyError("Twilio has no account with that Account SID. Copy it again from the Twilio Console home page.")
    if r.status_code != 200:
        raise NotifyError(f"Twilio returned an error ({r.status_code}). Try again in a minute.")
    try:
        if r.json().get("status") in ("suspended", "closed"):
            raise NotifyError("This Twilio account is suspended or closed. Check it in the Twilio Console.")
    except ValueError:
        pass


def check_sid(sid):
    """Readable reason why this can't be an Account SID, or None if it looks right."""
    if not sid:
        return "Enter the Account SID from the Twilio Console home page."
    if "@" in sid:
        return ("That's an email address, not an Account SID. Your browser may have filled it in. "
                "Copy the Account SID (starts with AC, 34 characters) from the Twilio Console home page.")
    if sid[:2].upper() == "SK":
        return "That's an API Key SID (starts with SK). Use the Account SID instead: it starts with AC and is on the Console home page."
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}", sid):
        return f"The Account SID should start with AC and be 34 characters long (this one has {len(sid)})."
    return None


def check_token(token):
    if not token:
        return "Enter the Auth Token (Twilio Console home page → Auth Token → Show)."
    if "@" in token or " " in token:
        return "That doesn't look like a Twilio Auth Token. Copy it from the Twilio Console home page (click 'Show')."
    if not re.fullmatch(r"[0-9a-fA-F]{32}", token):
        return (f"A Twilio Auth Token is 32 letters and numbers (this one has {len(token)}). "
                "If your browser filled in a saved password, clear it and paste the Auth Token instead.")
    return None


def clean_code(code):
    """'join lucky-tiger' / 'Join Lucky-Tiger ' -> 'lucky-tiger'."""
    code = (code or "").strip().strip('"').strip("'")
    if code.lower().startswith("join "):
        code = code[5:]
    return code.strip().lower()


def configure(*_a, **_k):
    """MeiKural Sabha: Twilio is configured by the server operator through environment variables
    (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_SANDBOX_CODE, TWILIO_SMS_FROM), never by a citizen in the app."""
    raise NotifyError("WhatsApp/SMS is set up by the portal administrator through server settings.")


def disconnect():
    raise NotifyError("WhatsApp/SMS is set up by the portal administrator through server settings.")
