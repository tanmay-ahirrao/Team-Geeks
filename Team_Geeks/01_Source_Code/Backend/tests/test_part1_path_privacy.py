"""Part 1: one complaint path, tracing, privacy, unknown taluka, readiness. No network."""
import pytest
from fastapi.testclient import TestClient

from app.core.observability import scrub_text, tracer
from app.db.models import AuditLog, Grievance
from app.db.session import SessionLocal, init_db
from app.main import app
from app.services import grievance_processor
from app.services.intake_agent import intake_agent
from app.services.sarvam import sarvam_client
from app.worker import run_once


@pytest.fixture(scope="module")
def db():
    init_db()
    with SessionLocal() as s:
        yield s


@pytest.mark.parametrize("text", ["call 9876543210", "call 98765 43210", "call +91-98765-43210",
                                  "फोन ९८७६५४३२१०", "mail a.b@gmail.com", "id 1234 5678 9012"])
def test_personal_numbers_and_emails_are_removed(text):
    assert "[removed]" in scrub_text(text)


def test_ordinary_numbers_stay():
    text = "Ward 3, house 45, no water for 12 days since 24-12-2026, pincode 431601"
    assert scrub_text(text) == text


def test_sensitive_chat_never_reaches_the_model(db, monkeypatch):
    def no_call(*a, **k):
        raise AssertionError("sensitive text was sent to the model")
    monkeypatch.setattr(sarvam_client, "chat_completion", no_call)
    intake_agent.process_turn([], "Some boys tease college girls near the bus stand every evening", db)
    intake_agent.process_turn([{"role": "user", "content": "A live electric wire has fallen on the road"}], "Vazirabad", db)


def test_translated_hold_is_not_auto_handled_or_public(db, monkeypatch):
    monkeypatch.setattr(grievance_processor, "_translate", lambda t: "A live electric wire has fallen on the road")
    monkeypatch.setattr(tracer, "get_public_trace_link", lambda tid, is_sensitive=False, is_identity_masked=False:
                        None if (is_sensitive or is_identity_masked) else "https://trace.example/x")
    g = intake_agent.confirm_and_submit({"description": "तिथे काहीतरी धोकादायक पडले आहे", "taluka": "Loha"},
                                        "cit-p1", db, defer_classification=True)
    db.commit()
    packet = grievance_processor.process_complaint(db, g)
    assert packet["decision"]["verdict"] == "SENSITIVE_HOLD" and packet["public_trace_link"] is None
    assert not db.query(AuditLog).filter(AuditLog.affected_record == g.reference_no, AuditLog.tool_action == "trace_link").first()


def test_routine_trace_link_is_kept(db, monkeypatch):
    monkeypatch.setattr(tracer, "get_public_trace_link", lambda *a, **k: "https://trace.example/y")
    g = intake_agent.confirm_and_submit({"description": "Street light is not working in our lane", "taluka": "Loha",
                                         "locality": "Main Road"}, "cit-p2", db, defer_classification=True)
    db.commit()
    grievance_processor.process_complaint(db, g)
    row = db.query(AuditLog).filter(AuditLog.affected_record == g.reference_no, AuditLog.tool_action == "trace_link").one()
    assert row.summary == "https://trace.example/y"


def test_missing_taluka_is_unknown_and_goes_to_review():
    with TestClient(app) as c:
        token = c.post("/api/auth/register", json={"username": "p1_user", "password": "Passw0rd!xyz"}).json()["access_token"]
        r = c.post("/api/grievances/submit", headers={"Authorization": f"Bearer {token}"},
                   data={"description": "Garbage is not collected in our lane"})
        assert r.status_code == 200
        while run_once():
            pass
        with SessionLocal() as s:
            g = s.query(Grievance).filter(Grievance.reference_no == r.json()["reference_no"]).one()
            assert g.taluka == "Unknown" and g.location_needs_review
        assert c.get("/api/ready").json()["status"] == "ready"
