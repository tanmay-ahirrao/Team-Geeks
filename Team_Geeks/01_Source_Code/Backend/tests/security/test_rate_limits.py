"""Whole-API rate limits on a shared network: per user, per anonymous IP, per-IP ceiling, sign-in guessing."""
from account_helpers import portal_of
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import ratelimit
from app.core.config import Settings, settings
from app.db.models import User
from app.db.session import SessionLocal
from app.services import email_otp, email_sender
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def shipped_limits(monkeypatch):
    """The real defaults (conftest relaxes them for the rest of the suite), with empty counters."""
    for name, field in Settings.model_fields.items() if hasattr(Settings, "model_fields") else Settings.__fields__.items():
        if name.startswith("RATE_LIMIT_"):
            monkeypatch.setattr(settings, name, field.default)
    ratelimit.limiter._hits.clear()
    ratelimit._fails.clear()
    yield
    ratelimit.limiter._hits.clear()
    ratelimit._fails.clear()


def token(uid, key=None, minutes=10, **extra):
    now = datetime.now(timezone.utc)
    claims = {"sub": str(uid), "iat": now, "exp": now + timedelta(minutes=minutes), **extra}
    return {"Authorization": "Bearer " + jwt.encode(claims, key or settings.SECRET_KEY, algorithm="HS256")}


def hit(client, headers=None):
    return client.get("/api/categories", headers=headers or {}).status_code


def test_fifty_users_on_one_ip_are_not_blocked(client):
    users = [token(1000 + i) for i in range(50)]
    codes = [hit(client, h) for _ in range(20) for h in users]          # 1000 requests in under a minute
    assert 429 not in codes


def test_fifty_people_sign_up_sign_in_and_browse_from_one_ip(client):
    for i in range(50):
        body = {"username": f"room_user_{i}", "password": "a-long-shared-password", "full_name": "Room User"}
        made = client.post("/api/auth/register", json=body)
        assert made.status_code == 200, made.text
        assert hit(client) == 200                                       # anonymous page load
        if i % 5 == 0:                                                  # some mistype once
            assert client.post("/api/auth/login", json={"username": body["username"], "password": "wrong-one", "portal": portal_of(body["username"])}).status_code == 401
        back = client.post("/api/auth/login", json={"username": body["username"], "password": body["password"], "portal": portal_of(body["username"])})
        assert back.status_code == 200, back.text
        mine = {"Authorization": "Bearer " + back.json()["access_token"]}
        assert [client.get("/api/auth/me", headers=mine).status_code for _ in range(5)] == [200] * 5


