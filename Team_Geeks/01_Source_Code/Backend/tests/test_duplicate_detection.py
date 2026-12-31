"""Phase 3 tests: Duplicate detection (Feature C / B5)."""
import uuid
from datetime import datetime, timezone, timedelta

from app.db.session import SessionLocal, init_db
from app.db.models import Grievance, IncidentMember, WorkOrder, Notification
from app.services.clustering import clustering_engine


def test_different_problems_same_locality_do_not_cluster():
    init_db()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        g1 = Grievance(
            reference_no=f"GRV-DIFF1-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_a", raw_text="Huge pothole on road",
            normalized_text="huge pothole on main road", language="English",
            category_id="C001", department_id="D001",
            taluka="Nanded", locality="Vazirabad", status="IN_PROGRESS", created_at=now,
        )
        g2 = Grievance(
            reference_no=f"GRV-DIFF2-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_b", raw_text="No water supply in taps",
            normalized_text="no drinking water supply in taps", language="English",
            category_id="C004", department_id="D002",
            taluka="Nanded", locality="Vazirabad", status="IN_PROGRESS", created_at=now,
        )
        db.add_all([g1, g2])
        db.commit()

        assert clustering_engine.check_and_cluster(g2, db) is None
    finally:
        db.close()


def test_confirm_cluster_creates_one_work_order_and_per_member_notifications():
    init_db()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        loc = f"UniqueLoc_{uuid.uuid4().hex[:6]}"
        g1 = Grievance(
            reference_no=f"GRV-CFM1-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_c1", raw_text="Broken water pipeline leaking",
            normalized_text="broken water pipeline leaking on street", language="English",
            category_id="C003", department_id="D002",
            taluka="Nanded", locality=loc, status="IN_PROGRESS", created_at=now,
        )
        g2 = Grievance(
            reference_no=f"GRV-CFM2-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_c2", raw_text="Water pipe burst and leaking",
            normalized_text="water pipe burst and leaking on street", language="English",
            category_id="C003", department_id="D002",
            taluka="Nanded", locality=loc, status="IN_PROGRESS", created_at=now,
        )
        db.add_all([g1, g2])
        db.commit()

        inc = clustering_engine.check_and_cluster(g2, db)
        assert inc is not None

        mem2 = db.query(IncidentMember).filter(
            IncidentMember.incident_id == inc.id,
            IncidentMember.grievance_id == g2.reference_no,
        ).first()
        assert mem2 is not None
        assert clustering_engine.confirm_member(mem2.id, "officer_test", db)

        wos = db.query(WorkOrder).filter(WorkOrder.payload.contains(f"WO-INC-{inc.id}")).all()
        assert len(wos) == 1

        n1 = db.query(Notification).filter(Notification.grievance_id == g1.reference_no).all()
        n2 = db.query(Notification).filter(Notification.grievance_id == g2.reference_no).all()
        assert len(n1) >= 1 and len(n2) >= 1
    finally:
        db.close()


def test_rejected_pair_is_not_resuggested():
    init_db()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        loc = f"RejLoc_{uuid.uuid4().hex[:6]}"
        g1 = Grievance(
            reference_no=f"GRV-RJ1-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_r1", raw_text="Garbage pile near market",
            normalized_text="garbage pile near market road", language="English",
            category_id="C006", department_id="D003",
            taluka="Nanded", locality=loc, status="IN_PROGRESS", created_at=now,
        )
        g2 = Grievance(
            reference_no=f"GRV-RJ2-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_r2", raw_text="Garbage overflowing near market",
            normalized_text="garbage overflowing near market road", language="English",
            category_id="C006", department_id="D003",
            taluka="Nanded", locality=loc, status="IN_PROGRESS", created_at=now,
        )
        db.add_all([g1, g2])
        db.commit()

        inc = clustering_engine.check_and_cluster(g2, db)
        assert inc is not None
        mem2 = db.query(IncidentMember).filter(
            IncidentMember.incident_id == inc.id,
            IncidentMember.grievance_id == g2.reference_no,
        ).first()
        assert clustering_engine.reject_member(mem2.id, "officer_test", db)

        # Re-running clustering for g2 must NOT re-suggest g1
        inc_again = clustering_engine.check_and_cluster(g2, db)
        assert inc_again is None
    finally:
        db.close()


def test_recurrence_hint_detected_for_recently_resolved_issue():
    init_db()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        loc = f"RecLoc_{uuid.uuid4().hex[:6]}"
        prev = Grievance(
            reference_no=f"GRV-REC1-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_rec1", raw_text="Blocked drainage overflowing",
            normalized_text="blocked drainage overflowing sewage water", language="English",
            category_id="C008", department_id="D004",
            taluka="Nanded", locality=loc, status="RESOLVED",
            created_at=now - timedelta(days=5), updated_at=now - timedelta(days=2),
        )
        curr = Grievance(
            reference_no=f"GRV-REC2-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="cit_rec2", raw_text="Drainage blocked again overflowing",
            normalized_text="drainage blocked overflowing sewage water", language="English",
            category_id="C008", department_id="D004",
            taluka="Nanded", locality=loc, status="IN_PROGRESS",
            created_at=now, updated_at=now,
        )
        db.add_all([prev, curr])
        db.commit()

        hint = clustering_engine.detect_recurrence(curr, db)
        assert hint is not None
        assert hint["possible_recurrence"] is True
        assert hint["prior_reference_no"] == prev.reference_no
    finally:
        db.close()
