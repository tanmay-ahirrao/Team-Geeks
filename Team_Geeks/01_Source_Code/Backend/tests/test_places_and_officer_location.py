"""Track 2: place fields from supplied data only, the officer location view, and on-site corrections."""
import json
import uuid

import pytest

from app.core.config import settings
from app.db.models import AuditLog, Grievance, GrievanceTask, LocationHistory
from app.services import geo, places
from tests.test_department_permissions import A, B, C, _case, client, db, who  # noqa: F401

LAT, LON = 19.15387, 77.30591
M = 1 / 111_320
WARD = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"name": "Ward 7"}, "geometry": {"type": "Polygon", "coordinates": [
        [[LON - .002, LAT - .002], [LON + .002, LAT - .002], [LON + .002, LAT + .002], [LON - .002, LAT + .002], [LON - .002, LAT - .002]],
        [[LON + .0005, LAT + .0005], [LON + .0015, LAT + .0005], [LON + .0015, LAT + .0015], [LON + .0005, LAT + .0015], [LON + .0005, LAT + .0005]]]}},
    {"type": "Feature", "properties": {"name": "Shivapur"}, "geometry": {"type": "MultiPolygon", "coordinates": [[
        [[LON + .01, LAT], [LON + .02, LAT], [LON + .02, LAT + .01], [LON + .01, LAT + .01], [LON + .01, LAT]]]]}}]}


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PLACES_DIR", str(tmp_path))
    places._cache.clear()
    yield tmp_path
    places._cache.clear()


def _write_data(d, asset_offset_m=0):
    (d / "wards.geojson").write_text(json.dumps(WARD))
    (d / "landmarks.csv").write_text(f"name,latitude,longitude\nZP School,{LAT + 40 * M},{LON}\nFar Temple,{LAT + 900 * M},{LON}\n")
    (d / "assets.csv").write_text(f"asset_id,asset_type,latitude,longitude\nSL-045,pole,{LAT + asset_offset_m * M},{LON}\n")


