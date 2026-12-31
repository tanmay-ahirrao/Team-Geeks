"""Small helpers shared by the runtime modules."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    """Naive UTC, the way every ag_* timestamp is stored (SQLite and PostgreSQL behave the same)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def iso_z(dt: Optional[datetime]) -> Optional[str]:
    n = to_naive_utc(dt)
    return n.replace(microsecond=0).isoformat() + "Z" if n else None


def _words(text: str):
    return [w for w in "".join(c.lower() if c.isalnum() else " " for c in (text or "")).split()]


def quotes_text(candidate: str, source_text: Optional[str], n: int = 6) -> bool:
    """True if `candidate` repeats any run of n consecutive words of `source_text` (used to keep complaint text out of
    model prompts for sensitive cases, run summaries and approval reasons)."""
    if not candidate or not source_text:
        return False
    cw, sw = _words(candidate), _words(source_text)
    if len(cw) < n or len(sw) < n:
        return False
    grams = {tuple(sw[i:i + n]) for i in range(len(sw) - n + 1)}
    return any(tuple(cw[i:i + n]) in grams for i in range(len(cw) - n + 1))
