"""
L2 bridge (R3, R4). An L2 tool never acts: it queues an ApprovalRequest and a human decides.

  * cm_propose_reroute / cm_propose_extend_sla  -> ApprovalRequest with the EXISTING action types `reroute_department` /
    `extend_sla` and the existing payload keys. The existing resolve_approval_request executes them on approval; the poller
    in poller.py must never touch them (it would run twice).
  * every other L2 tool -> ApprovalRequest(action_type='agent:<tool>') plus an ag_pending row; poller.py executes the tool
    exactly once after approval and never after rejection.
New native mappings are additive: register_native().
"""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, Optional, Tuple

from sqlalchemy.orm import Session

from app.agents.contracts import ToolResult, ToolSpec
from app.agents.runtime.models import AgPending
from app.agents.runtime.util import quotes_text
from app.db.models import ApprovalRequest, Department, Grievance

QUEUED = "queued_for_approval"


def _reroute_payload(db: Session, g: Grievance, args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    target = args.get("target_department_id")
    if not isinstance(target, str) or not target or target == g.department_id:
        return None
    if db.query(Department).filter(Department.department_id == target).first() is None:
        return None
    return {"target_department_id": target}


def _sla_payload(db: Session, g: Grievance, args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    extra = args.get("extra_days")
    if not isinstance(extra, int) or isinstance(extra, bool) or not 1 <= extra <= 14:
        return None
    return {"extra_days": extra}


# tool name -> (existing action type, payload builder). Executed by the existing code on approval.
NATIVE: Dict[str, Tuple[str, Callable[[Session, Grievance, Dict[str, Any]], Optional[Dict[str, Any]]]]] = {
    "cm_propose_reroute": ("reroute_department", _reroute_payload),
    "cm_propose_extend_sla": ("extend_sla", _sla_payload),
}


def register_native(tool_name: str, action_type: str, builder) -> None:
    if action_type not in ("reroute_department", "extend_sla"):
        raise ValueError("only the two action types the existing executor understands can be native")
    NATIVE[tool_name] = (action_type, builder)


def action_type_for(tool_name: str) -> str:
    return NATIVE[tool_name][0] if tool_name in NATIVE else f"agent:{tool_name}"


def _reason(ctx, args: Dict[str, Any]) -> str:
    default = f"Proposed by {ctx.actor}"
    r = args.get("reason")
    if not isinstance(r, str) or not r.strip():
        return default
    r = " ".join(r.split())[:200]
    return default if (ctx.case is not None and quotes_text(r, ctx.case.text)) else f"{default}: {r}"


def queue_l2(ctx, spec: ToolSpec, args: Dict[str, Any]) -> ToolResult:
    db: Optional[Session] = ctx.db
    ref = (ctx.case.reference_no if ctx.case else None) or (args.get("reference_no") if isinstance(args.get("reference_no"), str) else None)
    if db is None or not ref:
        return ToolResult(ok=False, error="invalid_args")
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if g is None:
        return ToolResult(ok=False, error="invalid_args")

    native = NATIVE.get(spec.name)
    if native:
        payload = native[1](db, g, args)
        if payload is None:
            return ToolResult(ok=False, error="invalid_args")
    else:
        payload = {k: v for k, v in args.items()}
    payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    if len(payload_json) > 4000:
        return ToolResult(ok=False, error="invalid_args")
    action = action_type_for(spec.name)

    dup = (db.query(ApprovalRequest)
           .filter(ApprovalRequest.grievance_id == ref, ApprovalRequest.action_type == action,
                   ApprovalRequest.status == "PENDING_APPROVAL", ApprovalRequest.payload_json == payload_json).first())
    if dup is not None:                                    # the same proposal is already waiting: do not pile up
        return ToolResult(ok=False, error=QUEUED, approval_id=dup.id, data={"deduped": True})

    req = ApprovalRequest(grievance_id=ref, action_type=action, payload_json=payload_json, reason=_reason(ctx, args),
                          status="PENDING_APPROVAL", requested_by=ctx.actor)
    db.add(req)
    db.flush()
    if not native:
        db.add(AgPending(approval_id=req.id, tool_name=spec.name, agent=ctx.agent_name, agent_version=ctx.agent_version,
                         reference_no=ref, args_json=payload_json, status="WAITING", trace_id=getattr(ctx.trace, "trace_id", None)))
    db.commit()
    return ToolResult(ok=False, error=QUEUED, approval_id=req.id, data={"action_type": action})
