"""
Phase 0 regression tests for confirmed bugs B1, B2, B3, B5, and B7.
These tests are expected to FAIL on the baseline and PASS once the respective phases are implemented.
"""
import uuid
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from app.main import app
from app.db.session import SessionLocal, init_db
from app.db.models import Category, Grievance, HistoryGrievance
from app.services.sla_predictor import sla_predictor
from app.nlp.retrieval import retrieval_engine
from app.services.clustering import clustering_engine

client = TestClient(app)


def _auth_headers():
    init_db()
    name = f"cit_{uuid.uuid4().hex[:8]}"
    resp = client.post("/api/auth/register", json={"username": name, "password": "Passw0rd!x", "full_name": "T"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_b1_sla_predictor_uses_real_historical_turnaround():
    """B1: History rows use title-case 'Resolved' and turnaround is resolution_date - submission_date, not sla_days."""
    init_db()
    db = SessionLocal()
    try:
        cat_id = "C099"
        if not db.query(Category).filter(Category.category_id == cat_id).first():
            db.add(Category(
                category_id=cat_id, category="Test", subcategory="Turnaround Test",
                responsible_department_id="D001", responsible_department="PWD",
                default_assignee="Test Officer", sla_days=5, sensitive=False,
                identity_hiding=False, default_priority="MEDIUM", auto_resolution_allowed=True
            ))
            db.commit()

        # Insert resolved history rows that took 20 days (much longer than sla_days=5)
        for i in range(5):
            gid = f"HIST-B1-{uuid.uuid4().hex[:6]}"
            db.add(HistoryGrievance(
                grievance_id=gid, complaint_text="Slow road repair test case",
                category_id=cat_id, category="Test", subcategory="Turnaround Test",
                department_id="D001", broad_location_taluka="Nanded",
                broad_location_locality="Vazirabad",
                submission_date="2026-01-01", resolution_date="2026-01-21",
                status="Resolved", priority="MEDIUM", sla_days=5,
                sensitive=False, identity_hiding=False
            ))
        db.commit()

        ref = f"GRV-B1-{uuid.uuid4().hex[:6].upper()}"
        g = Grievance(
            reference_no=ref, citizen_id="citizen1",
            raw_text="Slow road repair test case", normalized_text="slow road repair test case",
            language="English", category_id=cat_id, department_id="D001",
            taluka="Nanded", locality="Vazirabad", priority="MEDIUM",
            status="IN_PROGRESS",
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
            due_date=datetime.now(timezone.utc) + timedelta(days=4),
        )
        db.add(g)
        db.commit()

        alert = sla_predictor.evaluate_case_sla(g, db)
        assert alert is not None, "Expected pre-emptive SLA alert when historical turnaround is 20 days vs 2-day SLA"
    finally:
        db.close()


def test_b2_intake_confirm_uses_real_llm_confidence():
    """B2: /intake/confirm must pass draft's category_confidence to orchestrator instead of hardcoded 0.85."""
    headers = _auth_headers()
    base_draft = {
        "category_id": "C001",
        "category_name": "Potholes",
        "description": "Pothole on main road near Vazirabad Nanded",
        "normalized_english": "pothole on main road near vazirabad nanded",
        "taluka": "Nanded",
        "locality": "Vazirabad",
        "urgency": "MEDIUM",
        "language": "English",
        "is_ready_for_confirmation": True,
    }
    resp_low = client.post(
        "/api/intake/confirm",
        json={"draft": {**base_draft, "category_confidence": 0.10}},
        headers=headers,
    )
    resp_high = client.post(
        "/api/intake/confirm",
        json={"draft": {**base_draft, "category_confidence": 0.95}},
        headers=headers,
    )
    assert resp_low.status_code == 200, resp_low.text
    assert resp_high.status_code == 200, resp_high.text
    conf_low = resp_low.json()["decision"]["fused_confidence"]
    conf_high = resp_high.json()["decision"]["fused_confidence"]
    assert conf_low < conf_high, (
        f"Expected fused_confidence to vary with category_confidence (0.10 vs 0.95), got {conf_low} vs {conf_high}"
    )


def test_b3_retrieval_taluka_filter_boosts_matching_taluka():
    """B3: taluka_filter in retrieval_engine.search() must boost records from the requested taluka."""
    init_db()
    db = SessionLocal()
    try:
        # Ensure index is built, then check if a Kinwat record ranks #1 when taluka_filter='Kinwat'
        # Find a taluka that has a matching record for 'water supply' or insert two identical records
        id_nanded = f"HIST-B3-N-{uuid.uuid4().hex[:6]}"
        id_kinwat = f"HIST-B3-K-{uuid.uuid4().hex[:6]}"
        unique_phrase = f"uniqueborewellpumpfailure{uuid.uuid4().hex[:6]}"
        db.add(HistoryGrievance(
            grievance_id=id_nanded, complaint_text=f"{unique_phrase} in main chowk",
            category_id="C004", category="Water", subcategory="Water Supply",
            department_id="D002", broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            submission_date="2026-01-01", resolution_date="2026-01-03",
            status="Resolved", priority="MEDIUM", sla_days=5,
            sensitive=False, identity_hiding=False
        ))
        db.add(HistoryGrievance(
            grievance_id=id_kinwat, complaint_text=f"{unique_phrase} in main chowk",
            category_id="C004", category="Water", subcategory="Water Supply",
            department_id="D002", broad_location_taluka="Kinwat",
            broad_location_locality="Bus Stand",
            submission_date="2026-01-01", resolution_date="2026-01-03",
            status="Resolved", priority="MEDIUM", sla_days=5,
            sensitive=False, identity_hiding=False
        ))
        db.commit()
        retrieval_engine.build_index(db)

        res = retrieval_engine.search(unique_phrase, db, top_k=5, taluka_filter="Kinwat")
        assert res["neighbors"], "Expected neighbors"
        assert res["neighbors"][0]["taluka"] == "Kinwat", (
            f"Expected Kinwat record ranked first with taluka_filter='Kinwat', got {res['neighbors'][0]['taluka']}"
        )
    finally:
        db.close()


def test_b5_cross_lingual_and_fuzzy_locality_clustering():
    """B5: Marathi and English complaints about same pothole with locality casing difference should cluster."""
    init_db()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        g1 = Grievance(
            reference_no=f"GRV-B5A-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="citizen1",
            raw_text="रस्त्यावर मोठे खड्डे आहेत आणि अपघात होत आहेत",
            normalized_text="large potholes on main road causing accidents near vazirabad",
            language="Marathi", category_id="C001", department_id="D001",
            taluka="Nanded", locality="Vazirabad", status="IN_PROGRESS", created_at=now
        )
        g2 = Grievance(
            reference_no=f"GRV-B5B-{uuid.uuid4().hex[:6].upper()}",
            citizen_id="citizen2",
            raw_text="Huge potholes on the main road causing accidents near vazirabad",
            normalized_text="huge potholes on main road causing accidents near vazirabad",
            language="English", category_id="C001", department_id="D001",
            taluka="Nanded", locality="vazirabad", status="IN_PROGRESS", created_at=now
        )
        db.add_all([g1, g2])
        db.commit()

        incident = clustering_engine.check_and_cluster(g2, db)
        assert incident is not None, "Expected cross-lingual Marathi+English pothole complaints in same locality to cluster"
    finally:
        db.close()


def test_b7_scheduler_module_exists_and_runs_sla_scan():
    """B7: Autonomous scheduler must exist to run periodic SLA scans without manual admin trigger."""
    from app.services import scheduler  # noqa: F401
    assert hasattr(scheduler, "run_periodic_cycle")
