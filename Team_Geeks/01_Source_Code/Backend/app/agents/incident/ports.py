"""Every call from Track D into existing v21 services goes through this file.

NOT WIRED: the v21 code was not supplied, so each port raises NotWired. At
integration, replace the defaults with configure(...). Nothing here is guessed.
Ports that write MUST use the `db` session passed in and MUST NOT commit, so a
send and its dedupe record succeed or fail together.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable, List, Optional


class NotWired(Exception):
    pass


@dataclass(frozen=True)
class Member:
    reference_no: str
    status: str
    category_id: Optional[str]
    taluka: Optional[str]
    locality: Optional[str]
    language: str               # "mr" | "hi" | "en"
    created_at: str             # ISO-8601, UTC
    sensitive: bool
    citizen_key: str            # opaque id; never goes into a prompt, span or log
    text: Optional[str] = None  # None when sensitive


def _missing(*_a: Any, **_k: Any) -> Any:
    raise NotWired()


@dataclass(frozen=True)
class IncidentPorts:
    # (db, incident_id) -> List[Member]
    get_group: Callable[[Any, str], List[Member]] = _missing
    # (db, reference_no) -> incident_id or None
    incident_for_reference: Callable[[Any, str], Optional[str]] = _missing
    # (db, incident_id) -> other incident ids that clustering thinks may be the same
    merge_candidates: Callable[[Any, str], List[str]] = _missing
    # (db, incident_id, other_id): existing clustering merge
    merge_incidents: Callable[[Any, str, str], None] = _missing
    # (db, reference_no, language, text): existing notification outbox
    enqueue_update: Callable[[Any, str, str, str], None] = _missing


PORTS = IncidentPorts()


def configure(**kwargs: Callable) -> None:
    global PORTS
    PORTS = replace(PORTS, **kwargs)


def reset() -> None:
    global PORTS
    PORTS = IncidentPorts()
