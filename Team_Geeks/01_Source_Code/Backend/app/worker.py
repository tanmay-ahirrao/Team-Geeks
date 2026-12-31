"""Background complaint-processing worker (`python -m app.worker`).

Claims queued jobs from `jobs` ordered by `priority DESC, created_at ASC` using
`FOR UPDATE SKIP LOCKED` on PostgreSQL (with a clearly marked test-only atomic
UPDATE path on SQLite). Runs `app.services.grievance_processor.process_complaint`.
"""
from __future__ import annotations

import logging
import os
import random
import signal
import socket
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from sqlalchemy import and_, or_, text, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuditLog, Grievance, Job, StatusHistory
from app.db.session import SessionLocal
from app.services.grievance_processor import process_complaint
from app.services import approvals
from app.services import attention
from app.services import sla_timers
from app.services import appeals
from app.services.field_work import followups, sweep
from app.services.webhook import deliver_one

logger = logging.getLogger("app.worker")

_STOP_REQUESTED = False


def _handle_signal(signum, _frame) -> None:
    global _STOP_REQUESTED
    _STOP_REQUESTED = True
    logger.info("worker_shutdown_requested signal=%s", signum)


def default_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def _compute_backoff_seconds(attempts: int) -> float:
    base = float(settings.WORKER_BASE_BACKOFF_SECONDS)
    cap = float(settings.WORKER_MAX_BACKOFF_SECONDS)
    delay = min(cap, base * (2 ** max(0, attempts - 1)))
    jitter = random.uniform(0.0, min(1.0, base * 0.5))
    return round(delay + jitter, 3)


def _mark_grievance_for_review(db: Session, ticket: str, reason: str, summary: str) -> None:
    g = db.query(Grievance).filter(Grievance.reference_no == ticket).first()
    if g is None:
        return
    g.needs_review = True
    existing = [r for r in (g.review_reason or "").split(",") if r]
    if reason not in existing:
        existing.append(reason)
    g.review_reason = ",".join(existing)[:250]
    # Never downgrade SENSITIVE_HOLD; only move RECEIVED -> TRIAGED for officer visibility.
    if g.status == "RECEIVED":
        g.status = "TRIAGED"
    g.updated_at = _utcnow()
    db.add(StatusHistory(
        grievance_id=ticket,
        from_status=g.status,
        to_status=g.status,
        actor="AI_WORKER",
        note=summary[:500],
    ))
    db.add(AuditLog(
        actor="AI_WORKER",
        agent_name="WorkerQueue",
        tool_action="job_needs_review",
        affected_record=ticket,
        policy_rule="RULE_WORKER_FAILSAFE_REVIEW",
        summary=summary[:500],
    ))


