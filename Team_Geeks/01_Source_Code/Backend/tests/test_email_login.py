"""Citizen sign-in by email code, and where updates are sent."""
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_token
from app.db.models import EmailOtp, Grievance, Notification, User, UserEmail
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import email_sender, notifications


@pytest.fixture
def db():
    init_db()
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture(autouse=True)
def on(monkeypatch, db):
    monkeypatch.setattr(settings, "CITIZEN_EMAIL_LOGIN", True)
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    monkeypatch.setattr(settings, "EMAIL_OTP_RESEND_SECONDS", 0)
    email_sender.outbox.clear()
    mark = max([u.id for u in db.query(User)] or [0])
    yield
    db.rollback()
    db.query(Notification).filter(Notification.grievance_id.like("GRV-EM-%")).delete(synchronize_session=False)
    db.query(Grievance).filter(Grievance.reference_no.like("GRV-EM-%")).delete(synchronize_session=False)
    for model in (EmailOtp, UserEmail):
        db.query(model).filter(model.user_id > mark).delete()
    db.query(User).filter(User.id > mark).delete()
    db.commit()


def post(path, **body):
    return TestClient(app).post(f"/api/auth/email/{path}", json={"portal": "citizen", **body})


def address():
    return f"p{uuid.uuid4().hex[:10]}@example.org"


def code():
    return re.search(r"\b\d{6}\b", email_sender.outbox[-1].get_content()).group()


def sign_in(email):
    assert post("request", email=email).status_code == 200
    return post("verify", email=email, code=code(), full_name="Asha")


def test_off_by_default(monkeypatch):
    monkeypatch.setattr(settings, "CITIZEN_EMAIL_LOGIN", False)
    assert post("request", email=address()).status_code == 404 and not email_sender.outbox


def test_new_address_becomes_a_citizen_account_and_signs_in_again(db):
    email = address()
    first = sign_in(email).json()
    assert first["user"]["role"] == "CITIZEN" and first["user"]["full_name"] == "Asha"
    me = TestClient(app).get("/api/auth/me", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert me.status_code == 200
    assert sign_in(email).json()["user"]["id"] == first["user"]["id"]


def test_no_account_is_usable_before_the_code(db):
    email = address()
    post("request", email=email)
    wrong = "000000" if code() != "000000" else "111111"
    assert post("verify", email=email, code=wrong).status_code == 400
    assert not db.query(UserEmail).filter_by(email=email).first()


def test_a_code_works_once(db):
    email = address()
    assert sign_in(email).status_code == 200
    assert post("verify", email=email, code=code()).status_code == 400


def test_staff_and_disabled_accounts_get_no_code_and_the_same_answer(db):
    for role, active in (("ADMIN", True), ("CITIZEN", False)):
        email = address()
        u = User(username=f"s_{uuid.uuid4().hex[:8]}", full_name="x", password_hash="x", role=role, is_active=active)
        db.add(u)
        db.commit()
        db.add(UserEmail(user_id=u.id, email=email, verified_at=notifications.datetime.now(), verified_via="ADMIN"))
        db.commit()
        res = post("request", email=email)
        assert res.status_code == 200 and res.json()["sent"] is True and not email_sender.outbox
        assert post("verify", email=email, code="123456").status_code == 400


def case(db, user_id, **kw):
    g = Grievance(reference_no=f"GRV-EM-{uuid.uuid4().hex[:6]}", citizen_id=f"citizen_{user_id}",
                  raw_text="Street light broken", category_id="C009", status="TRIAGED", **kw)
    db.add(g)
    db.commit()
    return g


def test_updates_go_to_the_verified_address_except_for_confidential_cases(db):
    email = address()
    uid = sign_in(email).json()["user"]["id"]
    normal = notifications.enqueue_notification(db, case(db, uid), "hi", uuid.uuid4().hex)
    hidden = notifications.enqueue_notification(db, case(db, uid, identity_mask=True), "hi", uuid.uuid4().hex)
    assert normal.recipient == email and hidden.recipient.endswith(notifications.PLACEHOLDER)
    db.commit()


def test_placeholder_addresses_are_not_sent_over_smtp(db, monkeypatch):
    monkeypatch.setattr(settings, "CITIZEN_EMAIL_LOGIN", False)
    n = notifications.enqueue_notification(db, case(db, 1), "hi", uuid.uuid4().hex)
    db.commit()
    sent = []

    class Smtp(notifications.SmtpProvider):
        def send(self, *a):
            sent.append(a[0])
            return True
    notifications.flush_outbox(db, provider=Smtp())
    db.refresh(n)
    assert n.status == "SKIPPED" and not any(r.endswith(notifications.PLACEHOLDER) for r in sent)
