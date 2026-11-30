"""Sabha Pramaan – API and web server.

Run locally (from the project folder):   uvicorn app:app --reload
"""
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sys as _sys
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response as RawResponse
from pydantic import BaseModel, Field, field_validator

_sys.path.insert(0, str(Path(__file__).resolve().parent))  # importable as "main" or "backend.main"

import db  # noqa: E402
import detector  # noqa: E402
import imaging  # noqa: E402
from health_reportmate import config as hrm_config, store as hrm_store  # noqa: E402
from health_reportmate.router import create_router as hrm_router  # noqa: E402
from health_reportmate.services import reminders as hrm_reminders  # noqa: E402
from security import (CODE_WINDOW_SECONDS, DUMMY_HASH, current_window, hash_password, limiter,  # noqa: E402
                      meeting_code, new_session_token, password_problem, token_digest, verify_password)

FRONTEND = Path(__file__).resolve().parent.parent / "public"
IST = timezone(timedelta(hours=5, minutes=30))
SESSION_DAYS = 7
COOKIE = "sp_session"
MAX_FAILED, LOCK_MINUTES = 5, 15
MAX_FILE = 4 * 1024 * 1024
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
LAST4_RE = re.compile(r"^\d{4}$")
GRADES = [(90, "A+", "Achiever"), (75, "A", "Front Runner"), (60, "B", "Performer"), (40, "C", "Aspirant"), (0, "D", "Beginner")]
THEMES = ["Poverty Free and Enhanced Livelihoods", "Healthy", "Child Friendly", "Water Sufficient", "Clean and Green",
          "Self-sufficient Infrastructure", "Socially Just and Socially Secured", "Good Governance", "Women Friendly"]
GRIEVANCE_CATEGORIES = ["Drinking water", "Street lights", "Roads & drainage", "Sanitation & waste", "Housing",
                        "MGNREGS wages & work", "Pensions & welfare", "Health", "Education & anganwadi",
                        "Women – private", "Gram Sabha conduct", "Corruption", "Other"]
GRIEVANCE_STATUSES = ["Submitted", "Accepted", "In progress", "Funding sanctioned", "Resolved", "Rejected", "Reopened"]
DECISIONS = ["Passed", "Passed with amendment", "Rejected", "Deferred"]
IMPL_STATUSES = ["Not started", "Forwarded", "Work started", "In progress", "Completed", "Dropped"]
WORK_STATUSES = ["Not started", "Ongoing", "Completed", "Abandoned"]
CAMP_TYPES = ["General health check-up", "Eye screening", "Dental", "Maternal & child health", "Immunisation",
              "Diabetes & BP screening", "Cancer screening", "Blood donation", "Women's health", "Skill training", "Other"]
AGENDA_SUBJECTS = [
    "Action taken report on previous resolutions", "Village Panchayat accounts and expenditure",
    "Panchayat budget and development plan (GPDP)", "PAI scores and data validation", "MGNREGS works and social audit",
    "Drinking water supply", "Sanitation and Swachh Bharat", "Roads, street lights and drainage",
    "Primary education and schools", "Health, nutrition and anganwadis", "Pensions and welfare schemes – beneficiary selection",
    "Housing schemes – beneficiary selection", "Women and child development", "Agriculture and water bodies",
]
WOMEN_SCHEMES = [  # verified official sources
    {"name": "Kalaignar Magalir Urimai Thogai", "by": "Government of Tamil Nadu",
     "what": "Rs 1,000 per month to eligible women heads of families.", "url": "https://kmut.tn.gov.in"},
    {"name": "Pudhumai Penn (Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme)", "by": "Government of Tamil Nadu",
     "what": "Rs 1,000 per month to girls from government schools who join higher education.", "url": "https://penkalvi.tn.gov.in"},
    {"name": "Pradhan Mantri Matru Vandana Yojana (PMMVY)", "by": "Ministry of Women and Child Development",
     "what": "Maternity benefit for pregnant women and lactating mothers; enrol through the anganwadi.", "url": "https://pmmvy.wcd.gov.in"},
    {"name": "Lakhpati Didi (DAY-NRLM)", "by": "Ministry of Rural Development",
     "what": "Helps Self-Help Group women reach a sustainable income of at least Rs 1 lakh a year.", "url": "https://lakhpatididi.gov.in"},
    {"name": "Mission Shakti – One Stop Centres", "by": "Ministry of Women and Child Development",
     "what": "Medical, legal, counselling and shelter support for women facing violence.", "url": "https://missionshakti.wcd.gov.in"},
]
HELPLINES = [{"name": "Women Helpline (24x7, toll-free)", "number": "181"}, {"name": "Emergency (police, fire, ambulance)", "number": "112"}]


def grade_of(score):
    if score is None:
        return None
    for lim, g, label in GRADES:
        if score >= lim:
            return {"grade": g, "label": label}


# ---------------------------------------------------------------- startup
def secret_key(con) -> bytes:
    env = os.environ.get("SP_SECRET")
    return env.encode() if env else db.get_setting(con, "code_secret", lambda: secrets.token_hex(32)).encode()


def ensure_admin(con):
    if con.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        return
    mobile = os.environ.get("SP_ADMIN_MOBILE", "9000000001")
    pw = os.environ.get("SP_ADMIN_PASSWORD")
    generated = not pw
    if generated:
        pw = "Admin" + secrets.token_hex(4) + "9"
    con.execute("INSERT OR IGNORE INTO users(name,mobile,gender,ward,role,designation,pw_hash,created_at,must_change_pw) VALUES(?,?,?,?,?,?,?,?,?)",
                ("Administrator", mobile, "other", "", "admin", "Administrator", hash_password(pw), time.time(), 1 if generated else 0))
    con.execute("UPDATE users SET role='admin' WHERE mobile=?", (mobile,))
    if generated:
        where = ""
        if not db.IS_PG and not db.ON_VERCEL:
            note = db.DATA_DIR / "FIRST_ADMIN_LOGIN.txt"
            note.write_text(f"Administrator login\nMobile: {mobile}\nPassword: {pw}\n\nYou will be asked to change it at first sign-in. Then delete this file.\n")
            where = f" (also saved in {note})"
        print(f"\n*** Administrator created. Mobile {mobile}, password {pw}{where} ***\n", flush=True)


_ready = False
_ready_lock = threading.Lock()


def config_error():
    if db.ON_VERCEL and not db.IS_PG:
        return ("Database not connected. In Vercel open Storage → Create Database → Neon (Postgres), connect it to this "
                "project, then redeploy.")
    return None


def ensure_ready():
    global _ready
    if _ready:
        return
    with _ready_lock:
        if _ready:
            return
        db.init_db()
        con = db.connect()
        try:
            app.state.secret = secret_key(con)
            ensure_admin(con)
        finally:
            con.close()
        hrm_store.ensure_ready()  # Health ReportMate tables (own migrations; never touches the tables above)
        _ready = True


@asynccontextmanager
async def lifespan(_app):
    if not config_error():
        ensure_ready()
        if hrm_config.scheduler_enabled():
            hrm_reminders.start_scheduler()  # WhatsApp/SMS reminders (serverless hosts use /api/hrm/cron/reminders)
    yield


app = FastAPI(title="Sabha Pramaan API", version="3.0.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json")


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    err = config_error()
    if err and path.startswith("/api/") and path != "/api/health":
        return JSONResponse({"detail": err}, status_code=503)
    if path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-sp-request") != "1":
        return JSONResponse({"detail": "Missing request header."}, status_code=403)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "camera=(self), geolocation=(self), microphone=(self)"  # mic: voice questions in Health ReportMate
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; media-src 'self' blob:; "
        "connect-src 'self' https://overpass-api.de; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'")
    if path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


# ---------------------------------------------------------------- helpers
def get_db():
    ensure_ready()
    con = db.connect()
    try:
        yield con
    finally:
        con.close()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")) or ""


def audit(con, request: Request, user, action: str, detail: str = "", gp_id=None):
    uid = user["id"] if user else None
    gp = gp_id if gp_id is not None else (user["gp_id"] if user else None)
    con.execute("INSERT INTO audit(at,user_id,gp_id,action,detail,ip) VALUES(?,?,?,?,?,?)",
                (time.time(), uid, gp, action, detail[:500], client_ip(request)))


def is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0] == "https"


def mask(mobile: str) -> str:
    return mobile[:2] + "******" + mobile[-2:] if mobile else ""


def gp_row(con, gp_id):
    if not gp_id:
        return None
    return con.execute("SELECT id, name, block, district, state, block_id, district_id FROM gps WHERE id=?", (gp_id,)).fetchone()


def public_user(con, u) -> dict:
    g = gp_row(con, u["gp_id"])
    return {"id": u["id"], "name": u["name"], "mobile": u["mobile"], "gender": u["gender"], "ward": u["ward"],
            "role": u["role"], "designation": u["designation"], "must_change_pw": bool(u["must_change_pw"]),
            "gp": dict(g) if g else None}


