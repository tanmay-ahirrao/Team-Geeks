"""Sign-up hashes the new password once; it must not hash it again to look for demo passwords."""
import hashlib
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.demo import DEMO_PASSWORDS
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _register(client, password):
    r = client.post("/api/auth/register", json={"username": f"h_{uuid.uuid4().hex[:10]}", "password": password})
    assert r.status_code == 200, r.text
    return jwt.decode(r.json()["access_token"], settings.SECRET_KEY, algorithms=["HS256"])


def test_register_runs_one_password_hash(client, monkeypatch):
    calls, real = [], hashlib.pbkdf2_hmac
    monkeypatch.setattr(hashlib, "pbkdf2_hmac", lambda *a, **k: calls.append(1) or real(*a, **k))
    claims = _register(client, "Pw-" + uuid.uuid4().hex)
    assert len(calls) == 1
    assert claims["demo"] is False


def test_demo_password_sign_up_is_still_marked_in_demo_mode(client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    monkeypatch.setattr(settings, "ENV", "dev")
    assert _register(client, DEMO_PASSWORDS[2])["demo"] is True
