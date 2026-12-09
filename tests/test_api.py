"""API tests. Run from the project folder:  python -m pytest -q
Uses a temporary SQLite database, or Postgres if DATABASE_URL is set."""
import io
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("SP_DATA_DIR", tempfile.mkdtemp())
os.environ["SP_ADMIN_MOBILE"] = "9000000001"
os.environ["SP_ADMIN_PASSWORD"] = "AdminPass123"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from security import limiter  # noqa: E402

H = {"X-SP-Request": "1"}


@pytest.fixture(scope="module", autouse=True)
def app_client():
    with TestClient(main.app) as c:
        yield c


def C():
    return TestClient(main.app)


def setup_function(_):
    limiter.reset()


def a_gp(c, idx=0):
    d = c.get("/api/pai/districts").json()["districts"][0]
    b = c.get("/api/pai/blocks", params={"district_id": d["id"]}).json()["blocks"][0]
    return c.get("/api/pai/gps", params={"block_id": b["id"]}).json()["gps"][idx]["id"]


def register(c, mobile, gp, name="Test Citizen", gender="female", pw="Secret123"):
    return c.post("/api/auth/register", json={"name": name, "mobile": mobile, "gender": gender, "ward": "3", "gp_id": gp, "password": pw}, headers=H)


def login(c, mobile, pw, portal="citizen"):
    return c.post("/api/auth/login", json={"mobile": mobile, "password": pw, "portal": portal}, headers=H)


def admin():
    c = C()
    assert login(c, "9000000001", "AdminPass123", "admin").status_code == 200
    return c


def official(gp, mobile):
    a = admin()
    r = a.post("/api/admin/officials", json={"name": "Village Officer", "mobile": mobile, "gp_id": gp, "designation": "Special Officer", "password": "Temp1234x"}, headers=H)
    assert r.status_code == 201, r.text
    o = C()
    assert login(o, mobile, "Temp1234x", "official").status_code == 200
    return o


def jpeg(seed=1, size=(1024, 768)):
    a = np.random.default_rng(seed).integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)
    b = io.BytesIO(); Image.fromarray(a).save(b, "JPEG"); return b.getvalue()


# ------------------------------------------------------------------ PAI directory
def test_pai_directory_is_real_and_complete():
    c = C()
    d = c.get("/api/pai/districts").json()
    assert len(d["districts"]) == 37 and "pai.gov.in" in d["meta"]["source"]
    total = sum(x["gps"] for x in d["districts"])
    assert total > 12000  # Tamil Nadu has about 12,500 village panchayats
    gp = a_gp(c)
    g = c.get(f"/api/pai/gp/{gp}").json()
    assert g["pai2"]["year"] == "2023-24" and len(g["pai2"]["themes"]) == 9
    assert g["pai2"]["themes"][7]["theme"] == "Good Governance"
    assert g["rank"]["state"]["of"] > 12000 and 1 <= g["rank"]["block"]["rank"] <= g["rank"]["block"]["of"]
    assert c.get("/api/pai/search", params={"q": "pal"}).json()["gps"]
    top = c.get("/api/pai/top", params={"theme": 7}).json()
    assert top["top"][0]["score"] >= top["top"][-1]["score"] and sum(top["grades"].values()) == top["count"]


# ------------------------------------------------------------------ two logins
def test_citizen_and_official_portals_are_separate():
    gp = a_gp(C())
    c = C()
    assert register(c, "9876500001", gp).status_code == 201
    assert c.get("/api/auth/me").json()["user"]["gp"]["id"] == gp
    c.post("/api/auth/logout", headers=H)
    assert login(C(), "9876500001", "Secret123", "official").status_code == 403  # citizen on officials' login
    assert login(C(), "9876500001", "Secret123", "citizen").status_code == 200
    assert login(C(), "9000000001", "AdminPass123", "citizen").status_code == 403  # admin on citizens' login
    assert login(C(), "9000000001", "AdminPass123", "official").status_code == 403  # admin has its own Administrator login
    assert register(C(), "9876500002", 99999999).status_code == 422  # unknown village


def test_password_hashing_lockout_csrf_and_forced_change():
    gp = a_gp(C())
    c = C(); register(c, "9876500003", gp)
    con = main.db.connect(); h = con.execute("SELECT pw_hash FROM users WHERE mobile='9876500003'").fetchone()["pw_hash"]; con.close()
    assert h.startswith("scrypt$") and "Secret123" not in h
    d = C()
    for _ in range(main.MAX_FAILED - 1):
        assert login(d, "9876500003", "Wrong1234").status_code == 401
    assert login(d, "9876500003", "Wrong1234").status_code == 423
    assert C().post("/api/auth/login", json={"mobile": "9000000001", "password": "x", "portal": "official"}).status_code == 403
    o = official(gp, "9876500004")
    assert o.get("/api/auth/me").json()["user"]["must_change_pw"] is True
    assert o.post("/api/auth/password", json={"current": "Temp1234x", "new": "NewPass789"}, headers=H).status_code == 200
    assert o.get("/api/auth/me").json()["user"]["must_change_pw"] is False


