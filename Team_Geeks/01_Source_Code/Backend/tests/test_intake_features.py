"""Phase 4 tests: Multilingual voice/text intake (Feature A)."""
import uuid
import requests
from fastapi.testclient import TestClient

from app.main import app
from app.db.session import SessionLocal, init_db
from app.services.intake_agent import IntakeAgent
from app.services.sarvam import sarvam_client

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 64


def _h(client: TestClient):
    r = client.post("/api/auth/register", json={
        "username": f"in_{uuid.uuid4().hex[:8]}",
        "password": "Passw0rd!x",
        "full_name": "IntakeTester",
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_ai_mode_fallback_visible_when_no_key(monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    with TestClient(app) as c:
        r = c.post("/api/intake/chat", headers=_h(c), json={
            "message": "Pothole on Vazirabad road Nanded",
            "conversation_history": [],
        })
        assert r.status_code == 200
        assert r.json()["ai_mode"] == "fallback"


def test_voice_returns_needs_confirmation_before_intake(monkeypatch):
    class _Resp:
        status_code = 200
        text = "ok"
        def json(self):
            return {"transcript": "Rastyavar khadde aahet Vazirabad Nanded", "language_code": "mr-IN"}

    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Resp())
    with TestClient(app) as c:
        r = c.post(
            "/api/intake/voice",
            headers=_h(c),
            data={"conversation_history": "[]"},
            files={"file": ("voice.webm", WEBM, "audio/webm")},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["action_required"] == "TRANSCRIPT_CONFIRMATION"
        assert body["transcription"]["needs_confirmation"] is True
        assert body["transcription"]["transcript"] == "Rastyavar khadde aahet Vazirabad Nanded"


def test_multi_issue_prompts_citizen_to_pick_one():
    init_db()
    db = SessionLocal()
    try:
        agent = IntakeAgent()
        res = agent.process_turn(
            [],
            "Potholes on Vazirabad road and also garbage is not collected",
            db,
        )
        assert res["draft"]["is_multi_issue"] is True
        assert res["action_required"] == "FOLLOWUP"
    finally:
        db.close()


def test_pii_phone_and_aadhaar_scrubbed_before_llm():
    init_db()
    db = SessionLocal()
    seen_msgs = []

    class _CaptureSarvam:
        chat_model = "capture"
        last_ai_mode = "live"
        def chat_completion(self, messages, temperature=0.2, max_tokens=500):
            seen_msgs.extend(messages)
            return (
                '{"category_id": "C001", "category_confidence": 0.9, '
                '"description": "Pothole", "normalized_english": "pothole", '
                '"taluka": "Nanded", "locality": "Vazirabad", "urgency": "MEDIUM", '
                '"missing_details": [], "followup_question": null, "language": "English", '
                '"is_ready_for_confirmation": true}'
            )

    try:
        agent = IntakeAgent(sarvam=_CaptureSarvam())
        agent.process_turn([], "Call me on 9876543210, my Aadhaar is 1234 5678 9012 for pothole", db)
        user_content = seen_msgs[-1]["content"]
        assert "9876543210" not in user_content
        assert "1234 5678 9012" not in user_content
    finally:
        db.close()
