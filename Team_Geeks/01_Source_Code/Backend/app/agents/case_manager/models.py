from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from app.db.models import Base


class AgCmState(Base):
    __tablename__ = "ag_cm_state"
    __table_args__ = (UniqueConstraint("reference_no", "action"),)
    id = Column(Integer, primary_key=True)
    reference_no = Column(String(40), nullable=False, index=True)
    action = Column(String(60), nullable=False)
    last_at = Column(DateTime, nullable=False)
