"""Track 1: what is stored for a complaint's location, when it is flagged, and sensitive protection."""
import io
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.api import endpoints
from app.core.config import settings
from app.db.models import Category, Grievance, LocationHistory
from app.db.session import SessionLocal
from app.main import app
from app.services import geo

LAT, LON = 19.15387, 77.30591


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(settings, "GEO_REVERSE_ENABLED", False)


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def _auth(client, path, body):
    return {"Authorization": f"Bearer {client.post(path, json=body).json()['access_token']}"}


@pytest.fixture
def cit(client):
    return _auth(client, "/api/auth/register",
                 {"username": f"loc_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "L"})


@pytest.fixture(scope="module")
def admin(client):
    return _auth(client, "/api/auth/login", {"username": "admin", "password": "Admin@12345", "portal": "admin"})


def _submit(client, cit, db, description="Pothole on the road near the market", **data):
    form = {"description": description, "taluka": "Nanded", "locality": f"L{uuid.uuid4().hex[:6]}",
            "category_id": "C001", **{k: str(v) for k, v in data.items()}}
    r = client.post("/api/grievances/submit", headers=cit, data=form)
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    process_submitted(r.json(), category_id="C001")
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=r.json()["reference_no"]).one()
    rows = db.query(LocationHistory).filter_by(grievance_id=g.reference_no).order_by(LocationHistory.id).all()
    return g, rows


def _confirmed(lat=LAT, lon=LON, accuracy=8, source="GPS", **kw):
    return dict(latitude=lat, longitude=lon, accuracy=accuracy, location_source=source, location_confirmed="true", **kw)


def test_good_confirmed_gps_pin_is_stored_and_not_flagged(client, cit, db):
    now = datetime.now(timezone.utc).isoformat()
    g, rows = _submit(client, cit, db, **_confirmed(captured_at=now, capture_seconds=12.34, landmark="Opp. water tank",
                                                    device_latitude=LAT, device_longitude=LON, device_accuracy=8))
    assert (g.latitude, g.longitude, g.location_accuracy_m, g.location_source) == (LAT, LON, 8.0, "GPS")
    assert (g.location_confirmed_by, g.landmark, g.capture_seconds, g.location_needs_review) == (
        "CITIZEN", "Opp. water tank", 12.3, False)
    assert g.location_captured_at is not None
    assert [r.kind for r in rows] == ["DEVICE_FIX", "CONFIRMED_PIN"]


@pytest.mark.parametrize("source", ["MANUAL_PIN", "GPS"])
def test_a_moved_pin_never_claims_gps_accuracy_and_keeps_the_phone_reading(client, cit, db, source):
    g, rows = _submit(client, cit, db, **_confirmed(LAT + 0.001, LON, 5, source, device_latitude=LAT,
                                                    device_longitude=LON, device_accuracy=22))
    assert (g.location_source, g.location_accuracy_m, g.location_needs_review) == ("MANUAL_PIN", None, True)
    assert (rows[0].kind, rows[0].latitude, rows[0].accuracy_m) == ("DEVICE_FIX", LAT, 22.0)
    assert (rows[1].latitude, rows[1].accuracy_m) == (LAT + 0.001, None)


@pytest.mark.parametrize("accuracy,flagged", [(30, False), (31, True), (500, True), ("", True)])
def test_poor_or_unknown_accuracy_is_flagged(client, cit, db, accuracy, flagged):
    extra = _confirmed(accuracy=accuracy)
    if accuracy == "":
        del extra["accuracy"]
    assert _submit(client, cit, db, **extra)[0].location_needs_review is flagged


def test_no_location_or_outside_district_is_flagged_and_nothing_stored(client, cit, db):
    for data in ({}, _confirmed(28.6, 77.2)):
        g, rows = _submit(client, cit, db, **data)
        assert g.latitude is None and g.location_confirmed_by is None and g.location_needs_review and rows == []


def test_location_flag_is_separate_from_urgency_review(client, cit, db):
    g, _ = _submit(client, cit, db, **_confirmed(accuracy=200))
    plain, _ = _submit(client, cit, db, **_confirmed())
    assert g.location_needs_review and not plain.location_needs_review and g.needs_review == plain.needs_review


def test_older_clients_still_work_and_are_not_marked_confirmed(client, cit, db):
    g, rows = _submit(client, cit, db, latitude=LAT, longitude=LON, accuracy=9)
    assert (g.location_source, g.location_confirmed_by, g.location_needs_review) == ("GPS", None, False)
    assert [r.kind for r in rows] == ["SHARED_PIN"]


def _assert_protected(g, rows):
    coarse = geo.coarsen(LAT, LON)
    assert g.identity_mask
    assert (g.latitude, g.longitude) == coarse and g.location_source.endswith("_COARSE")
    assert (g.location_accuracy_m, g.landmark, g.location_captured_at, g.capture_seconds) == (None,) * 4
    assert rows and all((r.latitude, r.longitude) == coarse and r.accuracy_m is None and r.captured_at is None
                        and r.source.endswith("_COARSE") for r in rows)


_SECRETS = dict(landmark="Blue house next to the temple", capture_seconds=9, device_latitude=LAT,
                device_longitude=LON, device_accuracy=6, captured_at="2099-01-01T00:00:00Z")


def test_sensitive_complaint_stores_only_the_approximate_area(client, cit, db):
    g, rows = _submit(client, cit, db, description="A man is harassing and threatening my daughter every night",
                      category_id="", **_confirmed(**_SECRETS))
    _assert_protected(g, rows)


def test_case_marked_sensitive_during_processing_is_protected_too(client, cit, db, monkeypatch):
    real = endpoints.orchestrator.process_grievance

    def marks_late(grievance, db, **kw):
        out = real(grievance=grievance, db=db, **kw)
        grievance.identity_mask = True
        db.commit()
        return out

    monkeypatch.setattr(endpoints.orchestrator, "process_grievance", marks_late)
    now = datetime.now(timezone.utc).isoformat()
    g, rows = _submit(client, cit, db, **_confirmed(**{**_SECRETS, "captured_at": now}))
    _assert_protected(g, rows)


def _photo_far_away(monkeypatch):
    real = endpoints.analyze_image
    monkeypatch.setattr(endpoints, "analyze_image",
                        lambda data: {**real(data), "gps": {"lat": LAT + 0.02, "lon": LON}, "hard": False})


def _png():
    from PIL import Image
    buf = io.BytesIO()
    Image.effect_noise((200, 200), 90).save(buf, format="PNG")
    return {"file": ("p.png", io.BytesIO(buf.getvalue()), "image/png")}


def test_photo_added_later_from_elsewhere_flags_without_moving_the_pin(client, cit, db, monkeypatch):
    g, _ = _submit(client, cit, db, **_confirmed())
    _photo_far_away(monkeypatch)
    assert client.post(f"/api/grievances/{g.reference_no}/photo", headers=cit, files=_png()).status_code == 200
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=g.reference_no).one()
    assert g.location_needs_review and g.location_flag.startswith("PHOTO_PIN_MISMATCH")
    assert (g.latitude, g.longitude) == (LAT, LON)


