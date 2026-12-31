"""
Background Autonomy & SLA Scheduler (Feature E / B7).
Runs periodic scans across open & resolved-unconfirmed grievances:
- Evaluates escalation ladder & pre-emptive SLA alerts
- Flushes notification outbox with retries
- Logs Langfuse observability spans (with PII redaction)
- Guarded against duplicate runs under multi-worker Gunicorn via SCHEDULER_LEADER.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.observability import tracer
from app.db.models import Grievance, AuditLog
from app.db.session import SessionLocal
from app.services.auto_resolve import RULE_ID as INFO_ANSWER_RULE
from app.services import escalation, silent_citizens
from app.services.autonomy import evaluate_ticket_ladder
from app.services.leader import SchedulerLock
from app.services.notifications import flush_outbox
from app.services.queue_ranking import raise_alerts

logger = logging.getLogger(__name__)


def run_periodic_cycle(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Executes one complete autonomous monitoring + outbox flush cycle."""
    now = now or datetime.now(timezone.utc)
    trace_id = tracer.create_trace(reference_no="SCHEDULER-CYCLE", citizen_id="system", is_identity_masked=True)

    candidates = (
        db.query(Grievance)
        .filter(Grievance.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED", "SENSITIVE_HOLD", "RESOLVED"]))
        # an answered question has no work to confirm: no "is it fixed?" reminder and no escalation
        .filter(or_(Grievance.status != "RESOLVED", Grievance.policy_rule.is_(None),
                    Grievance.policy_rule != INFO_ANSWER_RULE))
        .limit(500)
        .all()
    )

    executed_actions = 0
    for g in candidates:
        res = evaluate_ticket_ladder(g, db, now=now)
        executed_actions += sum(1 for r in res if r.get("status") in ("EXECUTED", "PENDING_APPROVAL"))

    queue_alerts = None
    if settings.QUEUE_RANKING_ENABLED:          # alerts only; no level change and no second SLA escalation
        try:
            queue_alerts = raise_alerts(db, now=now)
        except Exception as e:
            db.rollback()
            logger.warning("queue alerts failed (%s)", type(e).__name__)

    silent = None
    if settings.SILENT_CITIZEN_ENABLED:         # T9; before the flush so a reminder leaves in this cycle
        try:
            silent = silent_citizens.run(db, now=now)
        except Exception as e:
            db.rollback()
            logger.warning("silent citizen check failed (%s)", type(e).__name__)

    escalated_levels = None
    if escalation.enabled():                    # T8; before the flush so owner notifications leave in this cycle
        try:
            escalated_levels = escalation.check_missed_deadlines(db, now=now)
        except Exception as e:
            db.rollback()
            logger.warning("escalation check failed (%s)", type(e).__name__)

    outbox_stats = flush_outbox(db, now=now)

    tracer.log_span(
        trace_id=trace_id,
        name="Autonomous_Scheduler_Cycle",
        input_data={"candidates_scanned": len(candidates)},
        output_data={"actions_triggered": executed_actions, "outbox": outbox_stats},
        is_identity_masked=True,
    )
    tracer.end_trace(trace_id, is_identity_masked=True, make_public=False)

    if executed_actions > 0 or outbox_stats["sent"] > 0:
        db.add(AuditLog(
            actor="AI_SCHEDULER",
            agent_name="Scheduler",
            model_name="periodic_worker",
            tool_action="run_periodic_cycle",
            affected_record="SYSTEM",
            policy_rule="RULE_PERIODIC_AUTONOMY_SCAN",
            summary=f"Scanned {len(candidates)} tickets: {executed_actions} actions triggered, {outbox_stats['sent']} notifications sent.",
        ))
        db.commit()

    result = {
        "scanned": len(candidates),
        "actions_triggered": executed_actions,
        "outbox": outbox_stats,
    }
    if queue_alerts is not None:
        result["queue_alerts"] = queue_alerts
    if silent is not None:
        result["silent_citizens"] = silent
    if escalated_levels is not None:
        result["escalation_levels"] = escalated_levels
    return result


async def scheduler_loop(stop_event: asyncio.Event):
    """Async background loop started in FastAPI lifespan when SCHEDULER_ENABLED & SCHEDULER_LEADER."""
    interval = max(5, settings.SCHEDULER_INTERVAL_SECONDS)
    logger.info(f"Autonomous scheduler waiting for leadership (interval={interval}s).")
    lock, leading = SchedulerLock(), False
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
        if stop_event.is_set():
            break
        if not lock.hold():
            leading = False
            continue
        if not leading:
            leading = True
            logger.info("This process now runs the scheduler.")
        db = SessionLocal()
        try:
            run_periodic_cycle(db)
        except Exception:
            logger.exception("Scheduler cycle failed")
        finally:
            db.close()
    lock.release()
