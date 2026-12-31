"""Reopening and escalation ladder: duty officer -> supervisor -> senior officer (Track T8 / Ext 7)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.db.models import AuditLog, Grievance, GrievanceTask, Notification, StatusHistory, User
from app.services import policy_store, tasks as task_service

LEVELS = ("OFFICER", "SUPERVISOR", "SENIOR_OFFICER")
DEFAULT_SUPERVISOR_HOURS = 24
DEFAULT_SENIOR_HOURS = 12
OPEN_STATUSES = ("RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED", "SENSITIVE_HOLD")


def enabled() -> bool:
    return bool(settings.ESCALATION_LEVELS_ENABLED)


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo is not None else dt


def escalation_hours_for(db: Session, category_id: Optional[str]) -> Tuple[int, int]:
    """Read (supervisor_hours, senior_hours) from active snapshot's escalation_hours (default 24|12)."""
    snap = policy_store.active_snapshot(db)
    if snap and category_id:
        for row in snap.get(policy_store.CATEGORIES, []):
            if row.get("category_id") == category_id and row.get("escalation_hours"):
                parts = row["escalation_hours"].split("|")
                if len(parts) == 2 and all(p.isdigit() and int(p) > 0 for p in parts):
                    return int(parts[0]), int(parts[1])
    return DEFAULT_SUPERVISOR_HOURS, DEFAULT_SENIOR_HOURS


def _processed_triggers(g: Grievance) -> List[str]:
    if not g.processed_escalation_triggers_json:
        return []
    try:
        data = json.loads(g.processed_escalation_triggers_json)
        return [str(x) for x in data] if isinstance(data, list) else []
    except ValueError:
        return []


def _mark_trigger(g: Grievance, trigger_key: str) -> None:
    items = _processed_triggers(g)
    if trigger_key not in items:
        items.append(trigger_key)
        g.processed_escalation_triggers_json = json.dumps(items)


def _find_owner(db: Session, department_id: Optional[str], level: str) -> Optional[User]:
    """The account that answers for an escalation level: one of the department's own if there is one, else any."""
    role = roles.ESCALATION_ACCOUNT_ROLE[level]
    if department_id:
        u = (
            db.query(User)
            .filter(User.role == role, User.is_active.is_(True), User.department_id == department_id)
            .order_by(User.id)
            .first()
        )
        if u is not None:
            return u
    return db.query(User).filter(User.role == role, User.is_active.is_(True)).order_by(User.id).first()


def _notify_owner(db: Session, g: Grievance, owner: Optional[User], level: str, reason: str, now: datetime) -> None:
    recipient = owner.username if owner else level
    db.add(Notification(
        grievance_id=g.reference_no,
        channel="IN_APP",
        recipient=recipient,
        message=f"Case {g.reference_no} escalated to {level}: {reason}",
        status="PENDING",
        created_at=now,
    ))


def escalate_one_level(
    db: Session,
    g: Grievance,
    *,
    trigger_key: str,
    reason: str,
    actor: str,
    now: Optional[datetime] = None,
) -> Dict[str, object]:
    """Advance exactly one level (OFFICER -> SUPERVISOR -> SENIOR_OFFICER -> human intervention).
    Processes each trigger_key once. Preserves original created_at, evidence, and past history.
    """
    now_n = _naive(now) or datetime.now(timezone.utc).replace(tzinfo=None)
    if trigger_key in _processed_triggers(g):
        return {"escalated": False, "reason": "already_processed", "owner_level": g.owner_level}

    _mark_trigger(g, trigger_key)
    cur_level = g.owner_level if g.owner_level in LEVELS else "OFFICER"
    sup_h, sen_h = escalation_hours_for(db, g.category_id)

    if cur_level == "OFFICER":
        next_level = "SUPERVISOR"
        timer_hours = sup_h
    elif cur_level == "SUPERVISOR":
        next_level = "SENIOR_OFFICER"
        timer_hours = sen_h
    else:
        # Missed senior deadline -> flag human intervention
        g.human_intervention_required = True
        g.needs_review = True
        g.escalation_due_at = None
        db.add(StatusHistory(
            grievance_id=g.reference_no,
            from_status=g.status,
            to_status=g.status,
            actor=actor,
            note=f"Missed {cur_level} deadline ({reason}); flagged for human intervention.",
            timestamp=now_n,
        ))
        db.add(AuditLog(
            actor=actor,
            tool_action="escalation_human_intervention",
            affected_record=g.reference_no,
            summary=f"Senior deadline missed ({trigger_key}); human intervention flagged.",
            timestamp=now_n,
        ))
        db.flush()
        return {"escalated": True, "owner_level": cur_level, "human_intervention_required": True}

    g.owner_level = next_level
    g.escalation_due_at = now_n + timedelta(hours=timer_hours)
    owner = _find_owner(db, g.department_id, next_level)
    if owner is not None:
        g.assigned_to = owner.full_name or owner.username
    _notify_owner(db, g, owner, next_level, reason, now_n)

    db.add(StatusHistory(
        grievance_id=g.reference_no,
        from_status=g.status,
        to_status=g.status,
        actor=actor,
        note=(
            f"Escalated {cur_level} -> {next_level} ({reason}); "
            f"new {next_level.lower()} deadline {g.escalation_due_at.isoformat()}Z"
        ),
        timestamp=now_n,
    ))
    db.add(AuditLog(
        actor=actor,
        tool_action="escalate_owner_level",
        affected_record=g.reference_no,
        summary=f"Escalated {cur_level} -> {next_level} ({trigger_key}); timer +{timer_hours}h.",
        timestamp=now_n,
    ))
    db.flush()
    return {
        "escalated": True,
        "from_level": cur_level,
        "owner_level": next_level,
        "escalation_due_at": g.escalation_due_at.isoformat() + "Z",
        "human_intervention_required": bool(g.human_intervention_required),
    }


def check_missed_deadlines(db: Session, *, now: Optional[datetime] = None) -> int:
    """Evaluate missed deadlines for open cases using the injected clock `now`."""
    now_n = _naive(now) or datetime.now(timezone.utc).replace(tzinfo=None)
    rows = (
        db.query(Grievance)
        .filter(Grievance.status.in_(OPEN_STATUSES))
        .order_by(Grievance.id)
        .limit(500)
        .all()
    )
    count = 0
    for g in rows:
        lvl = g.owner_level if g.owner_level in LEVELS else "OFFICER"
        if lvl == "OFFICER":
            eff_due = _naive(g.due_date)
            if task_service.enabled():
                trows = task_service.get_tasks(db, g.reference_no)
                if trows:
                    eff_due = _naive(task_service.effective_due_date(trows, g.due_date))
            if eff_due is not None and eff_due < now_n:
                res = escalate_one_level(
                    db, g,
                    trigger_key=f"deadline:OFFICER:{eff_due.isoformat()}",
                    reason="duty officer deadline missed",
                    actor="AI_SCHEDULER",
                    now=now_n,
                )
                if res.get("escalated"):
                    count += 1
        else:
            esc_due = _naive(g.escalation_due_at)
            if esc_due is not None and esc_due < now_n:
                res = escalate_one_level(
                    db, g,
                    trigger_key=f"deadline:{lvl}:{esc_due.isoformat()}",
                    reason=f"{lvl.lower()} deadline missed",
                    actor="AI_SCHEDULER",
                    now=now_n,
                )
                if res.get("escalated"):
                    count += 1
    if count:
        db.commit()
    return count