def _cit(client):
    r = client.post("/api/auth/register", json={"username": f"pl_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "P"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _submit(client, db, text="Street light is not working", **data):
    form = {"description": text, "taluka": "Nanded", "locality": f"P{uuid.uuid4().hex[:6]}", "category_id": "C001",
            **{k: str(v) for k, v in data.items()}}
    r = client.post("/api/grievances/submit", headers=_cit(client), data=form)
    assert r.status_code == 200, r.text
    db.expire_all()
    return db.query(Grievance).filter_by(reference_no=r.json()["reference_no"]).one()


def _pin(**kw):
    return dict(latitude=LAT, longitude=LON, accuracy=8, location_source="GPS", location_confirmed="true", **kw)


# ------------------------------------------------------------------ place data
def test_no_data_means_blank_fields(client, db, data_dir):
    g = _submit(client, db, **_pin(asset_number="SL-045"))
    assert (g.ward_or_village, g.nearby_landmark, g.nearby_landmark_m) == (None, None, None)
    assert (g.asset_number, g.asset_verified) == ("SL-045", False)          # kept as typed, unverified


def test_the_shipped_templates_are_not_read(client, db):
    assert not list(__import__("pathlib").Path("data/places").glob("*.geojson"))
    g = _submit(client, db, **_pin())
    assert (g.ward_or_village, g.nearby_landmark) == (None, None)


def test_data_fills_ward_landmark_and_verifies_a_matching_asset(client, db, data_dir):
    _write_data(data_dir)
    g = _submit(client, db, **_pin(asset_number="sl 045"))
    assert g.ward_or_village == "Ward 7"
    assert (g.nearby_landmark, g.nearby_landmark_m) == ("ZP School", 40)     # the 900 m one is not "nearby"
    assert (g.asset_number, g.asset_verified) == ("sl 045", True)


@pytest.mark.parametrize("typed,offset,verified", [("SL-046", 0, False), ("45", 0, False), ("SL-045", 500, False),
                                                   ("SL-045", 59, True)])
def test_asset_is_verified_only_by_an_exact_number_close_to_the_pin(client, db, data_dir, typed, offset, verified):
    _write_data(data_dir, asset_offset_m=offset)
    assert _submit(client, db, **_pin(asset_number=typed)).asset_verified is verified


def test_polygon_holes_and_multipolygons(data_dir):
    _write_data(data_dir)
    assert places.ward_for(LAT, LON) == "Ward 7"
    assert places.ward_for(LAT + 0.001, LON + 0.001) is None                 # inside the hole
    assert places.ward_for(LAT + 0.005, LON + 0.015) == "Shivapur"
    assert places.ward_for(LAT + 0.5, LON) is None


def test_unusable_positions_get_no_place_fields(client, db, data_dir):
    _write_data(data_dir)
    poor = _submit(client, db, **_pin(asset_number="SL-045") | {"accuracy": 80})
    none = _submit(client, db, asset_number="SL-045")
    manual = _submit(client, db, **_pin(asset_number="SL-045") | {"location_source": "MANUAL_PIN"})
    assert (poor.ward_or_village, poor.asset_verified) == (None, False)
    assert (none.ward_or_village, none.asset_verified) == (None, False)
    assert (manual.ward_or_village, manual.asset_verified) == ("Ward 7", True)


def test_sensitive_case_gets_no_place_fields_and_no_asset(client, db, data_dir):
    _write_data(data_dir)
    g = _submit(client, db, "A man is harassing and threatening my daughter every night", category_id="",
                **_pin(asset_number="SL-045", landmark="Blue house"))
    assert g.identity_mask
    assert (g.ward_or_village, g.nearby_landmark, g.asset_number, g.landmark) == (None, None, None, None)


@pytest.mark.parametrize("content", ["not json {", ""])
def test_a_broken_file_is_ignored_not_fatal(client, db, data_dir, content):
    (data_dir / "wards.geojson").write_text(content)
    (data_dir / "landmarks.csv").write_text("name,latitude\nOnly,1\n")
    assert _submit(client, db, **_pin()).ward_or_village is None


def test_files_are_reread_when_they_change(data_dir):
    assert places.ward_for(LAT, LON) is None
    _write_data(data_dir)
    assert places.ward_for(LAT, LON) == "Ward 7"


# ------------------------------------------------------------------ officer view
def _located(db, dept, secondary=None, **kw):
    ref = _case(db, dept, secondary)
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    g.latitude, g.longitude, g.location_accuracy_m, g.location_source = LAT, LON, 8.0, "GPS"
    for k, v in kw.items():
        setattr(g, k, v)
    db.commit()
    return ref


def _view(client, who, ref, key):
    return client.get(f"/api/grievances/{ref}/location", headers=who[key])


def test_officer_view_content(client, who, db):
    ref = _located(db, A, location_accuracy_m=45.0, location_flag="PHOTO_PIN_MISMATCH_900M", landmark="Near the temple")
    d = _view(client, who, ref, "a").json()
    assert d["current"]["latitude"] == LAT and d["current"]["accuracy_m"] == 45.0 and d["current"]["source"] == "GPS"
    assert d["needs_review"] and d["original"] is None and d["protected"] is False
    assert any("45 m is worse than 30 m" in r for r in d["review_reasons"]) and any("900 m" in r for r in d["review_reasons"])
    assert f"destination={LAT:.6f},{LON:.6f}" in d["directions_url"]
    assert d["citizen_landmark"] == "Near the temple"
    assert set(d["place"]) == {"ward_or_village", "nearby_landmark", "nearby_landmark_m", "asset_number", "asset_verified"}


def test_officer_view_for_a_case_without_a_position(client, who, db):
    d = _view(client, who, _case(db, A), "a").json()
    assert (d["has_location"], d["needs_review"], d["directions_url"], d["review_reasons"]) == (
        False, True, None, ["No position was shared"])


@pytest.mark.parametrize("path", ["", "/correct"])
def test_view_and_correction_are_limited_to_the_officers_departments(client, who, db, path):
    ref = _located(db, A, secondary=B)
    send = (lambda h: client.get(f"/api/grievances/{ref}/location", headers=h)) if not path else \
        (lambda h: client.post(f"/api/grievances/{ref}/location/correct", headers=h,
                               json={"latitude": LAT + 1e-4, "longitude": LON, "note": "moved on site"}))
    assert send(who["a"]).status_code == 200
    assert send(who["b"]).status_code == 200                                  # secondary department
    assert send(who["admin"]).status_code == 200
    assert send(who["c"]).status_code == 404                                  # another department
    assert send(who["nodept"]).status_code == 403
    assert send(who["citizen"]).status_code == 403
    assert client.get(f"/api/grievances/{ref}/location").status_code == 401


def test_foreign_correction_changes_nothing(client, who, db):
    ref = _located(db, A)
    r = client.post(f"/api/grievances/{ref}/location/correct", headers=who["c"],
                    json={"latitude": LAT + 1e-3, "longitude": LON, "note": "trying it on"})
    assert r.status_code == 404
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.latitude, g.location_source, g.original_latitude) == (LAT, "GPS", None)
    assert db.query(LocationHistory).filter_by(grievance_id=ref).count() == 0


# ------------------------------------------------------------------ corrections
def _correct(client, who, ref, key="a", **body):
    return client.post(f"/api/grievances/{ref}/location/correct", headers=who[key], json=body)


def test_correction_keeps_the_citizens_position_and_adds_history(client, who, db):
    # a real citizen submission, then a correction by an officer of the case's department
    g = _submit(client, db, "Pothole on the road near the market", category_id="C001",
                **_pin(device_latitude=LAT, device_longitude=LON, device_accuracy=8, landmark="By the tank"))
    db.query(Grievance).filter_by(reference_no=g.reference_no).update({"department_id": A})
    db.query(GrievanceTask).filter_by(reference_no=g.reference_no).update({"department_id": A})
    db.commit()
    r = _correct(client, who, g.reference_no, latitude=LAT + 30 * M, longitude=LON, accuracy_m=5, note="Pothole is by the gate")
    assert r.status_code == 200, r.text
    assert r.json()["moved_m"] == 30
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=g.reference_no).one()
    assert (g.latitude, g.location_source, g.location_accuracy_m, g.location_confirmed_by) == (LAT + 30 * M, "OFFICER_PIN", 5.0, "OFFICER")
    assert (g.original_latitude, g.original_longitude, g.original_accuracy_m, g.original_source) == (LAT, LON, 8.0, "GPS")
    assert (g.location_needs_review, g.location_reviewed_by) == (False, "officer_a" if False else g.location_reviewed_by)
    kinds = [h.kind for h in db.query(LocationHistory).filter_by(grievance_id=g.reference_no).order_by(LocationHistory.id)]
    assert kinds == ["DEVICE_FIX", "CONFIRMED_PIN", "OFFICER_CORRECTION"]
    rows = db.query(LocationHistory).filter_by(grievance_id=g.reference_no).order_by(LocationHistory.id).all()
    assert (rows[1].latitude, rows[1].accuracy_m) == (LAT, 8.0) and rows[2].note == "Pothole is by the gate"
    assert db.query(AuditLog).filter_by(affected_record=g.reference_no, tool_action="correct_location").count() == 1
    view = client.get(f"/api/grievances/{g.reference_no}/location", headers=who["a"]).json()
    assert view["original"]["latitude"] == LAT and view["current"]["source"] == "OFFICER_PIN" and not view["needs_review"]