# ------------------------------------------------------------------ meetings, check-in, verification, photos, minutes
def test_meeting_checkin_flow_with_verification():
    gp = a_gp(C(), 1)
    o = official(gp, "9876500010")
    assert o.put(f"/api/gp/{gp}/info", json={"population": 2400, "wards": 6, "head_title": "Special Officer", "head_name": "R. Kumar"}, headers=H).json()["quorum"] == 100
    cit = C(); register(cit, "9876500011", gp)
    assert cit.post("/api/meetings", json={"occasion": "x", "venue": "y", "starts_at": time.time()}, headers=H).status_code == 403
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Special", "venue": "School", "ward": "2", "starts_at": time.time() - 60,
                                        "agenda_items": ["Drinking water supply"]}, headers=H).json()["id"]
    m = o.get(f"/api/meetings/{mid}").json()
    assert m["quorum"] == 100  # from population
    code = o.get(f"/api/meetings/{mid}/code").json()["code"]
    assert cit.get(f"/api/meetings/{mid}/code").status_code == 403
    # the big code panel: officials of this panchayat and the administrator get the live code, citizens and the public never
    lc = o.get("/api/live-codes").json()
    assert [x["code"] for x in lc["meetings"] if x["id"] == mid] == [code]
    assert cit.get("/api/live-codes").status_code == 403 and C().get("/api/live-codes").status_code == 401
    other_gp = official(a_gp(C(), 2), "9876500017").get("/api/live-codes").json()
    assert all(x["id"] != mid for x in other_gp["meetings"])
    pub = C()  # check-in works without an account
    assert pub.post("/api/checkin/start", json={"code": "000000" if code != "000000" else "111111"}, headers=H).status_code == 422
    st = pub.post("/api/checkin/start", json={"code": code}, headers=H).json()
    tok = st["token"]
    assert st["meeting_ward"] == "2" and st["wards"] == ["1", "2", "3", "4", "5", "6"] and st["voter_list"] is False
    body = {"token": tok, "name": "Meena Kumari", "voter_last4": "1234", "ward": "2", "gender": "female", "mobile": "9876543210", "phone_owner": "own"}
    r = pub.post("/api/checkin", json=body, headers=H)
    assert r.status_code == 201 and r.json()["masked_voter_id"] == "XXXXXX1234" and r.json()["ward"] == "2"
    assert pub.post("/api/checkin", json=body, headers=H).status_code == 409  # same person again
    assert pub.post("/api/checkin", json={**body, "name": "Ravi", "ward": "3"}, headers=H).status_code == 403  # ward meeting: other wards cannot check in
    assert pub.post("/api/checkin", json={**body, "name": "Raju", "voter_last4": "5678", "gender": "male", "phone_owner": "family"}, headers=H).status_code == 201
    assert pub.post("/api/checkin", json={**body, "voter_last4": "12345"}, headers=H).status_code == 422
    assert pub.post("/api/checkin", json={**body, "aadhaar_last4": "1234", "voter_last4": ""}, headers=H).status_code == 422  # Aadhaar no longer taken
    assert pub.post("/api/checkin", json={**body, "token": tok[:-1] + ("0" if tok[-1] != "0" else "1")}, headers=H).status_code == 422
    assert o.post(f"/api/meetings/{mid}/desk", json={"name": "Selvi", "voter_last4": "4321", "ward": "2", "gender": "female", "mobile": "9123456780"}, headers=H).status_code == 201
    m = o.get(f"/api/meetings/{mid}").json()
    assert m["checkins"] == 3 and m["women"] == 2 and m["assisted"] == 1
    # photo: automatic headcount
    r = o.post(f"/api/meetings/{mid}/photos", files={"file": ("a.jpg", jpeg(1), "image/jpeg")}, headers=H)
    assert r.status_code == 201, r.text
    assert isinstance(r.json()["person_count"], int) and "YOLO" in r.json()["model"]
    assert any("duplicate" in f for f in o.post(f"/api/meetings/{mid}/photos", files={"file": ("b.jpg", jpeg(1), "image/jpeg")}, headers=H).json()["flags"])
    assert o.post(f"/api/meetings/{mid}/photos", files={"file": ("x.jpg", b"nope", "image/jpeg")}, headers=H).status_code == 422
    # minutes: file or text
    assert o.post(f"/api/meetings/{mid}/mom", data={"text": ""}, headers=H).status_code == 422
    assert o.post(f"/api/meetings/{mid}/mom", files={"file": ("m.pdf", b"not a pdf", "application/pdf")}, headers=H).status_code == 422
    assert o.post(f"/api/meetings/{mid}/mom", files={"file": ("minutes.pdf", b"%PDF-1.4 minutes", "application/pdf")}, data={"text": "Meeting opened at 11."}, headers=H).status_code == 200
    f = cit.get(f"/api/meetings/{mid}/mom/file")
    assert f.status_code == 200 and f.content.startswith(b"%PDF") and "attachment" in f.headers["content-disposition"]
    assert cit.get(f"/api/meetings/{mid}").json()["mom_text"] == "Meeting opened at 11."
    # verification calls after the meeting ends
    con = main.db.connect(); con.execute("UPDATE meetings SET ends_at=? WHERE id=?", (time.time() - 10, mid)); con.close()
    calls = o.get("/api/calls", params={"meeting_id": mid}).json()["calls"]
    assert len(calls) == 3 and calls[0]["id_masked"].startswith("Voter ID XXXXXX") and calls[0]["ward"] == "2"
    for c_ in calls[:2]:
        assert o.patch(f"/api/checkins/{c_['id']}/verify", json={"status": "verified"}, headers=H).status_code == 200
    assert cit.get("/api/calls").status_code == 403
    integ = o.get(f"/api/meetings/{mid}").json()["integrity"]
    assert integ["score"] is not None and any("Verification calls" in r["text"] for r in integ["reasons"])
    # another panchayat's official cannot see this meeting
    other = official(a_gp(C(), 2), "9876500019")
    assert other.get(f"/api/meetings/{mid}").status_code == 404


def test_headcount_on_real_photo_if_available():
    import detector
    p = Path(__file__).resolve().parent / "data" / "bus.jpg"
    if not p.exists():
        pytest.skip("sample photo not available")
    n, boxes = detector.count_people(Image.open(p))
    assert n == 4 and len(boxes) == 4
    # two people close to the camera: the face finder must not add a third from the blurred crowd behind them
    r = detector.detect(Image.open(p.parent / "zidane.jpg"))
    assert r["count"] == 2 and len(r["faces"]) >= 2


def test_face_only_people_are_counted_and_blurred():
    """People hidden behind others in a packed crowd are found by their face; each one counts and is blurred."""
    import detector
    if not detector.FACE_PATH.exists():
        pytest.skip("face model not available")
    persons = np.array([[0, 0, 100, 300, 0.9]], np.float32)
    faces = np.array([[30, 10, 70, 60, 0.9], [200, 20, 240, 70, 0.9]], np.float32)
    free = detector._match(persons, faces)
    assert free.tolist() == [False, True]  # the first face is the person's own head, the second is someone else


# ------------------------------------------------------------------ resolutions are tamper-evident
def test_resolution_versions_and_hash_chain():
    gp = a_gp(C(), 3)
    o = official(gp, "9876500020")
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Res", "venue": "Hall", "starts_at": time.time() - 30, "quorum": 50}, headers=H).json()["id"]
    r = o.post("/api/resolutions", data={"meeting_id": mid, "subject": "Hand pump repair", "text": "Repair the hand pump near the temple.", "decision": "Passed",
                                          "votes_for": "40", "votes_against": "2", "impl_status": "Not started"},
               files={"file": ("r.pdf", b"%PDF-1.4 signed", "application/pdf")}, headers=H)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert o.patch(f"/api/resolutions/{rid}", json={"impl_status": "Work started", "reason": "Contractor started"}, headers=H).json()["version"] == 1
    assert o.patch(f"/api/resolutions/{rid}", json={"text": "Repair two hand pumps near the temple.", "reason": "Corrected count"}, headers=H).json()["version"] == 2
    assert o.patch(f"/api/resolutions/{rid}", json={"impl_status": "Completed", "reason": "x"}, headers=H).status_code == 422  # reason too short
    cit = C(); register(cit, "9876500021", gp)
    h = cit.get(f"/api/resolutions/{rid}/history").json()
    assert h["chain_valid"] is True and len(h["history"]) == 3
    con = main.db.connect(); con.execute("UPDATE resolution_versions SET snapshot=REPLACE(snapshot,'two','three') WHERE resolution_id=? AND version=2", (rid,)); con.close()
    assert cit.get(f"/api/resolutions/{rid}/history").json()["chain_valid"] is False  # tampering detected
    assert cit.get(f"/api/resolutions/{rid}/document").content.startswith(b"%PDF")


