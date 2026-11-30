"""
SuperPlane bridge (optional).

Sends small, signed JSON events from ReportMate to a SuperPlane *Webhook* trigger
(https://github.com/superplanehq/superplane) so you can build automations on a SuperPlane canvas:
alert a family doctor, post to Slack/Discord, open a ticket, run an approval, etc.

Enabled only when SUPERPLANE_WEBHOOK_URL is set. Events are sent from a background thread, so a
slow or offline SuperPlane never slows down or breaks ReportMate.

Privacy: by default an event has NO names, phone numbers or report text. It carries only ids, the
report type, the overall severity level and the number of abnormal values. Set
SUPERPLANE_INCLUDE_DETAILS=1 to also include member relation and the abnormal test names.
Nothing is sent for users who turned on Offline mode.
"""
import hashlib
import hmac
import json
import os
import threading
import time

import requests

EVENTS = ("report.added", "report.attention", "appointment.added", "reminder.sent", "test")


def enabled():
    return bool(os.environ.get("SUPERPLANE_WEBHOOK_URL", "").strip())


def status():
    return {"enabled": enabled(), "signed": bool(os.environ.get("SUPERPLANE_WEBHOOK_SECRET", "").strip()),
            "details": os.environ.get("SUPERPLANE_INCLUDE_DETAILS", "") == "1"}


def _post(body: bytes):
    url = os.environ.get("SUPERPLANE_WEBHOOK_URL", "").strip()
    secret = os.environ.get("SUPERPLANE_WEBHOOK_SECRET", "").strip()
    headers = {"Content-Type": "application/json"}
    if secret:
        # SuperPlane webhook auth "Signature (HMAC)": HMAC-SHA256 of the raw body, hex, in X-Signature-256
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        headers["X-Signature-256"] = "sha256=" + sig
    return requests.post(url, data=body, headers=headers, timeout=8)


def _send(body: bytes):
    for attempt in range(3):
        try:
            r = _post(body)
            if r.status_code < 500:
                if r.status_code >= 300:
                    print(f"[superplane] webhook answered {r.status_code}: {r.text[:120]}")
                return
        except requests.RequestException as e:
            if attempt == 2:
                print(f"[superplane] could not reach SuperPlane: {e}")
        time.sleep(1.5 * (attempt + 1))


def build(event, payload):
    return json.dumps({"source": "reportmate", "event": event, "sent_at": int(time.time()), "data": payload},
                      separators=(",", ":"), default=str).encode()


def emit(event, payload=None, user=None):
    """Fire-and-forget. Never raises."""
    try:
        if not enabled() or (user and user.get("offline_mode")):
            return False
        threading.Thread(target=_send, args=(build(event, payload or {}),), daemon=True).start()
        return True
    except Exception as e:  # never let automation break the app
        print("[superplane] emit failed:", e)
        return False


def test():
    """Synchronous test send. Returns (ok, message)."""
    if not enabled():
        return False, "Set SUPERPLANE_WEBHOOK_URL in the server settings first."
    try:
        r = _post(build("test", {"message": "Hello from ReportMate"}))
    except requests.RequestException as e:
        return False, f"Could not reach SuperPlane: {e}"
    if r.status_code < 300:
        return True, "SuperPlane received the test event."
    hint = " Check SUPERPLANE_WEBHOOK_SECRET matches the webhook's secret." if r.status_code in (401, 403) else ""
    return False, f"SuperPlane answered {r.status_code}.{hint}"


def report_event(report_id, member, result):
    """Event data for a saved report (privacy-safe by default)."""
    abnormal = [l for l in result.get("labs", []) if l.get("status") not in (None, "normal")]
    data = {"report_id": report_id, "report_type": result.get("report_type"),
            "level": result.get("overall_level"), "abnormal_count": len(abnormal),
            "critical_count": len(result.get("critical") or [])}
    if os.environ.get("SUPERPLANE_INCLUDE_DETAILS", "") == "1":
        data["member_relation"] = member.get("relation")
        data["abnormal_tests"] = [l.get("key") for l in abnormal][:20]
    return data
