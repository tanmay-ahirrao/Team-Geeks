"""Track D: queue ranking. Each test uses its own department, so an officer's view holds only its own cases."""
import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func

from tests.conftest import delete_newer_rows, ensure_department
from app.core.config import settings
from app.core.security import get_current_user
from app.db import models as m
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import queue_ranking as Q
from app.services import scheduler, urgency
from app.services.clustering import clustering_engine

NOW = datetime(2026, 12, 16, 12, 0, 0)
TABLES = (m.Grievance, m.StatusHistory, m.AuditLog, m.Notification, m.Incident, m.IncidentMember, m.QueueAlert)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    """Flag on, and remove everything a test inserted (the test database is shared)."""
    init_db()
    monkeypatch.setattr(settings, "QUEUE_RANKING_ENABLED", True)
    db = SessionLocal()
    marks = {t: db.query(func.max(t.id)).scalar() or 0 for t in TABLES}
    db.close()
    yield
    app.dependency_overrides.pop(get_current_user, None)
    db = SessionLocal()
    delete_newer_rows(db, marks)
    db.close()


@pytest.fixture
def dept():
    return f"DQ{uuid.uuid4().hex[:8]}"


def officer(dept):
    return SimpleNamespace(role="JUNIOR", department_id=dept, username="o", id=1)


ADMIN = SimpleNamespace(role="ADMIN", department_id=None, username="a", id=2)


def case(dept, level="L3", factors=None, days=0, citizen=None, category=None, **over):
    db = SessionLocal()
    ref = f"GRV-Q-{uuid.uuid4().hex[:8]}"
    cat = category or db.query(m.Category).filter(m.Category.sensitive.is_(False),
                                                  m.Category.identity_hiding.is_(False)).first().category_id
    data = dict(reference_no=ref, citizen_id=citizen or f"citizen_{uuid.uuid4().hex[:6]}",
                raw_text="PRIVATE-WORDS about the complaint", status="TRIAGED", priority=level, urgency_level=level,
                factor_scores=json.dumps(factors or {}), category_id=cat, department_id=dept, taluka="Nanded",
                locality="CIDCO", created_at=NOW - timedelta(days=days), due_date=NOW + timedelta(days=5))
    data.update(over)
    ensure_department(db, data["department_id"])
    ensure_department(db, data.get("secondary_department_id"))
    db.add(m.Grievance(**data))
    db.flush()
    for d in (data["department_id"], data.get("secondary_department_id")):
        if d and not db.query(m.GrievanceTask).filter_by(reference_no=ref, department_id=d).first():
            db.add(m.GrievanceTask(reference_no=ref, category_id=cat, department_id=d,
                                   status=data["status"], due_date=data["due_date"]))
    db.commit()
    db.close()
    return ref


def incident(*refs, confirmed=None):
    """refs[0] is the root; `confirmed` = the members an officer confirmed (default: all)."""
    db = SessionLocal()
    confirmed = refs if confirmed is None else confirmed
    inc = m.Incident(root_grievance_id=refs[0], status="CONFIRMED" if confirmed else "SUGGESTED",
                     report_count=len(refs), category_id="C001", taluka="Nanded", locality="CIDCO")
    db.add(inc)
    db.flush()
    for r in refs:
        db.add(m.IncidentMember(incident_id=inc.id, grievance_id=r, similarity=0.9,
                                status="CONFIRMED" if r in confirmed else "SUGGESTED"))
    db.commit()
    out = inc.id
    db.close()
    return out


def queue(user, now=NOW, **kw):
    db = SessionLocal()
    out = Q.queue_for(db, user, now=now, **kw)
    db.close()
    return out


def refs(user, **kw):
    return [i["reference_no"] for i in queue(user, **kw)["items"]]


def alerts(user, now=NOW):
    db = SessionLocal()
    out = Q.alerts_for(db, user, now=now)["items"]
    db.close()
    return out


def sweep(now=NOW):
    db = SessionLocal()
    n = Q.raise_alerts(db, now=now)
    db.close()
    return n


def set_case(ref, fn):
    db = SessionLocal()
    g = db.query(m.Grievance).filter_by(reference_no=ref).first()
    fn(db, g)
    db.commit()
    db.close()


# -- order -----------------------------------------------------------------------------------------------
def test_old_l3_with_many_reports_stays_below_a_new_l5(dept):
    l3 = [case(dept, "L3", {"danger": 30, "duration": 14}, days=20) for _ in range(6)]
    incident(*l3)
    l5 = case(dept, "L5", {"danger": 40, "people_affected": 20})
    items = queue(officer(dept))["items"]
    assert [i["level"] for i in items] == ["L5", "L3"]
    assert items[0]["reference_no"] == l5 and items[0]["rank_score"] == 60
    assert items[1]["rank_score"] == 69                          # higher score, still below


def test_every_level_sorts_before_the_one_under_it(dept):
    for level in urgency.LEVELS:
        case(dept, level, days=0 if level != "L1" else 40)
    assert [i["level"] for i in queue(officer(dept))["items"]] == list(reversed(urgency.LEVELS))


