"""SLA timers, urgency and worker flags (PRD v6 Track 10).

Each stage is stored once per (complaint, stage, deadline), so it survives restarts and never fires twice.
A changed deadline is a new row, so the timers restart for it; flags already raised stay.
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.core import roles
from app.db.models import (AuditLog, EscalationReview, FieldTask, Grievance, GrievanceTask, Notification, SlaEvent, User,
                           WorkerFlag)
from app.services import field_work, staff_scope, tasks as task_service, urgency

MAX_DAYS = 14
FLAG_TEXT = "Worker failed to complete within time"
_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
_UNFINISHED = ("ASSIGNED", "STARTED", "SENT_BACK")       # DONE/VERIFIED have proof; RETURNED was handed back


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive(value):
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def summary(g, due=None):
    """Days used and still available, for the screens."""
    created, due = _naive(g.created_at), _naive(due or g.due_date)
    if created is None or due is None:
        return None
    allowed = round((due - created).total_seconds() / 86400)
    return {"days_used": max(0, (_now() - created).days), "deadline_day": allowed, "max_days": MAX_DAYS,
            "can_extend_by": max(0, MAX_DAYS - allowed),
            "days_left": int((due - _now()).total_seconds() // 86400)}


def _record(db, ref, stage, due):
    """True only for whoever writes this stage first."""
    if db.query(SlaEvent.id).filter(SlaEvent.reference_no == ref, SlaEvent.stage == stage,
                                    SlaEvent.due_at == due).first():
        return False
    try:
        with db.begin_nested():
            db.add(SlaEvent(reference_no=ref, stage=stage, due_at=due, fired_at=_now()))
    except IntegrityError:
        return False
    return True


def _tell_user(db, user, ref, key, message):
    key = f"{key}:{user.id}"[:120]
    if not db.query(Notification.id).filter(Notification.idempotency_key == key).first():
        db.add(Notification(grievance_id=ref, channel="IN_APP", recipient=user.username[:100],
                            message=message, status="DELIVERED", idempotency_key=key))


def _officers(db, g, key, message, to):
    field_work.notify_officers(db, g.reference_no, g.department_id or staff_scope.UNROUTED_OWNER,
                               key, message, to=to)


def _jobs(db, ref):
    return db.query(FieldTask).filter(FieldTask.reference_no == ref).all()


def _remind_workers(db, g, key):
    for job in _jobs(db, g.reference_no):
        worker = db.get(User, job.worker_id) if job.status in _UNFINISHED else None
        if worker and worker.is_active:
            _tell_user(db, worker, g.reference_no, key,
                       f"Reminder: half of the time for case {g.reference_no} has passed.")


def _flag_workers(db, g, due, stamp, only_task=None):
    jobs = [j for j in _jobs(db, g.reference_no) if only_task is None or j.task_id == only_task]
    waiting = [j for j in jobs if j.status == "UNASSIGNED" and not _blocked(db, j)]
    if (not jobs and only_task is None) or waiting:
        _officers(db, g, f"slanowork:{g.reference_no}:{stamp}",
                  f"Case {g.reference_no} is overdue and has no worker.", "all")
    for job in jobs:
        if job.status not in _UNFINISHED:
            continue
        gtask = db.get(GrievanceTask, job.task_id) if (job.task_id and task_service.enabled()) else None
        if _blocked(db, job):
            continue
        job_due = _naive(gtask.due_date) if gtask is not None and gtask.due_date else due
        if job_due > due:       # this department still has time
            continue
        assigned = _naive(job.assigned_at)
        if assigned is None or assigned > job_due - timedelta(hours=24):
            _officers(db, g, f"slalate:{job.id}:{stamp}",
                      f"Case {g.reference_no} is overdue. Its worker was assigned too late to be flagged.", "all")
            continue
        if db.query(WorkerFlag.id).filter(WorkerFlag.reference_no == g.reference_no,
                                          WorkerFlag.worker_id == job.worker_id,
                                          WorkerFlag.due_at == job_due).first():
            continue
        db.add(WorkerFlag(worker_id=job.worker_id, reference_no=g.reference_no, reason=FLAG_TEXT,
                          due_at=job_due, created_at=_now()))
        _officers(db, g, f"wflag:{job.id}:{stamp}", f"A worker was flagged on case {g.reference_no}.", "senior")
        db.add(AuditLog(actor="SYSTEM", tool_action="worker_flagged", affected_record=g.reference_no,
                        summary=f"{FLAG_TEXT} (worker {job.worker_id})."))


def _blocked(db, job):
    if not (job.task_id and task_service.enabled() and task_service.routing_enabled()):
        return False
    gtask = db.get(GrievanceTask, job.task_id)
    return gtask is not None and task_service.is_task_blocked(db, gtask)


def _tick_tasks(db, g, due, now):
    """A department whose own deadline is earlier than the complaint's is checked on that one."""
    if not task_service.enabled():
        return
    for t in task_service.active_tasks(db, g.reference_no):
        own = _naive(t.due_date)
        if t.status in task_service.DONE_STATUSES or own is None or own >= due or now < own \
                or (task_service.routing_enabled() and task_service.is_task_blocked(db, t)):
            continue
        if _record(db, g.reference_no, f"TASK{t.id}", own):
            stamp = int(own.timestamp())
            _flag_workers(db, g, own, stamp, only_task=t.id)
            field_work.notify_officers(db, g.reference_no, t.department_id or staff_scope.UNROUTED_OWNER,
                                       f"taskmiss:{t.id}:{stamp}",
                                       f"A department deadline for case {g.reference_no} has passed.")


