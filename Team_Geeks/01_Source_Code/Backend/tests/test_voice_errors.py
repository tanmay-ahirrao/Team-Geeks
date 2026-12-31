"""Voice (TTS + STT) request format and non-blocking, translated-friendly error codes (v10)."""
import base64
import uuid
import pytest
import requests
from fastapi.testclient import TestClient
from app.main import app
from app.services.sarvam import sarvam_client


class _R:
    def __init__(self, status, body):
        self.status_code, self._b, self.text = status, body, str(body)

    def json(self):
        return self._b


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _user(client):
    r = client.post("/api/auth/register", json={"username": f"vo_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_tts_request_uses_the_current_sarvam_format(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, body=json)
        return _R(200, {"audios": [base64.b64encode(b"RIFF" + b"\0" * 300).decode()]})
    monkeypatch.setattr(requests, "post", fake_post)
    r = client.post("/api/tts", headers=_user(client), json={"text": "तुमची तक्रार नोंदवली आहे", "language": "mr"})
    assert r.status_code == 200 and len(r.content) > 100
    assert seen["url"].endswith("/text-to-speech")
    assert seen["headers"]["api-subscription-key"] == "test-key-123456"
    b = seen["body"]
    assert "text" in b and "inputs" not in b                      # the old v2 format is gone
    assert b["model"] == "bulbul:v3" and b["speaker"] == "shubh"
    assert b["language_code"] == "mr-IN" and "target_language_code" not in b   # current field name first


def test_tts_falls_back_to_the_older_language_field_name(client, monkeypatch):
    """Sarvam's docs show both `language_code` and the older `target_language_code`; we try the current name, then the old one once."""
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    bodies = []

    def fake_post(url, headers=None, json=None, timeout=None):
        bodies.append(json)
        return _R(422, {}) if len(bodies) == 1 else _R(200, {"audios": [base64.b64encode(b"RIFF" + b"\0" * 300).decode()]})
    monkeypatch.setattr(requests, "post", fake_post)
    r = client.post("/api/tts", headers=_user(client), json={"text": "hello there", "language": "en"})
    assert r.status_code == 200 and len(bodies) == 2
    assert "language_code" in bodies[0] and "target_language_code" in bodies[1] and "language_code" not in bodies[1]


@pytest.mark.parametrize("status,expected", [(500, "voice_unavailable"), (401, "voice_unavailable"), (429, "voice_unavailable")])
def test_tts_failures_return_short_codes_never_provider_text(client, monkeypatch, status, expected):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(status, {"error": "SECRET provider message with details"}))
    monkeypatch.delenv("DEBUG_VOICE", raising=False)
    r = client.post("/api/tts", headers=_user(client), json={"text": "hello", "language": "en"})
    assert r.status_code in (502, 503)
    assert r.json()["code"] == expected
    assert "SECRET" not in r.text and "debug" not in r.json()


def test_tts_not_configured_and_unsupported_language_codes(client, monkeypatch):
    h = _user(client)
    monkeypatch.setattr(sarvam_client, "api_key", "")
    assert client.post("/api/tts", headers=h, json={"text": "hello", "language": "en"}).json()["code"] == "voice_not_configured"
    assert client.post("/api/tts", headers=h, json={"text": "hello", "language": "fr"}).json()["code"] == "unsupported_language"


def test_debug_field_appears_only_when_debug_voice_is_on(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(400, {}))
    h = _user(client)
    monkeypatch.delenv("DEBUG_VOICE", raising=False)
    assert "debug" not in client.post("/api/tts", headers=h, json={"text": "hi", "language": "en"}).json()
    monkeypatch.setenv("DEBUG_VOICE", "1")
    d = client.post("/api/tts", headers=h, json={"text": "hi", "language": "en"}).json()
    assert "status=400" in d["debug"] and "bulbul:v3" in d["debug"]          # status and model only, never text


def test_stt_errors_are_short_codes(client, monkeypatch):
    h = _user(client)
    monkeypatch.setattr(sarvam_client, "api_key", "")
    wav = b"RIFF" + b"\0\0\0\0" + b"WAVEfmt " + b"\0" * 200
    r = client.post("/api/intake/voice", headers=h, files={"file": ("a.wav", wav, "audio/wav")})
    assert r.status_code in (422, 503) and r.json()["code"] in ("voice_not_configured", "unsupported_audio", "audio_too_short")
    r = client.post("/api/intake/voice", headers=h, files={"file": ("a.bin", b"not audio at all", "application/octet-stream")})
    assert r.json()["code"] == "unsupported_audio"
