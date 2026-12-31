"""Phase 3 tests: suggestions-only e5+logreg duplicate scorer (default off, officer approval required)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.config import Settings, settings
from app.db.models import Grievance, IncidentMember
from app.db.session import SessionLocal, init_db
from app.services import e5_duplicates
from app.services.clustering import clustering_engine


def test_e5_dup_defaults_to_off():
    assert Settings.model_fields["E5_DUP_ENABLED"].default is False


def test_strip_places_removes_taluka_and_locality():
    s = e5_duplicates.strip_places("No water in Vazirabad, Nanded since 2 days", "Nanded", "Vazirabad")
    assert "Vazirabad" not in s and "Nanded" not in s
    assert "water" in s.lower()


def test_negation_mismatch_detected():
    assert e5_duplicates.negation_state("Water is coming regularly in CIDCO") == -1
    assert e5_duplicates.negation_state("No water coming in CIDCO") == 1


def test_e5_dup_suggestions_never_join_token_without_officer_approval(monkeypatch):
    init_db()
    monkeypatch.setattr(settings, "E5_DUP_ENABLED", True)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    loc = f"P3Loc_{uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        try:
            g1 = Grievance(
                reference_no=f"P3A-{uuid.uuid4().hex[:6]}", citizen_id="c1",
                raw_text="Deep pothole on main road", normalized_text="Deep pothole on main road",
                taluka="Nanded", locality=loc, category_id="C001", department_id="D001",
                incident_token="PWD-ORIG-1", status="RECEIVED", created_at=now,
            )
            g2 = Grievance(
                reference_no=f"P3B-{uuid.uuid4().hex[:6]}", citizen_id="c2",
                raw_text="रस्त्यावर मोठा खड्डा पडला आहे", normalized_text="potholes damaged road",
                taluka="Nanded", locality=loc, category_id="C001", department_id="D001",
                incident_token="PWD-ORIG-2", status="RECEIVED", created_at=now,
            )
            db.add_all([g1, g2])
            db.flush()
            inc = clustering_engine.check_and_cluster(g2, db)
            assert inc is not None
            # Nothing joins g1's token until an officer approves
            assert g2.incident_token == "PWD-ORIG-2"
            mem = db.query(IncidentMember).filter(IncidentMember.grievance_id == g2.reference_no).one()
            assert mem.status == "SUGGESTED"
        finally:
            db.rollback()