def test_score_within_level_then_older_first(dept):
    low = case(dept, days=1)                                     # 30 + 1
    high = case(dept, factors={"danger": 30, "duration": 5})     # 35
    older = case(dept, days=30, factors={"danger": 30})          # 30 + 15 = 45
    newer = case(dept, days=16, factors={"danger": 30})          # 45, newer
    assert refs(officer(dept)) == [older, newer, high, low]


def test_l6_uses_the_same_score_then_age(dept):
    a = case(dept, "L6", days=2)                                 # 75 + 2
    b = case(dept, "L6", {"danger": 40, "people_affected": 20, "vulnerable": 15, "duration": 15})   # 90
    assert refs(officer(dept)) == [b, a]


# -- score -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("level,factors,want", [
    ("L4", {}, 45),                                              # unknown factors: bottom of the band
    ("L1", {}, 0),
    ("L2", {"danger": 40, "vulnerable": 15}, 29),                # officer override or cap: top of the band
    ("L5", {"duration": 5}, 60),
    ("L6", {"danger": 40, "people_affected": 20, "vulnerable": 15, "duration": 15, "essential_service": 10}, 100),
    ("L3", {"danger": 999, "duration": "lots"}, 30),             # invalid values are unknown
])
def test_severity_stays_inside_the_level_band(level, factors, want):
    assert Q.severity(m.Grievance(priority=level, factor_scores=json.dumps(factors))) == want


def test_waiting_and_citizen_caps_and_time_passing(dept):
    a = case(dept, days=3)
    assert queue(officer(dept))["items"][0]["rank_score"] == 33
    assert queue(officer(dept), now=NOW + timedelta(days=2))["items"][0]["rank_score"] == 35
    assert queue(officer(dept), now=NOW + timedelta(days=400))["items"][0]["rank_score"] == 45   # capped at 15
    group = [case(dept, "L4") for _ in range(9)]
    incident(*group)
    top = queue(officer(dept))["items"][0]
    assert top["extra_citizens"] == 8 and top["rank_score"] == 55 and a     # citizen points capped at 10


def test_officer_override_takes_effect_at_once(dept):
    a, b = case(dept, "L6", {"danger": 40}), case(dept, "L4")
    assert refs(officer(dept)) == [a, b]
    set_case(a, lambda db, g: urgency.lower(db, g, "L2", "checked on site", "officer"))
    items = queue(officer(dept))["items"]
    assert [i["reference_no"] for i in items] == [b, a] and items[1]["severity"] == 29
    assert {"OFFICER_OVERRIDE", "HELD_IN_LEVEL_BAND"} <= {r["code"] for r in items[1]["reasons"]}


def test_new_evidence_takes_effect_at_once(dept):
    a, b = case(dept, "L4"), case(dept, "L3")
    set_case(b, lambda db, g: urgency.apply(db, g, input_id="dispute:1", source="dispute", floor="L5", reason="x"))
    assert refs(officer(dept)) == [b, a]


# -- incidents -------------------------------------------------------------------------------------------
def test_confirmed_incident_is_one_entry_at_highest_level(dept):
    root, high = case(dept, "L2", days=4), case(dept, "L5", {"danger": 40, "people_affected": 20})
    suggested = case(dept, "L4")
    iid = incident(root, high, suggested, confirmed=(root, high))
    items = queue(officer(dept))["items"]
    assert len(items) == 2
    top = items[0]
    assert top["incident_id"] == iid and top["level"] == "L5" and top["reference_no"] == high
    assert set(top["reference_nos"]) == {root, high}
    assert (top["severity"], top["waiting_days"], top["extra_citizens"], top["rank_score"]) == (60, 4, 1, 66)
    assert items[1]["reference_no"] == suggested and items[1]["incident_id"] is None


def test_suggested_incident_is_not_merged(dept):
    a, b = case(dept), case(dept)
    incident(a, b, confirmed=())
    assert len(queue(officer(dept))["items"]) == 2


def test_repeated_confirm_counts_once(dept):
    a, b = case(dept), case(dept)
    iid = incident(a, b, confirmed=())
    db = SessionLocal()
    for _ in range(2):
        for member in db.query(m.IncidentMember).filter_by(incident_id=iid).all():
            assert clustering_engine.confirm_member(member.id, "officer", db)
    db.close()
    items = queue(officer(dept))["items"]
    assert len(items) == 1 and items[0]["extra_citizens"] == 1


def test_only_open_cases_including_reopened(dept):
    keep = [case(dept, status=s) for s in Q.OPEN if s != "SENSITIVE_HOLD"]
    case(dept, status="SENSITIVE_HOLD")
    case(dept, status="RESOLVED")
    case(dept, status="CITIZEN_SATISFIED")
    assert set(refs(officer(dept))) == set(keep)


# -- permissions and privacy -----------------------------------------------------------------------------
def test_departments(dept):
    other = dept + "B"
    mine, theirs = case(dept, "L2"), case(other, "L5")
    shared = case(other, "L1", secondary_department_id=dept)
    assert refs(officer(dept)) == [mine, shared]
    assert refs(officer(None)) == []
    assert {mine, theirs, shared} <= set(refs(ADMIN, limit=100_000))


