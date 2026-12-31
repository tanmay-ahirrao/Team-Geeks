"""Voice error codes (stable machine codes, no provider text), TTS request compatibility and config warnings."""
import base64
import uuid
import pytest
import requests
from fastapi.testclient import TestClient
from app.main import app
from app.services import tts
from app.services.sarvam import sarvam_client
from app.core.config import settings

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 64


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _h(client):
    r = client.post("/api/auth/register", json={"username": f"vc_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "V"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


class _R:
    def __init__(self, code, body): self.status_code, self._b, self.text = code, body, str(body)
    def json(self): return self._b


def _voice(client, h, blob=WEBM):
    return client.post("/api/intake/voice", headers=h, files={"file": ("v.webm", blob, "audio/webm")})


def test_stt_error_codes(client, monkeypatch):
    h = _h(client)
    monkeypatch.setattr(sarvam_client, "api_key", "")
    r = _voice(client, h); assert r.status_code == 503 and r.json()["code"] == "voice_not_configured"
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    r = client.post("/api/intake/voice", headers=h, files={"file": ("a.wav", b"<html>not audio</html>", "audio/wav")})
    assert r.status_code == 415 and r.json()["code"] == "unsupported_audio"
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(200, {"transcript": "  "}))
    r = _voice(client, h); assert r.status_code == 422 and r.json()["code"] == "audio_too_short"
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(500, {"error": "SECRET provider text"}))
    r = _voice(client, h); assert r.json()["code"] == "voice_unavailable" and "SECRET" not in r.text


def test_tts_error_codes_have_no_provider_text(client, monkeypatch):
    h = _h(client)
    monkeypatch.setattr(sarvam_client, "api_key", "")
    r = client.post("/api/tts", headers=h, json={"text": "hello", "language": "en"})
    assert r.status_code == 503 and r.json()["code"] == "voice_not_configured"
    r = client.post("/api/tts", headers=h, json={"text": "hello", "language": "fr"})
    assert r.status_code == 422 and r.json()["code"] == "unsupported_language"
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(500, {"error": "SECRET"}))
    r = client.post("/api/tts", headers=h, json={"text": "hello", "language": "en"})
    assert r.json()["code"] == "voice_unavailable" and "SECRET" not in r.text


def test_tts_retries_with_legacy_field_name_once(monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    bodies = []
    def fake(url, headers=None, json=None, timeout=None):
        bodies.append(json)
        return _R(422, {}) if len(bodies) == 1 else _R(200, {"audios": [base64.b64encode(b"RIFF" + b"\0" * 300).decode()]})
    monkeypatch.setattr(requests, "post", fake)
    assert tts.synthesize("hello there", "en").startswith(b"RIFF")
    assert "language_code" in bodies[0] and "target_language_code" not in bodies[0]
    assert "target_language_code" in bodies[1] and "language_code" not in bodies[1] and len(bodies) == 2


def test_tts_config_warning(monkeypatch):
    monkeypatch.setattr(settings, "SARVAM_TTS_MODEL", "bulbul:v3")
    monkeypatch.setattr(settings, "SARVAM_TTS_SPEAKER", "anushka")
    assert "not valid" in (tts.tts_config_warning() or "")
    monkeypatch.setattr(settings, "SARVAM_TTS_SPEAKER", "shubh")
    assert tts.tts_config_warning() is None
    monkeypatch.setattr(settings, "SARVAM_TTS_MODEL", "bulbul:v2")
    monkeypatch.setattr(settings, "SARVAM_TTS_SPEAKER", "anushka")
    assert tts.tts_config_warning() is None


def test_admin_diagnostics_shape_and_privacy(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "super-secret-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(500, {"error": "provider text"}))
    h = _h(client)
    _voice(client, h)                                   # records an STT failure
    adm = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()["access_token"]
    r = client.get("/api/admin/diagnostics", headers={"Authorization": f"Bearer {adm}"})
    assert r.status_code == 200
    j = r.json()
    assert j["sarvam"]["key_configured"] is True and j["sarvam"]["tts_model"] == settings.SARVAM_TTS_MODEL
    assert j["last_failures"]["stt"]["code"] == "voice_unavailable"
    assert "super-secret" not in r.text and "provider text" not in r.text and "sqlite:" not in r.text
    assert client.get("/api/admin/diagnostics", headers=h).status_code == 403
