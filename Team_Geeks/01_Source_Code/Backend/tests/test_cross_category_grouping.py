"""Complaints of different category AND department must not be grouped just because they share place words."""
import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from tests.sync_helper import process_submitted


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _user(client):
    r = client.post("/api/auth/register", json={"username": f"cc_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "C"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _file(client, h, text, loc, taluka, cat):
    r = client.post("/api/grievances/submit", headers=h, data={"description": text, "taluka": taluka, "locality": loc, "category_id": cat})
    assert r.status_code == 200, r.text
    return process_submitted(r.json(), category_id=cat)


def test_different_category_and_department_are_not_grouped(client):
    taluka = "Kinwat"
    a = _file(client, _user(client), "Street light is broken near the old bus stand on Station Road, very dark at night", "Station Road", taluka, "C009")
    b = _file(client, _user(client), "Large pothole near the old bus stand on Station Road, two bikes have fallen already", "Station Road", taluka, "C021")
    assert not b.get("duplicate_grouping"), "street-light and transport complaints were grouped"
    assert a["incident_token"] != b["incident_token"]


def test_same_category_still_groups(client):
    taluka = "Hadgaon"
    a = _file(client, _user(client), "Street light not working near the market chowk for many days, very dark", "Market Chowk", taluka, "C009")
    b = _file(client, _user(client), "Street light not working near the market chowk for many days, very dark", "Market Chowk", taluka, "C009")
    assert b.get("duplicate_grouping") and a["incident_token"] != b["incident_token"]
    adm = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'admin', 'password': 'Admin@12345', 'portal': 'admin'}).json()['access_token']}"}
    incs = client.get("/api/incidents?limit=200", headers=adm).json()
    m_id = next(m["member_id"] for i in incs for m in i["members"] if m["grievance_id"] == b["reference_no"])
    assert client.post(f"/api/incidents/members/{m_id}/confirm", headers=adm).status_code == 200
    b_after = client.get(f"/api/grievances/{b['reference_no']}", headers=adm).json()["grievance"]
    assert a["incident_token"] == b_after["incident_token"]
