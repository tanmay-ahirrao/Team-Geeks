"""Official boundaries, voice replies (TTS), translation, photo-vs-pin check, map/hotspot/equity analytics, nearby cases."""
from account_helpers import portal_of, senior_id
import io
import re
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.db.session import SessionLocal
from app.db.models import Grievance, StatusHistory
from app.main import app
from app.services import geo, geo_analytics
from app.services.sarvam import sarvam_client


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


_H = {}


def _citizen(client):
    if "c" not in _H:
        r = client.post("/api/auth/register", json={"username": f"gf_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "G"})
        assert r.status_code == 200, r.text
        _H["c"] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _H["c"]


def _admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _officer(client, dept="D002"):
    key = f"o_{dept}"
    if key not in _H:
        u = f"off_{uuid.uuid4().hex[:6]}"
        r = client.post("/api/admin/users", headers=_admin(client),
                        json={"username": u, "password": "Officer#1234", "role": "JUNIOR", "reports_to": senior_id(), "department_id": dept, "full_name": "Off"})
        assert r.status_code in (200, 201), r.text
        t = client.post("/api/auth/login", json={"username": u, "password": "Officer#1234", "portal": portal_of(u)}).json()["access_token"]
        _H[key] = {"Authorization": f"Bearer {t}"}
    return _H[key]


class _Resp:
    def __init__(self, code, body):
        self.status_code, self._b, self.text = code, body, json.dumps(body, ensure_ascii=False)

    def json(self):
        return self._b


def _submit(client, text, lat=None, lon=None, taluka="Nanded", locality="Vazirabad", photo=None, **extra):
    d = {"description": text, "taluka": taluka, "locality": locality}
    if lat is not None:
        d.update(latitude=str(lat), longitude=str(lon))
    d.update({k: str(v) for k, v in extra.items()})
    files = {"photo": ("p.jpg", photo, "image/jpeg")} if photo else None
    r = client.post("/api/grievances/submit", headers=_citizen(client), data=d, files=files)
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    process_submitted(r.json(), raw_photo_bytes=photo)
    return r.json()["reference_no"]


def _detail(client, ref):
    return client.get(f"/api/grievances/{ref}", headers=_admin(client)).json()["grievance"]


def _u():
    return uuid.uuid4().hex[:6]


# ======================= haversine =======================
def test_haversine():
    assert abs(geo.haversine_m(19.0, 77.0, 20.0, 77.0) - 111195) < 300
    assert geo.haversine_m(19.1, 77.3, 19.1, 77.3) == 0


# ======================= official boundaries =======================
SQUARE = [[77.30, 19.10], [77.40, 19.10], [77.40, 19.20], [77.30, 19.20], [77.30, 19.10]]
HOLE = [[77.34, 19.14], [77.36, 19.14], [77.36, 19.16], [77.34, 19.16], [77.34, 19.14]]
DEGLUR = [[77.50, 18.50], [77.60, 18.50], [77.60, 18.60], [77.50, 18.60], [77.50, 18.50]]


@pytest.fixture()
def boundary_file(tmp_path, monkeypatch):
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"TEHSIL": "NANDED"}, "geometry": {"type": "Polygon", "coordinates": [SQUARE, HOLE]}},
        {"type": "Feature", "properties": {"name": "Deglur Taluka"}, "geometry": {"type": "MultiPolygon", "coordinates": [[DEGLUR]]}},
        {"type": "Feature", "properties": {"name": "Not A Real Place"}, "geometry": {"type": "Polygon", "coordinates": [SQUARE]}},
    ]}
    p = tmp_path / "b.geojson"
    p.write_text(json.dumps(fc), encoding="utf-8")
    monkeypatch.setattr(settings, "GEO_BOUNDARIES_PATH", str(p))
    geo.load_boundaries(force=True)
    yield p
    monkeypatch.setattr(settings, "GEO_BOUNDARIES_PATH", "")
    geo.load_boundaries(force=True)


def test_boundaries_point_in_polygon(boundary_file):
    assert geo.taluka_from_point(19.12, 77.32) == "Nanded"
    assert geo.taluka_from_point(19.55, 77.55) is None                 # outside every polygon
    assert geo.taluka_from_point(19.15, 77.35) is None                 # inside the hole of the Nanded polygon
    assert geo.taluka_from_point(18.55, 77.55) == "Degloor"            # MultiPolygon + alias spelling
    assert len(geo.load_boundaries()) == 2                             # the unknown-name feature is ignored


