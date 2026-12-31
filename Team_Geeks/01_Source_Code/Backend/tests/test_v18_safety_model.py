"""Model safety screen: adds caution only, and failure leaves the keyword result."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import safety_model
from app.services.sarvam import PlannerUnavailable, sarvam_client

UNKNOWN = "The man next door has started timing when I bathe"


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def model(monkeypatch):
    calls = []

    def use(reply):
        def fake(messages, **kw):
            calls.append(messages[-1]["content"])
            if isinstance(reply, Exception):
                raise reply
            return reply
        monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
        from app.core.config import settings
        monkeypatch.setattr(settings, "SAFETY_MODEL_CHECK", True)   # the screen is now opt-in (off by default)
        monkeypatch.setattr(sarvam_client, "chat_completion_strict", fake)
        # keep every other model path offline
        monkeypatch.setattr(sarvam_client, "chat_completion", lambda m, **k: sarvam_client._mock_chat_completion(m))
        return calls
    return use


def _file(client, text, locality):
    tok = client.post("/api/auth/login", json={"username": "citizen", "password": "Citizen@12345", "portal": "citizen"}).json()["access_token"]
    r = client.post("/api/grievances/submit", headers={"Authorization": f"Bearer {tok}"},
                    data={"description": text, "taluka": "Nanded", "locality": locality, "consent": "true"})
    from tests.sync_helper import process_submitted
    return process_submitted(r.json())


def test_model_can_hold_what_keywords_miss(client, model):
    model('{"category": "C017", "priority": "LOW"}')
    r = _file(client, UNKNOWN, "Model Area One")
    assert (r["priority"], r["category"]["category_id"], r["decision"]["verdict"]) == ("L6", "C017", "SENSITIVE_HOLD")


def test_model_cannot_lower_a_keyword_hold(client, model):
    calls = model('{"category": null, "priority": "LOW"}')
    r = _file(client, "My husband beats me every night", "Model Area Two")
    assert r["priority"] == "L6" and r["decision"]["verdict"] == "SENSITIVE_HOLD"
    assert not any("husband" in c for c in calls)          # already held: never sent


@pytest.mark.parametrize("reply", [PlannerUnavailable("timeout"), "", "not json", None])
def test_model_failure_is_silent(model, reply):
    model(reply)
    assert safety_model.check(UNKNOWN) is None
