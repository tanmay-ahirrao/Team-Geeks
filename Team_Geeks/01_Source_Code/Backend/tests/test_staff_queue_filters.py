"""Staff queue: search, overdue filter, sort and role scoping."""
import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c

def _citizen(client):
    r = client.post("/api/auth/register", json={"username": f"qf_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "Q"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

def _admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

def test_search_sort_overdue(client):
    c = _citizen(client); tag = uuid.uuid4().hex[:6]
    r = client.post("/api/grievances/submit", headers=c, data={"description": f"Street light broken zebra{tag} near bus stand", "taluka": "Nanded", "locality": "Bus Stand"})
    assert r.status_code == 200, r.text
    ref = r.json()["reference_no"]; a = _admin(client)
    res = client.get(f"/api/grievances?q=zebra{tag}", headers=a).json()
    assert res["total"] == 1 and res["items"][0]["reference_no"] == ref
    assert client.get(f"/api/grievances?q={ref.lower()}", headers=a).json()["total"] == 1
    for s in ("urgency", "due", "newest"):
        assert client.get(f"/api/grievances?sort={s}&overdue=true", headers=a).status_code == 200
    assert client.get("/api/grievances?sort=bogus", headers=a).status_code == 422
    assert client.get("/api/grievances?q=x", headers=c).status_code == 403