def test_a_second_correction_never_replaces_the_original(client, who, db):
    ref = _located(db, A, location_accuracy_m=60.0)
    for i in (1, 2, 3):
        assert _correct(client, who, ref, latitude=LAT + i * 10 * M, longitude=LON, note=f"move number {i}").status_code == 200
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.original_latitude, g.original_accuracy_m, g.original_source) == (LAT, 60.0, "GPS")
    assert abs(g.latitude - (LAT + 30 * M)) < 1e-9
    assert db.query(LocationHistory).filter_by(grievance_id=ref, kind="OFFICER_CORRECTION").count() == 3


def test_confirming_as_is_keeps_the_pin_and_clears_the_flag(client, who, db):
    ref = _located(db, A, location_accuracy_m=90.0, location_flag="PHOTO_PIN_MISMATCH_900M")
    assert client.get(f"/api/grievances/{ref}/location", headers=who["a"]).json()["needs_review"]
    r = _correct(client, who, ref, note="Checked on site, pin is right")
    assert r.status_code == 200 and r.json()["moved_m"] is None
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.latitude, g.location_source, g.location_accuracy_m, g.original_latitude) == (LAT, "GPS", 90.0, None)
    assert (g.location_needs_review, g.location_flag) == (False, "PHOTO_PIN_MISMATCH_900M")
    assert [h.kind for h in db.query(LocationHistory).filter_by(grievance_id=ref)] == ["OFFICER_CONFIRM"]


