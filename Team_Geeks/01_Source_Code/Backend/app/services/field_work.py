"""Automatic handling of field work: assign, reassign, reopen and close. The worker process runs sweep().

Never automatic: marking a complaint resolved (an officer approves the evidence) and anything on a sensitive case.
A complaint held for human review is assigned only after an officer has moved it on.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import exists, func, literal
from sqlalchemy.orm import Session

from app.core import roles
from app.core.observability import scrub_text
from app.db.models import (AuditLog, FieldTask, Grievance, GrievanceTask, Notification, StatusHistory,
                           User)
from app.services import lifecycle, tasks as task_service
from app.services.autonomy import notify_status_change
from app.services.clustering import is_private
from app.services.notifications import flush_outbox
from app.services.safety_guard import safety_guard

OPEN = ("ASSIGNED", "STARTED", "DONE", "SENT_BACK")
# Waiting for someone, not on any worker's list: RETURNED (worker cannot do it; an officer decides) and
# UNASSIGNED (the worker became unavailable and nobody else was free; the sweep retries).
PARKED = ("RETURNED", "UNASSIGNED")
AUTO_ACTOR = "AI_DISPATCHER"
REVIEW_DAYS = 7              # the citizen may confirm or escalate a resolved case this long
VERIFY_ALERT_HOURS = 24      # proof waiting longer than this is raised to the senior
WORKABLE = ("RECEIVED", "TRIAGED", "DISPATCHED", "IN_PROGRESS", "ESCALATED", "DISPUTED_REOPENED")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def eligible(g: Grievance, db: Session, gtask: GrievanceTask | None = None) -> bool:
    dept = gtask.department_id if (task_service.enabled() and gtask is not None) else g.department_id
    st = gtask.status if (task_service.enabled() and gtask is not None) else g.status
    if not dept or st not in WORKABLE or g.status not in WORKABLE or is_private(g, db):
        return False
    if task_service.routing_enabled() and gtask is not None and task_service.is_task_blocked(db, gtask):
        return False
    return g.policy_verdict == "AUTO_HANDLE" or (g.policy_verdict == "HUMAN_REVIEW" and g.status != "RECEIVED")


def least_loaded(db: Session, department_id: str):
    """Fewest open tasks; a tie goes to the worker assigned least recently (never assigned first)."""
    workers = db.query(User).filter(User.role == roles.WORKER, User.is_active.is_(True),
                                    User.department_id == department_id).all()
    if not workers:
        return None
    ids = [w.id for w in workers]
    load = dict(db.query(FieldTask.worker_id, func.count(FieldTask.id))
                .filter(FieldTask.status.in_(OPEN), FieldTask.worker_id.in_(ids))
                .group_by(FieldTask.worker_id).all())
    last = dict(db.query(FieldTask.worker_id, func.max(FieldTask.assigned_at))
                .filter(FieldTask.worker_id.in_(ids)).group_by(FieldTask.worker_id).all())
    return min(workers, key=lambda w: (load.get(w.id, 0), last.get(w.id) or datetime.min, w.id))


def auto_assign(task: FieldTask, worker: User, due_at: datetime) -> None:
    task.worker_id, task.status, task.due_at = worker.id, "ASSIGNED", due_at
    task.assignment_mode, task.assigned_by, task.assigned_at = "AUTO", AUTO_ACTOR, utcnow()


def notify_officers(db: Session, ref: str, department_id: str, key: str, message: str,
                    to: str = "all") -> None:
    """to: "all", "junior" or "senior". Falls back to admins when nobody matches."""
    """In-app record for the department's juniors and their seniors (admins if it has no junior).
    Never carries complaint text. Stored as delivered so the e-mail outbox ignores it. The caller commits."""
    juniors = db.query(User).filter(User.role == roles.JUNIOR, User.is_active.is_(True),
                                    User.department_id == department_id).all()
    people = {u.id: u for u in juniors}
    for junior in juniors:
        senior = db.get(User, junior.reports_to) if junior.reports_to else None
        if senior and senior.is_active:
            people[senior.id] = senior
    if to != "all":
        role = roles.JUNIOR if to == "junior" else roles.SENIOR
        people = {i: u for i, u in people.items() if u.role == role}
    if not people:
        people = {u.id: u for u in db.query(User).filter(User.role == roles.ADMIN, User.is_active.is_(True))}
    for user in people.values():
        full = f"{key}:{user.id}"[:120]
        if not db.query(Notification.id).filter(Notification.idempotency_key == full).first():
            db.add(Notification(grievance_id=ref, channel="IN_APP", recipient=user.username[:100],
                                message=message, status="DELIVERED", idempotency_key=full))


def tell_assigned(db: Session, ref: str, department_id: str, worker: User) -> None:
    notify_officers(db, ref, department_id, f"assigned:{worker.id}:{ref}:{utcnow():%y%m%d%H%M}",
                    f"A field worker was assigned to case {ref}.", to="junior")


def _no_worker(db: Session, ref: str, department_id: str) -> None:
    notify_officers(db, ref, department_id, f"nowork:{department_id}:{ref}",
                    f"No field worker is available for case {ref}.")


def _due(g: Grievance, now: datetime, gtask: GrievanceTask | None = None) -> datetime:
    raw = gtask.due_date if (task_service.enabled() and gtask is not None) else g.due_date
    due = raw.replace(tzinfo=None) if raw else None
    from sqlalchemy.orm import object_session
    from app.services import appeals
    session = object_session(g)
    review = appeals.open_review(session, g.reference_no) if session is not None else None
    if review is not None:
        due = review.due_at
    return due if due and due > now else now + timedelta(days=2)


def _log(db: Session, ref: str, text: str, department_id: str) -> None:
    # the department prefix lets the case screen show an officer only their own department's history
    db.add(AuditLog(actor=AUTO_ACTOR, tool_action="field_task", affected_record=ref,
                    summary=f"[{department_id}] {text}"))


def resolved_at(db: Session, ref: str):
    at = (db.query(func.max(StatusHistory.timestamp))
          .filter(StatusHistory.grievance_id == ref, StatusHistory.to_status == "RESOLVED").scalar())
    return at.replace(tzinfo=None) if at else None


def review_open(db: Session, ref: str) -> bool:
    at = resolved_at(db, ref)
    return at is None or utcnow() - at < timedelta(days=REVIEW_DAYS)


def close_expired(db: Session, limit: int = 200) -> int:
    """RESOLVED for REVIEW_DAYS with no answer from the citizen becomes CLOSED."""
    old = (db.query(StatusHistory.grievance_id).filter(StatusHistory.to_status == "RESOLVED")
           .group_by(StatusHistory.grievance_id)
           .having(func.max(StatusHistory.timestamp) <= utcnow() - timedelta(days=REVIEW_DAYS)))
    rows = (db.query(Grievance).filter(Grievance.status == "RESOLVED", Grievance.reference_no.in_(old))
            .with_for_update(skip_locked=True).limit(limit).all())
    for g in rows:
        lifecycle.transition(db, g, "CLOSED", actor="SYSTEM", note="Review window ended")
        notify_status_change(g, "CLOSED", db)
    db.commit()
    if rows:
        flush_outbox(db)
    return len(rows)


def remind_verification(db: Session) -> None:
    """Proof not checked within VERIFY_ALERT_HOURS: tell the senior, once per submission."""
    late = db.query(FieldTask).filter(FieldTask.status == "DONE",
                                      FieldTask.updated_at <= utcnow() - timedelta(hours=VERIFY_ALERT_HOURS))
    for task in late.all():
        g = db.query(Grievance).filter(Grievance.reference_no == task.reference_no).first()
        gtask = db.get(GrievanceTask, task.task_id) if (task.task_id and task_service.enabled()) else None
        dept = gtask.department_id if gtask else (g and g.department_id)
        if g and dept and g.status in WORKABLE and not is_private(g, db):
            notify_officers(db, g.reference_no, dept, f"verify24:{task.id}:{task.updated_at:%y%m%d%H%M%S}",
                            f"Work on case {g.reference_no} has waited over 24 hours for verification.", to="senior")
    db.commit()


def followups(db: Session) -> None:
    close_expired(db)
    remind_verification(db)


def sweep(db: Session, limit: int = 100) -> int:
    """Bring field tasks in line with their complaints (or grievance tasks in T2). Returns how many changed."""
    if task_service.enabled():
        return _sweep_tasks(db, limit)
    now, changed = utcnow(), 0
    rows = (db.query(FieldTask, Grievance).join(Grievance, Grievance.reference_no == FieldTask.reference_no)
            .filter((FieldTask.status.in_(OPEN + PARKED)) | (Grievance.status == "DISPUTED_REOPENED")).all())
    for task, g in rows:
        worker = db.get(User, task.worker_id)
        stale = not worker or not worker.is_active or worker.department_id != g.department_id
        if task.status in OPEN + PARKED and (g.status not in WORKABLE or is_private(g, db)):
            task.status = "CLOSED"
            _log(db, g.reference_no, "Field task closed: case resolved or now confidential", g.department_id)
        elif task.status == "UNASSIGNED" or (stale and task.status in OPEN + ("RETURNED",)):
            new = least_loaded(db, g.department_id) if eligible(g, db) else None
            if new is not None:
                auto_assign(task, new, _due(g, now))
                _log(db, g.reference_no, f"Field task moved to {new.username}", g.department_id)
                tell_assigned(db, g.reference_no, g.department_id, new)
            elif task.status != "UNASSIGNED" and g.department_id:
                task.status = "UNASSIGNED"
                _no_worker(db, g.reference_no, g.department_id)
                _log(db, g.reference_no, "Worker unavailable or department changed; no one to take it", g.department_id)
            else:
                continue
        elif task.status not in OPEN + PARKED and g.status == "DISPUTED_REOPENED" and eligible(g, db):
            new = None if not stale else least_loaded(db, g.department_id)
            if stale and new is None:
                continue
            if new:
                auto_assign(task, new, _due(g, now))
            task.status, task.due_at, task.note = "ASSIGNED", _due(g, now), "Citizen disputed the earlier fix"
            _log(db, g.reference_no, "Field task reopened after dispute", g.department_id)
        else:
            continue
        changed += 1
    db.commit()

    # a closed task whose case is workable again (moved to another department) is reused, not duplicated
    taken = db.query(FieldTask.reference_no)
    waiting = (db.query(Grievance)
               .filter(Grievance.status.in_(WORKABLE), Grievance.policy_verdict.in_(("AUTO_HANDLE", "HUMAN_REVIEW")),
                       Grievance.department_id.in_(db.query(User.department_id).filter(User.role == roles.WORKER,
                                                                                       User.is_active.is_(True))),
                       ~Grievance.reference_no.in_(taken))
               .order_by(Grievance.created_at).limit(limit).all())
    for g in waiting:
        worker = eligible(g, db) and least_loaded(db, g.department_id)
        if not worker:
            continue
        gtask = task_service.get_tasks(db, g.reference_no)
        db.add(FieldTask(reference_no=g.reference_no, task_id=gtask[0].id if gtask else None,
                         worker_id=worker.id, due_at=_due(g, now)))
        _log(db, g.reference_no, f"Assigned to field worker {worker.username}", g.department_id)
        tell_assigned(db, g.reference_no, g.department_id, worker)
        db.commit()
        changed += 1

    staffed = db.query(User.department_id).filter(User.role == roles.WORKER, User.is_active.is_(True),
                                                  User.department_id.isnot(None))
    told = exists().where((Notification.grievance_id == Grievance.reference_no)
                          & Notification.idempotency_key.like(literal("nowork:") + Grievance.department_id + ":%"))
    for g in (db.query(Grievance)
              .filter(Grievance.status.in_(WORKABLE), Grievance.policy_verdict.in_(("AUTO_HANDLE", "HUMAN_REVIEW")),
                      Grievance.department_id.isnot(None), ~Grievance.department_id.in_(staffed),
                      ~Grievance.reference_no.in_(taken), ~told)
              .order_by(Grievance.created_at).limit(limit).all()):
        if eligible(g, db):
            _no_worker(db, g.reference_no, g.department_id)
            db.commit()
    return changed


def _sweep_tasks(db: Session, limit: int = 100) -> int:
    """T2: one FieldTask per GrievanceTask, scoped to the task's department and due date."""
    now, changed = utcnow(), 0
    rows = (db.query(FieldTask, GrievanceTask, Grievance)
            .join(GrievanceTask, GrievanceTask.id == FieldTask.task_id)
            .join(Grievance, Grievance.reference_no == GrievanceTask.reference_no)
            .filter((FieldTask.status.in_(OPEN + PARKED)) | (Grievance.status == "DISPUTED_REOPENED")).all())
    for task, gtask, g in rows:
        worker = db.get(User, task.worker_id)
        stale = not worker or not worker.is_active or worker.department_id != gtask.department_id
        dept = gtask.department_id
        if task.status in OPEN + PARKED and (gtask.status not in WORKABLE or g.status not in WORKABLE
                                             or is_private(g, db)):
            task.status = "CLOSED"
            _log(db, g.reference_no, "Field task closed: task resolved or now confidential", dept)
        elif task.status == "UNASSIGNED" or (stale and task.status in OPEN + ("RETURNED",)):
            new = least_loaded(db, dept) if eligible(g, db, gtask) else None
            if new is not None:
                auto_assign(task, new, _due(g, now, gtask))
                _log(db, g.reference_no, f"Field task moved to {new.username}", dept)
                tell_assigned(db, g.reference_no, dept, new)
            elif task.status != "UNASSIGNED" and dept:
                task.status = "UNASSIGNED"
                _no_worker(db, g.reference_no, dept)
                _log(db, g.reference_no, "Worker unavailable or department changed; no one to take it", dept)
            else:
                continue
        elif task.status not in OPEN + PARKED and g.status == "DISPUTED_REOPENED" and eligible(g, db, gtask):
            new = None if not stale else least_loaded(db, gtask.department_id)
            if stale and new is None:
                continue
            if new:
                auto_assign(task, new, _due(g, now, gtask))
            task.status, task.due_at, task.note = "ASSIGNED", _due(g, now, gtask), "Citizen disputed the earlier fix"
            _log(db, g.reference_no, "Field task reopened after dispute", gtask.department_id)
        else:
            continue
        changed += 1
    db.commit()

    taken_task_ids = db.query(FieldTask.task_id).filter(FieldTask.task_id.isnot(None))
    waiting = (db.query(GrievanceTask, Grievance)
               .join(Grievance, Grievance.reference_no == GrievanceTask.reference_no)
               .filter(Grievance.status.in_(WORKABLE),
                       GrievanceTask.status.in_(WORKABLE),
                       Grievance.policy_verdict.in_(("AUTO_HANDLE", "HUMAN_REVIEW")),
                       GrievanceTask.department_id.in_(db.query(User.department_id).filter(User.role == roles.WORKER,
                                                                                           User.is_active.is_(True))),
                       ~GrievanceTask.id.in_(taken_task_ids))
               .order_by(GrievanceTask.created_at).limit(limit).all())
    for gtask, g in waiting:
        worker = eligible(g, db, gtask) and least_loaded(db, gtask.department_id)
        if not worker:
            continue
        db.add(FieldTask(reference_no=g.reference_no, task_id=gtask.id,
                         worker_id=worker.id, due_at=_due(g, now, gtask)))
        _log(db, g.reference_no, f"Assigned task #{gtask.id} to field worker {worker.username}", gtask.department_id)
        tell_assigned(db, g.reference_no, gtask.department_id, worker)
        db.commit()
        changed += 1

    staffed = db.query(User.department_id).filter(User.role == roles.WORKER, User.is_active.is_(True),
                                                  User.department_id.isnot(None))
    told = exists().where((Notification.grievance_id == GrievanceTask.reference_no)
                          & Notification.idempotency_key.like(literal("nowork:") + GrievanceTask.department_id + ":%"))
    for gtask, g in (db.query(GrievanceTask, Grievance)
                     .join(Grievance, Grievance.reference_no == GrievanceTask.reference_no)
                     .filter(Grievance.status.in_(WORKABLE), GrievanceTask.status.in_(WORKABLE),
                             Grievance.policy_verdict.in_(("AUTO_HANDLE", "HUMAN_REVIEW")),
                             GrievanceTask.department_id.isnot(None), ~GrievanceTask.department_id.in_(staffed),
                             ~GrievanceTask.id.in_(taken_task_ids), ~told)
                     .order_by(GrievanceTask.created_at).limit(limit).all()):
        if eligible(g, db, gtask):
            _no_worker(db, g.reference_no, gtask.department_id)
            db.commit()
    return changed


