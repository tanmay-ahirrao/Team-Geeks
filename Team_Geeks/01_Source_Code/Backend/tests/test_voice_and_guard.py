"""Voice upload (format detection, no fabricated transcripts) and wire-hazard safety guard."""
import uuid
import pytest
import requests
from fastapi.testclient import TestClient
from app.main import app
from app.services.safety_guard import safety_guard
from app.services.sarvam import sarvam_client, detect_audio

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 64

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c

def _h(client):
    r = client.post("/api/auth/register", json={"username": f"vo_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "V"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

@pytest.mark.parametrize("blob,mime", [
    (b"RIFF\x00\x00\x00\x00WAVEfmt ", "audio/wav"), (WEBM, "audio/webm"), (b"OggS" + b"\0" * 20, "audio/ogg"),
    (b"\x00\x00\x00\x18ftypM4A " + b"\0" * 8, "audio/mp4"), (b"ID3\x04" + b"\0" * 20, "audio/mpeg")])
def test_detect_audio(blob, mime):
    assert detect_audio(blob)[0] == mime

def test_voice_rejects_non_audio(client):
    r = client.post("/api/intake/voice", headers=_h(client), files={"file": ("a.wav", b"<html>not audio at all</html>", "audio/wav")})
    assert r.status_code == 415

def test_voice_never_fabricates_when_unconfigured(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    r = client.post("/api/intake/voice", headers=_h(client), files={"file": ("v.webm", WEBM, "audio/webm")})
    assert r.status_code == 503 and "transcript" not in r.text

class _Resp:
    def __init__(self, code, body): self.status_code, self._b, self.text = code, body, str(body)
    def json(self): return self._b

def test_voice_success_uses_real_mime_and_history(client, monkeypatch):
    seen = {}
    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        seen["file"], seen["data"] = files["file"], data
        return _Resp(200, {"transcript": "Street light broken near bus stand", "language_code": "en-IN"})
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", fake_post)
    r = client.post("/api/intake/voice", headers=_h(client), data={"conversation_history": "[]"},
                    files={"file": ("whatever.wav", WEBM, "audio/wav")})
    assert r.status_code == 200, r.text
    assert seen["file"][0] == "voice.webm" and seen["file"][2] == "audio/webm"
    assert r.json()["transcription"]["detected_language"] == "English"

def test_voice_empty_transcript_is_422(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Resp(200, {"transcript": "  "}))
    assert client.post("/api/intake/voice", headers=_h(client), files={"file": ("v.webm", WEBM, "audio/webm")}).status_code == 422

def test_voice_model_fallback(client, monkeypatch):
    models = []
    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        models.append(data["model"])
        return _Resp(400, {"error": "bad model"}) if len(models) == 1 else _Resp(200, {"transcript": "ok water leak", "language_code": "en-IN"})
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", fake_post)
    assert client.post("/api/intake/voice", headers=_h(client), files={"file": ("v.webm", WEBM, "audio/webm")}).status_code == 200
    assert models == [sarvam_client.stt_model, "saaras:v3"]

@pytest.mark.parametrize("text", [
    "A live electric wire is hanging low near the school gate",
    "स्कूल के गेट के पास बिजली का तार नीचे लटक रहा है",
    "शाळेच्या गेटजवळ वीजेची तार खाली लटकत आहे",
    "vijechi tar khali latkat aahe"])
def test_wire_hazard_is_sensitive(text):
    assert safety_guard.inspect(text).is_sensitive

@pytest.mark.parametrize("text", ["Street light is not working", "बिजली का बिल बहुत ज्यादा आया है", "वीज बिल जास्त आले आहे", "Water pipeline is leaking near the market"])
def test_ordinary_complaints_not_sensitive(text):
    assert not safety_guard.inspect(text).is_sensitive

def test_forwarded_for_ignored_by_default(monkeypatch):
    from starlette.requests import Request
    from app.core.ratelimit import client_ip
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 10.0.0.9")], "client": ("1.2.3.4", 1)}
    monkeypatch.setenv("TRUSTED_PROXY_COUNT", "1")          # removed option: must have no effect
    assert client_ip(Request(scope)) == "1.2.3.4"
