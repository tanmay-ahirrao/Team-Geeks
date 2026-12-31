"""Helpers shared by the track adapters. Adapters are the only code here that calls existing services."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.agents.runtime.util import to_naive_utc
from app.db.models import Grievance
from app.services.clustering import is_sensitive_case


class Refused(Exception):
    """The adapter will not do this. The runtime turns it into the tool error 'tool_error'."""


def find(db: Session, reference_no: str) -> Optional[Grievance]:
    return db.query(Grievance).filter(Grievance.reference_no == reference_no).first()


def public_case(db: Session, reference_no: str) -> Optional[Grievance]:
    """The case, or None when it is missing or sensitive. Re-read at call time, never taken from a cached view."""
    g = find(db, reference_no)
    if g is None:
        return None
    db.refresh(g)
    return None if is_sensitive_case(g, db) else g


def require_public(db: Session, reference_no: str) -> Grievance:
    g = public_case(db, reference_no)
    if g is None:
        raise Refused("sensitive_or_missing")
    return g


def keep_updated_at(g: Grievance) -> None:
    """For internal flags: updated_at drives the confirmation-reminder clock, so an agent must not move it."""
    g.updated_at = g.updated_at
    flag_modified(g, "updated_at")


def naive(dt: datetime) -> Optional[datetime]:
    return to_naive_utc(dt)
