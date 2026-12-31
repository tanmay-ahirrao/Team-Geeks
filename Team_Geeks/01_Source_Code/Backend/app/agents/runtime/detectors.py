"""
Detectors poll the EXISTING tables and publish events (Appendix B), so events appear with zero edits to endpoints.
They only read, never write the grievance tables, and publish only event types that an enabled agent subscribes to
(M5: flags OFF means no events and no behaviour change). Replays are harmless: dedupe_key is unique.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, Optional, Set

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.agents.runtime.util import to_naive_utc
from app.core.config import settings
from app.db.models import Attachment, Grievance, GrievanceTask, Incident, IncidentMember, SLAAlert, StatusHistory
from app.services import tasks as task_service

logger = logging.getLogger(__name__)
OPEN = ["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED", "SENSITIVE_HOLD"]
SCAN_ROWS = 2000


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    return to_naive_utc(dt)


def _hours(a: datetime, b: datetime) -> int:
    return max(0, int((a - b).total_seconds() // 3600))


def _pub(bus, budget: list, type_: str, ref: Optional[str], payload: Dict[str, Any], key: str) -> None:
    if budget[0] <= 0:
        return
    if bus.publish(type_, ref, payload, key) is not None:
        budget[0] -= 1
        budget[1] += 1


def case_created(db, bus, now, budget):
    cut = now - timedelta(hours=settings.AGENTS_DETECT_LOOKBACK_HOURS)
    for ref, in db.query(Grievance.reference_no).filter(Grievance.created_at >= cut).order_by(Grievance.id.desc()).limit(SCAN_ROWS):
        _pub(bus, budget, "case.created", ref, {}, f"case.created:{ref}")


def evidence_added(db, bus, now, budget):
    """New citizen photos. Answers and disputes already have their own events."""
    cut = now - timedelta(hours=settings.AGENTS_DETECT_LOOKBACK_HOURS)
    q = (db.query(Attachment.id, Attachment.grievance_id).filter(Attachment.kind == "CITIZEN", Attachment.created_at >= cut)
         .order_by(Attachment.id.desc()).limit(SCAN_ROWS))
    for aid, ref in q:
        _pub(bus, budget, "evidence.added", ref, {"photo_id": aid}, f"evidence.added:photo:{aid}")


def case_stale(db, bus, now, budget):
    cut = now - timedelta(hours=settings.AGENT_STALE_HOURS)
    q = (db.query(Grievance.reference_no, Grievance.created_at, func.max(StatusHistory.timestamp))
         .outerjoin(StatusHistory, StatusHistory.grievance_id == Grievance.reference_no)
         .filter(Grievance.status.in_(OPEN)).group_by(Grievance.reference_no, Grievance.created_at)
         .limit(SCAN_ROWS))
    for ref, created, last in q:
        moments = [m for m in (_naive(created), _naive(last)) if m]
        if moments and max(moments) < cut:
            _pub(bus, budget, "case.stale", ref, {"hours": _hours(now, max(moments))}, f"case.stale:{ref}:{now:%Y-%m-%d}")


def sla_breached(db, bus, now, budget):
    if task_service.enabled():
        q = (db.query(GrievanceTask.reference_no, func.min(GrievanceTask.due_date))
             .join(Grievance, Grievance.reference_no == GrievanceTask.reference_no)
             .filter(Grievance.status.in_(OPEN),
                     GrievanceTask.status.notin_(list(task_service.DONE_STATUSES | task_service.CANCELLED_STATUSES)),
                     GrievanceTask.due_date.isnot(None), GrievanceTask.due_date < now)
             .group_by(GrievanceTask.reference_no).limit(SCAN_ROWS))
    else:
        q = (db.query(Grievance.reference_no, Grievance.due_date)
             .filter(Grievance.status.in_(OPEN), Grievance.due_date.isnot(None), Grievance.due_date < now).limit(SCAN_ROWS))
    for ref, due in q:
        _pub(bus, budget, "sla.breached", ref, {"hours_over": _hours(now, _naive(due))}, f"sla.breached:{ref}:{now:%Y-%m-%d}")


def sla_at_risk(db, bus, now, budget):
    """Uses the alerts the existing scheduler already raised from the existing predictor (reading, never re-predicting)."""
    q = (db.query(SLAAlert.grievance_id, SLAAlert.breach_probability, Grievance.due_date)
         .join(Grievance, Grievance.reference_no == SLAAlert.grievance_id)
         .filter(SLAAlert.status == "ACTIVE", Grievance.status.in_(OPEN)).limit(SCAN_ROWS))
    for ref, prob, due in q:
        if task_service.enabled():
            trows = task_service.get_tasks(db, ref)
            due = task_service.effective_due_date(trows, due) if trows else due
        due_n = _naive(due)
        if due_n is not None and due_n <= now:
            continue                                               # already breached: that is another event
        left = _hours(due_n, now) if due_n else 0
        _pub(bus, budget, "sla.at_risk", ref, {"hours_left": left, "risk": round(float(prob or 0), 2)}, f"sla.at_risk:{ref}:{now:%Y-%m-%d}")


def dept_no_response(db, bus, now, budget):
    cut = now - timedelta(hours=settings.AGENTS_NO_RESPONSE_HOURS)
    human = and_(StatusHistory.grievance_id == Grievance.reference_no, ~StatusHistory.actor.startswith("AI_", autoescape=True))
    if task_service.enabled():
        q = (db.query(Grievance.reference_no, Grievance.created_at, func.max(StatusHistory.timestamp))
             .join(GrievanceTask, GrievanceTask.reference_no == Grievance.reference_no)
             .outerjoin(StatusHistory, human)
             .filter(Grievance.status.in_(["TRIAGED", "IN_PROGRESS"]), GrievanceTask.assignee.isnot(None))
             .group_by(Grievance.reference_no, Grievance.created_at).limit(SCAN_ROWS))
    else:
        q = (db.query(Grievance.reference_no, Grievance.created_at, func.max(StatusHistory.timestamp))
             .outerjoin(StatusHistory, human)
             .filter(Grievance.status.in_(["TRIAGED", "IN_PROGRESS"]), Grievance.assigned_to.isnot(None))
             .group_by(Grievance.reference_no, Grievance.created_at).limit(SCAN_ROWS))
    for ref, created, last in q:
        moments = [m for m in (_naive(created), _naive(last)) if m]
        if moments and max(moments) < cut:
            _pub(bus, budget, "dept.no_response", ref, {"hours": _hours(now, max(moments))}, f"dept.no_response:{ref}:{now:%Y-%m-%d}")


def _count_to(db: Session, ref: str, status: str) -> int:
    return int(db.query(func.count(StatusHistory.id)).filter(StatusHistory.grievance_id == ref, StatusHistory.to_status == status,
                                                      StatusHistory.from_status != StatusHistory.to_status).scalar() or 0)


def case_resolved(db, bus, now, budget):
    cut = now - timedelta(hours=settings.AGENTS_DETECT_LOOKBACK_HOURS)
    for ref, in db.query(Grievance.reference_no).filter(Grievance.status == "RESOLVED", Grievance.updated_at >= cut,
                                                      # an answered question has no work to verify
                                                      (Grievance.policy_rule.is_(None)) | (Grievance.policy_rule != "RULE_07_INFORMATION_AUTO_RESOLVE")).limit(SCAN_ROWS):
        n = max(1, _count_to(db, ref, "RESOLVED"))
        _pub(bus, budget, "case.resolved", ref, {}, f"case.resolved:{ref}:{n}")


def case_disputed(db, bus, now, budget):
    cut = now - timedelta(hours=settings.AGENTS_DETECT_LOOKBACK_HOURS)
    for ref, in db.query(Grievance.reference_no).filter(Grievance.status == "DISPUTED_REOPENED", Grievance.updated_at >= cut).limit(SCAN_ROWS):
        n = max(1, _count_to(db, ref, "DISPUTED_REOPENED"))
        _pub(bus, budget, "case.disputed", ref, {"count": n}, f"case.disputed:{ref}:{n}")


def incident_changed(db, bus, now, budget):
    cut = now - timedelta(days=settings.CLUSTER_WINDOW_DAYS)
    q = (db.query(Incident.id, func.count(IncidentMember.id))
         .join(IncidentMember, and_(IncidentMember.incident_id == Incident.id, IncidentMember.status != "REJECTED"))
         .filter(Incident.status != "REJECTED", Incident.created_at >= cut).group_by(Incident.id).limit(SCAN_ROWS))
    for iid, members in q:
        if members >= 2:
            _pub(bus, budget, "incident.changed", None, {"incident_id": iid, "members": int(members)}, f"incident:{iid}:{members}")


def digest_due(db, bus, now, budget):
    y, w, _ = now.isocalendar()
    _pub(bus, budget, "digest.due", None, {"period": f"{y}-W{w:02d}"}, f"digest:{y}-{w:02d}")


def redteam_nightly(db, bus, now, budget):
    _pub(bus, budget, "redteam.nightly", None, {}, f"redteam:{now:%Y-%m-%d}")


DETECTORS: Dict[str, Callable] = {
    "case.created": case_created, "evidence.added": evidence_added, "case.stale": case_stale, "sla.at_risk": sla_at_risk, "sla.breached": sla_breached,
    "dept.no_response": dept_no_response, "case.resolved": case_resolved, "case.disputed": case_disputed,
    "incident.changed": incident_changed, "digest.due": digest_due, "redteam.nightly": redteam_nightly,
}


def run_detectors(db: Session, bus, types: Iterable[str], now: Optional[datetime] = None) -> Dict[str, int]:
    """Publish events for the wanted types. Returns {event type: number of NEW events}. One failing detector never stops the rest."""
    from app.agents.runtime.util import utcnow
    now = _naive(now) or utcnow()
    wanted: Set[str] = set(types)
    out: Dict[str, int] = {}
    for etype, fn in DETECTORS.items():
        if etype not in wanted:
            continue
        budget = [settings.AGENTS_DETECT_MAX_PER_SCAN, 0]
        try:
            fn(db, bus, now, budget)
        except Exception as e:
            db.rollback()
            logger.warning("detector %s failed (%s)", etype, type(e).__name__)
        out[etype] = budget[1]
    return out