def _raise(db, g, input_id, reason, highest=False):
    if highest:          # L5: L6 stays reserved for a verified threat to life
        urgency.apply(db, g, input_id=input_id, source="sla", floor=urgency.ESCALATION_CAP, reason=reason)
    else:
        urgency.step_up(db, g, input_id=input_id, source="sla", reason=reason)


def _hand_to_senior(db, g):
    """Only the owner changes; the state stays (T11.8)."""
    current = db.get(User, g.owner_user_id) if g.owner_user_id else None
    if current and current.role in (roles.SENIOR, roles.ADMIN):
        return
    junior = db.query(User).filter(User.role == roles.JUNIOR, User.reports_to.isnot(None),
                                   User.department_id == (g.department_id or staff_scope.UNROUTED_OWNER)).first()
    senior = db.get(User, junior.reports_to) if junior else None
    if not senior or not senior.is_active:
        return
    g.owner_user_id, g.owner_level, g.assigned_to = senior.id, "SUPERVISOR", senior.username
    db.add(AuditLog(actor="SYSTEM", tool_action="sla_owner_to_senior", affected_record=g.reference_no,
                    summary=f"24 hours overdue: owner is now {senior.username}."))


def _tick(db, g, now):
    due, created = _naive(g.due_date), _naive(g.created_at)
    if due is None or created is None:
        return
    ref, span, stamp = g.reference_no, due - created, int(due.timestamp())
    missed = now >= due
    _tick_tasks(db, g, due, now)
    if now >= created + span * 0.5 and _record(db, ref, "HALF", due) and not missed:
        _remind_workers(db, g, f"sla50:{ref}:{stamp}")
    if now >= created + span * 0.75 and _record(db, ref, "THREE_QUARTER", due):
        _raise(db, g, "sla:75", "75% of the time used")
        if not missed:
            _officers(db, g, f"sla75:{ref}:{stamp}", f"75% of the time for case {ref} has passed.", "junior")
    if missed and _record(db, ref, "MISSED", due):
        _raise(db, g, "sla:missed", "deadline missed")
        _flag_workers(db, g, due, stamp)
        _officers(db, g, f"slamiss:{ref}:{stamp}", f"Case {ref} has missed its deadline.", "all")
    if now >= due + timedelta(hours=24) and _record(db, ref, "OVER_24", due):
        _raise(db, g, "sla:over24", "24 hours overdue", highest=True)
        _hand_to_senior(db, g)
        _officers(db, g, f"sla24:{ref}:{stamp}", f"Case {ref} is 24 hours overdue.", "senior")
    if now >= due + timedelta(hours=48) and _record(db, ref, "OVER_48", due):
        _raise(db, g, "sla:over48", "48 hours overdue", highest=True)
        for admin in db.query(User).filter(User.role == roles.ADMIN, User.is_active.is_(True)):
            _tell_user(db, admin, ref, f"sla48:{ref}:{stamp}", f"Case {ref} is 48 hours overdue.")


def sweep(db, now=None):
    """`now` can be given to control the clock. One commit per complaint."""
    now = now or _now()
    ids = [i for (i,) in db.query(Grievance.id).filter(
        Grievance.due_date.isnot(None), func.coalesce(Grievance.status, "").notin_(_DONE),
        # an escalation review has its own 3-day deadline (Track 11)
        ~db.query(EscalationReview.id).filter(EscalationReview.reference_no == Grievance.reference_no,
                                              EscalationReview.closed_at.is_(None)).exists())]
    for gid in ids:
        g = db.query(Grievance).filter(Grievance.id == gid).first()
        if g is not None:
            _tick(db, g, now)
            db.commit()


def flags(db, user):
    rows = (db.query(WorkerFlag, User).join(User, User.id == WorkerFlag.worker_id)
            .filter(WorkerFlag.cleared_at.is_(None)).order_by(WorkerFlag.created_at.desc()).all())
    seen = staff_scope.allowed_refs(db, user, [f.reference_no for f, _ in rows]) if user.role != roles.ADMIN else None
    return [{"id": f.id, "reference_no": f.reference_no, "worker": u.full_name or u.username,
             "reason": f.reason, "at": f.created_at.isoformat() + "Z"}
            for f, u in rows if seen is None or f.reference_no in seen]


def clear_flag(db, user, flag_id, reason):
    row = db.query(WorkerFlag).filter(WorkerFlag.id == flag_id).with_for_update().first()
    if row is None or (user.role != roles.ADMIN and not staff_scope.allowed_refs(db, user, [row.reference_no])):
        raise HTTPException(404, "Flag not found")
    if row.cleared_at is not None:
        raise HTTPException(409, "This flag has already been cleared.")
    row.cleared_at, row.cleared_by, row.clear_reason = _now(), f"{user.role}:{user.username}"[:80], reason
    db.add(AuditLog(actor=row.cleared_by, tool_action="worker_flag_cleared", affected_record=row.reference_no,
                    summary=f"Flag {row.id} cleared: {reason}"))
    g = db.query(Grievance).filter(Grievance.reference_no == row.reference_no).first()
    if g is not None:
        _officers(db, g, f"wflagclear:{row.id}", f"A worker flag on case {row.reference_no} was cleared.", "junior")
    db.commit()
    return {"id": row.id}
