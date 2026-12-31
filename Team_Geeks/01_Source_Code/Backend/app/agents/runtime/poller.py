"""
Executes approved `agent:<tool>` L2 calls exactly once; never after rejection; never touches native reroute / SLA proposals.

Exactly-once: a row is claimed with `UPDATE ... WHERE status='WAITING'` (one winner, also across two pollers or a restart),
then the tool runs, then the row becomes EXECUTED or FAILED. If the process dies in between the row stays EXECUTING and is
reported by /health for a human to look at: at-most-once is the safe failure for an action that may already have happened.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.agents.contracts import AgentDef
from app.agents.runtime.caseview import build_case_view
from app.agents.runtime.context import RuntimeContext
from app.agents.runtime.models import AgPending
from app.agents.runtime.registry import RuntimeRegistry
from app.agents.runtime.tracer import RuntimeTracer
from app.agents.runtime.util import utcnow
from app.db.models import ApprovalRequest

logger = logging.getLogger(__name__)


def run_pending(session_factory: Callable[[], Session], registry: RuntimeRegistry, agents: Dict[str, AgentDef],
                is_enabled: Callable[[AgentDef], bool], bus: Any, model: Any, limit: int = 50,
                tracer_sink=None) -> Dict[str, int]:
    stats = {"executed": 0, "rejected": 0, "failed": 0, "skipped": 0}
    db = session_factory()
    try:
        rows = (db.query(AgPending).filter(AgPending.status == "WAITING").order_by(AgPending.id).limit(limit).all())
        for row in rows:
            req = db.get(ApprovalRequest, row.approval_id)
            if req is None:
                _finish(db, row.id, "WAITING", "FAILED", "approval_missing")
                stats["failed"] += 1
                continue
            if req.status == "REJECTED":
                _finish(db, row.id, "WAITING", "REJECTED", None)
                stats["rejected"] += 1
                continue
            if req.status != "APPROVED":
                continue                                           # still waiting for a human
            agent = agents.get(row.agent)
            if agent is None or not is_enabled(agent):
                stats["skipped"] += 1                              # flag off: behave as if the agent did not exist
                continue
            claimed = db.execute(update(AgPending).where(AgPending.id == row.id, AgPending.status == "WAITING")
                                 .values(status="EXECUTING"))
            db.commit()
            if claimed.rowcount != 1:
                continue                                           # another poller owns it
            spec = registry.get(row.tool_name)
            if spec is None or spec.name not in {t.name for t in agent.tools}:
                _finish(db, row.id, "EXECUTING", "FAILED", "unknown_tool")
                stats["failed"] += 1
                continue
            try:
                args = json.loads(row.args_json or "{}")
                case = build_case_view(db, row.reference_no)
                tracer = RuntimeTracer(row.reference_no, bool(case and case.sensitive), case.text if case else None, tracer_sink)
                ctx = RuntimeContext(registry=registry, bus=bus, model=model, case=case, event=None, agent=agent,
                                     budget=None, now=None, db=db, trace=tracer)
                res = ctx.execute_approved(spec, args)
                tracer.end()
                if res.ok:
                    _finish(db, row.id, "EXECUTING", "EXECUTED", None, executed=True)
                    stats["executed"] += 1
                else:
                    _finish(db, row.id, "EXECUTING", "FAILED", (res.error or "failed")[:60])
                    stats["failed"] += 1
            except Exception as e:
                db.rollback()
                logger.warning("approved agent tool failed (%s)", type(e).__name__)
                _finish(db, row.id, "EXECUTING", "FAILED", "tool_error")
                stats["failed"] += 1
        return stats
    finally:
        db.close()


def _finish(db: Session, row_id: int, expect: str, status: str, error: Optional[str], executed: bool = False) -> None:
    vals: Dict[str, Any] = {"status": status, "error": error}
    if executed or status == "EXECUTED":
        vals["executed_at"] = utcnow()
    db.execute(update(AgPending).where(AgPending.id == row_id, AgPending.status == expect).values(**vals))
    db.commit()
