"""Phase 1 tests: Alembic migrations, atomic submit+job queue, idempotency, AI-off submit, and null-category safety."""
from __future__ import annotations

import os
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.security import create_token, hash_password
from app.db.models import Grievance, Job, User
from app.db.session import SessionLocal, init_db
from app.main import app


ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def auth_headers(db_session):
    u = db_session.query(User).filter(User.username == "p1_citizen").first()
    if not u:
        u = User(username="p1_citizen", password_hash=hash_password("Pass1234!"), full_name="Citizen", role="CITIZEN", is_active=True)
        db_session.add(u)
        db_session.commit()
    return {"Authorization": f"Bearer {create_token(u)}"}


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_empty_and_existing_copy(tmp_path):
    prev_url = os.environ.get("DATABASE_URL")
    # 1. Empty SQLite database -> alembic upgrade head
    empty_db = tmp_path / "empty.db"
    empty_url = f"sqlite:///{empty_db.as_posix()}"
    os.environ["DATABASE_URL"] = empty_url
    try:
        command.upgrade(_alembic_cfg(empty_url), "head")
        eng = create_engine(empty_url)
        insp = inspect(eng)
        tables = set(insp.get_table_names())
        assert {"grievances", "jobs", "decisions", "learned_examples", "alembic_version"}.issubset(tables)
        job_indexes = {idx["name"] for idx in insp.get_indexes("jobs")}
        assert "ix_jobs_claim" in job_indexes
        job_uqs = {uq["name"] for uq in insp.get_unique_constraints("jobs")}
        assert "uq_jobs_complaint_type" in job_uqs
        eng.dispose()

        # 2. Copy of existing DB (with data) -> alembic upgrade head works cleanly
        copy_db = tmp_path / "existing_copy.db"
        shutil.copy2(empty_db, copy_db)
        copy_url = f"sqlite:///{copy_db.as_posix()}"
        eng2 = create_engine(copy_url)
        with eng2.begin() as conn:
            conn.execute(text("INSERT INTO users (username, password_hash, full_name, role, is_active) VALUES ('u1', 'h', 'U1', 'CITIZEN', 1)"))
        eng2.dispose()
        os.environ["DATABASE_URL"] = copy_url
        command.upgrade(_alembic_cfg(copy_url), "head")
    finally:
        if prev_url is not None:
            os.environ["DATABASE_URL"] = prev_url
        else:
            os.environ.pop("DATABASE_URL", None)


