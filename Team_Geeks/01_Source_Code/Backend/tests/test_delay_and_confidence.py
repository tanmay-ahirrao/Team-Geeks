"""Phase 1 tests: Delay prediction (Feature D / B1) and real LLM confidence (B2)."""
import uuid
from datetime import datetime, timezone, timedelta

from app.db.session import SessionLocal, init_db
from app.db.models import Grievance
from app.services.sla_predictor import sla_predictor
from app.services.intake_agent import IntakeAgent


class _MalformedConfSarvam:
    chat_model = "mock-malformed"
    def chat_completion(self, messages, temperature=0.2, max_tokens=500):
        return (
            '{"category_id": "C001", "category_confidence": "not-a-number", '
            '"description": "Broken road near station", "normalized_english": "broken road near station", '
            '"taluka": "Nanded", "locality": "Station Road", "urgency": "MEDIUM", '
            '"missing_details": [], "followup_question": null, "language": "English", '
            '"is_ready_for_confirmation": true}'
        )


def test_delay_prediction_returns_factors_and_real_stats():
    init_db()
    db = SessionLocal()
    try:
        g = Grievance(
            reference_no=f"GRV-D1-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="citizen1",
            raw_text="Potholes on main road",
            normalized_text="potholes on main road",
            language="English",
            category_id="C001",
            department_id="D001",
            taluka="Nanded",
            locality="Vazirabad",
            priority="HIGH",
            status="IN_PROGRESS",
            created_at=datetime.now(timezone.utc) - timedelta(days=2),
        )
        db.add(g)
        db.commit()

        pred = sla_predictor.predict_case_delay(g, db)
        assert pred["predicted_total_days"] > 0
        assert 0.0 < pred["breach_probability"] < 1.0
        assert 0.0 < pred["confidence"] <= 1.0
        assert len(pred["factors"]) >= 1
        assert any("turnaround" in f.lower() or "sla" in f.lower() for f in pred["factors"])
    finally:
        db.close()


def test_bottlenecks_report_real_historical_turnaround():
    init_db()
    db = SessionLocal()
    try:
        bottlenecks = sla_predictor.get_department_bottlenecks(db)
        assert len(bottlenecks) > 0
        with_hist = [b for b in bottlenecks if b["avg_turnaround_days"] is not None]
        assert len(with_hist) > 0
        for b in with_hist:
            assert b["historical_breach_rate"] is not None
            assert 0.0 <= b["historical_breach_rate"] <= 1.0
    finally:
        db.close()


def test_intake_agent_clamps_malformed_confidence_conservatively():
    init_db()
    db = SessionLocal()
    try:
        agent = IntakeAgent(sarvam=_MalformedConfSarvam())
        res = agent.process_turn([], "Broken road near station Nanded", db)
        assert res["draft"]["category_confidence"] <= 0.6
    finally:
        db.close()
