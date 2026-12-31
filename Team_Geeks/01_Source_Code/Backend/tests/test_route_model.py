"""The language model may propose a department when keywords are unsure. Code validates, caps and audits it."""
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.session import SessionLocal, init_db
from app.db.models import AuditLog, Grievance
from app.services import route_model
from app.services.classifier import classify_category
from app.core.config import settings

@pytest.fixture(autouse=True, scope="module")
def _db():
    init_db()


VAGUE = "The lane behind the vegetable market stinks because nobody has cleared it for days"      # no keyword for it


class FakeClient:
    is_configured = True

    def __init__(self, reply=None, boom=None):
        self.reply, self.boom, self.calls = reply, boom, 0

    def chat_completion_strict(self, *a, **k):
        self.calls += 1
        if self.boom:
            raise self.boom
        return self.reply


def _use(monkeypatch, **kw):
    fake = FakeClient(**kw)
    monkeypatch.setattr(route_model, "sarvam_client", fake)
    return fake


def _classify(text, **kw):
    with SessionLocal() as db:
        return classify_category(text, db, use_model=True, **kw)


def test_no_key_means_keywords_decide(monkeypatch):
    class NoKey(FakeClient):
        is_configured = False
    monkeypatch.setattr(route_model, "sarvam_client", NoKey(reply='{"category":"C006","confidence":0.9}'))
    r = _classify(VAGUE)
    assert r["routed_by"] == "keywords"


def test_model_proposal_is_used_when_keywords_are_unsure_and_is_capped(monkeypatch):
    fake = _use(monkeypatch, reply='Sure: {"category": "C006", "confidence": 0.97}')
    r = _classify("आमच्या गल्लीतील परिस्थिती अत्यंत वाईट झाली आहे, कृपया लक्ष द्या")   # nothing for keywords to hold on to
    base = _classify("hello there")                                                    # also unsure
    assert fake.calls >= 1
    assert r["category_id"] == "C006" and r["department_id"] == "D003" and r["routed_by"] == "model"
    assert r["confidence"] <= settings.ROUTE_MODEL_MAX_CONFIDENCE < settings.AUTO_HANDLE_CONFIDENCE_THRESHOLD
    assert base["routed_by"] == "model"


@pytest.mark.parametrize("reply", [
    '{"category": "C017", "confidence": 0.99}',      # sensitive codes belong to the safety guard
    '{"category": "C999", "confidence": 0.99}',      # not a category
    '{"category": "C028", "confidence": 0.9}',       # "not sure"
    "I think it is water",                            # not JSON
    "",
])
def test_invalid_or_unsure_model_answers_are_ignored(monkeypatch, reply):
    _use(monkeypatch, reply=reply)
    r = _classify("hello there")
    assert r["routed_by"] == "keywords" and r["category_id"] == "C028"


def test_model_failure_leaves_keyword_result(monkeypatch):
    _use(monkeypatch, boom=route_model.PlannerUnavailable("timeout"))
    r = _classify("hello there")
    assert r["routed_by"] == "keywords"


def test_model_is_not_asked_when_keywords_are_confident(monkeypatch):
    fake = _use(monkeypatch, reply='{"category": "C006", "confidence": 0.99}')
    r = _classify("Big pothole on the main road, asphalt broken near the market")
    assert fake.calls == 0 and r["category_id"] == "C001" and r["routed_by"] == "keywords"


def test_model_is_never_asked_about_sensitive_text(monkeypatch):
    fake = _use(monkeypatch, reply='{"category": "C006", "confidence": 0.99}')
    r = _classify("A man keeps stalking and harassing my daughter on her way to college")
    assert fake.calls == 0 and r["category_id"] == "C017"


def test_submit_records_an_audit_row_when_the_model_chose_the_department(monkeypatch):
    _use(monkeypatch, reply='{"category": "C006", "confidence": 0.95}')
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"username": f"rm_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "R"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        out = c.post("/api/grievances/submit", headers=h, data={
            "description": "आमच्या गल्लीतील परिस्थिती अत्यंत वाईट झाली आहे, कृपया लक्ष द्या",
            "taluka": "Kinwat", "locality": f"RmLoc_{uuid.uuid4().hex[:6]}", "pincode": "431701"})
        assert out.status_code == 200, out.text
        from tests.sync_helper import process_submitted
        ev = process_submitted(out.json())
        ref = ev["reference_no"]
    with SessionLocal() as db:
        g = db.query(Grievance).filter_by(reference_no=ref).first()
        assert g.category_id == "C006" and g.department_id == "D003"
        row = db.query(AuditLog).filter_by(tool_action="route_by_model", affected_record=ref).first()
        assert row is not None and "C006" in row.summary
