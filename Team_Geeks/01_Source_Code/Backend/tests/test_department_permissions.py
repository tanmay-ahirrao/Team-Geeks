"""Officers must only see and act on their own departments' duplicate groups, SLA alerts and approvals.
Every foreign-ID request is checked for both the response and that the database did not change."""
from account_helpers import junior_without_department, portal_of, senior_id
import json
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.db.models import (ApprovalRequest, Grievance, GrievanceTask, Incident, IncidentMember, Notification, SLAAlert, User, WorkOrder)
from app.db.session import SessionLocal
from app.main import app

A, B, C = "D001", "D002", "D011"      # A and B own cases; C owns nothing here


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password, "portal": portal_of(username)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def who(client):
    admin = _login(client, "admin", "Admin@12345")
    out = {"admin": admin}
    for key, dept in (("a", A), ("b", B), ("c", C), ("nodept", None)):
        u = f"perm_{key}_{uuid.uuid4().hex[:6]}"
        if dept is None:
            junior_without_department(u, "Officer#1234")
        else:
            r = client.post("/api/admin/users", headers=admin, json={
                "username": u, "password": "Officer#1234", "role": "JUNIOR", "reports_to": senior_id(), "department_id": dept, "full_name": "O"})
            assert r.status_code == 200, r.text
        out[key] = _login(client, u, "Officer#1234")
    # A senior supervising A (D001) only, for approval-decision tests
    sen_u = f"perm_sen_{uuid.uuid4().hex[:6]}"
    r_sen = client.post("/api/admin/users", headers=admin, json={
        "username": sen_u, "password": "Officer#1234", "role": "SENIOR", "full_name": "Sen A"})
    assert r_sen.status_code == 200, r_sen.text
    sen_uid = r_sen.json()["id"]
    jr_a = f"perm_jra_{uuid.uuid4().hex[:6]}"
    r_jra = client.post("/api/admin/users", headers=admin, json={
        "username": jr_a, "password": "Officer#1234", "role": "JUNIOR", "reports_to": sen_uid, "department_id": A, "full_name": "Jr A"})
    assert r_jra.status_code == 200, r_jra.text
    out["sen_a"] = _login(client, sen_u, "Officer#1234")
    r = client.post("/api/auth/register", json={"username": f"perm_cit_{uuid.uuid4().hex[:6]}",
                                                "password": "Passw0rd!x", "full_name": "C"})
    out["citizen"] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return out


@pytest.fixture
def db(client):
    s = SessionLocal()
    yield s
    s.close()


def _case(db, dept, secondary=None):
    ref = f"GRV-PERM-{uuid.uuid4().hex[:8].upper()}"
    db.add(Grievance(reference_no=ref, citizen_id=f"citizen_{uuid.uuid4().hex[:6]}", raw_text="test case",
                     department_id=dept, secondary_department_id=secondary, category_id="C001",
                     taluka="Nanded", locality=f"Area {dept}", status="TRIAGED"))
    db.flush()
    for d in (dept, secondary):
        if d and not db.query(GrievanceTask).filter_by(reference_no=ref, department_id=d).first():
            db.add(GrievanceTask(reference_no=ref, category_id="C001", department_id=d, status="TRIAGED"))
    db.commit()
    return ref


def _group(db, *refs):
    inc = Incident(root_grievance_id=refs[0], category_id="C001", taluka="Nanded", locality="Root locality",
                   report_count=len(refs), status="SUGGESTED")
    db.add(inc)
    db.flush()
    members = [IncidentMember(incident_id=inc.id, grievance_id=r, similarity=0.9, status="SUGGESTED") for r in refs]
    db.add_all(members)
    db.commit()
    return inc.id, [m.id for m in members]


def _listed(client, headers, incident_id):
    r = client.get("/api/incidents?limit=200", headers=headers)
    assert r.status_code == 200, r.text
    return next((i for i in r.json() if i["incident_id"] == incident_id), None)


def _member(db, mid):
    db.expire_all()
    return db.get(IncidentMember, mid)


def _act(client, headers, mid, action):
    return client.post(f"/api/incidents/members/{mid}/{action}", headers=headers)


# ------------------------------------------------------------------ duplicate groups
def test_group_listing_is_limited_to_own_department(client, who, db):
    r1, r2 = _case(db, A), _case(db, A)
    iid, _ = _group(db, r1, r2)
    assert {m["grievance_id"] for m in _listed(client, who["a"], iid)["members"]} == {r1, r2}
    assert _listed(client, who["admin"], iid)
    for other in ("b", "c"):
        assert _listed(client, who[other], iid) is None
    assert client.get("/api/incidents", headers=who["nodept"]).status_code == 403