def test_boundaries_missing_or_corrupt_file_is_harmless(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "GEO_BOUNDARIES_PATH", str(tmp_path / "nope.geojson"))
    assert geo.load_boundaries(force=True) == [] and geo.taluka_from_point(19.12, 77.32) is None
    bad = tmp_path / "bad.geojson"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(settings, "GEO_BOUNDARIES_PATH", str(bad))
    assert geo.load_boundaries(force=True) == []
    monkeypatch.setattr(settings, "GEO_BOUNDARIES_PATH", "")
    geo.load_boundaries(force=True)


def test_resolve_prefers_boundary_over_reverse_geocode(boundary_file, monkeypatch):
    monkeypatch.setattr(geo, "reverse_geocode", lambda la, lo: {"taluka": "Mudkhed", "locality": "Station Road", "source": "reverse_geocode"})
    r = geo.resolve(19.12, 77.32)
    assert r["taluka"] == "Nanded" and r["source"] == "boundary" and r["locality"] == "Station Road"
    r2 = geo.resolve(19.19, 77.99)         # inside district box but outside every polygon -> geocoder answer
    assert r2["taluka"] == "Mudkhed" and r2["source"] == "reverse_geocode"


# Text-to-speech is covered by tests/test_similar_translate_tts.py (v9 keeps one TTS path: POST /api/tts).


# ======================= translation =======================
def test_translate_is_staff_only_and_scoped(client, monkeypatch):
    ref = _submit(client, f"Street light broken near the temple {_u()}", language="Marathi")
    assert client.post(f"/api/grievances/{ref}/translate", headers=_citizen(client), json={}).status_code == 403
    assert client.post(f"/api/grievances/{ref}/translate", json={}).status_code == 401
    assert client.post("/api/grievances/GRV-0000-NOPE/translate", headers=_admin(client), json={}).status_code == 404
    wrong_dept = _officer(client, "D009")
    assert client.post(f"/api/grievances/{ref}/translate", headers=wrong_dept, json={}).status_code in (404, 503)  # never 200 for another dept


@pytest.fixture
def fake_translator(monkeypatch):
    """Stands in for the Sarvam chat model behind app.services.translation; records each prompt."""
    from app.services.translation import translation_service
    translation_service.clear()
    seen = []
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")

    def fake(messages, temperature=0.2, max_tokens=500):
        sarvam_client.last_ai_mode = "live"
        txt = messages[-1]["content"]
        seen.append(txt)
        return "T: " + " ".join(re.findall("\u27e6\\d+\u27e7", txt))    # keep every protected placeholder
    monkeypatch.setattr(sarvam_client, "chat_completion", fake)
    return seen


def test_translate_complaint_to_english_and_note_to_citizen_language(client, fake_translator):
    ref = _submit(client, f"रस्त्यावरील पथदिवा बंद आहे {_u()}", language="Marathi")
    a = client.post(f"/api/grievances/{ref}/translate", headers=_admin(client), json={})
    assert a.status_code == 200, a.text
    j = a.json()
    assert (j["source"], j["target"]) == ("mr", "en") and j["translated_text"].startswith("T:")
    assert j["citizen_language"] == "Marathi" and j["machine_translated"] is True
    b = client.post(f"/api/grievances/{ref}/translate", headers=_admin(client),
                    json={"text": "Crew will visit tomorrow. Call 02462-123456."})
    assert b.status_code == 200, b.text
    assert b.json()["target"] == "mr"
    assert "02462-123456" in b.json()["translated_text"]          # number protected end-to-end, officer text unmangled
    g = SessionLocal()
    try:
        assert g.query(Grievance).filter(Grievance.reference_no == ref).first().raw_text.startswith("रस्त्यावरील")  # original untouched
    finally:
        g.close()


def test_translate_english_complaint_needs_no_api_call(client, monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")
    ref = _submit(client, f"Street light is not working {_u()}", language="English")
    r = client.post(f"/api/grievances/{ref}/translate", headers=_admin(client), json={})
    assert r.status_code == 200 and r.json().get("same_language") is True


def test_translate_without_key_is_503_for_non_english(client, monkeypatch):
    ref = _submit(client, f"रस्त्यावरील पथदिवा बंद आहे {_u()}", language="Marathi")
    monkeypatch.setattr(sarvam_client, "api_key", "")
    from app.services.translation import translation_service
    translation_service.clear()
    assert client.post(f"/api/grievances/{ref}/translate", headers=_admin(client), json={}).status_code == 503


# ======================= photo vs pin cross-check =======================
def _jpeg_with_gps(lat, lon):
    im = Image.new("RGB", (320, 240))
    px = im.load()
    for x in range(320):
        for y in range(240):
            px[x, y] = ((x * 7) % 256, (y * 5) % 256, ((x + y) * 3) % 256)

    def dms(v):
        d = int(v)
        m = int((v - d) * 60)
        s = round(((v - d) * 60 - m) * 60, 2)
        return (float(d), float(m), float(s))
    ex = Image.Exif()
    ex[0x8825] = {1: "N", 2: dms(lat), 3: "E", 4: dms(lon)}
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=ex)
    return buf.getvalue()


