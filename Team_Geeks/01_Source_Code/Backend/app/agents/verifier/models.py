from sqlalchemy import Column, DateTime, Integer, String, func

from app.db.models import Base


class AgVerifyResult(Base):
    __tablename__ = "ag_verify_results"
    id = Column(Integer, primary_key=True)
    reference_no = Column(String(40), nullable=False, index=True)
    verdict = Column(String(20), nullable=False)
    reasons = Column(String(200), nullable=False, default="")
    explanation = Column(String(300), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