def test_secondary_department_can_see_and_confirm(client, who, db):
    r1, r2 = _case(db, A, secondary=B), _case(db, A, secondary=B)
    iid, mids = _group(db, r1, r2)
    assert _listed(client, who["b"], iid)
    assert _act(client, who["b"], mids[1], "confirm").status_code == 200


def test_mixed_group_hides_other_departments_cases(client, who, db):
    ra, rb = _case(db, A), _case(db, B)
    iid, mids = _group(db, rb, ra)                      # root belongs to B
    seen = _listed(client, who["a"], iid)
    assert rb not in json.dumps(seen) and seen["root_grievance_id"] is None
    assert seen["locality"] == f"Area {A}"
    assert [(m["grievance_id"], m["can_confirm"]) for m in seen["members"]] == [(ra, False)]


@pytest.mark.parametrize("action", ["confirm", "reject"])
@pytest.mark.parametrize("officer", ["c", "b", "nodept", "citizen"])
def test_foreign_member_id_is_refused_and_nothing_changes(client, who, db, officer, action):
    r1, r2 = _case(db, A), _case(db, A)
    iid, mids = _group(db, r1, r2)
    before = (db.query(WorkOrder).count(), db.query(Notification).count())
    res = _act(client, who[officer], mids[1], action)
    assert res.status_code == (403 if officer in ("citizen", "nodept") else 404), res.text
    m = _member(db, mids[1])
    assert (m.status, m.confirmed_by) == ("SUGGESTED", None)
    assert db.get(Incident, iid).status == "SUGGESTED"
    assert (db.query(WorkOrder).count(), db.query(Notification).count()) == before


def test_unknown_member_id_looks_the_same_as_a_foreign_one(client, who, db):
    _, mids = _group(db, _case(db, A), _case(db, A))
    foreign, unknown = _act(client, who["c"], mids[0], "confirm"), _act(client, who["c"], 999999, "confirm")
    assert (foreign.status_code, foreign.json()) == (unknown.status_code, unknown.json())


@pytest.mark.parametrize("root_first", [True, False])
def test_officer_cannot_confirm_a_group_spanning_departments(client, who, db, root_first):
    ra, rb = _case(db, A), _case(db, B)
    iid, mids = _group(db, *((ra, rb) if root_first else (rb, ra)))
    mine = mids[0 if root_first else 1]
    assert _act(client, who["a"], mine, "confirm").status_code == 403
    assert _member(db, mine).status == "SUGGESTED"
    assert _act(client, who["admin"], mine, "confirm").status_code == 200


def test_officer_can_reject_own_case_out_of_a_mixed_group(client, who, db):
    ra, rb = _case(db, A), _case(db, B)
    _, mids = _group(db, rb, ra)
    assert _act(client, who["a"], mids[1], "reject").status_code == 200
    assert _member(db, mids[1]).status == "REJECTED" and _member(db, mids[0]).status == "SUGGESTED"


def test_officer_still_works_on_own_group(client, who, db):
    _, mids = _group(db, _case(db, A), _case(db, A))
    assert _act(client, who["a"], mids[1], "confirm").status_code == 200
    assert _act(client, who["a"], mids[0], "reject").status_code == 200


# ------------------------------------------------------------------ SLA alerts and SLA actions
def _alert(db, ref, prob=0.9):
    a = SLAAlert(grievance_id=ref, breach_probability=prob, reason="test", status="ACTIVE",
                 due_date=datetime.now(timezone.utc))
    db.add(a)
    db.commit()
    return a.id


def _alert_refs(client, headers, query=""):
    r = client.get(f"/api/sla/alerts{query}", headers=headers)
    assert r.status_code == 200, r.text
    return {x["grievance_id"] for x in r.json()}


def test_sla_alerts_are_limited_to_own_department(client, who, db):
    ra, rb = _case(db, A), _case(db, B)
    _alert(db, ra)
    _alert(db, rb)
    a, b = _alert_refs(client, who["a"], "?limit=300"), _alert_refs(client, who["b"], "?limit=300")
    assert ra in a and rb not in a and rb in b and ra not in b
    assert {ra, rb} <= _alert_refs(client, who["admin"], "?limit=300")
    assert not {ra, rb} & _alert_refs(client, who["c"])
    assert client.get("/api/sla/alerts", headers=who["nodept"]).status_code == 403
    assert client.get("/api/sla/alerts", headers=who["citizen"]).status_code == 403


