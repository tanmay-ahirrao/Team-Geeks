"""Celery runner for the background work, an alternative to `python -m app.worker`.

The `jobs` table stays the queue (priority, retries, review fallback). Celery beat
only triggers it, using Redis as the broker. Run exactly one beat:

    celery -A app.celery_app worker -B --loglevel=info
"""
from __future__ import annotations

import logging
import time

import redis
from celery import Celery

from app import worker
from app.core.config import settings

logger = logging.getLogger("app.celery")

BROKER_URL = settings.REDIS_URL or "redis://localhost:6379/0"
SWEEP_SECONDS = 15
DRAIN_SECONDS = 30  # then hand the slot back; the next tick carries on

celery = Celery("sarathi", broker=BROKER_URL)
celery.conf.update(
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    timezone="UTC",
)

_poll = max(1.0, float(settings.WORKER_POLL_SECONDS))
celery.conf.beat_schedule = {
    # "expires" stops ticks piling up while every worker is busy.
    name: {"task": f"sarathi.{name}", "schedule": every, "options": {"expires": every * 2}}
    for name, every in (("process_jobs", _poll), ("send_webhooks", _poll), ("field_sweep", SWEEP_SECONDS))
}


@celery.task(name="sarathi.process_jobs")
def process_jobs() -> int:
    """Work through pending jobs; returns how many were handled."""
    deadline = time.monotonic() + DRAIN_SECONDS
    done = 0
    while time.monotonic() < deadline and worker.run_once() is not None:
        done += 1
    return done


@celery.task(name="sarathi.send_webhooks")
def send_webhooks() -> None:
    worker.send_webhook()


@celery.task(name="sarathi.field_sweep")
def field_sweep() -> None:
    # One sweep at a time, even with several worker processes.
    lock = redis.Redis.from_url(BROKER_URL).lock("sarathi:field_sweep", timeout=300)
    if not lock.acquire(blocking=False):
        return
    try:
        worker.assign_field_work()
    finally:
        try:
            lock.release()
        except redis.exceptions.LockError:  # expired during a very long sweep
            logger.warning("field_sweep_lock_expired")
