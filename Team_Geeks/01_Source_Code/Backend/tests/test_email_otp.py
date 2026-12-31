"""Email one-time codes: citizen email verification and the staff login second step."""
from account_helpers import portal_of, senior_id
import logging
import re
import smtplib
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import validate_runtime_config
from app.db.models import AuditLog, EmailOtp, UserEmail
from app.db.session import SessionLocal, seed_users
from app.main import app
from app.services import email_otp as svc
from app.services import email_sender
from app.services.email_sender import normalize_email

ADMIN_LOGIN = {"username": "admin", "password": "Admin@12345", "portal": "admin"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def mail(monkeypatch):
    """Every test sends into memory, with nothing left over from the previous test."""
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "off")
    email_sender.outbox.clear()
    yield email_sender.outbox
    email_sender.outbox.clear()


def code_of(msg):
    return re.search(r"\b(\d{6})\b", msg.get_content()).group(1)


def last_code():
    return code_of(email_sender.outbox[-1])


def bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def citizen(c):
    r = c.post("/api/auth/register", json={"username": f"cit_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    assert r.status_code == 200, r.text
    return bearer(r.json()["access_token"]), r.json()["user"]["id"]


@pytest.fixture
def admin(client):
    return bearer(client.post("/api/auth/login", json=ADMIN_LOGIN).json()["access_token"])


def new_officer(c, admin, email=None):
    name = f"off_{uuid.uuid4().hex[:8]}"
    r = c.post("/api/admin/users", headers=admin, json={"username": name, "password": "Officer@12345", "full_name": "O",
                                                         "role": "JUNIOR", "reports_to": senior_id(), "department_id": "D001"})
    assert r.status_code in (200, 201), r.text
    uid = r.json().get("id") or r.json().get("user", {}).get("id")
    if email:
        assert c.put(f"/api/admin/users/{uid}/email", headers=admin, json={"email": email}).status_code == 200
    return name, uid


def rows(model, **flt):
    db = SessionLocal()
    try:
        return db.query(model).filter_by(**flt).all()
    finally:
        db.close()


def age_challenge(user_id, **kw):
    """Move a challenge into the past (cooldown, expiry) without sleeping."""
    db = SessionLocal()
    try:
        for r in db.query(EmailOtp).filter_by(user_id=user_id).all():
            if "minutes" in kw:
                r.created_at -= timedelta(minutes=kw["minutes"])
                r.expires_at -= timedelta(minutes=kw["minutes"])
            if "seconds" in kw:
                r.created_at -= timedelta(seconds=kw["seconds"])
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------- the code itself
def test_code_is_six_digits_hashed_and_never_returned(client):
    h, uid = citizen(client)
    r = client.post("/api/me/email/request", headers=h, json={"email": "Asha.K@Example.com"})
    assert r.status_code == 200 and r.json()["sent"] is True
    code = last_code()
    assert re.fullmatch(r"\d{6}", code)
    assert code not in r.text                                              # the API never returns the code
    row = rows(EmailOtp, user_id=uid)[0]
    assert code not in row.code_hash and len(row.code_hash) == 64          # only a keyed hash is stored
    assert row.email == "asha.k@example.com" and row.purpose == "VERIFY_EMAIL"
    assert (row.expires_at - row.created_at) == timedelta(minutes=settings.EMAIL_OTP_TTL_MINUTES)
    assert email_sender.outbox[-1]["To"] == "asha.k@example.com"


def test_verify_flow_marks_the_email_verified_and_masks_it(client):
    h, uid = citizen(client)
    assert client.get("/api/me/email", headers=h).json() == {"email_masked": None, "verified": False, "verified_via": None}
    client.post("/api/me/email/request", headers=h, json={"email": "meera@example.com"})
    r = client.post("/api/me/email/verify", headers=h, json={"code": last_code()})
    assert r.status_code == 200 and r.json()["email_masked"] == "m****@example.com"
    me = client.get("/api/me/email", headers=h).json()
    assert me["verified"] is True and me["verified_via"] == "OTP" and "meera" not in str(me)
    assert any(a.tool_action == "email_verified" for a in rows(AuditLog, affected_record=client.get("/api/auth/me", headers=h).json()["username"]))


def test_wrong_code_five_times_kills_the_challenge_even_for_the_right_code(client):
    h, uid = citizen(client)
    client.post("/api/me/email/request", headers=h, json={"email": "lock@example.com"})
    good = last_code()
    wrong = "000000" if good != "000000" else "111111"
    for i in range(settings.EMAIL_OTP_MAX_ATTEMPTS):
        assert client.post("/api/me/email/verify", headers=h, json={"code": wrong}).status_code == 400
    assert client.post("/api/me/email/verify", headers=h, json={"code": good}).status_code == 400
    assert client.get("/api/me/email", headers=h).json()["verified"] is False


def test_a_code_works_once(client):
    h, _ = citizen(client)
    client.post("/api/me/email/request", headers=h, json={"email": "once@example.com"})
    c = last_code()
    assert client.post("/api/me/email/verify", headers=h, json={"code": c}).status_code == 200
    assert client.post("/api/me/email/verify", headers=h, json={"code": c}).status_code == 400


def test_expired_code_is_rejected(client):
    h, uid = citizen(client)
    client.post("/api/me/email/request", headers=h, json={"email": "late@example.com"})
    age_challenge(uid, minutes=settings.EMAIL_OTP_TTL_MINUTES + 1)
    assert client.post("/api/me/email/verify", headers=h, json={"code": last_code()}).status_code == 400


def test_a_new_code_cancels_the_old_one(client):
    h, uid = citizen(client)
    client.post("/api/me/email/request", headers=h, json={"email": "two@example.com"})
    first = last_code()
    age_challenge(uid, seconds=settings.EMAIL_OTP_RESEND_SECONDS + 1)
    client.post("/api/me/email/request", headers=h, json={"email": "two@example.com"})
    second = last_code()
    if first != second:                                                     # (1 in a million they match)
        assert client.post("/api/me/email/verify", headers=h, json={"code": first}).status_code == 400
    assert client.post("/api/me/email/verify", headers=h, json={"code": second}).status_code == 200


def test_resend_cooldown_and_hourly_cap(client):
    h, uid = citizen(client)
    assert client.post("/api/me/email/request", headers=h, json={"email": "cap@example.com"}).status_code == 200
    r = client.post("/api/me/email/request", headers=h, json={"email": "cap@example.com"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1      # too soon
    assert len(email_sender.outbox) == 1                                    # and no second email went out
    for _ in range(settings.EMAIL_OTP_MAX_PER_HOUR - 1):
        age_challenge(uid, seconds=settings.EMAIL_OTP_RESEND_SECONDS + 1)
        assert client.post("/api/me/email/request", headers=h, json={"email": "cap@example.com"}).status_code == 200
    age_challenge(uid, seconds=settings.EMAIL_OTP_RESEND_SECONDS + 1)
    r = client.post("/api/me/email/request", headers=h, json={"email": "cap@example.com"})
    assert r.status_code == 429 and r.json()["detail"] == "too_many"
    # the cap is per address: other citizens cannot be used to flood one inbox past the limit
    other, _ = citizen(client)
    assert client.post("/api/me/email/request", headers=other, json={"email": "cap@example.com"}).status_code == 429


@pytest.mark.parametrize("bad", ["", "no-at-sign", "a@b", "a b@example.com", "a@@example.com", "a..b@example.com",
                                 "victim@example.com\r\nBcc: evil@example.com", "victim@example.com\nSubject: x",
                                 "x" * 250 + "@example.com", "<script>@example.com"])
def test_invalid_emails_are_refused_before_anything_is_sent(client, bad):
    h, _ = citizen(client)
    r = client.post("/api/me/email/request", headers=h, json={"email": bad})
    assert r.status_code in (422,) and email_sender.outbox == []
    with pytest.raises(ValueError):
        normalize_email(bad)


def test_requires_login(client):
    assert client.post("/api/me/email/request", json={"email": "a@example.com"}).status_code in (401, 403)
    assert client.post("/api/me/email/verify", json={"code": "123456"}).status_code in (401, 403)


def test_someone_elses_verified_address_is_not_revealed_by_the_request_step(client):
    owner, _ = citizen(client)
    client.post("/api/me/email/request", headers=owner, json={"email": "shared@example.com"})
    client.post("/api/me/email/verify", headers=owner, json={"code": last_code()})
    other, _ = citizen(client)
    r = client.post("/api/me/email/request", headers=other, json={"email": "shared@example.com"})
    assert r.status_code == 200 and r.json()["sent"] is True               # same answer as for a free address
    r = client.post("/api/me/email/verify", headers=other, json={"code": last_code()})
    assert r.status_code == 409 and r.json()["detail"] == "email_in_use"   # only the inbox owner can ever see this


def test_codes_are_not_written_to_the_log_unless_console_dev_mode(client, caplog, monkeypatch):
    h, _ = citizen(client)
    with caplog.at_level(logging.DEBUG):
        client.post("/api/me/email/request", headers=h, json={"email": "quiet@example.com"})
    assert last_code() not in caplog.text                                   # memory backend
    h2, _ = citizen(client)
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "console")
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        client.post("/api/me/email/request", headers=h2, json={"email": "dev@example.com"})
    assert "Code=" in caplog.text and "development only" in caplog.text


# ---------------------------------------------------------------- SMTP backend (fake server, no network)
class FakeSMTP:
    instances = []
    fail = False

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.ssl = host, port, context is not None
        self.calls, self.sent = [], []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, u, p):
        self.calls.append(("login", u))
        if FakeSMTP.fail:
            raise smtplib.SMTPAuthenticationError(535, b"secret provider text with PASSWORD123")

    def send_message(self, msg):
        self.sent.append(msg)


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.instances, FakeSMTP.fail = [], False
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    for k, v in dict(EMAIL_BACKEND="smtp", SMTP_HOST="smtp.example.test", SMTP_PORT=587, SMTP_USER="me@example.test",
                     SMTP_PASSWORD="PASSWORD123", SMTP_SECURITY="starttls", EMAIL_FROM="Shikayat Sarathi <no-reply@example.test>").items():
        monkeypatch.setattr(settings, k, v)
    return FakeSMTP


def test_smtp_backend_uses_starttls_login_and_sends_a_clean_message(client, smtp, caplog):
    h, _ = citizen(client)
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/me/email/request", headers=h, json={"email": "real@example.com", "language": "mr"})
    assert r.status_code == 200
    s = smtp.instances[-1]
    assert s.calls == ["starttls", ("login", "me@example.test")] and len(s.sent) == 1
    m = s.sent[0]
    assert m["To"] == "real@example.com" and "no-reply@example.test" in m["From"] and "तुमचा" in m["Subject"]
    code = code_of(m)
    assert code in m.get_content() and code not in caplog.text and "PASSWORD123" not in caplog.text


def test_smtp_ssl_mode(client, smtp, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_SECURITY", "ssl")
    monkeypatch.setattr(settings, "SMTP_PORT", 465)
    h, _ = citizen(client)
    assert client.post("/api/me/email/request", headers=h, json={"email": "ssl@example.com"}).status_code == 200
    s = smtp.instances[-1]
    assert s.ssl and "starttls" not in s.calls and s.port == 465


def test_smtp_failure_is_a_503_with_no_provider_text_and_the_code_is_void(client, smtp, caplog):
    smtp.fail = True
    h, uid = citizen(client)
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/me/email/request", headers=h, json={"email": "fail@example.com"})
    assert r.status_code == 503 and r.json()["detail"] == "email_send_failed"
    assert "PASSWORD123" not in r.text and "PASSWORD123" not in caplog.text and "secret provider" not in caplog.text
    assert all(x.used_at is not None for x in rows(EmailOtp, user_id=uid))           # nothing deliverable is left valid


def test_smtp_not_configured_is_a_503(client, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    h, _ = citizen(client)
    assert client.post("/api/me/email/request", headers=h, json={"email": "x@example.com"}).status_code == 503


# ---------------------------------------------------------------- staff login second step
def test_2fa_off_means_the_old_login_is_unchanged(client, admin):
    name, _ = new_officer(client, admin, "off@example.com")
    r = client.post("/api/auth/login", json={"username": name, "password": "Officer@12345", "portal": portal_of(name)})
    assert r.status_code == 200 and "access_token" in r.json() and "mfa_required" not in r.json()
    assert email_sender.outbox == [] or all(m["To"] != "off@example.com" for m in email_sender.outbox)


def test_optional_mode_only_asks_staff_who_have_an_email(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "optional")
    no_email, _ = new_officer(client, admin)
    r = client.post("/api/auth/login", json={"username": no_email, "password": "Officer@12345", "portal": portal_of(no_email)})
    assert "access_token" in r.json()
    with_email, _ = new_officer(client, admin, "has@example.com")
    r = client.post("/api/auth/login", json={"username": with_email, "password": "Officer@12345", "portal": portal_of(with_email)})
    assert r.status_code == 200 and r.json()["mfa_required"] is True and "access_token" not in r.json()
    assert r.json()["email_masked"] == "h**@example.com"


def test_full_staff_login_with_the_emailed_code(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    name, uid = new_officer(client, admin, "flow@example.com")
    r = client.post("/api/auth/login", json={"username": name, "password": "Officer@12345", "language": "hi", "portal": portal_of(name)})
    tok = r.json()["mfa_token"]
    assert "आपका" in email_sender.outbox[-1]["Subject"] or "आपका" in email_sender.outbox[-1].get_content()
    assert client.get("/api/auth/me", headers=bearer(tok)).status_code == 401                 # half-login is not a session
    assert client.get("/api/analytics/overrides", headers=bearer(tok)).status_code == 401
    bad = client.post("/api/auth/login/verify", json={"mfa_token": tok, "code": "000000", "portal": "junior"})
    assert bad.status_code == 400 and "access_token" not in bad.text
    good = client.post("/api/auth/login/verify", json={"mfa_token": tok, "code": last_code(), "portal": "junior"})
    assert good.status_code == 200
    real = bearer(good.json()["access_token"])
    assert client.get("/api/auth/me", headers=real).json()["username"] == name
    assert client.post("/api/auth/login/verify", json={"mfa_token": tok, "code": last_code(), "portal": "junior"}).status_code == 400   # once only
    assert any(a.tool_action == "staff_login_2fa" for a in rows(AuditLog, affected_record=name))


def test_wrong_password_sends_no_email(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    name, _ = new_officer(client, admin, "nomail@example.com")
    email_sender.outbox.clear()
    assert client.post("/api/auth/login", json={"username": name, "password": "wrong-password", "portal": portal_of(name)}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "no_such_user", "password": "x", "portal": "citizen"}).status_code == 401
    assert email_sender.outbox == []


def test_required_mode_refuses_staff_without_an_email_and_never_hands_out_a_token(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    name, _ = new_officer(client, admin)
    r = client.post("/api/auth/login", json={"username": name, "password": "Officer@12345", "portal": portal_of(name)})
    assert r.status_code == 403 and r.json()["detail"] == "mfa_email_not_set" and "access_token" not in r.text


def test_citizens_are_not_asked_for_a_code_in_required_mode(client, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    u = f"cit_{uuid.uuid4().hex[:8]}"
    client.post("/api/auth/register", json={"username": u, "password": "Passw0rd!x", "full_name": "T"})
    r = client.post("/api/auth/login", json={"username": u, "password": "Passw0rd!x", "portal": portal_of(u)})
    assert r.status_code == 200 and "access_token" in r.json()


def test_login_codes_have_the_same_limits_as_all_codes(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    name, uid = new_officer(client, admin, "lim@example.com")
    tok = client.post("/api/auth/login", json={"username": name, "password": "Officer@12345", "portal": portal_of(name)}).json()["mfa_token"]
    good = last_code()
    wrong = "000000" if good != "000000" else "111111"
    for _ in range(settings.EMAIL_OTP_MAX_ATTEMPTS):
        client.post("/api/auth/login/verify", json={"mfa_token": tok, "code": wrong, "portal": "junior"})
    assert client.post("/api/auth/login/verify", json={"mfa_token": tok, "code": good, "portal": "junior"}).status_code == 400
    assert client.post("/api/auth/login/resend", json={"mfa_token": tok, "portal": "junior"}).status_code == 429          # cooldown
    age_challenge(uid, seconds=settings.EMAIL_OTP_RESEND_SECONDS + 1)
    assert client.post("/api/auth/login/resend", json={"mfa_token": tok, "portal": "junior"}).status_code == 200
    assert client.post("/api/auth/login/verify", json={"mfa_token": tok, "code": last_code(), "portal": "junior"}).status_code == 200


def test_mfa_token_must_be_a_real_unexpired_mfa_token(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    name, uid = new_officer(client, admin, "tok@example.com")
    client.post("/api/auth/login", json={"username": name, "password": "Officer@12345", "portal": portal_of(name)})
    code = last_code()
    assert client.post("/api/auth/login/verify", json={"mfa_token": "garbage", "code": code, "portal": "junior"}).status_code == 401
    expired = jwt.encode({"sub": str(uid), "typ": "mfa", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         settings.SECRET_KEY, algorithm="HS256")
    assert client.post("/api/auth/login/verify", json={"mfa_token": expired, "code": code, "portal": "junior"}).status_code == 401
    session = jwt.encode({"sub": str(uid), "role": "JUNIOR", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                         settings.SECRET_KEY, algorithm="HS256")                # a normal session token is not an mfa token
    assert client.post("/api/auth/login/verify", json={"mfa_token": session, "code": code, "portal": "junior"}).status_code == 401


# ---------------------------------------------------------------- admin tools and bootstrap
def test_only_admins_can_set_a_staff_email_and_it_is_audited(client, admin):
    name, uid = new_officer(client, admin)
    off = bearer(client.post("/api/auth/login", json={"username": name, "password": "Officer@12345", "portal": portal_of(name)}).json()["access_token"])
    cit, _ = citizen(client)
    for h in (off, cit):
        assert client.put(f"/api/admin/users/{uid}/email", headers=h, json={"email": "x@example.com"}).status_code == 403
    assert client.put(f"/api/admin/users/{uid}/email", headers=admin, json={"email": "bad email"}).status_code == 422
    assert client.put("/api/admin/users/999999/email", headers=admin, json={"email": "x@example.com"}).status_code == 404
    ok = client.put(f"/api/admin/users/{uid}/email", headers=admin, json={"email": "staff1@example.com"})
    assert ok.status_code == 200 and ok.json()["verified_via"] == "ADMIN" and "staff1@" not in ok.text
    assert any(a.tool_action == "admin_set_email" for a in rows(AuditLog, affected_record=name))
    _, uid2 = new_officer(client, admin)
    assert client.put(f"/api/admin/users/{uid2}/email", headers=admin, json={"email": "STAFF1@example.com"}).status_code == 409


def test_admin_email_bootstrap_from_config(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_EMAIL", "Boss@Example.org")
    db = SessionLocal()
    try:
        seed_users(db)
        admin = db.query(UserEmail).join(svc.User, svc.User.id == UserEmail.user_id).filter(svc.User.username == settings.ADMIN_USERNAME).first()
        assert admin and admin.email == "boss@example.org" and admin.verified_via == "CONFIG"
        db.delete(admin); db.commit()
    finally:
        db.close()
    monkeypatch.setattr(settings, "ADMIN_EMAIL", "not-an-email")
    db = SessionLocal()
    try:
        seed_users(db)                                                         # a bad value is ignored, never crashes startup
    finally:
        db.close()


def test_production_refuses_unsafe_2fa_setups(monkeypatch):
    for k, v in dict(ENV="prod", SECRET_KEY="k" * 40, ADMIN_PASSWORD="a-long-password-1", ALLOWED_ORIGINS="https://x.example",
                     DEMO_MODE=False, DATA_ENCRYPTION_KEY="x", DATABASE_URL="postgresql://u@h/db").items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(settings, "STAFF_EMAIL_2FA", "required")
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "console")
    with pytest.raises(RuntimeError, match="EMAIL_BACKEND=smtp"):
        validate_runtime_config()
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "smtp")
    monkeypatch.setattr(settings, "ADMIN_EMAIL", "")
    with pytest.raises(RuntimeError, match="ADMIN_EMAIL"):
        validate_runtime_config()
    monkeypatch.setattr(settings, "ADMIN_EMAIL", "boss@example.org")
    validate_runtime_config()


def test_diagnostics_show_configuration_but_never_secrets(client, admin, smtp):
    d = client.get("/api/admin/diagnostics", headers=admin).json()["email_otp"]
    assert d == {"backend": "smtp", "smtp_configured": True, "staff_2fa_mode": "off"}
    assert "PASSWORD123" not in str(d) and "example.test" not in str(d)
