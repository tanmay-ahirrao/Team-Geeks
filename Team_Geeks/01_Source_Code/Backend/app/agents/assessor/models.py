from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint

from app.db.models import Base


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgAssessment(Base):
    """One row per assessed input: the first complaint, or one set of citizen answers."""
    __tablename__ = "ag_assessments"
    __table_args__ = (UniqueConstraint("reference_no", "input_id"),)
    id = Column(Integer, primary_key=True)
    reference_no = Column(String(50), nullable=False, index=True)
    input_id = Column(String(40), nullable=False)
    factors_json = Column(Text, nullable=False)       # {factor: {points, quote}}; only verified quotes
    created_at = Column(DateTime, nullable=False, default=_now)


class AgQuestion(Base):
    """One round of follow-up questions per case."""
    __tablename__ = "ag_questions"
    id = Column(Integer, primary_key=True)
    reference_no = Column(String(50), nullable=False, unique=True, index=True)
    factors_json = Column(Text, nullable=False)       # ["danger", ...]
    answers_json = Column(Text, nullable=True)        # {factor: answer}; None until answered
    created_at = Column(DateTime, nullable=False, default=_now)
