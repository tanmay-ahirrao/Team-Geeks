"""v27.4 Track 3: account and settings. Old sessions must stop working after a password change, a log out everywhere,
an admin reset or a deactivation, and a single device log out must end only that device."""
from account_helpers import portal_of, senior_id
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import AuditLog, RevokedSession
from app.db.session import SessionLocal
from app.main import app

ADMIN = {"username": "admin", "password": "Admin@12345"}
GOOD = "Correct-Horse-9"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


def make_citizen(c, pw=GOOD, name="Asha Patil"):
    u = "t3_" + uuid.uuid4().hex[:10]
    r = c.post("/api/auth/register", json={"username": u, "password": pw, "full_name": name})
    assert r.status_code == 200, r.text
    return u, r.json()["access_token"]


def login(c, u, pw):
    r = c.post("/api/auth/login", json={"username": u, "password": pw, "portal": portal_of(u)})
    return r


def admin_token(c):
    return login(c, ADMIN["username"], ADMIN["password"]).json()["access_token"]


def me(c, tok):
    return c.get("/api/auth/me", headers=H(tok))


# ------------------------------------------------------------------ change password
def test_change_password_ends_other_sessions_and_keeps_this_one(client):
    u, a = make_citizen(client)
    b = login(client, u, GOOD).json()["access_token"]
    r = client.post("/api/auth/change-password", headers=H(a),
                    json={"current_password": GOOD, "new_password": "Another-Pass-77"})
    assert r.status_code == 200 and r.json()["other_sessions_ended"] is True
    new = r.json()["access_token"]
    assert me(client, a).status_code == 401 and me(client, b).status_code == 401   # both old sessions are dead
    assert me(client, new).status_code == 200                                      # the device that changed it stays in
    assert login(client, u, GOOD).status_code == 401
    assert login(client, u, "Another-Pass-77").status_code == 200


def test_wrong_current_password_is_400_and_does_not_log_out(client):
    u, a = make_citizen(client)
    r = client.post("/api/auth/change-password", headers=H(a), json={"current_password": "nope-nope-1", "new_password": "Another-Pass-77"})
    assert r.status_code == 400 and r.json()["detail"] == "wrong_current_password"
    assert me(client, a).status_code == 200 and login(client, u, GOOD).status_code == 200


def test_new_password_rules(client, monkeypatch):
    u, a = make_citizen(client)
    post = lambda cur, new: client.post("/api/auth/change-password", headers=H(a), json={"current_password": cur, "new_password": new})
    assert post(GOOD, GOOD).json()["detail"] == "password_unchanged"
    assert post(GOOD, "short").status_code == 422                                   # under 8 characters
    assert post(GOOD, u).status_code in (422,)                                      # the username (also under length rules)
    monkeypatch.setattr("app.api.account.demo_mode", lambda: False)
    r = post(GOOD, "Citizen@12345")
    assert r.status_code == 422 and r.json()["detail"] == "publicly_known_password"
    assert me(client, a).status_code == 200                                         # refusals change nothing


def test_password_equal_to_long_username_is_refused(client):
    u, a = make_citizen(client)
    r = client.post("/api/auth/change-password", headers=H(a), json={"current_password": GOOD, "new_password": u})
    assert r.status_code == 422 and r.json()["detail"] == "password_is_username"


def test_guessing_the_current_password_is_throttled(client):
    u, a = make_citizen(client)
    codes = [client.post("/api/auth/change-password", headers=H(a),
                         json={"current_password": f"guess-{i}-guess", "new_password": "Another-Pass-77"}).status_code for i in range(7)]
    assert codes[:5] == [400] * 5 and codes[5:] == [429, 429]
    assert "Retry-After" in client.post("/api/auth/change-password", headers=H(a),
                                        json={"current_password": GOOD, "new_password": "Another-Pass-77"}).headers


