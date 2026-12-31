"""Tests for 3-layer image analysis (PassItOn_v2), department token/geohash system, and photo+cross-lingual urgency escalation."""
import io
import uuid
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.services.image_analyzer import analyze_image, hamming_distance
from app.services.token_service import compute_area_geohash, build_incident_token, parse_token


def _make_test_png(seed: int = 42, size=(160, 120)) -> bytes:
    rng = np.random.default_rng(seed)
    arr = rng.integers(40, 200, size=(size[1], size[0], 3), dtype=np.uint8)
    # Add a clear dark rectangle so Laplacian & DCT have distinct structure
    arr[20:80, 30:110] = 25
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def _register(client: TestClient):
    r = client.post("/api/auth/register", json={
        "username": f"img_{uuid.uuid4().hex[:8]}",
        "password": "Passw0rd!x",
        "full_name": "ImgTester",
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _confirm_match(client, ref):
    """An officer confirms the suggested grouping for `ref`. A match changes nothing until this happens."""
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    staff = {"Authorization": f"Bearer {r.json()['access_token']}"}
    incidents = client.get("/api/incidents?limit=200", headers=staff).json()
    member = next(m for i in incidents for m in i["members"] if m["grievance_id"] == ref and m["status"] == "SUGGESTED")
    assert client.post(f"/api/incidents/members/{member['member_id']}/confirm", headers=staff).status_code == 200


def test_three_layer_image_analysis_and_phash():
    img1 = _make_test_png(seed=7)
    # Resize img1 itself (simulates same scene re-encoded/resized)
    buf = io.BytesIO()
    Image.open(io.BytesIO(img1)).resize((120, 90)).save(buf, format="JPEG", quality=80)
    img2 = buf.getvalue()
    img3 = _make_test_png(seed=999)  # different image

    a1 = analyze_image(img1)
    a2 = analyze_image(img2)
    a3 = analyze_image(img3)

    assert a1["hard"] is False and a1["phash"] is not None
    assert a1["blur"] > 0 and a1["brightness"] > 0
    assert hamming_distance(a1["phash"], a2["phash"]) <= 8
    assert hamming_distance(a1["phash"], a3["phash"]) > 8


def test_department_token_and_geohash():
    gh_area = compute_area_geohash("Nanded", "Vazirabad")
    gh_gps = compute_area_geohash("Nanded", "Vazirabad", lat=19.1538, lon=77.3103)
    assert len(gh_area) == 8
    assert len(gh_gps) == 6
    tok = build_incident_token("D001", gh_area, "C001", "HIGH", None, 482)
    parsed = parse_token(tok)
    assert parsed["department_code"] == "PWD"
    assert parsed["urgency_code"] == "L4"
    assert parsed["serial"] == 482 and parsed["legacy"] is False


def test_photo_match_clusters_cross_lingual_and_increases_urgency():
    with TestClient(app) as client:
        h1 = _register(client)
        h2 = _register(client)
        loc = f"PhotoLoc_{uuid.uuid4().hex[:6]}"
        photo = _make_test_png(seed=123)

        # Citizen 1 files in Marathi
        r1 = client.post("/api/intake/confirm", headers=h1, json={"draft": {
            "category_id": "C001",
            "category_confidence": 0.9,
            "description": f"रस्त्यावर मोठे खड्डे आहेत {loc}",
            "normalized_english": f"large potholes on road {loc}",
            "taluka": "Nanded",
            "locality": loc,
            "urgency": "MEDIUM",
            "language": "Marathi",
            "is_ready_for_confirmation": True,
        }})
        assert r1.status_code == 200, r1.text
        ref1 = r1.json()["reference_no"]
        assert r1.json()["incident_token"].startswith("PWD-")

        p1 = client.post(f"/api/grievances/{ref1}/photo", headers=h1, files={"file": ("p1.png", photo, "image/png")})
        assert p1.status_code == 200 and p1.json()["analysis"]["phash"] is not None

        # Citizen 2 files in English with different text in same taluka/locality and uploads same photo
        r2 = client.post("/api/intake/confirm", headers=h2, json={"draft": {
            "category_id": "C001",
            "category_confidence": 0.9,
            "description": f"Road surface damaged near {loc}",
            "normalized_english": f"road surface damaged near {loc}",
            "taluka": "Nanded",
            "locality": loc,
            "urgency": "MEDIUM",
            "language": "English",
            "is_ready_for_confirmation": True,
        }})
        assert r2.status_code == 200, r2.text
        ref2 = r2.json()["reference_no"]

        p2 = client.post(f"/api/grievances/{ref2}/photo", headers=h2, files={"file": ("p2.png", photo, "image/png")})
        assert p2.status_code == 200
        # Urgency escalated on match
        d2 = client.get(f"/api/grievances/{ref2}", headers=h2).json()
        assert d2["grievance"]["priority"] in ("L4", "L5", "L6")
        assert ref1 != ref2  # zero silent merge


def test_direct_form_submit_with_photo_token_and_escalation():
    with TestClient(app) as client:
        h1 = _register(client)
        h2 = _register(client)
        loc = f"FormLoc_{uuid.uuid4().hex[:6]}"
        photo = _make_test_png(seed=55)

        # Standalone complaint without match -> urgency stays MEDIUM
        r1 = client.post(
            "/api/grievances/submit",
            headers=h1,
            data={
                "description": f"रस्त्यावर मोठे खड्डे आहेत {loc}",
                "taluka": "Kinwat",
                "locality": loc,
                "pincode": "431601",
                "urgency": "MEDIUM",
            },
            files={"photo": ("road1.png", photo, "image/png")},
        )
        assert r1.status_code == 200, r1.text
        from tests.sync_helper import process_submitted
        b1 = process_submitted(r1.json())
        assert b1["incident_token"].startswith("PWD-431601-C001-")
        assert b1["urgency_escalated"] is False
        assert b1["photo_analysis"]["phash"] is not None

        # Second complaint in English with same photo & pincode -> matches & escalates urgency
        r2 = client.post(
            "/api/grievances/submit",
            headers=h2,
            data={
                "description": f"Deep potholes damaging vehicles near {loc}",
                "taluka": "Kinwat",
                "locality": loc,
                "pincode": "431601",
                "urgency": "MEDIUM",
            },
            files={"photo": ("road2.png", photo, "image/png")},
        )
        assert r2.status_code == 200, r2.text
        b2 = process_submitted(r2.json())
        # A match only suggests: urgency does not move until an officer confirms it.
        assert b2["urgency_escalated"] is False
        assert b2["duplicate_grouping"] is not None
        before = client.get(f"/api/grievances/{b2['reference_no']}", headers=h2).json()["grievance"]["priority"]
        _confirm_match(client, b2["reference_no"])
        after = client.get(f"/api/grievances/{b2['reference_no']}", headers=h2).json()["grievance"]
        assert int(after["priority"][1:]) == int(before[1:]) + 1
        assert after["incident_report_count"] >= 2
