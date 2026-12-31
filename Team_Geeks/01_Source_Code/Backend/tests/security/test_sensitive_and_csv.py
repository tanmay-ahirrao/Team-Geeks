"""Sensitive complaints: no identity or exact location outside the owner; CSV formula injection."""
import csv, io, re
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.services.csv_safe import cell
from tests.security.conftest_world import World, SENSITIVE, ROUTINE
from tests.security.route_matrix import ROUTES

LAT, LON = 19.99731, 73.78912


@pytest.fixture(scope="module")
def world():
    mp = pytest.MonkeyPatch()
    for f in ("AGENTS_ENABLED", "AGENT_ASSESSOR_ENABLED", "AGENT_DUPLICATE_ENABLED", "QUEUE_RANKING_ENABLED"):
        mp.setattr(settings, f, True)
    with TestClient(app) as c:
        w = World(c)
        w.s2 = c.post("/api/intake/confirm", json={"draft": {**SENSITIVE, "latitude": LAT, "longitude": LON}}, headers=w.citA).json()["reference_no"]
        yield w
    mp.undo()


def _gets(w):
    for r in ROUTES:
        if r["kind"] == "api" and "GET" in r["method"] and not r["auth"].startswith("manual"):
            p = re.sub(r"\{(ref_no|ref|reference_no)\}", w.s2, r["path"])
            yield re.sub(r"\{[a-z_]+\}", "1", p)


def test_no_identity_or_exact_location_anywhere_for_non_owners(world):
    w = world
    ident = [w.users["A"]["username"], "Citizen A Fullname"]
    place = [str(LAT), str(LON)]
    for p in _gets(w):
        for who in ("officerX", "officerY", "admin", "citizenB", "anonymous"):
            r = w.c.get(p, headers=w.actors[who])
            if r.status_code != 200:
                continue
            if p == "/api/admin/users":                 # the user list is the account directory, not case data
                continue
            for n in ident + place:
                assert n not in r.text, f"{who} {p} leaked {n!r}"
            if who != "admin":                          # staff outside the case, citizens, anonymous: not even the text
                assert "NEEDLE_SENSITIVE" not in r.text, f"{who} {p} leaked the complaint text"


def test_sensitive_case_not_in_public_data_or_other_citizens(world):
    w = world
    for p in ("/api/public/stats", "/api/announcements", "/api/geo/map-config"):
        assert w.s2 not in w.c.get(p).text
    assert w.s2 not in w.c.get("/api/my/grievances", headers=w.citB).text


def test_sensitive_case_skipped_by_clustering_and_similar(world):
    w = world
    r = w.c.post("/api/grievances/similar", json={"description": "Boys tease the girls near the bus stand", "taluka": "Degloor", "locality": "Bus Stand Area"},
                 headers=w.citB)
    assert w.s2 not in r.text and w.sref not in r.text
    from app.db.session import SessionLocal
    from app.db.models import IncidentMember
    db = SessionLocal()
    try:
        assert db.query(IncidentMember).filter(IncidentMember.grievance_id.in_([w.s2, w.sref])).count() == 0
    finally:
        db.close()


def test_sensitive_case_not_in_officer_exports(world):
    w = world
    for who in ("officerX", "officerY"):
        body = w.c.get("/api/export/grievances.csv", headers=w.actors[who]).text
        assert str(LAT) not in body and str(LON) not in body and w.users["A"]["username"] not in body


def test_audit_log_has_no_secrets_or_identity_text(world):
    w = world
    logs = w.c.get("/api/audit-logs?limit=300", headers=w.admin).text
    for n in ("Passw0rd!x", "Admin@12345", "Officer@12345", "NEEDLE_SENSITIVE", str(LAT)):
        assert n not in logs


# ---- CSV formula injection ----
@pytest.mark.parametrize("v", ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", "\n=1"])
def test_cell_guard(v):
    assert cell(v).startswith("'")


def test_cell_guard_keeps_normal_text_and_numbers():
    assert cell("Station Road") == "Station Road" and cell(5) == 5 and cell(None) is None


def test_export_neutralises_formula_in_locality(world):
    w = world
    evil = '=HYPERLINK("http://evil.example","x")'
    r = w.c.post("/api/intake/confirm", json={"draft": {**ROUTINE, "locality": evil}}, headers=w.citB)
    assert r.status_code == 200
    rows = list(csv.reader(io.StringIO(w.c.get("/api/export/grievances.csv", headers=w.admin).text.lstrip("\ufeff"))))
    col = rows[0].index("locality")
    cells = [row[col] for row in rows[1:]]
    assert any(c.startswith("'=HYPERLINK") for c in cells) and not any(c.startswith("=") for c in cells)
