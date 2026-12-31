"""Hybrid incident token: unique, built once, adopted once, never rebuilt by the photo path."""
import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import app.api.endpoints as ep
from app.db.models import Grievance
from app.db.session import SessionLocal
from app.main import app
from app.services.token_service import build_incident_token, parse_token
from tests.test_image_and_tokens import _confirm_match, _make_test_png, _register


def _staff(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _submit(client, headers, loc, text, pincode, photo):
    r = client.post(
        "/api/grievances/submit",
        headers=headers,
        data={"description": text, "taluka": "Hadgaon", "locality": loc, "pincode": pincode, "urgency": "MEDIUM"},
        files={"photo": ("p.png", photo, "image/png")},
    )
    assert r.status_code == 200, r.text
    from tests.sync_helper import process_submitted
    return process_submitted(r.json())


def _detail(client, headers, ref):
    return client.get(f"/api/grievances/{ref}", headers=headers).json()["grievance"]


def test_serial_makes_identical_inputs_unique():
    when = datetime(2026, 12, 9, tzinfo=timezone.utc)
    a = build_incident_token("D001", "431601", "C001", "HIGH", when, 27)
    b = build_incident_token("D001", "431601", "C001", "HIGH", when, 28)
    assert a == "PWD-431601-C001-L4-20261209-27"
    assert a != b


def test_parse_token_new_and_legacy_formats():
    new = parse_token("PWD-431601-C001-U3-20261209-482")
    assert new["serial"] == 482 and new["legacy"] is False
    old = parse_token("PWD-431601-C001-U3-20261209-F2")
    assert old["legacy"] is True and old["frequency"] == "F2"
    assert parse_token("garbage") == {} and parse_token(None) == {}


def test_member_adopts_incident_token_once_and_root_token_never_changes():
    with TestClient(app) as client:
        h1, h2, h3 = _register(client), _register(client), _register(client)
        loc = f"HybLoc_{uuid.uuid4().hex[:6]}"
        photo = _make_test_png(seed=901)

        b1 = _submit(client, h1, loc, f"Deep potholes damaging vehicles near {loc}", "431712", photo)
        root_token = b1["incident_token"]
        ref1 = b1["reference_no"]
        assert parse_token(root_token)["serial"] > 0
        base = _detail(client, h1, ref1)["incident_report_count"]   # relative: other tests share the DB

        b2 = _submit(client, h2, loc, f"रस्त्यावर मोठे खड्डे आहेत {loc}", "431712", photo)
        # Before officer confirmation, the joining complaint keeps its own token.
        assert b2["incident_token"] != root_token
        assert _detail(client, h1, ref1)["incident_token"] == root_token
        # A suggested match is not counted until an officer confirms it.
        assert _detail(client, h1, ref1)["incident_report_count"] == base
        _confirm_match(client, b2["reference_no"])
        assert _detail(client, h2, b2["reference_no"])["incident_token"] == root_token
        assert _detail(client, h1, ref1)["incident_report_count"] == base + 1

        b3 = _submit(client, h3, loc, f"Road damaged with big potholes at {loc}", "431712", photo)
        assert b3["incident_token"] != root_token
        d1 = _detail(client, h1, ref1)
        assert d1["incident_token"] == root_token       # still unchanged
        assert d1["incident_report_count"] == base + 1          # b3 is only suggested so far
        _confirm_match(client, b3["reference_no"])
        d1 = _detail(client, h1, ref1)
        assert d1["incident_token"] == root_token
        assert _detail(client, h3, b3["reference_no"])["incident_token"] == root_token
        assert d1["incident_report_count"] == base + 2          # frequency lives in the database, not in the token


def test_photo_upload_does_not_rebuild_token_or_reset_frequency(monkeypatch):
    with TestClient(app) as client:
        h1, h2 = _register(client), _register(client)
        loc = f"HybGps_{uuid.uuid4().hex[:6]}"
        photo = _make_test_png(seed=902)

        b1 = _submit(client, h1, loc, f"Deep potholes damaging vehicles near {loc}", "431712", photo)
        b2 = _submit(client, h2, loc, f"Large potholes on the road near {loc}", "431712", photo)
        token = b1["incident_token"]
        assert b2["incident_token"] != token
        _confirm_match(client, b2["reference_no"])
        before = _detail(client, h2, b2["reference_no"])
        assert before["incident_token"] == token
        assert before["incident_report_count"] >= 2

        # A later photo that carries GPS must refine the geohash column but not touch the token.
        def fake_analyze(_data):
            return {"hard": False, "phash": None, "gps": {"lat": 19.1538, "lon": 77.3103}, "reasons": []}
        monkeypatch.setattr(ep, "analyze_image", fake_analyze)
        r = client.post(f"/api/grievances/{b2['reference_no']}/photo", headers=h2,
                        files={"file": ("g.png", photo, "image/png")})
        assert r.status_code == 200, r.text
        assert r.json()["incident_token"] == token

        after = _detail(client, h2, b2["reference_no"])
        assert after["incident_token"] == token                    # not rebuilt
        assert after["incident_report_count"] == before["incident_report_count"]   # not reset to 1
        assert after["geohash"] != before["geohash"] and len(after["geohash"]) == 6


def test_reject_gives_grievance_its_own_token_back():
    with TestClient(app) as client:
        h1, h2, staff = _register(client), _register(client), None
        staff = _staff(client)
        loc = f"HybRej_{uuid.uuid4().hex[:6]}"
        photo = _make_test_png(seed=903)

        b1 = _submit(client, h1, loc, f"Deep potholes damaging vehicles near {loc}", "431712", photo)
        b2 = _submit(client, h2, loc, f"Large potholes on the road near {loc}", "431712", photo)
        root_token = b1["incident_token"]
        assert b2["incident_token"] != root_token

        incidents = client.get("/api/incidents?limit=200", headers=staff).json()
        member = next(m for i in incidents for m in i["members"] if m["grievance_id"] == b2["reference_no"])
        assert client.post(f"/api/incidents/members/{member['member_id']}/reject", headers=staff).status_code == 200

        db = SessionLocal()
        try:
            g2 = db.query(Grievance).filter(Grievance.reference_no == b2["reference_no"]).first()
            g1 = db.query(Grievance).filter(Grievance.reference_no == b1["reference_no"]).first()
            assert g1.incident_token == root_token                      # root keeps the incident token
            assert g2.incident_token != root_token                      # rejected member is detached
            assert parse_token(g2.incident_token)["serial"] == g2.id    # unique, built from its own id
        finally:
            db.close()
