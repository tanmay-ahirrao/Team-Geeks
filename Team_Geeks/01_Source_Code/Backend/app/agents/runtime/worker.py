"""
The worker: detectors -> claim events -> run every enabled subscribing agent -> record runs -> approved L2 poller.

* One event can have several consumers (Appendix B). `ag_runs` is the per-agent ledger: on a retry an agent that already
  finished that event (done / skipped / escalated) is NOT run again, so a failing neighbour never repeats someone's actions.
* One agent can never stop the worker: handler exceptions become an 'error' run and a retry (dead-letter after
  AGENTS_MAX_ATTEMPTS). A budget miss or an unavailable model is an outcome, not a crash (R8).
* The deadline is cooperative (checked at every tool and model call): a thread cannot be killed safely, and an agent that
  is "timed out" but keeps acting would be worse than a slow one.
* Runs inside the scheduler leader process (see loader.install). run_once() is synchronous and fully injectable for tests.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents import loader
from app.agents.contracts import AgentDef, AgentEvent, AgentOutcome
from app.agents.runtime import detectors, poller
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.caseview import build_case_view
from app.agents.runtime.context import RuntimeContext
from app.agents.runtime.models import AgRun
from app.agents.runtime.registry import RuntimeRegistry
from app.agents.runtime.tracer import RuntimeTracer
from app.agents.runtime.util import utcnow
from app.core.config import settings

logger = logging.getLogger(__name__)
TERMINAL = ("done", "skipped", "escalated")
STATE: Dict[str, Any] = {"last_run_at": None, "last_stats": None, "last_detect_at": None}


def agent_enabled(agent: AgentDef) -> bool:
    """Master switch AND the agent's own flag. An agent that declares no flag never runs (M5: no flag, no behaviour)."""
    return bool(settings.AGENTS_ENABLED and agent.flag and getattr(settings, agent.flag, False))


def build_registry(agents: List[AgentDef]) -> RuntimeRegistry:
    reg = RuntimeRegistry()
    for a in agents:
        for spec in a.tools:
            try:
                reg.register(spec)
            except ValueError as e:
                logger.warning("tool %s of agent %s not registered: %s", spec.name, a.name, e)
    return reg


def model_label(model: Any) -> str:
    if settings.AGENTS_MODE == "fixed" or isinstance(model, loader.NoModel):
        return "none"
    return "live" if getattr(model, "is_configured", True) else "none"


def _no_model() -> Any:
    return loader.NoModel()


def _run_agent(agent: AgentDef, event: AgentEvent, registry: RuntimeRegistry, bus: Any, model: Any,
               session_factory: Callable[[], Session], now: Optional[datetime], tracer_sink) -> str:
    """Runs one agent on one event and records the run. Returns the outcome string (never raises)."""
    db = session_factory()
    started = utcnow()
    t0 = time.perf_counter()
    label = model_label(model)
    effective_model = _no_model() if label == "none" else model
    ctx = None
    tracer = None
    outcome, summary, retry_in = "error", "handler_error", 60
    try:
        case = build_case_view(db, event.reference_no)
        tracer = RuntimeTracer(event.reference_no, bool(case and case.sensitive), case.text if case else None, tracer_sink)
        ctx = RuntimeContext(registry=registry, bus=bus, model=effective_model, case=case, event=event, agent=agent,
                             budget=None, now=now, db=db, trace=tracer, model_label=label)
        res = agent.handler(ctx, event)
        if isinstance(res, AgentOutcome) and res.status in ("done", "retry", "skipped", "escalated"):
            outcome, summary, retry_in = res.status, (res.summary or "")[:200], int(res.retry_in_s or 60)
            if outcome == "retry" and ctx.model_failed and not res.retry_in_s:
                retry_in = 60
        else:
            outcome, summary = "error", "bad_outcome"
    except Exception as e:                                          # an agent can never stop the worker
        logger.warning("agent %s failed on event %s (%s)", agent.name, event.id, type(e).__name__)
        outcome, summary = "error", f"handler_error:{type(e).__name__}"[:200]
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        try:
            db.rollback()
        except Exception:
            pass
        if tracer:
            tracer.end()
        mode = "fixed" if label == "none" else ("fallback" if (ctx and ctx.model_failed) else "live")
        try:
            rec = AgRun(agent=agent.name, version=agent.version, event_id=event.id, event_type=event.type,
                        reference_no=event.reference_no, mode=mode, outcome=outcome,
                        steps=ctx.budget.steps if ctx else 0, model_calls=ctx.budget.model_calls if ctx else 0,
                        duration_ms=int((time.perf_counter() - t0) * 1000), started_at=started,
                        actions_json=json.dumps(ctx.actions if ctx else [], ensure_ascii=False, default=str),
                        summary=summary, trace_id=getattr(tracer, "trace_id", None))
            db.add(rec)
            db.commit()
        except Exception as e:
            logger.warning("run record failed (%s)", type(e).__name__)
        db.close()
    _RETRY[(event.id, agent.name)] = retry_in
    return outcome


