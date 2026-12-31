import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Grievance
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services.clustering import _same_place, clustering_engine


def _pair(prev_extra=None, locality="Ward 3"):
    now = datetime.now(timezone.utc)
    common = dict(citizen_id="cit_le", raw_text="Blocked drainage overflowing", category_id="C008",
                  normalized_text="blocked drainage overflowing sewage water", taluka=f"T{uuid.uuid4().hex[:8]}")
    prev = Grievance(reference_no=f"LE-{uuid.uuid4().hex[:8]}", locality=locality, status="RESOLVED",
                     updated_at=now - timedelta(days=2), **(common | (prev_extra or {})))
    curr = Grievance(reference_no=f"LE-{uuid.uuid4().hex[:8]}", locality="Ward 3", status="IN_PROGRESS", **common)
    return prev, curr


def test_recurrence_hint_never_names_a_sensitive_case():
    init_db()
    for extra in ({"category_id": "C017"}, {"policy_verdict": "SENSITIVE_HOLD"}):
        with SessionLocal() as db:
            prev, curr = _pair(extra)
            db.add_all([prev, curr])
            db.commit()
            assert clustering_engine.detect_recurrence(curr, db) is None
            db.delete(prev)
            db.delete(curr)
            db.commit()


def test_citizen_recurrence_claim_matches_marathi_ward():
    assert _same_place(*_pair(locality="वॉर्ड ३"))
    assert not _same_place(*_pair(locality="वॉर्ड ८"))


def test_body_over_the_limit_is_refused_without_content_length(monkeypatch):
    monkeypatch.setattr(settings, "MAX_BODY_BYTES", 1000)
    with TestClient(app) as c:
        r = c.post("/api/auth/login", content=iter([b'{"username":"', b"a" * 2000, b'"}']),
                   headers={"Content-Type": "application/json"})
        assert r.status_code == 413
