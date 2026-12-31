"""Phase 2 worker tests: claiming, concurrency, stalled recovery, retries/review, idempotency, safety, photo retake, embedding isolation, and queue health."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.security import create_token, hash_password
from app.db.models import Attachment, Grievance, IncidentMember, Job, Notification, StatusHistory, User, WorkOrder
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services.grievance_processor import process_complaint
from app.worker import claim_next_job, process_one, recover_stalled_jobs, run_once

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def _citizen_hdr(db):
    uname = f"wcit_{uuid.uuid4().hex[:8]}"
    u = User(username=uname, password_hash=hash_password("Pass1234!"), full_name="Citizen", role="CITIZEN", is_active=True)
    db.add(u)
    db.commit()
    return u, {"Authorization": f"Bearer {create_token(u)}"}


def _admin_hdr(db):
    u = db.query(User).filter(User.username == "w_admin").first()
    if not u:
        u = User(username="w_admin", password_hash=hash_password("Pass1234!"), full_name="Admin", role="ADMIN", is_active=True)
        db.add(u)
        db.commit()
    return {"Authorization": f"Bearer {create_token(u)}"}


def _submit(client, hdr, desc, **extra):
    r = client.post(
        "/api/grievances/submit",
        headers=hdr,
        data={"description": desc, "taluka": "Nanded", "locality": f"WLoc_{uuid.uuid4().hex[:6]}", "consent": "true", **extra},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_two_workers_many_jobs_never_double_processed(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    refs = [_submit(client, hdr, f"Pothole number {i} on station road causing traffic jam")["reference_no"] for i in range(10)]

    claimed_by_worker = []

    def _worker_loop(worker_name: str):
        processed = []
        while True:
            db = SessionLocal()
            try:
                job = claim_next_job(db, worker_name)
                if job is None:
                    break
                if job.complaint_id in refs:
                    processed.append(job.complaint_id)
                process_one(db, job)
            finally:
                db.close()
        return processed

    with ThreadPoolExecutor(max_workers=2) as pool:
        res = list(pool.map(_worker_loop, ["worker-A", "worker-B"]))

    all_done = res[0] + res[1]
    assert len(all_done) == len(refs)
    assert len(set(all_done)) == len(refs)
    with SessionLocal() as db:
        jobs = db.query(Job).filter(Job.complaint_id.in_(refs)).all()
        assert all(j.status == "done" and j.attempts == 1 for j in jobs)


def test_worker_killed_mid_job_recovered_by_another_worker(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    ref = _submit(client, hdr, "Broken water pipe near market square")["reference_no"]

    # Simulate Worker 1 claiming the job and dying 10 minutes ago
    with SessionLocal() as db:
        job = db.query(Job).filter(Job.complaint_id == ref).one()
        job.status = "processing"
        job.locked_by = "dead-worker-1"
        job.locked_at = (datetime.now(timezone.utc) - timedelta(minutes=10)).replace(tzinfo=None)
        job.attempts = 1
        db.commit()

        recovered = recover_stalled_jobs(db, timeout_seconds=300)
        assert recovered >= 1
        db.refresh(job)
        assert job.status == "pending"
        assert job.locked_by is None

    # Worker 2 claims and completes it
    with SessionLocal() as db:
        job = claim_next_job(db, "worker-2")
        while job is not None and job.complaint_id != ref:
            process_one(db, job)
            job = claim_next_job(db, "worker-2")
        assert job is not None and job.complaint_id == ref
        assert process_one(db, job) == "done"
        db.refresh(job)
        assert job.status == "done"


def test_ai_failing_retries_and_lands_in_review_in_officer_queue(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
        adm_hdr = _admin_hdr(db)
    ref = _submit(client, hdr, "Garbage collection missed for four days in Gandhi Nagar")["reference_no"]

    def _boom(*args, **kwargs):
        raise RuntimeError("AI gateway timeout")

    # Exhaust max_attempts=2
    for attempt in (1, 2):
        with SessionLocal() as db:
            job = db.query(Job).filter(Job.complaint_id == ref).one()
            job.status = "processing"
            job.attempts = attempt
            job.locked_by = "w-fail"
            db.commit()
            state = process_one(db, job, max_attempts=2, processor_fn=_boom)
            assert state == ("pending_retry" if attempt == 1 else "review")

    with SessionLocal() as db:
        job = db.query(Job).filter(Job.complaint_id == ref).one()
        g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
        assert job.status == "review"
        assert "RuntimeError" in (job.last_error or "")
        assert g.needs_review is True
        assert "WORKER_PROCESSING_FAILED" in (g.review_reason or "")

    # Visible in officer queue and detail with error reason
    q = client.get("/api/grievances?sort=newest&limit=200", headers=adm_hdr)
    assert q.status_code == 200
    assert any(it["reference_no"] == ref for it in q.json()["items"])
    det = client.get(f"/api/grievances/{ref}", headers=adm_hdr)
    assert det.status_code == 200
    assert "RuntimeError" in (det.json()["grievance"]["worker_review_error"] or "")


def test_priority_order_and_sensitive_not_starved_by_retries(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    low_ref = _submit(client, hdr, "Park bench paint peeling near garden")["reference_no"]
    sens_ref = _submit(client, hdr, "A woman is being stalked and harassed near college gate")["reference_no"]

    # Put a third job into future backoff retry so it must not starve sensitive job
    retry_ref = _submit(client, hdr, "Streetlight flickering in lane 3")["reference_no"]
    with SessionLocal() as db:
        rj = db.query(Job).filter(Job.complaint_id == retry_ref).one()
        rj.run_after = (datetime.now(timezone.utc) + timedelta(minutes=5)).replace(tzinfo=None)
        db.commit()

    claimed = []
    with SessionLocal() as db:
        while True:
            j = claim_next_job(db, "prio-worker")
            if j is None:
                break
            claimed.append((j.complaint_id, j.priority))
            process_one(db, j)

    refs_order = [r for r, _ in claimed if r in (low_ref, sens_ref)]
    assert refs_order.index(sens_ref) < refs_order.index(low_ref)
    assert retry_ref not in [r for r, _ in claimed]

    # Sensitive hold invariants preserved
    with SessionLocal() as db:
        sg = db.query(Grievance).filter(Grievance.reference_no == sens_ref).one()
        assert sg.status == "SENSITIVE_HOLD"
        assert sg.identity_mask is True
        assert sg.needs_review is True


def test_same_job_run_twice_is_idempotent(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    ref = _submit(client, hdr, "Water pipeline leak flooding main street")["reference_no"]

    with SessionLocal() as db:
        g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
        p1 = process_complaint(db, g)
        tok1 = p1["incident_token"]
        wo_count_1 = db.query(WorkOrder).filter(WorkOrder.grievance_id == ref).count()
        notif_count_1 = db.query(Notification).filter(Notification.grievance_id == ref).count()
        sh_count_1 = db.query(StatusHistory).filter(StatusHistory.grievance_id == ref, StatusHistory.actor == "AI_ACTION_AGENT").count()
        p2 = process_complaint(db, g)
        assert p2["incident_token"] == tok1
        assert db.query(WorkOrder).filter(WorkOrder.grievance_id == ref).count() == wo_count_1
        assert db.query(Notification).filter(Notification.grievance_id == ref).count() == notif_count_1
        assert db.query(StatusHistory).filter(StatusHistory.grievance_id == ref, StatusHistory.actor == "AI_ACTION_AGENT").count() == sh_count_1
        assert db.query(IncidentMember).filter(IncidentMember.grievance_id == ref).count() <= 1


def test_unusable_photo_triggers_citizen_retake_notice_and_keeps_moving(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)

    # Flat uniform image -> fails Laplacian blur check (hard=True)
    im = Image.fromarray(np.full((240, 320, 3), 120, dtype=np.uint8), mode="RGB")
    buf = io.BytesIO()
    im.save(buf, format="PNG")

    r = client.post(
        "/api/grievances/submit",
        headers=hdr,
        data={"description": "Broken culvert on main road", "taluka": "Nanded", "locality": "Market", "consent": "true"},
        files={"photo": ("blur.png", buf.getvalue(), "image/png")},
    )
    assert r.status_code == 200, r.text
    ref = r.json()["reference_no"]

    with SessionLocal() as db:
        job = db.query(Job).filter(Job.complaint_id == ref).one()
        job.status = "processing"
        job.attempts = 1
        db.commit()
        assert process_one(db, job) == "done"

        g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
        assert g.category_id is not None and g.department_id is not None
        retake_notif = db.query(Notification).filter(
            Notification.grievance_id == ref,
            Notification.channel == "IN_APP",
        ).first()
        assert retake_notif is not None and "clearer photo" in retake_notif.message

    det = client.get(f"/api/grievances/{ref}", headers=hdr)
    assert det.status_code == 200
    assert det.json()["grievance"]["photo_needs_retake"] is True
    assert det.json()["grievance"]["photo_retake_reason"]


def test_api_process_never_imports_heavy_embedding_models():
    code = (
        "import sys; "
        "import app.main; "
        "bad = [m for m in ('sentence_transformers', 'torch', 'transformers') if m in sys.modules]; "
        "assert not bad, f'API imported forbidden ML modules: {bad}'"
    )
    res = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True)
    assert res.returncode == 0, res.stderr + res.stdout


def test_queue_health_metrics_in_ready_and_admin(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
        adm_hdr = _admin_hdr(db)
        # Jobs that earlier tests left queued age past the 120 s limit in a long run and make /ready answer 503
        db.query(Job).filter(Job.status == "pending").delete()
        db.commit()
    _submit(client, hdr, "Drainage manhole cover broken near school")

    r_ready = client.get("/api/ready")
    assert r_ready.status_code == 200
    body = r_ready.json()
    assert body["status"] == "ready"
    assert body["queue_length"] >= 1
    assert body["oldest_pending_age_seconds"] is not None

    r_adm = client.get("/api/admin/queue-health", headers=adm_hdr)
    assert r_adm.status_code == 200
    assert r_adm.json()["queue_length"] >= 1


def test_stalled_job_at_max_attempts_moves_to_review(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    ref = _submit(client, hdr, "Collapsed drain cover near bus depot")["reference_no"]

    with SessionLocal() as db:
        job = db.query(Job).filter(Job.complaint_id == ref).one()
        job.status = "processing"
        job.locked_by = "crashing-worker"
        job.locked_at = (datetime.now(timezone.utc) - timedelta(minutes=10)).replace(tzinfo=None)
        job.attempts = 5
        db.commit()

        recovered = recover_stalled_jobs(db, timeout_seconds=300, max_attempts=5)
        assert recovered >= 1
        db.refresh(job)
        g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
        assert job.status == "review"
        assert job.last_error == "worker_lock_timeout_exhausted"
        assert g.needs_review is True
        assert "WORKER_STALLED_TIMEOUT" in (g.review_reason or "")


def test_reclaimed_job_old_worker_cannot_mark_done(client):
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    ref = _submit(client, hdr, "Water supply erratic in Shivaji Nagar")["reference_no"]

    with SessionLocal() as db1, SessionLocal() as db2:
        job1 = claim_next_job(db1, "slow-worker-1")
        while job1 is not None and job1.complaint_id != ref:
            process_one(db1, job1, worker_id="slow-worker-1")
            job1 = claim_next_job(db1, "slow-worker-1")
        assert job1 is not None and job1.complaint_id == ref

        # Simulate timeout -> Worker 2 reclaims the job
        j_row = db2.get(Job, job1.id)
        j_row.locked_at = (datetime.now(timezone.utc) - timedelta(minutes=10)).replace(tzinfo=None)
        db2.commit()
        recover_stalled_jobs(db2, timeout_seconds=300)
        job2 = db2.get(Job, job1.id)
        job2.status = "processing"
        job2.locked_by = "fast-worker-2"
        job2.locked_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db2.commit()

        # Stale worker 1 tries to finish -> must detect lost lock and NOT mark done
        assert process_one(db1, job1, worker_id="slow-worker-1", processor_fn=lambda _db, _g: None) == "lost_lock"
        db2.refresh(job2)
        assert job2.status == "processing"
        assert job2.locked_by == "fast-worker-2"

        # Worker 2 finishes cleanly
        assert process_one(db2, job2, worker_id="fast-worker-2") == "done"
        db2.refresh(job2)
        assert job2.status == "done"


def test_alembic_e097870440d7_upgrade_with_legacy_duplicates(tmp_path):
    from sqlalchemy import inspect as sa_inspect, text
    db_file = tmp_path / "legacy_dups.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    prev_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = db_url
    try:
        # Upgrade only to initial schema (before unique constraints)
        command.upgrade(cfg, "c4a093b74b94")
        eng = create_engine(db_url)
        with eng.begin() as conn:
            # plain SQL with only early-schema columns: today's Grievance model has columns added by later migrations
            conn.execute(text(
                "INSERT INTO grievances (reference_no, citizen_id, raw_text, language, taluka, locality, status, priority, urgency_level, needs_review, citizen_flagged_recurring, "
                "recurrence_verified, location_needs_review, asset_verified) "
                "VALUES ('GRV-DUP-1', 'c1', 'enc', 'English', 'Nanded', 'Loc', 'RECEIVED', 'L3', 'L3', 0, 0, 0, 0, 0)"
            ))
        with eng.begin() as conn:
            # Insert duplicate work_orders for same (grievance_id, department_id)
            conn.execute(text(
                "INSERT INTO work_orders (grievance_id, department_id, assignee, mock_webhook_id, payload, status) "
                "VALUES ('GRV-DUP-1', 'D001', 'A', 'W1', '{}', 'DISPATCHED'), ('GRV-DUP-1', 'D001', 'B', 'W1', '{}', 'DISPATCHED')"
            ))
            # Insert duplicate incident_members for same (incident_id, grievance_id)
            conn.execute(text(
                "INSERT INTO incidents (id, root_grievance_id, category_id, taluka, locality, report_count, status) "
                "VALUES (1, 'GRV-DUP-1', 'C001', 'Nanded', 'Loc', 1, 'SUGGESTED')"
            ))
            conn.execute(text(
                "INSERT INTO incident_members (incident_id, grievance_id, similarity, status, raise_on_confirm, ai_says_different) "
                "VALUES (1, 'GRV-DUP-1', 1.0, 'SUGGESTED', 0, 0), (1, 'GRV-DUP-1', 0.9, 'SUGGESTED', 0, 0)"
            ))
        eng.dispose()

        # Upgrade to head must deduplicate and create unique constraints cleanly
        command.upgrade(cfg, "head")
        eng2 = create_engine(db_url)
        insp = sa_inspect(eng2)
        assert "uq_work_order_grievance_dept" in {uq["name"] for uq in insp.get_unique_constraints("work_orders")}
        assert "uq_incident_member_pair" in {uq["name"] for uq in insp.get_unique_constraints("incident_members")}
        with eng2.begin() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM work_orders WHERE grievance_id='GRV-DUP-1'")).scalar() == 1
            assert conn.execute(text("SELECT COUNT(*) FROM incident_members WHERE grievance_id='GRV-DUP-1'")).scalar() == 1
        eng2.dispose()
    finally:
        if prev_url is not None:
            os.environ["DATABASE_URL"] = prev_url
        else:
            os.environ.pop("DATABASE_URL", None)


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL not configured")
def test_postgres_worker_skip_locked_and_recovery():
    pg_url = os.environ["TEST_POSTGRES_URL"]
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", pg_url)
    os.environ["DATABASE_URL"] = pg_url
    try:
        command.upgrade(cfg, "head")
        eng = create_engine(pg_url)
        PGSession = sessionmaker(bind=eng, autocommit=False, autoflush=False)
        refs = []
        with PGSession() as db:
            for _ in range(10):
                ref = f"GRV-PG-{uuid.uuid4().hex[:8].upper()}"
                refs.append(ref)
                db.add(Grievance(
                    reference_no=ref, citizen_id="citizen_pg", raw_text="Broken road near station",
                    taluka="Nanded", locality="Station", status="RECEIVED", priority="L3", urgency_level="L3",
                ))
                db.flush()
                db.add(Job(complaint_id=ref, type="process_complaint", status="pending", priority=50))
            db.commit()

        # Run 2 real OS worker processes claiming via FOR UPDATE SKIP LOCKED
        worker_script = (
            "import json, sys; "
            "from app.db.session import SessionLocal; "
            "from app.worker import claim_next_job, process_one; "
            "wid = sys.argv[1]; "
            "claimed = []; "
            "db = SessionLocal()\n"
            "try:\n"
            "  while True:\n"
            "    j = claim_next_job(db, wid)\n"
            "    if j is None: break\n"
            "    claimed.append(j.complaint_id)\n"
            "    process_one(db, j, worker_id=wid, processor_fn=lambda _d, _g: None)\n"
            "finally: db.close()\n"
            "print(json.dumps(claimed))"
        )
        env = {**os.environ, "DATABASE_URL": pg_url}
        p1 = subprocess.Popen([sys.executable, "-c", worker_script, "pg-proc-1"], cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p2 = subprocess.Popen([sys.executable, "-c", worker_script, "pg-proc-2"], cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out1, err1 = p1.communicate(timeout=60)
        out2, err2 = p2.communicate(timeout=60)
        assert p1.returncode == 0 and p2.returncode == 0, err1 + err2
        c1 = json.loads(out1.strip().splitlines()[-1])
        c2 = json.loads(out2.strip().splitlines()[-1])
        all_claimed = [r for r in (c1 + c2) if r in refs]
        assert len(all_claimed) == len(refs)
        assert len(set(all_claimed)) == len(refs)

        # Regression: claiming works when Postgres session TimeZone is explicitly Asia/Kolkata (IST, UTC+5:30)
        ist_ref = f"GRV-IST-{uuid.uuid4().hex[:8].upper()}"
        with PGSession() as db:
            db.execute(text("SET TIME ZONE 'Asia/Kolkata'"))
            db.add(Grievance(
                reference_no=ist_ref, citizen_id="citizen_pg", raw_text="Streetlight off in IST timezone",
                taluka="Nanded", locality="Station", status="RECEIVED", priority="L3", urgency_level="L3",
            ))
            db.flush()
            j_ist = Job(complaint_id=ist_ref, type="process_complaint", status="pending", priority=50)
            db.add(j_ist)
            db.commit()
            assert j_ist.run_after.tzinfo is None
        with PGSession() as db:
            db.execute(text("SET TIME ZONE 'Asia/Kolkata'"))
            claimed_ist = claim_next_job(db, "ist-worker")
            assert claimed_ist is not None and claimed_ist.complaint_id == ist_ref
            process_one(db, claimed_ist, worker_id="ist-worker", processor_fn=lambda _d, _g: None)
        eng.dispose()
    finally:
        os.environ.pop("DATABASE_URL", None)


def test_timestamps_and_sla_deadlines_are_naive_utc(client):
    """Regression: TIMESTAMP WITHOUT TIME ZONE columns must store naive UTC (no tzinfo) so IST/Postgres never shifts them."""
    with SessionLocal() as db:
        _, hdr = _citizen_hdr(db)
    ref = _submit(client, hdr, "Pothole on main road causing traffic jam")["reference_no"]
    with SessionLocal() as db:
        job = db.query(Job).filter(Job.complaint_id == ref).one()
        assert job.run_after.tzinfo is None
        assert job.created_at.tzinfo is None
        claimed = claim_next_job(db, "tz-worker")
        while claimed is not None and claimed.complaint_id != ref:
            process_one(db, claimed, worker_id="tz-worker")
            claimed = claim_next_job(db, "tz-worker")
        assert claimed is not None
        process_one(db, claimed, worker_id="tz-worker")
        g = db.query(Grievance).filter(Grievance.reference_no == ref).one()
        assert g.created_at.tzinfo is None
        assert g.due_date is not None and g.due_date.tzinfo is None
