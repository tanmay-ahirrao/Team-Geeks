"""Two-department complaints (PRD v6 Track 8): one complaint, one reference, one task per department.

The primary task is the one of the complaint's own department. Another department's officer sees that task's
status and nothing else about it.
"""
import json
from datetime import timezone

from fastapi import HTTPException

from app.core import roles
from app.db.models import (ApprovalRequest, AuditLog, Category, FieldTask, Grievance, GrievanceTask, Notification,
                           StatusHistory, User)
from app.services import tasks as task_service

CONFIDENT = 0.45          # classification confidence needed to add a department without asking (as Track 12)
CONFIDENT_HITS = 2        # and at least this many problem words for the second department
DETECTOR = "SYSTEM:detector"
_CLOSED = task_service.DONE_STATUSES | task_service.CANCELLED_STATUSES
_STAFF_PREFIXES = ("JUNIOR:", "SENIOR:", "ADMIN:", "WORKER:")


def open_departments(db, ref):
    return sorted({t.department_id or "unassigned" for t in task_service.active_tasks(db, ref)
                   if t.status not in _CLOSED})


def waiting_for(db, ref):
    """Departments still working, once at least one other department has finished."""
    rows = task_service.active_tasks(db, ref)
    if not any(t.status in task_service.DONE_STATUSES for t in rows):
        return []
    return open_departments(db, ref)


def visible_ids(db, ref, user):
    return {t.id for t in task_service.tasks_for_user(db, ref, user)}


def others(db, g, user):
    """What an officer may know about departments that are not theirs: which, and how far."""
    mine = visible_ids(db, g.reference_no, user)
    return [{"department_id": t.department_id, "status": t.status, "primary": t.department_id == g.department_id}
            for t in task_service.active_tasks(db, g.reference_no) if t.id not in mine]


def may_see_photo(db, user, a):
    """Proof photos belong to one department's task. Citizen photos are shared."""
    if a.kind != "RESOLUTION" or not a.task_id or user.role not in (roles.JUNIOR, roles.SENIOR):
        return True
    return a.task_id in visible_ids(db, a.grievance_id, user)


def require_primary(db, user, g):
    """Changes to the whole complaint are not for the second department's junior."""
    if user.role == roles.JUNIOR and task_service.enabled() and user.department_id != g.department_id \
            and len(task_service.active_tasks(db, g.reference_no)) > 1:
        raise HTTPException(403, "Only the primary department can change this complaint. You can act on your own task.")


def require_unblocked(db, task):
    if task_service.routing_enabled() and task_service.is_task_blocked(db, task):
        raise HTTPException(409, "This task is waiting for the other department to finish first.")


def history_for(db, g, user, rows):
    """Status history with the notes written by or about another department removed."""
    if user.role != roles.JUNIOR or not task_service.enabled() \
            or len(task_service.get_tasks(db, g.reference_no)) < 2:
        return rows
    names = {r["actor"].split(":", 1)[1] for r in rows if r["actor"].startswith(_STAFF_PREFIXES)}
    mine = {u for (u,) in db.query(User.username).filter(User.username.in_(names),
                                                         User.department_id == user.department_id)}
    return [r if not r["actor"].startswith(_STAFF_PREFIXES) or r["actor"].split(":", 1)[1] in mine
            else r | {"actor": "Another officer", "note": None} for r in rows]


def reopen_all(db, ref, actor, reason):
    """An escalated complaint reopens every department's finished task."""
    if not task_service.enabled():
        return
    for t in task_service.active_tasks(db, ref):
        if t.status in task_service.DONE_STATUSES:
            task_service.update_task_fields(db, t, actor=actor, reason=reason, status="TRIAGED")


def finish_all(db, ref, actor, reason):
    """The whole complaint was resolved (senior or admin decision): no task may stay open behind it."""
    if not task_service.enabled():
        return
    for t in task_service.active_tasks(db, ref):
        if t.status not in task_service.DONE_STATUSES:
            task_service.update_task_fields(db, t, actor=actor, reason=reason[:200], status="RESOLVED")


def remove(db, user, g, department_id, reason):
    """Senior or admin takes the second department off the complaint."""
    from app.services import appeals, lifecycle
    from app.services.autonomy import notify_status_change
    from app.services.notifications import flush_outbox

    appeals.guard(db, user, g.reference_no)
    if g.status in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED"):
        raise HTTPException(409, "This complaint is already resolved.")
    if department_id == g.department_id:
        raise HTTPException(409, "This is the primary department. Use a department change instead.")
    rows = [t for t in task_service.active_tasks(db, g.reference_no) if t.department_id == department_id]
    if not rows:
        raise HTTPException(404, "That department has no task on this complaint.")
    actor = f"{user.role}:{user.username}"
    for t in rows:
        task_service.cancel_task(db, t, actor=actor, reason=reason)
        for job in db.query(FieldTask).filter(FieldTask.task_id == t.id, FieldTask.status != "VERIFIED"):
            job.status = "CLOSED"
    if g.secondary_department_id == department_id:
        g.secondary_department_id = None
    task_service.sync_complaint_due_date(db, g)
    from app.services.field_work import notify_officers
    notify_officers(db, g.reference_no, department_id, f"removed:{rows[0].id}",
                    f"Your department was removed from case {g.reference_no}.")
    db.add(AuditLog(actor=actor, tool_action="remove_department", affected_record=g.reference_no,
                    summary=f"Removed department {department_id}: {reason}"))
    db.flush()
    if task_service.all_required_tasks_done(db, g.reference_no):
        lifecycle.transition(db, g, "RESOLVED", actor=actor, note="All remaining departments have finished")
        notify_status_change(g, "RESOLVED", db)
    db.commit()
    flush_outbox(db)


