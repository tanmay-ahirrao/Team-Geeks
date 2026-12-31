"""Citizen escalation and revisit (PRD v6 Track 11).

The stored status for ESCALATED_REVIEW is DISPUTED_REOPENED. Senior first, then admin; each level once.
The 3-day review deadline lives here and never touches the complaint's own due date.
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core import roles
from app.db.models import AuditLog, EscalationReview, FieldTask, Grievance, Notification, User
from app.services import staff_scope, two_department

SENIOR, ADMIN = "SENIOR", "ADMIN"
REVIEW_DAYS = 3
_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def open_review(db, ref):
    return db.query(EscalationReview).filter(EscalationReview.reference_no == ref,
                                             EscalationReview.closed_at.is_(None)).first()


def _used(db, ref):
    return {r for (r,) in db.query(EscalationReview.level).filter(EscalationReview.reference_no == ref)}


def _senior_of(db, g):
    junior = db.query(User).filter(User.role == roles.JUNIOR, User.reports_to.isnot(None),
                                   User.department_id == (g.department_id or staff_scope.UNROUTED_OWNER)).first()
    senior = db.get(User, junior.reports_to) if junior else None
    return senior if senior and senior.is_active else None


def _admins(db):
    return db.query(User).filter(User.role == roles.ADMIN, User.is_active.is_(True)).order_by(User.id).all()


def next_level(db, g):
    used = _used(db, g.reference_no)
    if ADMIN in used:
        raise HTTPException(409, "This complaint has already been reviewed at the highest level.")
    return ADMIN if SENIOR in used or _senior_of(db, g) is None else SENIOR


def _tell(db, user, ref, key, message):
    key = f"{key}:{user.id}"[:120]
    if not db.query(Notification.id).filter(Notification.idempotency_key == key).first():
        db.add(Notification(grievance_id=ref, channel="IN_APP", recipient=user.username[:100],
                            message=message, status="DELIVERED", idempotency_key=key))


def start(db, g, level, reason):
    """Open the review and give the complaint to that level. The caller commits."""
    two_department.reopen_all(db, g.reference_no, "CITIZEN_DISPUTE", "citizen escalated")
    row = EscalationReview(reference_no=g.reference_no, level=level, reason=reason[:1000],
                           created_at=_now(), due_at=_now() + timedelta(days=REVIEW_DAYS))
    db.add(row)
    db.flush()
    if level == SENIOR:
        people = [_senior_of(db, g)]
        g.owner_level = "SUPERVISOR"
    else:
        people = _admins(db)
        g.owner_level = "SENIOR_OFFICER"
    if people:
        g.owner_user_id, g.assigned_to = people[0].id, people[0].username
    for user in people:
        _tell(db, user, g.reference_no, f"esc:{row.id}",
              f"Case {g.reference_no} was escalated. Review it within {REVIEW_DAYS} days.")
    db.add(AuditLog(actor="CITIZEN", tool_action="escalation_opened", affected_record=g.reference_no,
                    summary=f"Escalated to {level}."))
    return row


def close(row, outcome, by=None, note=None):
    row.closed_at, row.outcome, row.closed_by, row.note = _now(), outcome, by, note


def guard(db, user, ref):
    """While a review is open the junior can only look, and an admin-level review belongs to the admin."""
    row = open_review(db, ref)
    if row is None:
        return
    if user.role == roles.JUNIOR:
        raise HTTPException(403, "This complaint is under escalation review. Only a senior or admin can act.")
    if row.level == ADMIN and user.role != roles.ADMIN:
        raise HTTPException(403, "This escalation is now with the administrator.")


def citizen_view(db, g):
    row = open_review(db, g.reference_no)
    last = (db.query(EscalationReview).filter(EscalationReview.reference_no == g.reference_no)
            .order_by(EscalationReview.id.desc()).first())
    return {"can_escalate": g.status == "RESOLVED" and ADMIN not in _used(db, g.reference_no),
            "open": row is not None,
            "review_due": row.due_at.isoformat() + "Z" if row else None,
            "rejected_reason": last.note if row is None and last and last.outcome == "REJECTED" else None}


def listing(db, user):
    q = db.query(EscalationReview).filter(EscalationReview.closed_at.is_(None))
    if user.role != roles.ADMIN:
        q = q.filter(EscalationReview.level == SENIOR)
    rows = q.order_by(EscalationReview.due_at).all()
    seen = staff_scope.allowed_refs(db, user, [r.reference_no for r in rows]) if user.role != roles.ADMIN else None
    return [{"id": r.id, "reference_no": r.reference_no, "level": r.level, "reason": r.reason,
             "review_due": r.due_at.isoformat() + "Z", "overdue": r.due_at < _now(), "photo_id": r.photo_id}
            for r in rows if seen is None or r.reference_no in seen]


def reject(db, user, review_id, reason):
    from app.services import lifecycle
    from app.services.autonomy import notify_status_change

    row = db.query(EscalationReview).filter(EscalationReview.id == review_id).with_for_update().first()
    g = db.query(Grievance).filter(Grievance.reference_no == row.reference_no).first() if row else None
    if g is None or not staff_scope.can_see(db, user, g):
        raise HTTPException(404, "Escalation not found")
    if row.closed_at is not None:
        raise HTTPException(409, "This escalation has already been decided.")
    guard(db, user, g.reference_no)
    actor = f"{user.role}:{user.username}"
    close(row, "REJECTED", actor[:80], reason)
    for job in db.query(FieldTask).filter(FieldTask.reference_no == g.reference_no,
                                          FieldTask.status.notin_(("VERIFIED", "CLOSED"))):
        job.status = "CLOSED"
    db.flush()
    lifecycle.transition(db, g, "RESOLVED", actor=actor, note=f"Escalation rejected: {reason}")
    notify_status_change(g, "RESOLVED", db)
    db.commit()
    return {"reference_no": g.reference_no, "status": g.status}


def sweep(db):
    """A missed senior review goes to the admin. Safe to run repeatedly."""
    for row in db.query(EscalationReview).filter(EscalationReview.closed_at.is_(None)).all():
        g = db.query(Grievance).filter(Grievance.reference_no == row.reference_no).first()
        if g is None:
            continue
        if g.status in _DONE:                       # resolved by a path that skips the status gate
            close(row, "RESOLVED")
        elif row.due_at <= _now():
            if row.level == SENIOR and ADMIN not in _used(db, g.reference_no):
                close(row, "MISSED")
                db.flush()
                start(db, g, ADMIN, row.reason)
            else:
                for user in _admins(db):
                    _tell(db, user, g.reference_no, f"esclate:{row.id}",
                          f"The review of case {g.reference_no} is overdue.")
        db.commit()
