"""Two workers must never hold the same job: the failure path and stalled-job recovery respect ownership."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.db.models import Grievance, Job, Notification
from app.db.session import SessionLocal, engine, init_db
from app.services.notifications import flush_outbox
from app.worker import process_one, recover_stalled_jobs


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def job_id():
    """A job that worker A has claimed. Removed afterwards."""
    init_db()
    ref = f"GRV-OWN-{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.add(Grievance(reference_no=ref, citizen_id="c", raw_text="road", status="RECEIVED",
                         priority="L3", urgency_level="L3"))
        db.flush()
        job = Job(complaint_id=ref, type="process_complaint", status="processing", priority=1,
                  attempts=1, locked_by="worker-A", locked_at=_now())
        db.add(job)
        db.commit()
        jid = job.id
    yield jid
    with SessionLocal() as db:
        db.query(Job).filter(Job.complaint_id == ref).delete()
        db.query(Grievance).filter(Grievance.reference_no == ref).delete()
        db.commit()


def test_stale_worker_failure_does_not_release_another_workers_job(job_id):
    def reclaimed_then_fails(db, grievance):
        with SessionLocal() as other:
            other.get(Job, job_id).locked_by = "worker-B"
            other.commit()
        raise RuntimeError("boom")

    with SessionLocal() as db:
        assert process_one(db, db.get(Job, job_id), worker_id="worker-A",
                           processor_fn=reclaimed_then_fails) == "lost_lock"
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        assert (job.status, job.locked_by) == ("processing", "worker-B")


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="row locks need Postgres")
def test_recovery_skips_a_job_another_worker_is_recovering(job_id):
    with SessionLocal() as db:
        db.get(Job, job_id).locked_at = _now() - timedelta(hours=1)
        db.commit()
    with SessionLocal() as first, SessionLocal() as second:
        first.execute(text("SELECT id FROM jobs WHERE id = :i FOR UPDATE"), {"i": job_id})
        second.execute(text("SET LOCAL lock_timeout = '2s'"))
        assert recover_stalled_jobs(second) == 0


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="row locks need Postgres")
def test_outbox_skips_a_notification_another_process_is_sending(job_id):
    sent = []

    class Spy:
        def send(self, recipient, subject, body):
            sent.append(recipient)
            return True

    with SessionLocal() as db:
        ref = db.get(Job, job_id).complaint_id
        db.add(Notification(grievance_id=ref, recipient="own-test@example.invalid", channel="EMAIL",
                            message="m", status="PENDING"))
        db.commit()
    try:
        with SessionLocal() as first, SessionLocal() as second:
            first.query(Notification).filter(Notification.grievance_id == ref).with_for_update().all()
            second.execute(text("SET LOCAL lock_timeout = '2s'"))
            flush_outbox(second, provider=Spy())
            assert "own-test@example.invalid" not in sent
    finally:
        with SessionLocal() as db:
            db.query(Notification).filter(Notification.grievance_id == ref).delete()
            db.commit()