def plan(db, user, g, task, after_task_id, due_date, reason):
    """Senior or admin sets the order of work and each task's own deadline (14 days from filing at most)."""
    from app.services import appeals, sla_timers

    appeals.guard(db, user, g.reference_no)
    if task.status in _CLOSED:
        raise HTTPException(409, "This task is already finished.")
    actor = f"{user.role}:{user.username}"
    if after_task_id is not ...:
        if after_task_id is not None and db.query(FieldTask.id).filter(
                FieldTask.task_id == task.id, FieldTask.status.in_(("STARTED", "DONE"))).first():
            raise HTTPException(409, "Work on this task has already started.")
        try:
            task_service.set_task_dependency(db, task, depends_on_task_id=after_task_id, actor=actor, reason=reason)
        except ValueError as err:
            raise HTTPException(409, str(err))
    if due_date is not None:
        if due_date.tzinfo is not None:
            due_date = due_date.astimezone(timezone.utc).replace(tzinfo=None)
        created = g.created_at.replace(tzinfo=None)
        if due_date <= sla_timers._now():
            raise HTTPException(409, "The new deadline would be in the past.")
        if (due_date - created).total_seconds() > sla_timers.MAX_DAYS * 86400:
            raise HTTPException(409, "The deadline cannot be more than 14 days after filing.")
        task_service.update_task_fields(db, task, actor=actor, reason=reason, due_date=due_date)
        for job in db.query(FieldTask).filter(FieldTask.task_id == task.id):
            job.due_at = due_date
        task_service.sync_complaint_due_date(db, g)
    db.add(AuditLog(actor=actor, tool_action="task_plan", affected_record=g.reference_no,
                    summary=f"Task #{task.id} order or deadline changed: {reason}"))
    db.commit()


def detected_categories(db, grievance, category_ids, raw_text, normalized_english):
    """Split the detector's categories into (add now, ask the senior). The first entry is the primary.

    A sensitive category is always added: its task is what keeps the complaint protected.
    """
    from app.services.classifier import fold_devanagari, keyword_hits_ctx, without_landmarks

    text = fold_devanagari(without_landmarks(f"{raw_text or ''} {normalized_english or ''}")).lower()
    add, ask, departments = [], [], set()
    for i, cid in enumerate(category_ids):
        cat = db.get(Category, cid)
        if cat is None:
            continue
        dept = cat.responsible_department_id
        if i == 0 or cat.sensitive or cat.identity_hiding:
            add.append(cid)
        elif dept in departments:
            continue
        elif len(departments) == 1 and (grievance.confidence or 0) >= CONFIDENT \
                and keyword_hits_ctx(cid, text)[0] >= CONFIDENT_HITS:
            add.append(cid)
        else:
            ask.append((cid, dept))
            continue
        departments.add(dept)
    return add, ask


def suggest(db, g, department_id, category_id=None):
    """Low confidence: the senior confirms. One pending add-department request per complaint."""
    from app.services import appeals
    from app.services.clustering import is_private

    if not department_id or is_private(g, db) or department_id == g.department_id:
        return False
    if any(t.department_id == department_id for t in task_service.get_tasks(db, g.reference_no)):
        return False
    if db.query(ApprovalRequest.id).filter(ApprovalRequest.grievance_id == g.reference_no,
                                           ApprovalRequest.action_type == "add_department",
                                           ApprovalRequest.status == "PENDING_APPROVAL").first():
        return False
    senior = appeals._senior_of(db, g)
    db.add(ApprovalRequest(
        grievance_id=g.reference_no, action_type="add_department", status="PENDING_APPROVAL",
        payload_json=json.dumps({"target_department_id": department_id, "new_value": department_id,
                                 "category_id": category_id}),
        reason="The system thinks a second department may be needed. Please confirm.",
        requested_by=DETECTOR, approver_id=senior.id if senior else None))
    if senior:
        key = f"suggest:{g.reference_no}:{senior.id}"[:120]
        if not db.query(Notification.id).filter(Notification.idempotency_key == key).first():
            db.add(Notification(grievance_id=g.reference_no, channel="IN_APP", recipient=senior.username[:100],
                                message=f"Confirm a second department for case {g.reference_no}.",
                                status="DELIVERED", idempotency_key=key))
    return True