def test_change_password_needs_a_session(client):
    assert client.post("/api/auth/change-password", json={"current_password": "x", "new_password": "yyyyyyyy"}).status_code == 401


def test_staff_can_change_their_own_password_too(client):
    at = admin_token(client)
    uname = "t3_off_" + uuid.uuid4().hex[:6]
    dept = client.get("/api/departments").json()
    dept = (dept.get("items") if isinstance(dept, dict) else dept)[0]
    did = dept.get("department_id") or dept.get("id")
    r = client.post("/api/admin/users", headers=H(at), json={"username": uname, "password": "Officer-Pass-1", "role": "JUNIOR", "reports_to": senior_id(), "department_id": did})
    assert r.status_code == 200, r.text
    tok = login(client, uname, "Officer-Pass-1").json()["access_token"]
    r = client.post("/api/auth/change-password", headers=H(tok), json={"current_password": "Officer-Pass-1", "new_password": "Officer-Pass-2"})
    assert r.status_code == 200 and me(client, tok).status_code == 401 and me(client, r.json()["access_token"]).status_code == 200


# ------------------------------------------------------------------ log out
def test_logout_here_ends_only_this_session(client):
    u, a = make_citizen(client)
    b = login(client, u, GOOD).json()["access_token"]
    assert client.post("/api/auth/logout", headers=H(a)).json() == {"revoked": True}
    assert me(client, a).status_code == 401           # the token that was logged out cannot be used again
    assert me(client, b).status_code == 200           # the other device is untouched
    assert client.post("/api/auth/logout", headers=H(a)).status_code == 401   # nothing left to log out


def test_logout_is_idempotent_for_the_same_token_row(client):
    u, a = make_citizen(client)
    jti = jwt.decode(a, settings.SECRET_KEY, algorithms=["HS256"])["jti"]
    assert client.post("/api/auth/logout", headers=H(a)).status_code == 200
    with SessionLocal() as db:
        assert db.query(RevokedSession).filter_by(jti=jti).count() == 1


def test_expired_revocation_rows_are_cleaned_up(client):
    u, a = make_citizen(client)
    with SessionLocal() as db:
        db.add(RevokedSession(jti="old" + uuid.uuid4().hex[:20], user_id=1, expires_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)))
        db.commit()
    client.post("/api/auth/logout", headers=H(a))
    with SessionLocal() as db:
        assert db.query(RevokedSession).filter(RevokedSession.jti.like("old%")).count() == 0


def test_logout_all_ends_every_session_including_this_one(client):
    u, a = make_citizen(client)
    b = login(client, u, GOOD).json()["access_token"]
    c3 = login(client, u, GOOD).json()["access_token"]
    assert client.post("/api/auth/logout-all", headers=H(a)).status_code == 200
    assert [me(client, t).status_code for t in (a, b, c3)] == [401, 401, 401]
    fresh = login(client, u, GOOD).json()["access_token"]          # signing in again works
    assert me(client, fresh).status_code == 200


def test_logout_all_does_not_touch_other_accounts(client):
    u1, a1 = make_citizen(client)
    u2, a2 = make_citizen(client)
    client.post("/api/auth/logout-all", headers=H(a1))
    assert me(client, a1).status_code == 401 and me(client, a2).status_code == 200


def test_logout_endpoints_need_a_session(client):
    assert client.post("/api/auth/logout").status_code == 401
    assert client.post("/api/auth/logout-all").status_code == 401
    assert client.patch("/api/auth/me", json={"full_name": "x"}).status_code == 401


def test_session_made_before_this_version_works_until_the_first_revocation(client):
    u, a = make_citizen(client)
    data = jwt.decode(a, settings.SECRET_KEY, algorithms=["HS256"])
    legacy = jwt.encode({k: v for k, v in data.items() if k not in ("jti", "tv")}, settings.SECRET_KEY, algorithm="HS256")
    assert me(client, legacy).status_code == 200
    assert client.post("/api/auth/logout", headers=H(legacy)).json() == {"revoked": False, "reason": "legacy_token"}
    assert client.post("/api/auth/logout-all", headers=H(a)).status_code == 200
    assert me(client, legacy).status_code == 401                    # an old-style token dies with the next revocation