def test_budget_funds_documents():
    gp = a_gp(C(), 4)
    o = official(gp, "9876500030")
    assert o.post("/api/budget/lines", json={"year": "2026-27", "kind": "receipt", "head": "SFC devolution", "amount": 1250000}, headers=H).status_code == 201
    assert o.post("/api/budget/lines", json={"year": "2026-27", "kind": "expenditure", "head": "Street lights", "amount": 300000}, headers=H).status_code == 201
    assert o.post("/api/budget/lines", json={"year": "26-27", "kind": "receipt", "head": "x", "amount": 1}, headers=H).status_code == 422
    assert o.post("/api/budget/funds", json={"year": "2026-27", "scheme": "15th FC Tied", "opening": 100, "received": 500, "spent": 200}, headers=H).status_code == 200
    assert o.post("/api/documents", data={"category": "Budget", "title": "Budget 2026-27", "year": "2026-27"},
                  files={"file": ("b.pdf", b"%PDF-1.4 budget", "application/pdf")}, headers=H).status_code == 201
    assert o.post("/api/documents", data={"category": "Budget", "title": "Bad"}, files={"file": ("b.exe", b"MZ\x90", "application/pdf")}, headers=H).status_code == 422
    cit = C(); register(cit, "9876500031", gp)
    b = cit.get("/api/budget").json()
    assert b["totals"] == {"receipts": 1250000, "expenditure": 300000, "surplus": 950000}
    assert b["funds"][0]["balance"] == 400 and len(b["documents"]) == 1
    assert cit.post("/api/budget/lines", json={"year": "2026-27", "kind": "receipt", "head": "x", "amount": 1}, headers=H).status_code == 403


def test_voter_list_ties_checkin_to_ward():
    gp = a_gp(C(), 9)
    o = official(gp, "9876500090")
    o.put(f"/api/gp/{gp}/info", json={"population": 900, "wards": 3}, headers=H)
    csv_ = "Ward,Voter ID (EPIC),Name\n1,TNX1234567,Meena\n2,TNX7654321,Raju\n2,ABC0001111,Selvi\nbad row\n"
    r = o.post("/api/voter-roll", files={"file": ("roll.csv", csv_.encode(), "text/csv")}, headers=H)
    assert r.status_code == 201 and r.json() == {"added": 3, "skipped": 1}
    s_ = o.get("/api/voter-roll").json()
    assert s_["total"] == 3 and [w["ward"] for w in s_["wards"]] == ["1", "2"]
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Gram Sabha", "venue": "School", "starts_at": time.time() - 60}, headers=H).json()["id"]
    code = o.get(f"/api/meetings/{mid}/code").json()["code"]
    pub = C()
    st = pub.post("/api/checkin/start", json={"code": code}, headers=H).json()
    assert st["voter_list"] is True and st["meeting_ward"] == ""
    body = {"token": st["token"], "name": "Meena", "voter_last4": "4567", "ward": "1", "gender": "female", "mobile": "9876543299", "phone_owner": "own"}
    assert pub.post("/api/checkin", json=body, headers=H).status_code == 201  # on Ward 1's list
    r = pub.post("/api/checkin", json={**body, "name": "Raju", "voter_last4": "4321", "gender": "male"}, headers=H)  # Raju is in Ward 2
    assert r.status_code == 403 and "Ward 2" in r.json()["detail"]
    assert pub.post("/api/checkin", json={**body, "name": "X Y", "voter_last4": "9999"}, headers=H).status_code == 403  # not on any list
    assert pub.post("/api/checkin", json={**body, "name": "Raju", "voter_last4": "4321", "ward": "2", "gender": "male"}, headers=H).status_code == 201
    assert pub.post("/api/checkin", json={**body, "ward": "7"}, headers=H).status_code == 422  # not a ward of this panchayat
    assert o.delete("/api/voter-roll", params={"ward": "2"}, headers=H).json()["removed"] == 2


# ------------------------------------------------------------------ grievances: accept, reply, progress, funding, resolve, feedback
def test_grievance_full_lifecycle():
    gp = a_gp(C(), 5)
    o = official(gp, "9876500040")
    cit = C(); register(cit, "9876500041", gp)
    r = cit.post("/api/grievances", data={"category": "Drinking water", "subject": "No water in Ward 3", "details": "The street tap has been dry for four days.",
                                           "lat": "13.08", "lng": "80.27"}, files={"photo": ("p.jpg", jpeg(3, (200, 150)), "image/jpeg")}, headers=H)
    assert r.status_code == 201, r.text
    ref = r.json()["ref"]
    other = C(); register(other, "9876500042", gp)
    assert other.get(f"/api/grievances/{ref}").status_code == 404
    act = lambda **b: o.post(f"/api/grievances/{ref}/action", json=b, headers=H)  # noqa: E731
    assert act(action="accept", assigned_to="Water linesman", expected_date="2026-12-10", message="We will inspect tomorrow.").json()["status"] == "Accepted"
    assert act(action="progress", progress=40, message="Pipe leak found").json()["status"] == "In progress"
    assert act(action="funding", funding_amount=45000, funding_source="15th Finance Commission – Tied", funding_date="2026-12-02", message="Funds sanctioned").json()["status"] == "Funding sanctioned"
    assert act(action="note", message="Check stock of pipes").status_code == 200
    assert act(action="reject", message="").status_code == 422
    assert cit.post(f"/api/grievances/{ref}/messages", json={"body": "Thank you, please hurry."}, headers=H).status_code == 201
    assert cit.post(f"/api/grievances/{ref}/feedback", json={"rating": 4}, headers=H).status_code == 409  # not resolved yet
    assert act(action="resolve", message="New pipe laid; water restored.").json()["status"] == "Resolved"
    d = cit.get(f"/api/grievances/{ref}").json()
    g = d["grievance"]
    assert g["progress"] == 100 and g["funding_amount"] == 45000 and g["assigned_to"] == "Water linesman" and g["has_photo"]
    assert not any(m["internal"] for m in d["messages"])  # internal note hidden from citizen
    assert any(m["internal"] for m in o.get(f"/api/grievances/{ref}").json()["messages"])
    assert cit.get(f"/api/grievances/{ref}/photo").status_code == 200
    assert cit.post(f"/api/grievances/{ref}/feedback", json={"rating": 2, "comment": "Water stopped again", "reopen": True}, headers=H).json()["status"] == "Reopened"
    q = o.get("/api/grievances", params={"scope": "all"}).json()
    assert q["counts"].get("Reopened") == 1
    assert act(action="resolve", message="Valve replaced as well.").json()["status"] == "Resolved"
    r = cit.post(f"/api/grievances/{ref}/feedback", json={"rating": 5, "comment": "Good now"}, headers=H)
    assert r.status_code == 409 and "only once" in r.json()["detail"]  # feedback only once per grievance
    assert cit.get("/api/grievances", params={"scope": "all"}).status_code == 403
    # "Other" needs a description, which officials see
    assert cit.post("/api/grievances", data={"category": "Other", "subject": "Stray dogs", "details": "Many stray dogs near the school gate."}, headers=H).status_code == 422
    r = cit.post("/api/grievances", data={"category": "Other", "category_other": "Stray animals", "subject": "Stray dogs",
                                           "details": "Many stray dogs near the school gate."}, headers=H)
    assert r.status_code == 201
    g2 = o.get(f"/api/grievances/{r.json()['ref']}").json()["grievance"]
    assert g2["category_other"] == "Stray animals" and g2["stage"] == 0
    assert cit.get("/api/grievances").json()["grievances"][0]["stage"] in (0, 2)


