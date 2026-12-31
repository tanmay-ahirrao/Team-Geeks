"""Voice language hint (Marathi / Hindi / English) and citizen location (GPS pin) handling."""
import uuid
import pytest
import requests
from fastapi.testclient import TestClient
from app.main import app
from app.services import geo
from app.services.sarvam import sarvam_client, stt_language_code

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 64
NANDED = (19.1383, 77.3210)      # inside the district
PUNE = (18.5204, 73.8567)        # outside the district


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


_HDR = {}

def _citizen(client):
    """One citizen per module: registration is rate-limited (30/min), and these tests do not need distinct users."""
    if "h" not in _HDR:
        r = client.post("/api/auth/register", json={"username": f"vl_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "V"})
        assert r.status_code == 200, r.text
        _HDR["h"] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _HDR["h"]


def _admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


class _Resp:
    def __init__(self, code, body): self.status_code, self._b, self.text = code, body, str(body)
    def json(self): return self._b


# ---------------- voice: language hint ----------------
@pytest.mark.parametrize("ui,code", [("mr", "mr-IN"), ("hi", "hi-IN"), ("en", "en-IN"), ("Marathi", "mr-IN"), ("hi-IN", "hi-IN")])
def test_stt_language_code_mapping(ui, code):
    assert stt_language_code(ui) == code

@pytest.mark.parametrize("ui", [None, "", "auto", "klingon"])
def test_stt_language_code_unknown_means_autodetect(ui):
    assert stt_language_code(ui) is None

@pytest.mark.parametrize("ui,code,heard", [("mr", "mr-IN", "रस्त्यावर खड्डे आहेत"), ("hi", "hi-IN", "सड़क पर गड्ढे हैं"), ("en", "en-IN", "There are potholes on the road")])
def test_voice_sends_language_hint_to_sarvam(client, monkeypatch, ui, code, heard):
    seen = {}
    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        seen["data"] = dict(data)
        return _Resp(200, {"transcript": heard, "language_code": code})
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", fake_post)
    r = client.post("/api/intake/voice", headers=_citizen(client), data={"language": ui},
                    files={"file": ("v.webm", WEBM, "audio/webm")})
    assert r.status_code == 200, r.text
    assert seen["data"]["language_code"] == code
    t = r.json()["transcription"]
    assert t["transcript"] == heard and t["language_hint"] == code
    assert r.json()["action_required"] == "TRANSCRIPT_CONFIRMATION"

def test_voice_without_language_uses_autodetect(client, monkeypatch):
    seen = {}
    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        seen["data"] = dict(data)
        return _Resp(200, {"transcript": "water leak", "language_code": "en-IN"})
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", fake_post)
    assert client.post("/api/intake/voice", headers=_citizen(client), files={"file": ("v.webm", WEBM, "audio/webm")}).status_code == 200
    assert "language_code" not in seen["data"]

def test_voice_retries_without_hint_if_api_rejects_it(client, monkeypatch):
    calls = []
    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls.append(dict(data))
        return _Resp(400, {"error": "bad language_code"}) if "language_code" in data else _Resp(200, {"transcript": "पाणी नाही", "language_code": "mr-IN"})
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr(requests, "post", fake_post)
    r = client.post("/api/intake/voice", headers=_citizen(client), data={"language": "mr"}, files={"file": ("v.webm", WEBM, "audio/webm")})
    assert r.status_code == 200, r.text
    assert len(calls) == 2 and "language_code" in calls[0] and "language_code" not in calls[1]
    assert r.json()["transcription"]["language_hint"] is None


# ---------------- geo helpers ----------------
def test_taluka_from_address_uses_taluka_not_district():
    assert geo.taluka_from_address({"state_district": "Nanded district"}) is None      # district is NOT a taluka
    assert geo.taluka_from_address({"county": "Deglur taluka", "state_district": "Nanded district"}) == "Degloor"
    assert geo.taluka_from_address({"city": "Nanded"}) == "Nanded"
    assert geo.taluka_from_address({"county": "Umari"}) == "Umri"
    assert geo.taluka_from_address({"county": "Pune City"}) is None
    assert geo.taluka_from_address(None) is None

def test_locality_from_address():
    assert geo.locality_from_address({"suburb": "Vazirabad", "city": "Nanded"}) == "Vazirabad"
    assert geo.locality_from_address({}) is None

def test_coords_validation_and_district():
    assert geo.valid_coords(*NANDED) and not geo.valid_coords(0, 0) and not geo.valid_coords(95, 10) and not geo.valid_coords(None, 1)
    assert geo.in_district(*NANDED) and not geo.in_district(*PUNE)

def test_coarsen_is_about_a_kilometre():
    assert geo.coarsen(19.138312, 77.321011) == (19.14, 77.32)

def test_reverse_geocode_never_raises_and_does_not_cache_failures(monkeypatch):
    geo._cache.clear()
    def boom(*a, **k): raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests, "get", boom)
    assert geo.reverse_geocode(19.11, 77.31)["taluka"] is None
    assert not geo._cache
    ok = lambda *a, **k: _Resp(200, {"address": {"county": "Mudkhed taluka", "village": "Mudkhed"}})
    monkeypatch.setattr(requests, "get", ok)
    assert geo.reverse_geocode(19.11, 77.31)["taluka"] == "Mudkhed"
    monkeypatch.setattr(requests, "get", boom)            # served from cache now
    assert geo.reverse_geocode(19.11, 77.31)["taluka"] == "Mudkhed"


# ---------------- /api/geo/resolve ----------------
def test_resolve_requires_login(client):
    assert client.get("/api/geo/resolve", params={"lat": NANDED[0], "lon": NANDED[1]}).status_code == 401

def test_resolve_in_district(client, monkeypatch):
    monkeypatch.setattr(geo, "reverse_geocode", lambda la, lo: {"taluka": "Degloor", "locality": "Station Road", "source": "reverse_geocode"})
    r = client.get("/api/geo/resolve", params={"lat": NANDED[0], "lon": NANDED[1]}, headers=_citizen(client))
    assert r.status_code == 200 and r.json() == {"in_district": True, "taluka": "Degloor", "locality": "Station Road", "source": "reverse_geocode"}

def test_resolve_outside_district_makes_no_external_call(client, monkeypatch):
    def nope(*a): raise AssertionError("must not geocode a point outside the district")
    monkeypatch.setattr(geo, "reverse_geocode", nope)
    r = client.get("/api/geo/resolve", params={"lat": PUNE[0], "lon": PUNE[1]}, headers=_citizen(client))
    assert r.status_code == 200 and r.json()["in_district"] is False and r.json()["taluka"] is None

def test_resolve_rejects_bad_coordinates(client):
    assert client.get("/api/geo/resolve", params={"lat": 123, "lon": 5}, headers=_citizen(client)).status_code == 422


# ---------------- submit stores the pin ----------------
def _submit(client, h, text, **extra):
    d = {"description": text, "taluka": "Nanded", "locality": "Vazirabad"}
    d.update({k: str(v) for k, v in extra.items()})
    r = client.post("/api/grievances/submit", headers=h, data=d)
    assert r.status_code == 200, r.text
    return r.json()["reference_no"]

def _detail(client, ref):
    return client.get(f"/api/grievances/{ref}", headers={**_admin(client), "X-Access-Reason": "location check"}).json()["grievance"]

def test_submit_stores_gps_for_staff(client):
    ref = _submit(client, _citizen(client), f"Street light broken near bus stand {uuid.uuid4().hex[:5]}",
                  latitude=NANDED[0], longitude=NANDED[1], accuracy=18.46)
    g = _detail(client, ref)
    assert (g["latitude"], g["longitude"]) == NANDED
    assert g["location_accuracy_m"] == 18.5 and g["location_source"] == "GPS"

def test_submit_gps_changes_geohash_vs_text_only(client):
    h = _citizen(client)
    a = _detail(client, _submit(client, h, f"Garbage not collected lane {uuid.uuid4().hex[:5]}", latitude=NANDED[0], longitude=NANDED[1]))
    b = _detail(client, _submit(client, h, f"Garbage not collected lane {uuid.uuid4().hex[:5]}"))
    assert a["geohash"] != b["geohash"] and b["latitude"] is None

def test_submit_ignores_pin_outside_district(client):
    g = _detail(client, _submit(client, _citizen(client), f"Street light broken {uuid.uuid4().hex[:5]}", latitude=PUNE[0], longitude=PUNE[1]))
    assert g["latitude"] is None and g["longitude"] is None and g["location_source"] is None

def test_submit_ignores_garbage_coordinates(client):
    g = _detail(client, _submit(client, _citizen(client), f"Street light broken {uuid.uuid4().hex[:5]}", latitude=0, longitude=0))
    assert g["latitude"] is None

def test_sensitive_case_keeps_only_coarse_position(client):
    ref = _submit(client, _citizen(client), "Boys tease the girls near the bus stand every evening in Degloor",
                  latitude=19.138312, longitude=77.321011, accuracy=5)
    g = _detail(client, ref)
    assert g["identity_mask"] is True
    assert (g["latitude"], g["longitude"]) == (19.14, 77.32)
    assert g["location_source"] == "GPS_COARSE" and g["location_accuracy_m"] is None

def test_citizen_never_sees_coordinates_of_list_rows(client):
    h = _citizen(client)
    _submit(client, h, f"Street light broken {uuid.uuid4().hex[:5]}", latitude=NANDED[0], longitude=NANDED[1])
    items = client.get("/api/my/grievances", headers=h).json()["items"]
    assert items and all("latitude" not in i for i in items)


# ---------------- chat: pin fills a missing location ----------------
def _chat(client, h, msg, location=None):
    body = {"message": msg, "conversation_history": []}
    if location is not None:
        body["location"] = location
    r = client.post("/api/intake/chat", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()

def test_chat_without_pin_still_asks_where(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    t = _chat(client, _citizen(client), "Streetlight not working for two days")
    assert t["action_required"] == "FOLLOWUP"

def test_chat_with_pin_skips_the_location_question(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    t = _chat(client, _citizen(client), "Streetlight not working for two days",
              {"lat": NANDED[0], "lon": NANDED[1], "taluka": "Nanded", "locality": "Vazirabad"})
    assert t["action_required"] == "CONFIRMATION"
    d = t["draft"]
    assert d["taluka"] == "Nanded" and d["locality"] == "Vazirabad" and d["is_ready_for_confirmation"] and not d["missing_details"]
    assert "Vazirabad" in t["assistant_reply"]

def test_chat_pin_without_taluka_still_asks(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    t = _chat(client, _citizen(client), "Streetlight not working for two days", {"lat": NANDED[0], "lon": NANDED[1]})
    assert t["action_required"] == "FOLLOWUP"        # no taluka resolved -> a human answer is still needed

@pytest.mark.parametrize("bad", [{"lat": "x", "lon": 1}, {"lat": PUNE[0], "lon": PUNE[1], "taluka": "Nanded"},
                                 {"lat": NANDED[0], "lon": NANDED[1], "taluka": "Atlantis"}, "not-a-dict"])
def test_chat_ignores_bad_or_foreign_pins(client, monkeypatch, bad):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    h = _citizen(client)
    if isinstance(bad, str):
        r = client.post("/api/intake/chat", headers=h, json={"message": "Streetlight not working", "location": bad})
        assert r.status_code == 422     # schema rejects a non-object
        return
    assert _chat(client, h, "Streetlight not working for two days", bad)["action_required"] == "FOLLOWUP"
