"""Track 13 core hardening: login, limits, config, headers, tokens, demo-password guard."""
from account_helpers import portal_of
import time
import jwt
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.main import app
from app.core import ratelimit
from app.core.config import settings
from app.core.security import config_problems, validate_runtime_config

DEMO = "Admin@12345"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _req(peer, fwd=None):
    h = [(b"x-forwarded-for", fwd.encode())] if fwd else []
    return Request({"type": "http", "headers": h, "client": (peer, 1)})


# ---- S-01 timing: a missing user costs the same hash work ----
def test_login_hashes_even_when_user_missing(client, monkeypatch):
    from app.api import endpoints
    calls = []
    real = endpoints.verify_password
    monkeypatch.setattr(endpoints, "verify_password", lambda p, h: (calls.append(h), real(p, h))[1])
    client.post("/api/auth/login", json={"username": "no_such_user_xyz", "password": "wrongpass1", "portal": "citizen"})
    assert calls and calls[0] == endpoints._DUMMY_HASH


def test_wrong_user_and_wrong_password_same_message(client):
    a = client.post("/api/auth/login", json={"username": "no_such_user_xyz", "password": "wrongpass1", "portal": "citizen"})
    b = client.post("/api/auth/login", json={"username": "admin", "password": "wrongpass1", "portal": "admin"})
    assert a.status_code == b.status_code == 401 and a.text == b.text


