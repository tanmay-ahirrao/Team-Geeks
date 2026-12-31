"""Evidence photo upload: validation, ownership, limits."""
import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app

import io
import numpy as np
from PIL import Image


def _png() -> bytes:
    """A real, decodable image (the server now re-encodes every stored photo)."""
    a = np.random.default_rng(1).integers(40, 210, size=(120, 160, 3), dtype=np.uint8)
    a[20:80, 30:110] = 30
    b = io.BytesIO()
    Image.fromarray(a, mode="RGB").save(b, format="PNG")
    return b.getvalue()


PNG = _png()

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c

def _citizen(client):
    r = client.post("/api/auth/register", json={"username": f"ph_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "P"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

def _file(client, h):
    r = client.post("/api/intake/confirm", headers=h, json={"draft": {"description": "Street light broken near bus stand"}})
    assert r.status_code == 200, r.text
    return r.json()["reference_no"]

def test_photo_flow(client):
    h = _citizen(client); ref = _file(client, h)
    r = client.post(f"/api/grievances/{ref}/photo", headers=h, files={"file": ("a.png", PNG, "image/png")})
    assert r.status_code == 200
    pid = r.json()["id"]
    assert client.get(f"/api/grievances/{ref}/photos", headers=h).json()["items"] == [{"id": pid, "kind": "CITIZEN"}]
    g = client.get(f"/api/photos/{pid}", headers=h)
    assert g.status_code == 200 and g.headers["content-type"] == "image/png"
    # other citizen cannot see it
    assert client.get(f"/api/photos/{pid}", headers=_citizen(client)).status_code == 404

def test_photo_rejects_non_image_and_limit(client):
    h = _citizen(client); ref = _file(client, h)
    r = client.post(f"/api/grievances/{ref}/photo", headers=h, files={"file": ("x.png", b"<html>nope", "image/png")})
    assert r.status_code == 415
    for _ in range(3):
        assert client.post(f"/api/grievances/{ref}/photo", headers=h, files={"file": ("a.png", PNG, "image/png")}).status_code == 200
    assert client.post(f"/api/grievances/{ref}/photo", headers=h, files={"file": ("a.png", PNG, "image/png")}).status_code == 409
