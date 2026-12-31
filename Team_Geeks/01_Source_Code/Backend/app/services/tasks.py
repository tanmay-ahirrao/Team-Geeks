"""Complaint tasks and task history (tracks T1 & T2).

When TASKS_AS_SOURCE_OF_TRUTH is False (default, T1):
  - Tasks mirror single-task complaints via a SQLAlchemy after_flush hook; nothing reads tasks yet.
When TASKS_AS_SOURCE_OF_TRUTH is True (T2):
  - Tasks are the source of truth for officer queues, permissions, SLA, field work, and closing.
  - A department sees only its own task(s).
  - A complaint closes only when all required tasks are done.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, List, Optional
from weakref import WeakSet

from sqlalchemy import event, insert, inspect, select, update
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.db.models import AuditLog, Category, Department, FieldTask, Grievance, GrievanceTask, GrievanceTaskHistory, Notification, User

ACTOR = "SYSTEM"   # fallback actor when the session hook cannot know the person
DONE_STATUSES = frozenset({"RESOLVED", "CLOSED"})
CANCELLED_STATUSES = frozenset({"CANCELLED"})
_MIRRORED = {   # complaint attribute -> task column
    "category_id": "category_id",
    "department_id": "department_id",
    "assigned_to": "assignee",
    "status": "status",
    "due_date": "due_date",
}

_ready = WeakSet()   # engines seen to have the task tables


def enabled() -> bool:
    return bool(settings.TASKS_AS_SOURCE_OF_TRUTH)


def multi_category_enabled() -> bool:
    return bool(settings.MULTI_CATEGORY_ENABLED)


def routing_enabled() -> bool:
    return bool(settings.TASK_ROUTING_ENABLED)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _tables_exist(conn) -> bool:
    """False on a database not yet migrated: the complaint is saved as before and the migration backfills it."""
    if conn.engine in _ready:
        return True
    if not inspect(conn).has_table(GrievanceTask.__tablename__):
        return False
    _ready.add(conn.engine)
    return True


def _values(g: Grievance) -> dict:
    v = {col: getattr(g, attr) for attr, col in _MIRRORED.items()}
    v["category_id"] = v["category_id"] or ""
    v["status"] = v["status"] or "RECEIVED"
    return v


def _text(value) -> Optional[str]:
    return None if value in (None, "") else str(value)


def _log(conn, task_id: int, ref: str, field: str, old, new, reason: Optional[str], actor: str = ACTOR) -> None:
    conn.execute(insert(GrievanceTaskHistory.__table__).values(
        task_id=task_id, reference_no=ref, actor=actor, field=field,
        from_value=_text(old), to_value=_text(new), reason=reason))


def record_history(
    db: Session,
    task: GrievanceTask,
    *,
    actor: str,
    field: str,
    from_value,
    to_value,
    reason: Optional[str] = None,
) -> None:
    """Append an explicit audit entry to grievance_task_history with the real actor."""
    db.add(GrievanceTaskHistory(
        task_id=task.id,
        reference_no=task.reference_no,
        actor=actor or ACTOR,
        field=field,
        from_value=_text(from_value),
        to_value=_text(to_value),
        reason=reason,
    ))


def get_tasks(db: Session, reference_no: str) -> List[GrievanceTask]:
    return (
        db.query(GrievanceTask)
        .filter(GrievanceTask.reference_no == reference_no)
        .order_by(GrievanceTask.id)
        .all()
    )


def tasks_for_user(db: Session, reference_no: str, user: User) -> List[GrievanceTask]:
    """Return only the tasks this user is allowed to see (ADMIN: all; staff: own department only)."""
    q = db.query(GrievanceTask).filter(GrievanceTask.reference_no == reference_no)
    if user.role != roles.ADMIN:
        from app.services import staff_scope
        owner = db.query(Grievance.owner_user_id).filter(Grievance.reference_no == reference_no).scalar()
        if not (user.role == roles.SENIOR and owner == user.id):
            q = q.filter(GrievanceTask.department_id.in_(staff_scope.departments(db, user)))
    return q.order_by(GrievanceTask.id).all()


def task_for_user(db: Session, reference_no: str, user: User) -> Optional[GrievanceTask]:
    """Return the primary visible task for this user on a complaint."""
    rows = tasks_for_user(db, reference_no, user)
    return rows[0] if rows else None


def can_view_task(user: User, task: Optional[GrievanceTask]) -> bool:
    if task is None:
        return False
    if user.role == roles.ADMIN:
        return True
    return bool(user.department_id) and task.department_id == user.department_id


def is_task_blocked(db: Session, task: GrievanceTask) -> bool:
    """True when task depends on another task that is still open (not done and not cancelled)."""
    dep_id = getattr(task, "depends_on_task_id", None)
    if not dep_id:
        return False
    dep = db.get(GrievanceTask, dep_id)
    if dep is None:
        return False
    return dep.status not in DONE_STATUSES and dep.status not in CANCELLED_STATUSES


def visible_task_dict(task: GrievanceTask, db: Optional[Session] = None) -> dict:
    blocked = is_task_blocked(db, task) if db is not None else False
    ready = (task.status not in DONE_STATUSES and task.status not in CANCELLED_STATUSES and not blocked)
    return {
        "id": task.id,
        "reference_no": task.reference_no,
        "category_id": task.category_id,
        "department_id": task.department_id,
        "assignee": task.assignee,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "depends_on_task_id": getattr(task, "depends_on_task_id", None),
        "shared_from_task_id": getattr(task, "shared_from_task_id", None),
        "transfer_locked": bool(getattr(task, "transfer_locked", False)),
        "deadline_overridden": bool(getattr(task, "deadline_overridden", False)),
        "deadline_override_flagged": bool(getattr(task, "deadline_override_flagged", False)),
        "blocked": blocked,
        "ready": ready,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }


def effective_due_date(tasks: Iterable[GrievanceTask], fallback: Optional[datetime] = None) -> Optional[datetime]:
    """Latest open task due_date when MULTI_CATEGORY_ENABLED is on (else earliest open), or latest task due_date."""
    tlist = list(tasks)
    if not tlist:
        return fallback
    open_dues = [t.due_date for t in tlist if t.status not in DONE_STATUSES and t.status not in CANCELLED_STATUSES and t.due_date is not None]
    if open_dues:
        return max(open_dues) if multi_category_enabled() else min(open_dues)
    all_dues = [t.due_date for t in tlist if t.due_date is not None]
    return max(all_dues) if all_dues else fallback


def active_tasks(db: Session, reference_no: str) -> List[GrievanceTask]:
    return [t for t in get_tasks(db, reference_no) if t.status not in CANCELLED_STATUSES]


def sync_complaint_due_date(db: Session, g: Grievance) -> Optional[datetime]:
    eff = effective_due_date(get_tasks(db, g.reference_no), g.due_date)
    if eff is not None:
        g.due_date = eff
    return g.due_date


def create_or_ensure_task(
    db: Session,
    *,
    reference_no: str,
    category_id: str,
    department_id: Optional[str],
    status: str = "RECEIVED",
    due_date: Optional[datetime] = None,
    assignee: Optional[str] = None,
    actor: str = ACTOR,
    reason: str = "task created",
) -> GrievanceTask:
    existing = (
        db.query(GrievanceTask)
        .filter(GrievanceTask.reference_no == reference_no, GrievanceTask.category_id == category_id)
        .first()
    )
    if existing is not None:
        return existing
    t = GrievanceTask(
        reference_no=reference_no,
        category_id=category_id,
        department_id=department_id,
        assignee=assignee,
        status=status,
        due_date=due_date,
    )
    db.add(t)
    db.flush()
    record_history(db, t, actor=actor, field="created", from_value=None, to_value=status, reason=reason)
    return t


def cancel_task(db: Session, task: GrievanceTask, *, actor: str, reason: str) -> bool:
    """Cancel a task without ever deleting it."""
    if task.status in CANCELLED_STATUSES:
        return False
    return update_task_fields(db, task, actor=actor, reason=reason, status="CANCELLED")


def category_protection_flags(db: Session, reference_no: str) -> tuple[bool, bool, bool]:
    """Return (any_sensitive, any_identity_hiding, all_auto_resolution_allowed) across active tasks."""
    tasks = active_tasks(db, reference_no)
    if not tasks:
        return False, False, False
    any_sens = False
    any_mask = False
    all_auto = True
    for t in tasks:
        if not t.category_id:
            all_auto = False
            continue
        cat = db.get(Category, t.category_id)
        if not cat:
            all_auto = False
            continue
        if cat.sensitive:
            any_sens = True
        if cat.identity_hiding or cat.sensitive:
            any_mask = True
        if not cat.auto_resolution_allowed:
            all_auto = False
    return any_sens, any_mask, all_auto


def set_task_dependency(
    db: Session,
    task: GrievanceTask,
    *,
    depends_on_task_id: Optional[int],
    actor: str,
    reason: Optional[str] = None,
) -> None:
    """Link task to a prerequisite task on the same complaint, rejecting cycles."""
    if depends_on_task_id is not None:
        if depends_on_task_id == task.id:
            raise ValueError("Task cannot depend on itself")
        target = db.get(GrievanceTask, depends_on_task_id)
        if not target or target.reference_no != task.reference_no:
            raise ValueError("Dependency task must belong to the same complaint")
        # Cycle check: walk upstream from target
        seen = {task.id}
        cur = target
        while cur is not None and getattr(cur, "depends_on_task_id", None) is not None:
            if cur.depends_on_task_id in seen:
                raise ValueError("Dependency cycle detected")
            seen.add(cur.depends_on_task_id)
            cur = db.get(GrievanceTask, cur.depends_on_task_id)
    update_task_fields(db, task, actor=actor, reason=reason or "dependency updated", depends_on_task_id=depends_on_task_id)
    if routing_enabled() and is_task_blocked(db, task):     # a blocked task is not assigned
        for job in db.query(FieldTask).filter(FieldTask.task_id == task.id,
                                              FieldTask.status.in_(("ASSIGNED", "SENT_BACK"))):
            job.status, job.note, job.assignment_mode = "UNASSIGNED", None, "AUTO"


def _is_sensitive_complaint(db: Session, reference_no: str) -> bool:
    from app.services.clustering import is_private
    g = db.query(Grievance).filter(Grievance.reference_no == reference_no).first()
    return bool(g and is_private(g, db))


def share_task(
    db: Session,
    task: GrievanceTask,
    *,
    target_department_id: str,
    actor: str,
    reason: str,
    category_id: Optional[str] = None,
    depends_on_task_id: Optional[int] = None,
) -> GrievanceTask:
    """Create a linked task for another department while keeping the caller's task."""
    if _is_sensitive_complaint(db, task.reference_no):
        raise ValueError("sensitive_excluded")
    if not db.get(Department, target_department_id):
        raise ValueError("unknown_department")
    if target_department_id == task.department_id:
        raise ValueError("same_department")
    cat_id = category_id if category_id is not None else task.category_id
    existing = (
        db.query(GrievanceTask)
        .filter(
            GrievanceTask.reference_no == task.reference_no,
            GrievanceTask.category_id == cat_id,
            GrievanceTask.department_id == target_department_id,
        )
        .first()
    )
    if existing is not None:
        if existing.status not in CANCELLED_STATUSES:
            raise ValueError("duplicate_task")
        # removed earlier and added again: bring the same task back, and let the sweep give it a worker
        update_task_fields(db, existing, actor=actor, reason=reason, status="TRIAGED", due_date=task.due_date,
                           depends_on_task_id=depends_on_task_id, assignee=None)
        for job in db.query(FieldTask).filter(FieldTask.task_id == existing.id):
            job.status, job.note, job.assignment_mode = "UNASSIGNED", None, "AUTO"
        return existing
    linked = GrievanceTask(
        reference_no=task.reference_no,
        category_id=cat_id,
        department_id=target_department_id,
        assignee=None,  # goes to receiving duty officer
        status="TRIAGED",
        due_date=task.due_date,
        depends_on_task_id=depends_on_task_id,
        shared_from_task_id=task.id,
    )
    db.add(linked)
    db.flush()
    record_history(db, linked, actor=actor, field="shared_from", from_value=str(task.id),
                   to_value=target_department_id, reason=reason)
    db.add(AuditLog(actor=actor, tool_action="share_task", affected_record=task.reference_no,
                    summary=f"Shared task #{task.id} to {target_department_id} as task #{linked.id}: {reason}"))
    return linked


