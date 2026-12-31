"""Erasure and retention: nothing of one citizen is left behind, and nothing of anyone else is touched."""
import json
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agents.incident.models import briefs, ensure_tables, sends
from app.agents.insight.models import digests
from app.core.config import settings
from app.db import models as m
from app.db.session import SessionLocal, init_db, register_agent_models
from app.services import erasure
from scripts import retention

init_db()
register_agent_models()

# Kept on purpose, with the reason in docs/ERASURE.md.
KEPT_TEXT = {("audit_log", "summary"), ("sensitive_access_log", "reason")}


def rows(db):
    """Every row of every table as {(table, primary key): row}, decrypted."""
    out = {}
    for t in [*m.Base.metadata.sorted_tables, briefs, sends]:
        for r in db.execute(select(t)).mappings():
            out[(t.name, *(r[c.name] for c in t.primary_key.columns))] = dict(r)
    return out


class Citizen:
    def __init__(self, db):
        self.mark = "ZQ" + uuid.uuid4().hex[:10]           # in every piece of text this citizen supplied
        self.ref = "GRV-ER-" + uuid.uuid4().hex[:10].upper()
        x, ref, now = self.mark, self.ref, m._utcnow_naive()
        user = m.User(username="er_" + uuid.uuid4().hex[:10], full_name=x, password_hash="h", role="CITIZEN")
        db.add(user)
        db.flush()
        self.user_id, self.cid = user.id, f"citizen_{user.id}"
        db.add(m.Grievance(
            reference_no=ref, citizen_id=self.cid, status="CITIZEN_SATISFIED", raw_text=x, normalized_text=x,
            summary=x, urgency_evidence=x, recurrence_note=x, urgency_override_inputs=x, locality=x, landmark=x,
            asset_number=x, geohash=x, ward_or_village=x, nearby_landmark=x, nearby_landmark_m=12.0,
            idempotency_hash=x, latitude=19.1, longitude=73.1, original_latitude=19.2, original_longitude=73.2))
        db.flush()
        db.add_all([
            m.CitizenOriginal(reference_no=ref, text=x),
            m.FieldTask(reference_no=ref, worker_id=999999, status="VERIFIED", due_at=now, note=x),
            m.Attachment(grievance_id=ref, kind="CITIZEN", content_type="image/jpeg", data=x.encode(), analysis_json=x),
            m.Attachment(grievance_id=ref, kind="RESOLUTION", content_type="image/jpeg", data=x.encode()),
            m.LocationHistory(grievance_id=ref, kind="DEVICE_FIX", latitude=19.1, longitude=73.1, source="GPS",
                              actor="CITIZEN", note=x),
            m.StatusHistory(grievance_id=ref, to_status="RESOLVED", actor="OFFICER:t", note=x),
            m.Notification(grievance_id=ref, channel="EMAIL_SIMULATED", recipient=x, message=x, last_error=x),
            m.ApprovalRequest(grievance_id=ref, action_type="t", payload_json=x, reason=x),
            m.WorkOrder(grievance_id=ref, department_id="D001", assignee="t", mock_webhook_id="t", payload=x),
            m.SLAAlert(grievance_id=ref, breach_probability=0.5, reason=x, due_date=now),
            m.OfficerCorrection(reference_no=ref, kind="CATEGORY", corrected_value="C001", officer="t", reason=x,
                                text_snapshot=x),
            m.CitizenRating(reference_no=ref, citizen_id=self.cid, stars=4, comment=x),
            m.Decision(complaint_id=ref, verdict="HUMAN_REVIEW", reason=x),
            m.Job(complaint_id=ref, type="process_complaint", status="done", last_error=x),
            m.LearnedExample(complaint_id=ref, category_id="C001", clean_text=x, approved_by="t"),
            m.Consent(citizen_id=self.cid, reference_no=ref, purpose="grievance_processing", notice_version="1"),
            m.UserEmail(user_id=user.id, email=f"{x}@example.org"),
            m.EmailOtp(user_id=user.id, email=f"{x}@example.org", purpose="VERIFY_EMAIL", code_hash="h",
                       expires_at=now + timedelta(minutes=5)),
        ])
        tables = m.Base.metadata.tables
        db.execute(tables["ag_assessments"].insert().values(reference_no=ref, input_id="complaint", factors_json=x))
        db.execute(tables["ag_questions"].insert().values(reference_no=ref, factors_json="[]", answers_json=x))
        db.commit()


def mentions(row, people):
    keys = {k for p in people for k in (p.ref, p.cid)}
    ids = {p.user_id for p in people}
    return (any(v in keys for v in row.values() if isinstance(v, str))
            or row.get("user_id") in ids)


def forget(db, people):
    """Remove the rows this test made (children first)."""
    db.rollback()
    for t in [sends, *reversed(m.Base.metadata.sorted_tables)]:
        for r in db.execute(select(t)).mappings().all():
            own_account = t.name == "users" and r["id"] in {p.user_id for p in people}
            webhook = t.name == "webhook_deliveries" and any(p.ref in r["key"] for p in people)
            if own_account or webhook or mentions(r, people):
                db.execute(t.delete().where(*(c == r[c.name] for c in t.primary_key.columns)))
    db.commit()


