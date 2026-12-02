"""
Reminders: appointment, medicine, repeat-test and custom.
Channels:
  app       - shown by the app itself (browser notification) while it is open; always available
  whatsapp  - Twilio WhatsApp (sandbox for testing)
  sms       - Twilio SMS (see notify.py about India's DLT rules)
Messages never contain test values or diagnoses: only what the reminder is about, who it is for, and when.
"""
import threading
import time
from datetime import datetime, timedelta, timezone

import db

from .. import i18n
from ..crypto import encrypt, decrypt
from . import notify

IST = timezone(timedelta(hours=5, minutes=30))


def now_ist():
    """Reminder times are entered and stored as India time (naive), whatever the server's own time zone."""
    return datetime.now(IST).replace(tzinfo=None)

FMT = "%Y-%m-%dT%H:%M"
RETRY_FOR = timedelta(hours=2)        # keep retrying a message that failed for a temporary reason this long
# how soon to repeat a test that was outside the normal range (months); conservative, doctor decides
RETEST_MONTHS = {"hba1c": 3, "glucose_fasting": 3, "glucose_pp": 3, "glucose_random": 3, "cholesterol": 3, "ldl": 3,
                 "hdl": 3, "triglycerides": 3, "vldl": 3, "vitamin_d": 3, "vitamin_b12": 3, "tsh": 1.5, "hemoglobin": 1,
                 "creatinine": 3, "urea": 3, "sgpt": 1, "sgot": 1, "bilirubin": 1, "sodium": 1, "potassium": 1, "uric_acid": 3}


def parse(s):
    return datetime.strptime(s[:16], FMT)


def fmt(dt):
    return dt.strftime(FMT)


def next_due(due, repeat):
    d = parse(due)
    if repeat == "daily":
        d += timedelta(days=1)
    elif repeat == "weekly":
        d += timedelta(weeks=1)
    elif repeat == "monthly":
        m = d.month % 12 + 1
        y = d.year + (1 if d.month == 12 else 0)
        for day in (d.day, 30, 29, 28):
            try:
                d = d.replace(year=y, month=m, day=day)
                break
            except ValueError:
                continue
    else:
        return None
    return fmt(d)


def _when_words(start, now, lang="en"):
    day = (start.date() - now.date()).days
    t = start.strftime("%I:%M %p").lstrip("0")
    if day == 0:
        return i18n.fmt(lang, "today at {0}", t)
    if day == 1:
        return i18n.fmt(lang, "tomorrow at {0}", t)
    date = f"{start.strftime('%a')} {start.day} {start.strftime('%b')}"
    if lang != "en":
        date = f"{i18n.tr(lang, start.strftime('%a'))[0]} {start.day} {i18n.tr(lang, start.strftime('%b'))[0]}"
    return i18n.fmt(lang, "on {0} at {1}", date, t)


def build_message(kind, data, member, now=None, lang="en"):
    """The reminder text. In any language the built-in pack knows, it is composed directly in that language."""
    now = now or now_ist()
    T = lambda s: i18n.tr(lang, s)[0]
    me = member["relation"] == "Self"
    who = T("your") if me else i18n.fmt(lang, "{0}'s", member["name"])
    for_whom = "" if me else " " + i18n.fmt(lang, "(for {0})", member["name"])
    if kind == "appointment":
        a = data["appt"]
        doc = a.get("doctor") or T("the doctor")
        spec = f" ({T(a['specialty'])})" if a.get("specialty") else ""
        where = f", {a['hospital']}" if a.get("hospital") else ""
        return i18n.fmt(lang, "ReportMate reminder: {0} appointment with {1} is {2}{3}. Please carry the reports and the doctor visit summary.",
                        who, doc + spec, _when_words(parse(a["starts_at"]), now, lang), where)
    if kind == "medicine":
        return i18n.fmt(lang, "ReportMate reminder: time to take {0}{1}.", data["title"], for_whom)
    if kind == "test":
        return i18n.fmt(lang, "ReportMate reminder: it's time to repeat the {0} test{1}. Ask your doctor if you're unsure whether it's needed.",
                        T(data["title"]), for_whom)
    return i18n.fmt(lang, "ReportMate reminder: {0}{1}.", data["title"], for_whom) + (f" {data['note']}" if data.get("note") else "")


def create(con, uid, member_id, kind, channel, due_at, data, repeat="none", appointment_id=None):
    return con.execute("INSERT INTO hr_reminders(user_id, member_id, kind, channel, due_at, repeat, appointment_id, enc_data, created_at) "
                       "VALUES (?,?,?,?,?,?,?,?,?)",
                       (uid, member_id, kind, channel, due_at, repeat, appointment_id, encrypt(data), time.time())).lastrowid


def recipient_phone(con, rem, data):
    """Member's own number, else (for the citizen themself) the saved health phone, else their MeiKural Sabha mobile."""
    if data.get("phone"):
        return data["phone"]
    m = con.execute("SELECT enc_phone, is_self FROM hr_members WHERE id=? AND user_id=?", (rem["member_id"], rem["user_id"])).fetchone()
    if m and m["enc_phone"]:
        return decrypt(m["enc_phone"])
    if m and m["is_self"]:
        p = con.execute("SELECT enc_phone FROM hr_profiles WHERE user_id=?", (rem["user_id"],)).fetchone()
        if p and p["enc_phone"]:
            return decrypt(p["enc_phone"])
        u = con.execute("SELECT mobile FROM users WHERE id=?", (rem["user_id"],)).fetchone()
        return u["mobile"] if u else None
    return None


