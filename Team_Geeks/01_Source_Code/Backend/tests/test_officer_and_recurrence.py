"""Tests for sector-scoped officer queue, urgency ranking, mixed-dept routing, and recurrence verification."""
from account_helpers import portal_of
import uuid
from fastapi.testclient import TestClient
from app.main import app


def _login(client: TestClient, username: str, password: str):
    r = client.post("/api/auth/login", json={"username": username, "password": password, "portal": portal_of(username)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _cit(client: TestClient):
    r = client.post("/api/auth/register", json={
        "username": f"rec_{uuid.uuid4().hex[:8]}",
        "password": "Passw0rd!x",
        "full_name": "RecTester",
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_officer_sector_scoping_mixed_dept_and_urgency_ranking():
    with TestClient(app) as client:
        cit = _cit(client)
        pwd_off = _login(client, "GOV-PWD-001", "Officer@12345")
        wsd_off = _login(client, "GOV-WSD-002", "Officer@12345")

        loc = f"MixLoc_{uuid.uuid4().hex[:6]}"
        # 1. Pure PWD (D001) LOW priority
        r_pwd = client.post("/api/grievances/submit", headers=cit, data={
            "description": f"Small pothole near {loc}",
            "taluka": "Mahur", "locality": loc, "category_id": "C001", "urgency": "LOW",
        })
        assert r_pwd.status_code == 200, r_pwd.text
        from tests.sync_helper import process_submitted
        process_submitted(r_pwd.json(), category_id="C001")
        ref_pwd = r_pwd.json()["reference_no"]

        # 2. Mixed PWD + Water Supply (D001 + D002) HIGH priority
        r_mix = client.post("/api/grievances/submit", headers=cit, data={
            "description": f"Pothole on main road and water leak and pipe leak and water supply problem near {loc}",
            "taluka": "Mahur", "locality": loc, "category_id": "C001", "urgency": "HIGH",
        })
        assert r_mix.status_code == 200, r_mix.text
        b_mix = process_submitted(r_mix.json(), category_id="C001")
        ref_mix = b_mix["reference_no"]

        # Both PWD and WSD officers see the mixed-dept complaint; WSD does NOT see pure PWD complaint
        pwd_refs = [x["reference_no"] for x in client.get("/api/grievances?limit=200", headers=pwd_off).json()["items"]]
        wsd_refs = [x["reference_no"] for x in client.get("/api/grievances?limit=200", headers=wsd_off).json()["items"]]
        assert ref_mix in pwd_refs and ref_pwd in pwd_refs
        assert ref_mix in wsd_refs and ref_pwd not in wsd_refs

        # Queue is ranked by urgency (CRITICAL >= HIGH >= MEDIUM >= LOW)
        items = client.get("/api/grievances?limit=50", headers=pwd_off).json()["items"]
        rank = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}
        ranks = [rank.get(i["priority"], 1) for i in items]
        assert ranks == sorted(ranks, reverse=True)


def test_user_recurrence_claim_evaluation_verified_vs_unverified():
    with TestClient(app) as client:
        cit = _cit(client)
        loc_new = f"BrandNewLoc_{uuid.uuid4().hex[:6]}"

        # Unverified claim: no prior reports in Mahur / BrandNewLoc
        r_unv = client.post("/api/grievances/submit", headers=cit, data={
            "description": f"Streetlight off at {loc_new}",
            "taluka": "Mahur", "locality": loc_new, "category_id": "C009",
            "urgency": "LOW", "is_recurring": "true",
        })
        assert r_unv.status_code == 200, r_unv.text
        from tests.sync_helper import process_submitted
        b_unv = process_submitted(r_unv.json(), category_id="C009", is_recurring=True)
        assert b_unv["recurrence_evaluation"]["verified"] is False
        assert b_unv["recurrence_evaluation"]["matching_past_count"] == 0

        # A second report while the first is still open is a duplicate, not a recurrence
        r_dup = client.post("/api/grievances/submit", headers=cit, data={
            "description": f"Streetlight off at {loc_new}",
            "taluka": "Mahur", "locality": loc_new, "category_id": "C009",
            "urgency": "LOW", "is_recurring": "true",
        })
        assert process_submitted(r_dup.json(), category_id="C009", is_recurring=True)["recurrence_evaluation"]["verified"] is False

        # Once the first is resolved, the same problem at the same place counts
        admin = _login(client, "admin", "Admin@12345")
        r_done = client.patch(f"/api/grievances/{r_unv.json()['reference_no']}/status", headers=admin,
                              json={"status": "RESOLVED", "note": "fixed"})
        assert r_done.status_code == 200, r_done.text
        r_ver = client.post("/api/grievances/submit", headers=cit, data={
            "description": f"Streetlight still off repeatedly at {loc_new}",
            "taluka": "Mahur", "locality": loc_new, "category_id": "C009",
            "urgency": "LOW", "is_recurring": "true",
        })
        assert r_ver.status_code == 200, r_ver.text
        b_ver = process_submitted(r_ver.json(), category_id="C009", is_recurring=True)
        assert b_ver["recurrence_evaluation"]["verified"] is True
        assert b_ver["recurrence_evaluation"]["matching_past_count"] >= 1
        assert b_ver["priority"] in ("L3", "L4", "L5", "L6")