# ------------------------------------------------------------------ health camps with family registration
def test_health_camps_family_registration():
    gp = a_gp(C(), 6)
    o = official(gp, "9876500050")
    cid = o.post("/api/camps", json={"title": "Eye screening", "camp_type": "Eye screening", "organiser": "Primary Health Centre", "venue": "School",
                                     "starts_at": time.time() + 86400, "capacity": 5}, headers=H).json()["id"]
    assert o.post("/api/camps", json={"title": "x camp", "camp_type": "Magic", "organiser": "x", "venue": "y", "starts_at": time.time(), "capacity": 1}, headers=H).status_code == 422
    cit = C(); register(cit, "9876500051", gp, name="Lakshmi")
    fam = [{"name": "Lakshmi", "age": 41, "gender": "female", "relation": "Self"}, {"name": "Murugan", "age": 45, "gender": "male", "relation": "Spouse"},
           {"name": "Kavya", "age": 12, "gender": "female", "relation": "Daughter"}]
    r = cit.post(f"/api/camps/{cid}/registrations", json={"people": fam}, headers=H)
    assert r.status_code == 201 and len(r.json()["registered"]) == 3
    assert cit.post(f"/api/camps/{cid}/registrations", json={"people": fam[:1]}, headers=H).status_code == 409  # duplicate person
    other = C(); register(other, "9876500052", gp)
    assert other.post(f"/api/camps/{cid}/registrations", json={"people": fam * 1}, headers=H).status_code == 409  # only 2 places left
    camps = cit.get("/api/camps").json()["camps"]
    c0 = next(c for c in camps if c["id"] == cid)
    assert c0["when"] == "upcoming" and c0["registered"] == 3 and len(c0["mine"]) == 3
    regs = o.get(f"/api/camps/{cid}/registrations").json()["registrations"]
    assert o.post(f"/api/camps/registrations/{regs[0]['id']}/attended", headers=H).json()["attended"] is True
    assert cit.delete(f"/api/camps/registrations/{c0['mine'][2]['id']}", headers=H).status_code == 200
    past = o.post("/api/camps", json={"title": "Old camp", "camp_type": "Dental", "organiser": "PHC", "venue": "Hall", "starts_at": time.time() - 3 * 86400, "duration_minutes": 60, "capacity": 9}, headers=H)
    assert past.status_code == 201
    assert next(c for c in cit.get("/api/camps").json()["camps"] if c["id"] == past.json()["id"])["when"] == "past"


# ------------------------------------------------------------------ women, works, suggestions, admin
def test_women_works_suggestions_admin():
    gp = a_gp(C(), 7)
    o = official(gp, "9876500060")
    cit = C(); register(cit, "9876500061", gp)
    assert o.post("/api/shgs", json={"name": "Annai SHG", "activity": "Tailoring", "members": 14, "bank_linked": True}, headers=H).status_code == 201
    w = cit.get("/api/women").json()
    assert w["shgs"][0]["name"] == "Annai SHG" and w["pai_women"] is not None and len(w["schemes"]) == 11 and w["helplines"][0]["number"] == "181"
    wid = o.post("/api/works", json={"name": "Bus shelter", "scheme": "15th FC", "sanctioned": 150000}, headers=H).json()["id"]
    assert o.patch(f"/api/works/{wid}", json={"progress": 100, "spent": 148000}, headers=H).status_code == 200
    assert cit.post(f"/api/works/{wid}/feedback", json={"rating": 4, "comment": "Good"}, headers=H).status_code == 201
    wk = cit.get("/api/works").json()["works"][0]
    assert wk["status"] == "Completed" and wk["avg_rating"] == 4.0
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Next", "venue": "Hall", "starts_at": time.time() + 9 * 86400, "quorum": 100}, headers=H).json()["id"]
    sid = cit.post(f"/api/meetings/{mid}/suggestions", json={"text": "Street light near bus stop"}, headers=H).json()["id"]
    assert o.patch(f"/api/suggestions/{sid}", json={"status": "Accepted"}, headers=H).status_code == 200
    assert "Street light near bus stop" in cit.get(f"/api/meetings/{mid}").json()["agenda_items"]
    a = admin()
    users = a.get("/api/admin/users", params={"role": "official"}).json()["users"]
    assert any(u["mobile"] == "9876500060" for u in users)
    uid = next(u["id"] for u in users if u["mobile"] == "9876500060")
    tmp = a.post(f"/api/admin/users/{uid}/reset-password", headers=H).json()["temporary_password"]
    assert login(C(), "9876500060", tmp, "official").status_code == 200
    assert a.patch(f"/api/admin/users/{uid}", json={"active": False}, headers=H).status_code == 200
    assert login(C(), "9876500060", tmp, "official").status_code == 403
    assert cit.get("/api/admin/users").status_code == 403
    assert any(x["action"] == "official_created" for x in a.get("/api/admin/audit").json()["audit"])


