"""A recording fake stands in for Sarvam. No request may contain a sensitive or identity-hidden complaint."""
import json
import uuid

import pytest
import requests
from fastapi.testclient import TestClient

from app.db.session import init_db
from app.main import app
from app.services.safety_guard import may_send_to_ai
from app.services.sarvam import sarvam_client
from app.worker import run_once

CASES = [
    "Some boys tease college girls near the bus stand every evening",
    "रेशन कार्ड मंजूर करण्यासाठी कर्मचारी लाच मागत आहे",
    "My father beats my little sister with a stick",
    "पड़ोस का आदमी रोज मेरी बहन का पीछा करता है",
    "My husband's family locks me in the room and does not give me food",
    "office wala sahab file aage badhane ke liye chai paani maang raha hai",
]


@pytest.fixture
def sent(monkeypatch):
    calls = []

    class Reply:
        status_code, ok, headers = 200, True, {}

        def raise_for_status(self): pass

        def json(self):
            return {"choices": [{"message": {"content": "{}"}}], "translated_text": "x", "audios": ["eA=="]}

    def fake(*a, **k):
        calls.append(json.dumps(k.get("json") or k.get("data") or {}, ensure_ascii=False))
        return Reply()

    monkeypatch.setattr(requests, "post", fake)
    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **k: fake(*a, **k))
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    return calls


@pytest.mark.parametrize("text", CASES)
def test_no_route_sends_the_text(sent, text):
    init_db()
    marker = " ".join(text.split()[:4])
    with TestClient(app) as c:
        token = c.post("/api/auth/register", json={"username": f"s_{uuid.uuid4().hex[:8]}",
                                                   "password": "Passw0rd!xyz"}).json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        c.post("/api/intake/chat", headers=h, json={"message": text, "history": [], "language": "en"})
        c.post("/api/intake/enhance", headers=h, json={"text": text, "language": "en"})
        assert c.post("/api/translate", headers=h, json={"text": text, "source": "en", "target": "hi"}).status_code != 200
        assert c.post("/api/tts", headers=h, json={"text": text, "language": "en"}).status_code != 200
        assert c.post("/api/grievances/submit", headers=h, data={"description": text, "taluka": "Loha"}).status_code == 200
        while run_once():
            pass
    assert not [s for s in sent if marker in s]


def test_ordinary_complaints_still_use_ai():
    assert may_send_to_ai("No water supply in our lane for two days", "हमारी गली में कचरा पड़ा है")
