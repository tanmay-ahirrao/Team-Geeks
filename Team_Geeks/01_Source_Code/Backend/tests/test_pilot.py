"""Pilot features: the whole citizen journey by email, password reset, bot check, deletion and retention."""
from account_helpers import portal_of
import re
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core import captcha
from app.core.config import settings
from app.core.security import create_token
from app.db.models import (Attachment, AuditLog, EmailOtp, Grievance, Notification, StatusHistory, User, UserEmail,
                           _utcnow_naive)
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import email_sender, erasure, notifications


@pytest.fixture
def db():
    init_db()
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def mail():
    """Everything the app would put on the wire: codes and updates."""
    email_sender.outbox.clear()
    return email_sender.outbox


@pytest.fixture(autouse=True)
def pilot(monkeypatch, db):
    for name, value in (("CITIZEN_EMAIL_LOGIN", True), ("ACCOUNT_DELETION_ENABLED", True), ("EMAIL_BACKEND", "memory"),
                        ("EMAIL_OTP_RESEND_SECONDS", 0), ("SMTP_HOST", "smtp.test"), ("EMAIL_FROM", "no-reply@test.org")):
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(email_sender, "_smtp", email_sender.outbox.append)
    marks = {User: max([u.id for u in db.query(User)] or [0])}
    refs = {r for (r,) in db.query(Grievance.reference_no)}
    yield
    db.rollback()
    new = [r for (r,) in db.query(Grievance.reference_no) if r not in refs]
    for model, key, _ in reversed(erasure.FIELDS):
        db.query(model).filter(getattr(model, key).in_(new)).delete(synchronize_session=False) \
            if model is not Grievance else None
    for model, key in erasure.DROP:
        db.query(model).filter(getattr(model, key).in_(new)).delete(synchronize_session=False)
    db.query(Grievance).filter(Grievance.reference_no.in_(new)).delete(synchronize_session=False)
    for model in (EmailOtp, UserEmail):
        db.query(model).filter(model.user_id > marks[User]).delete()
    db.query(User).filter(User.id > marks[User]).delete()
    db.commit()


client = TestClient(app)


def address():
    return f"p{uuid.uuid4().hex[:10]}@example.org"


def code(mail):
    found = [re.search(r"code is (\d{6})", m.get_content()) for m in mail]
    return [f for f in found if f][-1].group(1)