# A dispute reason is the citizen's free text. It is withheld (the worker still sees that the job was disputed) when it
# may name the citizen, or accuses or concerns a person: showing that to the worker could put the citizen at risk.
_WITHHOLD = re.compile(
    r"\b(?:my name|i am|i'm|this is|mera naam|maza nav|majhe nav|bribe\w*|money|paid|pay|rude|abus\w*|threat\w*|"
    r"harass\w*|beat\w*|misbehav\w*|worker|officer|staff|police|complain\w* against|rishwat\w*|rishvat\w*|paise|laach|"
    r"lach|dhamk\w*|gaali|shivi\w*|karmachari|kamgar|adhikari)\b|"
    r"मेरा नाम|माझे नाव|माझं नाव|मैं |मी |पैस|पैश|लाच|रिश्वत|रुपये|रुपए|धमक|गाली|शिवी|शिव्या|मारहाण|मारपीट|छेड|"
    r"कर्मचारी|कामगार|अधिकारी|पोलीस|पुलिस|उद्धट|बदतमीज", re.I)
_PREFIX, _SUFFIX = "Citizen disputed resolution: '", "'. Reopened automatically."


def safe_reason(db: Session, g: Grievance, text: str):
    """The reason with identity removed, or None if it should not be shown to a worker."""
    if not text or _WITHHOLD.search(text) or safety_guard.inspect(text).is_sensitive:
        return None
    out = scrub_text(text)
    uid = (g.citizen_id or "").removeprefix("citizen_")
    citizen = db.get(User, int(uid)) if uid.isdigit() else None
    if citizen:
        parts = [citizen.full_name, citizen.username, *(citizen.full_name or "").split()]
        for part in sorted({p for p in parts if p and len(p) >= 3}, key=len, reverse=True):
            out = re.sub(re.escape(part), "[name removed]", out, flags=re.I)
    return out


def dispute_info(db: Session, g: Grievance):
    """None if never disputed, otherwise {count, at, reason}. Never carries who disputed."""
    rows = (db.query(StatusHistory)
            .filter(StatusHistory.grievance_id == g.reference_no, StatusHistory.actor == "CITIZEN_DISPUTE",
                    StatusHistory.to_status == "DISPUTED_REOPENED")
            .order_by(StatusHistory.id).all())
    if not rows:
        return None
    last = rows[-1]
    text = (last.note or "").removeprefix(_PREFIX).removesuffix(_SUFFIX)
    return {"count": len(rows), "at": last.timestamp.isoformat() + "Z" if last.timestamp else None,
            "reason": safe_reason(db, g, text)}
