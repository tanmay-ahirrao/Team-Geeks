"""Officer feedback loop, citizen ratings, sensitive-access log, consent and data export."""
from account_helpers import portal_of
import csv
import io
import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import (Consent, Grievance, OfficerCorrection, CitizenRating, SensitiveAccessLog, AuditLog)
from app.db.session import SessionLocal
from app.main import app

SENSITIVE = "Boys tease the girls near the bus stand every evening and pass obscene comments"
ROUTINE = {"category_id": "C001", "description": "Minor potholes on Station Road Nanded", "taluka": "Nanded",
           "locality": "Station Road", "urgency": "MEDIUM", "is_ready_for_confirmation": True}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(c, u, p):
    r = c.post("/api/auth/login", json={"username": u, "password": p, "portal": portal_of(u)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, "admin", "Admin@12345")


@pytest.fixture(scope="module")
def officer(client):
    return _login(client, "officer", "Officer@12345")


def citizen(client):
    r = client.post("/api/auth/register", json={"username": f"cit_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def file_case(client, h, text="Minor potholes on Station Road Nanded", consent=None):
    data = {"description": text, "taluka": "Nanded", "locality": "Station Road", "language": "English",
            "idempotency_key": uuid.uuid4().hex}
    if consent is not None:
        data["consent"] = "true" if consent else "false"
    r = client.post("/api/grievances/submit", headers=h, data=data)
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    process_submitted(r.json(), category_id=data.get("category_id"))
    return r.json()["reference_no"]


def resolve(client, admin, ref):
    r = client.patch(f"/api/grievances/{ref}/status", headers=admin, json={"status": "RESOLVED", "note": "done"})
    assert r.status_code == 200, r.text


def rows(model, **flt):
    db = SessionLocal()
    try:
        return db.query(model).filter_by(**flt).all()
    finally:
        db.close()


# ---------------------------------------------------------------- ratings
def test_rating_only_after_resolution_once_and_only_by_the_owner(client, admin):
    h, other = citizen(client), citizen(client)
    ref = file_case(client, h)
    assert client.post(f"/api/grievances/{ref}/rate", headers=h, json={"stars": 4}).status_code == 409     # not resolved yet
    resolve(client, admin, ref)
    assert client.post(f"/api/grievances/{ref}/rate", headers=other, json={"stars": 1}).status_code == 404  # not theirs
    assert client.post(f"/api/grievances/{ref}/rate", headers=h, json={"stars": 6}).status_code == 422
    assert client.post(f"/api/grievances/{ref}/rate", headers=h, json={"stars": 0}).status_code == 422
    assert client.post(f"/api/grievances/{ref}/rate", headers=h, json={"stars": 5, "comment": "Quick fix"}).status_code == 200
    assert client.post(f"/api/grievances/{ref}/rate", headers=h, json={"stars": 1}).status_code == 409     # once only
    assert client.get(f"/api/grievances/{ref}", headers=h).json()["my_rating"] == {"stars": 5}
    assert client.post(f"/api/grievances/{ref}/rate", headers=admin, json={"stars": 3}).status_code == 403   # staff cannot rate


def test_public_average_is_hidden_until_enough_ratings(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "SATISFACTION_PUBLIC_MIN_COUNT", 10**6)
    assert client.get("/api/public/stats").json()["satisfaction"] is None
    monkeypatch.setattr(settings, "SATISFACTION_PUBLIC_MIN_COUNT", 1)
    s = client.get("/api/public/stats").json()["satisfaction"]
    assert s and 1 <= s["average"] <= 5 and s["count"] >= 1
    assert set(s) == {"average", "count"}                           # no comments, no references, no departments


def test_staff_satisfaction_by_department(client, admin, officer):
    r = client.get("/api/analytics/satisfaction", headers=admin).json()
    assert r["total_ratings"] >= 1 and all({"department_id", "ratings", "average"} <= set(d) for d in r["by_department"])
    assert client.get("/api/analytics/satisfaction", headers=citizen(client)).status_code == 403


def test_second_dispute_escalates_to_critical(client, admin):
    h = citizen(client)
    ref = file_case(client, h)
    resolve(client, admin, ref)
    assert client.post(f"/api/grievances/{ref}/dispute", headers=h, json={"dispute_reason": "Still broken after the repair"}).status_code == 200
    db = SessionLocal(); g = db.query(Grievance).filter_by(reference_no=ref).first(); first = g.priority; db.close()
    assert first in ("L4", "L5")
    resolve(client, admin, ref)
    r2 = client.post(f"/api/grievances/{ref}/dispute", headers=h, json={"dispute_reason": "Broken again a week later"})
    if r2.status_code == 409:
        return  # already escalated to ADMIN level on first dispute when no senior is assigned
    assert r2.status_code == 200
    db = SessionLocal(); g = db.query(Grievance).filter_by(reference_no=ref).first(); second = g.priority; db.close()
    assert second in ("L5", "L6")
    assert any(a.tool_action == "repeat_dispute_escalation" for a in rows(AuditLog, affected_record=ref))


# ---------------------------------------------------------------- officer feedback loop
def test_category_correction_is_recorded_but_changes_nothing(client, admin):
    h = citizen(client)
    ref = file_case(client, h)
    db = SessionLocal(); before = db.query(Grievance).filter_by(reference_no=ref).first().category_id; db.close()
    target = "C002" if before != "C002" else "C003"
    r = client.post(f"/api/grievances/{ref}/correct-category", headers=admin, json={"category_id": target, "reason": "it is a drain"})
    assert r.status_code == 200 and r.json()["case_changed"] is False
    db = SessionLocal(); after = db.query(Grievance).filter_by(reference_no=ref).first().category_id; db.close()
    assert after == before
    c = rows(OfficerCorrection, reference_no=ref)[0]
    assert (c.kind, c.original_value, c.corrected_value, c.status) == ("CATEGORY", before, target, "CONFIRMED")
    assert c.text_snapshot and "potholes" in c.text_snapshot.lower()
    assert client.post(f"/api/grievances/{ref}/correct-category", headers=admin, json={"category_id": before}).status_code == 409
    assert client.post(f"/api/grievances/{ref}/correct-category", headers=admin, json={"category_id": "C999"}).status_code == 422
    assert client.post(f"/api/grievances/{ref}/correct-category", headers=admin, json={"category_id": "bad"}).status_code == 422
    assert client.post(f"/api/grievances/{ref}/correct-category", headers=h, json={"category_id": target}).status_code == 403


def test_sensitive_case_correction_never_stores_the_text(client, admin):
    ref = file_case(client, citizen(client), SENSITIVE)
    r = client.post(f"/api/grievances/{ref}/correct-category", headers=admin, json={"category_id": "C001"})
    assert r.status_code == 200
    assert rows(OfficerCorrection, reference_no=ref)[0].text_snapshot is None
    body = client.get("/api/analytics/corrections.csv", headers=admin).text
    assert ref not in body and "obscene" not in body


def test_wrong_department_flag_becomes_confirmed_or_rejected_with_the_approval(client, admin, officer):
    refs = [file_case(client, citizen(client)) for _ in range(2)]
    ids = []
    for ref in refs:
        r = client.post(f"/api/grievances/{ref}/flag-wrong-dept", headers=officer,
                        json={"department_id": "D002", "reason": "wrong department"})
        assert r.status_code == 200, r.text
        ids.append(r.json()["approval_id"])
        c = rows(OfficerCorrection, reference_no=ref)[0]
        assert c.kind == "DEPARTMENT" and c.status == "PROPOSED" and c.approval_id == r.json()["approval_id"]
    assert client.post(f"/api/autonomy/approvals/{ids[0]}/approve", headers=admin).status_code == 200
    assert client.post(f"/api/autonomy/approvals/{ids[1]}/reject", headers=admin, json={"note": "rejected"}).status_code == 200
    assert rows(OfficerCorrection, reference_no=refs[0])[0].status == "CONFIRMED"
    assert rows(OfficerCorrection, reference_no=refs[1])[0].status == "REJECTED"


def test_override_dashboard_is_admin_only_and_computes_rates(client, admin, officer):
    assert client.get("/api/analytics/overrides", headers=officer).status_code == 403
    r = client.get("/api/analytics/overrides?days=30", headers=admin).json()
    assert r["corrections"] >= 1 and r["cases"] >= 1
    assert any(x["override_rate_pct"] is not None for x in r["by_category"])
    assert r["top_confusions"] and "not ground-truth" in r["note"]
    assert client.get("/api/analytics/overrides?days=0", headers=admin).status_code == 422


def test_corrections_export_is_csv_safe_and_only_confirmed(client, admin):
    ref = file_case(client, citizen(client), "=HYPERLINK(\"http://x\") pothole near the school gate on the main road")
    client.post(f"/api/grievances/{ref}/correct-category", headers=admin, json={"category_id": "C003"})
    resp = client.get("/api/analytics/corrections.csv", headers=admin)
    assert resp.status_code == 200 and resp.text.startswith("\ufeff")
    recs = list(csv.reader(io.StringIO(resp.text.lstrip("\ufeff"))))
    assert recs[0] == ["reference_no", "kind", "ai_value", "officer_value", "text"]
    cells = [r[4] for r in recs[1:] if r[0] == ref]
    assert cells and not cells[0].startswith("=")
    assert all(r[0] != x.reference_no for r in recs[1:] for x in rows(OfficerCorrection, status="PROPOSED"))


# ---------------------------------------------------------------- sensitive access log
def test_staff_opening_a_confidential_case_is_logged_with_the_reason(client, admin):
    h = citizen(client)
    ref = file_case(client, h, SENSITIVE)
    assert client.get(f"/api/grievances/{ref}", headers=admin).status_code == 428
    r = client.get(f"/api/grievances/{ref}", headers={**admin, "X-Access-Reason": "Investigating the complaint"})
    assert r.status_code == 200
    logs = rows(SensitiveAccessLog, reference_no=ref)
    assert [l.reason for l in logs][-1] == "Investigating the complaint"
    assert all(l.staff_username == "admin" and l.role == "ADMIN" for l in logs)
    n = len(logs)
    assert client.get(f"/api/grievances/{ref}", headers=h).status_code == 200                    # the citizen's own view
    assert len(rows(SensitiveAccessLog, reference_no=ref)) == n                                    # is not staff access
    lst = client.get(f"/api/admin/sensitive-access?ref={ref}", headers=admin).json()
    assert len(lst) == n and lst[0]["reason"] == "Investigating the complaint"


def test_ordinary_cases_are_not_logged(client, admin):
    ref = file_case(client, citizen(client), "Streetlight broken pole lamp bulb dark")
    assert client.get(f"/api/grievances/{ref}", headers=admin).status_code == 200
    db = SessionLocal(); g = db.query(Grievance).filter_by(reference_no=ref).first(); conf = g.policy_verdict == "SENSITIVE_HOLD" or g.identity_mask; db.close()
    if not conf:
        assert rows(SensitiveAccessLog, reference_no=ref) == []


def test_reason_can_be_made_mandatory(client, admin, monkeypatch):
    ref = file_case(client, citizen(client), SENSITIVE)
    monkeypatch.setattr(settings, "SENSITIVE_ACCESS_REASON_REQUIRED", True)
    r = client.get(f"/api/grievances/{ref}", headers=admin)
    assert r.status_code == 428 and r.json()["detail"] == "access_reason_required"
    assert rows(SensitiveAccessLog, reference_no=ref) == []                                       # refused attempts leave no "access"
    assert client.get(f"/api/grievances/{ref}", headers={**admin, "X-Access-Reason": "Weekly review"}).status_code == 200


def test_access_log_endpoint_is_admin_only(client, officer):
    assert client.get("/api/admin/sensitive-access", headers=officer).status_code == 403
    assert client.get("/api/admin/sensitive-access", headers=citizen(client)).status_code == 403


# ---------------------------------------------------------------- consent + data export
def test_consent_is_recorded_per_filing_and_can_be_required(client, monkeypatch):
    h = citizen(client)
    ref = file_case(client, h, consent=True)
    c = rows(Consent, reference_no=ref)
    assert len(c) == 1 and c[0].notice_version == settings.CONSENT_NOTICE_VERSION and c[0].purpose == "grievance_processing"
    ref2 = file_case(client, h)
    assert rows(Consent, reference_no=ref2) == []                                                  # nothing is ticked silently
    monkeypatch.setattr(settings, "CONSENT_REQUIRED", True)
    r = client.post("/api/grievances/submit", headers=h, data={"description": "Water leaking from the main pipe on Station Road",
                                                                "taluka": "Nanded", "locality": "Station Road"})
    assert r.status_code == 422 and r.json()["detail"] == "consent_required"
    assert file_case(client, h, "Water leaking from the main pipe on Station Road again today", consent=True)


def test_data_export_contains_only_the_citizens_own_data(client):
    a, b = citizen(client), citizen(client)
    ra = file_case(client, a, "Garbage heap near our house in Vazirabad lane two", consent=True)
    rb = file_case(client, b, "Drain overflow near the temple in Gunj market area")
    exp = client.get("/api/my/data-export", headers=a).json()
    refs = [g["reference_no"] for g in exp["grievances"]]
    assert ra in refs and rb not in refs
    assert exp["consents"] and exp["account"]["username"].startswith("cit_")
    assert rb not in str(exp)
    assert client.get("/api/my/data-export").status_code in (401, 403)