def test_frontend_and_headers():
    r = C().get("/")
    assert r.status_code == 200 and "MeiKural Sabha" in r.text
    import re as _re
    # Scripts are separate, cached files (the page itself is small); the page may run inline scripts only by hash.
    base = _re.search(r'<script src="(/i18n-base\.js\?v=[0-9a-f]{10})"', r.text).group(1)
    app_js = _re.search(r'<script src="(/app\.js\?v=[0-9a-f]{10})"', r.text).group(1)
    b = C().get(base)
    assert b.status_code == 200 and "LANG_FILES" in b.text and "immutable" in b.headers["cache-control"]
    a = C().get(app_js)
    assert a.status_code == 200 and "immutable" in a.headers["cache-control"] and len(r.text) < 150_000
    csp = r.headers["content-security-policy"]
    script_src = csp.split("script-src", 1)[1].split(";", 1)[0]
    assert "'unsafe-inline'" not in script_src and "object-src 'none'" in csp and "upgrade-insecure-requests" not in csp  # http here
    for m in _re.finditer(r"<script>(.*?)</script>", r.text, _re.S):
        import base64 as _b64, hashlib as _hl
        assert "'sha256-" + _b64.b64encode(_hl.sha256(m.group(1).encode()).digest()).decode() + "'" in script_src
    assert " on" + "click=" not in r.text and " on" + "load=" not in r.text
    ta = _re.search(r'"ta":"(/i18n-ta\.js\?v=[0-9a-f]{10})"', b.text).group(1)  # other languages load on demand
    f = C().get(ta)
    assert f.status_code == 200 and "I18N.ta" in f.text and "immutable" in f.headers["cache-control"]
    assert r.headers["x-frame-options"] == "DENY"
    for f in ["manifest.webmanifest", "sw.js", "icon.svg"]:
        assert C().get("/" + f).status_code == 200
    assert C().get("/api/health").json()["headcount_model"] is True


def test_admin_sees_everything_across_panchayats():
    gp = a_gp(C(), 10)
    o = official(gp, "9876500100")
    cit = C(); register(cit, "9876500101", gp)
    ref = cit.post("/api/grievances", data={"category": "Street lights", "subject": "Light broken", "details": "The street light near the temple is broken."},
                   headers=H).json()["ref"]
    r_ = o.post("/api/meetings", json={"kind": "gram", "occasion": "Gram Sabha", "venue": "School", "quorum": 50, "starts_at": time.time() - 60}, headers=H)
    assert r_.status_code == 201, r_.text
    mid = r_.json()["id"]
    #mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Gram Sabha", "venue": "School", "starts_at": time.time() - 60}, headers=H).json()["id"]
    code = o.get(f"/api/meetings/{mid}/code").json()["code"]
    st = C().post("/api/checkin/start", json={"code": code}, headers=H).json()
    assert C().post("/api/checkin", json={"token": st["token"], "name": "Kala", "voter_last4": "2468", "ward": "1", "gender": "female",
                                          "mobile": "9876500102", "phone_owner": "own"}, headers=H).status_code == 201
    a = admin()
    ov = a.get("/api/admin/overview").json()
    assert ov["totals"]["checkins"] >= 1 and any(g["ref"] == ref for g in ov["grievances"]) and any(m["id"] == mid for m in ov["meetings"])
    one = a.get("/api/admin/overview", params={"gp_id": gp}).json()
    assert one["scope"]["id"] == gp and one["totals"]["checkins"] == 1 and one["checkins"][0]["id_masked"] == "Voter ID XXXXXX2468"
    g = a.get("/api/grievances", params={"scope": "all"}).json()  # admin with no panchayat of their own still sees every grievance
    assert any(x["ref"] == ref and x["panchayat"] for x in g["grievances"])
    assert a.post(f"/api/grievances/{ref}/action", json={"action": "accept", "message": "Seen by the district."}, headers=H).status_code == 200
    assert cit.get(f"/api/grievances/{ref}").json()["grievance"]["stage"] == 1
    assert o.get("/api/admin/overview").status_code == 403


def test_official_figures_have_sources():
    gp = a_gp(C(), 11)
    d = C().get("/api/official", params={"gp_id": gp}).json()
    assert d["available"] and d["gram_sabha"]["per_year"] == 6 and len(d["gram_sabha"]["schedule"]) == 6
    assert d["gram_sabha"]["sabhasaar_state"]["gps"] == 12482 and d["gram_sabha"]["sabhasaar_district"]["gps"] > 0
    for key in ("note_src",):
        assert d["gram_sabha"][key] in d["sources"]
    assert all(e["src"] in d["sources"] for e in d["gram_sabha"]["events"])
    assert d["works"]["src"] in d["sources"] and d["finance"]["src"] in d["sources"]


def test_grievance_assigned_private_and_undo_window():
    gp = a_gp(C(), 14)
    c = C(); register(c, "9876500140", gp)
    form = {"category": "Drinking water", "subject": "No water for 3 days", "details": "The street tap has been dry since Monday.", "private": "1"}
    r = c.post("/api/grievances", data=form, headers=H)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["private"] is True and j["assigned_to"].startswith("Panchayat Secretary") and len(j["expected_date"]) == 10
    g = c.get("/api/grievances/" + j["ref"]).json()["grievance"]
    assert g["assigned_to"] == j["assigned_to"] and g["expected_date"] == j["expected_date"] and g["private"]
    # a second grievance is allowed and listed
    r2 = c.post("/api/grievances", data={**form, "subject": "Street light broken", "private": ""}, headers=H).json()
    assert len(c.get("/api/grievances").json()["grievances"]) == 2 and r2["private"] is False
    # delete within 5 minutes works; after that it is refused
    assert c.delete("/api/grievances/" + r2["ref"], headers=H).status_code == 200
    con = main.db.connect()
    try:
        con.execute("UPDATE grievances SET created_at=created_at-400 WHERE ref=?", (j["ref"],))
    finally:
        con.close()
    assert c.delete("/api/grievances/" + j["ref"], headers=H).status_code == 409
    assert len(c.get("/api/grievances").json()["grievances"]) == 1
    # someone else cannot delete it
    o = C(); register(o, "9876500141", gp)
    assert o.delete("/api/grievances/" + j["ref"], headers=H).status_code == 404


