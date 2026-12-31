"""Demo stand-in for a department's system. Registered only when MOCK_WEBHOOK_ENABLED=true.

It changes nothing. It accepts only a key that matches a queued delivery, and logs identifiers.
"""
import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.db.models import WebhookDelivery
from app.db.session import get_db

router = APIRouter()
logger = logging.getLogger("app.mock_webhook")


@router.post("/mock/department-webhook")
def receive(body: Dict[str, Any], idempotency_key: str = Header(..., max_length=120), db: Session = Depends(get_db)):
    if not db.query(WebhookDelivery.id).filter(WebhookDelivery.key == idempotency_key).first():
        raise HTTPException(404, "Unknown delivery key")
    logger.warning("mock department webhook received key=%s work_order_id=%s", idempotency_key,
                   str(body.get("work_order_id"))[:20])
    return {"received": True}
