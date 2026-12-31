"""PRD Track 6: AI audit rows are written as AI_SYSTEM, with the specific name in agent_name and the model recorded."""
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.models import AuditLog
from app.db.session import SessionLocal, init_db
from app.main import app

APP = Path(__file__).resolve().parents[1] / "app"
AI_NAMES = sorted({name for p in APP.rglob("*.py")
                   for name in re.findall(r"""["'](AI_[A-Z_]+(?::[a-z_]+)?)["']""", p.read_text(encoding="utf-8"))
                   if name.startswith(("AI_AGENT", "AI_ACTION", "AI_WORKER", "AI_DUP", "AI_LEARN", "AI_DISPATCH", "AI_RECUR",
                                       "AI_ROUTING", "AI_SAFETY_MODEL", "AI_INTAKE", "AI_AUTONOMY", "AI_SCHED", "AI_SLA"))
                   and name not in ("AI_SYSTEM", "AI_AGENT:")})


def _write(actor, **extra):
    init_db()
    with SessionLocal() as db:
        row = AuditLog(actor=actor, tool_action="t6", affected_record=f"T6-{uuid.uuid4().hex[:8]}", summary="t6", **extra)
        db.add(row)
        db.commit()
        return row.actor, row.agent_name, row.model_name


def test_the_source_scan_finds_the_names():
    assert {"AI_WORKER", "AI_ACTION_AGENT", "AI_DUPLICATE_ENGINE", "AI_LEARNING", "AI_DISPATCHER"} <= set(AI_NAMES)


@pytest.mark.parametrize("name", AI_NAMES)
def test_every_ai_name_in_the_code_is_written_as_ai_system(name):
    actor, agent_name, _ = _write(name)
    assert actor == "AI_SYSTEM" and agent_name == name


def test_a_given_agent_name_is_kept():
    assert _write("AI_AGENT:sentinel", agent_name="sentinel")[:2] == ("AI_SYSTEM", "sentinel")


@pytest.mark.parametrize("name", ["SYSTEM", "CITIZEN", "officer:ai_kumar", "AI_KUMAR", "TOKEN_SERVICE"])
def test_people_and_non_ai_actors_are_unchanged(name):
    assert _write(name)[:2] == (name, None)


def test_audit_api_shows_model_name_and_old_rows():
    init_db()
    ref = f"T6-{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:       # a row written by an older version, bypassing the new rule
        db.execute(AuditLog.__table__.insert().values(actor="AI_DUPLICATE_ENGINE", tool_action="t6", affected_record=ref, summary="old"))
        db.commit()
    with TestClient(app) as client:
        token = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()["access_token"]
        rows = client.get("/api/audit-logs?limit=300", headers={"Authorization": f"Bearer {token}"}).json()
    old = [r for r in rows if r["affected_record"] == ref][0]
    assert old["actor"] == "AI_DUPLICATE_ENGINE" and old["model_name"] is None


def test_duplicate_engine_row_records_the_model():
    from app.db.models import Grievance
    from app.services.clustering import clustering_engine
    from app.services.normalizer import normalize_to_english
    init_db()
    with SessionLocal() as db:
        place = f"T6-{uuid.uuid4().hex[:8]}"
        cases = [Grievance(reference_no=f"T6-{uuid.uuid4().hex[:12]}", raw_text=text, normalized_text=normalize_to_english(text),
                           category_id="C009", citizen_id="track6", taluka=place, locality="Shivaji Nagar", status="TRIAGED")
                 for text in ("The street light in our lane is not working", "Street light in our lane not working since Monday")]
        db.add_all(cases)
        db.commit()
        assert clustering_engine.check_and_cluster(cases[1], db) is not None
        row = db.query(AuditLog).filter_by(affected_record=cases[1].reference_no, tool_action="suggest_incident_cluster").one()
        assert (row.actor, row.agent_name, row.model_name) == ("AI_SYSTEM", "AI_DUPLICATE_ENGINE", "rules")
