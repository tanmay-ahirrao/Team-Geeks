"""Every call from Track G into existing v21 services goes through this file.

NOT WIRED: the v21 code was not supplied, so each port raises NotWired.
Ports that write MUST use the `db` session passed in and MUST NOT commit.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable


class NotWired(Exception):
    pass


def _missing(*_a: Any, **_k: Any) -> Any:
    raise NotWired()


@dataclass(frozen=True)
class SentinelPorts:
    # (db, reference_no) -> {"verdict": str, "category_id", "priority", "confidence", "rule_ids"}
    get_triage: Callable = _missing
    # (db, reference_no, expected, new) -> bool. MUST be compare-and-set.
    set_verdict_if: Callable = _missing
    # (db, reference_no, reason_code)
    add_officer_flag: Callable = _missing
    # (db, reference_no, note)
    add_timeline_note: Callable = _missing
    # (db, reference_no)
    mark_work_order_for_review: Callable = _missing
    # (text) -> bool: does the existing safety screen flag it? Used by the red team only.
    evaluate_safety: Callable = _missing


PORTS = SentinelPorts()


def configure(**kwargs: Callable) -> None:
    global PORTS
    PORTS = replace(PORTS, **kwargs)


def reset() -> None:
    global PORTS
    PORTS = SentinelPorts()
