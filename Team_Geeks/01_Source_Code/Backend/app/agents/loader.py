"""
app/agents/loader.py  --  Day-0 plugin loader (PRD section 3, M2 and section 6 step 2).

Discovers each track by convention, so nobody edits a central registry:
  app/agents/<track>/models.py   SQLAlchemy tables, imported before create_all (new tables only)
  app/agents/<track>/agent.py    exports AGENT: AgentDef
  app/agents/<track>/api.py      exports router, mounted at /api/agents/<track>/
A broken track module is logged and skipped, never fatal. With AGENTS_ENABLED=False nothing here starts a worker
or changes behaviour (R9); the extra tables are created empty and the extra routes are staff-only.

Dependency injection (M1): the runtime never imports the model layer. This loader is the only place that wires them:
app/agents/model/__init__.py may export make_model_client(); if it is missing or broken the platform gets a model
that is always unavailable and every agent runs in its no-model mode.
"""
from __future__ import annotations

import asyncio
import importlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable, List, Optional

from app.agents import wiring
from app.agents.contracts import AgentDef, ModelUnavailable
from app.core.config import settings

logger = logging.getLogger(__name__)
AGENTS_DIR = Path(__file__).resolve().parent
_SKIP = {"__pycache__"}


def discover_tracks() -> List[str]:
    return sorted(p.name for p in AGENTS_DIR.iterdir()
                  if p.is_dir() and p.name not in _SKIP and not p.name.startswith(".")
                  and any((p / f).exists() for f in ("models.py", "agent.py", "api.py", "__init__.py")))


def _import(track: str, module: str):
    try:
        return importlib.import_module(f"app.agents.{track}.{module}")
    except ModuleNotFoundError as e:
        if e.name == f"app.agents.{track}.{module}":
            return None                      # the track simply has no such file
        logger.exception("Agent track %s: %s failed to import; skipped", track, module)
    except Exception:
        logger.exception("Agent track %s: %s failed to import; skipped", track, module)
    return None


def import_models() -> List[str]:
    """Import every track's models.py so its tables exist before Base.metadata.create_all runs."""
    return [t for t in discover_tracks() if _import(t, "models") is not None]


def collect_agents() -> List[AgentDef]:
    agents: List[AgentDef] = []
    for t in discover_tracks():
        mod = _import(t, "agent")
        agent = getattr(mod, "AGENT", None) if mod else None
        if isinstance(agent, AgentDef):
            agents.append(agent)
        elif mod is not None:
            logger.warning("Agent track %s has agent.py but no AGENT: AgentDef; skipped", t)
    return agents


def mount_routers(app) -> List[str]:
    mounted = []
    for t in discover_tracks():
        mod = _import(t, "api")
        router = getattr(mod, "router", None) if mod else None
        if router is not None:
            app.include_router(router, prefix=f"/api/agents/{t}")
            mounted.append(t)
    return mounted


class NoModel:
    """The model used when no model layer is installed: always unavailable, so agents take their no-model path."""

    def complete_json(self, **_: Any):
        raise ModelUnavailable("no_model_layer")


_MODEL: Any = None


def get_model_client() -> Any:
    """One shared client for the whole process, so its circuit breaker and rate limiter keep their state between worker cycles."""
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    mod = _import("model", "client")
    factory: Optional[Callable[[], Any]] = getattr(mod, "make_model_client", None) if mod else None
    if factory is None:
        _MODEL = NoModel()
    else:
        try:
            _MODEL = factory()
        except Exception:
            logger.exception("Model layer failed to start; agents run without a model")
            _MODEL = NoModel()
    return _MODEL


def reset_model_client() -> None:
    global _MODEL
    _MODEL = None


def install(app) -> None:
    """One call from app/main.py: import tables, mount routers, and start the worker next to the scheduler."""
    import_models()
    wiring.wire()
    mount_routers(app)
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan_with_agents(a):
        async with original(a) as state:
            stop = asyncio.Event()
            task = None
            if settings.AGENTS_ENABLED and settings.SCHEDULER_LEADER:      # one worker: the scheduler's leader process
                try:
                    from app.agents.runtime.worker import worker_loop
                    task = asyncio.create_task(worker_loop(stop))
                except Exception:
                    logger.exception("Agent worker failed to start; the app continues without it")
            try:
                yield state
            finally:
                stop.set()
                if task:
                    task.cancel()
                    try:
                        await task
                    except (asyncio.CancelledError, Exception):
                        pass

    app.router.lifespan_context = lifespan_with_agents
