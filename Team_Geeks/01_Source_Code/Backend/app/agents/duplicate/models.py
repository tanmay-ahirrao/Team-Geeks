from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, UniqueConstraint

from app.db.models import Base


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgDuplicatePair(Base):
    """What the agent decided about two complaints. ref_a < ref_b, one row per pair."""
    __tablename__ = "ag_duplicate_pairs"
    __table_args__ = (UniqueConstraint("ref_a", "ref_b"),)
    id = Column(Integer, primary_key=True)
    ref_a = Column(String(50), nullable=False, index=True)
    ref_b = Column(String(50), nullable=False, index=True)
    verdict = Column(String(10), nullable=False)          # same | different | unsure
    judged_by = Column(String(8), nullable=False)         # model | place
    quote_a = Column(Text, nullable=False, default="")    # verified quotes only
    quote_b = Column(Text, nullable=False, default="")
    incident_id = Column(Integer, nullable=True, index=True)   # set only when the agent created the suggestion
    joiner_ref = Column(String(50), nullable=True)
    raise_pending = Column(Boolean, nullable=False, default=False)  # one step, applied when an officer confirms
    created_at = Column(DateTime, nullable=False, default=_now)
