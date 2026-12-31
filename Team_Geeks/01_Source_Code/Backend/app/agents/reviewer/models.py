from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from app.db.models import Base


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgReview(Base):
    """One row per (case, input, kind of check), so each input is reviewed once. No complaint text."""
    __tablename__ = "ag_reviews"
    __table_args__ = (UniqueConstraint("reference_no", "input_id", "kind"),)
    id = Column(Integer, primary_key=True)
    reference_no = Column(String(50), nullable=False, index=True)
    input_id = Column(String(60), nullable=False)
    kind = Column(String(8), nullable=False)          # safety | scores
    codes = Column(String(80), nullable=False, default="")
    decision = Column(String(12), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now)