def test_staff_see_the_shared_fields_and_the_citizen_view_is_unchanged(client, cit, admin, db):
    g, _ = _submit(client, cit, db, **_confirmed(landmark="Near ZP school"))
    d = client.get(f"/api/grievances/{g.reference_no}", headers=admin).json()["grievance"]
    assert (d["landmark"], d["location_confirmed_by"], d["location_needs_review"]) == ("Near ZP school", "CITIZEN", False)
    own = client.get(f"/api/grievances/{g.reference_no}", headers=cit).json()["grievance"]
    assert "landmark" not in own and "latitude" not in own


def test_satellite_is_off_until_a_provider_is_set(client, monkeypatch):
    assert client.get("/api/geo/map-config").json()["satellite_url"] == ""
    monkeypatch.setattr(settings, "SATELLITE_TILE_URL", "https://tiles.example/{z}/{x}/{y}")
    assert client.get("/api/geo/map-config").json()["satellite_url"].startswith("https://tiles.example")


def test_landmark_search_is_bounded_to_the_district_and_needs_sign_in(client, cit, monkeypatch):
    class Reply:
        status_code = 200

        def json(self):
            return [{"display_name": "Inside", "lat": str(LAT), "lon": str(LON)},
                    {"display_name": "Delhi", "lat": "28.6", "lon": "77.2"}]

    monkeypatch.setattr(settings, "GEO_REVERSE_ENABLED", True)
    monkeypatch.setattr(geo, "_last_search", [0.0])
    monkeypatch.setattr(geo.requests, "get", lambda *a, **k: Reply())
    assert client.get("/api/geo/search?q=school", headers=cit).json()["items"] == [
        {"name": "Inside", "latitude": LAT, "longitude": LON}]
    assert client.get("/api/geo/search?q=school").status_code == 401