def forward_task(
    db: Session,
    task: GrievanceTask,
    *,
    target_department_id: str,
    actor: str,
    reason: str,
) -> dict:
    """Move a task to another department with a reason; stop and alert admin on A -> B -> A loops."""
    if _is_sensitive_complaint(db, task.reference_no):
        raise ValueError("sensitive_excluded")
    if getattr(task, "transfer_locked", False):
        raise ValueError("transfer_locked")
    if not db.get(Department, target_department_id):
        raise ValueError("unknown_department")
    if target_department_id == task.department_id:
        raise ValueError("same_department")

    # Inspect transfer history since the last substantive work change on this task.
    hist = (
        db.query(GrievanceTaskHistory)
        .filter(GrievanceTaskHistory.task_id == task.id)
        .order_by(GrievanceTaskHistory.id.desc())
        .all()
    )
    visited = []
    actors_involved = []
    for h in hist:
        if h.field in ("status", "category_id", "assignee") and h.actor != ACTOR:
            break
        if h.field == "department_id":
            if h.from_value:
                visited.append(h.from_value)
            if h.to_value:
                visited.append(h.to_value)
            actors_involved.append(h.actor)

    if target_department_id in visited:
        task.transfer_locked = True
        task.updated_at = _utcnow()
        responsible = list(dict.fromkeys([*reversed(actors_involved), actor]))
        resp_text = ", ".join(responsible)
        record_history(
            db, task, actor=actor, field="loop_stopped",
            from_value=task.department_id, to_value=target_department_id,
            reason=f"Transfer loop stopped; responsible: {resp_text}",
        )
        db.add(AuditLog(
            actor=actor,
            tool_action="task_transfer_loop_stopped",
            affected_record=task.reference_no,
            policy_rule="RULE_TRANSFER_LOOP_STOP",
            summary=f"Task #{task.id} transfer loop ({task.department_id} -> {target_department_id}) stopped. Responsible: {resp_text}.",
        ))
        # Senior officer roles come from T8; until then alert admins.
        for adm in db.query(User).filter(User.role == roles.ADMIN, User.is_active.is_(True)).all():
            db.add(Notification(
                grievance_id=task.reference_no,
                channel="IN_APP",
                recipient=adm.username,
                message=(f"Transfer loop stopped on {task.reference_no} task #{task.id} "
                         f"({task.department_id} -> {target_department_id}). Responsible: {resp_text}."),
                status="PENDING",
            ))
        db.flush()
        return {"ok": False, "loop_detected": True, "responsible": responsible, "task": task}

    update_task_fields(
        db, task, actor=actor, reason=reason,
        department_id=target_department_id, assignee=None,
    )
    db.add(AuditLog(actor=actor, tool_action="forward_task", affected_record=task.reference_no,
                    summary=f"Forwarded task #{task.id} to {target_department_id}: {reason}"))
    return {"ok": True, "loop_detected": False, "task": task}


