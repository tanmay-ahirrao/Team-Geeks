"""Every call from Track E into v21 services, settings or the platform goes through this file.

NOT WIRED: none of that code was supplied, so each port raises NotWired (and both flags read
False). At integration call configure(...). Nothing here is guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable, Optional


class NotWired(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: str
    role: str                      # "officer" | "admin" (the adapter normalises v21 role names)
    department_id: Optional[str]


@dataclass(frozen=True)
class TimelineEntry:               # deliberately has no free text
    id: str
    at: str                        # ISO-8601, UTC
    kind: str


def _missing(*_a: Any, **_k: Any) -> Any:
    raise NotWired()


def _off() -> bool:
    return False


@dataclass(frozen=True)
class CopilotPorts:
    # () -> bool: AGENTS_ENABLED and AGENT_COPILOT_ENABLED from config.py
    enabled: Callable[[], bool] = _off
    # (request) -> User; raises PermissionError when not signed in
    current_user: Callable[[Any], User] = _missing
    # () -> context manager yielding a SQLAlchemy session
    open_db: Callable[[], Any] = _missing
    # (db, user, reference_no) -> CaseView, or None if unknown OR outside the user's
    # department. Must apply the same scoping as the existing case endpoint.
    load_case: Callable[[Any, User, str], Any] = _missing
    # (db, reference_no) -> list[TimelineEntry], oldest first
    timeline: Callable[[Any, str], list] = _missing
    # (db, case, agent_def) -> AgentContext (Track A platform)
    make_context: Callable[[Any, Any, Any], Any] = _missing


PORTS = CopilotPorts()


def configure(**kwargs: Callable) -> None:
    global PORTS
    PORTS = replace(PORTS, **kwargs)


def reset() -> None:
    global PORTS
    PORTS = CopilotPorts()
