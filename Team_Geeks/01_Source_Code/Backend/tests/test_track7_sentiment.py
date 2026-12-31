"""Track 7: sentiment is computed locally, shown to staff, and never changes urgency or safety."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Grievance
from app.db.session import SessionLocal
from app.main import app
from app.services import sentiment
from app.services.intake_agent import intake_agent
from scripts.backfill_sentiment import backfill

ANGRY = "The road is broken and nobody listens, I am fed up"
THANKS = "Thank you, the street light was repaired very quickly"
PLAIN = "There is a pothole near the market"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _submit(db, text, defer=False, **extra):
    draft = {"description": text, "locality": "Shivaji Nagar", "taluka": "Nanded", **extra}
    g = intake_agent.confirm_and_submit(draft, "cit-sentiment", db, model_check=None, defer_classification=defer)
    db.commit()
    return g


def _admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@12345", "portal": "admin"})
    assert r.status_code == 200, r.text
    body = r.json()
    return {"Authorization": f"Bearer {body.get('access_token') or body.get('token')}"}


@pytest.mark.parametrize("text,want", [
    (ANGRY, "NEGATIVE"), (THANKS, "POSITIVE"), (PLAIN, "NEUTRAL"),
    ("पानी नहीं आ रहा, बहुत परेशान हैं", "NEGATIVE"), ("सड़क ठीक करने के लिए धन्यवाद", "POSITIVE"),
    ("आम्ही खूप वैतागलो आहोत", "NEGATIVE"), ("खूप छान काम", "POSITIVE"),
    ("hum bahut pareshan hai", "NEGATIVE"), ("kaam ho gaya, shukriya", "POSITIVE"),
    ("I am not happy with this", "NEGATIVE"), ("मैं खुश नहीं हूं", "NEGATIVE"), ("मी समाधानी नाही", "NEGATIVE"),
    ("Please repair the road. Thank you", "NEUTRAL"), ("What is the certificate fee?", "NEUTRAL"), ("", "NEUTRAL"),
])
def test_detect(text, want):
    assert sentiment.detect(text) == want


@pytest.mark.parametrize("defer", [False, True])
def test_stored_on_both_submit_paths(client, defer):
    with SessionLocal() as db:
        assert _submit(db, ANGRY, defer).sentiment == "NEGATIVE"


def test_citizens_own_words_count_when_the_summary_drops_the_tone(client):
    with SessionLocal() as db:
        assert _submit(db, PLAIN, original=ANGRY).sentiment == "NEGATIVE"


def test_does_not_change_urgency_or_safety(client, monkeypatch):
    fields = ("category_id", "priority", "urgency_level", "status", "identity_mask", "policy_rule", "needs_review")
    with SessionLocal() as db:
        for text in (ANGRY, "A man follows girls every evening", "The clerk asked me for 500 rupees to move my file"):
            seen = []
            for forced in ("POSITIVE", "NEGATIVE"):
                monkeypatch.setattr(sentiment, "detect", lambda *a, _v=forced: _v)
                g = _submit(db, text)
                seen.append([getattr(g, f) for f in fields])
            assert seen[0] == seen[1]


def test_officer_list_and_detail(client):
    with SessionLocal() as db:
        ref = _submit(db, ANGRY).reference_no
        held = _submit(db, "The clerk asked me for 500 rupees, I am fed up").reference_no
    head = _admin(client)
    rows = {r["reference_no"]: r for r in client.get("/api/grievances?sort=newest&limit=50", headers=head).json()["items"]}
    assert rows[ref]["sentiment"] == "NEGATIVE"
    assert rows[held]["sentiment"] is None
    detail = client.get(f"/api/grievances/{ref}", headers=head).json()["grievance"]
    assert detail["sentiment"] == "NEGATIVE"


def test_ranked_queue(client, monkeypatch):
    monkeypatch.setattr(settings, "QUEUE_RANKING_ENABLED", True)
    with SessionLocal() as db:
        ref = _submit(db, ANGRY).reference_no
        held = _submit(db, "The clerk asked me for 500 rupees, I am fed up").reference_no
    head = _admin(client)
    rows, offset = {}, 0
    while True:
        page = client.get(f"/api/queue?limit=200&offset={offset}", headers=head).json()
        rows.update({r["reference_no"]: r for r in page["items"]})
        offset += 200
        if offset >= page["total"]:
            break
    assert rows[ref]["sentiment"] == "NEGATIVE"
    assert rows[held]["sentiment"] is None


def test_backfill_is_dry_by_default_and_keeps_updated_at(client):
    with SessionLocal() as db:
        ref = _submit(db, ANGRY).reference_no
        g = db.query(Grievance).filter_by(reference_no=ref).one()
        g.sentiment = "NEUTRAL"
        db.commit()
        before = g.updated_at
        assert backfill(db)["NEGATIVE"] >= 1
        db.refresh(g)
        assert g.sentiment == "NEUTRAL"
        backfill(db, apply=True)
        db.refresh(g)
        assert (g.sentiment, g.updated_at) == ("NEGATIVE", before)