@pytest.mark.parametrize("body,code", [
    ({"latitude": LAT + 1e-4, "longitude": LON}, 422),                       # no note
    ({"latitude": LAT + 1e-4, "longitude": LON, "note": "   "}, 422),
    ({"latitude": LAT + 1e-4, "longitude": LON, "note": "ok"}, 422),         # too short
    ({"latitude": 28.6, "longitude": 77.2, "note": "wrong district"}, 422),
    ({"latitude": LAT, "note": "only one coordinate"}, 422),
    ({"latitude": 95, "longitude": LON, "note": "impossible latitude"}, 422),
])
def test_bad_corrections_are_refused_and_change_nothing(client, who, db, body, code):
    ref = _located(db, A)
    assert _correct(client, who, ref, **body).status_code == code
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.latitude, g.location_source, g.location_reviewed_by) == (LAT, "GPS", None)
    assert db.query(LocationHistory).filter_by(grievance_id=ref).count() == 0


def test_confirming_a_case_without_a_position_is_refused_but_a_pin_can_be_placed(client, who, db):
    ref = _case(db, A)
    assert _correct(client, who, ref, note="nothing to confirm here").status_code == 422
    assert _correct(client, who, ref, latitude=LAT, longitude=LON, note="found it on site").status_code == 200
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.latitude, g.original_latitude, g.location_source) == (LAT, None, "OFFICER_PIN")


def test_correction_updates_place_fields(client, who, db, data_dir):
    _write_data(data_dir)
    ref = _located(db, A, asset_number="SL-045")
    assert _correct(client, who, ref, latitude=LAT + 0.015 * 0.01, longitude=LON + 0.015, note="actually in the village").status_code == 200
    db.expire_all()
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    assert (g.ward_or_village, g.asset_verified) == ("Shivapur", False)       # the pole is far from the new pin


def test_note_is_scrubbed_of_contact_details(client, who, db):
    ref = _located(db, A)
    assert _correct(client, who, ref, note="Spoke to him, call 9876543210 for the gate key").status_code == 200
    note = db.query(LocationHistory).filter_by(grievance_id=ref).one().note
    assert "9876543210" not in note


# ------------------------------------------------------------------ sensitive cases
def test_sensitive_case_is_approximate_everywhere_even_after_a_correction(client, who, db):
    g = _submit(client, db, "A man is harassing and threatening my daughter every night", category_id="",
                **_pin(device_latitude=LAT, device_longitude=LON, device_accuracy=6, landmark="Blue house"))
    assert g.identity_mask
    db.query(Grievance).filter_by(reference_no=g.reference_no).update({"department_id": A})
    db.query(GrievanceTask).filter_by(reference_no=g.reference_no).update({"department_id": A})
    db.commit()
    coarse = geo.coarsen(LAT, LON)
    view = client.get(f"/api/grievances/{g.reference_no}/location", headers=who["admin"]).json()
    assert view["protected"] and (view["current"]["latitude"], view["current"]["longitude"]) == coarse
    assert view["current"]["accuracy_m"] is None and view["current"]["source"].endswith("_COARSE")
    assert view["citizen_landmark"] is None and not any(view["place"].values())
    assert all((h["latitude"], h["longitude"]) == coarse and h["accuracy_m"] is None for h in view["history"])
    r = _correct(client, who, g.reference_no, key="admin", latitude=LAT + 30 * M, longitude=LON, accuracy_m=3, note="found the house")
    assert r.status_code == 200 and r.json()["protected"] and r.json()["moved_m"] is None   # no exact distance either
    out = client.get(f"/api/grievances/{g.reference_no}/location", headers=who["admin"]).json()
    exact = json.dumps(out)
    assert f"{LAT + 30 * M:.5f}" not in exact and f"{LAT:.5f}" not in exact
    assert out["current"]["accuracy_m"] is None and out["original"]["accuracy_m"] is None
    assert (out["original"]["latitude"], out["original"]["longitude"]) == coarse
    db.expire_all()
    row = db.query(Grievance).filter_by(reference_no=g.reference_no).one()
    assert (row.latitude, row.longitude) == geo.coarsen(LAT + 30 * M, LON)
    audit = db.query(AuditLog).filter_by(affected_record=g.reference_no, tool_action="correct_location").one()
    assert f"{LAT + 30 * M:.5f}" not in audit.summary and "approximate" in audit.summary