def all_required_tasks_done(db: Session, reference_no: str) -> bool:
    """True only when the complaint has at least one required task and every required task is done."""
    rows = db.query(GrievanceTask.status).filter(GrievanceTask.reference_no == reference_no).all()
    required = [st for (st,) in rows if st not in CANCELLED_STATUSES]
    return bool(required) and all(st in DONE_STATUSES for st in required)


def update_task_fields(
    db: Session,
    task: GrievanceTask,
    *,
    actor: str,
    reason: Optional[str] = None,
    **updates,
) -> bool:
    """Update task columns and record history for every changed field. Returns True if anything changed."""
    changed = False
    for field, new_val in updates.items():
        old_val = getattr(task, field)
        if old_val != new_val:
            setattr(task, field, new_val)
            record_history(db, task, actor=actor, field=field, from_value=old_val, to_value=new_val, reason=reason)
            changed = True
    if changed:
        task.updated_at = _utcnow()
        db.flush()
    return changed


def sync_complaint_closing(
    db: Session,
    g: Grievance,
    *,
    target_status: Optional[str] = None,
) -> str:
    """In T2 mode, close/resolve the complaint only when all required tasks are done."""
    if all_required_tasks_done(db, g.reference_no):
        statuses = {
            st for (st,) in db.query(GrievanceTask.status).filter(GrievanceTask.reference_no == g.reference_no).all()
            if st not in CANCELLED_STATUSES
        }
        if target_status in DONE_STATUSES:
            g.status = target_status
        elif statuses == {"CLOSED"}:
            g.status = "CLOSED"
        else:
            g.status = "RESOLVED"
        return g.status

    if target_status and target_status not in DONE_STATUSES:
        g.status = target_status
    elif g.status in DONE_STATUSES:
        g.status = "IN_PROGRESS"
    return g.status