@pytest.fixture()
def world():
    db = SessionLocal()
    ensure_tables(db)
    db.commit()
    a, b = Citizen(db), Citizen(db)
    incident = m.Incident(root_grievance_id=b.ref, category_id="C001", taluka="t", locality="l")
    db.add(incident)
    db.flush()
    incident_id = incident.id
    for p in (a, b):
        db.add(m.IncidentMember(incident_id=incident_id, grievance_id=p.ref, similarity=1.0, match_reason=p.mark))
    brief_id = "er-" + uuid.uuid4().hex[:8]
    db.execute(briefs.insert().values(incident_id=brief_id, updated_at="t", body=json.dumps(
        {"members": [a.ref, b.ref], "how_many": 2, "root_cause": {"text": a.mark, "cites": [a.ref]}})))
    db.commit()
    yield db, a, b, brief_id
    forget(db, [a, b])
    db.execute(briefs.delete().where(briefs.c.incident_id == brief_id))
    db.query(m.IncidentMember).filter(m.IncidentMember.incident_id == incident_id).delete()
    db.query(m.Incident).filter(m.Incident.id == incident_id).delete()
    db.commit()
    db.close()


def leftovers(db, person, ignore=()):
    low = person.mark.lower()
    found = set()
    for key, row in rows(db).items():
        for column, value in row.items():
            text = value.decode("latin-1") if isinstance(value, bytes) else str(value)
            if low in text.lower() and (key[0], column) not in KEPT_TEXT and key[0] not in ignore:
                found.add((key[0], column))
    return found


def assert_only_touched(before, after, a, brief_id):
    """Every row that changed or went belongs to A, apart from the shared group brief."""
    a_orders = {r["id"] for k, r in before.items() if k[0] == "work_orders" and r["grievance_id"] == a.ref}
    for key, row in before.items():
        if after.get(key) == row or key == ("ag_incident_briefs", brief_id):
            continue
        own = mentions(row, [a]) or (key[0] == "users" and row["id"] == a.user_id) \
            or (key[0] == "webhook_deliveries" and row["work_order_id"] in a_orders)
        assert own, f"changed another row: {key}"


def check_brief(db, a, b, brief_id):
    body = json.loads(db.execute(select(briefs.c.body).where(briefs.c.incident_id == brief_id)).scalar_one())
    assert body["root_cause"] is None and body["members"] == [a.ref, b.ref] and body["how_many"] == 2


def test_account_erasure_leaves_nothing_of_a_and_all_of_b(world):
    db, a, b, brief_id = world
    before, b_had = rows(db), leftovers(db, b)
    assert ("citizen_originals", "text") in leftovers(db, a)
    erasure.erase_account(db, db.get(m.User, a.user_id))
    db.commit()
    db.expire_all()
    assert leftovers(db, a) == set()
    assert leftovers(db, b) == b_had
    assert_only_touched(before, rows(db), a, brief_id)
    check_brief(db, a, b, brief_id)


def test_retention_run_leaves_nothing_of_old_case_and_all_of_the_other(world, monkeypatch):
    db, a, b, brief_id = world
    long_ago = m._utcnow_naive() - timedelta(days=4000)
    db.query(m.Grievance).filter(m.Grievance.reference_no == a.ref).update({"updated_at": long_ago})
    db.query(m.EmailOtp).filter(m.EmailOtp.user_id == a.user_id).update({"expires_at": long_ago})
    db.commit()
    monkeypatch.setattr(settings, "RETENTION_DAYS", 3650)
    before, b_had = rows(db), leftovers(db, b)
    assert retention.main(["--apply"]) == 0
    db.expire_all()
    # the account stays (retention is per case), so the name and verified address stay with it
    assert leftovers(db, a, ignore=("users", "user_emails")) == set()
    assert leftovers(db, b) == b_had
    assert_only_touched(before, rows(db), a, brief_id)


def test_repair_cleans_cases_erased_before_this_version(world, monkeypatch):
    db, a, b, _ = world
    g = db.query(m.Grievance).filter(m.Grievance.reference_no == a.ref).one()
    g.raw_text = erasure.GONE                       # as the old code left it: originals and field note still there
    db.commit()
    monkeypatch.setattr(settings, "RETENTION_DAYS", 0)
    b_had = leftovers(db, b)
    assert retention.main(["--repair"]) == 0        # dry run
    assert db.get(m.CitizenOriginal, a.ref) is not None
    assert retention.main(["--repair", "--apply"]) == 0
    db.expire_all()
    assert db.get(m.CitizenOriginal, a.ref) is None
    assert db.query(m.FieldTask.note).filter(m.FieldTask.reference_no == a.ref).scalar() is None
    assert leftovers(db, b) == b_had


def test_every_table_is_listed_in_the_erasure_document():
    doc = (Path(__file__).resolve().parents[1] / "docs" / "ERASURE.md").read_text(encoding="utf-8")
    names = set(m.Base.metadata.tables) | {briefs.name, sends.name, digests.name}
    assert sorted(n for n in names if f"`{n}`" not in doc) == []
