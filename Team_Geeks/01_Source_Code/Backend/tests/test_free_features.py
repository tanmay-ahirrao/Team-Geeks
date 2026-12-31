"""Tests for the 9 free features: transparency stats, hotspots, CSV export, workload balancing, SLA extension, before/after photo."""
from account_helpers import portal_of
import io
import uuid
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app


def _make_png(seed: int) -> bytes:
    rng = np.random.default_rng(seed)
    arr = rng.integers(40, 210, size=(120, 160, 3), dtype=np.uint8)
    arr[20:80, 30:110] = 30
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def _cit(client: TestClient):
    r = client.post("/api/auth/register", json={
        "username": f"ff_{uuid.uuid4().hex[:8]}",
        "password": "Passw0rd!x",
        "full_name": "FreeTester",
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _login(client: TestClient, u: str, p: str):
    r = client.post("/api/auth/login", json={"username": u, "password": p, "portal": portal_of(u)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_public_stats_hotspots_and_csv_export():
    with TestClient(app) as client:
        pub = client.get("/api/public/stats")
        assert pub.status_code == 200
        assert "overall_resolution_rate_pct" in pub.json()

        off = _login(client, "GOV-PWD-001", "Officer@12345")
        hs = client.get("/api/analytics/hotspots", headers=off)
        assert hs.status_code == 200 and isinstance(hs.json(), list)

        csv_r = client.get("/api/export/grievances.csv", headers=off)
        assert csv_r.status_code == 200
        assert "reference_no,incident_token" in csv_r.text


def test_before_after_photo_verification_and_sla_extension():
    with TestClient(app) as client:
        cit = _cit(client)
        off = _login(client, "GOV-PWD-001", "Officer@12345")
        adm = _login(client, "admin", "Admin@12345")

        before_img = _make_png(11)
        after_img = _make_png(999)

        r = client.post(
            "/api/grievances/submit",
            headers=cit,
            data={"description": "Large pothole on road", "taluka": "Nanded", "locality": "Vazirabad", "category_id": "C001"},
            files={"photo": ("before.png", before_img, "image/png")},
        )
        assert r.status_code == 200, r.text
        from tests.sync_helper import process_submitted
        process_submitted(r.json(), category_id="C001")
        ref = r.json()["reference_no"]

        # Uploading the same 'before' photo as 'after' must be rejected (422)
        bad_after = client.post(
            f"/api/grievances/{ref}/resolution-photo",
            headers=off,
            files={"file": ("same.png", before_img, "image/png")},
        )
        assert bad_after.status_code == 422

        # Distinct 'after' photo succeeds
        good_after = client.post(
            f"/api/grievances/{ref}/resolution-photo",
            headers=off,
            files={"file": ("after.png", after_img, "image/png")},
        )
        assert good_after.status_code == 200
        assert good_after.json()["kind"] == "RESOLUTION"

        # Request SLA extension -> queued for approval -> approved by admin
        ext = client.post(
            f"/api/grievances/{ref}/request-sla-extension",
            headers=off,
            json={"extra_days": 3, "reason": "Waiting for asphalt batch"},
        )
        assert ext.status_code == 200 and ext.json()["status"] == "PENDING_APPROVAL"
        aid = ext.json()["approval_id"]
        app_r = client.post(f"/api/autonomy/approvals/{aid}/approve", headers=adm)
        assert app_r.status_code == 200 and app_r.json()["status"] == "APPROVED"
