"""Track 3: self-harm statements are held for a human, urgently, with a helpline notice."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.db.models import Grievance, WorkOrder
from app.db.session import SessionLocal
from app.main import app
from app.services.safety_guard import may_send_to_ai, safety_guard
from app.services.self_harm import is_self_harm
from app.services.sarvam import sarvam_client
from app.worker import run_once

SELF_HARM = [
    "I feel like ending my life because my scholarship has not come",
    "मेरी छात्रवृत्ति नहीं आई, मैं आत्महत्या करना चाहता हूँ",
    "माझी पेन्शन बंद झाली आहे, आता जगावंसं वाटत नाही",
    "mera paisa nahi aaya, ab marne ka man karta hai",
    "I want to die, which department handles scholarships?",
]
HARMLESS = [
    "The plants in the public garden are dying because there is no water",
    "My scholarship has not come for three months",
    "The street light near my house is dead",
    "I do not want to live in a house with a leaking roof, please repair it",
    "रस्त्यावरील झाडे मरत आहेत, पाणी द्या",
]


@pytest.fixture()
def client():
    with TestClient(app) as c:
        name = "sh_" + uuid.uuid4().hex[:8]
        token = c.post("/api/auth/register", json={"username": name, "password": "Passw0rd!x", "full_name": "T"}).json()["access_token"]
        c.headers["Authorization"] = "Bearer " + token
        yield c


@pytest.mark.parametrize("text", SELF_HARM)
def test_self_harm_is_held_urgently_and_never_sent_out(client, monkeypatch, text):
    sent = []
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: sent.append(a) or "{}")
    res = client.post("/api/grievances/submit", data={"description": text}).json()
    assert "14416" in res["safety_notice"] and "112" in res["safety_notice"]
    assert res["status_message"] == res["safety_notice"]
    while run_once():
        pass
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=res["reference_no"]).one()
    assert (g.status, g.policy_verdict, g.identity_mask, g.priority) == ("SENSITIVE_HOLD", "SENSITIVE_HOLD", True, "L6")
    assert db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no, WorkOrder.status == "COMPLETED").count() == 0
    db.close()
    assert not may_send_to_ai(text) and sent == []
    assert "14416" in client.get("/api/grievances/" + res["reference_no"]).json()["safety_notice"]


@pytest.mark.parametrize("text", SELF_HARM)
def test_chat_shows_the_notice_and_keeps_it_for_later_turns(client, monkeypatch, text):
    sent = []
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: sent.append(a) or "{}")
    first = client.post("/api/intake/chat", json={"message": text}).json()
    assert "14416" in first["assistant_reply"]
    later = client.post("/api/intake/chat", json={"message": "Shivaji Nagar, Nanded",
                                                  "conversation_history": [{"role": "user", "content": text}]}).json()
    assert "14416" in later["assistant_reply"] and sent == []


@pytest.mark.parametrize("text", HARMLESS)
def test_look_alikes_get_no_notice(text):
    assert not is_self_harm(text)
    assert safety_guard.inspect(text).detected_concept != "Possible self-harm risk"
