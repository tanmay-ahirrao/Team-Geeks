"""Erasing a citizen's personal data, on request or after the retention period.

The case rows stay (reference, category, department, taluka, dates, status) so counts and performance figures remain
true. Free text, photos, exact location and contact details are removed. Consent records and the audit log are kept as
evidence of what was done. Backups keep the old data until they are rotated out.
Every table and file, and why anything is kept, is listed in docs/ERASURE.md."""
from __future__ import annotations

from datetime import timedelta

import json

from sqlalchemy import inspect, or_
from sqlalchemy.orm import Session

from app.agents.incident.models import briefs
from app.db import models as m
from app.db.session import register_agent_models

GONE = "[erased]"
CLOSED = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED", "REJECTED")
# (table, column that holds the case reference, free-text or location columns)
FIELDS = [
    (m.Grievance, "reference_no", ("raw_text", "normalized_text", "summary", "urgency_evidence", "recurrence_note",
                                   "urgency_override_inputs", "latitude", "longitude", "locality",
                                   "original_latitude", "original_longitude", "landmark", "asset_number", "geohash",
                                   "ward_or_village", "nearby_landmark", "nearby_landmark_m", "idempotency_hash")),
    (m.StatusHistory, "grievance_id", ("note",)),
    (m.Notification, "grievance_id", ("message", "recipient", "last_error")),
    (m.ApprovalRequest, "grievance_id", ("payload_json", "reason")),
    (m.WorkOrder, "grievance_id", ("payload",)),
    (m.SLAAlert, "grievance_id", ("reason",)),
    (m.OfficerCorrection, "reference_no", ("text_snapshot", "reason")),
    (m.CitizenRating, "reference_no", ("comment",)),
    (m.Decision, "complaint_id", ("reason",)),
    (m.Job, "complaint_id", ("last_error",)),
    (m.FieldTask, "reference_no", ("note",)),
    (m.IncidentMember, "grievance_id", ("match_reason",)),
]
DROP = [(m.PhotoEvidence, "grievance_id"), (m.Attachment, "grievance_id"), (m.LocationHistory, "grievance_id"), (m.LearnedExample, "complaint_id"),
        (m.CitizenOriginal, "reference_no")]


def _erase_agent_rows(db: Session, refs: list) -> None:
    """Agent tables hold quotes, answers and tool arguments taken from the case."""
    register_agent_models()
    tables = m.Base.metadata.tables
    for name in ("ag_events", "ag_runs", "ag_pending", "ag_cm_state", "ag_reviews", "ag_assessments",
                 "ag_questions", "ag_verify_results"):
        table = tables[name]
        db.execute(table.delete().where(table.c.reference_no.in_(refs)))
    pairs = tables["ag_duplicate_pairs"]
    db.execute(pairs.delete().where(or_(pairs.c.ref_a.in_(refs), pairs.c.ref_b.in_(refs),
                                        pairs.c.joiner_ref.in_(refs))))


def _clear_incident_briefs(db: Session, refs: list) -> None:
    """A group brief may hold a model's guess at the cause, written from its members' cases. Counts and references stay."""
    if not inspect(db.connection()).has_table(briefs.name):      # created the first time the incident agent runs
        return
    gone = set(refs)
    for incident_id, body in db.execute(briefs.select().with_only_columns(briefs.c.incident_id, briefs.c.body)).all():
        data = json.loads(body)
        if data.get("root_cause") and gone.intersection(data.get("members", [])):
            data["root_cause"] = None
            db.execute(briefs.update().where(briefs.c.incident_id == incident_id)
                       .values(body=json.dumps(data, ensure_ascii=False)))


def erase_cases(db: Session, refs: list) -> int:
    """Does not commit."""
    if not refs:
        return 0
    for model, key, columns in FIELDS:
        for row in db.query(model).filter(getattr(model, key).in_(refs)):
            for name in columns:
                column = model.__table__.columns.get(name)
                if column is not None and getattr(row, name) is not None:
                    setattr(row, name, None if column.nullable else GONE)
            if model is m.Notification and row.status != "SENT":
                row.status = "SKIPPED"
    for model, key in DROP:
        db.query(model).filter(getattr(model, key).in_(refs)).delete(synchronize_session=False)
    _erase_agent_rows(db, refs)
    _clear_incident_briefs(db, refs)
    return len(refs)


def open_cases(db: Session, citizen_id: str) -> int:
    return db.query(m.Grievance).filter(m.Grievance.citizen_id == citizen_id, m.Grievance.status.notin_(CLOSED)).count()


def erase_account(db: Session, user: m.User) -> int:
    """Does not commit. The caller has checked that no case is open."""
    refs = [r for (r,) in db.query(m.Grievance.reference_no).filter(m.Grievance.citizen_id == f"citizen_{user.id}")]
    erase_cases(db, refs)
    for model in (m.UserEmail, m.EmailOtp):
        db.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
    user.username, user.full_name, user.is_active = f"deleted_{user.id}", "", False
    user.password_hash = GONE
    user.token_version = int(user.token_version or 0) + 1
    db.add(m.AuditLog(actor="SYSTEM", tool_action="account_erased", affected_record=user.username,
                      summary=f"Account erased at the citizen's request ({len(refs)} closed cases)."))
    return len(refs)


def expired_refs(db: Session, days: int) -> list:
    """Closed cases untouched for `days` that have not been erased yet."""
    cutoff = m._utcnow_naive() - timedelta(days=days)
    rows = db.query(m.Grievance).filter(m.Grievance.status.in_(CLOSED), m.Grievance.updated_at < cutoff)
    return [g.reference_no for g in rows if g.raw_text != GONE]


def erased_refs(db: Session) -> list:
    """Cases already erased. Running erase_cases on them again removes what an earlier version left behind."""
    rows = db.query(m.Grievance).filter(m.Grievance.status.in_(CLOSED))
    return [g.reference_no for g in rows if g.raw_text == GONE]


def purge_old_codes(db: Session, days: int, apply: bool) -> int:
    """Sign-in codes hold an email address, including for sign-ups that were never finished. Does not commit."""
    old = db.query(m.EmailOtp).filter(m.EmailOtp.expires_at < m._utcnow_naive() - timedelta(days=days))
    return old.delete(synchronize_session=False) if apply else old.count()