def current_user(request: Request, con=Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Please sign in.")
    row = con.execute("SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
                      (token_digest(token),)).fetchone()
    if not row or row["expires_at"] < time.time() or not row["active"]:
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return row


def optional_user(request: Request, con=Depends(get_db)):
    try:
        return current_user(request, con)
    except HTTPException:
        return None


def official(user=Depends(current_user)):
    if user["role"] not in ("official", "admin"):
        raise HTTPException(403, "Only Panchayat officials can do this.")
    return user


def admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Only the administrator can do this.")
    return user


def my_gp(user) -> int:
    if not user["gp_id"]:
        raise HTTPException(409, "Choose your village panchayat first (Panchayat page).")
    return user["gp_id"]


def own_meeting(con, user, mid):
    m = con.execute("SELECT * FROM meetings WHERE id=?", (mid,)).fetchone()
    if not m or (user["role"] != "admin" and m["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Meeting not found.")
    return m


def start_session(con, request: Request, response: Response, user_id: int):
    token = new_session_token()
    now = time.time()
    con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    con.execute("INSERT INTO sessions(token_hash,user_id,created_at,expires_at,ip,user_agent) VALUES(?,?,?,?,?,?)",
                (token_digest(token), user_id, now, now + SESSION_DAYS * 86400, client_ip(request), request.headers.get("user-agent", "")[:200]))
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict", secure=is_https(request), path="/")


def name_key(name: str) -> str:
    return re.sub(r"[^a-z\u0080-￿]", "", name.lower())


def sniff(data: bytes, allow=("pdf", "docx", "doc", "jpeg", "png")):
    """Returns (kind, mime) from the file's first bytes, never from its name."""
    if len(data) > MAX_FILE:
        raise HTTPException(422, "File is larger than 4 MB.")
    if not data:
        raise HTTPException(422, "The file is empty.")
    kind = None
    if data[:5] == b"%PDF-":
        kind = ("pdf", "application/pdf")
    elif data[:4] == b"PK\x03\x04":
        try:
            if "word/document.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist():
                kind = ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        except zipfile.BadZipFile:
            pass
    elif data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        kind = ("doc", "application/msword")
    elif data[:3] == b"\xff\xd8\xff":
        kind = ("jpeg", "image/jpeg")
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        kind = ("png", "image/png")
    if not kind or kind[0] not in allow:
        raise HTTPException(422, "Upload a " + " / ".join(a.upper() for a in allow) + " file.")
    return kind


def safe_name(name: str, ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", (name or "document").rsplit(".", 1)[0])[:60].strip() or "document"
    return f"{base}.{ext}"


def download(data, name, mime):
    return RawResponse(bytes(data), media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"})


def ist_day_bounds(ts=None):
    d = datetime.fromtimestamp(ts or time.time(), IST).replace(hour=0, minute=0, second=0, microsecond=0)
    return d.timestamp(), (d + timedelta(days=1)).timestamp()


# ---------------------------------------------------------------- schemas
Gender = Literal["female", "male", "other"]


def _mobile(v):
    v = (v or "").strip()
    if not MOBILE_RE.match(v):
        raise ValueError("Enter a valid 10-digit mobile number.")
    return v


def _clean(v):
    return " ".join(str(v).split())


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    mobile: str
    gender: Gender
    ward: str = Field(default="", max_length=20)
    gp_id: int
    password: str

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("name", "ward")
    @classmethod
    def v_clean(cls, v):
        return _clean(v)


class LoginIn(BaseModel):
    mobile: str = Field(max_length=15)
    password: str = Field(max_length=128)
    portal: Literal["citizen", "official"] = "citizen"


class PasswordIn(BaseModel):
    current: str = Field(max_length=128)
    new: str


class MeIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    ward: Optional[str] = Field(default=None, max_length=20)
    gp_id: Optional[int] = None


class GpInfoIn(BaseModel):
    head_title: str = Field(default="", max_length=60)
    head_name: str = Field(default="", max_length=80)
    head_phone: str = Field(default="", max_length=15)
    secretary_name: str = Field(default="", max_length=80)
    secretary_phone: str = Field(default="", max_length=15)
    email: str = Field(default="", max_length=100)
    office_address: str = Field(default="", max_length=200)
    office_hours: str = Field(default="", max_length=100)
    lgd_code: str = Field(default="", max_length=20)
    population: Optional[int] = Field(default=None, ge=0, le=500000)
    households: Optional[int] = Field(default=None, ge=0, le=200000)
    wards: Optional[int] = Field(default=None, ge=0, le=60)

    @field_validator("head_phone", "secretary_phone")
    @classmethod
    def phone(cls, v):
        v = v.strip()
        if v and not re.match(r"^[0-9+\- ]{6,15}$", v):
            raise ValueError("Enter a valid phone number or leave it blank.")
        return v


class MeetingIn(BaseModel):
    kind: Literal["gram", "mahila", "special"] = "gram"
    occasion: str = Field(min_length=2, max_length=80)
    venue: str = Field(min_length=2, max_length=160)
    ward: str = Field(default="", max_length=20)
    chairperson: str = Field(default="", max_length=80)
    departments: str = Field(default="", max_length=300)
    agenda_items: list[str] = Field(default_factory=list, max_length=25)
    agenda_notes: str = Field(default="", max_length=1000)
    starts_at: float
    duration_minutes: int = Field(default=120, ge=15, le=600)
    quorum: Optional[int] = Field(default=None, ge=0, le=5000)
    venue_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    venue_lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("agenda_items")
    @classmethod
    def items(cls, v):
        out = []
        for x in v:
            x = _clean(str(x).replace("|", "/"))[:160]
            if x and x not in out:
                out.append(x)
        return out


class CheckinStartIn(BaseModel):
    code: str = Field(max_length=12)


class CheckinIn(BaseModel):
    token: str = Field(max_length=200)
    name: str = Field(min_length=2, max_length=80)
    aadhaar_last4: str
    gender: Gender
    mobile: str
    phone_owner: Literal["own", "family", "borrowed"]

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("name")
    @classmethod
    def v_clean(cls, v):
        return _clean(v)

    @field_validator("aadhaar_last4")
    @classmethod
    def last4(cls, v):
        v = v.strip()
        if not LAST4_RE.match(v):
            raise ValueError("Enter the last 4 digits of the Aadhaar number.")
        return v


class DeskCheckinIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    aadhaar_last4: str
    gender: Gender
    mobile: str

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)

    @field_validator("aadhaar_last4")
    @classmethod
    def v_last4(cls, v):
        v = v.strip()
        if not LAST4_RE.match(v):
            raise ValueError("Enter the last 4 digits of the Aadhaar number.")
        return v


class VerifyIn(BaseModel):
    status: Literal["verified", "not_attended", "unreachable", "wrong_number", "pending"]
    note: str = Field(default="", max_length=300)


class SuggestionIn(BaseModel):
    text: str = Field(min_length=5, max_length=300)


class SuggestionPatch(BaseModel):
    status: Literal["Open", "Accepted", "Declined"]


class BudgetLineIn(BaseModel):
    year: str = Field(pattern=r"^\d{4}-\d{2}$")
    kind: Literal["receipt", "expenditure"]
    head: str = Field(min_length=2, max_length=120)
    amount: float = Field(ge=0, le=1e10)
    notes: str = Field(default="", max_length=300)


class FundIn(BaseModel):
    year: str = Field(pattern=r"^\d{4}-\d{2}$")
    scheme: str = Field(min_length=2, max_length=120)
    opening: float = Field(default=0, ge=0, le=1e10)
    received: float = Field(default=0, ge=0, le=1e10)
    spent: float = Field(default=0, ge=0, le=1e10)


class WorkIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    scheme: str = Field(default="", max_length=100)
    ward: str = Field(default="", max_length=20)
    agency: str = Field(default="", max_length=120)
    sanctioned: float = Field(default=0, ge=0, le=1e10)
    start_date: str = Field(default="", max_length=10)
    end_date: str = Field(default="", max_length=10)


class WorkPatch(BaseModel):
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    status: Optional[str] = None
    spent: Optional[float] = Field(default=None, ge=0, le=1e10)
    end_date: Optional[str] = Field(default=None, max_length=10)


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class GrievanceMsgIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class GrievanceActionIn(BaseModel):
    action: Literal["accept", "reject", "progress", "funding", "assign", "resolve", "note"]
    message: str = Field(default="", max_length=2000)
    assigned_to: str = Field(default="", max_length=100)
    expected_date: str = Field(default="", max_length=10)
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    funding_amount: Optional[float] = Field(default=None, ge=0, le=1e10)
    funding_source: str = Field(default="", max_length=120)
    funding_date: str = Field(default="", max_length=10)


class GrievanceFeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)
    reopen: bool = False


class CampIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    camp_type: str
    organiser: str = Field(min_length=2, max_length=120)
    venue: str = Field(min_length=2, max_length=160)
    starts_at: float
    duration_minutes: int = Field(default=240, ge=30, le=1440)
    capacity: int = Field(ge=1, le=10000)
    services: str = Field(default="", max_length=500)
    contact_phone: str = Field(default="", max_length=15)
    notes: str = Field(default="", max_length=500)


class Person(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    age: int = Field(ge=0, le=120)
    gender: Gender
    relation: Literal["Self", "Spouse", "Son", "Daughter", "Father", "Mother", "Grandparent", "Grandchild", "Sibling", "Other relative"]

    @field_validator("name")
    @classmethod
    def v_clean(cls, v):
        return _clean(v)


class CampRegIn(BaseModel):
    people: list[Person] = Field(min_length=1, max_length=10)


class ShgIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    activity: str = Field(default="", max_length=160)
    members: int = Field(default=0, ge=0, le=100)
    leader: str = Field(default="", max_length=80)
    contact: str = Field(default="", max_length=15)
    formed_year: Optional[int] = Field(default=None, ge=1980, le=2100)
    bank_linked: bool = False
    products: str = Field(default="", max_length=300)


class OfficialIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    mobile: str
    gender: Gender = "other"
    gp_id: Optional[int] = None
    designation: str = Field(min_length=2, max_length=80)
    role: Literal["official", "admin"] = "official"
    password: str

    @field_validator("mobile")
    @classmethod
    def v_mobile(cls, v):
        return _mobile(v)


class UserPatch(BaseModel):
    role: Optional[Literal["citizen", "official", "admin"]] = None
    active: Optional[bool] = None
    gp_id: Optional[int] = None
    designation: Optional[str] = Field(default=None, max_length=80)


# ---------------------------------------------------------------- auth
@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, con=Depends(get_db)):
    if not limiter.allow("reg:" + client_ip(request), 10, 3600):
        raise HTTPException(429, "Too many sign-ups from this network. Try again later.")
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    if not gp_row(con, body.gp_id):
        raise HTTPException(422, "Choose your village panchayat from the list.")
    if con.execute("SELECT 1 FROM users WHERE mobile=?", (body.mobile,)).fetchone():
        raise HTTPException(409, "An account with this mobile number already exists. Please sign in.")
    now = time.time()
    uid = con.execute("INSERT INTO users(name,mobile,gender,ward,role,gp_id,pw_hash,created_at,last_login) VALUES(?,?,?,?,'citizen',?,?,?,?)",
                      (body.name, body.mobile, body.gender, body.ward, body.gp_id, hash_password(body.password), now, now)).lastrowid
    u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    audit(con, request, u, "register", mask(body.mobile))
    start_session(con, request, response, uid)
    return {"user": public_user(con, u)}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: Response, con=Depends(get_db)):
    if not limiter.allow("login:" + client_ip(request), 20, 600):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    u = con.execute("SELECT * FROM users WHERE mobile=?", (body.mobile.strip(),)).fetchone()
    now = time.time()
    if u and u["locked_until"] > now:
        raise HTTPException(423, f"Account locked after repeated wrong passwords. Try again in {int((u['locked_until'] - now) // 60) + 1} minute(s).")
    if not verify_password(body.password, u["pw_hash"] if u else DUMMY_HASH) or not u:
        if u:
            failed = u["failed_logins"] + 1
            lock = now + LOCK_MINUTES * 60 if failed >= MAX_FAILED else 0
            con.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?", (0 if lock else failed, lock, u["id"]))
            audit(con, request, u, "login_failed", "locked" if lock else f"attempt {failed}")
            if lock:
                raise HTTPException(423, f"Too many wrong passwords. Account locked for {LOCK_MINUTES} minutes.")
        raise HTTPException(401, "Mobile number or password is incorrect.")
    if not u["active"]:
        raise HTTPException(403, "This account has been disabled. Contact the Panchayat office.")
    if body.portal == "official" and u["role"] == "citizen":
        raise HTTPException(403, "This is the login for Panchayat officials. Please use the Citizen login.")
    if body.portal == "citizen" and u["role"] != "citizen":
        raise HTTPException(403, "This account belongs to a Panchayat official. Please use the Officials login.")
    con.execute("UPDATE users SET failed_logins=0, locked_until=0, last_login=? WHERE id=?", (now, u["id"]))
    audit(con, request, u, "login", body.portal)
    start_session(con, request, response, u["id"])
    return {"user": public_user(con, u)}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, con=Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        con.execute("DELETE FROM sessions WHERE token_hash=?", (token_digest(token),))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(current_user), con=Depends(get_db)):
    return {"user": public_user(con, user)}


