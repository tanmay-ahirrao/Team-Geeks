"""DB-backed EventBus (table ag_events). Atomic claim, retry with back-off, dead-letter after AGENTS_MAX_ATTEMPTS."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Sequence

from sqlalchemy import and_, func, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.contracts import AgentEvent
from app.agents.runtime.models import AgEvent
from app.agents.runtime.util import iso_z, to_naive_utc, utcnow
from app.core.config import settings

logger = logging.getLogger(__name__)
MAX_PAYLOAD_CHARS = 4000
MAX_KEY_CHARS = 160
LEASE_SECONDS = 300          # a claimed event nobody completed within this long is handed out again (worker crashed)
MAX_BACKOFF_SECONDS = 3600


def _default_factory() -> Callable[[], Session]:
    from app.db.session import SessionLocal
    return SessionLocal


class DbEventBus:
    def __init__(self, session_factory: Optional[Callable[[], Session]] = None, max_attempts: Optional[int] = None,
                 lease_seconds: int = LEASE_SECONDS):
        self._factory = session_factory or _default_factory()
        self.max_attempts = max_attempts if max_attempts is not None else settings.AGENTS_MAX_ATTEMPTS
        self.lease_seconds = lease_seconds

    # -- EventBus protocol ---------------------------------------------------------------------------------
    def publish(self, type: str, reference_no: Optional[str], payload: Dict[str, Any], dedupe_key: str,
                available_at: Optional[datetime] = None) -> Optional[int]:
        body = json.dumps(payload or {}, ensure_ascii=False, default=str)
        if len(body) > MAX_PAYLOAD_CHARS:
            raise ValueError("payload_too_large")
        if not dedupe_key or len(dedupe_key) > MAX_KEY_CHARS:
            raise ValueError("bad_dedupe_key")
        db = self._factory()
        try:
            ev = AgEvent(type=type, reference_no=reference_no, payload_json=body, dedupe_key=dedupe_key,
                         available_at=to_naive_utc(available_at) or utcnow(), status="PENDING")
            db.add(ev)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                return None            # the same dedupe_key was accepted before: replays are ignored
            return ev.id
        finally:
            db.close()

    def claim(self, types: Sequence[str], limit: int = 10, now: Optional[datetime] = None) -> List[AgentEvent]:
        if not types:
            return []
        now_n = to_naive_utc(now) or utcnow()
        lease_cut = now_n - timedelta(seconds=self.lease_seconds)
        db = self._factory()
        out: List[AgentEvent] = []
        try:
            rows = (db.query(AgEvent)
                    .filter(AgEvent.type.in_(list(types)))
                    .filter(or_(and_(AgEvent.status == "PENDING", AgEvent.available_at <= now_n),
                                and_(AgEvent.status == "CLAIMED", AgEvent.claimed_at < lease_cut)))
                    .order_by(AgEvent.id).limit(max(1, limit) * 2).all())
            # Snapshot first: a commit expires ORM rows, and re-reading a row another worker just claimed would make
            # the compare-and-set below succeed twice. The UPDATE must compare against what we SAW.
            snap = [(r.id, r.type, r.reference_no, r.payload_json, r.dedupe_key, r.created_at, r.status, r.claimed_at, r.attempts)
                    for r in rows]
            for (rid, rtype, rref, rpayload, rkey, rcreated, seen_status, seen_claim, attempts) in snap:
                if len(out) >= limit:
                    break
                if attempts >= self.max_attempts:          # crashed too often: do not hand it out again
                    db.execute(update(AgEvent).where(AgEvent.id == rid, AgEvent.status == seen_status)
                               .values(status="DEAD", error="lease_expired"))
                    db.commit()
                    continue
                cond = [AgEvent.id == rid, AgEvent.status == seen_status]
                if seen_status == "CLAIMED":
                    cond.append(AgEvent.claimed_at == seen_claim)
                res = db.execute(update(AgEvent).where(*cond)
                                 .values(status="CLAIMED", claimed_at=now_n, attempts=AgEvent.attempts + 1))
                db.commit()
                if res.rowcount != 1:
                    continue                                # another worker got it first
                out.append(AgentEvent(id=rid, type=rtype, reference_no=rref, payload=json.loads(rpayload or "{}"),
                                      created_at=iso_z(rcreated) or "", dedupe_key=rkey))
            return out
        finally:
            db.close()

    def complete(self, event_id: int) -> None:
        self._update(event_id, status="DONE", error=None)

    def fail(self, event_id: int, error: str, retry_in_s: int = 60) -> None:
        db = self._factory()
        try:
            r = db.get(AgEvent, event_id)
            if r is None:
                return
            r.error = (error or "failed")[:120]
            if r.attempts >= self.max_attempts:
                r.status = "DEAD"
            else:
                r.status = "PENDING"
                delay = min(MAX_BACKOFF_SECONDS, max(1, int(retry_in_s)) * (2 ** max(0, r.attempts - 1)))
                r.available_at = utcnow() + timedelta(seconds=delay)
            db.commit()
        finally:
            db.close()

    # -- extras used by the worker and the API ---------------------------------------------------------------
    def _update(self, event_id: int, **values: Any) -> None:
        db = self._factory()
        try:
            db.execute(update(AgEvent).where(AgEvent.id == event_id).values(**values))
            db.commit()
        finally:
            db.close()

    def get(self, event_id: int) -> Optional[Dict[str, Any]]:
        db = self._factory()
        try:
            r = db.get(AgEvent, event_id)
            return None if r is None else {"id": r.id, "type": r.type, "status": r.status, "attempts": r.attempts,
                                           "error": r.error, "reference_no": r.reference_no}
        finally:
            db.close()

    def stats(self) -> Dict[str, Any]:
        db = self._factory()
        try:
            by_status = dict(db.query(AgEvent.status, func.count(AgEvent.id)).group_by(AgEvent.status).all())
            by_type = [{"type": t, "status": s, "count": c}
                       for t, s, c in db.query(AgEvent.type, AgEvent.status, func.count(AgEvent.id))
                       .group_by(AgEvent.type, AgEvent.status).all()]
            return {"by_status": {k: int(v) for k, v in by_status.items()}, "by_type": by_type,
                    "dead_letter": int(by_status.get("DEAD", 0))}
        finally:
            db.close()
