"""Stored photos carry pixels only: no EXIF/GPS, and the exact photo GPS is not kept in the analysis JSON."""
import io
import json
import uuid
import numpy as np
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.db.models import Attachment
from app.services.image_analyzer import strip_metadata


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _jpeg_with_gps(seed=3) -> bytes:
    rng = np.random.default_rng(seed)
    a = rng.integers(40, 210, size=(240, 320, 3), dtype=np.uint8)
    a[40:160, 60:220] = 30
    im = Image.fromarray(a, mode="RGB")
    ex = Image.Exif()
    ex[0x010F] = "SecretCam"
    gps = ex.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (19.0, 9.0, 0.0), "E", (77.0, 19.0, 0.0)
    b = io.BytesIO()
    im.save(b, format="JPEG", exif=ex)
    return b.getvalue()


def test_strip_metadata_removes_exif_gps():
    raw = _jpeg_with_gps()
    assert Image.open(io.BytesIO(raw)).getexif().get_ifd(0x8825), "fixture must contain GPS"
    clean = strip_metadata(raw, "image/jpeg")
    ex = Image.open(io.BytesIO(clean)).getexif()
    assert not ex.get_ifd(0x8825) and 0x010F not in ex and b"SecretCam" not in clean
    assert Image.open(io.BytesIO(clean)).size == (320, 240)


def test_uploaded_photo_is_stored_clean(client):
    r = client.post("/api/auth/register", json={"username": f"pp_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "P"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    sub = client.post("/api/grievances/submit", headers=h, data={"description": "Street light broken near the market", "taluka": "Umri", "locality": "Market"},
                      files={"photo": ("a.jpg", _jpeg_with_gps(), "image/jpeg")})
    assert sub.status_code == 200, sub.text
    ref = sub.json()["reference_no"]
    db = SessionLocal()
    try:
        a = db.query(Attachment).filter(Attachment.grievance_id == ref).first()
        assert a is not None and not Image.open(io.BytesIO(a.data)).getexif().get_ifd(0x8825) and b"SecretCam" not in a.data
        assert a.analysis_json is None  # photo analysis is deferred to the Phase 2 worker
        from app.api.endpoints import _stored_analysis
        from app.services.image_analyzer import analyze_image
        stored = json.loads(_stored_analysis(analyze_image(_jpeg_with_gps())))
        assert "gps" not in stored and stored.get("had_gps") is True
    finally:
        db.close()