def test_edit_delete_women_notices_and_village_health():
    gp = a_gp(C(), 12)
    o = official(gp, "9876500160")
    cit = C(); register(cit, "9876500161", gp)
    # budget line edit and delete, fund and document delete
    assert o.post("/api/budget/lines", json={"year": "2026-27", "kind": "receipt", "head": "SFC", "amount": 1000}, headers=H).status_code == 201
    lid = cit.get("/api/budget").json()["lines"][0]["id"]
    assert o.patch(f"/api/budget/lines/{lid}", json={"amount": 2500, "head": "SFC grant"}, headers=H).status_code == 200
    assert cit.patch(f"/api/budget/lines/{lid}", json={"amount": 1}, headers=H).status_code == 403
    b = cit.get("/api/budget").json()
    assert b["lines"][0]["amount"] == 2500 and b["lines"][0]["head"] == "SFC grant"
    o.post("/api/budget/funds", json={"year": "2026-27", "scheme": "15th FC", "opening": 1, "received": 2, "spent": 0}, headers=H)
    fid = cit.get("/api/budget").json()["funds"][0]["id"]
    assert o.delete(f"/api/budget/funds/{fid}", headers=H).status_code == 200
    did = o.post("/api/documents", data={"category": "Budget", "title": "Budget doc"}, files={"file": ("b.pdf", b"%PDF-1.4 x", "application/pdf")}, headers=H).json()["id"]
    assert o.delete(f"/api/documents/{did}", headers=H).status_code == 200
    assert o.delete(f"/api/budget/lines/{lid}", headers=H).status_code == 200
    b = cit.get("/api/budget").json()
    assert not b["lines"] and not b["funds"] and not b["documents"]
    # works: full edit and delete
    wid = o.post("/api/works", json={"name": "Drain", "scheme": "MGNREGA", "sanctioned": 1000}, headers=H).json()["id"]
    assert o.patch(f"/api/works/{wid}", json={"name": "Storm drain", "sanctioned": 5000, "ward": "4"}, headers=H).status_code == 200
    wk = cit.get("/api/works").json()["works"][0]
    assert wk["name"] == "Storm drain" and wk["sanctioned"] == 5000 and wk["ward"] == "4"
    assert o.delete(f"/api/works/{wid}", headers=H).status_code == 200 and not cit.get("/api/works").json()["works"]
    # resolution delete needs a reason
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Res", "venue": "Hall", "starts_at": time.time() - 30, "quorum": 50}, headers=H).json()["id"]
    rid = o.post("/api/resolutions", data={"meeting_id": mid, "subject": "Wrong entry", "text": "Entered by mistake here.", "decision": "Passed"}, headers=H).json()["id"]
    assert o.delete(f"/api/resolutions/{rid}", headers=H).status_code == 422
    assert o.delete(f"/api/resolutions/{rid}", params={"reason": "Entered twice"}, headers=H).status_code == 200
    # women: activities, panchayat schemes, trend
    assert o.post("/api/women/activities", json={"title": "Tailoring training", "kind": "Skill", "held_on": "2026-11-20", "participants": 25}, headers=H).status_code == 201
    assert o.post("/api/women/schemes", json={"name": "Village sewing grant", "kind": "Panchayat", "url": "ftp://x"}, headers=H).status_code == 422
    assert o.post("/api/women/schemes", json={"name": "Village sewing grant", "kind": "Panchayat", "benefit": "Rs 5,000"}, headers=H).status_code == 201
    assert cit.post("/api/women/activities", json={"title": "Nope nope"}, headers=H).status_code == 403
    w = cit.get("/api/women").json()
    assert w["activities"][0]["participants"] == 25 and w["local_schemes"][0]["benefit"] == "Rs 5,000" and isinstance(w["trend"], list)
    assert o.delete(f"/api/women/activities/{w['activities'][0]['id']}", headers=H).status_code == 200
    # notices reach the citizen home page
    r = o.post("/api/announcements", json={"title": "Gram Sabha on Sunday", "body": "Please attend.", "meeting_id": mid, "email": True}, headers=H)
    assert r.status_code == 201, r.text
    assert cit.get("/api/home").json()["notices"][0]["title"] == "Gram Sabha on Sunday"
    assert cit.post("/api/announcements", json={"title": "Fake notice"}, headers=H).status_code == 403
    assert o.delete(f"/api/announcements/{r.json()['id']}", headers=H).status_code == 200
    assert not cit.get("/api/home").json()["notices"]
    # village health: counts only, report levels hidden below the minimum
    h = cit.get("/api/health/village").json()
    assert h["levels"] is None and h["min_people"] == 5 and "names" not in h