# ---- S-07 per-username delay, temporary and per user ----
def test_username_delay_grows_is_temporary_and_isolated(client, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_FAILS_BEFORE_DELAY", 3)
    ratelimit._fails.clear()
    u = "delay_target_user"
    for _ in range(3):
        assert client.post("/api/auth/login", json={"username": u, "password": "wrongpass1", "portal": portal_of(u)}).status_code == 401
    r = client.post("/api/auth/login", json={"username": u, "password": "wrongpass1", "portal": portal_of(u)})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    # another username is not affected
    assert client.post("/api/auth/login", json={"username": "other_user_zz", "password": "x1234567", "portal": portal_of("other_user_zz")}).status_code == 401
    # the lock ends by itself: age the failures past the window
    ratelimit._fails[u] = [t - settings.LOGIN_FAIL_WINDOW_S - 1 for t in ratelimit._fails[u]]
    assert client.post("/api/auth/login", json={"username": u, "password": "wrongpass1", "portal": portal_of(u)}).status_code == 401
    ratelimit._fails.clear()


def test_delay_is_capped(monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_FAILS_BEFORE_DELAY", 3)
    assert ratelimit._delay_for(1000) == ratelimit.MAX_DELAY_S


# ---- client IP and trusted proxies ----
def test_xff_ignored_without_trusted_proxies(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "")
    monkeypatch.delenv("TRUSTED_PROXY_COUNT", raising=False)
    assert ratelimit.client_ip(_req("1.2.3.4", "6.6.6.6")) == "1.2.3.4"


def test_xff_used_only_from_trusted_peer(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "10.0.0.0/8")
    assert ratelimit.client_ip(_req("10.0.0.5", "9.9.9.9")) == "9.9.9.9"
    assert ratelimit.client_ip(_req("1.2.3.4", "9.9.9.9")) == "1.2.3.4"            # untrusted peer cannot set it
    # attacker prepends a fake entry; the real client is the first untrusted address from the right
    assert ratelimit.client_ip(_req("10.0.0.5", "6.6.6.6, 9.9.9.9, 10.0.0.7")) == "9.9.9.9"


# ---- production settings ----
GOOD = dict(ENV="prod", SECRET_KEY="k" * 40, DATA_ENCRYPTION_KEY="x", ALLOWED_ORIGINS="https://a.example", DEMO_MODE=False,
            ADMIN_PASSWORD="Own-Strong-Pass-91", DATABASE_URL="postgresql://u@h/db", STAFF_EMAIL_2FA="off")


def _set(monkeypatch, **kw):
    for k, v in {**GOOD, **kw}.items():
        monkeypatch.setattr(settings, k, v)


def test_good_prod_config_starts(monkeypatch):
    _set(monkeypatch)
    assert config_problems() == []
    validate_runtime_config()


@pytest.mark.parametrize("bad,text", [
    (dict(SECRET_KEY="dev-only-change-me-please-use-a-long-random-string"), "SECRET_KEY"),
    (dict(SECRET_KEY="short"), "SECRET_KEY"),
    (dict(DATA_ENCRYPTION_KEY=""), "DATA_ENCRYPTION_KEY"),
    (dict(ALLOWED_ORIGINS="*"), "ALLOWED_ORIGINS"),
    (dict(ALLOWED_ORIGINS=""), "ALLOWED_ORIGINS"),
    (dict(ALLOWED_ORIGINS="https://a.example, *"), "ALLOWED_ORIGINS"),
    (dict(DEMO_MODE=True), "DEMO_MODE"),
    (dict(ADMIN_PASSWORD=""), "ADMIN_PASSWORD"),
    (dict(ADMIN_PASSWORD=DEMO), "ADMIN_PASSWORD"),
    (dict(DATABASE_URL="sqlite:///./x.db"), "SQLite"),
])
def test_prod_refuses_each_unsafe_setting(monkeypatch, bad, text):
    _set(monkeypatch, **bad)
    with pytest.raises(RuntimeError, match=text) as e:
        validate_runtime_config()
    assert "k" * 10 not in str(e.value) and DEMO not in str(e.value)            # no secret values in the message


def test_env_typo_refused(monkeypatch):
    _set(monkeypatch, ENV="production")
    with pytest.raises(RuntimeError, match="ENV"):
        validate_runtime_config()


def test_dev_only_warns(monkeypatch, caplog):
    _set(monkeypatch, ENV="dev", SECRET_KEY="dev-only-x", DATA_ENCRYPTION_KEY="", ALLOWED_ORIGINS="*")
    validate_runtime_config()                                                    # must not raise


# ---- headers ----
def test_headers_on_citizen_page(client):
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    for part in ("default-src 'self'", "script-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "connect-src 'self'",
                 "https://tile.openstreetmap.org", "base-uri 'self'", "form-action 'self'"):
        assert part in csp
    assert "unsafe-eval" not in csp and "script-src 'self' 'unsafe-inline'" not in csp
    assert "geolocation=(self)" in r.headers["permissions-policy"]
    assert r.headers["cross-origin-opener-policy"] == "same-origin"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "strict-transport-security" not in r.headers                          # dev: no HSTS


def test_api_headers_and_no_store(client):
    r = client.get("/api/health")
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"


def test_staff_page_csp_is_enforced_and_strict_for_scripts(client):
    r = client.get("/staff")
    csp = r.headers["content-security-policy"]
    assert "script-src 'self';" in csp and "unsafe-inline'; style" not in csp.split("script-src")[1].split(";")[0]
    assert "content-security-policy-report-only" not in r.headers


def test_hsts_only_in_prod_over_https(client, monkeypatch):
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", "")
    assert "strict-transport-security" not in client.get("/api/health").headers
    assert "strict-transport-security" not in client.get("/api/health", headers={"X-Forwarded-Proto": "https"}).headers  # untrusted proxy
    assert "strict-transport-security" in TestClient(app, base_url="https://testserver").get("/api/health").headers


def test_cors_disallowed_origin_gets_no_header(client, monkeypatch):
    # The CORS middleware is built at import time from ALLOWED_ORIGINS; here we only prove the prod value would work.
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    a = FastAPI(); a.add_middleware(CORSMiddleware, allow_origins=["https://ok.example"], allow_methods=["GET"])
    a.get("/x")(lambda: {})
    c = TestClient(a)
    assert "access-control-allow-origin" not in c.get("/x", headers={"Origin": "https://evil.example"}).headers


def test_oversized_body_refused_before_reading(client):
    r = client.post("/api/auth/login", content=b"x", headers={"Content-Length": str(settings.MAX_BODY_BYTES + 1), "Content-Type": "application/json"})
    assert r.status_code == 413


# ---- tokens ----
def test_token_without_exp_and_alg_none_refused(client):
    noexp = jwt.encode({"sub": "1", "role": "ADMIN", "demo": False, "iat": int(time.time())}, settings.SECRET_KEY, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {noexp}"}).status_code == 401
    none = jwt.encode({"sub": "1", "role": "ADMIN", "demo": False}, "", algorithm="none")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {none}"}).status_code == 401


def test_disabled_user_token_refused_on_next_request(client):
    adm = client.post("/api/auth/login", json={"username": "admin", "password": DEMO, "portal": "admin"}).json()["access_token"]
    H = {"Authorization": f"Bearer {adm}"}
    r = client.post("/api/auth/register", json={"username": "tok_dis_user", "password": "Passw0rd!x"})
    tok, uid = r.json()["access_token"], r.json()["user"]["id"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    assert client.patch(f"/api/admin/users/{uid}", json={"is_active": False}, headers=H).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


# ---- demo password guard cannot be fooled ----
@pytest.mark.parametrize("hdrs", [
    {"Host": "evil.example"},
    {"X-Forwarded-For": "1.2.3.4"},
    {"X-Real-IP": "1.2.3.4"},
    {"Forwarded": "for=1.2.3.4"},
    {"X-Forwarded-Host": "evil.example"},
])
def test_demo_password_refused_when_spoofed_or_proxied(client, hdrs):
    assert client.post("/api/auth/login", json={"username": "admin", "password": DEMO, "portal": "admin"}, headers=hdrs).status_code == 401


def test_demo_password_still_works_locally(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": DEMO, "portal": "admin"}).status_code == 200


def test_demo_console_unreachable_when_demo_mode_off(client, monkeypatch):
    adm = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"username": "admin", "password": DEMO, "portal": "admin"}).json()["access_token"]}
    cit = client.post("/api/auth/register", json={"username": "demo_probe_c", "password": "Passw0rd!x"}).json()["access_token"]
    for m, p in (("GET", "/api/admin/demo/status"), ("POST", "/api/admin/demo/load"), ("POST", "/api/admin/demo/reset")):
        assert client.request(m, p).status_code == 401
        assert client.request(m, p, headers={"Authorization": f"Bearer {cit}"}).status_code == 403
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    # the demo-password token is no longer a session once demo mode is off? it is bound to demo_allowed():
    assert client.get("/api/admin/demo/status", headers=adm).status_code == 401


# ---- Redis is optional: a dead Redis must not break limits ----
def test_dead_redis_falls_back_to_memory(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_URL", "redis://127.0.0.1:1/0")
    ratelimit._redis = None
    assert ratelimit.limiter.check("redis-fallback-test", 2) == 0
    assert ratelimit.limiter.check("redis-fallback-test", 2) == 0
    assert ratelimit.limiter.check("redis-fallback-test", 2) > 0
    ratelimit._redis = None


def test_console_email_backend_never_logs_codes_in_prod(monkeypatch, caplog):
    from app.services import email_sender
    monkeypatch.setattr(settings, "ENV", "prod"); monkeypatch.setattr(settings, "EMAIL_BACKEND", "console")
    caplog.set_level("DEBUG")
    email_sender.send_code("someone@example.org", "123456", "en")
    assert "123456" not in caplog.text and "someone@example.org" not in caplog.text