def test_a_token_from_the_future_version_is_refused(client):
    u, a = make_citizen(client)
    data = jwt.decode(a, settings.SECRET_KEY, algorithms=["HS256"])
    data["tv"] = 99
    assert me(client, jwt.encode(data, settings.SECRET_KEY, algorithm="HS256")).status_code == 401


# ------------------------------------------------------------------ admin actions end sessions
def _find_user_id(client, at, username):
    from app.db.models import User
    with SessionLocal() as db:                       # the admin list is paged, so a new user may not be on page one
        return db.query(User).filter(User.username == username).one().id


def test_admin_password_reset_ends_the_users_sessions(client):
    at = admin_token(client)
    u, a = make_citizen(client)
    uid = _find_user_id(client, at, u)
    assert client.patch(f"/api/admin/users/{uid}", headers=H(at), json={"password": "Reset-By-Admin-5"}).status_code == 200
    assert me(client, a).status_code == 401
    assert login(client, u, "Reset-By-Admin-5").status_code == 200


def test_deactivating_then_reactivating_does_not_revive_old_sessions(client):
    at = admin_token(client)
    u, a = make_citizen(client)
    uid = _find_user_id(client, at, u)
    client.patch(f"/api/admin/users/{uid}", headers=H(at), json={"is_active": False})
    assert me(client, a).status_code == 401
    client.patch(f"/api/admin/users/{uid}", headers=H(at), json={"is_active": True})
    assert me(client, a).status_code == 401


# ------------------------------------------------------------------ profile
def test_citizen_can_rename_themselves_and_whitespace_is_tidied(client):
    u, a = make_citizen(client)
    r = client.patch("/api/auth/me", headers=H(a), json={"full_name": "  Asha   R.  Patil "})
    assert r.status_code == 200 and r.json()["full_name"] == "Asha R. Patil"
    assert me(client, a).json()["full_name"] == "Asha R. Patil"
    assert client.patch("/api/auth/me", headers=H(a), json={"full_name": ""}).json()["full_name"] == ""


def test_name_rules(client):
    u, a = make_citizen(client)
    assert client.patch("/api/auth/me", headers=H(a), json={"full_name": "a" * 151}).status_code == 422
    assert client.patch("/api/auth/me", headers=H(a), json={"full_name": "bad\x07name"}).status_code == 422
    r = client.patch("/api/auth/me", headers=H(a), json={"full_name": "<b>x</b>"})      # stored as typed; the pages escape it
    assert r.status_code == 200 and r.json()["full_name"] == "<b>x</b>"


def test_staff_cannot_rename_themselves(client):
    assert client.patch("/api/auth/me", headers=H(admin_token(client)), json={"full_name": "Someone"}).status_code == 403


def test_name_change_cannot_touch_role_or_username(client):
    u, a = make_citizen(client)
    r = client.patch("/api/auth/me", headers=H(a), json={"full_name": "Z", "role": "ADMIN", "username": "root"})
    assert r.status_code == 200 and r.json()["role"] == "CITIZEN" and r.json()["username"] == u


# ------------------------------------------------------------------ audit
def test_audit_records_the_actions_without_any_password(client):
    u, a = make_citizen(client)
    new = client.post("/api/auth/change-password", headers=H(a), json={"current_password": GOOD, "new_password": "Audit-Pass-31"}).json()["access_token"]
    client.post("/api/auth/logout-all", headers=H(new))
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.affected_record == u).all()
    acts = {r.tool_action for r in rows}
    assert {"change_password", "logout_all"} <= acts
    assert not any(GOOD in (r.summary or "") or "Audit-Pass-31" in (r.summary or "") for r in rows)