def test_schemes_notices_photo_check_and_admin_tools():
    import mailer
    os.environ["SP_MAIL_BACKEND"] = "memory"
    gp = a_gp(C(), 14)
    o = official(gp, "9876500180")
    cit = C(); register(cit, "9876500181", gp)
    a = admin()
    # schemes: seeded list, open to everyone, categories and details with a way to apply
    s = C().get("/api/schemes").json()
    assert len(s["schemes"]) >= 40 and not s["can_edit"]
    kisan = next(x for x in s["schemes"] if "(PM-KISAN)" in x["name"])
    d = C().get(f"/api/schemes/{kisan['id']}").json()
    assert d["benefits"] and d["apply_url"].startswith("https://")
    body = {"name": "Village goat grant", "category": s["schemes"][0]["category"], "summary": "Two goats for widowed women of the village.",
            "benefits": "Two goats", "apply_url": "http://insecure.example", "panchayat_only": True}
    assert o.post("/api/schemes", json=body, headers=H).status_code == 422  # https links only
    assert cit.post("/api/schemes", json={**body, "apply_url": ""}, headers=H).status_code == 403
    sid = o.post("/api/schemes", json={**body, "apply_url": ""}, headers=H).json()["id"]
    assert o.put(f"/api/schemes/{sid}", json={**body, "apply_url": "", "benefits": "Three goats"}, headers=H).status_code == 200
    assert cit.get(f"/api/schemes/{sid}").json()["benefits"] == "Three goats"
    assert sid not in [x["id"] for x in official(a_gp(C(), 15), "9876500182").get("/api/schemes").json()["schemes"]]  # other panchayat
    # a villager asks the panchayat for help; the official replies
    assert cit.post(f"/api/schemes/{sid}/apply", json={"note": "Please help me apply"}, headers=H).status_code == 201
    assert cit.post(f"/api/schemes/{sid}/apply", json={"note": "Again"}, headers=H).status_code == 409
    apps = o.get("/api/scheme-applications").json()["applications"]
    assert len(apps) == 1
    assert o.patch(f"/api/scheme-applications/{apps[0]['id']}", json={"status": "Approved", "reply": "Come to the office"}, headers=H).status_code == 200
    assert o.delete(f"/api/schemes/{sid}", headers=H).status_code == 200
    assert sid not in [x["id"] for x in cit.get("/api/schemes").json()["schemes"]]
    assert o.post(f"/api/schemes/{sid}/restore", headers=H).status_code == 200
    # notices: email to every registered email in the panchayat, and a banner for whoever opens the site
    uid = next(u["id"] for u in a.get("/api/admin/users", params={"q": "9876500181"}).json()["users"])
    assert a.patch(f"/api/admin/users/{uid}", json={"email": "villager@example.com", "name": "Meena K"}, headers=H).status_code == 200
    mailer.OUTBOX.clear()
    r = o.post("/api/announcements", json={"title": "Gram Sabha on 15 December", "body": "At the school.", "event_at": time.time() + 86400}, headers=H)
    assert r.status_code == 201 and r.json()["emailed"] >= 1, r.text
    assert any(m["to"] == "villager@example.com" and "Gram Sabha on 15 December" in m["subject"] for m in mailer.OUTBOX)
    act = cit.get("/api/notices/active").json()["notices"]
    assert act[0]["title"] == "Gram Sabha on 15 December" and act[0]["event_at"]
    # photos: an official checks the automatic count; the automatic number is kept
    mid = o.post("/api/meetings", json={"kind": "gram", "occasion": "Photo", "venue": "Hall", "starts_at": time.time() - 60, "quorum": 50}, headers=H).json()["id"]
    p = o.post(f"/api/meetings/{mid}/photos", files={"file": ("a.jpg", jpeg(7), "image/jpeg")}, data={"lat": "11.0", "lng": "78.0", "accuracy": "20"}, headers=H).json()
    assert p["loc_source"] == "device"
    assert o.patch(f"/api/photos/{p['id']}/count", json={"count": 42, "note": "x"}, headers=H).status_code == 422
    r = o.patch(f"/api/photos/{p['id']}/count", json={"count": 42, "note": "Counted by hand"}, headers=H).json()
    assert r["person_count"] == 42 and r["auto_count"] == p["person_count"]
    assert cit.patch(f"/api/photos/{p['id']}/count", json={"count": 1, "note": "nope nope"}, headers=H).status_code == 403
    assert cit.get(f"/api/photos/{p['id']}", params={"thumb": 1}).status_code == 200
    assert o.delete(f"/api/photos/{p['id']}", headers=H).status_code == 200
    # admin: CSV downloads and account delete (the main admin is protected)
    assert a.get("/api/admin/users.csv").text.lstrip("﻿").startswith("id,name")
    assert "photo_count_checked" in a.get("/api/admin/audit.csv").text
    me = a.get("/api/auth/me").json()["user"]["id"]
    assert a.delete(f"/api/admin/users/{me}", headers=H).status_code in (400, 403, 409)
    assert a.delete(f"/api/admin/users/{uid}", headers=H).status_code == 200
    assert login(C(), "9876500181", "Secret123").status_code == 401


def test_scheme_rules_status_and_audience():
    s = C().get("/api/schemes").json()
    assert len(s["schemes"]) >= 60 and "closed" in s["statuses"] and "farmer" in s["audience"]
    for x in s["schemes"]:
        assert x["benefit"] and x["status"] in s["statuses"] and isinstance(x["rules"], dict), x["name"]
    assert any(x["updated_on"] >= "2025-01" for x in s["schemes"])  # latest schemes are marked new
    kisan = next(x for x in s["schemes"] if "(PM-KISAN)" in x["name"])
    assert "farmer" in kisan["audience"].split()
    gp = a_gp(C(), 16)
    o = official(gp, "9876500190")
    body = {"name": "Goat grant", "category": s["categories"][0], "summary": "Goats for widows.", "benefits": "Two goats", "benefit": "Two goats free",
            "audience": "women poor bogus", "status": "open", "updated_on": "2026-11",
            "rules": {"gender": "female", "age_min": "18", "income_max": 120000, "bogus": 1}}
    sid = o.post("/api/schemes", json=body, headers=H).json()["id"]
    d = o.get(f"/api/schemes/{sid}").json()
    assert d["benefit"] == "Two goats free" and d["audience"] == "women poor"
    assert d["rules"] == {"gender": "female", "age_min": 18, "income_max": 120000}
    assert o.post("/api/schemes", json={**body, "status": "maybe"}, headers=H).status_code == 422
    assert o.post("/api/schemes", json={**body, "rules": {"age_min": -4}}, headers=H).status_code == 422


def test_reports_have_full_content():
    c = C()
    gp = a_gp(c, 3)
    r = c.get("/api/reports/pai.csv", params={"scope": "gp", "id": gp})
    assert r.status_code == 200 and "panchayat-report-" in r.headers["content-disposition"]
    body = r.content.decode("utf-8-sig")
    for section in ("PANCHAYAT PROFILE", "PANCHAYAT ADVANCEMENT INDEX", "Rank in state", "Good Governance", "RESOLUTIONS", "BUDGET",
                    "WORKS AND SOCIAL AUDIT", "GRIEVANCES", "HEALTH CAMPS", "SELF-HELP GROUPS"):
        assert section in body, section
    b = c.get("/api/pai/blocks", params={"district_id": c.get("/api/pai/districts").json()["districts"][0]["id"]}).json()["blocks"][0]
    rows = c.get("/api/reports/pai.csv", params={"scope": "block", "id": b["id"]}).content.decode("utf-8-sig").splitlines()
    head = rows[0].split(",")
    assert len(rows) > 5 and "rank_in_state" in head and "meetings_held" in head and "grievances_resolved" in head


def test_admin_deletes_any_grievance_and_citizen_is_told():
    gp = a_gp(C(), 6)
    o = official(gp, "9876500290")
    cit = C(); register(cit, "9876500291", gp)
    ref = cit.post("/api/grievances", data={"category": "Street lights", "subject": "Light off near school",
                                             "details": "The street light near the school is off."}, headers=H).json()["ref"]
    assert o.request("DELETE", f"/api/grievances/{ref}", json={"reason": "duplicate"}, headers=H).status_code == 404  # officials cannot
    a = admin()
    assert a.request("DELETE", f"/api/grievances/{ref}", json={"reason": ""}, headers=H).status_code == 422  # a reason is required
    assert a.request("DELETE", f"/api/grievances/{ref}", json={"reason": "Duplicate of an earlier grievance"}, headers=H).status_code == 200
    assert cit.get(f"/api/grievances/{ref}").status_code == 404
    notes = cit.get("/api/me/notes").json()["notes"]
    assert notes[0]["kind"] == "grievance_deleted" and notes[0]["ref"] == ref and "Duplicate" in notes[0]["body"] and not notes[0]["read_at"]
    assert cit.post(f"/api/me/notes/{notes[0]['id']}/read", headers=H).status_code == 200
    assert cit.get("/api/me/notes").json()["notes"][0]["read_at"]