def test_one_abusive_user_gets_429_and_others_do_not(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_IP_CEILING_PER_MIN", 200)   # low, to show refused calls do not fill it
    abuser, other = token(1), token(2)
    codes = [hit(client, abuser) for _ in range(500)]
    assert codes.count(429) == 500 - settings.RATE_LIMIT_PER_MIN
    assert hit(client, other) == 200 and hit(client) == 200
    r = client.get("/api/categories", headers=abuser)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1


def test_new_token_for_the_same_user_shares_the_bucket(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MIN", 3)
    assert [hit(client, token(7, jti=str(i))) for i in range(4)] == [200, 200, 200, 429]


@pytest.mark.parametrize("make", [
    lambda i: token(i, key="attacker-key-attacker-key-attacker-key"),           # wrong signature
    lambda i: {"Authorization": f"Bearer not-a-token-{i}"},
    lambda i: {"Authorization": "Bearer " + jwt.encode({"sub": str(i)}, None, algorithm="none")},
    lambda i: token(i, minutes=-1),                                            # expired
    lambda i: token(i, typ="mfa"),                                             # not a session
])
def test_unverified_tokens_count_as_anonymous(client, monkeypatch, make):
    monkeypatch.setattr(settings, "RATE_LIMIT_ANON_PER_MIN", 5)
    codes = [hit(client, make(i)) for i in range(8)]                    # a different "user" each time
    assert codes == [200] * 5 + [429] * 3
    assert hit(client, token(99)) == 200                                # real users on that IP are unaffected


def test_anonymous_flood_does_not_block_sign_in(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ANON_PER_MIN", 2)
    assert [hit(client) for _ in range(3)][-1] == 429
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "x-wrong-x", "portal": "citizen"}).status_code == 401


def test_ip_ceiling_covers_many_accounts(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_IP_CEILING_PER_MIN", 10)
    codes = [hit(client, token(i)) for i in range(15)]
    assert codes == [200] * 10 + [429] * 5


def test_password_spraying_is_stopped_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_FAILS_BEFORE_DELAY", 100000)   # isolate the per-IP rule
    codes = [client.post("/api/auth/login", json={"username": f"victim{i}", "password": "Winter2026!", "portal": portal_of(f"victim{i}")}).status_code
             for i in range(35)]
    assert codes == [401] * 30 + [429] * 5


def test_successful_sign_ins_do_not_count_as_failures(client, monkeypatch):
    body = {"username": "steady_user", "password": "a-long-shared-password", "full_name": "Steady"}
    assert client.post("/api/auth/register", json=body).status_code == 200
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_FAILS_PER_MIN", 2)
    creds = {"username": body["username"], "password": body["password"], "portal": "citizen"}
    assert [client.post("/api/auth/login", json=creds).status_code for _ in range(6)] == [200] * 6


def test_forwarded_header_does_not_give_a_new_bucket(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ANON_PER_MIN", 3)
    monkeypatch.delenv("TRUSTED_PROXY_COUNT", raising=False)
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "")
    codes = [hit(client, {"X-Forwarded-For": f"203.0.113.{i}"}) for i in range(5)]
    assert codes == [200] * 3 + [429] * 2
    pytest.importorskip("fcntl", reason="gunicorn requires POSIX fcntl")
    from app.core.workers import QuietUvicornWorker
    assert QuietUvicornWorker.CONFIG_KWARGS["proxy_headers"] is False


# ---- email codes on a shared network ----
@pytest.fixture
def codes(monkeypatch):
    """Sends to memory; returns {address: last code}."""
    sent = {}
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "memory")
    monkeypatch.setattr(email_sender, "send_code", lambda to, code, language="en": sent.__setitem__(to, code))
    return sent


def officers(n, prefix):
    """Staff accounts with a verified email, each with a fresh sign-in code pending."""
    db = SessionLocal()
    try:
        out = []
        for i in range(n):
            u = User(username=f"{prefix}_{i}", password_hash="-", full_name="Room Officer", role="JUNIOR",
                     department_id="D001")
            db.add(u)
            db.commit()
            row = email_otp.set_trusted_email(db, u, f"{prefix}_{i}@example.org", "ADMIN")
            db.commit()
            email_otp.issue(db, email_otp.STAFF_LOGIN, u, row.email)
            out.append((row.email, email_otp.create_mfa_token(u, "junior")))
        return out
    finally:
        db.close()


def wrong(code):
    return f"{(int(code) + 1) % 10 ** 6:06d}"


def verify(client, mfa, code):
    return client.post("/api/auth/login/verify", json={"mfa_token": mfa, "code": code, "portal": "junior"}).status_code


def test_fifty_staff_finish_sign_in_from_one_ip(client, codes):
    for i, (email, mfa) in enumerate(officers(50, "otp_room")):
        if i % 7 == 0:                                        # 8 of 50 mistype once
            assert verify(client, mfa, wrong(codes[email])) == 400
        assert verify(client, mfa, codes[email]) == 200


def test_many_accounts_give_no_extra_guesses(client, codes):
    got = [verify(client, mfa, wrong(codes[email])) for email, mfa in officers(15, "otp_spray")]
    assert got == [400] * 10 + [429] * 5


def test_one_account_is_limited_without_using_up_the_ip(client, codes, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_OTP_IP_PER_MIN", 25)
    (_, abuser), (email, other) = officers(2, "otp_one")
    got = [client.post("/api/auth/login/resend", json={"mfa_token": abuser, "portal": "junior"}).status_code for _ in range(40)]
    assert got[-1] == 429
    assert verify(client, other, codes[email]) == 200


def test_forged_sign_in_tokens_share_the_ip_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_OTP_IP_PER_MIN", 5)
    got = [verify(client, jwt.encode({"sub": str(i), "typ": "mfa"}, "k" * 40, algorithm="HS256"), "000000")
           for i in range(8)]
    assert got == [401] * 5 + [429] * 3
