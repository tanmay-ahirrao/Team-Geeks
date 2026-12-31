"""Sign-in, database session and agent context for the two on-demand agents (copilot, insight)."""
from __future__ import annotations

from contextlib import contextmanager

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.agents import loader
from app.agents.contracts import Budget
from app.agents.runtime import worker
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.context import RuntimeContext
from app.agents.runtime.tracer import RuntimeTracer
from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import SessionLocal


@contextmanager
def open_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def staff_user(request):
    """The v21 sign-in check (revoked sessions, disabled accounts). PermissionError when not signed in."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    creds = HTTPAuthorizationCredentials(scheme=scheme, credentials=token) if scheme.lower() == "bearer" and token else None
    with open_db() as db:
        try:
            user = get_current_user(request, creds, db)
        except HTTPException:
            raise PermissionError("not_signed_in")
        db.expunge(user)
    return user


def make_context(db, case, agent):
    model = loader.get_model_client()
    label = worker.model_label(model)
    # These two agents charge the model budget themselves and the runtime charges it again, so each call costs two.
    budget = Budget(max_steps=settings.AGENTS_MAX_STEPS, max_model_calls=2 * settings.AGENTS_MAX_MODEL_CALLS)
    tracer = RuntimeTracer(case.reference_no if case else None, bool(case and case.sensitive),
                           case.text if case else None)
    return RuntimeContext(registry=worker.build_registry([agent]), bus=DbEventBus(SessionLocal),
                          model=loader.NoModel() if label == "none" else model, case=case, event=None, agent=agent,
                          budget=budget, now=None, db=db, trace=tracer, model_label=label)