@app.patch("/api/auth/me")
def update_me(body: MeIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    if body.gp_id is not None:
        if user["role"] == "official":
            raise HTTPException(403, "Officials are attached to their Panchayat by the administrator.")
        if not gp_row(con, body.gp_id):
            raise HTTPException(422, "Unknown village panchayat.")
        con.execute("UPDATE users SET gp_id=? WHERE id=?", (body.gp_id, user["id"]))
    if body.name:
        con.execute("UPDATE users SET name=? WHERE id=?", (_clean(body.name), user["id"]))
    if body.ward is not None:
        con.execute("UPDATE users SET ward=? WHERE id=?", (_clean(body.ward), user["id"]))
    u = con.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    audit(con, request, u, "profile_updated")
    return {"user": public_user(con, u)}


@app.post("/api/auth/password")
def change_password(body: PasswordIn, request: Request, response: Response, user=Depends(current_user), con=Depends(get_db)):
    if not verify_password(body.current, user["pw_hash"]):
        raise HTTPException(401, "Current password is incorrect.")
    problem = password_problem(body.new)
    if problem:
        raise HTTPException(422, problem)
    if body.new == body.current:
        raise HTTPException(422, "Choose a new password that is different from the current one.")
    con.execute("UPDATE users SET pw_hash=?, must_change_pw=0 WHERE id=?", (hash_password(body.new), user["id"]))
    con.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
    start_session(con, request, response, user["id"])
    audit(con, request, user, "password_changed")
    return {"ok": True}


# ---------------------------------------------------------------- PAI directory (public)
def pai_meta(con):
    row = con.execute("SELECT value FROM settings WHERE key='pai_meta'").fetchone()
    return json.loads(row["value"]) if row else None


def themes_of(raw):
    if not raw:
        return None
    t = json.loads(raw)
    return [{"theme": THEMES[i], "score": s, "grade": g} for i, (s, g) in enumerate(t)]


@app.get("/api/pai/districts")
def pai_districts(con=Depends(get_db)):
    rows = con.execute("SELECT district_id id, district name, COUNT(*) gps, AVG(pai2) avg2, AVG(pai1) avg1 FROM gps "
                       "GROUP BY district_id, district ORDER BY district").fetchall()
    return {"districts": [dict(r, avg2=round(float(r["avg2"]), 2) if r["avg2"] is not None else None,
                                avg1=round(float(r["avg1"]), 2) if r["avg1"] is not None else None) for r in rows],
            "meta": pai_meta(con)}


@app.get("/api/pai/blocks")
def pai_blocks(district_id: int, con=Depends(get_db)):
    rows = con.execute("SELECT block_id id, block name, COUNT(*) gps, AVG(pai2) avg2, AVG(pai1) avg1 FROM gps WHERE district_id=? "
                       "GROUP BY block_id, block ORDER BY block", (district_id,)).fetchall()
    return {"blocks": [dict(r, avg2=round(float(r["avg2"]), 2) if r["avg2"] is not None else None,
                             avg1=round(float(r["avg1"]), 2) if r["avg1"] is not None else None) for r in rows]}


@app.get("/api/pai/gps")
def pai_gps(block_id: int, con=Depends(get_db)):
    rows = con.execute("SELECT id, name, pai2, pai1, pai2_themes FROM gps WHERE block_id=? ORDER BY name", (block_id,)).fetchall()
    out = []
    for r in rows:
        t = json.loads(r["pai2_themes"]) if r["pai2_themes"] else None
        out.append({"id": r["id"], "name": r["name"], "pai2": r["pai2"], "pai1": r["pai1"], "grade": grade_of(r["pai2"]),
                    "governance": t[7][0] if t else None})
    return {"gps": out}


@app.get("/api/pai/search")
def pai_search(q: str, con=Depends(get_db)):
    q = q.strip()
    if len(q) < 2:
        return {"gps": []}
    rows = con.execute("SELECT id, name, block, district, pai2 FROM gps WHERE LOWER(name) LIKE ? ORDER BY name LIMIT 30",
                       (f"%{q.lower()}%",)).fetchall()
    return {"gps": [dict(r) for r in rows]}


def _avg_themes(con, where, args):
    rows = con.execute(f"SELECT pai2_themes FROM gps WHERE {where} AND pai2_themes IS NOT NULL", args).fetchall()
    if not rows:
        return None
    sums, n = [0.0] * 9, [0] * 9
    for r in rows:
        for i, (s, _) in enumerate(json.loads(r["pai2_themes"])):
            if s is not None:
                sums[i] += s
                n[i] += 1
    return [round(sums[i] / n[i], 2) if n[i] else None for i in range(9)]


@app.get("/api/pai/gp/{gp_id}")
def pai_gp(gp_id: int, con=Depends(get_db)):
    g = con.execute("SELECT * FROM gps WHERE id=?", (gp_id,)).fetchone()
    if not g:
        raise HTTPException(404, "Village panchayat not found.")
    rank = {}
    if g["pai2"] is not None:
        for key, where, args in [("block", "block_id=?", (g["block_id"],)), ("district", "district_id=?", (g["district_id"],)), ("state", "state=?", (g["state"],))]:
            above = con.execute(f"SELECT COUNT(*) FROM gps WHERE {where} AND pai2 > ?", args + (g["pai2"],)).fetchone()[0]
            total = con.execute(f"SELECT COUNT(*) FROM gps WHERE {where} AND pai2 IS NOT NULL", args).fetchone()[0]
            avg = con.execute(f"SELECT AVG(pai2) FROM gps WHERE {where}", args).fetchone()[0]
            rank[key] = {"rank": above + 1, "of": total, "avg": round(float(avg), 2) if avg is not None else None}
    info = con.execute("SELECT * FROM gp_info WHERE gp_id=?", (gp_id,)).fetchone()
    info = {k: info[k] for k in info.keys() if k not in ("gp_id", "updated_by")} if info else None
    return {"gp": {k: g[k] for k in ("id", "name", "block", "district", "state", "block_id", "district_id")},
            "pai2": {"year": "2023-24", "overall": g["pai2"], "grade": grade_of(g["pai2"]), "themes": themes_of(g["pai2_themes"])},
            "pai1": {"year": "2022-23", "overall": g["pai1"], "grade": grade_of(g["pai1"]), "themes": themes_of(g["pai1_themes"])},
            "rank": rank, "block_theme_avg": _avg_themes(con, "block_id=?", (g["block_id"],)),
            "district_theme_avg": _avg_themes(con, "district_id=?", (g["district_id"],)),
            "info": info, "quorum": db.quorum_for(info["population"]) if info and info.get("population") else None,
            "officials": [dict(r) for r in con.execute("SELECT name, designation FROM users WHERE gp_id=? AND role='official' AND active=1 ORDER BY name", (gp_id,))],
            "meta": pai_meta(con)}


@app.get("/api/pai/top")
def pai_top(district_id: Optional[int] = None, block_id: Optional[int] = None, theme: int = -1, con=Depends(get_db)):
    where, args = "pai2 IS NOT NULL", ()
    if block_id:
        where, args = where + " AND block_id=?", (block_id,)
    elif district_id:
        where, args = where + " AND district_id=?", (district_id,)
    rows = con.execute(f"SELECT id, name, block, district, pai2, pai2_themes FROM gps WHERE {where}", args).fetchall()
    def score(r):
        if theme < 0 or theme > 8:
            return r["pai2"]
        return json.loads(r["pai2_themes"])[theme][0] or 0
    rows = sorted(rows, key=score, reverse=True)
    dist = {}
    for r in rows:
        g = grade_of(r["pai2"])["grade"]
        dist[g] = dist.get(g, 0) + 1
    return {"top": [{"id": r["id"], "name": r["name"], "block": r["block"], "district": r["district"], "score": score(r)} for r in rows[:10]],
            "bottom": [{"id": r["id"], "name": r["name"], "block": r["block"], "district": r["district"], "score": score(r)} for r in rows[-5:][::-1]],
            "grades": dist, "count": len(rows)}


@app.put("/api/gp/{gp_id}/info")
def save_gp_info(gp_id: int, body: GpInfoIn, request: Request, user=Depends(official), con=Depends(get_db)):
    if user["role"] != "admin" and user["gp_id"] != gp_id:
        raise HTTPException(403, "You can only edit your own Panchayat's details.")
    if not gp_row(con, gp_id):
        raise HTTPException(404, "Village panchayat not found.")
    v = body.model_dump()
    cols = list(v.keys())
    if con.execute("SELECT 1 FROM gp_info WHERE gp_id=?", (gp_id,)).fetchone():
        con.execute("UPDATE gp_info SET " + ", ".join(f"{c}=?" for c in cols) + ", updated_by=?, updated_at=? WHERE gp_id=?",
                    tuple(v[c] for c in cols) + (user["id"], time.time(), gp_id))
    else:
        con.execute(f"INSERT INTO gp_info(gp_id,{','.join(cols)},updated_by,updated_at) VALUES(?,{','.join('?' * len(cols))},?,?)",
                    (gp_id,) + tuple(v[c] for c in cols) + (user["id"], time.time()))
    audit(con, request, user, "gp_info_updated", "", gp_id)
    return {"ok": True, "quorum": db.quorum_for(body.population) if body.population else None}


# ---------------------------------------------------------------- meetings & integrity
def meeting_stats(con, m) -> dict:
    agg = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN gender='female' THEN 1 ELSE 0 END) w, "
                      "SUM(CASE WHEN phone_owner IN ('borrowed','desk') THEN 1 ELSE 0 END) a, "
                      "SUM(CASE WHEN verify_status='verified' THEN 1 ELSE 0 END) v, "
                      "SUM(CASE WHEN verify_status='not_attended' THEN 1 ELSE 0 END) na, "
                      "SUM(CASE WHEN verify_status IN ('unreachable','wrong_number') THEN 1 ELSE 0 END) un "
                      "FROM checkins WHERE meeting_id=?", (m["id"],)).fetchone()
    n, w = int(agg["n"] or 0), int(agg["w"] or 0)
    photos = con.execute("SELECT id, person_count, flags, lat, lng, distance_m, uploaded_at, model FROM photos WHERE meeting_id=? ORDER BY id", (m["id"],)).fetchall()
    est = max((p["person_count"] for p in photos), default=None)
    now = time.time()
    status = "upcoming" if now < m["starts_at"] else ("live" if now <= m["ends_at"] else "completed")
    return {"id": m["id"], "gp_id": m["gp_id"], "kind": m["kind"], "title": m["title"], "occasion": m["occasion"], "venue": m["venue"],
            "ward": m["ward"], "chairperson": m["chairperson"], "departments": m["departments"],
            "agenda_items": [x for x in (m["agenda_items"] or "").split("|") if x], "agenda_notes": m["agenda_notes"],
            "starts_at": m["starts_at"], "ends_at": m["ends_at"], "quorum": m["quorum"], "status": status,
            "notice_days": round((m["starts_at"] - m["created_at"]) / 86400, 1),
            "venue_lat": m["venue_lat"], "venue_lng": m["venue_lng"],
            "checkins": n, "women": w, "assisted": int(agg["a"] or 0), "photo_estimate": est, "photo_count": len(photos),
            "verified": int(agg["v"] or 0), "not_attended": int(agg["na"] or 0), "unreachable": int(agg["un"] or 0),
            "quorum_met": (n >= m["quorum"]) if m["quorum"] else None,
            "women_quorum_met": (w * 3 >= m["quorum"]) if m["quorum"] else None,
            "has_mom": bool(m["mom_text"] or m["mom_name"]), "mom_name": m["mom_name"], "_photos": photos}