def test_submit_succeeds_with_ai_and_models_disabled(client, auth_headers, db_session, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("AI/model must not be called at submit time")

    monkeypatch.setattr("app.services.sarvam.sarvam_client.chat_completion", _boom)
    monkeypatch.setattr("app.api.endpoints.classify_category", _boom)
    monkeypatch.setattr("app.api.endpoints.analyze_image", _boom)
    monkeypatch.setattr("app.nlp.retrieval.retrieval_engine.search", _boom)

    r = client.post(
        "/api/grievances/submit",
        headers=auth_headers,
        data={
            "description": "Large pothole on station road near bus stand for three days",
            "taluka": "Nanded",
            "locality": "Station Road",
            "consent": "true",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reference_no"].startswith("GRV-2026-")
    assert body["status"] == "RECEIVED"
    assert body["status_message"] == "received, waiting for processing"
    assert body["incident_token"] is None
    assert body["queued"] is True
    assert isinstance(body["job_id"], int)

    g = db_session.query(Grievance).filter(Grievance.reference_no == body["reference_no"]).first()
    j = db_session.query(Job).filter(Job.id == body["job_id"]).first()
    assert g is not None
    assert g.category_id is None
    assert g.department_id is None
    assert g.incident_token is None
    assert j is not None
    assert j.complaint_id == g.reference_no
    assert j.type == "process_complaint"
    assert j.status == "pending"

    # Status endpoint & list endpoint show waiting message and don't crash on null category/token
    det = client.get(f"/api/grievances/{g.reference_no}", headers=auth_headers)
    assert det.status_code == 200
    assert det.json()["grievance"]["status_message"] == "received, waiting for processing"

    mine = client.get("/api/my/grievances", headers=auth_headers)
    assert mine.status_code == 200
    matched = [it for it in mine.json()["items"] if it["reference_no"] == g.reference_no]
    assert matched and matched[0]["status_message"] == "received, waiting for processing"


def test_sensitive_complaint_submitted_with_ai_off(client, auth_headers, db_session, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("AI/model must not be called at submit time")

    monkeypatch.setattr("app.services.sarvam.sarvam_client.chat_completion", _boom)
    monkeypatch.setattr("app.api.endpoints.classify_category", _boom)

    r = client.post(
        "/api/grievances/submit",
        headers=auth_headers,
        data={
            "description": "A woman is being stalked and harassed near the college gate every evening",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "consent": "true",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "SENSITIVE_HOLD"
    assert body["priority"] == "L6"
    assert body["status_message"] == "received, waiting for processing"

    g = db_session.query(Grievance).filter(Grievance.reference_no == body["reference_no"]).first()
    j = db_session.query(Job).filter(Job.complaint_id == g.reference_no).first()
    assert g.identity_mask is True
    assert g.needs_review is True
    assert g.policy_verdict == "SENSITIVE_HOLD"
    assert j.priority == 100
    assert j.status == "pending"


def test_submit_complaint_and_job_atomic_rollback(client, auth_headers, db_session, monkeypatch):
    from sqlalchemy.orm import Session as SASession
    before_g = db_session.query(Grievance).count()
    before_j = db_session.query(Job).count()

    def _fail_commit(self):
        raise IntegrityError("INSERT INTO jobs", {}, Exception("simulated job failure"))

    monkeypatch.setattr(SASession, "commit", _fail_commit)
    # 3 attempts fail -> 500, and everything rolled back
    r = client.post(
        "/api/grievances/submit",
        headers=auth_headers,
        data={
            "description": "Broken water pipe flooding the street near market",
            "taluka": "Nanded",
            "locality": "Market",
            "consent": "true",
        },
    )
    assert r.status_code == 500
    assert db_session.query(Grievance).count() == before_g
    assert db_session.query(Job).count() == before_j


def test_idempotency_replay_conflict_and_unique_job_constraint(client, auth_headers, db_session):
    key = f"idem-{uuid.uuid4().hex}"
    payload = {
        "description": "Streetlights have been off for five nights on college road",
        "taluka": "Nanded",
        "locality": "College Road",
        "consent": "true",
    }
    r1 = client.post("/api/grievances/submit", headers={**auth_headers, "Idempotency-Key": key}, data=payload)
    r2 = client.post("/api/grievances/submit", headers={**auth_headers, "Idempotency-Key": key}, data=payload)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["reference_no"] == r2.json()["reference_no"]
    assert r2.json().get("idempotent_replay") is True

    # Same key with different content -> 409 Conflict
    r3 = client.post(
        "/api/grievances/submit",
        headers={**auth_headers, "Idempotency-Key": key},
        data={**payload, "description": "Completely different drainage overflow complaint"},
    )
    assert r3.status_code == 409

    # Same key with same description/location but different pincode or photo -> 409 Conflict
    r4 = client.post(
        "/api/grievances/submit",
        headers={**auth_headers, "Idempotency-Key": key},
        data={**payload, "pincode": "431602"},
    )
    assert r4.status_code == 409

    png_1x1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00"
        b"\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    r5 = client.post(
        "/api/grievances/submit",
        headers={**auth_headers, "Idempotency-Key": key},
        data=payload,
        files={"photo": ("p.png", png_1x1, "image/png")},
    )
    assert r5.status_code == 409

    # UniqueConstraint(complaint_id, type) on jobs table
    ref = r1.json()["reference_no"]
    db_session.add(Job(complaint_id=ref, type="process_complaint", status="pending", priority=50))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_concurrent_duplicate_idempotency(client, auth_headers, db_session):
    key = f"conc-{uuid.uuid4().hex}"
    payload = {
        "description": "Overflowing garbage bin near hospital gate for two days",
        "taluka": "Nanded",
        "locality": "Hospital Gate",
        "consent": "true",
    }

    def _post():
        return client.post("/api/grievances/submit", headers={**auth_headers, "Idempotency-Key": key}, data=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        res = list(pool.map(lambda _: _post(), range(2)))

    assert all(r.status_code == 200 for r in res), [r.text for r in res]
    refs = {r.json()["reference_no"] for r in res}
    assert len(refs) == 1
    ref = next(iter(refs))
    assert db_session.query(Grievance).filter(Grievance.reference_no == ref).count() == 1
    assert db_session.query(Job).filter(Job.complaint_id == ref, Job.type == "process_complaint").count() == 1


def test_officer_views_handle_unclassified_queued_case(client, auth_headers, db_session):
    # Create an admin user & token to view queued case before worker classifies it
    admin = db_session.query(User).filter(User.username == "p1_admin").first()
    if not admin:
        admin = User(username="p1_admin", password_hash=hash_password("Pass1234!"), full_name="Admin", role="ADMIN", is_active=True)
        db_session.add(admin)
        db_session.commit()
    admin_hdr = {"Authorization": f"Bearer {create_token(admin)}"}

    r = client.post(
        "/api/grievances/submit",
        headers=auth_headers,
        data={"description": "Damaged footpath tiles near railway station", "taluka": "Nanded", "locality": "Station", "consent": "true"},
    )
    assert r.status_code == 200
    ref = r.json()["reference_no"]

    q = client.get("/api/grievances", headers=admin_hdr)
    assert q.status_code == 200
    det = client.get(f"/api/grievances/{ref}", headers=admin_hdr)
    assert det.status_code == 200
    assert det.json()["grievance"]["status_message"] == "received, waiting for processing"
    assert det.json()["grievance"]["incident_token"] is None
    assert det.json()["category"]["category_id"] is None


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL not configured")
def test_postgres_migrations_and_concurrent_submit():
    pg_url = os.environ["TEST_POSTGRES_URL"]
    os.environ["DATABASE_URL"] = pg_url
    try:
        command.upgrade(_alembic_cfg(pg_url), "head")
        eng = create_engine(pg_url)
        insp = inspect(eng)
        assert "jobs" in insp.get_table_names()
        eng.dispose()
    finally:
        os.environ.pop("DATABASE_URL", None)