def test_incident_across_departments(dept):
    other = dept + "B"
    mine, theirs = case(dept, "L2"), case(other, "L6")
    incident(mine, theirs)
    a, b = queue(officer(dept))["items"][0], queue(officer(other))["items"][0]
    assert a["level"] == b["level"] == "L6" and a["rank_score"] == b["rank_score"]
    assert a["reference_nos"] == [mine] and a["other_department_reports"] == 1
    assert theirs not in json.dumps(a) and a["department_ids"] == [dept]


def test_sensitive_details_are_withheld_and_never_merged(dept):
    a = case(dept, "L6", identity_mask=True, status="SENSITIVE_HOLD")
    b = case(dept, "L6", identity_mask=True)
    incident(a, b)                                               # a group left over from before Track C
    sweep(NOW + timedelta(days=30))
    items = queue(ADMIN, limit=100_000)["items"]
    items = [i for i in items if i["reference_no"] in {a, b}]
    assert len(items) == 2 and all(i["sensitive"] and i["incident_id"] is None for i in items)
    for row in items + alerts(ADMIN):
        if row.get("reference_no") in {a, b} or row.get("grievance_id") in {a, b}:
            assert not {"category", "taluka", "locality", "due_date", "citizen_id"} & set(row)
    assert "PRIVATE-WORDS" not in json.dumps([items])


# -- alerts ----------------------------------------------------------------------------------------------
def test_alerts_are_raised_once_and_change_nothing(dept):
    emergency = case(dept, "L6")
    late = case(dept, "L2", due_date=NOW - timedelta(days=1))
    case(dept, "L2")
    db = SessionLocal()
    before = [db.query(t).count() for t in (m.StatusHistory, m.Notification)]
    db.close()
    sweep()
    sweep()
    got = alerts(officer(dept))
    assert sorted((a["kind"], a["reference_no"]) for a in got) == sorted([("L6", emergency), ("DEADLINE", late)])
    db = SessionLocal()
    assert [db.query(t).count() for t in (m.StatusHistory, m.Notification)] == before
    assert [db.query(m.Grievance).filter_by(reference_no=r).first().priority for r in (emergency, late)] == ["L6", "L2"]
    db.close()


def test_alert_permissions_and_closed_cases(dept):
    a = case(dept, "L6")
    case(dept + "B", "L6")
    sweep()
    assert [x["reference_no"] for x in alerts(officer(dept))] == [a] and alerts(officer(None)) == []
    set_case(a, lambda db, g: setattr(g, "status", "RESOLVED"))
    assert alerts(officer(dept)) == []


def test_missing_due_date_uses_category_sla(dept):
    a = case(dept, due_date=None, days=60)
    sweep()
    assert [(x["kind"], x["reference_no"]) for x in alerts(officer(dept))] == [("DEADLINE", a)]


def test_scheduler_cycle_raises_alerts_only_with_flag_on(dept, monkeypatch):
    monkeypatch.setattr(scheduler, "evaluate_ticket_ladder", lambda *a, **k: [])
    monkeypatch.setattr(scheduler, "flush_outbox", lambda *a, **k: {"sent": 0, "failed": 0})
    case(dept, "L6")
    db = SessionLocal()
    monkeypatch.setattr(settings, "QUEUE_RANKING_ENABLED", False)
    count = db.query(m.QueueAlert).count()
    assert "queue_alerts" not in scheduler.run_periodic_cycle(db, now=NOW)
    assert Q.raise_alerts(db, now=NOW) == 0 and db.query(m.QueueAlert).count() == count
    monkeypatch.setattr(settings, "QUEUE_RANKING_ENABLED", True)
    assert scheduler.run_periodic_cycle(db, now=NOW)["queue_alerts"] >= 1
    assert scheduler.run_periodic_cycle(db, now=NOW)["queue_alerts"] == 0
    db.close()


# -- API -------------------------------------------------------------------------------------------------
def test_api_is_staff_only_and_off_by_default(dept, monkeypatch):
    a = case(dept, "L6")
    sweep()
    with TestClient(app) as client:
        assert client.get("/api/queue").status_code == 401
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="CITIZEN", department_id=None)
        assert client.get("/api/queue").status_code == client.get("/api/queue/alerts").status_code == 403
        app.dependency_overrides[get_current_user] = lambda: officer(dept)
        assert client.get("/api/queue").json()["items"][0]["reference_no"] == a
        assert client.get("/api/queue/alerts").json()["items"][0]["reference_no"] == a
        assert client.get("/api/queue?limit=1&offset=1").json()["items"] == []
        monkeypatch.setattr(settings, "QUEUE_RANKING_ENABLED", False)
        assert client.get("/api/queue").status_code == client.get("/api/queue/alerts").status_code == 404
    assert type(settings).model_fields["QUEUE_RANKING_ENABLED"].default is False
