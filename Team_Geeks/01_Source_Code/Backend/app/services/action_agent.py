"""
Action Agent & Workflow Executor (Module 06).
Executes real-world actions permitted by the Policy Gate:
- Assigns department & default assignee from Category Master (D001-D020, C001-C030)
- Dispatches mock webhooks & work orders
- Simulates Citizen Email & WhatsApp notifications
- Enforces strict safety boundary: Blocks auto-resolution on SENSITIVE_HOLD
- Records full audit trail for every action.
"""
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core import roles
from app.services.safety_guard import safety_guard
from app.services import urgency
from app.db.models import (
    Grievance, Category, Department, WorkOrder, StatusHistory, AuditLog, User
)
from app.services.policy_gate import PolicyGateDecision
from app.services.notifications import enqueue_notification, flush_outbox
from app.services import auto_resolve

logger = logging.getLogger(__name__)

class ActionAgent:
    def execute_workflow(
        self,
        grievance: Grievance,
        category: Optional[Category],
        decision: PolicyGateDecision,
        db: Session,
        trace_id: Optional[str] = None,
        planner_fn=None,
        planner_mode: Optional[str] = None,
        budget=None,
        allow_model: bool = True,
    ) -> Dict[str, Any]:
        """
        Applies the Policy Gate decision. The decision itself (verdict, status, priority, SLA) is written by
        code. Department assignment, work order and citizen acknowledgement go through the guarded write
        tools in agent_write.py, each checked against the verdict and audited as AI_AGENT.
        """
        from app.services.agent_write import run_write_phase

        # 1. Update Grievance with Policy Gate outcome (code only, never a tool)
        grievance.policy_verdict = decision.verdict
        grievance.policy_rule = decision.rule_id
        grievance.confidence = decision.confidence
        grievance.identity_mask = decision.identity_mask

        # 2. Category-derived fields. Department and assignee are set by the assign_department tool below.
        if category:
            grievance.category_id = category.category_id
            urgency.assess_submission(db, grievance, category, safety_guard.inspect(grievance.raw_text))
            sla_days = category.sla_days or 7
            grievance.due_date = grievance.created_at + timedelta(days=sla_days)

        actions_taken = []

        # 3. Status and note according to the verdict
        if decision.verdict == "AUTO_HANDLE":
            grievance.status = "IN_PROGRESS"
            new_note = f"Auto-handling approved under {decision.rule_id}. Work order dispatched."
        elif decision.verdict == "SENSITIVE_HOLD":
            grievance.status = "SENSITIVE_HOLD"
            new_note = f"Sensitive grievance locked under {decision.rule_id}. Automated resolution strictly prohibited. Placed in Confidential Officer Queue."
            actions_taken.append("Confidential safety lock applied. Routed to restricted officer queue")
        else:  # HUMAN_REVIEW
            grievance.status = "TRIAGED"
            new_note = f"Held for officer verification under {decision.rule_id}: {decision.reason}"
            actions_taken.append("Held for Human Review; officer desk alert triggered")

        # 4. Guarded write phase (assign department, work order, fixed-template acknowledgement)
        writes = run_write_phase(
            self, grievance, category, decision, db, trace_id or f"trace-{grievance.reference_no}",
            planner_fn=planner_fn, planner_mode=planner_mode, budget=budget, allow_model=allow_model,
        )
        actions_taken.extend(writes.state.actions_taken)

        # 5. Record Status History (idempotent on re-run)
        existing_sh = db.query(StatusHistory).filter(
            StatusHistory.grievance_id == grievance.reference_no,
            StatusHistory.actor == "AI_ACTION_AGENT",
            StatusHistory.to_status == grievance.status,
        ).first()
        if existing_sh is None:
            db.add(StatusHistory(
                grievance_id=grievance.reference_no,
                from_status="RECEIVED",
                to_status=grievance.status,
                actor="AI_ACTION_AGENT",
                note=new_note,
            ))

        # 6. Record Audit Log
        audit = AuditLog(
            actor="AI_ACTION_AGENT",
            agent_name="ActionAgent",
            model_name="deterministic_workflow",
            tool_action="execute_workflow",
            affected_record=grievance.reference_no,
            confidence=decision.confidence,
            policy_rule=decision.rule_id,
            summary=f"Verdict: {decision.verdict}. Actions: {'; '.join(actions_taken)}"
        )
        db.add(audit)
        db.commit()

        return {
            "reference_no": grievance.reference_no,
            "verdict": decision.verdict,
            "rule_id": decision.rule_id,
            "status": grievance.status,
            "assigned_to": grievance.assigned_to,
            "identity_mask": grievance.identity_mask,
            "actions_taken": actions_taken,
            "write_phase": writes.summary(),
        }

    def resolve_information_request(
        self, grievance: Grievance, category: Category, decision: PolicyGateDecision,
        outcome: "auto_resolve.AutoResolveDecision", db: Session,
    ) -> Dict[str, Any]:
        """Send the approved answer and mark the QUESTION resolved. No work order, so no webhook, and the case
        stays open to dispute (only the citizen's confirmation can close it)."""
        ref = grievance.reference_no
        grievance.policy_verdict = decision.verdict
        grievance.policy_rule = auto_resolve.RULE_ID
        grievance.confidence = decision.confidence
        grievance.category_id = category.category_id
        grievance.department_id = category.responsible_department_id
        grievance.assigned_to = category.default_assignee       # who gets it back if the citizen disputes
        urgency.assess_submission(db, grievance, category, safety_guard.inspect(grievance.raw_text))
        grievance.due_date = grievance.created_at + timedelta(days=category.sla_days)
        grievance.status = "RESOLVED"
        grievance.ai_auto_closed = True

        db.add(StatusHistory(grievance_id=ref, from_status="RECEIVED", to_status="RESOLVED",
                             actor="AI_ACTION_AGENT", note=outcome.reason))
        db.add(AuditLog(actor="AI_ACTION_AGENT", agent_name="ActionAgent", model_name="deterministic_workflow",
                        tool_action=auto_resolve.AUDIT_ACTION, affected_record=ref,
                        confidence=decision.confidence, policy_rule=auto_resolve.RULE_ID, summary=outcome.reason))
        enqueue_notification(db, grievance, auto_resolve.answer_text(grievance, category, outcome.department_name),
                             idempotency_key=f"info_answer:{ref}")
        db.commit()
        flush_outbox(db)
        return {"reference_no": ref, "status": grievance.status,
                "actions_taken": ["Answered an information request from approved data; citizen notified"]}

    def _pick_balanced_assignee(self, department_id: str, fallback: str, db: Session) -> str:
        """Selects the active officer in the department with the fewest open grievances."""
        officers = (
            db.query(User)
            .filter(User.role == roles.JUNIOR, User.is_active == True, User.department_id == department_id)
            .all()
        )
        if not officers:
            return fallback
        counts = dict(
            db.query(Grievance.assigned_to, func.count(Grievance.id))
            .filter(
                Grievance.department_id == department_id,
                Grievance.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED"]),
            )
            .group_by(Grievance.assigned_to)
            .all()
        )
        best = min(officers, key=lambda o: counts.get(o.full_name or o.username, 0) + counts.get(o.username, 0))
        return best.full_name or best.username

    def _create_work_order(self, grievance: Grievance, category: Optional[Category], db: Session) -> WorkOrder:
        dept_id = grievance.department_id or "D001"
        existing_wo = db.query(WorkOrder).filter(
            WorkOrder.grievance_id == grievance.reference_no,
            WorkOrder.department_id == dept_id,
        ).first()
        if existing_wo is not None:
            return existing_wo
        dept = db.query(Department).filter(Department.department_id == grievance.department_id).first()
        webhook_id = dept.mock_webhook_id if dept else f"MOCK-WEBHOOK-{dept_id}"

        payload = {
            "work_order_id": f"WO-{grievance.reference_no}",
            "grievance_id": grievance.reference_no,
            "department": dept.department_name if dept else "Public Works Department",
            "assignee": grievance.assigned_to or "Duty Officer",
            "location": f"{grievance.locality}, {grievance.taluka}",
            "description": grievance.raw_text,
            "due_date": grievance.due_date.strftime("%Y-%m-%d") if grievance.due_date else None,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

        wo = WorkOrder(
            grievance_id=grievance.reference_no,
            department_id=dept_id,
            assignee=grievance.assigned_to or "Duty Officer",
            mock_webhook_id=webhook_id,
            payload=json.dumps(payload),
            status="DISPATCHED"
        )
        db.add(wo)
        db.flush()
        return wo

    def _send_notifications(self, grievance: Grievance, message: str, db: Session):
        enqueue_notification(
            db, grievance, message,
            idempotency_key=f"intake:{grievance.reference_no}:email",
        )
        enqueue_notification(
            db, grievance, message,
            idempotency_key=f"intake:{grievance.reference_no}:wa",
            channel="WHATSAPP_SIMULATED",
            recipient="+91-98XXXXXX01",
        )
        flush_outbox(db)

action_agent = ActionAgent()
