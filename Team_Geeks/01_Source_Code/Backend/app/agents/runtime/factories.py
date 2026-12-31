"""Factories used by the conformance suite (AGENTS_CONFORMANCE=real). Same names and signatures as fakes.py."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional

from app.agents.contracts import AgentDef, AgentEvent, Budget, CaseView
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.caseview import build_case_view
from app.agents.runtime.context import RuntimeContext
from app.agents.runtime.registry import RuntimeRegistry
from app.agents.runtime.tracer import RuntimeTracer
from app.agents.runtime.util import utcnow


def _factory():
    from app.db.session import SessionLocal
    return SessionLocal


def make_bus() -> DbEventBus:
    return DbEventBus(_factory())


def make_registry() -> RuntimeRegistry:
    return RuntimeRegistry()


def make_case(**overrides: Any) -> CaseView:
    """Inserts a real grievance (the L2 bridge needs a row) and returns the redacted CaseView the platform builds for it."""
    from app.db.models import Category, Grievance
    db = _factory()()
    try:
        sensitive = bool(overrides.get("sensitive", False))
        cat_id = overrides.get("category_id") or "C001"
        cat = db.query(Category).filter(Category.category_id == cat_id).first()
        ref = overrides.get("reference_no") or f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
        g = Grievance(reference_no=ref, citizen_id="citizen_test", raw_text=overrides.get("text") or "The street light near the temple has been broken for a week.",
                      language={"mr": "Marathi", "hi": "Hindi", "en": "English"}.get(overrides.get("language", "en"), "English"),
                      category_id=cat.category_id if cat else None, department_id=overrides.get("department_id") or (cat.responsible_department_id if cat else None),
                      status=overrides.get("status", "IN_PROGRESS"), priority=overrides.get("priority", "MEDIUM"),
                      due_date=datetime.now(timezone.utc).replace(tzinfo=None), assigned_to="R. Kulkarni",
                      policy_verdict="SENSITIVE_HOLD" if sensitive else "AUTO_HANDLE", identity_mask=sensitive)
        db.add(g)
        db.commit()
        return build_case_view(db, ref)          # type: ignore[return-value]
    finally:
        db.close()


def make_context(*, registry: Optional[RuntimeRegistry] = None, bus: Optional[DbEventBus] = None, model: Any = None,
                 case: Optional[CaseView] = None, event: Optional[AgentEvent] = None, agent: Optional[AgentDef] = None,
                 budget: Optional[Budget] = None, now: Optional[datetime] = None,
                 known_cases: Optional[Dict[str, CaseView]] = None, shared_tools: Iterable[str] = ()) -> RuntimeContext:
    from app.agents.loader import NoModel
    registry = registry or RuntimeRegistry()
    for name in shared_tools:                      # only meaningful for already registered read-only tools
        spec = registry.get(name)
        if spec is not None:
            registry._shared.add(name)
    db = _factory()()
    tracer = RuntimeTracer(case.reference_no if case else None, bool(case and case.sensitive), case.text if case else None)
    return RuntimeContext(registry=registry, bus=bus or make_bus(), model=model or NoModel(), case=case, event=event,
                          agent=agent, budget=budget, now=now or utcnow(), db=db, trace=tracer)