def sign_in(mail, email):
    assert client.post("/api/auth/email/request", json={"portal": "citizen", "email": email}).status_code == 200
    res = client.post("/api/auth/email/verify", json={"portal": "citizen", "email": email, "code": code(mail), "full_name": "Asha"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}, res.json()["user"]["id"]


def staff(db, role="ADMIN"):
    u = User(username=f"st_{uuid.uuid4().hex[:8]}", full_name="s", password_hash="x", role=role)
    db.add(u)
    db.commit()
    return {"Authorization": f"Bearer {create_token(u, demo=False)}"}


def updates_to(mail, email):
    return [m for m in mail if m["To"] == email and "code is" not in m.get_content()]


def file_complaint(head):
    res = client.post("/api/grievances/submit", headers=head, data={
        "description": "The street light near the temple has not worked for five days.", "taluka": "Nanded"})
    assert res.status_code in (200, 201, 202), res.text
    body = res.json()
    return body.get("reference_no") or body["grievance"]["reference_no"]


def set_status(head, ref, status):
    res = client.patch(f"/api/grievances/{ref}/status", headers=head, json={"status": status, "note": "Done."})
    assert res.status_code == 200, res.text


def test_whole_journey_sign_up_to_deletion(db, mail):
    email = address()
    citizen, uid = sign_in(mail, email)
    ref = file_complaint(citizen)
    admin = staff(db)
    assert client.post("/api/my/delete-account", headers=citizen, json={"confirm": "DELETE"}).status_code == 409
    set_status(admin, ref, "IN_PROGRESS")
    set_status(admin, ref, "RESOLVED")
    notifications.flush_outbox(db)
    assert updates_to(mail, email) and any(ref in m.get_content() for m in updates_to(mail, email))
    assert client.post(f"/api/grievances/{ref}/confirm-resolution", headers=citizen).status_code == 200
    mine = client.get("/api/my/data-export", headers=citizen).json()
    assert mine["grievances"][0]["reference_no"] == ref

    res = client.post("/api/my/delete-account", headers=citizen, json={"confirm": "DELETE"})
    assert res.status_code == 200 and res.json()["cases_erased"] == 1
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert g.raw_text == erasure.GONE and g.latitude is None and g.status == "CITIZEN_SATISFIED"
    assert not db.query(UserEmail).filter_by(email=email).first()
    assert all(n.recipient != email for n in db.query(Notification).filter_by(grievance_id=ref))
    assert all(h.note is None for h in db.query(StatusHistory).filter_by(grievance_id=ref))
    assert not db.query(Attachment).filter_by(grievance_id=ref).count()
    assert client.get("/api/auth/me", headers=citizen).status_code == 401
    assert sign_in(mail, email)[1] != uid                 # the address can start afresh


def test_password_reset_by_email(db, mail):
    email = address()
    citizen, uid = sign_in(mail, email)
    body = {"email": email}
    assert client.post("/api/auth/password/forgot", json=body).json() == {"sent": True}
    res = client.post("/api/auth/password/reset", json={**body, "code": code(mail), "new_password": "a-new-pass-2026"})
    assert res.status_code == 200
    assert client.get("/api/auth/me", headers=citizen).status_code == 401          # old sessions end
    login = client.post("/api/auth/login", json={"username": res.json()["username"], "password": "a-new-pass-2026", "portal": portal_of(res.json()["username"])})
    assert login.status_code == 200


def test_reset_answers_the_same_for_an_unknown_address(mail):
    res = client.post("/api/auth/password/forgot", json={"email": address()})
    assert res.json() == {"sent": True} and not mail


def test_bot_check_refuses_without_a_good_token(monkeypatch, mail):
    monkeypatch.setattr(settings, "TURNSTILE_SITE_KEY", "site")
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "secret")

    class Reply:
        def __init__(self, ok):
            self.ok = ok

        def json(self):
            return {"success": self.ok}
    monkeypatch.setattr(captcha.requests, "post", lambda url, data, timeout: Reply(data["response"] == "good"))
    email = address()
    assert client.post("/api/auth/email/request", json={"portal": "citizen", "email": email}).status_code == 400
    assert client.post("/api/auth/register", json={"username": "bot_1", "password": "password-123"}).status_code == 400
    assert not mail
    assert client.post("/api/auth/email/request", json={"portal": "citizen", "email": email, "captcha": "good"}).status_code == 200
    assert "challenges.cloudflare.com" in client.get("/").headers["content-security-policy"]


def test_retention_erases_only_old_closed_cases(db, mail):
    citizen, uid = sign_in(mail, address())
    old, open_one = file_complaint(citizen), None
    set_status(staff(db), old, "RESOLVED")
    db.query(Grievance).filter_by(reference_no=old).update({"updated_at": _utcnow_naive() - timedelta(days=400)})
    db.commit()
    assert old in erasure.expired_refs(db, 365) and old not in erasure.expired_refs(db, 500)
    erasure.erase_cases(db, [old])
    db.commit()
    assert old not in erasure.expired_refs(db, 365)


def test_deletion_is_off_unless_enabled(monkeypatch, mail):
    citizen, _ = sign_in(mail, address())
    monkeypatch.setattr(settings, "ACCOUNT_DELETION_ENABLED", False)
    assert client.post("/api/my/delete-account", headers=citizen, json={"confirm": "DELETE"}).status_code == 404


def test_prestart_creates_the_agent_tables(tmp_path):
    """If prestart leaves them out, several web workers create them at once and PostgreSQL refuses."""
    import os
    import sqlite3
    import subprocess
    import sys
    path = tmp_path / "fresh.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path}", "ENV": "dev"}
    subprocess.run([sys.executable, "-m", "scripts.prestart"], env=env, check=True, capture_output=True, timeout=120)
    with sqlite3.connect(path) as cx:
        names = {r[0] for r in cx.execute("select name from sqlite_master where type='table'")}
    assert any(n.startswith("ag_") for n in names)