def claim_next_job(db: Session, worker_id: str, now: Optional[datetime] = None) -> Optional[Job]:
    """Claim one eligible pending job in a single transaction.

    Priority order: highest `priority` first, then oldest `created_at`.
    Respects `run_after` so backoff delays don't starve other jobs (such as sensitive ones).
    """
    now_dt = _naive_utc(now or _utcnow())

    if _is_postgres(db):
        row = db.execute(
            text(
                """
                SELECT id FROM jobs
                WHERE status = 'pending'
                  AND (run_after IS NULL OR run_after <= :now_ts)
                ORDER BY priority DESC, created_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            ),
            {"now_ts": now_dt},
        ).fetchone()
        if not row:
            db.rollback()
            return None
        job_id = row[0]
        job = db.get(Job, job_id)
        if job is None:
            db.rollback()
            return None
        job.status = "processing"
        job.locked_at = now_dt
        job.locked_by = worker_id
        job.attempts = (job.attempts or 0) + 1
        job.updated_at = now_dt
        db.commit()
        db.refresh(job)
        return job

    # SQLITE TEST-ONLY PATH: SQLite has no FOR UPDATE SKIP LOCKED; loop on optimistic conditional UPDATE.
    candidates = (
        db.query(Job.id)
        .filter(
            Job.status == "pending",
            or_(Job.run_after.is_(None), Job.run_after <= now_dt),
        )
        .order_by(Job.priority.desc(), Job.created_at.asc())
        .limit(10)
        .all()
    )
    for (job_id,) in candidates:
        res = db.execute(
            update(Job)
            .where(and_(Job.id == job_id, Job.status == "pending"))
            .values(
                status="processing",
                locked_at=now_dt,
                locked_by=worker_id,
                attempts=Job.attempts + 1,
                updated_at=now_dt,
            )
        )
        db.commit()
        if res.rowcount == 1:
            job = db.get(Job, job_id)
            if job is not None:
                db.refresh(job)
            return job
    return None


def recover_stalled_jobs(
    db: Session,
    *,
    timeout_seconds: Optional[int] = None,
    max_attempts: Optional[int] = None,
    now: Optional[datetime] = None,
) -> int:
    """Recover jobs stuck in `processing` past `timeout_seconds`."""
    now_dt = _naive_utc(now or _utcnow())
    timeout = timeout_seconds if timeout_seconds is not None else int(settings.WORKER_LOCK_TIMEOUT_SECONDS)
    max_att = max_attempts if max_attempts is not None else int(settings.WORKER_MAX_ATTEMPTS)
    cutoff = now_dt - timedelta(seconds=timeout)

    stalled = (
        db.query(Job)
        .filter(Job.status == "processing", Job.locked_at.isnot(None), Job.locked_at < cutoff)
        .with_for_update(skip_locked=True)     # two workers must not recover the same job (ignored on SQLite)
        .all()
    )
    recovered = 0
    for job in stalled:
        if (job.attempts or 0) >= max_att:
            job.status = "review"
            job.locked_at = None
            job.locked_by = None
            job.last_error = "worker_lock_timeout_exhausted"
            job.updated_at = now_dt
            _mark_grievance_for_review(
                db,
                job.complaint_id,
                "WORKER_STALLED_TIMEOUT",
                f"Background processing timed out after {job.attempts} attempt(s); escalated to officer review.",
            )
        else:
            job.status = "pending"
            job.locked_at = None
            job.locked_by = None
            job.run_after = now_dt
            job.last_error = "worker_lock_timeout_recovered"
            job.updated_at = now_dt
        logger.info(
            "job_recovered job_id=%s ticket=%s state=%s attempt=%s duration_ms=0",
            job.id, job.complaint_id, job.status, job.attempts,
        )
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def process_one(
    db: Session,
    job: Job,
    *,
    worker_id: Optional[str] = None,
    max_attempts: Optional[int] = None,
    now: Optional[datetime] = None,
    processor_fn: Callable = process_complaint,
) -> str:
    """Execute one claimed job. Checks `locked_by` ownership before finalizing `done`."""
    started = time.monotonic()
    now_dt = _naive_utc(now or _utcnow())
    max_att = max_attempts if max_attempts is not None else int(settings.WORKER_MAX_ATTEMPTS)
    expected_wid = worker_id or job.locked_by

    fresh = db.get(Job, job.id)
    if fresh is None or fresh.status != "processing" or (expected_wid and fresh.locked_by != expected_wid):
        logger.warning(
            "job_lost_lock job_id=%s ticket=%s state=lost_lock attempt=%s duration_ms=0",
            job.id, job.complaint_id, job.attempts,
        )
        return "lost_lock"

    try:
        grievance = db.query(Grievance).filter(Grievance.reference_no == job.complaint_id).first()
        if grievance is None:
            raise RuntimeError("grievance_not_found")
        processor_fn(db, grievance)

        # Verify we still hold the lock before marking done (prevents stale worker overwriting a reclaimed job)
        conds = [Job.id == job.id, Job.status == "processing"]
        if expected_wid is not None:
            conds.append(Job.locked_by == expected_wid)
        res = db.execute(
            update(Job)
            .where(and_(*conds))
            .values(
                status="done",
                locked_at=None,
                locked_by=None,
                last_error=None,
                updated_at=_naive_utc(_utcnow()),
            )
        )
        if res.rowcount != 1:
            db.rollback()
            dur_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "job_lost_lock job_id=%s ticket=%s state=lost_lock attempt=%s duration_ms=%s",
                job.id, job.complaint_id, job.attempts, dur_ms,
            )
            return "lost_lock"
        db.commit()
        dur_ms = int((time.monotonic() - started) * 1000)
        logger.info(
            "job_finished job_id=%s ticket=%s state=done attempt=%s duration_ms=%s",
            job.id, job.complaint_id, job.attempts, dur_ms,
        )
        return "done"
    except Exception as exc:
        db.rollback()
        err_msg = f"{type(exc).__name__}: {str(exc)[:200]}"
        job_row = db.get(Job, job.id, with_for_update=True, populate_existing=True)
        if job_row is None:
            return "failed"
        # Another worker may have recovered and claimed it while we were working: leave their job alone.
        if job_row.status != "processing" or (expected_wid and job_row.locked_by != expected_wid):
            db.rollback()
            logger.warning("job_lost_lock job_id=%s ticket=%s state=lost_lock", job.id, job.complaint_id)
            return "lost_lock"
        if (job_row.attempts or 0) >= max_att:
            job_row.status = "review"
            job_row.locked_at = None
            job_row.locked_by = None
            job_row.last_error = err_msg
            job_row.updated_at = now_dt
            _mark_grievance_for_review(
                db,
                job_row.complaint_id,
                "WORKER_PROCESSING_FAILED",
                f"Background AI processing failed after {job_row.attempts} attempt(s): {err_msg}",
            )
            state = "review"
        else:
            backoff = _compute_backoff_seconds(job_row.attempts or 1)
            job_row.status = "pending"
            job_row.locked_at = None
            job_row.locked_by = None
            job_row.run_after = now_dt + timedelta(seconds=backoff)
            job_row.last_error = err_msg
            job_row.updated_at = now_dt
            state = "pending_retry"
        db.commit()
        dur_ms = int((time.monotonic() - started) * 1000)
        logger.warning(
            "job_failed job_id=%s ticket=%s state=%s attempt=%s duration_ms=%s",
            job_row.id, job_row.complaint_id, state, job_row.attempts, dur_ms,
        )
        return state


def run_once(
    session_factory: Callable[[], Session] = SessionLocal,
    *,
    worker_id: Optional[str] = None,
    processor_fn: Callable = process_complaint,
) -> Optional[str]:
    """Recover stalled jobs if any, claim one pending job, and process it."""
    wid = worker_id or default_worker_id()
    db = session_factory()
    try:
        recover_stalled_jobs(db)
        job = claim_next_job(db, wid)
        if job is None:
            return None
        return process_one(db, job, worker_id=wid, processor_fn=processor_fn)
    finally:
        db.close()


def send_webhook(session_factory: Callable[[], Session] = SessionLocal) -> Optional[str]:
    """One due webhook. A failure here must never stop complaint processing."""
    db = session_factory()
    try:
        return deliver_one(db)
    except Exception:
        logger.exception("webhook_delivery_error")
        return None
    finally:
        db.close()


def assign_field_work(session_factory: Callable[[], Session] = SessionLocal) -> None:
    db = session_factory()
    try:
        sweep(db)
        followups(db)
        approvals.remind(db)
        attention.sync(db)
        sla_timers.sweep(db)
        appeals.sweep(db)
    except Exception:
        logger.exception("field_sweep_error")
    finally:
        db.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)
    wid = default_worker_id()
    logger.info("worker_started worker_id=%s", wid)
    poll = max(0.1, float(settings.WORKER_POLL_SECONDS))
    next_sweep = 0.0
    while not _STOP_REQUESTED:
        if time.monotonic() >= next_sweep:
            assign_field_work()
            next_sweep = time.monotonic() + 15
        outcome = run_once(worker_id=wid)
        sent = send_webhook()
        if outcome is None and sent is None:
            time.sleep(poll)
    logger.info("worker_stopped worker_id=%s", wid)


if __name__ == "__main__":
    main()
