"""PRD v6 T13.4: the administrator's correction of any complaint. One transaction, always with a reason.

Nothing is deleted: a wrong entry is closed as invalid and keeps its history.
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core import roles
from app.db.models import (MAX_SLA_DAYS, AuditLog, Department, FieldTask, Grievance, GrievanceTask, StatusHistory,
                           User)
from app.services import appeals, field_work, lifecycle, rerouting, two_department
from app.services import tasks as task_service
from app.services import urgency
from app.services.autonomy import notify_status_change
from app.services.notifications import flush_outbox

STATES = ("TRIAGED", "IN_PROGRESS", "RESOLVED", "INVALID")
_DONE = ("RESOLVED",) + lifecycle.CLOSED


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value is not None and value.tzinfo else value


def _case(db, ref):
    g = db.query(Grievance).filter(Grievance.reference_no == ref).with_for_update().first()
    if g is None:
        raise HTTPException(404, "Grievance not found")
    return g


def _primary_task(db, g):
    if not task_service.enabled():
        return None
    rows = [t for t in task_service.get_tasks(db, g.reference_no)
            if t.status not in task_service.CANCELLED_STATUSES]
    return next((t for t in rows if t.department_id == g.department_id), rows[0] if rows else None)


def _job(db, g, task):
    q = db.query(FieldTask).filter(FieldTask.reference_no == g.reference_no)
    if task is not None:
        q = q.filter(FieldTask.task_id == task.id)
    return q.first()


def _close_jobs(db, g):
    for job in db.query(FieldTask).filter(FieldTask.reference_no == g.reference_no,
                                          FieldTask.status.notin_(("VERIFIED", "CLOSED"))):
        job.status = "CLOSED"


def form(db, ref):
    """Current values and the allowed choices. No complaint text."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if g is None:
        raise HTTPException(404, "Grievance not found")
    task = _primary_task(db, g)
    job = _job(db, g, task)
    people = db.query(User).filter(User.is_active.is_(True), User.role != roles.CITIZEN).order_by(User.full_name).all()
    pick = lambda u: {"id": u.id, "name": u.full_name or u.username, "role": u.role, "department_id": u.department_id}
    return {"reference_no": g.reference_no, "status": g.status, "department_id": g.department_id,
            "owner_user_id": g.owner_user_id, "worker_id": job.worker_id if job else None,
            "urgency": g.priority, "due_date": _naive(g.due_date).isoformat() + "Z" if g.due_date else None,
            "latest_due": (_naive(g.created_at) + timedelta(days=MAX_SLA_DAYS)).isoformat() + "Z",
            "states": list(STATES),
            "owners": [pick(u) for u in people if u.role != roles.WORKER],
            "workers": [pick(u) for u in people if u.role == roles.WORKER]}


def _set_state(db, g, state, actor, reason):
    old = g.status
    note = f"Admin edit: {reason}"
    if state == "INVALID":
        note = f"Closed as invalid: {reason}"
        two_department.finish_all(db, g.reference_no, actor, note[:200])
        review = appeals.open_review(db, g.reference_no)
        if review is not None:
            appeals.close(review, "REJECTED", actor[:80], "Closed as invalid")
            db.flush()
        _close_jobs(db, g)
        lifecycle.transition(db, g, "CLOSED", actor=actor, note=note, old=old, force=True)
        db.add(AuditLog(actor=actor, tool_action="closed_invalid", affected_record=g.reference_no, summary=reason))
        return
    if state != "RESOLVED" and old in _DONE:
        two_department.reopen_all(db, g.reference_no, actor, note[:200])
    if state != "RESOLVED" and task_service.enabled():
        for t in task_service.active_tasks(db, g.reference_no):
            if t.status not in task_service.DONE_STATUSES:
                task_service.update_task_fields(db, t, actor=actor, reason=note[:200], status=state)
    if state == "RESOLVED":
        _close_jobs(db, g)
    lifecycle.transition(db, g, state, actor=actor, note=note, old=old, force=True)
    notify_status_change(g, state, db)