_RETRY: Dict[Any, int] = {}


def _finished(db: Session, event_id: int, agent: str) -> bool:
    return db.query(AgRun.id).filter(AgRun.event_id == event_id, AgRun.agent == agent, AgRun.outcome.in_(TERMINAL)).first() is not None


def run_once(*, now: Optional[datetime] = None, session_factory: Optional[Callable[[], Session]] = None,
             agents: Optional[List[AgentDef]] = None, model: Any = None, bus: Optional[DbEventBus] = None,
             enabled_fn: Callable[[AgentDef], bool] = agent_enabled, detect: bool = True,
             tracer_sink=None, registry: Optional[RuntimeRegistry] = None) -> Dict[str, Any]:
    if session_factory is None:
        from app.db.session import SessionLocal as session_factory     # type: ignore[no-redef]
    stats: Dict[str, Any] = {"events": 0, "runs": 0, "detected": {}, "approved": {}}
    agents = agents if agents is not None else loader.collect_agents()
    enabled = [a for a in agents if enabled_fn(a)]
    bus = bus or DbEventBus(session_factory)
    if not enabled and not settings.AGENTS_ENABLED:
        return stats
    registry = registry or build_registry(agents)
    model = model if model is not None else loader.get_model_client()
    types = sorted({t for a in enabled for t in a.subscribes})

    if detect and types:
        db = session_factory()
        try:
            stats["detected"] = detectors.run_detectors(db, bus, types, now)
        except Exception as e:
            logger.warning("detectors failed (%s)", type(e).__name__)
        finally:
            db.close()

    for event in (bus.claim(types, limit=10, now=now) if types else []):
        stats["events"] += 1
        subscribers = [a for a in enabled if event.type in a.subscribes]
        failed, retry_in = False, 0
        for agent in subscribers:
            chk = session_factory()
            try:
                if _finished(chk, event.id, agent.name):
                    continue
            finally:
                chk.close()
            out = _run_agent(agent, event, registry, bus, model, session_factory, now, tracer_sink)
            stats["runs"] += 1
            if out in ("retry", "error"):
                failed = True
                retry_in = max(retry_in, _RETRY.pop((event.id, agent.name), 60))
        if failed:
            bus.fail(event.id, "agent_retry", retry_in_s=retry_in or 60)
        else:
            bus.complete(event.id)

    try:
        stats["approved"] = poller.run_pending(session_factory, registry, {a.name: a for a in agents}, enabled_fn, bus,
                                               _no_model() if model_label(model) == "none" else model, tracer_sink=tracer_sink)
    except Exception as e:
        logger.warning("approval poller failed (%s)", type(e).__name__)
    STATE.update(last_run_at=utcnow().isoformat() + "Z", last_stats={k: v for k, v in stats.items()})
    return stats


async def worker_loop(stop_event: asyncio.Event) -> None:
    poll = max(1, settings.AGENTS_WORKER_POLL_SECONDS)
    last_detect = 0.0
    logger.info("Agent worker started (poll=%ss, mode=%s).", poll, settings.AGENTS_MODE)
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll)
        except asyncio.TimeoutError:
            pass
        if stop_event.is_set():
            break
        due = time.monotonic() - last_detect >= settings.AGENTS_DETECT_INTERVAL_SECONDS
        try:
            await asyncio.to_thread(run_once, detect=due)           # model calls block: keep them off the event loop
            if due:
                last_detect = time.monotonic()
                STATE["last_detect_at"] = utcnow().isoformat() + "Z"
        except Exception as e:
            logger.warning("worker cycle failed (%s)", type(e).__name__)
