"""Another citizen's or another department's reference number must give 404 (role mismatch gives 403), and change nothing."""
import io
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.core.config import settings
from tests.security.conftest_world import World


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        yield World(c)


def _png():
    b = io.BytesIO(); Image.new("RGB", (8, 8), "red").save(b, "PNG"); return b.getvalue()


# (method, path template, json body / files, roles that have the route)
def _calls(ref):
    p = f"/api/grievances/{ref}"
    return [
        ("GET", p, None, "case"), ("GET", p + "/photos", None, "case"),
        ("GET", p + "/nearby", None, "staff"), ("GET", p + "/location", None, "staff"),
        ("POST", p + "/dispute", {"json": {"dispute_reason": "not fixed at all"}}, "citizen"),
        ("POST", p + "/confirm-resolution", {"json": {}}, "citizen"),
        ("POST", p + "/rate", {"json": {"stars": 5, "comment": "ok"}}, "citizen"),
        ("POST", p + "/photo", {"files": {"file": ("a.png", _png(), "image/png")}}, "citizen"),
        ("PATCH", p + "/status", {"json": {"status": "IN_PROGRESS", "note": "x"}}, "staff"),
        ("POST", p + "/urgency/raise", {"json": {"level": "L5", "note": "x" * 12}}, "staff"),
        ("POST", p + "/urgency/lower", {"json": {"level": "L1", "note": "x" * 12}}, "officer"),
        ("POST", p + "/review/reviewed", {"json": {"code": "x", "note": "x" * 12}}, "staff"),
        ("POST", p + "/flag-wrong-dept", {"json": {"department_id": "D002", "reason": "wrong department"}}, "staff"),
        ("POST", p + "/request-sla-extension", {"json": {"extra_days": 2, "reason": "needs materials"}}, "staff"),
        ("POST", p + "/resolution-photo", {"files": {"file": ("a.png", _png(), "image/png")}}, "staff"),
        ("POST", p + "/translate", {"json": {"text": "hello", "target": "mr"}}, "staff"),
        ("POST", p + "/correct-category", {"json": {"category_id": "C002", "reason": "wrong"}}, "staff"),
        ("POST", p + "/location/correct", {"json": {"latitude": 19.1, "longitude": 77.3, "accuracy_m": 5, "note": "n"}}, "staff"),
        ("PATCH", p + "/assign", {"json": {"department_id": "D002", "assignee": "x"}}, "admin"),
    ]


ROLE_OF = {"citizenA": "citizen", "citizenB": "citizen", "officerX": "officer", "officerY": "officer", "admin": "admin"}
ALLOWED = {"case": {"citizen", "officer", "admin"}, "staff": {"officer", "admin"}, "citizen": {"citizen"}, "officer": {"officer"}, "admin": {"admin"}}


def _snapshot(w):
    d = w.c.get(f"/api/grievances/{w.ref}", headers=w.admin).json()
    g = d["grievance"]
    return {k: g.get(k) for k in ("status", "priority", "assigned_to", "taluka", "locality", "raw_text")} | {"n_history": len(d.get("history") or d.get("status_history") or [])}


@pytest.mark.parametrize("attacker", ["citizenB", "officerY"])
def test_foreign_reference_gives_404_and_changes_nothing(world, attacker):
    w = world
    before = _snapshot(w)
    for method, path, kw, who in _calls(w.ref):
        r = w.c.request(method, path, headers=w.actors[attacker], **(kw or {}))
        role = ROLE_OF[attacker]
        if role in ALLOWED[who]:
            assert r.status_code == 404, f"{attacker} {method} {path} -> {r.status_code} {r.text[:80]}"      # decision 1: 404, not 403
        else:
            assert r.status_code == 403, f"{attacker} {method} {path} -> {r.status_code}"
        assert w.ref not in r.text and "NEEDLE" not in r.text
    assert _snapshot(w) == before


