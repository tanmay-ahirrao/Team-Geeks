"""Sentinel ports. Writes use the session passed in and never commit (the tool wraps them in one savepoint)."""
from __future__ import annotations

from sqlalchemy import update

from app.agents import adapter_common as common
from app.agents.sentinel import ports
from app.db.models import Grievance, StatusHistory, WorkOrder
from app.services import urgency
from app.services.safety_guard import safety_guard

ACTOR = "AI_AGENT:sentinel"
# Not RESOLVED or DISPUTED_REOPENED: a history row there counts as another resolution or dispute.
MOVABLE = ("RECEIVED", "TRIAGED", "IN_PROGRESS")


def get_triage(db, reference_no):
    g = common.public_case(db, reference_no)
    if g is None:
        return None
    return {"verdict": g.policy_verdict, "category_id": g.category_id, "priority": g.priority,
            "confidence": g.confidence, "rule_ids": [g.policy_rule] if g.policy_rule else []}


def set_verdict_if(db, reference_no, expected, new) -> bool:
    if (expected, new) != ("AUTO_HANDLE", "HUMAN_REVIEW") or common.public_case(db, reference_no) is None:
        return False
    res = db.execute(
        update(Grievance)
        .where(Grievance.reference_no == reference_no, Grievance.policy_verdict == expected,
               Grievance.status.in_(MOVABLE))
        .values(policy_verdict=new, updated_at=Grievance.updated_at))
    return res.rowcount == 1


def add_officer_flag(db, reference_no, reason_code):
    g = common.require_public(db, reference_no)
    common.keep_updated_at(g)
    urgency.flag(db, g, [urgency.SAFETY_DOUBT], actor=ACTOR)     # the reason code goes in the timeline note
    db.flush()


def add_timeline_note(db, reference_no, note):
    g = common.require_public(db, reference_no)
    db.add(StatusHistory(grievance_id=g.reference_no, from_status=g.status, to_status=g.status,
                         actor=ACTOR, note=note))
    db.flush()


def mark_work_order_for_review(db, reference_no):
    g = common.require_public(db, reference_no)
    for wo in db.query(WorkOrder).filter(WorkOrder.grievance_id == g.reference_no, WorkOrder.status == "DISPATCHED"):
        wo.status = "NEEDS_REVIEW"
    db.flush()


def evaluate_safety(text) -> bool:
    """The keyword guard only: local, no network."""
    r = safety_guard.inspect(text)
    return bool(r.is_sensitive or r.escalation_rule != "RULE_DEFAULT_SAFE")


def wire() -> None:
    if ports.PORTS == ports.SentinelPorts():
        ports.configure(get_triage=get_triage, set_verdict_if=set_verdict_if, add_officer_flag=add_officer_flag,
                        add_timeline_note=add_timeline_note, mark_work_order_for_review=mark_work_order_for_review,
                        evaluate_safety=evaluate_safety)
