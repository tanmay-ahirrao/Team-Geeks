"""Misrouting and re-routing (PRD v6 Track 7). The deadline is never changed here."""
import json
from datetime import datetime, timezone

from fastapi import HTTPException

from app.core import roles
from app.db.models import (ApprovalRequest, AuditLog, FieldTask, Grievance, GrievanceTask, StatusHistory, User)
from app.services import attention, field_work, staff_scope, tasks as task_service
from app.services.token_service import reissue_token_on_reroute

_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def move(db, g, new, actor, note, count=True):
    """Change the department: tasks, token, history, then the follow-up work. The caller commits."""
    old = g.department_id
    g.department_id = new
    if task_service.enabled():
        rows = task_service.get_tasks(db, g.reference_no)
        live = [t for t in rows if t.status not in task_service.CANCELLED_STATUSES]
        if any(t.department_id == new for t in live) and len(live) > 1:
            for t in live:
                if t.department_id == old:
                    task_service.cancel_task(db, t, actor=actor, reason=note[:200])
                    for job in db.query(FieldTask).filter(FieldTask.task_id == t.id, FieldTask.status != "VERIFIED"):
                        job.status = "CLOSED"
            rows = []
        for t in rows:
            if t.department_id == old or len(rows) == 1:
                task_service.update_task_fields(db, t, actor=actor, reason=note[:200],
                                                department_id=new, assignee=None)
    reissue_token_on_reroute(g, db, actor=actor)
    db.add(StatusHistory(grievance_id=g.reference_no, from_status=g.status, to_status=g.status,
                         actor=actor, note=f"{note} ({old} -> {new})"))
    after_move(db, g, old, new, actor, count=count)


def after_move(db, g, old, new, actor, keep_assignee=False, count=True):
    """Count the move, drop the old owner, free the old department's field job and tell the new officers."""
    g.reroute_count = (g.reroute_count or 0) + (1 if count else 0)
    g.owner_user_id = None
    g.owner_level = "OFFICER"
    if not keep_assignee:
        g.assigned_to = None
    if g.secondary_department_id == new:
        g.secondary_department_id = None
    db.flush()
    for ft in db.query(FieldTask).filter(FieldTask.reference_no == g.reference_no).all():
        gtask = db.get(GrievanceTask, ft.task_id) if (ft.task_id and task_service.enabled()) else None
        dept = gtask.department_id if gtask else g.department_id
        worker = db.get(User, ft.worker_id)
        if not worker or worker.department_id != dept:
            ft.status, ft.note, ft.assignment_mode = "UNASSIGNED", None, "AUTO"   # the sweep picks a new worker
    field_work.notify_officers(db, g.reference_no, new, f"moved:{g.reference_no}:{g.reroute_count}",
                               f"Case {g.reference_no} was transferred from {old} to {new}.")
    attention.after_move(db, g, old, new)
    db.add(AuditLog(actor=actor, tool_action="case_moved", affected_record=g.reference_no,
                    summary=f"Moved to {new} (was {old}). Move number {g.reroute_count}."))


def assign_now(db):
    """Assign workers straight after a committed move. The worker process retries if this fails."""
    try:
        field_work.sweep(db)
    except Exception:
        db.rollback()


def _transfers(db):
    return (db.query(ApprovalRequest)
            .filter(ApprovalRequest.action_type == "reroute_department",
                    ApprovalRequest.status == "APPROVED")
            .order_by(ApprovalRequest.id.desc()).limit(200).all())


def _can_send_back(db, user, g, old, new):
    if g is None or g.status in _DONE or g.department_id != new or not old:
        return False
    if user.role == roles.ADMIN:
        return True
    depts = staff_scope.departments(db, user)
    return user.role == roles.SENIOR and new in depts and old not in depts


def list_transfers(db, user):
    """'Moved to X' records, with no complaint text: the old department keeps only this line."""
    depts = staff_scope.departments(db, user)
    out = []
    for req in _transfers(db):
        p = json.loads(req.payload_json or "{}")
        old, new = p.get("old_value"), p.get("target_department_id")
        g = db.query(Grievance).filter(Grievance.reference_no == req.grievance_id).first()
        back = _can_send_back(db, user, g, old, new)
        if user.role == roles.ADMIN or old in depts or back:
            out.append({"id": req.id, "reference_no": req.grievance_id, "from": old, "moved_to": new,
                        "at": req.reviewed_at.isoformat() if req.reviewed_at else None,
                        "can_send_back": back})
    return out


def send_back(db, user, approval_id, reason):
    """The receiving senior returns a transfer, once, with a reason."""
    req = (db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id)
           .with_for_update().first())
    if req is None or req.action_type != "reroute_department" or req.status != "APPROVED":
        raise HTTPException(409, "This transfer can no longer be sent back.")
    p = json.loads(req.payload_json or "{}")
    old, new = p.get("old_value"), p.get("target_department_id")
    g = db.query(Grievance).filter(Grievance.reference_no == req.grievance_id).first()
    if not _can_send_back(db, user, g, old, new):
        raise HTTPException(404, "Transfer not found")
    move(db, g, old, f"{user.role}:{user.username}", f"Sent back: {reason}")
    req.status = "SENT_BACK"
    req.decision_note = f"Sent back by {user.username}: {reason}"[:400]
    db.commit()
    assign_now(db)
    return {"reference_no": g.reference_no, "department_id": old}


def take_over(db, user, g, department_id, reason):
    """A senior handles the case personally, moving it to the correct department if needed."""
    if g.status in _DONE:
        raise HTTPException(409, "This complaint is already resolved.")
    actor = f"{user.role}:{user.username}"
    if department_id != g.department_id:
        move(db, g, department_id, actor, f"Taken over: {reason}")
    g.owner_user_id = user.id
    g.owner_level = "SUPERVISOR"
    g.assigned_to = user.username
    for req in db.query(ApprovalRequest).filter(ApprovalRequest.grievance_id == g.reference_no,
                                                ApprovalRequest.action_type == "reroute_department",
                                                ApprovalRequest.status == "PENDING_APPROVAL").all():
        req.status, req.decided_at, req.decision_note = "OUTDATED", _now(), "A senior took over the case."
    db.add(AuditLog(actor=actor, tool_action="take_over", affected_record=g.reference_no,
                    summary=f"Senior took ownership. Reason: {reason}"))
    db.commit()
    assign_now(db)
    return {"reference_no": g.reference_no, "department_id": g.department_id}