def test_cross_site_writes_and_huge_bodies_are_refused():
    c = C()
    r = c.post("/api/auth/login", json={"mobile": "9000000001", "password": "x"}, headers={**H, "Origin": "https://evil.example"})
    assert r.status_code == 403
    r = c.post("/api/auth/login", json={"mobile": "9000000001", "password": "x"}, headers={**H, "Content-Length": str(50 * 1024 * 1024)})
    assert r.status_code == 413
    assert c.get("/api/ping").json()["ok"] is True


DEVA = {"hi": "अनुवाद", "ta": "மொழிபெயர்ப்பு"}


def test_translate_any_text_is_cached(monkeypatch):
    calls = []

    def fake(text, lang):
        calls.append(text)
        return " ".join(DEVA[lang] for _ in text.split())
    monkeypatch.setattr(main, "UT_ENGINES", [("google", fake)])
    monkeypatch.setattr(main, "_UT_DOWN", {})
    c = C()
    texts = ["Your grievance has been accepted.", "குடிநீர் வரவில்லை", "Your grievance has been accepted."]
    r = c.post("/api/translate", json={"texts": texts, "to": "hi"}, headers=H)
    assert r.status_code == 200 and r.json()["texts"][0] == "अनुवाद अनुवाद अनुवाद अनुवाद अनुवाद" and r.json()["texts"][2] == r.json()["texts"][0]
    assert len(calls) == 2  # each distinct text once
    r = c.post("/api/translate", json={"texts": texts[:1], "to": "hi"}, headers=H)
    assert r.json()["texts"][0].startswith("अनुवाद") and len(calls) == 2  # second time from the database
    assert c.post("/api/translate", json={"texts": ["x"], "to": "xx"}, headers=H).status_code == 422
    assert c.post("/api/translate", json={"texts": ["a" * 4000] * 4, "to": "ta"}, headers=H).status_code == 413


def test_failed_translation_is_not_kept_and_is_retried(monkeypatch):
    state = {"down": True}

    def first(text, lang):
        if state["down"]:
            raise RuntimeError("429")
        return " ".join(DEVA[lang] for _ in text.split())
    monkeypatch.setattr(main, "UT_ENGINES", [("google", first), ("echo", lambda text, lang: text), ("english", lambda text, lang: "Translated: " + text)])
    monkeypatch.setattr(main, "_UT_DOWN", {})
    c = C()
    t = "Good Service. The water supply was restored."
    assert c.post("/api/translate", json={"texts": [t], "to": "ta"}, headers=H).json()["texts"] == [t]  # shown as typed for now
    state["down"] = False
    main._UT_DOWN.clear()
    assert c.post("/api/translate", json={"texts": [t], "to": "ta"}, headers=H).json()["texts"] == [" ".join(["மொழிபெயர்ப்பு"] * 7)]  # not stuck in English


def test_old_english_for_english_translation_is_dropped(monkeypatch):
    import hashlib as _h
    t = "Amount has been received."
    monkeypatch.setattr(main, "UT_ENGINES", [("google", lambda text, lang: "தொகை பெறப்பட்டது.")])
    monkeypatch.setattr(main, "_UT_DOWN", {})
    c = C()
    con = main.db.connect()
    con.execute("INSERT OR IGNORE INTO text_tr(lang,src_hash,text) VALUES(?,?,?)", ("ta", _h.sha1(("auto:" + t).encode()).hexdigest(), t))
    con.close()
    assert c.post("/api/translate", json={"texts": [t], "to": "ta"}, headers=H).json()["texts"] == ["தொகை பெறப்பட்டது."]


def test_one_slow_long_text_does_not_hold_back_the_others(monkeypatch):
    import time as _t

    def slow(text, lang):
        if len(text) > 100:
            _t.sleep(1.5)
        return " ".join(DEVA[lang] for _ in text.split())
    monkeypatch.setattr(main, "UT_ENGINES", [("google", slow)])
    monkeypatch.setattr(main, "_UT_DOWN", {})
    c = C()
    texts = ["Residents of our street have been facing an irregular drinking water supply. " * 3] + [f"Update number {i} done." for i in range(8)]
    t0 = _t.time()
    out = c.post("/api/translate", json={"texts": texts, "to": "ta"}, headers=H).json()["texts"]
    assert all(x.startswith("மொழிபெயர்ப்பு") for x in out) and _t.time() - t0 < 3  # all at the same time, not one after another


def test_bell_gathers_alerts_and_marks_them_read():
    gp = a_gp(C(), 7)
    o = official(gp, "9876500292")
    cit = C(); register(cit, "9876500293", gp)
    ref = cit.post("/api/grievances", data={"category": "Drinking water", "subject": "No water in ward 2",
                                             "details": "The tap has been dry for three days."}, headers=H).json()["ref"]
    assert o.post("/api/announcements", json={"title": "Gram Sabha on Friday", "body": "At the school, 10 am."}, headers=H).status_code == 201
    mine = o.get("/api/me/alerts").json()
    assert any(x["kind"] == "grievance_new" and x["ref"] == ref for x in mine["alerts"])
    d = cit.get("/api/me/alerts").json()
    kinds = {x["kind"] for x in d["alerts"]}
    assert "notice" in kinds and d["unread"] >= 1
    key = next(x["key"] for x in d["alerts"] if x["kind"] == "notice")
    assert cit.post("/api/me/alerts/read", json={"keys": [key]}, headers=H).status_code == 200
    d2 = cit.get("/api/me/alerts").json()
    assert next(x for x in d2["alerts"] if x["key"] == key)["read"] and d2["unread"] == d["unread"] - 1
    assert cit.post("/api/me/alerts/read", json={"all": True}, headers=H).status_code == 200
    assert cit.get("/api/me/alerts").json()["unread"] == 0
    assert o.post(f"/api/grievances/{ref}/messages", json={"body": "A tanker will come tomorrow."}, headers=H).status_code == 201
    up = [x for x in cit.get("/api/me/alerts").json()["alerts"] if x["kind"] == "grievance_update"]
    assert up and up[0]["ref"] == ref and not up[0]["read"]
    assert C().get("/api/me/alerts").status_code == 401
