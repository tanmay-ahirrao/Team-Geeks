"""T9: silent citizens. Flag urgent silent cases, remind about unanswered questions, never read silence as agreement."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.agents.assessor.models import AgQuestion
from app.core.config import settings
from app.db.models import AuditLog, Grievance, Notification, StatusHistory
from app.db.session import SessionLocal
from app.main import app
from app.services import silent_citizens
from app.services.scheduler import run_periodic_cycle

NOW = datetime(2026, 5, 10, 10, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(client, monkeypatch):
    monkeypatch.setattr(settings, "SILENT_CITIZEN_ENABLED", True)
    monkeypatch.setattr(settings, "AGENTS_ENABLED", True)
    monkeypatch.setattr(settings, "AGENT_ASSESSOR_ENABLED", True)
    s = SessionLocal()
    yield s
    s.close()


def _case(db, hours, *, priority="L3", waiting="answer", masked=False, dept="D001"):
    ref = f"GRV-SIL-{uuid.uuid4().hex[:8].upper()}"
    since = (NOW - timedelta(hours=hours)).replace(tzinfo=None)
    status = "RESOLVED" if waiting == "confirmation" else "IN_PROGRESS"
    db.add(Grievance(reference_no=ref, citizen_id="citizen_silent", raw_text="water leak", language="English",
                     category_id="C001", department_id=dept, taluka="Nanded", locality="Cidco",
                     priority=priority, status=status, identity_mask=masked))
    db.flush()
    if waiting == "answer":
        db.add(AgQuestion(reference_no=ref, factors_json='["danger"]', created_at=since))
    else:
        db.add(StatusHistory(grievance_id=ref, from_status="IN_PROGRESS", to_status="RESOLVED",
                             actor="OFFICER", timestamp=since))
    db.commit()
    return ref


def _flags(db, ref):
    return db.query(AuditLog).filter(AuditLog.affected_record == ref, AuditLog.tool_action == "silent_flag").count()


def _reminders(db, ref):
    return db.query(Notification).filter(Notification.idempotency_key.like(f"silent_rem:{ref}:%")).count()


def _status(db, ref):
    g = db.query(Grievance).filter_by(reference_no=ref).one()
    db.refresh(g)
    return g.status, g.priority


def test_urgent_is_flagged_at_24h_and_reminded_at_48h_once(db):
    ref = _case(db, 25, priority="L4")
    silent_citizens.run(db, now=NOW)
    assert (_flags(db, ref), _reminders(db, ref)) == (1, 0)
    for _ in range(2):
        silent_citizens.run(db, now=NOW + timedelta(hours=24))
    assert (_flags(db, ref), _reminders(db, ref)) == (1, 1)
    assert _status(db, ref) == ("IN_PROGRESS", "L4")


def test_not_urgent_gets_a_reminder_only_and_only_after_48h(db):
    early, late = _case(db, 30), _case(db, 49)
    silent_citizens.run(db, now=NOW)
    assert (_flags(db, early), _reminders(db, early)) == (0, 0)
    assert (_flags(db, late), _reminders(db, late)) == (0, 1)


def test_masked_case_is_flagged_and_never_messaged(db):
    ref = _case(db, 60, masked=True)
    silent_citizens.run(db, now=NOW)
    assert (_flags(db, ref), _reminders(db, ref)) == (1, 0)


def test_unconfirmed_resolution_is_flagged_and_never_closed(db):
    ref = _case(db, 30, priority="L5", waiting="confirmation")
    silent_citizens.run(db, now=NOW)
    assert (_flags(db, ref), _reminders(db, ref)) == (1, 0)
    assert _status(db, ref)[0] == "RESOLVED"


def test_answering_takes_the_case_off_the_list(db):
    ref = _case(db, 60, priority="L4")
    assert ref in {i["reference_no"] for i in silent_citizens.find_silent(db, NOW)}
    db.query(AgQuestion).filter_by(reference_no=ref).one().answers_json = "{}"
    db.commit()
    assert ref not in {i["reference_no"] for i in silent_citizens.find_silent(db, NOW)}


def test_flag_off_does_nothing(client, db, monkeypatch):
    monkeypatch.setattr(settings, "SILENT_CITIZEN_ENABLED", False)
    ref = _case(db, 90, priority="L5")
    assert "silent_citizens" not in run_periodic_cycle(db, now=NOW)
    assert (_flags(db, ref), _reminders(db, ref)) == (0, 0)
    admin = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"}).json()
    assert client.get("/api/silent-cases", headers={"Authorization": f"Bearer {admin['access_token']}"}).status_code == 404


def test_scheduler_runs_the_check(db):
    ref = _case(db, 60, priority="L4")
    assert "silent_citizens" in run_periodic_cycle(db, now=NOW)
    assert (_flags(db, ref), _reminders(db, ref)) == (1, 1)


def test_officer_sees_only_own_department(client, db):
    mine, other = _case(db, 24 * 400, priority="L5", dept="D001"), _case(db, 24 * 400, priority="L5", dept="D002")
    r = client.post("/api/auth/login", json={"username": "officer", "password": "Officer@12345", "portal": "junior"})   # D001
    res = client.get("/api/silent-cases", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert res.status_code == 200
    refs = {i["reference_no"] for i in res.json()["items"]}
    assert mine in refs and other not in refs
