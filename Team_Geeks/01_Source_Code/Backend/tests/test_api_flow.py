"""End-to-end API tests through the real HTTP stack (auth, roles, AI pipeline)."""
from account_helpers import portal_of, senior_id
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:   # runs lifespan: init_db + index warm-up
        yield c


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password, "portal": portal_of(username)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _register(client):
    name = f"cit_{uuid.uuid4().hex[:8]}"
    r = client.post("/api/auth/register", json={"username": name, "password": "Passw0rd!x", "full_name": "T"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, "admin", "Admin@12345")


@pytest.fixture(scope="module")
def officer(client):
    return _login(client, "officer", "Officer@12345")


def _file(client, h, draft):
    r = client.post("/api/intake/confirm", json={"draft": draft}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


ROUTINE = {"category_id": "C001", "description": "Minor potholes on Station Road Nanded",
           "taluka": "Nanded", "locality": "Station Road", "urgency": "MEDIUM", "is_ready_for_confirmation": True}
SENSITIVE = {"category_id": "C017", "description": "Boys tease the girls near the bus stand every evening in Degloor",
             "taluka": "Degloor", "locality": "Bus Stand Area", "urgency": "CRITICAL", "language": "English",
             "is_ready_for_confirmation": True}


# ---------- public / auth ----------
def test_health_and_master_data(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/ready").status_code == 200
    cats = client.get("/api/categories").json()
    assert len(cats) == 30
    assert any(c["category_id"] == "C017" and c["sensitive"] for c in cats)
    assert len(client.get("/api/departments").json()) == 20


def test_login_wrong_password_and_no_token(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": "nope", "portal": "admin"}).status_code == 401
    assert client.get("/api/grievances").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_register_always_creates_citizen(client):
    r = client.post("/api/auth/register", json={"username": f"x_{uuid.uuid4().hex[:6]}", "password": "Passw0rd!x", "role": "ADMIN"})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "CITIZEN"


# ---------- role boundaries ----------
def test_role_boundaries(client, admin, officer):
    cit = _register(client)
    # citizen cannot reach staff / admin endpoints
    for url in ("/api/grievances", "/api/incidents", "/api/sla/alerts", "/api/audit-logs", "/api/admin/users", "/api/admin/stats"):
        assert client.get(url, headers=cit).status_code == 403, url
    # officer cannot reach admin-only endpoints but can reach the queue
    assert client.get("/api/grievances", headers=officer).status_code == 200
    for url in ("/api/audit-logs", "/api/admin/users", "/api/admin/stats", "/api/analytics/bottlenecks"):
        assert client.get(url, headers=officer).status_code == 403, url
    assert client.post("/api/sla/scan", headers=officer).status_code == 403
    # admin can reach everything
    for url in ("/api/grievances", "/api/audit-logs", "/api/admin/users", "/api/admin/stats", "/api/analytics/bottlenecks"):
        assert client.get(url, headers=admin).status_code == 200, url
    # staff cannot use the citizen intake
    assert client.post("/api/intake/chat", json={"message": "hello there"}, headers=admin).status_code == 403


def test_citizen_only_sees_own_grievances(client, admin):
    a, b = _register(client), _register(client)
    ref = _file(client, a, ROUTINE)["reference_no"]
    assert client.get(f"/api/grievances/{ref}", headers=a).status_code == 200
    assert client.get(f"/api/grievances/{ref}", headers=b).status_code == 404
    assert [g["reference_no"] for g in client.get("/api/my/grievances", headers=b).json()["items"]] == []
    assert ref in [g["reference_no"] for g in client.get("/api/my/grievances", headers=a).json()["items"]]
    # citizen view hides AI/policy internals
    detail = client.get(f"/api/grievances/{ref}", headers=a).json()
    assert "policy_rule" not in detail["grievance"] and "confidence" not in detail["grievance"]
    # another citizen cannot dispute / confirm it
    assert client.post(f"/api/grievances/{ref}/dispute", json={"dispute_reason": "not mine"}, headers=b).status_code == 404


# ---------- AI pipeline (kept from original suite) ----------
def test_conversational_intake_and_auto_handle(client):
    h = _register(client)
    t1 = client.post("/api/intake/chat", json={"conversation_history": [], "message": "Streetlight broken pole lamp bulb dark"}, headers=h).json()
    assert t1["action_required"] == "FOLLOWUP"
    assert "location" in t1["draft"]["missing_details"]
    t2 = client.post("/api/intake/chat", json={
        "conversation_history": [{"role": "user", "content": "Streetlight broken pole lamp bulb dark"},
                                 {"role": "assistant", "content": t1["assistant_reply"]}],
        "message": "It is in Vazirabad locality in Nanded"}, headers=h).json()
    assert t2["action_required"] == "CONFIRMATION" and t2["draft"]["is_ready_for_confirmation"] is True
    res = _file(client, h, t2["draft"])
    assert res["decision"]["verdict"] == "AUTO_HANDLE"
    assert res["decision"]["rule_id"] == "RULE_06_AUTO_HANDLE_PERMITTED"
    assert res["status"] == "IN_PROGRESS"
    assert len(res["retrieval_evidence"]["similar_precedents"]) > 0
    assert len(res["actions_executed"]) >= 2


def test_sensitive_case_safety_lock_and_identity_mask(client, officer, admin):
    h = _register(client)
    res = _file(client, h, SENSITIVE)
    assert res["decision"]["verdict"] == "SENSITIVE_HOLD"
    assert res["decision"]["can_auto_resolve"] is False
    assert res["decision"]["identity_masked"] is True
    ref = res["reference_no"]
    # staff queue masks the complainant identity
    for staff in (admin,):
        items = client.get("/api/grievances?limit=200", headers=staff).json()["items"]
        row = next(i for i in items if i["reference_no"] == ref)
        assert row["citizen_id"] == "ANONYMOUS_PROTECTED"


def test_child_protection_safety_lock(client):
    h = _register(client)
    res = _file(client, h, {"category_id": "C018", "description": "A small child is working at a tea stall and is being beaten by the owner",
                            "taluka": "Naigaon", "locality": "Station Naka", "urgency": "CRITICAL", "language": "English",
                            "is_ready_for_confirmation": True})
    assert res["decision"]["verdict"] == "SENSITIVE_HOLD" and res["status"] == "SENSITIVE_HOLD"


# ---------- lifecycle ----------
def test_resolution_dispute_loop(client, admin):
    h = _register(client)
    ref = _file(client, h, ROUTINE)["reference_no"]
    # citizen cannot resolve their own case, nor dispute before resolution
    assert client.patch(f"/api/grievances/{ref}/status", json={"status": "RESOLVED"}, headers=h).status_code == 403
    assert client.post(f"/api/grievances/{ref}/dispute", json={"dispute_reason": "too early"}, headers=h).status_code == 409
    # staff resolve; actor is recorded from the login, not from the body
    r = client.patch(f"/api/grievances/{ref}/status", json={"status": "RESOLVED", "note": "Road patch completed."}, headers=admin)
    assert r.status_code == 200
    assert client.patch(f"/api/grievances/{ref}/status", json={"status": "HACKED"}, headers=admin).status_code == 422
    d = client.post(f"/api/grievances/{ref}/dispute", json={"dispute_reason": "Potholes were only filled with gravel and washed away"}, headers=h)
    assert d.json()["status"] == "DISPUTED_REOPENED"
    detail = client.get(f"/api/grievances/{ref}", headers=admin).json()
    assert detail["grievance"]["status"] == "DISPUTED_REOPENED" and detail["grievance"]["priority"] in ("L4", "L5")
    actors = [sh["actor"] for sh in detail["status_history"]]
    assert "CITIZEN_DISPUTE" in actors and "ADMIN:admin" in actors


def test_confirm_resolution_requires_resolved(client, admin):
    h = _register(client)
    ref = _file(client, h, ROUTINE)["reference_no"]
    assert client.post(f"/api/grievances/{ref}/confirm-resolution", headers=h).status_code == 409
    client.patch(f"/api/grievances/{ref}/status", json={"status": "RESOLVED", "note": "Resolved after inspection."}, headers=admin)
    assert client.post(f"/api/grievances/{ref}/confirm-resolution", headers=h).json()["status"] == "CITIZEN_SATISFIED"
    late = client.post(f"/api/grievances/{ref}/dispute", json={"dispute_reason": "Changed my mind about this"}, headers=h)
    assert late.status_code == 409                       # a confirmed case is closed
    # closed by citizen -> staff cannot silently reopen
    assert client.patch(f"/api/grievances/{ref}/status", json={"status": "IN_PROGRESS"}, headers=admin).status_code == 409


# ---------- admin ----------
def test_admin_can_create_officer_and_officer_is_department_scoped(client, admin):
    uname = f"off_{uuid.uuid4().hex[:6]}"
    r = client.post("/api/admin/users", json={"username": uname, "password": "Officer#1234", "role": "JUNIOR", "reports_to": senior_id(), "department_id": "D002", "full_name": "Water Officer"}, headers=admin)
    assert r.status_code == 200, r.text
    oh = _login(client, uname, "Officer#1234")
    items = client.get("/api/grievances?limit=200", headers=oh).json()["items"]
    assert all(i["department_id"] == "D002" for i in items)
    # disabling the account blocks the existing token immediately
    uid = r.json()["id"]
    assert client.patch(f"/api/admin/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.get("/api/grievances", headers=oh).status_code == 401


def test_admin_cannot_demote_self(client, admin):
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/admin/users/{me['id']}", json={"role": "CITIZEN"}, headers=admin).status_code == 409


def test_audit_logs_recorded(client, admin, officer):
    ref = _file(client, _register(client), ROUTINE)["reference_no"]
    r = client.patch(f"/api/grievances/{ref}/status", json={"status": "IN_PROGRESS"}, headers=admin)
    assert r.status_code == 200, r.text
    logs = client.get("/api/audit-logs?limit=300", headers=admin).json()
    actions = [l["tool_action"] for l in logs]
    assert "confirm_and_submit" in actions and "update_status" in actions


def test_rate_limit_returns_429(client):
    from app.core.ratelimit import limiter
    key = "unit-test-key"
    assert all(limiter.check(key, 3) == 0 for _ in range(3))
    assert limiter.check(key, 3) > 0