def apply(db, user, ref, reason, department_id=None, owner_user_id=None, worker_id=None, state=None,
          level=None, due_date=None):
    g = _case(db, ref)
    actor = f"{user.role}:{user.username}"
    changes = []
    if state is not None and state not in STATES:
        raise HTTPException(422, f"State must be one of {', '.join(STATES)}")
    if g.status in _DONE and state is None:
        raise HTTPException(409, "This complaint is finished. Choose a state to reopen it first.")
    if g.status in _DONE and state in ("TRIAGED", "IN_PROGRESS"):
        _set_state(db, g, state, actor, reason)       # reopen first so the other changes apply to an open case
        changes.append(f"state -> {state}")
        state = None

    if department_id and department_id != g.department_id:
        if not db.get(Department, department_id):
            raise HTTPException(422, "Unknown department")
        old = g.department_id
        rerouting.move(db, g, department_id, actor, f"Admin edit: {reason}", count=False)
        changes.append(f"department {old} -> {department_id}")

    if due_date is not None:
        due = _naive(due_date)
        latest = _naive(g.created_at) + timedelta(days=MAX_SLA_DAYS)
        if due <= _now():
            raise HTTPException(422, "The deadline cannot be in the past.")
        if due > latest:
            raise HTTPException(422, f"The deadline cannot be more than {MAX_SLA_DAYS} days after filing.")
        g.due_date = due
        if task_service.enabled():
            for t in task_service.active_tasks(db, ref):
                if t.status not in task_service.DONE_STATUSES:
                    task_service.update_task_fields(db, t, actor=actor, reason=reason[:200], due_date=due)
        for job in db.query(FieldTask).filter(FieldTask.reference_no == ref,
                                              FieldTask.status.notin_(("VERIFIED", "CLOSED"))):
            job.due_at = due
        changes.append(f"deadline -> {due.isoformat(timespec='minutes')} UTC")

    if level and level != g.priority:
        old = g.priority
        try:
            change = urgency.raise_level if urgency.rank(level) > urgency.rank(old) else urgency.lower
            change(db, g, level, reason, actor=user.username)
        except ValueError as err:
            raise HTTPException(422, str(err))
        changes.append(f"urgency {old} -> {level}")

    if owner_user_id is not None and owner_user_id != g.owner_user_id:
        owner = db.get(User, owner_user_id)
        if owner is None or not owner.is_active or owner.role not in roles.CASE_STAFF:
            raise HTTPException(422, "Choose an active officer.")
        if owner.role == roles.JUNIOR and owner.department_id != g.department_id:
            raise HTTPException(422, "That junior officer belongs to another department.")
        g.owner_user_id, g.assigned_to = owner.id, owner.username
        g.owner_level = "OFFICER" if owner.role == roles.JUNIOR else "SUPERVISOR"
        field_work.notify_officers(db, ref, g.department_id or "D020", f"owner:{ref}:{owner.id}:{_now():%y%m%d%H%M}",
                                   f"The owner of case {ref} was changed by the administrator.")
        changes.append(f"owner -> {owner.username}")

    if worker_id is not None:
        db.flush()
        task = _primary_task(db, g)
        job = _job(db, g, task)
        if job is None or job.worker_id != worker_id:
            worker = db.get(User, worker_id)
            dept = task.department_id if task is not None else g.department_id
            if not worker or worker.role != roles.WORKER or not worker.is_active or worker.department_id != dept:
                raise HTTPException(422, "Choose an active worker of the complaint's department.")
            if not field_work.eligible(g, db, task):
                raise HTTPException(409, "A worker cannot be assigned to this complaint in its current state.")
            if job is None:
                job = FieldTask(reference_no=ref, task_id=task.id if task else None, worker_id=worker.id,
                                due_at=_naive(g.due_date) or _now() + timedelta(days=2))
                db.add(job)
            job.worker_id, job.status, job.note = worker.id, "ASSIGNED", None
            job.assignment_mode, job.assigned_by, job.assigned_at = "MANUAL", actor[:100], _now()
            field_work.tell_assigned(db, ref, dept, worker)
            changes.append(f"worker -> {worker.username}")

    if state is not None:
        _set_state(db, g, state, actor, reason)
        changes.append(f"state -> {state}")

    if not changes:
        raise HTTPException(422, "Nothing was changed.")
    summary = f"{'; '.join(changes)}. Reason: {reason}"
    db.add(AuditLog(actor=actor, tool_action="admin_edit", affected_record=ref, summary=summary))
    db.add(StatusHistory(grievance_id=ref, from_status=g.status, to_status=g.status, actor=actor,
                         note=f"Admin edit: {'; '.join(changes)}"))
    db.commit()
    flush_outbox(db)
    rerouting.assign_now(db)
    return {"reference_no": ref, "changes": changes}