def test_exif_helper_is_readable_by_the_app():
    from app.services import image_analyzer
    out = image_analyzer.analyze_image(_jpeg_with_gps(19.1383, 77.3210)) if hasattr(image_analyzer, "analyze_image") else None
    if out is None:
        pytest.skip("image analyzer entry point differs")
    assert out.get("gps") and abs(out["gps"]["lat"] - 19.1383) < 0.01


def test_photo_far_from_pin_is_flagged_but_not_rejected(client):
    ref = _submit(client, f"Garbage heap near the school gate {_u()}", lat=19.1383, lon=77.3210,
                  photo=_jpeg_with_gps(19.1683, 77.3510))            # ~4.5 km away
    g = _detail(client, ref)
    assert g["location_source"] == "GPS" and (g["latitude"], g["longitude"]) == (19.1383, 77.321)
    assert g["location_flag"] and g["location_flag"].startswith("PHOTO_PIN_MISMATCH_") and g["location_flag"].endswith("M")
    assert 4000 < int(g["location_flag"].split("_")[-1][:-1]) < 5000


def test_photo_near_pin_is_not_flagged(client):
    ref = _submit(client, f"Garbage heap near the market {_u()}", lat=19.1383, lon=77.3210, photo=_jpeg_with_gps(19.1385, 77.3212))
    assert _detail(client, ref)["location_flag"] is None


# ======================= map, hotspots =======================
def test_geo_overview_cells_and_hotspot_rule(client):
    lat, lon = 19.4501, 77.6201            # a cell no other test uses
    refs = [_submit(client, f"Drinking water pipeline leakage lane {i} {_u()}", lat + i * 0.0004, lon, taluka="Hadgaon", locality=f"Ward{i}")
            for i in range(3)]
    far = _submit(client, f"Drinking water pipeline leakage far away {_u()}", 19.7101, 77.9101, taluka="Mahur")
    r = client.get("/api/analytics/geo?days=30", headers=_admin(client))
    assert r.status_code == 200
    d = r.json()
    cell = [c for c in d["cells"] if abs(c["lat"] - 19.455) < 0.006 and abs(c["lon"] - 77.625) < 0.006]
    assert cell and cell[0]["count"] >= 3 and cell[0]["open"] >= 3
    hs = [h for h in d["hotspots"] if abs(h["lat"] - 19.455) < 0.006 and abs(h["lon"] - 77.625) < 0.006]
    assert hs and hs[0]["count"] >= 3 and set(refs) <= set(hs[0]["refs"]) and hs[0]["taluka"] == "Hadgaon"
    assert not [h for h in d["hotspots"] if abs(h["lat"] - 19.715) < 0.006]       # a lone case is not a hotspot
    assert far not in [x for h in d["hotspots"] for x in h["refs"]]
    assert d["with_location"] >= 4 and "hotspot_rule" in d


def test_hotspots_never_list_sensitive_case_refs(client):
    lat, lon = 19.0501, 77.1201
    sens = [_submit(client, f"Boys tease the girls near the bus stand every evening {_u()}", lat + i * 0.0003, lon, taluka="Loha") for i in range(3)]
    d = client.get("/api/analytics/geo?days=30", headers=_admin(client)).json()
    cell = [c for c in d["cells"] if abs(c["lat"] - 19.055) < 0.006 and abs(c["lon"] - 77.125) < 0.006]
    assert cell and cell[0]["count"] >= 3                                         # the unsafe area is visible in aggregate
    listed = {x for h in d["hotspots"] for x in h["refs"]}
    assert not (set(sens) & listed)
    hs = [h for h in d["hotspots"] if abs(h["lat"] - 19.055) < 0.006]
    assert hs and hs[0]["includes_sensitive"] is True


def test_geo_analytics_are_admin_only(client):
    for url in ("/api/analytics/geo", "/api/analytics/equity"):
        assert client.get(url).status_code == 401
        assert client.get(url, headers=_citizen(client)).status_code == 403
        assert client.get(url, headers=_officer(client)).status_code == 403
    assert client.get("/api/analytics/geo?days=0", headers=_admin(client)).status_code == 422


