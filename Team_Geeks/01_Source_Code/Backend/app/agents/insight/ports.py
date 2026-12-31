"""Every call from Track F into v21 services, settings or the platform goes through this file.

NOT WIRED: none of that code was supplied, so each port raises NotWired (and the flag reads
False). Call configure(...) at integration. Nothing here is guessed and no SQL is generated.

Metric functions: fn(db, group_by | None, filters) -> [{"key": str, "value": number, "n": int}]
  group_by: taluka | category | status | locality | week | month
  filters:  any of taluka, category, status, period (last_7_days, last_30_days,
            last_90_days, all). The adapter must honour all of them or raise.
  Rates (sla_breach_rate, override_rate) are fractions from 0 to 1.
  Aggregates only: keys are labels, never names, references or complaint text.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, Optional


class NotWired(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: str
    role: str


def _missing(*_a: Any, **_k: Any) -> Any:
    raise NotWired()


def _off() -> bool:
    return False


@dataclass(frozen=True)
class InsightPorts:
    enabled: Callable[[], bool] = _off           # AGENTS_ENABLED and AGENT_INSIGHT_ENABLED
    current_user: Callable[[Any], User] = _missing   # raises PermissionError if signed out
    open_db: Callable[[], Any] = _missing
    make_context: Callable[[Any, Any, Any], Any] = _missing  # (db, None, agent_def)
    # names: complaint_count, avg_resolution_days, sla_breach_rate, rating_avg, override_rate
    metrics: Dict[str, Callable] = field(default_factory=dict)
    # (db) -> {"taluka": [...], "category": [...], "status": [...]}
    vocabulary: Callable[[Any], Dict[str, list]] = _missing
    admin_emails: Callable[[Any], list] = _missing
    # (db, address, subject, body): existing outbox; uses db and must not commit
    enqueue_email: Callable[[Any, str, str, str], None] = _missing


PORTS = InsightPorts()


def configure(**kwargs) -> None:
    global PORTS
    PORTS = replace(PORTS, **kwargs)


def reset() -> None:
    global PORTS
    PORTS = InsightPorts()


def metric(name: str) -> Callable:
    fn: Optional[Callable] = PORTS.metrics.get(name)
    if fn is None:
        raise NotWired()
    return fn