def _sync(conn, g: Grievance) -> None:
    t = GrievanceTask.__table__
    want = _values(g)
    rows = conn.execute(select(t).where(t.c.reference_no == g.reference_no).order_by(t.c.id)).mappings().all()
    if not rows:
        task_id = conn.execute(insert(t).values(reference_no=g.reference_no, **want)).inserted_primary_key[0]
        _log(conn, task_id, g.reference_no, "created", None, want["status"], "complaint filed")
        return
    # In T2 mode with multiple tasks, never clobber all tasks from complaint-level columns.
    if enabled() and len(rows) > 1:
        return
    row = rows[0]
    changed = {col: new for col, new in want.items() if row[col] != new}
    if not changed:
        return
    conn.execute(update(t).where(t.c.id == row["id"]).values(**changed))
    for col, new in changed.items():
        _log(conn, row["id"], g.reference_no, col, row[col], new, "complaint changed")


@event.listens_for(Session, "after_flush")
def _mirror_complaints(session, flush_context):
    touched = [o for o in session.new if isinstance(o, Grievance)]
    for o in session.dirty:
        if isinstance(o, Grievance):
            state = inspect(o)
            if any(state.attrs[a].history.has_changes() for a in _MIRRORED):
                touched.append(o)
    if touched and _tables_exist(session.connection()):
        for g in touched:
            _sync(session.connection(), g)
