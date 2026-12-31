"""Track A tables. New tables only (no migrations): created by Base.metadata.create_all once this module is imported."""
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Index, Integer, String, Text

from app.db.models import Base


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgEvent(Base):
    __tablename__ = "ag_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    type = Column(String(60), nullable=False, index=True)
    reference_no = Column(String(50), nullable=True, index=True)
    payload_json = Column(Text, nullable=False, default="{}")
    dedupe_key = Column(String(160), nullable=False, unique=True)
    status = Column(String(12), nullable=False, default="PENDING", index=True)   # PENDING | CLAIMED | DONE | DEAD
    available_at = Column(DateTime, nullable=False, default=_now)
    attempts = Column(Integer, nullable=False, default=0)
    error = Column(String(120), nullable=True)                                   # a short code, never provider or complaint text
    claimed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_now)

    __table_args__ = (Index("ix_ag_events_claim", "status", "type", "available_at"),)


class AgRun(Base):
    __tablename__ = "ag_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent = Column(String(60), nullable=False, index=True)
    version = Column(String(20), nullable=False)
    event_id = Column(Integer, nullable=True, index=True)
    event_type = Column(String(60), nullable=True)
    reference_no = Column(String(50), nullable=True, index=True)
    mode = Column(String(10), nullable=False, default="fixed")      # live | fixed | fallback
    outcome = Column(String(12), nullable=False)                    # done | retry | skipped | escalated | error
    steps = Column(Integer, nullable=False, default=0)
    model_calls = Column(Integer, nullable=False, default=0)
    duration_ms = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime, nullable=False, default=_now, index=True)
    actions_json = Column(Text, nullable=False, default="[]")
    summary = Column(String(200), nullable=True)                    # one line, no complaint text
    trace_id = Column(String(64), nullable=True)

    __table_args__ = (Index("ix_ag_runs_event_agent", "event_id", "agent"),)


class AgPending(Base):
    """An L2 call waiting for a human. Only for action_type 'agent:<tool>': reroute / SLA extension are executed by the existing code."""
    __tablename__ = "ag_pending"

    id = Column(Integer, primary_key=True, autoincrement=True)
    approval_id = Column(Integer, nullable=False, unique=True, index=True)
    tool_name = Column(String(60), nullable=False)
    agent = Column(String(60), nullable=False)
    agent_version = Column(String(20), nullable=False)
    reference_no = Column(String(50), nullable=True, index=True)
    args_json = Column(Text, nullable=False, default="{}")
    status = Column(String(12), nullable=False, default="WAITING", index=True)   # WAITING | EXECUTING | EXECUTED | REJECTED | FAILED
    error = Column(String(60), nullable=True)
    trace_id = Column(String(64), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_now)
    executed_at = Column(DateTime, nullable=True)