def _finish(con, rem_id, rem, status, error=None, now=None):
    """Mark as sent/failed; repeating reminders roll forward to their next future time."""
    now = now or now_ist()
    nxt = next_due(rem["due_at"], rem["repeat"])
    while nxt and parse(nxt) <= now:
        nxt = next_due(nxt, rem["repeat"])
    if nxt and rem.get("enc_data"):
        until = (decrypt(rem["enc_data"]) or {}).get("until")   # medicine course end date (YYYY-MM-DD), inclusive
        if until and nxt[:10] > until:
            nxt = None
    if nxt:
        con.execute("UPDATE hr_reminders SET due_at=?, status='pending', last_error=?, sent_at=?, attempts=0 WHERE id=?",
                    (nxt, error, fmt(now) if status == "sent" else None, rem_id))
    else:
        con.execute("UPDATE hr_reminders SET status=?, last_error=?, sent_at=? WHERE id=?",
                    (status, error, fmt(now) if status == "sent" else None, rem_id))


def _settings(con, user_id):
    p = con.execute("SELECT language, offline_mode FROM hr_profiles WHERE user_id=?", (user_id,)).fetchone()
    return dict(p) if p else {"language": "en", "offline_mode": 0}


def deliver(con, rem, now=None):
    """Send one reminder over WhatsApp/SMS. Returns (ok, message_or_error, transient)."""
    from .. import store
    now = now or now_ist()
    member = con.execute("SELECT name, relation, is_self FROM hr_members WHERE id=? AND user_id=?",
                         (rem["member_id"], rem["user_id"])).fetchone()
    if not member:
        return False, "This family member no longer exists.", False
    member = dict(member)
    member["relation"] = "Self" if member["is_self"] else member["relation"]
    prefs = _settings(con, rem["user_id"])
    if prefs["offline_mode"]:
        return False, "Offline mode is on, so no messages are sent. Turn it off in Health privacy settings to use WhatsApp/SMS.", False
    data = decrypt(rem["enc_data"])
    phone = recipient_phone(con, rem, data)
    text = build_message(rem["kind"], data, member, now, prefs.get("language") or "en")
    try:
        notify.send(rem["channel"], phone, text)
    except notify.NotifyError as e:
        return False, str(e), getattr(e, "transient", False)
    store.audit(con, rem["user_id"], f"{rem['channel']}_sent", f"{rem['kind']} reminder to {notify.mask(notify.normalize_phone(phone))}")
    try:
        from . import superplane
        superplane.emit("reminder.sent", {"reminder_id": rem.get("id"), "kind": rem["kind"], "channel": rem["channel"]}, prefs)
    except Exception:
        pass
    return True, text, False


def process_due(now=None, limit=200):
    """Send every WhatsApp/SMS reminder that is due. Called by the scheduler thread (every 30 s) or by the
    cron endpoint on serverless hosts. Failed sends for a temporary reason are retried for RETRY_FOR."""
    now = now or now_ist()
    con = db.connect()
    sent = 0
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM hr_reminders WHERE status='pending' AND channel IN ('whatsapp','sms') AND due_at<=? ORDER BY due_at LIMIT ?",
            (fmt(now), limit)).fetchall()]
        for rem in rows:
            data = decrypt(rem["enc_data"])
            if rem["kind"] == "appointment" and parse(data["appt"]["starts_at"]) <= now:
                _finish(con, rem["id"], rem, "missed", "The appointment time passed before this could be sent.", now)
                continue
            if rem["repeat"] == "none" and now - parse(rem["due_at"]) > timedelta(hours=12):
                _finish(con, rem["id"], rem, "missed", "The reminder service wasn't running at the reminder time.", now)
                continue
            ok, info, transient = deliver(con, rem, now)
            if not ok and transient and now - parse(rem["due_at"]) < RETRY_FOR:
                con.execute("UPDATE hr_reminders SET last_error=?, attempts=attempts+1 WHERE id=?", (info + " Trying again…", rem["id"]))
                continue
            _finish(con, rem["id"], rem, "sent" if ok else "failed", None if ok else info, now)
            sent += ok
            if rem["channel"] == "whatsapp" and ok:
                time.sleep(3.2)                       # the Twilio sandbox allows one message every 3 seconds
    finally:
        con.close()
    return sent


def app_due(con, uid, now=None):
    """In-app reminders that are due: returned once to the open app, then marked delivered."""
    now = now or now_ist()
    rows = [dict(r) for r in con.execute(
        "SELECT r.*, m.name, m.relation, m.is_self FROM hr_reminders r JOIN hr_members m ON m.id=r.member_id "
        "WHERE r.user_id=? AND r.status='pending' AND r.channel='app' AND r.due_at<=?", (uid, fmt(now))).fetchall()]
    lang = _settings(con, uid).get("language") or "en"
    out = []
    for rem in rows:
        data = decrypt(rem["enc_data"])
        if rem["repeat"] == "none" and now - parse(rem["due_at"]) > timedelta(hours=24):
            _finish(con, rem["id"], rem, "missed", "Not shown in time: the app wasn't open.", now)
            continue
        who = {"name": rem["name"], "relation": "Self" if rem["is_self"] else rem["relation"]}
        out.append({"id": rem["id"], "kind": rem["kind"], "due_at": rem["due_at"],
                    "text": build_message(rem["kind"], data, who, now, lang)})
        _finish(con, rem["id"], rem, "sent", None, now)
    return out


_scheduler = {"started": False}


def start_scheduler(interval=30):
    if _scheduler["started"]:
        return
    _scheduler["started"] = True

    def loop():
        while True:
            try:
                process_due()
            except Exception as e:                   # never let the scheduler die
                print(f"[reminders] {type(e).__name__}")
            time.sleep(interval)
    threading.Thread(target=loop, daemon=True, name="reminders").start()
