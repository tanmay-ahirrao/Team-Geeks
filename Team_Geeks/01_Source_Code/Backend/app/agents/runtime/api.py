"""Staff-only runtime API, mounted at /api/agents/runtime/. Run records have the fixed shape of PRD Appendix A (Track J fixtures)."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core import roles
from app.agents import loader
from app.agents.runtime import worker
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.caseview import sensitive_refs
from app.agents.runtime.models import AgPending, AgRun
from app.agents.runtime.util import iso_z
from app.core.config import settings
from app.core.security import require_roles
from app.db.models import Grievance, User
from app.db.session import get_db
from app.services import staff_scope

router = APIRouter(tags=["agents-runtime"])
_staff = require_roles(*roles.CASE_STAFF)


def _record(r: AgRun, hide_ref: bool) -> Dict[str, Any]:
    try:
        actions = json.loads(r.actions_json or "[]")
    except ValueError:
        actions = []
    return {"id": r.id, "agent": r.agent, "version": r.version, "event": {"id": r.event_id, "type": r.event_type},
            "reference_no": None if hide_ref else r.reference_no, "mode": r.mode, "outcome": r.outcome, "steps": r.steps,
            "model_calls": r.model_calls, "duration_ms": r.duration_ms, "started_at": iso_z(r.started_at),
            "summary": r.summary, "actions": actions}


@router.get("/runs")
def list_runs(limit: int = Query(50, ge=1, le=200), agent: Optional[str] = None, reference_no: Optional[str] = None,
              before_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(_staff)):
    q = db.query(AgRun)
    if agent:
        q = q.filter(AgRun.agent == agent)
    if reference_no:
        q = q.filter(AgRun.reference_no == reference_no)
    if before_id:
        q = q.filter(AgRun.id < before_id)
    if user.role != roles.ADMIN:      # only runs about the officer's own cases; runs with no case are admin only
        q = staff_scope.own_cases(q.join(Grievance, Grievance.reference_no == AgRun.reference_no), user)
    rows: List[AgRun] = q.order_by(AgRun.id.desc()).limit(limit).all()
    hidden = set()
    if user.role != roles.ADMIN:      # officers never see the reference of a confidential case in this feed
        hidden = sensitive_refs(db, [r.reference_no for r in rows if r.reference_no])
    return staff_scope.redact(db, user, {"runs": [_record(r, r.reference_no in hidden) for r in rows]})


@router.get("/events/stats")
def event_stats(user: User = Depends(_staff)):
    return DbEventBus().stats()


@router.get("/health")
def health(db: Session = Depends(get_db), user: User = Depends(_staff)):
    agents = loader.collect_agents()
    model = loader.get_model_client()
    status = getattr(model, "status", None)
    stuck = db.query(func.count(AgPending.id)).filter(AgPending.status == "EXECUTING").scalar() or 0
    waiting = db.query(func.count(AgPending.id)).filter(AgPending.status == "WAITING").scalar() or 0
    since = db.query(AgRun.mode, func.count(AgRun.id)).group_by(AgRun.mode).all()
    return {
        "agents_enabled": bool(settings.AGENTS_ENABLED), "mode": settings.AGENTS_MODE,
        "model": status() if callable(status) else {"configured": False, "layer": "none"},
        "agents": [{"name": a.name, "version": a.version, "flag": a.flag, "enabled": worker.agent_enabled(a)} for a in agents],
        "worker": {"last_run_at": worker.STATE.get("last_run_at"), "last_detect_at": worker.STATE.get("last_detect_at")},
        "events": DbEventBus().stats(), "l2": {"waiting": int(waiting), "stuck_executing": int(stuck)},
        "runs_by_mode": {m: int(c) for m, c in since},
    }