def test_sla_alert_limit_applies_after_department_filter(client, who, db):
    mine = _case(db, C)
    _alert(db, mine, prob=0.01)
    for _ in range(3):
        _alert(db, _case(db, A), prob=0.99)
    assert mine in _alert_refs(client, who["c"], "?limit=1")


def test_sla_scan_and_autonomy_run_are_admin_only(client, who):
    for path in ("/api/sla/scan", "/api/autonomy/run-now"):
        for officer in ("a", "citizen"):
            assert client.post(path, headers=who[officer]).status_code == 403


@pytest.mark.parametrize("path,body", [("request-sla-extension", {"extra_days": 3, "reason": "crew unavailable"}),
                                       ("flag-wrong-dept", {"department_id": C, "reason": "wrong department"})])
def test_case_actions_that_create_approvals_refuse_foreign_reference(client, who, db, path, body):
    ref = _case(db, A)
    for officer in ("b", "c"):
        r = client.post(f"/api/grievances/{ref}/{path}", headers=who[officer], json=body)
        assert r.status_code == 404, r.text
    assert db.query(ApprovalRequest).filter_by(grievance_id=ref).count() == 0


# ------------------------------------------------------------------ approvals
def _approval(db, ref, action="extend_sla", payload=None):
    r = ApprovalRequest(grievance_id=ref, action_type=action, payload_json=json.dumps(payload or {"extra_days": 3}),
                        reason="test", status="PENDING_APPROVAL", requested_by="test")
    db.add(r)
    db.commit()
    return r.id


def _approval_ids(client, headers, query="?limit=200"):
    r = client.get(f"/api/autonomy/approvals{query}", headers=headers)
    assert r.status_code == 200, r.text
    return {x["id"] for x in r.json()}


def test_approval_listing_is_limited_to_own_department(client, who, db):
    a, b = _approval(db, _case(db, A)), _approval(db, _case(db, B))
    seen_a = _approval_ids(client, who["a"])
    assert a in seen_a and b not in seen_a
    assert {a, b} <= _approval_ids(client, who["admin"])
    assert not {a, b} & _approval_ids(client, who["c"])
    assert client.get("/api/autonomy/approvals", headers=who["nodept"]).status_code == 403
    assert client.get("/api/autonomy/approvals", headers=who["citizen"]).status_code == 403


@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("officer", ["b", "c", "nodept", "citizen"])
def test_foreign_approval_id_is_refused_and_nothing_changes(client, who, db, officer, action):
    ref = _case(db, A)
    rid = _approval(db, ref, "reroute_department", {"target_department_id": C})
    res = client.post(f"/api/autonomy/approvals/{rid}/{action}", headers=who[officer])
    assert res.status_code == 403, res.text
    db.expire_all()
    assert db.get(ApprovalRequest, rid).status == "PENDING_APPROVAL"
    assert db.query(Grievance).filter_by(reference_no=ref).one().department_id == A


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_officer_still_decides_own_approvals(client, who, db, action):
    rid = _approval(db, _case(db, A))
    assert client.post(f"/api/autonomy/approvals/{rid}/{action}", headers=who["a"]).status_code == 403
    body = {"note": "rejected"} if action == "reject" else None
    assert client.post(f"/api/autonomy/approvals/{rid}/{action}", headers=who["sen_a"], json=body).status_code == 200


@pytest.mark.parametrize("tool,key", [("inc_propose_merge", "merge_with"), ("inc_send_group_update", "incident_id")])
def test_group_wide_approval_needs_every_case_in_department(client, who, db, tool, key):
    own, _ = _group(db, _case(db, A), _case(db, A))
    mixed, _ = _group(db, _case(db, A), _case(db, B))
    anchor = _case(db, A)
    payload = {"incident_id": str(own), **({key: str(mixed)})}
    rid = _approval(db, anchor, f"agent:{tool}", payload)
    assert rid not in _approval_ids(client, who["a"])
    for action in ("approve", "reject"):
        assert client.post(f"/api/autonomy/approvals/{rid}/{action}", headers=who["sen_a"]).status_code == 404
    assert rid in _approval_ids(client, who["admin"])
    ok = _approval(db, anchor, f"agent:{tool}", {"incident_id": str(own)})
    assert ok in _approval_ids(client, who["a"])


@pytest.mark.parametrize("bad", ["abc", "999999", None])
def test_group_approval_with_unreadable_group_is_admin_only(client, who, db, bad):
    rid = _approval(db, _case(db, A), "agent:inc_send_group_update", {"incident_id": bad})
    assert rid not in _approval_ids(client, who["a"])
    assert client.post(f"/api/autonomy/approvals/{rid}/approve", headers=who["sen_a"]).status_code == 404
