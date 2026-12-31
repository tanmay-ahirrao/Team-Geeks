"""Tests for 30-category / 20-department routing accuracy and token consistency on v4."""
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.token_service import DEPT_SHORT_CODES, parse_token


def _register(client: TestClient):
    r = client.post("/api/auth/register", json={
        "username": f"rt_{uuid.uuid4().hex[:8]}",
        "password": "Passw0rd!x",
        "full_name": "RouteTester",
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin(client: TestClient):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_dept_short_codes_match_official_20_departments():
    expected = {
        "D001": "PWD", "D002": "WSD", "D003": "SAN", "D004": "HLT", "D005": "ELE",
        "D006": "REV", "D007": "RUR", "D008": "MNC", "D009": "WCD", "D010": "SOC",
        "D011": "EDU", "D012": "TRN", "D013": "AGR", "D014": "VET", "D015": "FCS",
        "D016": "POL", "D017": "WSC", "D018": "CHD", "D019": "DIS", "D020": "GEN",
    }
    assert DEPT_SHORT_CODES == expected


@pytest.mark.parametrize("desc,expected_prefix", [
    ("Primary health centre doctor is absent and medicines missing", "HLT-"),
    ("Land record 7/12 satbara mutation ferfar delayed in tahsil", "REV-"),
    ("Government school classroom roof leaking and teacher absent", "EDU-"),
    ("Farmer crop loss and fertilizer shortage in krishi kendra", "AGR-"),
    ("Veterinary hospital closed for sick cattle and livestock", "VET-"),
    ("Ration shop dealer refusing wheat and rice PDS quota", "FCS-"),
    ("Heavy rain flooding and storm damage near river bank", "DIS-"),
    ("Blocked drainage gutter overflowing sewage on street", "SAN-"),
    ("Widow pension scheme payment delayed for 4 months", "SOC-"),
    ("Bus stop shelter broken at MSRTC stand", "TRN-"),
    ("Something unusual happened near my house please check", "GEN-"),
])
def test_complaints_route_to_exact_department_never_blind_pwd(desc, expected_prefix):
    with TestClient(app) as client:
        h = _register(client)
        r = client.post("/api/grievances/submit", headers=h, data={
            "description": desc,
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "pincode": "431601",
        })
        assert r.status_code == 200, r.text
        from tests.sync_helper import process_submitted
        ev = process_submitted(r.json())
        tok = ev["incident_token"]
        assert tok.startswith(expected_prefix), f"Expected {expected_prefix} for '{desc}', got {tok}"


def test_reroute_updates_token_prefix():
    with TestClient(app) as client:
        h = _register(client)
        adm = _admin(client)
        r = client.post("/api/grievances/submit", headers=h, data={
            "description": "Something unusual happened near my house please check",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "pincode": "431601",
        })
        from tests.sync_helper import process_submitted
        ev = process_submitted(r.json())
        ref = r.json()["reference_no"]
        assert ev["incident_token"].startswith("GEN-")

        rr = client.patch(f"/api/grievances/{ref}/assign", headers=adm, json={
            "department_id": "D002",
            "assignee": "Water Officer",
        })
        assert rr.status_code == 200, rr.text
        parsed = parse_token(rr.json()["incident_token"])
        assert parsed["department_code"] == "WSD"