def integrity(con, m) -> dict:
    s = meeting_stats(con, m)
    photos = s.pop("_photos")
    if s["status"] == "upcoming":
        return {"score": None, "risk": "Not started", "reasons": [{"level": "warn", "text": "The meeting has not started yet."}]}
    score, R = 100, []
    if s["photo_estimate"] is None:
        score -= 25; R.append(("bad", "No meeting photos uploaded, so attendance cannot be cross-checked (−25)."))
    else:
        R.append(("ok", f"Automatic headcount from photos: {s['photo_estimate']} people (highest across {s['photo_count']} photo(s))."))
        hi, lo = max(s["photo_estimate"], s["checkins"]), min(s["photo_estimate"], s["checkins"])
        gap = (hi - lo) / hi if hi else 0
        if gap > 0.25:
            score -= 30; R.append(("bad", f"Check-ins ({s['checkins']}) and photo headcount differ by {gap:.0%} (−30)."))
        elif gap > 0.10:
            score -= 15; R.append(("warn", f"Check-ins ({s['checkins']}) and photo headcount differ by {gap:.0%} (−15)."))
        else:
            R.append(("ok", f"Check-ins ({s['checkins']}) match the photo headcount within {gap:.0%}."))
    if s["quorum"]:
        if s["checkins"] < s["quorum"]:
            score -= 15; R.append(("bad", f"Quorum of {s['quorum']} not reached (−15)."))
        else:
            R.append(("ok", f"Quorum of {s['quorum']} reached."))
        need = -(-s["quorum"] // 3)
        if s["women"] < need:
            score -= 10; R.append(("warn", f"{s['women']} women attended; at least one-third of the quorum ({need}) is required (−10)."))
        else:
            R.append(("ok", f"Women's attendance ({s['women']}) meets one-third of the quorum."))
    if s["kind"] == "gram":
        if s["notice_days"] < 7:
            score -= 10; R.append(("warn", f"Announced {max(0, s['notice_days']):.1f} days ahead; 7 clear days' notice is required (−10)."))
        else:
            R.append(("ok", f"Announced {s['notice_days']:.0f} days ahead."))
    if s["checkins"]:
        share = s["assisted"] / s["checkins"]
        if share > 0.20:
            score -= 10; R.append(("warn", f"{share:.0%} of check-ins used a borrowed phone or the assisted desk (−10)."))
    called = s["verified"] + s["not_attended"] + s["unreachable"]
    if called:
        bad = s["not_attended"] / called
        if called >= 5 and bad > 0.10:
            score -= 20; R.append(("bad", f"Verification calls: {s['not_attended']} of {called} people said they did not attend (−20)."))
        else:
            R.append(("ok", f"Verification calls: {s['verified']} of {called} confirmed attendance."))
    elif s["status"] == "completed" and s["checkins"]:
        R.append(("warn", "No verification calls recorded yet."))
    f = {"dup": 0, "time": 0, "far": 0, "q": 0}
    for p in photos:
        fl = p["flags"]
        f["dup"] += "duplicate" in fl; f["time"] += "outside meeting" in fl; f["far"] += "from the venue" in fl
        f["q"] += any(k in fl for k in ("Blurry", "Low light", "Low resolution"))
    if f["dup"]:
        score -= 20; R.append(("bad", f"{f['dup']} photo(s) look like a reused image (−20)."))
    if f["time"]:
        score -= min(20, 10 * f["time"]); R.append(("bad", f"{f['time']} photo(s) have a camera time outside the meeting."))
    if f["far"]:
        score -= 10; R.append(("bad", f"{f['far']} photo(s) were taken more than 1 km from the venue (−10)."))
    if f["q"]:
        score -= 5; R.append(("warn", f"{f['q']} photo(s) are blurry, dark or low resolution (−5)."))
    if not s["has_mom"] and s["status"] == "completed":
        score -= 5; R.append(("warn", "Minutes of meeting not uploaded yet (−5)."))
    edited = con.execute("SELECT COUNT(*) FROM resolutions WHERE meeting_id=? AND version>1", (m["id"],)).fetchone()[0]
    if edited:
        score -= 5; R.append(("warn", f"{edited} resolution(s) were amended after recording; see version history (−5)."))
    score = max(0, score)
    return {"score": score, "risk": "Low" if score >= 75 else ("Medium" if score >= 55 else "High"),
            "reasons": [{"level": a, "text": b} for a, b in R],
            "note": "The score shows what needs review. It never declares a meeting fraudulent."}


@app.get("/api/meetings")
def list_meetings(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    out = []
    for m in con.execute("SELECT * FROM meetings WHERE gp_id=? ORDER BY starts_at DESC", (gp,)).fetchall():
        s = meeting_stats(con, m); s.pop("_photos")
        s["integrity"] = integrity(con, m)["score"]
        out.append(s)
    return {"meetings": out, "agenda_subjects": AGENDA_SUBJECTS}


@app.post("/api/meetings", status_code=201)
def create_meeting(body: MeetingIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if body.starts_at < time.time() - 3600:
        raise HTTPException(422, "Start time cannot be in the past.")
    info = con.execute("SELECT population FROM gp_info WHERE gp_id=?", (gp,)).fetchone()
    quorum = body.quorum if body.quorum is not None else (db.quorum_for(info["population"]) if info and info["population"] else None)
    if quorum is None and body.kind == "gram":
        raise HTTPException(422, "Enter the quorum, or add the Panchayat's population on the Panchayat page so it is calculated.")
    title = {"gram": "Grama Sabha", "mahila": "Mahila Sabha", "special": "Special Grama Sabha"}[body.kind] + " – " + body.occasion
    mid = con.execute(
        "INSERT INTO meetings(gp_id,kind,title,occasion,venue,ward,chairperson,departments,agenda_items,agenda_notes,starts_at,ends_at,quorum,venue_lat,venue_lng,created_by,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (gp, body.kind, title, body.occasion, body.venue, body.ward, body.chairperson, body.departments, "|".join(body.agenda_items),
         body.agenda_notes, body.starts_at, body.starts_at + body.duration_minutes * 60, quorum or 0, body.venue_lat, body.venue_lng,
         user["id"], time.time())).lastrowid
    audit(con, request, user, "meeting_created", f"#{mid} {title}")
    return {"id": mid}


@app.get("/api/meetings/{mid}")
def meeting_detail(mid: int, user=Depends(current_user), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    s = meeting_stats(con, m)
    photos = s.pop("_photos")
    s["integrity"] = integrity(con, m)
    s["mom_text"] = m["mom_text"]
    s["photos"] = [{"id": p["id"], "person_count": p["person_count"], "model": p["model"], "lat": p["lat"], "lng": p["lng"],
                    "distance_m": p["distance_m"], "flags": [f for f in p["flags"].split("|") if f]} for p in photos]
    prev = con.execute("SELECT id, title, starts_at FROM meetings WHERE gp_id=? AND kind=? AND starts_at<? ORDER BY starts_at DESC LIMIT 1",
                       (m["gp_id"], m["kind"], m["starts_at"])).fetchone()
    s["previous"] = dict(prev) if prev else None
    s["action_taken"] = [dict(r) for r in con.execute("SELECT number, subject, decision, impl_status FROM resolutions WHERE meeting_id=? ORDER BY id", (prev["id"],))] if prev else []
    s["resolutions"] = [dict(r) for r in con.execute("SELECT id, number, subject, decision, impl_status, version FROM resolutions WHERE meeting_id=? ORDER BY id", (mid,))]
    return s


@app.get("/api/meetings/{mid}/code")
def live_code(mid: int, user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    now = time.time()
    if not (m["starts_at"] <= now <= m["ends_at"]):
        raise HTTPException(409, "The code is shown only while the meeting is in progress.")
    return {"code": meeting_code(app.state.secret, mid, current_window(now)), "expires_in": int(CODE_WINDOW_SECONDS - now % CODE_WINDOW_SECONDS)}


@app.post("/api/meetings/{mid}/mom")
async def upload_mom(mid: int, request: Request, file: Optional[UploadFile] = File(None), text: str = Form(""),
                     user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if time.time() < m["starts_at"]:
        raise HTTPException(409, "Minutes can be added once the meeting has started.")
    text = text.strip()[:50000]
    data = await file.read(MAX_FILE + 1) if file is not None else b""
    if not data and not text:
        raise HTTPException(422, "Upload the minutes as a PDF or Word file, or paste the text.")
    sets, args = ["mom_text=?", "mom_by=?", "mom_at=?"], [text or m["mom_text"], user["id"], time.time()]
    if data:
        kind, mime = sniff(data, ("pdf", "docx", "doc"))
        sets += ["mom_file=?", "mom_name=?", "mom_mime=?"]
        args += [data, safe_name(file.filename, kind), mime]
    con.execute(f"UPDATE meetings SET {', '.join(sets)} WHERE id=?", tuple(args) + (mid,))
    audit(con, request, user, "mom_saved", f"meeting #{mid}" + (" file" if data else "") + (" text" if text else ""))
    return {"ok": True}


@app.get("/api/meetings/{mid}/mom/file")
def get_mom(mid: int, user=Depends(current_user), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if not m["mom_file"]:
        raise HTTPException(404, "No minutes file uploaded for this meeting.")
    return download(m["mom_file"], m["mom_name"], m["mom_mime"])


@app.post("/api/meetings/{mid}/photos", status_code=201)
async def upload_photo(mid: int, request: Request, file: UploadFile = File(...), taken_hint: Optional[float] = Form(None),
                       user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if time.time() < m["starts_at"] - 1800:
        raise HTTPException(409, "Photos can be uploaded once the meeting has started.")
    if con.execute("SELECT COUNT(*) FROM photos WHERE meeting_id=?", (mid,)).fetchone()[0] >= 8:
        raise HTTPException(409, "A meeting can have at most 8 photos.")
    if not detector.available():
        raise HTTPException(503, "Automatic headcount is not available on this server.")
    data = await file.read(imaging.MAX_BYTES + 1)
    existing = [(r["id"], r["sha256"], r["dhash"]) for r in con.execute(
        "SELECT p.id, p.sha256, p.dhash FROM photos p JOIN meetings m ON m.id=p.meeting_id WHERE m.gp_id=?", (m["gp_id"],))]
    try:
        jpeg, rep = imaging.analyse(data, m["starts_at"], m["ends_at"], existing, taken_hint, (m["venue_lat"], m["venue_lng"]))
    except imaging.PhotoError as e:
        raise HTTPException(422, str(e))
    pid = con.execute(
        "INSERT INTO photos(meeting_id,sha256,dhash,width,height,brightness,sharpness,taken_at,lat,lng,distance_m,person_count,model,boxes,flags,data,uploaded_by,uploaded_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (mid, rep["sha256"], rep["dhash"], rep["width"], rep["height"], rep["brightness"], rep["sharpness"], rep["taken_at"],
         rep["lat"], rep["lng"], rep["distance_m"], rep["count"], rep["model"], json.dumps(rep["boxes"]), "|".join(rep["flags"]),
         jpeg, user["id"], time.time())).lastrowid
    audit(con, request, user, "photo_uploaded", f"meeting #{mid} photo #{pid}: {rep['count']} people (automatic)")
    return {"id": pid, "person_count": rep["count"], "boxes": rep["boxes"], "width": rep["width"], "height": rep["height"],
            "flags": rep["flags"], "model": rep["model"], "lat": rep["lat"], "lng": rep["lng"], "distance_m": rep["distance_m"]}


@app.get("/api/photos/{pid}")
def get_photo(pid: int, user=Depends(official), con=Depends(get_db)):
    p = con.execute("SELECT p.data, m.gp_id FROM photos p JOIN meetings m ON m.id=p.meeting_id WHERE p.id=?", (pid,)).fetchone()
    if not p or (user["role"] != "admin" and p["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Photo not found.")
    return RawResponse(bytes(p["data"]), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


# ---------------------------------------------------------------- attendance check-in (public)
def _checkin_token(mid, exp):
    sig = hmac.new(app.state.secret, f"checkin:{mid}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{mid}.{exp}.{sig}"


@app.post("/api/checkin/start")
def checkin_start(body: CheckinStartIn, request: Request, con=Depends(get_db)):
    if not limiter.allow("cstart:" + client_ip(request), 20, 900):
        raise HTTPException(429, "Too many attempts. Ask the attendance desk for help.")
    code = re.sub(r"\D", "", body.code)
    now, w = time.time(), current_window()
    for m in con.execute("SELECT m.*, g.name gp_name, g.block, g.district FROM meetings m JOIN gps g ON g.id=m.gp_id WHERE m.starts_at<=? AND m.ends_at>=?", (now, now)):
        if code in (meeting_code(app.state.secret, m["id"], w), meeting_code(app.state.secret, m["id"], w - 1)):
            exp = int(now + 20 * 60)
            return {"token": _checkin_token(m["id"], exp), "meeting": m["title"], "venue": m["venue"],
                    "panchayat": f"{m['gp_name']}, {m['block']}, {m['district']}"}
    raise HTTPException(422, "This room code is not valid right now. Check the code shown at the meeting.")


def _add_checkin(con, request, mid, name, last4, gender, mobile, owner, user_id, recorded_by):
    if con.execute("SELECT COUNT(*) FROM checkins WHERE meeting_id=? AND mobile=?", (mid, mobile)).fetchone()[0] >= 6:
        raise HTTPException(409, "This phone number has already been used for 6 people at this meeting.")
    try:
        cid = con.execute("INSERT INTO checkins(meeting_id,name,name_key,aadhaar_last4,mobile,phone_owner,gender,user_id,recorded_by,created_at,ip)"
                          " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (mid, name, name_key(name), last4, mobile, owner, gender, user_id, recorded_by, time.time(), client_ip(request))).lastrowid
    except db.IntegrityError:
        raise HTTPException(409, "This person is already checked in to this meeting.")
    return cid


@app.post("/api/checkin", status_code=201)
def checkin(body: CheckinIn, request: Request, user=Depends(optional_user), con=Depends(get_db)):
    if not limiter.allow("checkin:" + client_ip(request), 40, 900):
        raise HTTPException(429, "Too many check-ins from this network. Use the assisted desk.")
    try:
        mid, exp, sig = body.token.split(".")
        mid, exp = int(mid), int(exp)
    except ValueError:
        raise HTTPException(422, "Start again by entering the room code.")
    if not hmac.compare_digest(_checkin_token(mid, exp), body.token) or exp < time.time():
        raise HTTPException(422, "This check-in has expired. Enter the room code again.")
    m = con.execute("SELECT * FROM meetings WHERE id=?", (mid,)).fetchone()
    if not m or time.time() > m["ends_at"] + 600:
        raise HTTPException(409, "The meeting has ended.")
    cid = _add_checkin(con, request, mid, body.name, body.aadhaar_last4, body.gender, body.mobile, body.phone_owner,
                       user["id"] if user else None, None)
    audit(con, request, user, "checkin", f"meeting #{mid} check-in #{cid}", m["gp_id"])
    return {"ok": True, "receipt": f"SP-{mid}-{cid:05d}", "meeting": m["title"], "at": time.time(),
            "name": body.name, "masked_aadhaar": "XXXX XXXX " + body.aadhaar_last4}


@app.get("/api/checkin/mine")
def my_checkins(user=Depends(current_user), con=Depends(get_db)):
    rows = con.execute("SELECT c.id, c.created_at, c.name, c.verify_status, m.title, m.starts_at FROM checkins c JOIN meetings m ON m.id=c.meeting_id "
                       "WHERE c.user_id=? OR c.mobile=? ORDER BY c.created_at DESC LIMIT 50", (user["id"], user["mobile"])).fetchall()
    return {"checkins": [dict(r) for r in rows]}


@app.post("/api/meetings/{mid}/desk", status_code=201)
def desk_checkin(mid: int, body: DeskCheckinIn, request: Request, user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if not (m["starts_at"] <= time.time() <= m["ends_at"]):
        raise HTTPException(409, "The assisted desk works only while the meeting is in progress.")
    cid = _add_checkin(con, request, mid, _clean(body.name), body.aadhaar_last4, body.gender, body.mobile, "desk", None, user["id"])
    audit(con, request, user, "desk_checkin", f"meeting #{mid} check-in #{cid}")
    return {"ok": True, "receipt": f"SP-{mid}-{cid:05d}"}


@app.get("/api/calls")
def call_list(meeting_id: Optional[int] = None, status: str = "", user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    q = ("SELECT c.id, c.name, c.mobile, c.aadhaar_last4, c.gender, c.phone_owner, c.created_at, c.verify_status, c.verify_note, c.verified_at, "
         "m.id meeting_id, m.title, m.ends_at FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.gp_id=? AND m.ends_at<?")
    args = [gp, time.time()]
    if meeting_id:
        q += " AND m.id=?"; args.append(meeting_id)
    if status:
        q += " AND c.verify_status=?"; args.append(status)
    rows = con.execute(q + " ORDER BY m.ends_at DESC, c.id LIMIT 500", tuple(args)).fetchall()
    meetings = [dict(r) for r in con.execute("SELECT id, title, starts_at, ends_at FROM meetings WHERE gp_id=? AND ends_at<? ORDER BY starts_at DESC", (gp, time.time()))]
    return {"calls": [dict(r, aadhaar="XXXX XXXX " + r["aadhaar_last4"]) for r in rows], "meetings": meetings}


@app.patch("/api/checkins/{cid}/verify")
def verify_checkin(cid: int, body: VerifyIn, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT c.id, m.gp_id FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE c.id=?", (cid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Check-in not found.")
    con.execute("UPDATE checkins SET verify_status=?, verify_note=?, verified_by=?, verified_at=? WHERE id=?",
                (body.status, body.note.strip(), user["id"], time.time(), cid))
    audit(con, request, user, "checkin_verified", f"#{cid} {body.status}")
    return {"ok": True}


# ---------------------------------------------------------------- agenda suggestions
@app.get("/api/meetings/{mid}/suggestions")
def suggestions(mid: int, user=Depends(current_user), con=Depends(get_db)):
    own_meeting(con, user, mid)
    rows = con.execute("SELECT s.id, s.text, s.status, s.created_at, u.name author, "
                       "(SELECT COUNT(*) FROM suggestion_votes v WHERE v.suggestion_id=s.id) votes, "
                       "(SELECT COUNT(*) FROM suggestion_votes v WHERE v.suggestion_id=s.id AND v.user_id=?) mine "
                       "FROM suggestions s JOIN users u ON u.id=s.user_id WHERE s.meeting_id=? ORDER BY votes DESC, s.created_at", (user["id"], mid)).fetchall()
    return {"suggestions": [dict(r) for r in rows]}


@app.post("/api/meetings/{mid}/suggestions", status_code=201)
def add_suggestion(mid: int, body: SuggestionIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    m = own_meeting(con, user, mid)
    if m["starts_at"] <= time.time():
        raise HTTPException(409, "Suggestions close when the meeting starts.")
    if con.execute("SELECT COUNT(*) FROM suggestions WHERE meeting_id=? AND user_id=?", (mid, user["id"])).fetchone()[0] >= 3:
        raise HTTPException(409, "You can suggest up to 3 agenda items per meeting.")
    sid = con.execute("INSERT INTO suggestions(meeting_id,user_id,text,status,created_at) VALUES(?,?,?,'Open',?)", (mid, user["id"], _clean(body.text), time.time())).lastrowid
    con.execute("INSERT INTO suggestion_votes(suggestion_id,user_id) VALUES(?,?)", (sid, user["id"]))
    audit(con, request, user, "agenda_suggested", f"meeting #{mid}")
    return {"id": sid}


@app.post("/api/suggestions/{sid}/vote")
def vote_suggestion(sid: int, user=Depends(current_user), con=Depends(get_db)):
    s = con.execute("SELECT meeting_id FROM suggestions WHERE id=?", (sid,)).fetchone()
    if not s:
        raise HTTPException(404, "Suggestion not found.")
    own_meeting(con, user, s["meeting_id"])
    if con.execute("DELETE FROM suggestion_votes WHERE suggestion_id=? AND user_id=?", (sid, user["id"])).rowcount:
        return {"voted": False}
    con.execute("INSERT INTO suggestion_votes(suggestion_id,user_id) VALUES(?,?)", (sid, user["id"]))
    return {"voted": True}


@app.patch("/api/suggestions/{sid}")
def moderate_suggestion(sid: int, body: SuggestionPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    sg = con.execute("SELECT * FROM suggestions WHERE id=?", (sid,)).fetchone()
    if not sg:
        raise HTTPException(404, "Suggestion not found.")
    m = own_meeting(con, user, sg["meeting_id"])
    con.execute("UPDATE suggestions SET status=? WHERE id=?", (body.status, sid))
    if body.status == "Accepted":
        items = [x for x in (m["agenda_items"] or "").split("|") if x]
        t = sg["text"].replace("|", "/")[:160]
        if t not in items:
            con.execute("UPDATE meetings SET agenda_items=? WHERE id=?", ("|".join(items + [t]), m["id"]))
    audit(con, request, user, "agenda_suggestion", f"#{sid} {body.status}")
    return {"ok": True}


# ---------------------------------------------------------------- resolutions (tamper-evident)
RES_FIELDS = ["number", "subject", "text", "moved_by", "seconded_by", "decision", "votes_for", "votes_against", "votes_abstain", "impl_status"]


def _snap(d) -> str:
    return json.dumps({k: d.get(k) for k in RES_FIELDS}, sort_keys=True, ensure_ascii=False)


def _chain(prev, snap) -> str:
    return hashlib.sha256((prev + snap).encode("utf-8")).hexdigest()


def _opt_int(v):
    v = (v or "").strip()
    if not v:
        return None
    if not v.isdigit() or int(v) > 100000:
        raise HTTPException(422, "Vote counts must be whole numbers.")
    return int(v)


@app.get("/api/resolutions")
def list_resolutions(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    rows = con.execute("SELECT r.id, r.meeting_id, r.number, r.subject, r.text, r.moved_by, r.seconded_by, r.decision, r.votes_for, r.votes_against, "
                       "r.votes_abstain, r.impl_status, r.version, r.hash, r.doc_name, r.updated_at, m.title meeting, m.starts_at "
                       "FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE m.gp_id=? ORDER BY m.starts_at DESC, r.id", (gp,)).fetchall()
    return {"resolutions": [dict(r) for r in rows], "decisions": DECISIONS, "impl_statuses": IMPL_STATUSES}


@app.post("/api/resolutions", status_code=201)
async def add_resolution(request: Request, meeting_id: int = Form(...), subject: str = Form(...), text: str = Form(...),
                         moved_by: str = Form(""), seconded_by: str = Form(""), decision: str = Form(...),
                         votes_for: str = Form(""), votes_against: str = Form(""), votes_abstain: str = Form(""),
                         impl_status: str = Form("Not started"), file: Optional[UploadFile] = File(None),
                         user=Depends(official), con=Depends(get_db)):
    m = own_meeting(con, user, meeting_id)
    if time.time() < m["starts_at"]:
        raise HTTPException(409, "Resolutions are recorded at or after the meeting.")
    subject, text = _clean(subject)[:200], text.strip()[:5000]
    if len(subject) < 3 or len(text) < 5:
        raise HTTPException(422, "Enter the subject and the full text of the resolution.")
    if decision not in DECISIONS or impl_status not in IMPL_STATUSES:
        raise HTTPException(422, "Choose the decision and status from the list.")
    n = con.execute("SELECT COUNT(*) FROM resolutions WHERE meeting_id=?", (meeting_id,)).fetchone()[0] + 1
    d = {"number": f"R-{n:02d}", "subject": subject, "text": text, "moved_by": _clean(moved_by)[:80], "seconded_by": _clean(seconded_by)[:80],
         "decision": decision, "votes_for": _opt_int(votes_for), "votes_against": _opt_int(votes_against),
         "votes_abstain": _opt_int(votes_abstain), "impl_status": impl_status}
    doc = await file.read(MAX_FILE + 1) if file is not None else b""
    dk = sniff(doc) if doc else None
    snap = _snap(d); h = _chain("0" * 64, snap); now = time.time()
    con.execute("BEGIN")
    rid = con.execute("INSERT INTO resolutions(meeting_id," + ",".join(RES_FIELDS) + ",version,hash,doc,doc_name,doc_mime,updated_at)"
                      " VALUES(?" + ",?" * len(RES_FIELDS) + ",1,?,?,?,?,?)",
                      (meeting_id,) + tuple(d[k] for k in RES_FIELDS) + (h, doc or None, safe_name(file.filename, dk[0]) if dk else "", dk[1] if dk else "", now)).lastrowid
    con.execute("INSERT INTO resolution_versions(resolution_id,version,snapshot,reason,prev_hash,hash,changed_by,changed_at) VALUES(?,1,?,?,?,?,?,?)",
                (rid, snap, "Recorded", "0" * 64, h, user["id"], now))
    con.execute("COMMIT")
    audit(con, request, user, "resolution_added", f"#{rid} {d['number']}")
    return {"id": rid, "hash": h}


class ResolutionPatch(BaseModel):
    reason: str = Field(min_length=5, max_length=300)
    subject: Optional[str] = Field(default=None, max_length=200)
    text: Optional[str] = Field(default=None, max_length=5000)
    decision: Optional[str] = None
    impl_status: Optional[str] = None


@app.patch("/api/resolutions/{rid}")
def update_resolution(rid: int, body: ResolutionPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT r.*, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Resolution not found.")
    d = {k: r[k] for k in RES_FIELDS}
    if body.subject:
        d["subject"] = _clean(body.subject)
    if body.text:
        d["text"] = body.text.strip()
    if body.decision:
        if body.decision not in DECISIONS:
            raise HTTPException(422, "Unknown decision.")
        d["decision"] = body.decision
    if body.impl_status:
        if body.impl_status not in IMPL_STATUSES:
            raise HTTPException(422, "Unknown status.")
        d["impl_status"] = body.impl_status
    snap = _snap(d)
    if snap == _snap({k: r[k] for k in RES_FIELDS}):
        return {"version": r["version"], "hash": r["hash"]}
    text_changed = (d["subject"], d["text"], d["decision"]) != (r["subject"], r["text"], r["decision"])
    version = r["version"] + (1 if text_changed else 0)
    h = _chain(r["hash"], snap); now = time.time()
    con.execute("BEGIN")
    con.execute("UPDATE resolutions SET subject=?, text=?, decision=?, impl_status=?, version=?, hash=?, updated_at=? WHERE id=?",
                (d["subject"], d["text"], d["decision"], d["impl_status"], version, h, now, rid))
    con.execute("INSERT INTO resolution_versions(resolution_id,version,snapshot,reason,prev_hash,hash,changed_by,changed_at) VALUES(?,?,?,?,?,?,?,?)",
                (rid, version, snap, _clean(body.reason), r["hash"], h, user["id"], now))
    con.execute("COMMIT")
    audit(con, request, user, "resolution_updated", f"#{rid} v{version}: {body.reason}")
    return {"version": version, "hash": h}


@app.get("/api/resolutions/{rid}/history")
def resolution_history(rid: int, user=Depends(current_user), con=Depends(get_db)):
    r = con.execute("SELECT r.hash, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Resolution not found.")
    rows = con.execute("SELECT v.version, v.snapshot, v.reason, v.prev_hash, v.hash, v.changed_at, u.name changed_by FROM resolution_versions v "
                       "LEFT JOIN users u ON u.id=v.changed_by WHERE v.resolution_id=? ORDER BY v.id", (rid,)).fetchall()
    ok, prev = True, "0" * 64
    hist = []
    for v in rows:
        good = v["prev_hash"] == prev and _chain(prev, v["snapshot"]) == v["hash"]
        ok = ok and good
        prev = v["hash"]
        hist.append({"version": v["version"], "data": json.loads(v["snapshot"]), "reason": v["reason"], "hash": v["hash"],
                     "changed_at": v["changed_at"], "changed_by": v["changed_by"], "valid": good})
    return {"history": hist, "chain_valid": ok and prev == r["hash"]}


@app.get("/api/resolutions/{rid}/document")
def resolution_doc(rid: int, user=Depends(current_user), con=Depends(get_db)):
    r = con.execute("SELECT r.doc, r.doc_name, r.doc_mime, m.gp_id FROM resolutions r JOIN meetings m ON m.id=r.meeting_id WHERE r.id=?", (rid,)).fetchone()
    if not r or not r["doc"] or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "No document attached.")
    return download(r["doc"], r["doc_name"], r["doc_mime"])


# ---------------------------------------------------------------- budget, funds, documents
@app.get("/api/budget")
def budget(year: str = "", user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    years = sorted({r["year"] for r in con.execute("SELECT year FROM budget_lines WHERE gp_id=? UNION SELECT year FROM scheme_funds WHERE gp_id=? "
                                                   "UNION SELECT year FROM documents WHERE gp_id=? AND year<>''", (gp, gp, gp))}, reverse=True)
    y = year if year in years else (years[0] if years else "")
    lines = [dict(r) for r in con.execute("SELECT id, kind, head, amount, notes, updated_at FROM budget_lines WHERE gp_id=? AND year=? ORDER BY kind, amount DESC", (gp, y))]
    funds = [dict(r, balance=round(r["opening"] + r["received"] - r["spent"], 2)) for r in
             con.execute("SELECT id, scheme, opening, received, spent, updated_at FROM scheme_funds WHERE gp_id=? AND year=? ORDER BY received DESC", (gp, y))]
    docs = [dict(r) for r in con.execute("SELECT id, category, title, year, name, sha256, uploaded_at FROM documents WHERE gp_id=? ORDER BY uploaded_at DESC", (gp,))]
    rec = sum(l["amount"] for l in lines if l["kind"] == "receipt")
    exp = sum(l["amount"] for l in lines if l["kind"] == "expenditure")
    return {"years": years, "year": y, "lines": lines, "funds": funds, "documents": docs,
            "totals": {"receipts": round(rec, 2), "expenditure": round(exp, 2), "surplus": round(rec - exp, 2)}}


@app.post("/api/budget/lines", status_code=201)
def add_budget_line(body: BudgetLineIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    lid = con.execute("INSERT INTO budget_lines(gp_id,year,kind,head,amount,notes,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                      (gp, body.year, body.kind, _clean(body.head), body.amount, body.notes.strip(), user["id"], time.time())).lastrowid
    audit(con, request, user, "budget_line_added", f"{body.year} {body.kind} {body.head} ₹{body.amount}")
    return {"id": lid}


@app.delete("/api/budget/lines/{lid}")
def delete_budget_line(lid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT * FROM budget_lines WHERE id=?", (lid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("DELETE FROM budget_lines WHERE id=?", (lid,))
    audit(con, request, user, "budget_line_deleted", f"{r['year']} {r['kind']} {r['head']} ₹{r['amount']}")
    return {"ok": True}


@app.post("/api/budget/funds")
def save_fund(body: FundIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    now = time.time()
    if not con.execute("UPDATE scheme_funds SET opening=?, received=?, spent=?, updated_by=?, updated_at=? WHERE gp_id=? AND year=? AND scheme=?",
                       (body.opening, body.received, body.spent, user["id"], now, gp, body.year, _clean(body.scheme))).rowcount:
        con.execute("INSERT INTO scheme_funds(gp_id,year,scheme,opening,received,spent,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (gp, body.year, _clean(body.scheme), body.opening, body.received, body.spent, user["id"], now))
    audit(con, request, user, "fund_saved", f"{body.year} {body.scheme}")
    return {"ok": True}


@app.post("/api/documents", status_code=201)
async def upload_document(request: Request, category: str = Form(...), title: str = Form(...), year: str = Form(""),
                          file: UploadFile = File(...), user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if category not in ("Budget", "Accounts", "Audit report", "GPDP", "Other"):
        raise HTTPException(422, "Choose a document category.")
    if year and not re.match(r"^\d{4}-\d{2}$", year):
        raise HTTPException(422, "Year must look like 2025-26.")
    data = await file.read(MAX_FILE + 1)
    kind, mime = sniff(data, ("pdf", "docx", "doc", "jpeg", "png"))
    did = con.execute("INSERT INTO documents(gp_id,category,title,year,data,name,mime,sha256,uploaded_by,uploaded_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (gp, category, _clean(title)[:150], year, data, safe_name(file.filename, kind), mime, hashlib.sha256(data).hexdigest(), user["id"], time.time())).lastrowid
    audit(con, request, user, "document_uploaded", f"#{did} {category}: {title}")
    return {"id": did}


@app.get("/api/documents/{did}")
def get_document(did: int, user=Depends(current_user), con=Depends(get_db)):
    d = con.execute("SELECT * FROM documents WHERE id=?", (did,)).fetchone()
    if not d or (user["role"] != "admin" and d["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Document not found.")
    return download(d["data"], d["name"], d["mime"])


# ---------------------------------------------------------------- works & social audit
@app.get("/api/works")
def works(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    rows = [dict(r) for r in con.execute(
        "SELECT w.*, (SELECT AVG(rating) FROM work_feedback f WHERE f.work_id=w.id) avg_rating, "
        "(SELECT COUNT(*) FROM work_feedback f WHERE f.work_id=w.id) ratings, "
        "(SELECT rating FROM work_feedback f WHERE f.work_id=w.id AND f.user_id=?) my_rating FROM works w WHERE w.gp_id=? ORDER BY w.updated_at DESC",
        (user["id"], gp))]
    for w in rows:
        w["avg_rating"] = round(float(w["avg_rating"]), 1) if w["avg_rating"] is not None else None
    return {"works": rows, "statuses": WORK_STATUSES}


@app.post("/api/works", status_code=201)
def add_work(body: WorkIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    wid = con.execute("INSERT INTO works(gp_id,name,scheme,ward,agency,sanctioned,start_date,end_date,created_by,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.name), _clean(body.scheme), _clean(body.ward), _clean(body.agency), body.sanctioned,
                       body.start_date, body.end_date, user["id"], time.time())).lastrowid
    audit(con, request, user, "work_added", f"#{wid} {body.name}")
    return {"id": wid}


@app.patch("/api/works/{wid}")
def update_work(wid: int, body: WorkPatch, request: Request, user=Depends(official), con=Depends(get_db)):
    w = con.execute("SELECT * FROM works WHERE id=?", (wid,)).fetchone()
    if not w or (user["role"] != "admin" and w["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Work not found.")
    if body.status is not None and body.status not in WORK_STATUSES:
        raise HTTPException(422, "Unknown status.")
    progress = w["progress"] if body.progress is None else body.progress
    status = body.status or ("Completed" if progress == 100 else ("Ongoing" if progress > 0 and w["status"] == "Not started" else w["status"]))
    spent = w["spent"] if body.spent is None else body.spent
    con.execute("UPDATE works SET progress=?, status=?, spent=?, end_date=?, updated_at=? WHERE id=?",
                (progress, status, spent, body.end_date if body.end_date is not None else w["end_date"], time.time(), wid))
    audit(con, request, user, "work_updated", f"#{wid} {progress}% {status} spent ₹{spent}")
    return {"ok": True}


@app.post("/api/works/{wid}/feedback", status_code=201)
def work_feedback(wid: int, body: FeedbackIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    w = con.execute("SELECT gp_id FROM works WHERE id=?", (wid,)).fetchone()
    if not w or w["gp_id"] != user["gp_id"]:
        raise HTTPException(404, "Work not found.")
    now = time.time()
    if not con.execute("UPDATE work_feedback SET rating=?, comment=?, at=? WHERE work_id=? AND user_id=?", (body.rating, body.comment.strip(), now, wid, user["id"])).rowcount:
        con.execute("INSERT INTO work_feedback(work_id,user_id,rating,comment,at) VALUES(?,?,?,?,?)", (wid, user["id"], body.rating, body.comment.strip(), now))
    audit(con, request, user, "work_rated", f"#{wid} {body.rating}/5")
    return {"ok": True}


@app.get("/api/works/{wid}/feedback")
def work_feedback_list(wid: int, user=Depends(current_user), con=Depends(get_db)):
    w = con.execute("SELECT gp_id FROM works WHERE id=?", (wid,)).fetchone()
    if not w or (user["role"] != "admin" and w["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Work not found.")
    rows = con.execute("SELECT f.rating, f.comment, f.at, u.name FROM work_feedback f JOIN users u ON u.id=f.user_id WHERE f.work_id=? ORDER BY f.at DESC", (wid,)).fetchall()
    return {"feedback": [dict(r) for r in rows]}


# ---------------------------------------------------------------- grievances
def _griev(con, user, ref):
    g = con.execute("SELECT * FROM grievances WHERE ref=?", (ref.strip().upper(),)).fetchone()
    if not g:
        raise HTTPException(404, "No grievance with that reference number.")
    is_off = user["role"] == "admin" or (user["role"] == "official" and g["gp_id"] == user["gp_id"])
    if g["user_id"] != user["id"] and not is_off:
        raise HTTPException(404, "No grievance with that reference number.")
    return g, is_off


def _gview(g, owner=None):
    d = {k: g[k] for k in ("id", "ref", "category", "subject", "details", "private", "status", "progress", "assigned_to", "funding_amount",
                           "funding_source", "funding_date", "expected_date", "lat", "lng", "rating", "feedback", "created_at", "updated_at", "resolved_at")}
    d["has_photo"] = bool(g["photo_mime"])
    if owner:
        d["owner"], d["owner_mobile"] = owner
    return d


@app.post("/api/grievances", status_code=201)
async def new_grievance(request: Request, category: str = Form(...), subject: str = Form(...), details: str = Form(...),
                        lat: Optional[float] = Form(None), lng: Optional[float] = Form(None), photo: Optional[UploadFile] = File(None),
                        user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    if category not in GRIEVANCE_CATEGORIES:
        raise HTTPException(422, "Choose a category from the list.")
    subject, details = _clean(subject)[:150], details.strip()[:3000]
    if len(subject) < 4 or len(details) < 10:
        raise HTTPException(422, "Give a short subject and describe the problem (at least 10 characters).")
    if not limiter.allow(f"griev:{user['id']}", 10, 86400):
        raise HTTPException(429, "Daily limit reached. Visit the Panchayat office.")
    pdata, pmime = None, ""
    if photo is not None:
        raw = await photo.read(MAX_FILE + 1)
        if raw:
            _, pmime = sniff(raw, ("jpeg", "png"))
            pdata = raw
    if lat is not None and not (-90 <= lat <= 90 and lng is not None and -180 <= lng <= 180):
        lat = lng = None
    now = time.time()
    for _ in range(5):
        ref = "SP" + datetime.now(IST).strftime("%y") + "-" + secrets.token_hex(3).upper()
        try:
            gid = con.execute("INSERT INTO grievances(gp_id,ref,user_id,category,subject,details,private,lat,lng,photo,photo_mime,created_at,updated_at)"
                              " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (gp, ref, user["id"], category, subject, details, int(category.startswith("Women")), lat, lng, pdata, pmime, now, now)).lastrowid
            break
        except db.IntegrityError:
            continue
    else:
        raise HTTPException(500, "Could not create a reference number. Try again.")
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,at) VALUES(?,?,'citizen','status',?,?)",
                (gid, user["id"], "Submitted", now))
    audit(con, request, user, "grievance_created", ref)
    return {"ref": ref, "private": category.startswith("Women")}


@app.get("/api/grievances")
def grievances(scope: str = "mine", status: str = "", category: str = "", user=Depends(current_user), con=Depends(get_db)):
    if scope == "all":
        if user["role"] not in ("official", "admin"):
            raise HTTPException(403, "Only officials can see all grievances.")
        q, args = "SELECT g.*, u.name owner, u.mobile owner_mobile FROM grievances g JOIN users u ON u.id=g.user_id WHERE g.gp_id=?", [my_gp(user)]
        if status:
            q += " AND g.status=?"; args.append(status)
        if category:
            q += " AND g.category=?"; args.append(category)
        rows = con.execute(q + " ORDER BY (g.status IN ('Resolved','Rejected')), g.created_at DESC LIMIT 500", tuple(args)).fetchall()
        counts = {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM grievances WHERE gp_id=? GROUP BY status", (my_gp(user),))}
        return {"grievances": [_gview(r, (r["owner"], r["owner_mobile"])) for r in rows], "counts": counts,
                "statuses": GRIEVANCE_STATUSES, "categories": GRIEVANCE_CATEGORIES}
    rows = con.execute("SELECT * FROM grievances WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    return {"grievances": [_gview(r) for r in rows], "categories": GRIEVANCE_CATEGORIES}


@app.get("/api/grievances/{ref}")
def grievance_detail(ref: str, user=Depends(current_user), con=Depends(get_db)):
    g, is_off = _griev(con, user, ref)
    q = "SELECT m.kind, m.body, m.meta, m.internal, m.at, m.author_role, u.name author FROM grievance_messages m LEFT JOIN users u ON u.id=m.author_id WHERE m.grievance_id=?"
    if not is_off:
        q += " AND m.internal=0"
    msgs = [dict(r, meta=json.loads(r["meta"] or "{}")) for r in con.execute(q + " ORDER BY m.id", (g["id"],))]
    owner = con.execute("SELECT name, mobile FROM users WHERE id=?", (g["user_id"],)).fetchone()
    return {"grievance": _gview(g, (owner["name"], owner["mobile"]) if is_off else None), "messages": msgs,
            "can_manage": is_off, "is_owner": g["user_id"] == user["id"], "statuses": GRIEVANCE_STATUSES}


@app.get("/api/grievances/{ref}/photo")
def grievance_photo(ref: str, user=Depends(current_user), con=Depends(get_db)):
    g, _ = _griev(con, user, ref)
    if not g["photo"]:
        raise HTTPException(404, "No photo attached.")
    return RawResponse(bytes(g["photo"]), media_type=g["photo_mime"], headers={"Cache-Control": "private, no-store"})


@app.post("/api/grievances/{ref}/messages", status_code=201)
def grievance_message(ref: str, body: GrievanceMsgIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    g, is_off = _griev(con, user, ref)
    role = "official" if (is_off and g["user_id"] != user["id"]) else "citizen"
    now = time.time()
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,at) VALUES(?,?,?,?,?,?)",
                (g["id"], user["id"], role, "message", body.body.strip(), now))
    con.execute("UPDATE grievances SET updated_at=? WHERE id=?", (now, g["id"]))
    audit(con, request, user, "grievance_message", g["ref"])
    return {"ok": True}


@app.post("/api/grievances/{ref}/action")
def grievance_action(ref: str, body: GrievanceActionIn, request: Request, user=Depends(official), con=Depends(get_db)):
    g, is_off = _griev(con, user, ref)
    if not is_off:
        raise HTTPException(403, "Only officials of this Panchayat can act on it.")
    now, a, meta, sets = time.time(), body.action, {}, {}
    msg = body.message.strip()
    if a == "accept":
        sets["status"] = "Accepted"
        if body.assigned_to: sets["assigned_to"] = _clean(body.assigned_to); meta["assigned_to"] = sets["assigned_to"]
        if body.expected_date: sets["expected_date"] = body.expected_date; meta["expected_date"] = body.expected_date
    elif a == "reject":
        if len(msg) < 5:
            raise HTTPException(422, "Give the reason for rejecting the grievance.")
        sets["status"] = "Rejected"
    elif a == "progress":
        if body.progress is None:
            raise HTTPException(422, "Enter the progress in percent.")
        sets["progress"] = body.progress; meta["progress"] = body.progress
        sets["status"] = "In progress" if g["status"] not in ("Funding sanctioned",) else g["status"]
        if body.expected_date: sets["expected_date"] = body.expected_date; meta["expected_date"] = body.expected_date
    elif a == "funding":
        if body.funding_amount is None or not body.funding_source.strip():
            raise HTTPException(422, "Enter the amount sanctioned and the fund source.")
        sets.update(status="Funding sanctioned", funding_amount=body.funding_amount, funding_source=_clean(body.funding_source), funding_date=body.funding_date)
        meta.update(amount=body.funding_amount, source=sets["funding_source"], date=body.funding_date)
    elif a == "assign":
        if not body.assigned_to.strip():
            raise HTTPException(422, "Enter who the grievance is assigned to.")
        sets["assigned_to"] = _clean(body.assigned_to); meta["assigned_to"] = sets["assigned_to"]
    elif a == "resolve":
        if len(msg) < 5:
            raise HTTPException(422, "Describe what was done to resolve it.")
        sets.update(status="Resolved", progress=100, resolved_at=now)
    if g["status"] in ("Resolved", "Rejected") and a not in ("note", "accept"):
        raise HTTPException(409, f"This grievance is {g['status'].lower()}. Accept it again first if it needs more work.")
    if sets:
        sets["updated_at"] = now
        con.execute("UPDATE grievances SET " + ", ".join(f"{k}=?" for k in sets) + " WHERE id=?", tuple(sets.values()) + (g["id"],))
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,meta,internal,at) VALUES(?,?,?,?,?,?,?,?)",
                (g["id"], user["id"], "official", a, msg, json.dumps(meta), 1 if a == "note" else 0, now))
    audit(con, request, user, "grievance_" + a, g["ref"])
    return {"ok": True, "status": sets.get("status", g["status"])}


@app.post("/api/grievances/{ref}/feedback")
def grievance_feedback(ref: str, body: GrievanceFeedbackIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    g, _ = _griev(con, user, ref)
    if g["user_id"] != user["id"]:
        raise HTTPException(403, "Only the person who raised it can give feedback.")
    if g["status"] != "Resolved":
        raise HTTPException(409, "Feedback can be given once the grievance is resolved.")
    now = time.time()
    status = g["status"]
    if body.reopen:
        if now - (g["resolved_at"] or now) > 15 * 86400:
            raise HTTPException(409, "Grievances can be reopened within 15 days of resolution. Please raise a new one.")
        status = "Reopened"
    con.execute("UPDATE grievances SET rating=?, feedback=?, status=?, updated_at=? WHERE id=?", (body.rating, body.comment.strip(), status, now, g["id"]))
    con.execute("INSERT INTO grievance_messages(grievance_id,author_id,author_role,kind,body,meta,at) VALUES(?,?,'citizen',?,?,?,?)",
                (g["id"], user["id"], "reopen" if body.reopen else "feedback", body.comment.strip(), json.dumps({"rating": body.rating}), now))
    audit(con, request, user, "grievance_feedback", f"{g['ref']} {body.rating}/5{' reopened' if body.reopen else ''}")
    return {"ok": True, "status": status}


# ---------------------------------------------------------------- health camps
def _camp_view(r, now, day0, day1):
    when = "past" if r["ends_at"] < now else ("today" if r["starts_at"] < day1 and r["ends_at"] >= day0 else "upcoming")
    return dict(r, when=when)


@app.get("/api/camps")
def camps(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    now = time.time(); d0, d1 = ist_day_bounds(now)
    rows = con.execute("SELECT c.id, c.title, c.camp_type, c.organiser, c.venue, c.starts_at, c.ends_at, c.capacity, c.services, c.contact_phone, c.notes, c.cancelled, "
                       "(SELECT COUNT(*) FROM camp_regs r WHERE r.camp_id=c.id) registered FROM camps c WHERE c.gp_id=? ORDER BY c.starts_at DESC", (gp,)).fetchall()
    mine = {}
    for r in con.execute("SELECT r.id, r.camp_id, r.name, r.age, r.gender, r.relation, r.token, r.attended FROM camp_regs r JOIN camps c ON c.id=r.camp_id "
                         "WHERE r.user_id=? AND c.gp_id=? ORDER BY r.id", (user["id"], gp)):
        mine.setdefault(r["camp_id"], []).append(dict(r))
    return {"camps": [dict(_camp_view(r, now, d0, d1), mine=mine.get(r["id"], [])) for r in rows], "types": CAMP_TYPES}


@app.post("/api/camps", status_code=201)
def add_camp(body: CampIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    if body.camp_type not in CAMP_TYPES:
        raise HTTPException(422, "Choose the camp type from the list.")
    cid = con.execute("INSERT INTO camps(gp_id,title,camp_type,organiser,venue,starts_at,ends_at,capacity,services,contact_phone,notes,created_by,created_at)"
                      " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.title), body.camp_type, _clean(body.organiser), _clean(body.venue), body.starts_at,
                       body.starts_at + body.duration_minutes * 60, body.capacity, body.services.strip(), body.contact_phone.strip(),
                       body.notes.strip(), user["id"], time.time())).lastrowid
    audit(con, request, user, "camp_created", f"#{cid} {body.title}")
    return {"id": cid}


@app.post("/api/camps/{cid}/cancel")
def cancel_camp(cid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    c = con.execute("SELECT * FROM camps WHERE id=?", (cid,)).fetchone()
    if not c or (user["role"] != "admin" and c["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Camp not found.")
    con.execute("UPDATE camps SET cancelled=1 WHERE id=?", (cid,))
    audit(con, request, user, "camp_cancelled", f"#{cid}")
    return {"ok": True}


@app.post("/api/camps/{cid}/registrations", status_code=201)
def register_camp(cid: int, body: CampRegIn, request: Request, user=Depends(current_user), con=Depends(get_db)):
    c = con.execute("SELECT * FROM camps WHERE id=?", (cid,)).fetchone()
    if not c or c["gp_id"] != user["gp_id"]:
        raise HTTPException(404, "Camp not found.")
    if c["cancelled"]:
        raise HTTPException(409, "This camp has been cancelled.")
    if c["ends_at"] < time.time():
        raise HTTPException(409, "This camp is over.")
    have = con.execute("SELECT COUNT(*) FROM camp_regs WHERE camp_id=? AND user_id=?", (cid, user["id"])).fetchone()[0]
    if have + len(body.people) > 10:
        raise HTTPException(409, "You can register up to 10 family members for one camp.")
    taken = con.execute("SELECT COUNT(*) FROM camp_regs WHERE camp_id=?", (cid,)).fetchone()[0]
    if taken + len(body.people) > c["capacity"]:
        raise HTTPException(409, f"Only {max(0, c['capacity'] - taken)} place(s) left.")
    out = []
    con.execute("BEGIN")
    try:
        for p in body.people:
            n = con.execute("SELECT COUNT(*) FROM camp_regs WHERE camp_id=?", (cid,)).fetchone()[0] + 1
            token = f"C{cid}-{n:04d}"
            con.execute("INSERT INTO camp_regs(camp_id,user_id,name,name_key,age,gender,relation,token,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                        (cid, user["id"], p.name, name_key(p.name), p.age, p.gender, p.relation, token, time.time()))
            out.append({"name": p.name, "token": token})
        con.execute("COMMIT")
    except db.IntegrityError:
        con.execute("ROLLBACK")
        raise HTTPException(409, "One of these people is already registered for this camp.")
    audit(con, request, user, "camp_registered", f"#{cid}: {len(out)} people")
    return {"registered": out}


@app.delete("/api/camps/registrations/{rid}")
def cancel_registration(rid: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
    r = con.execute("SELECT r.*, c.gp_id FROM camp_regs r JOIN camps c ON c.id=r.camp_id WHERE r.id=?", (rid,)).fetchone()
    is_off = user["role"] == "admin" or (user["role"] == "official" and r and r["gp_id"] == user["gp_id"])
    if not r or (r["user_id"] != user["id"] and not is_off):
        raise HTTPException(404, "Registration not found.")
    con.execute("DELETE FROM camp_regs WHERE id=?", (rid,))
    audit(con, request, user, "camp_registration_cancelled", f"{r['token']}")
    return {"ok": True}


@app.get("/api/camps/{cid}/registrations")
def camp_registrations(cid: int, user=Depends(official), con=Depends(get_db)):
    c = con.execute("SELECT gp_id FROM camps WHERE id=?", (cid,)).fetchone()
    if not c or (user["role"] != "admin" and c["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Camp not found.")
    rows = con.execute("SELECT r.id, r.token, r.name, r.age, r.gender, r.relation, r.attended, u.name registered_by, u.mobile FROM camp_regs r "
                       "JOIN users u ON u.id=r.user_id WHERE r.camp_id=? ORDER BY r.id", (cid,)).fetchall()
    return {"registrations": [dict(r, mobile=mask(r["mobile"])) for r in rows]}


@app.post("/api/camps/registrations/{rid}/attended")
def mark_attended(rid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    r = con.execute("SELECT r.id, r.attended, c.gp_id FROM camp_regs r JOIN camps c ON c.id=r.camp_id WHERE r.id=?", (rid,)).fetchone()
    if not r or (user["role"] != "admin" and r["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Registration not found.")
    con.execute("UPDATE camp_regs SET attended=? WHERE id=?", (0 if r["attended"] else 1, rid))
    return {"attended": not r["attended"]}


# ---------------------------------------------------------------- women empowerment
@app.get("/api/women")
def women(user=Depends(current_user), con=Depends(get_db)):
    gp = my_gp(user)
    now = time.time()
    agg = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN c.gender='female' THEN 1 ELSE 0 END) w FROM checkins c JOIN meetings m ON m.id=c.meeting_id "
                      "WHERE m.gp_id=? AND m.kind IN ('gram','special')", (gp,)).fetchone()
    n, w = int(agg["n"] or 0), int(agg["w"] or 0)
    mahila = [dict(r) for r in con.execute("SELECT id, title, venue, starts_at, ends_at FROM meetings WHERE gp_id=? AND kind='mahila' ORDER BY starts_at DESC", (gp,))]
    wg = con.execute("SELECT COUNT(*) n, SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) r FROM grievances WHERE gp_id=? AND private=1", (gp,)).fetchone()
    shgs = [dict(r) for r in con.execute("SELECT * FROM shgs WHERE gp_id=? ORDER BY name", (gp,))]
    g = con.execute("SELECT pai2_themes, block_id, district_id FROM gps WHERE id=?", (gp,)).fetchone()
    t9 = json.loads(g["pai2_themes"])[8] if g and g["pai2_themes"] else None
    trainings = [dict(r) for r in con.execute("SELECT id, title, camp_type, venue, starts_at, ends_at FROM camps WHERE gp_id=? AND camp_type IN ('Skill training','Women''s health') AND cancelled=0 AND ends_at>=? ORDER BY starts_at", (gp, now))]
    return {"attendance": n, "women": w, "women_share": round(100 * w / n) if n else None,
            "mahila_sabhas": mahila, "mahila_held": sum(1 for x in mahila if x["starts_at"] <= now),
            "women_grievances": int(wg["n"] or 0), "women_grievances_resolved": int(wg["r"] or 0),
            "shgs": shgs, "shg_members": sum(s["members"] for s in shgs),
            "pai_women": {"score": t9[0], "grade": t9[1]} if t9 else None,
            "block_avg": (_avg_themes(con, "block_id=?", (g["block_id"],)) or [None] * 9)[8] if g else None,
            "district_avg": (_avg_themes(con, "district_id=?", (g["district_id"],)) or [None] * 9)[8] if g else None,
            "trainings": trainings, "schemes": WOMEN_SCHEMES, "helplines": HELPLINES}


@app.post("/api/shgs", status_code=201)
def add_shg(body: ShgIn, request: Request, user=Depends(official), con=Depends(get_db)):
    gp = my_gp(user)
    sid = con.execute("INSERT INTO shgs(gp_id,name,activity,members,leader,contact,formed_year,bank_linked,products,created_by,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (gp, _clean(body.name), _clean(body.activity), body.members, _clean(body.leader), body.contact.strip(), body.formed_year,
                       int(body.bank_linked), body.products.strip(), user["id"], time.time())).lastrowid
    audit(con, request, user, "shg_added", body.name)
    return {"id": sid}


@app.delete("/api/shgs/{sid}")
def delete_shg(sid: int, request: Request, user=Depends(official), con=Depends(get_db)):
    s = con.execute("SELECT * FROM shgs WHERE id=?", (sid,)).fetchone()
    if not s or (user["role"] != "admin" and s["gp_id"] != user["gp_id"]):
        raise HTTPException(404, "Not found.")
    con.execute("DELETE FROM shgs WHERE id=?", (sid,))
    audit(con, request, user, "shg_removed", s["name"])
    return {"ok": True}


# ---------------------------------------------------------------- home dashboard
@app.get("/api/home")
def home(user=Depends(current_user), con=Depends(get_db)):
    if not user["gp_id"]:
        return {"gp": None}
    gp = user["gp_id"]; now = time.time()
    g = con.execute("SELECT id, name, block, district, pai2, pai1, pai2_themes FROM gps WHERE id=?", (gp,)).fetchone()
    nxt = con.execute("SELECT * FROM meetings WHERE gp_id=? AND ends_at>=? ORDER BY starts_at LIMIT 1", (gp, now)).fetchone()
    t = json.loads(g["pai2_themes"]) if g["pai2_themes"] else None
    out = {"gp": {"id": g["id"], "name": g["name"], "block": g["block"], "district": g["district"], "pai2": g["pai2"], "pai1": g["pai1"],
                  "grade": grade_of(g["pai2"]), "governance": t[7] if t else None},
           "next_meeting": None, "camps_upcoming": con.execute("SELECT COUNT(*) FROM camps WHERE gp_id=? AND ends_at>=? AND cancelled=0", (gp, now)).fetchone()[0],
           "works": con.execute("SELECT COUNT(*) FROM works WHERE gp_id=?", (gp,)).fetchone()[0],
           "my_open_grievances": con.execute("SELECT COUNT(*) FROM grievances WHERE user_id=? AND status NOT IN ('Resolved','Rejected')", (user["id"],)).fetchone()[0]}
    if nxt:
        s = meeting_stats(con, nxt); s.pop("_photos"); out["next_meeting"] = s
    if user["role"] != "citizen":
        out["open_grievances"] = con.execute("SELECT COUNT(*) FROM grievances WHERE gp_id=? AND status NOT IN ('Resolved','Rejected')", (gp,)).fetchone()[0]
        out["pending_calls"] = con.execute("SELECT COUNT(*) FROM checkins c JOIN meetings m ON m.id=c.meeting_id WHERE m.gp_id=? AND m.ends_at<? AND c.verify_status='pending'", (gp, now)).fetchone()[0]
    return out


# ---------------------------------------------------------------- admin
@app.get("/api/admin/users")
def admin_users(q: str = "", role: str = "", user=Depends(admin), con=Depends(get_db)):
    like = f"%{q.strip().lower()}%"
    sql = ("SELECT u.id, u.name, u.mobile, u.role, u.designation, u.active, u.created_at, u.last_login, u.locked_until, g.name gp, g.block, g.district "
           "FROM users u LEFT JOIN gps g ON g.id=u.gp_id WHERE (LOWER(u.name) LIKE ? OR u.mobile LIKE ?)")
    args = [like, like]
    if role in ("citizen", "official", "admin"):
        sql += " AND u.role=?"; args.append(role)
    return {"users": [dict(r) for r in con.execute(sql + " ORDER BY u.created_at DESC LIMIT 300", tuple(args))]}


@app.post("/api/admin/officials", status_code=201)
def create_official(body: OfficialIn, request: Request, user=Depends(admin), con=Depends(get_db)):
    problem = password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    if body.role == "official" and not gp_row(con, body.gp_id):
        raise HTTPException(422, "Choose the village panchayat this official works for.")
    if con.execute("SELECT 1 FROM users WHERE mobile=?", (body.mobile,)).fetchone():
        raise HTTPException(409, "An account with this mobile number already exists. Change its role from the user list instead.")
    uid = con.execute("INSERT INTO users(name,mobile,gender,role,designation,gp_id,pw_hash,must_change_pw,created_at) VALUES(?,?,?,?,?,?,?,1,?)",
                      (_clean(body.name), body.mobile, body.gender, body.role, _clean(body.designation), body.gp_id, hash_password(body.password), time.time())).lastrowid
    audit(con, request, user, "official_created", f"user #{uid} {body.designation}", body.gp_id)
    return {"id": uid}


@app.patch("/api/admin/users/{uid}")
def admin_update_user(uid: int, body: UserPatch, request: Request, user=Depends(admin), con=Depends(get_db)):
    if uid == user["id"] and (body.role or body.active is not None):
        raise HTTPException(409, "You cannot change your own role or status.")
    u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        raise HTTPException(404, "User not found.")
    if body.gp_id is not None:
        if not gp_row(con, body.gp_id):
            raise HTTPException(422, "Unknown village panchayat.")
        con.execute("UPDATE users SET gp_id=? WHERE id=?", (body.gp_id, uid))
    if body.role:
        if body.role == "official" and not (body.gp_id or u["gp_id"]):
            raise HTTPException(422, "Attach the official to a village panchayat first.")
        con.execute("UPDATE users SET role=? WHERE id=?", (body.role, uid))
    if body.designation is not None:
        con.execute("UPDATE users SET designation=? WHERE id=?", (_clean(body.designation), uid))
    if body.active is not None:
        con.execute("UPDATE users SET active=?, locked_until=0, failed_logins=0 WHERE id=?", (int(body.active), uid))
        if not body.active:
            con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    audit(con, request, user, "user_updated", f"user #{uid} {body.model_dump(exclude_none=True)}")
    return {"ok": True}


@app.post("/api/admin/users/{uid}/reset-password")
def admin_reset_password(uid: int, request: Request, user=Depends(admin), con=Depends(get_db)):
    if not con.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
        raise HTTPException(404, "User not found.")
    temp = "Temp" + secrets.token_hex(3) + "7"
    con.execute("UPDATE users SET pw_hash=?, must_change_pw=1, failed_logins=0, locked_until=0 WHERE id=?", (hash_password(temp), uid))
    con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    audit(con, request, user, "password_reset", f"user #{uid}")
    return {"temporary_password": temp}


@app.get("/api/admin/audit")
def audit_log(user=Depends(admin), con=Depends(get_db)):
    rows = con.execute("SELECT a.at, a.action, a.detail, a.ip, u.name, g.name gp FROM audit a LEFT JOIN users u ON u.id=a.user_id "
                       "LEFT JOIN gps g ON g.id=a.gp_id ORDER BY a.id DESC LIMIT 300").fetchall()
    return {"audit": [dict(r) for r in rows]}


@app.get("/api/health")
def health():
    return {"ok": config_error() is None, "database": "postgres" if db.IS_PG else "sqlite", "problem": config_error(),
            "headcount_model": detector.available(), "health_reportmate": "ready" if _ready and hrm_store.ensure_ready() is None else
            ("not started" if not _ready else "needs HEALTH_ENCRYPTION_KEY")}


# ---------------------------------------------------------------- Health ReportMate (citizen medical reports module)
app.include_router(hrm_router(get_db=get_db, current_user=current_user, client_ip=client_ip))


@app.get("/health")
def health_reportmate_page():
    return FileResponse(FRONTEND / "health.html", media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/health-share")
def health_share_page():
    return FileResponse(FRONTEND / "health-share.html", media_type="text/html",
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


# ---------------------------------------------------------------- frontend files
STATIC = {"manifest.webmanifest": "application/manifest+json", "sw.js": "application/javascript", "icon.svg": "image/svg+xml",
          "icon-192.png": "image/png", "icon-512.png": "image/png", "index.html": "text/html"}


@app.get("/")
def index():
    f = FRONTEND / "index.html"
    if not f.exists():
        return RedirectResponse("/index.html", status_code=307)
    return FileResponse(f, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/{name}")
def static_file(name: str):
    f = FRONTEND / name
    if name in STATIC and f.exists():
        headers = {"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"} if name == "sw.js" else {}
        return FileResponse(f, media_type=STATIC[name], headers=headers)
    raise HTTPException(404, "Not found")
