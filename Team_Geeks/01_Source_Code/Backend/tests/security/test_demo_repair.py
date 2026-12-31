import logging
import pytest
from app.core.config import settings
from app.core.security_hash import hash_password
from app.db.models import AuditLog, User
from app.db.session import SessionLocal, seed_users
from app.services.demo_repair import disable_demo_accounts

DEMO_PW = ("Admin@12345", "Officer@12345", "Citizen@12345")


@pytest.fixture()
def db():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app):                    # init_db creates the seeded demo accounts (demo mode in the test env)
        s = SessionLocal()
        saved = {u.id: (u.is_active, u.password_hash) for u in s.query(User).all()}
        yield s
        s.rollback()
        for u in s.query(User).all():                      # the repair disables seeded demo accounts: give other modules their world back
            if u.id in saved:
                u.is_active, u.password_hash = saved[u.id]
        s.commit()
        s.close()


def _mk(db, name, pw, role="CITIZEN"):
    u = db.query(User).filter(User.username == name).first()
    if not u:
        u = User(username=name, full_name=name, role=role, password_hash=hash_password(pw)); db.add(u)
    else:
        u.password_hash = hash_password(pw)
    u.is_active = True
    db.commit()


def test_disables_demo_password_accounts_only_and_is_idempotent(db, caplog):
    _mk(db, "real_admin_like", "Own-Strong-Pass-91", "JUNIOR")
    _mk(db, "citizen_demo_pw", "Citizen@12345")
    _mk(db, "officer_demo_pw", "Officer@12345", "JUNIOR")
    caplog.set_level(logging.WARNING, logger="app")
    hit = disable_demo_accounts(db)
    assert {"citizen_demo_pw", "officer_demo_pw"} <= set(hit) and "real_admin_like" not in hit
    assert db.query(User).filter_by(username="real_admin_like").one().is_active is True
    assert db.query(User).filter_by(username="citizen_demo_pw").one().is_active is False
    log = caplog.text
    assert "citizen_demo_pw" in log and not any(p in log for p in DEMO_PW)           # usernames yes, passwords never
    rows = db.query(AuditLog).filter_by(tool_action="disable_demo_account").all()
    assert rows and not any(p in (r.summary or "") for r in rows for p in DEMO_PW)
    assert disable_demo_accounts(db) == []                                           # idempotent


def test_admin_with_own_password_is_not_locked_out(db, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "Own-Strong-Pass-91")
    admin = db.query(User).filter_by(username=settings.ADMIN_USERNAME).one()
    admin.password_hash = hash_password("Own-Strong-Pass-91"); admin.is_active = True; db.commit()
    assert settings.ADMIN_USERNAME not in disable_demo_accounts(db)
    assert db.query(User).filter_by(username=settings.ADMIN_USERNAME).one().is_active is True


def test_admin_with_demo_password_recovers_via_admin_password(db, monkeypatch):
    from app.core import demo
    admin = db.query(User).filter_by(username=settings.ADMIN_USERNAME).one()
    admin.password_hash = hash_password("Admin@12345"); admin.is_active = False; db.commit()
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "Own-Strong-Pass-91")
    seed_users(db)
    db.refresh(admin)
    assert admin.is_active is True and not demo.has_demo_password(admin)


def test_startup_skips_big_databases(db, caplog):
    caplog.set_level(logging.WARNING, logger="app")
    assert disable_demo_accounts(db, limit=0) == []
    assert "disable_demo_accounts" in caplog.text