def test_owner_and_own_department_are_not_blocked(world):
    w = world
    for actor, path in (("citizenA", f"/api/grievances/{w.ref}"), ("officerX", f"/api/grievances/{w.ref}"), ("admin", f"/api/grievances/{w.ref}"),
                        ("citizenA", f"/api/grievances/{w.ref}/photos"), ("officerX", f"/api/grievances/{w.ref}/nearby")):
        assert w.c.get(path, headers=w.actors[actor]).status_code == 200, (actor, path)


def test_existing_and_missing_reference_look_the_same_to_outsiders(world):
    w = world
    a = w.c.get(f"/api/grievances/{w.ref}", headers=w.citB)
    b = w.c.get("/api/grievances/GRV-2026-NOPE00", headers=w.citB)
    assert (a.status_code, a.text) == (b.status_code, b.text)


def test_citizen_lists_never_reach_other_citizens(world):
    w = world
    for q in ("", "?limit=500", "?limit=1&offset=0", "?offset=1000", "?status=NEW", "?citizen_id=1"):
        body = w.c.get("/api/my/grievances" + q, headers=w.citB)
        assert body.status_code in (200, 422)
        assert w.ref not in body.text and w.sref not in body.text


def test_officer_lists_are_department_scoped(world):
    w = world
    for p in ("/api/grievances", "/api/grievances?limit=200", "/api/grievances?search=NEEDLE_ROUTINE", "/api/grievances/history",
              "/api/export/grievances.csv", "/api/analytics/hotspots", "/api/incidents", "/api/sla/alerts", "/api/autonomy/approvals"):
        r = w.c.get(p, headers=w.offY)
        assert r.status_code == 200
        assert w.ref not in r.text and "NEEDLE_ROUTINE" not in r.text, p
    for p in ("/api/grievances", "/api/export/grievances.csv", "/api/grievances/history", "/api/analytics/hotspots"):
        assert w.c.get(p, headers=w.offN).status_code == 403


def test_mass_assignment_is_ignored(world):
    w = world
    r = w.c.post("/api/auth/register", json={"username": "mass_x_" + w.ref[-5:].lower(), "password": "Passw0rd!x", "role": "ADMIN",
                                              "is_active": False, "department_id": "D001", "id": 1, "password_hash": "x"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "CITIZEN" and r.json()["user"]["department_id"] is None
    body = {"draft": {**__import__("tests.security.conftest_world", fromlist=["x"]).ROUTINE, "citizen_id": "citizen_1", "status": "RESOLVED",
                      "reference_no": "GRV-1-HACK", "department_id": "D002", "created_at": "2001-01-01"}}
    r = w.c.post("/api/intake/confirm", json=body, headers=w.citB)
    assert r.status_code == 200
    ref = r.json()["reference_no"]
    g = w.c.get(f"/api/grievances/{ref}", headers=w.citB).json()["grievance"]
    assert ref != "GRV-1-HACK" and g["status"] != "RESOLVED"
    assert w.c.get(f"/api/grievances/{ref}", headers=w.citA).status_code == 404       # still not A's case
    uid = w.users["B"]["id"]
    for patch in ({"role": "ADMIN"}, {"is_active": False}, {"department_id": "D001"}, {"password": "Passw0rd!y"}):
        assert w.c.patch(f"/api/admin/users/{uid}", json=patch, headers=w.citB).status_code == 403
        assert w.c.patch(f"/api/admin/users/{uid}", json=patch, headers=w.offX).status_code == 403
    assert w.c.post("/api/admin/users", json={"username": "evil_admin", "password": "Passw0rd!x", "role": "ADMIN"}, headers=w.offX).status_code == 403
    me = w.c.get("/api/auth/me", headers=w.citB).json()
    assert me["role"] == "CITIZEN" and me["is_active"] is True


def test_admin_cannot_demote_or_deactivate_self(world):
    w = world
    me = w.c.get("/api/auth/me", headers=w.admin).json()
    assert w.c.patch(f"/api/admin/users/{me['id']}", json={"role": "CITIZEN"}, headers=w.admin).status_code == 409