# ======================= equity dashboard =======================
def _resolve_after(ref, created_hours_ago, took_hours):
    db = SessionLocal()
    try:
        g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        g.created_at = now - timedelta(hours=created_hours_ago)
        g.status = "RESOLVED"
        db.add(StatusHistory(grievance_id=ref, from_status="IN_PROGRESS", to_status="RESOLVED", actor="test",
                             timestamp=g.created_at + timedelta(hours=took_hours)))
        db.commit()
    finally:
        db.close()


def test_equity_flags_only_clearly_slow_taluka_with_enough_data(client):
    for t, hrs in (("Kinwat", 10), ("Umri", 12), ("Mahur", 200)):
        for i in range(5):
            ref = _submit(client, f"Road pothole near market {t} {i} {_u()}", taluka=t, locality=f"X{i}")
            _resolve_after(ref, 400, hrs)
    for i in range(2):     # too little data to judge, however slow
        ref = _submit(client, f"Road pothole near market Dharmabad {i} {_u()}", taluka="Dharmabad", locality=f"Y{i}")
        _resolve_after(ref, 400, 300)
    d = client.get("/api/analytics/equity?days=90", headers=_admin(client)).json()
    by = {r["taluka"]: r for r in d["talukas"]}
    assert by["Mahur"]["slow"] is True and by["Mahur"]["avg_resolution_hours"] == 200.0
    assert by["Kinwat"]["slow"] is False and by["Umri"]["slow"] is False
    assert by["Dharmabad"]["slow"] is False and by["Dharmabad"]["resolved"] == 2
    assert d["district_median_hours"] and d["talukas"][0]["slow"] is True        # slow talukas sorted first


# ======================= nearby cases for crews =======================
def test_nearby_lists_close_open_cases_only_and_hides_sensitive(client):
    lat, lon = 18.9001, 77.2501
    base = _submit(client, f"Water pipeline leakage at the corner {_u()}", lat, lon, taluka="Kandhar")
    near = _submit(client, f"Water pipeline leakage behind the temple {_u()}", lat + 0.0018, lon, taluka="Kandhar")      # ~200 m
    far = _submit(client, f"Water pipeline leakage on the highway {_u()}", lat + 0.03, lon, taluka="Kandhar")            # ~3.3 km
    sens = _submit(client, f"Boys tease the girls near the bus stand every evening {_u()}", lat + 0.0005, lon, taluka="Kandhar")
    closed = _submit(client, f"Water pipeline leakage already fixed {_u()}", lat + 0.001, lon, taluka="Kandhar")
    _resolve_after(closed, 5, 2)
    r = client.get(f"/api/grievances/{base}/nearby?radius_m=500", headers=_admin(client))
    assert r.status_code == 200
    refs = {c["reference_no"]: c for c in r.json()["cases"]}
    assert near in refs and 150 < refs[near]["distance_m"] < 260
    assert far not in refs and sens not in refs and closed not in refs and base not in refs
    wide = {c["reference_no"] for c in client.get(f"/api/grievances/{base}/nearby?radius_m=2000", headers=_admin(client)).json()["cases"]}
    assert far not in wide                                                        # 3.3 km is beyond the 2 km cap


def test_nearby_without_location_and_access_rules(client):
    ref = _submit(client, f"Water pipeline leakage no pin {_u()}", taluka="Nanded")
    r = client.get(f"/api/grievances/{ref}/nearby", headers=_admin(client)).json()
    assert r["has_location"] is False and r["cases"] == []
    assert client.get(f"/api/grievances/{ref}/nearby", headers=_citizen(client)).status_code == 403
    assert client.get("/api/grievances/GRV-0000-NOPE/nearby", headers=_admin(client)).status_code == 404
    assert client.get(f"/api/grievances/{ref}/nearby?radius_m=99999", headers=_admin(client)).status_code == 422


def test_nearby_officer_sees_only_own_department(client):
    lat, lon = 18.7001, 77.4001
    water = _submit(client, f"Drinking water pipeline burst at the chowk {_u()}", lat, lon, taluka="Mukhed")
    other = _submit(client, f"Street light not working at the chowk {_u()}", lat + 0.0005, lon, taluka="Mukhed")
    d_water = _detail(client, water)
    d_other = _detail(client, other)
    if d_water["department_id"] == d_other["department_id"]:
        pytest.skip("categories routed to the same department in this seed data")
    off = _officer(client, d_water["department_id"])
    got = {c["reference_no"] for c in client.get(f"/api/grievances/{water}/nearby", headers=off).json()["cases"]}
    assert other not in got
    adm = {c["reference_no"] for c in client.get(f"/api/grievances/{water}/nearby", headers=_admin(client)).json()["cases"]}
    assert other in adm
