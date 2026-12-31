"""The published demo passwords work only in local demo mode, including for accounts already in the database."""
from account_helpers import portal_of, senior_id
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.demo import DEMO_PASSWORDS
from app.core.security import validate_runtime_config
from app.core.security_hash import hash_password, verify_password
from app.db.models import Base, User
from app.db.session import SessionLocal, seed_users
from app.main import app

SEEDED = [("admin", "Admin@12345"), ("officer", "Officer@12345"), ("GOV-PWD-001", "Officer@12345"),
          ("GOV-WSD-002", "Officer@12345"), ("citizen", "Citizen@12345")]


@pytest.fixture(scope="module", autouse=True)
def _started():
    with TestClient(app):
        yield


def _client(**kw):
    return TestClient(app, **kw)


def _login(c, user, pw, **kw):
    return c.post("/api/auth/login", json={"username": user, "password": pw, "portal": portal_of(user)}, **kw)


def _existing_account(password, role="JUNIOR"):
    name = f"old_{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    db.add(User(username=name, full_name="Old", role=role, department_id="D001", password_hash=hash_password(password)))
    db.commit()
    db.close()
    return name


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_no_page_shows_a_demo_password():
    for f in Path("app/static").rglob("*"):
        if f.is_file() and f.suffix in (".html", ".js", ".json", ".webmanifest"):
            text = f.read_text(encoding="utf-8", errors="ignore")
            assert not [p for p in DEMO_PASSWORDS if p in text], f
    assert not [p for p in DEMO_PASSWORDS if p in _client().get("/staff").text]


@pytest.mark.parametrize("user,pw", SEEDED)
def test_seeded_accounts_work_in_local_demo_mode(user, pw):
    assert _login(_client(), user, pw).status_code == 200


@pytest.mark.parametrize("user,pw", SEEDED)
def test_seeded_accounts_refused_without_demo_mode(monkeypatch, user, pw):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    r = _login(_client(), user, pw)
    assert r.status_code == 401 and r.json()["detail"] == "Incorrect username or password"


@pytest.mark.parametrize("env", ["prod", "staging", "DEV"])
def test_demo_mode_needs_env_dev(monkeypatch, env):
    monkeypatch.setattr(settings, "ENV", env)
    assert _login(_client(), "admin", "Admin@12345").status_code == 401


@pytest.mark.parametrize("kw,headers", [
    ({"client": ("203.0.113.9", 4000)}, {}),
    ({"client": ("192.168.1.20", 4000)}, {}),
    ({}, {"X-Forwarded-For": "203.0.113.9"}),
    ({}, {"Forwarded": "for=203.0.113.9"}),
    ({"base_url": "http://demo.example.com"}, {}),
])
def test_demo_passwords_refused_from_elsewhere(kw, headers):
    assert _login(_client(**kw), "admin", "Admin@12345", headers=headers).status_code == 401


@pytest.mark.parametrize("pw", DEMO_PASSWORDS)
def test_any_existing_account_with_a_demo_password_is_refused(monkeypatch, pw):
    name = _existing_account(pw)
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    assert _login(_client(), name, pw).status_code == 401


def test_other_passwords_are_unaffected(monkeypatch):
    name = _existing_account("Own-Strong-Pass-91")
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    c = _client(client=("203.0.113.9", 4000))
    token = _login(c, name, "Own-Strong-Pass-91").json()["access_token"]
    assert c.get("/api/auth/me", headers=_auth(token)).status_code == 200


def test_demo_session_ends_outside_local_demo_mode(monkeypatch):
    token = _login(_client(), "officer", "Officer@12345").json()["access_token"]
    assert _client().get("/api/grievances", headers=_auth(token)).status_code == 200
    assert _client(client=("203.0.113.9", 1)).get("/api/grievances", headers=_auth(token)).status_code == 401
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    assert _client().get("/api/grievances", headers=_auth(token)).status_code == 401


def test_session_issued_before_this_change_is_rejected():
    db = SessionLocal()
    u = db.query(User).filter(User.username == "officer").one()
    old = jwt.encode({"sub": str(u.id), "role": u.role, "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                     settings.SECRET_KEY, algorithm="HS256")
    db.close()
    assert _client().get("/api/grievances", headers=_auth(old)).status_code == 401


def test_demo_password_cannot_be_set_outside_demo_mode(monkeypatch):
    admin = _auth(_login(_client(), "admin", "Admin@12345").json()["access_token"])
    name = _existing_account("Own-Strong-Pass-91")
    db = SessionLocal()
    uid = db.query(User).filter(User.username == name).one().id
    admin_id = db.query(User).filter(User.username == "admin").one().id
    db.close()
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    # the admin needs a session that does not come from a demo password
    from app.core.security import create_token
    db = SessionLocal()
    admin = _auth(create_token(db.get(User, admin_id), demo=False))
    db.close()
    c = _client()
    new = f"new_{uuid.uuid4().hex[:8]}"
    assert c.post("/api/auth/register", json={"username": new, "password": "Citizen@12345"}).status_code == 422
    assert c.post("/api/admin/users", headers=admin, json={
        "username": new, "password": "Officer@12345", "role": "JUNIOR", "reports_to": senior_id(), "department_id": "D001",
        "full_name": "x"}).status_code == 422
    assert c.patch(f"/api/admin/users/{uid}", headers=admin, json={"password": "Admin@12345"}).status_code == 422


def test_prod_refuses_to_start_with_demo_settings(monkeypatch):
    for key, val in (("ENV", "prod"), ("SECRET_KEY", "k" * 40), ("ALLOWED_ORIGINS", "https://x.example"),
                     ("STAFF_EMAIL_2FA", "off"), ("DEMO_MODE", False), ("ADMIN_PASSWORD", "Admin@12345"),
                     ("DATA_ENCRYPTION_KEY", "x"), ("DATABASE_URL", "postgresql://u@h/db")):
        monkeypatch.setattr(settings, key, val)
    with pytest.raises(RuntimeError, match="demo password"):
        validate_runtime_config()
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "Own-Strong-Pass-91")
    validate_runtime_config()
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    with pytest.raises(RuntimeError, match="DEMO_MODE"):
        validate_runtime_config()


def _empty_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/seed.db")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_nothing_with_a_demo_password_is_seeded_without_demo_mode(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "")
    db = _empty_db(tmp_path)
    seed_users(db)
    assert db.query(User).count() == 0
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "Own-Strong-Pass-91")
    seed_users(db)
    assert [u.username for u in db.query(User)] == [settings.ADMIN_USERNAME]


def test_existing_admin_with_demo_password_is_moved_to_admin_password(monkeypatch, tmp_path):
    db = _empty_db(tmp_path)
    db.add(User(username=settings.ADMIN_USERNAME, role="ADMIN", password_hash=hash_password("Admin@12345")))
    db.commit()
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "Own-Strong-Pass-91")
    seed_users(db)
    assert verify_password("Own-Strong-Pass-91", db.query(User).one().password_hash)
