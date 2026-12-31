"""Complaint stage (derived, never stored), staff tabs and the status transition gate."""
from fastapi import HTTPException
from sqlalchemy import and_, exists

from app.db.models import AuditLog, FieldTask, Grievance, GrievanceTask, StatusHistory

CLOSED = ("CITIZEN_SATISFIED", "CLOSED")
TABS = ("active", "awaiting", "escalated", "resolved", "closed")
_OPEN_TARGETS = {"TRIAGED", "IN_PROGRESS", "ESCALATED", "RESOLVED", "SENSITIVE_HOLD", "DISPATCHED"}


def stage_of(status, worker_status=None):
    """First match wins: closed/resolved, sensitive hold, disputed, then the worker task."""
    if status in CLOSED:
        return "CLOSED"
    if status == "RESOLVED":
        return "RESOLVED"
    if status == "SENSITIVE_HOLD":
        return "NEEDS_ATTENTION"
    if status == "DISPUTED_REOPENED":
        return "ESCALATED_REVIEW"
    if worker_status == "DONE":
        return "AWAITING_VERIFICATION"
    if worker_status == "STARTED":
        return "IN_PROGRESS"
    if worker_status in ("ASSIGNED", "SENT_BACK"):
        return "ASSIGNED"
    return "IN_PROGRESS" if status == "IN_PROGRESS" else "ROUTED"


def tab_filters(departments=None):
    """SQL form of stage_of: the five tabs partition every complaint."""
    done = (FieldTask.reference_no == Grievance.reference_no) & (FieldTask.status == "DONE")
    if departments is not None:
        done = done & exists().where((GrievanceTask.id == FieldTask.task_id)
                                     & GrievanceTask.department_id.in_(departments))
    waiting = exists().where(done)
    open_ = Grievance.status.notin_(CLOSED + ("RESOLVED", "DISPUTED_REOPENED"))
    awaiting = and_(open_, Grievance.status != "SENSITIVE_HOLD", waiting)
    return {"active": and_(open_, ~and_(Grievance.status != "SENSITIVE_HOLD", waiting)),
            "awaiting": awaiting,
            "escalated": Grievance.status == "DISPUTED_REOPENED",
            "resolved": Grievance.status == "RESOLVED",
            "closed": Grievance.status.in_(CLOSED)}


def check(old, new):
    if old == new and old not in CLOSED:
        return
    if old in CLOSED:
        ok = False
    elif old == "RESOLVED":
        ok = new in ("CITIZEN_SATISFIED", "CLOSED", "DISPUTED_REOPENED", "IN_PROGRESS", "TRIAGED", "ESCALATED")
    else:
        ok = new in _OPEN_TARGETS
    if not ok:
        raise HTTPException(409, f"A case cannot move from {old} to {new}.")


def transition(db, g, new, *, actor, note, old=None, force=False):
    """Validate, set the status, write history and audit. Pass old if the status was already synced."""
    old = old or g.status
    if not force:       # only the admin's audited correction (PRD v6 T13.4) passes force
        check(old, new)
    from app.services import appeals
    review = appeals.open_review(db, g.reference_no)
    if review is not None:
        if new == "RESOLVED":
            appeals.close(review, "RESOLVED", actor[:80])
        elif new in ("IN_PROGRESS", "TRIAGED", "ESCALATED", "DISPATCHED"):
            g.status = "DISPUTED_REOPENED"      # stays under review until resolved or rejected
            db.add(AuditLog(actor=actor, tool_action="review_progress", affected_record=g.reference_no,
                            summary=f"Under escalation review: {note}"))
            return
    g.status = new
    if new == "RESOLVED":
        from app.services import two_department
        two_department.finish_all(db, g.reference_no, actor, note or "complaint resolved")
    db.add(StatusHistory(grievance_id=g.reference_no, from_status=old, to_status=new, actor=actor, note=note))
    db.add(AuditLog(actor=actor, tool_action="update_status", affected_record=g.reference_no,
                    summary=f"Status updated from {old} to {new}. Reason: {note}"))
