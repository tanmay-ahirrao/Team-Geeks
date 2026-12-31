"""
Supervised Autonomous Workflow Engine (Feature E).
- Explicit Tool Registry (safe autonomous tools vs risky approval-gated tools)
- Deterministic Validator enforcing Policy Gate & non-negotiable invariants:
  * Never auto-close (closure requires citizen confirmation or officer verification)
  * Sensitive cases (SENSITIVE_HOLD / identity_mask) never auto-re-route or auto-close; masked content
  * Risky actions (reroute_department, downgrade_priority, close_duplicate, modify_sensitive_case)
    go to ApprovalRequest(status="PENDING_APPROVAL")
- Idempotent Escalation Ladder (each step fires at most once per grievance)
"""
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

from sqlalchemy.orm import Session

from app.services import tasks as task_service, urgency
from app.core.config import settings
from app.db.models import (
    Grievance, Category, StatusHistory, AuditLog, ApprovalRequest
)
from app.services.sla_predictor import sla_predictor
from app.services.notifications import enqueue_notification, render_status_message

logger = logging.getLogger(__name__)

SAFE_TOOLS = {
    "nudge_assignee",
    "raise_breach_priority",
    "escalate_to_supervisor",
    "send_citizen_delay_notice",
    "send_resolution_reminder",
    "escalate_unconfirmed_resolution",
    "escalate_sensitive_fast_track",
}

APPROVAL_GATED_TOOLS = {
    "reroute_department",
    "downgrade_priority",
    "close_duplicate",
    "modify_sensitive_case",
    "extend_sla",
}


def _already_executed(db: Session, ref_no: str, tool_action: str) -> bool:
    return (
        db.query(AuditLog)
        .filter(AuditLog.affected_record == ref_no, AuditLog.tool_action == tool_action)
        .first()
        is not None
    )


def validate_and_execute(
    tool_name: str,
    grievance: Grievance,
    payload: Dict[str, Any],
    reason: str,
    db: Session,
    actor: str = "AI_AUTONOMY_PLANNER",
) -> Dict[str, Any]:
    """Deterministic validator: checks invariants before executing or queuing for human approval."""
    if tool_name in ("auto_close", "CITIZEN_SATISFIED"):
        raise ValueError("Invariant violation: autonomous engine may never auto-close a grievance.")

    requires_approval = (tool_name in APPROVAL_GATED_TOOLS) or (
        grievance.identity_mask and tool_name not in SAFE_TOOLS
    )
    if requires_approval:
        existing = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.grievance_id == grievance.reference_no,
                ApprovalRequest.action_type == tool_name,
                ApprovalRequest.status == "PENDING_APPROVAL",
            )
            .first()
        )
        if existing:
            return {"status": "ALREADY_PENDING", "approval_id": existing.id}

        req = ApprovalRequest(
            grievance_id=grievance.reference_no,
            action_type=tool_name,
            payload_json=json.dumps(payload),
            reason=reason,
            status="PENDING_APPROVAL",
            requested_by=actor,
        )
        db.add(req)
        db.flush()
        db.add(AuditLog(
            actor=actor,
            agent_name="AutonomyPlanner",
            model_name="deterministic_validator",
            tool_action=f"queue_approval:{tool_name}",
            affected_record=grievance.reference_no,
            policy_rule="RULE_HUMAN_APPROVAL_REQUIRED",
            summary=f"Queued risky action '{tool_name}' for officer approval (ID #{req.id}): {reason}",
        ))
        db.commit()
        return {"status": "PENDING_APPROVAL", "approval_id": req.id}

    if tool_name not in SAFE_TOOLS:
        raise ValueError(f"Unknown tool: {tool_name}")

    # Idempotency check
    if _already_executed(db, grievance.reference_no, tool_name):
        return {"status": "SKIPPED_IDEMPOTENT"}

    summary = reason
    if tool_name == "nudge_assignee":
        db.add(StatusHistory(
            grievance_id=grievance.reference_no,
            from_status=grievance.status,
            to_status=grievance.status,
            actor="AI_AUTONOMY_AGENT",
            note=f"Automated nudge sent to {grievance.assigned_to or 'assignee'} (50% SLA elapsed).",
        ))
    elif tool_name == "raise_breach_priority":
        nxt = urgency.step_up(db, grievance, input_id="sla", source="sla", reason="predicted or actual breach")
        level = urgency.label(grievance.priority)
        summary = (f"SLA breach risk: urgency raised to {level} and supervisor alerted." if nxt
                   else f"SLA breach risk: urgency stays {level}; supervisor alerted.")
        db.add(StatusHistory(
            grievance_id=grievance.reference_no,
            from_status=grievance.status,
            to_status=grievance.status,
            actor="AI_AUTONOMY_AGENT",
            note=summary,
        ))
    elif tool_name == "escalate_to_supervisor":
        db.add(StatusHistory(
            grievance_id=grievance.reference_no,
            from_status=grievance.status,
            to_status=grievance.status,
            actor="AI_AUTONOMY_AGENT",
            note=f"SLA breached: escalated to Department Supervisor. {reason}",
        ))
        msg = render_status_message(grievance, "SLA_DELAY")
        enqueue_notification(db, grievance, msg, idempotency_key=f"sla_breach:{grievance.reference_no}")
    elif tool_name == "send_citizen_delay_notice":
        msg = render_status_message(grievance, "SLA_DELAY")
        enqueue_notification(db, grievance, msg, idempotency_key=f"delay_notice:{grievance.reference_no}")
    elif tool_name == "send_resolution_reminder":
        msg = render_status_message(grievance, "CONFIRM_REMINDER")
        enqueue_notification(db, grievance, msg, idempotency_key=f"confirm_rem:{grievance.reference_no}")
        db.add(StatusHistory(
            grievance_id=grievance.reference_no,
            from_status=grievance.status,
            to_status=grievance.status,
            actor="AI_AUTONOMY_AGENT",
            note="Sent citizen confirmation reminder for resolved grievance.",
        ))
    elif tool_name == "escalate_unconfirmed_resolution":
        db.add(StatusHistory(
            grievance_id=grievance.reference_no,
            from_status=grievance.status,
            to_status=grievance.status,
            actor="AI_AUTONOMY_AGENT",
            note="Unconfirmed resolution past wait window: escalated to officer for verification (never auto-closed).",
        ))
    elif tool_name == "escalate_sensitive_fast_track":
        db.add(StatusHistory(
            grievance_id=grievance.reference_no,
            from_status=grievance.status,
            to_status=grievance.status,
            actor="AI_AUTONOMY_AGENT",
            note="Confidential fast-track escalation to Senior Nodal Officer (identity masked).",
        ))

    db.add(AuditLog(
        actor="AI_AUTONOMY_AGENT",
        agent_name="AutonomyEngine",
        model_name="deterministic_ladder",
        tool_action=tool_name,
        affected_record=grievance.reference_no,
        policy_rule="RULE_AUTONOMOUS_ESCALATION_LADDER",
        summary=summary,
    ))
    db.commit()
    return {"status": "EXECUTED", "tool": tool_name}


