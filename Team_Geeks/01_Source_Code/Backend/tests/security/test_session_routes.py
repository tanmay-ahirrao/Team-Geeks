"""Track 3 routes (logout, logout-all, change-password, profile edit) with the Track 13 rules."""
from account_helpers import portal_of
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.security.conftest_world import PW, H


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _user(c, name=None):
    u = name or "sess_" + uuid.uuid4().hex[:6]
    r = c.post("/api/auth/register", json={"username": u, "password": PW, "full_name": "Sess User"})
    assert r.status_code == 200, r.text
    return u, r.json()["access_token"]


def _login(c, u, pw=PW):
    return c.post("/api/auth/login", json={"username": u, "password": pw, "portal": portal_of(u)})


def test_anonymous_is_refused(client):
    for m, p in (("POST", "/api/auth/logout"), ("POST", "/api/auth/logout-all"), ("POST", "/api/auth/change-password"), ("PATCH", "/api/auth/me")):
        assert client.request(m, p, json={"current_password": "x", "new_password": "yyyyyyyy", "full_name": "x"}).status_code == 401


def test_logout_ends_only_that_session(client):
    u, t1 = _user(client)
    t2 = _login(client, u).json()["access_token"]
    assert client.post("/api/auth/logout", headers=H(t1)).status_code == 200
    assert client.get("/api/auth/me", headers=H(t1)).status_code == 401
    assert client.get("/api/auth/me", headers=H(t2)).status_code == 200


def test_logout_all_ends_every_session_of_that_user_only(client):
    u, t1 = _user(client); t2 = _login(client, u).json()["access_token"]
    other, o1 = _user(client)
    assert client.post("/api/auth/logout-all", headers=H(t1)).status_code == 200
    assert client.get("/api/auth/me", headers=H(t1)).status_code == 401 and client.get("/api/auth/me", headers=H(t2)).status_code == 401
    assert client.get("/api/auth/me", headers=H(o1)).status_code == 200
    assert _login(client, u).status_code == 200                           # signing in again still works


def test_change_password_rules(client, monkeypatch):
    u, t = _user(client)
    h = H(t)
    assert client.post("/api/auth/change-password", json={"current_password": "wrong-pass", "new_password": "Another-Pass-9"}, headers=h).status_code == 400
    assert client.post("/api/auth/change-password", json={"current_password": PW, "new_password": PW}, headers=h).status_code == 400
    assert client.post("/api/auth/change-password", json={"current_password": PW, "new_password": u}, headers=h).status_code in (400, 422)
    from app.core import demo
    monkeypatch.setattr(demo.settings, "DEMO_MODE", False)
    assert client.post("/api/auth/change-password", json={"current_password": PW, "new_password": demo.DEMO_PASSWORDS[2]}, headers=h).status_code == 422
    monkeypatch.undo()
    r = client.post("/api/auth/change-password", json={"current_password": PW, "new_password": "Another-Pass-9"}, headers=h)
    assert r.status_code == 200 and "Another-Pass-9" not in r.text and PW not in r.text
    assert client.get("/api/auth/me", headers=h).status_code == 401                         # old token ended
    assert client.get("/api/auth/me", headers=H(r.json()["access_token"])).status_code == 200
    assert _login(client, u, PW).status_code == 401 and _login(client, u, "Another-Pass-9").status_code == 200


def test_change_password_is_rate_limited_per_account(client):
    u, t = _user(client)
    codes = [client.post("/api/auth/change-password", json={"current_password": "nope-nope", "new_password": "Another-Pass-9"}, headers=H(t)).status_code for _ in range(7)]
    assert codes[:5] == [400] * 5 and 429 in codes[5:]


def test_audit_log_never_holds_passwords(client):
    u, t = _user(client)
    client.post("/api/auth/change-password", json={"current_password": PW, "new_password": "Audit-Probe-Pass-7"}, headers=H(t))
    adm = client.post("/api/auth/login", json={"username": "admin", "password": __import__("app.core.demo", fromlist=["x"]).DEMO_PASSWORDS[0], "portal": "admin"}).json()["access_token"]
    logs = client.get("/api/audit-logs?limit=300", headers=H(adm)).text
    assert "Audit-Probe-Pass-7" not in logs and PW not in logs


def test_profile_edit_ignores_extra_fields_and_is_citizen_only(client):
    u, t = _user(client)
    r = client.patch("/api/auth/me", json={"full_name": "New  Name", "role": "ADMIN", "is_active": False, "department_id": "D001"}, headers=H(t))
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers=H(t)).json()
    assert me["full_name"] == "New Name" and me["role"] == "CITIZEN" and me.get("department_id") in (None, "")
    off = H(_login(client, "officer", __import__("app.core.demo", fromlist=["x"]).DEMO_PASSWORDS[1]).json()["access_token"])
    assert client.patch("/api/auth/me", json={"full_name": "x"}, headers=off).status_code == 403
