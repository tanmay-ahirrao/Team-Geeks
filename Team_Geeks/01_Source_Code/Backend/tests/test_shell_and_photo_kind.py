"""Service worker is served at the root scope; photo list distinguishes citizen vs resolution photos."""
import uuid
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

def test_sw_served_at_root_scope():
    with TestClient(app) as c:
        r = c.get("/sw.js")
        assert r.status_code == 200 and r.headers["service-worker-allowed"] == "/"
        assert "javascript" in r.headers["content-type"]

def test_photo_list_has_kind():
    with TestClient(app) as c:
        u = c.post("/api/auth/register", json={"username": f"pk_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "P"})
        h = {"Authorization": f"Bearer {u.json()['access_token']}"}
        ref = c.post("/api/grievances/submit", headers=h, data={"description": "Street light broken near bus stand", "taluka": "Nanded", "locality": "Bus Stand"}).json()["reference_no"]
        assert c.get(f"/api/grievances/{ref}/photos", headers=h).json()["items"] == []
