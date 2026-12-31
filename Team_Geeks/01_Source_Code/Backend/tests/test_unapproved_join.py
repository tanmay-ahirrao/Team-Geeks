"""T0B: a citizen's "join" is only a suggestion until an officer confirms it. No e5 model needed."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.db.models import Grievance, Incident, IncidentMember, WorkOrder
from app.db.session import SessionLocal
from app.main import app
from scripts.report_unapproved_tokens import find_unapproved_tokens
from tests.sync_helper import process_submitted


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _auth(client, path, body):
    r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _user(client):
    return _auth(client, "/api/auth/register",
                 {"username": f"t0b_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})


def _admin(client):
    return _auth(client, "/api/auth/login", {"username": "admin", "password": "Admin@12345", "portal": "admin"})


def _file(client, h, text, place, join_handle=None):
    data = {"description": text, **place}
    if join_handle:
        data["join_handle"] = join_handle
    r = client.post("/api/grievances/submit", headers=h, data=data)
    assert r.status_code == 200, r.text
    ev = process_submitted(r.json(), join_handle=join_handle)
    return r.json()["reference_no"], ev


def _case(ref):
    with SessionLocal() as db:
        g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
        return {"token": g.incident_token, "priority": g.priority, "due": g.due_date, "review": g.review_reason or ""}


def _group(ref):
    """(member id, incident id, report_count, incident status) of a joiner."""
    with SessionLocal() as db:
        m = db.query(IncidentMember).filter(IncidentMember.grievance_id == ref).one()
        i = db.get(Incident, m.incident_id)
        return m.id, i.id, i.report_count, i.status


def _linked(root, incident_id):
    with SessionLocal() as db:
        for wo in db.query(WorkOrder).filter(WorkOrder.grievance_id == root).all():
            payload = json.loads(wo.payload)
            if payload.get("incident_id") == incident_id:
                return payload["linked_grievances"]
    return None


def _act(client, adm, member_id, action):
    r = client.post(f"/api/incidents/members/{member_id}/{action}", headers=adm)
    assert r.status_code == 200, r.text


def _pair(client, locality):
    """A complaint, then a second citizen who chooses to join it. Returns refs and the state before joining."""
    text = f"Deep pothole on the main road at {locality}, vehicles are falling into it"
    place = {"taluka": "Mudkhed", "locality": locality}
    a, b = _user(client), _user(client)
    root, _ = _file(client, a, text, place)
    before = _case(root)
    items = client.post("/api/grievances/similar", headers=b, json={"description": text, **place}).json()["items"]
    assert items
    joiner, ev = _file(client, b, text, place, join_handle=items[0]["handle"])
    return root, joiner, before, ev, (text, place)


def test_join_is_only_a_suggestion(client):
    root, joiner, before, ev, (text, place) = _pair(client, "Barad Naka")
    r, j = _case(root), _case(joiner)
    assert j["token"] != r["token"] and r["token"] == before["token"]
    assert (r["priority"], r["due"]) == (before["priority"], before["due"])
    group = ev["duplicate_grouping"]
    assert group["joined"] is True and group["status"] == "SUGGESTED" and group["report_count"] == 1
    assert group["incident_token"] == r["token"]
    assert "linked for officer" not in group["note"]
    other = _user(client)
    items = client.post("/api/grievances/similar", headers=other, json={"description": text, **place}).json()["items"]
    assert items and all(i["report_count"] == 1 for i in items)


def test_approve_then_undo(client):
    root, joiner, before, _, _ = _pair(client, "Umri Road")
    own_token, joiner_before = _case(joiner)["token"], _case(joiner)
    member_id, inc_id, _, _ = _group(joiner)
    adm = _admin(client)

    _act(client, adm, member_id, "confirm")
    r, j = _case(root), _case(joiner)
    assert j["token"] == r["token"] != own_token
    assert (r["due"], j["due"]) == (before["due"], joiner_before["due"])      # joining never moves a deadline
    assert _group(joiner)[2:] == (2, "CONFIRMED")
    assert joiner in _linked(root, inc_id)

    _act(client, adm, member_id, "reject")
    r2, j2 = _case(root), _case(joiner)
    assert j2["token"] == own_token and r2["token"] == before["token"]
    assert (r2["priority"], j2["priority"]) == (r["priority"], j["priority"])  # never lowered automatically
    assert (r2["due"], j2["due"]) == (r["due"], j["due"])
    assert "DUP_CHECK" in r2["review"] and "DUP_CHECK" in j2["review"]
    assert _group(joiner)[2:] == (1, "SUGGESTED")
    assert _linked(root, inc_id) == [root]


def test_reject_before_approval_changes_nothing_else(client):
    root, joiner, before, _, _ = _pair(client, "Ambedkar Chowk")
    j_before = _case(joiner)
    member_id = _group(joiner)[0]
    _act(client, _admin(client), member_id, "reject")
    r, j = _case(root), _case(joiner)
    assert (r["token"], r["priority"], r["due"]) == (before["token"], before["priority"], before["due"])
    assert (j["token"], j["priority"], j["due"]) == (j_before["token"], j_before["priority"], j_before["due"])
    assert "DUP_CHECK" not in r["review"] + j["review"]
    assert _group(joiner)[2] == 1


def test_report_lists_unapproved_sharing_and_changes_nothing(client):
    root, joiner, _, _, _ = _pair(client, "Shivaji Putala")
    with SessionLocal() as db:                       # the state the old filing code left behind
        g = db.query(Grievance).filter(Grievance.reference_no == joiner).one()
        g.incident_token = _case(root)["token"]
        db.commit()
    with SessionLocal() as db:
        rows, _ = find_unapproved_tokens(db)
        assert not db.dirty and not db.new and not db.deleted
    mine = [x for x in rows if x["reference_no"] == joiner]
    assert mine and mine[0]["owner"] == root and mine[0]["member_status"] == "SUGGESTED"
    assert _case(joiner)["token"] == _case(root)["token"]
    _act(client, _admin(client), _group(joiner)[0], "confirm")
    with SessionLocal() as db:
        assert joiner not in [x["reference_no"] for x in find_unapproved_tokens(db)[0]]


def test_flagging_an_approved_member_sensitive_removes_it_from_the_work_order(client):
    root, joiner, _, _, _ = _pair(client, "Kelgaon Phata")
    member_id, inc_id, _, _ = _group(joiner)
    adm = _admin(client)
    _act(client, adm, member_id, "confirm")
    r = client.post(f"/api/grievances/{joiner}/correct-category", headers=adm, json={"category_id": _sensitive_category()})
    assert r.status_code == 200, r.text
    assert _linked(root, inc_id) == [root] and _group(joiner)[2] == 1
    assert _case(joiner)["token"] != _case(root)["token"]


def _sensitive_category():
    from app.db.models import Category
    with SessionLocal() as db:
        return db.query(Category).filter(Category.sensitive == True).first().category_id   # noqa: E712