def evaluate_ticket_ladder(
    grievance: Grievance,
    db: Session,
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Evaluates a single ticket against the configurable escalation ladder."""
    now = now or datetime.now(timezone.utc)
    actions: List[Dict[str, Any]] = []

    created = (
        grievance.created_at.replace(tzinfo=timezone.utc)
        if grievance.created_at and grievance.created_at.tzinfo is None
        else (grievance.created_at or now)
    )
    cat = db.query(Category).filter(Category.category_id == grievance.category_id).first()
    sla_days = cat.sla_days if cat else 7
    trows = task_service.get_tasks(db, grievance.reference_no) if task_service.enabled() else []
    raw_due = task_service.effective_due_date(trows, grievance.due_date) if trows else grievance.due_date
    due = (
        raw_due.replace(tzinfo=timezone.utc)
        if raw_due and raw_due.tzinfo is None
        else (raw_due or (created + timedelta(days=sla_days)))
    )
    elapsed_days = max(0.0, (now - created).total_seconds() / 86400.0)
    sla_ratio = elapsed_days / max(sla_days, 1)

    if grievance.status == "SENSITIVE_HOLD" or grievance.identity_mask:
        if grievance.status not in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED") and sla_ratio >= 0.25:
            actions.append(validate_and_execute(
                "escalate_sensitive_fast_track",
                grievance, {}, "Sensitive case >=25% SLA elapsed; fast-track senior officer alert.", db
            ))
        if grievance.status not in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED") and now > due:
            actions.append(validate_and_execute("raise_breach_priority", grievance, {}, "Ticket past due date.", db))
        return actions

    if grievance.status in ("RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED"):
        # Step 1: >= 50% SLA elapsed -> nudge assignee
        if sla_ratio >= 0.50:
            actions.append(validate_and_execute(
                "nudge_assignee",
                grievance, {}, f"50% of {sla_days}d SLA elapsed with ticket still {grievance.status}.", db
            ))

        # Step 2: Predicted breach >= threshold -> alert + raise priority one level
        alert = sla_predictor.evaluate_case_sla(grievance, db)
        if alert or sla_predictor.predict_case_delay(grievance, db)["breach_probability"] >= settings.SLA_ALERT_THRESHOLD:
            actions.append(validate_and_execute(
                "raise_breach_priority",
                grievance, {}, "Pre-emptive breach threshold reached.", db
            ))

        # Step 3: SLA breached -> escalate to supervisor + notify citizen
        if now > due:
            # no-op if the predicted-breach step already raised: one SLA raise per case
            actions.append(validate_and_execute("raise_breach_priority", grievance, {}, "Ticket past due date.", db))
            actions.append(validate_and_execute(
                "escalate_to_supervisor",
                grievance, {}, f"Ticket past due date ({due.strftime('%Y-%m-%d')}).", db
            ))

    elif grievance.status == "RESOLVED":
        updated = (
            grievance.updated_at.replace(tzinfo=timezone.utc)
            if grievance.updated_at and grievance.updated_at.tzinfo is None
            else (grievance.updated_at or now)
        )
        since_resolved = max(0.0, (now - updated).total_seconds() / 86400.0)
        if since_resolved >= settings.CONFIRM_REMINDER_DAYS:
            actions.append(validate_and_execute(
                "send_resolution_reminder",
                grievance, {}, f"Resolved {since_resolved:.1f}d ago without citizen confirmation.", db
            ))
        if since_resolved >= settings.CONFIRM_ESCALATE_DAYS:
            actions.append(validate_and_execute(
                "escalate_unconfirmed_resolution",
                grievance, {}, f"Unconfirmed {since_resolved:.1f}d after resolution; escalated for officer verification.", db
            ))

    return actions


def notify_status_change(grievance: Grievance, new_status: str, db: Session, tag: Optional[str] = None) -> None:
    msg = render_status_message(grievance, new_status)
    key = tag or f"status:{grievance.reference_no}:{new_status}:{datetime.now(timezone.utc).timestamp()}"
    enqueue_notification(db, grievance, msg, idempotency_key=key)
    if new_status == "RESOLVED" and grievance.department_id:        # officers' inbox (PRD v6 T13.5)
        from app.services.field_work import notify_officers
        ref = grievance.reference_no
        notify_officers(db, ref, grievance.department_id,
                        f"resolved:{ref}:{datetime.now(timezone.utc):%y%m%d%H%M}", f"Case {ref} was resolved.")


def propose_reroute(
    grievance: Grievance,
    target_department_id: str,
    reason: str,
    requested_by: str,
    db: Session,
) -> Dict[str, Any]:
    return validate_and_execute(
        "reroute_department",
        grievance,
        {"target_department_id": target_department_id},
        reason,
        db,
        actor=requested_by,
    )


def resolve_approval_request(
    approval_id: int,
    approve: bool,
    officer_name: str,
    db: Session,
) -> Optional[ApprovalRequest]:
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not req or req.status != "PENDING_APPROVAL":
        return None
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    req.status = "APPROVED" if approve else "REJECTED"
    req.reviewed_by = officer_name
    req.reviewed_at = now

    g = db.query(Grievance).filter(Grievance.reference_no == req.grievance_id).first()
    if approve and g:
        payload = json.loads(req.payload_json or "{}")
        if req.action_type == "reroute_department" and payload.get("target_department_id"):
            from app.services import rerouting
            payload.setdefault("old_value", g.department_id)
            req.payload_json = json.dumps(payload)
            rerouting.move(db, g, payload["target_department_id"], officer_name, "Approved re-route")
        elif req.action_type == "extend_sla" and payload.get("extra_days"):
            extra = max(-14, min(14, int(payload["extra_days"])))
            filed = g.created_at or now
            cap = (filed.replace(tzinfo=None) if filed.tzinfo else filed) + timedelta(days=14)
            trows = task_service.get_tasks(db, g.reference_no) if task_service.enabled() else []
            base_due = (task_service.effective_due_date(trows, g.due_date) if trows else g.due_date) or now
            if base_due.tzinfo is not None:
                base_due = base_due.astimezone(timezone.utc).replace(tzinfo=None)
            g.due_date = min(base_due + timedelta(days=extra), cap)
            if trows:
                for t in trows:
                    t_base = t.due_date or base_due
                    if t_base.tzinfo is not None:
                        t_base = t_base.astimezone(timezone.utc).replace(tzinfo=None)
                    task_service.update_task_fields(
                        db, t, actor=officer_name, reason="approved SLA extension",
                        due_date=min(t_base + timedelta(days=extra), cap),
                    )
            db.add(StatusHistory(
                grievance_id=g.reference_no,
                from_status=g.status,
                to_status=g.status,
                actor=officer_name,
                note=f"Approved deadline change of {extra:+d} day(s); new due date {g.due_date.strftime('%Y-%m-%d')}.",
            ))

    db.add(AuditLog(
        actor=officer_name,
        tool_action=f"{'approve' if approve else 'reject'}_request:{req.action_type}",
        affected_record=req.grievance_id,
        policy_rule="RULE_HUMAN_APPROVAL_DECISION",
        summary=f"Officer {officer_name} {req.status.lower()} '{req.action_type}' (Request #{req.id}).",
    ))
    db.commit()
    return req
