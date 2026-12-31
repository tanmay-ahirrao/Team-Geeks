"""Department webhook, sent by the worker to WEBHOOK_URL (.env). The CSV's mock ids and addresses are never called.

The payload holds identifiers only: no complaint text, location or citizen details.
A delivered row is never sent again. If the process dies between the send and the record, the row is sent again
with the same Idempotency-Key, so the receiver can drop the copy.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence
from urllib.parse import urlsplit

import requests
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Grievance, WebhookDelivery, WorkOrder

logger = logging.getLogger("app.webhook")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def is_placeholder_url(url: str) -> bool:
    """A made-up address from the demo data (MOCK-WEBHOOK-D001, *.invalid, *.example). Never called."""
    host = (urlsplit(url).hostname or "").rstrip(".")
    return "MOCK-WEBHOOK" in url.upper() or host.endswith((".invalid", ".example"))


def _claim(db: Session, now: datetime, only: Optional[Sequence[int]] = None) -> Optional[WebhookDelivery]:
    """Take one due row. The attempts check makes sure two workers cannot take the same one."""
    lease = now + timedelta(seconds=settings.WEBHOOK_TIMEOUT_SECONDS * 3 + 30)
    due = (db.query(WebhookDelivery.id, WebhookDelivery.attempts)
           .filter(WebhookDelivery.status.in_(("pending", "sending")), WebhookDelivery.next_attempt_at <= now,
                   *([] if only is None else [WebhookDelivery.work_order_id.in_(only)]))
           .order_by(WebhookDelivery.next_attempt_at, WebhookDelivery.id).limit(5).all())
    for row_id, attempts in due:
        won = db.execute(update(WebhookDelivery)
                         .where(WebhookDelivery.id == row_id, WebhookDelivery.attempts == attempts,
                                WebhookDelivery.status.in_(("pending", "sending")))
                         .values(status="sending", attempts=attempts + 1, next_attempt_at=lease))
        db.commit()
        if won.rowcount == 1:
            return db.get(WebhookDelivery, row_id)
    return None


def deliver_one(db: Session, now: Optional[datetime] = None,
                work_order_ids: Optional[Sequence[int]] = None) -> Optional[str]:
    """Send at most one due webhook. Returns the row's new status, or None when nothing is due.
    work_order_ids limits it to those orders."""
    now = now or _now()
    row = _claim(db, now, work_order_ids)
    if row is None:
        return None
    url = (settings.WEBHOOK_URL or "").strip()
    wo = db.get(WorkOrder, row.work_order_id)
    if not url or is_placeholder_url(url) or wo is None or row.key != f"wo-{wo.id}-{wo.grievance_id}":
        row.status, row.last_error = "skipped", ("no WEBHOOK_URL" if not url else
                                                 "placeholder URL" if is_placeholder_url(url) else "work order gone")
        db.commit()
        return row.status
    g = db.query(Grievance).filter(Grievance.reference_no == wo.grievance_id).first()
    body = {"event": "work_order.created", "work_order_id": wo.id, "reference_no": wo.grievance_id,
            "department_id": wo.department_id, "priority": g.priority if g else None}
    error, retry = None, True
    try:
        r = requests.post(url, json=body, headers={"Idempotency-Key": row.key},
                          timeout=settings.WEBHOOK_TIMEOUT_SECONDS, allow_redirects=False)
        if not 200 <= r.status_code < 300:
            error = f"HTTP {r.status_code}"
            retry = r.status_code >= 500 or r.status_code in (408, 425, 429)
    except requests.RequestException as exc:
        error = type(exc).__name__           # not the message: it can contain the URL and its token
    if error is None:
        row.status, row.delivered_at, row.last_error = "delivered", _now(), None
    elif retry and row.attempts < settings.WEBHOOK_MAX_ATTEMPTS:
        row.status, row.last_error = "pending", error
        row.next_attempt_at = now + timedelta(seconds=min(300, 2 ** row.attempts))
    else:
        row.status, row.last_error = "failed", error
    db.commit()
    logger.info("webhook key=%s status=%s attempt=%s error=%s", row.key, row.status, row.attempts, error)
    return row.status
