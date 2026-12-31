"""v9 CSV exports: grievances (staff, scoped), taluka equity and hotspots (admin only)."""
from account_helpers import portal_of, senior_id
import csv
import io
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _admin(c):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()["access_token"]}


def _citizen(c):
    r = c.post("/api/auth/register", json={"username": f"csv_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "C"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _officer(c, dept):
    u = f"csvoff_{uuid.uuid4().hex[:6]}"
    c.post("/api/admin/users", headers=_admin(c), json={"username": u, "password": "Officer#1234", "role": "JUNIOR", "reports_to": senior_id(), "department_id": dept, "full_name": "O"})
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": "Officer#1234", "portal": portal_of(u)}).json()["access_token"]}


def _rows(resp):
    assert resp.status_code == 200, resp.text
    assert resp.content.startswith(b"\xef\xbb\xbf")            # BOM so Excel reads Marathi/Hindi correctly
    assert resp.headers["content-type"].startswith("text/csv")
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))


def test_grievance_csv_has_location_columns_and_blocks_formula_injection(client):
    h = _citizen(client)
    r = client.post("/api/grievances/submit", headers=h, data={
        "description": f"Water pipe leaking on main road {uuid.uuid4().hex[:6]}", "taluka": "Nanded",
        "locality": "=HYPERLINK(\"http://evil\")", "latitude": "19.1383", "longitude": "77.3210"})
    assert r.status_code == 200, r.text
    ref = r.json()["reference_no"]
    rows = _rows(client.get("/api/export/grievances.csv", headers=_admin(client)))
    head = rows[0]
    for col in ("latitude", "longitude", "location_source", "location_flag", "sensitive", "overdue", "language"):
        assert col in head
    row = next(x for x in rows[1:] if x[0] == ref)
    rec = dict(zip(head, row))
    assert rec["locality"].startswith("'=")                    # neutralised, not executable in Excel
    assert rec["latitude"] and rec["location_source"] == "GPS"


def test_grievance_csv_filters_and_access(client):
    assert client.get("/api/export/grievances.csv").status_code == 401
    assert client.get("/api/export/grievances.csv", headers=_citizen(client)).status_code == 403
    rows = _rows(client.get("/api/export/grievances.csv?status=RESOLVED&days=3650", headers=_admin(client)))
    st = rows[0].index("status")
    assert all(r[st] == "RESOLVED" for r in rows[1:])


def test_officer_csv_is_department_scoped(client):
    rows = _rows(client.get("/api/export/grievances.csv", headers=_officer(client, "D009")))
    i, j = rows[0].index("department_id"), rows[0].index("secondary_department_id")
    assert all("D009" in (r[i], r[j]) for r in rows[1:])


def test_equity_and_hotspot_csv_admin_only(client):
    off = _officer(client, "D002")
    for path in ("/api/export/equity.csv", "/api/export/hotspots.csv"):
        assert client.get(path, headers=off).status_code == 403
        assert client.get(path, headers=_citizen(client)).status_code == 403
    eq = _rows(client.get("/api/export/equity.csv?days=90", headers=_admin(client)))
    assert eq[0][:3] == ["taluka", "total", "open"]
    hs = _rows(client.get("/api/export/hotspots.csv?days=30", headers=_admin(client)))
    assert hs[0][-1] == "reference_nos"
