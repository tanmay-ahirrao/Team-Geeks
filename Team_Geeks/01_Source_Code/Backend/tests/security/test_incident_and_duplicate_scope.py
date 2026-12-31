"""S-10: duplicate-agent endpoints and incident member actions are department scoped (flags on)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.db.models import Incident, IncidentMember
from app.db.session import SessionLocal
from tests.security.conftest_world import World, ROUTINE, SENSITIVE


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        w = World(c)
        w.ref_b = c.post("/api/intake/confirm", json={"draft": ROUTINE}, headers=w.citB).json()["reference_no"]
        db = SessionLocal()
        inc = Incident(root_grievance_id=w.ref, category_id="C001", taluka="Nanded", locality="Station Road", report_count=2)
        db.add(inc); db.flush()
        m = IncidentMember(incident_id=inc.id, grievance_id=w.ref_b, similarity=0.9)
        db.add(m); db.commit()
        w.inc_id, w.member_id = inc.id, m.id
        db.close()
        yield w


@pytest.fixture(autouse=True)
def flags(monkeypatch):
    for f in ("AGENTS_ENABLED", "AGENT_DUPLICATE_ENABLED"):
        monkeypatch.setattr(settings, f, True)


def test_incident_view_own_department_only(world):
    w = world
    assert w.c.get(f"/api/agents/duplicate/incidents/{w.inc_id}", headers=w.offX).status_code == 200
    assert w.c.get(f"/api/agents/duplicate/incidents/{w.inc_id}", headers=w.admin).status_code == 200
    for who in (w.offY, w.citA, w.citB):
        r = w.c.get(f"/api/agents/duplicate/incidents/{w.inc_id}", headers=who)
        assert r.status_code in (403, 404) and w.ref not in r.text and w.ref_b not in r.text
    assert w.c.get(f"/api/agents/duplicate/incidents/{w.inc_id}", headers=w.offN).status_code == 403


def test_case_pairs_own_department_only(world):
    w = world
    assert w.c.get(f"/api/agents/duplicate/cases/{w.ref}", headers=w.offX).status_code == 200
    assert w.c.get(f"/api/agents/duplicate/cases/{w.ref}", headers=w.offY).status_code == 404
    assert w.c.get(f"/api/agents/duplicate/cases/{w.ref}", headers=w.citB).status_code == 403
    assert w.c.get(f"/api/agents/duplicate/cases/{w.sref}", headers=w.offX).status_code == 404      # sensitive: never offered here


def test_incident_list_and_member_actions_scoped(world):
    w = world
    assert w.ref_b not in w.c.get("/api/incidents", headers=w.offY).text
    for act in ("confirm", "reject"):
        r = w.c.post(f"/api/incidents/members/{w.member_id}/{act}", headers=w.offY)
        assert r.status_code == 404, (act, r.status_code, r.text[:80])
        assert w.c.post(f"/api/incidents/members/{w.member_id}/{act}", headers=w.citB).status_code == 403
        assert w.c.post(f"/api/incidents/members/{w.member_id}/{act}", headers=w.offN).status_code == 403
    db = SessionLocal(); m = db.get(IncidentMember, w.member_id); assert m.status == "SUGGESTED"; db.close()
