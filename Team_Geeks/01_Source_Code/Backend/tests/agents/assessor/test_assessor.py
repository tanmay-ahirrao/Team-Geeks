import uuid

import pytest
from fastapi.testclient import TestClient

from app.agents.assessor import agent as A
from app.agents.assessor.models import AgAssessment, AgQuestion
from app.agents.contracts import ModelUnavailable
from app.agents.runtime.worker import run_once
from app.core.config import settings
from app.db.models import Category, Grievance, User
from app.db.session import SessionLocal
from app.main import app
from app.services import urgency

TEXT = "A broken drain in our lane has been overflowing for 10 days and school children walk through it."


def reply(**found):
    return {k: {"points": found[k][0], "quote": found[k][1]} if k in found else {"points": None, "quote": ""}
            for k in urgency.FACTORS}


class Model:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), 0

    def complete_json(self, **kw):
        self.calls += 1
        out = self.replies.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _case(client, **over):
    db = SessionLocal()
    ref = f"GRV-T-{uuid.uuid4().hex[:8]}"
    cat = db.query(Category).filter(Category.sensitive.is_(False), Category.identity_hiding.is_(False)).first()
    data = dict(reference_no=ref, citizen_id="citizen_0", raw_text=TEXT, normalized_text="drain", status="TRIAGED",
                priority="L2", urgency_level="L2", category_id=cat.category_id, language="English")
    data.update(over)
    db.add(Grievance(**data))
    db.commit()
    db.close()
    return ref


def _run(ref, model, monkeypatch, kind="case.created", payload=None):
    from app.agents.runtime.bus import DbEventBus
    monkeypatch.setattr(settings, "AGENTS_ENABLED", True)
    monkeypatch.setattr(settings, "AGENT_ASSESSOR_ENABLED", True)
    monkeypatch.setattr(settings, "AGENTS_MODE", "auto")

    class Bus(DbEventBus):                      # only this case's events, whatever else is in the shared test DB
        def claim(self, types, limit=10, now=None):
            return [e for e in super().claim(types, limit=1000, now=now) if e.reference_no == ref]
    bus = Bus()
    bus.publish(kind, ref, payload or {}, f"{kind}:{ref}:{uuid.uuid4()}")
    return run_once(agents=[A.AGENT], model=model, bus=bus, detect=False)


def _get(ref):
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=ref).first()
    out = urgency.assessment(g)
    q = db.query(AgQuestion).filter_by(reference_no=ref).first()
    db.close()
    return out, q


def test_quotes_must_be_real():
    raw = reply(danger=(40, "live wire sparking"), duration=(10, "for 10 days"), vulnerable=(99, "school children"))
    assert A.verified(raw, TEXT) == {"duration": {"points": 10, "quote": "for 10 days"}}


def test_scores_and_asks_about_unknowns(client, monkeypatch):
    ref = _case(client)
    _run(ref, Model(reply(duration=(10, "for 10 days"), vulnerable=(10, "school children"))), monkeypatch)
    out, q = _get(ref)
    assert out["factor_scores"]["duration"] == 10 and out["factor_scores"]["danger"] == "unknown"
    assert out["level"] == "L2" and out["needs_review"]
    assert q.factors_json == '["danger", "people_affected"]'


def test_immediate_danger_is_l6_and_asks_nothing(client, monkeypatch):
    ref = _case(client)
    _run(ref, Model(reply(danger=(40, "broken drain"))), monkeypatch)
    out, q = _get(ref)
    assert out["level"] == "L6" and q is None


def test_model_failure_leaves_level_alone(client, monkeypatch):
    ref = _case(client)
    _run(ref, Model(ModelUnavailable("x")), monkeypatch)
    out, q = _get(ref)
    assert out["level"] == "L2" and q is None and out["confidence"] == 0


def test_sensitive_case_never_reaches_model(client, monkeypatch):
    ref, model = _case(client, identity_mask=True), Model()
    _run(ref, model, monkeypatch)
    assert model.calls == 0


def test_requoting_complaint_cannot_undo_override(client, monkeypatch):
    ref = _case(client, priority="L5", urgency_level="L5")
    _run(ref, Model(reply(duration=(10, "for 10 days"))), monkeypatch)
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=ref).first()
    urgency.lower(db, g, "L1", "checked on site", "officer")
    q = db.query(AgQuestion).filter_by(reference_no=ref).first()
    q.answers_json = '{"danger": "no one can get hurt"}'
    db.commit()
    qid = q.id
    db.close()
    _run(ref, Model(reply(duration=(15, "for 10 days"), vulnerable=(15, "school children"),
                          danger=(0, "no one can get hurt"))), monkeypatch, "assessment.answered", {"answer_id": qid})
    assert _get(ref)[0]["level"] == "L1"


def test_citizen_answers_through_api(client, monkeypatch):
    name = f"c{uuid.uuid4().hex[:8]}"
    body = {"username": name, "password": "Passw0rd!123", "full_name": "Test"}
    client.post("/api/auth/register", json=body)
    token = client.post("/api/auth/login", json={**body, "portal": "citizen"}).json()["access_token"]
    head = {"Authorization": f"Bearer {token}"}
    db = SessionLocal()
    uid = db.query(User).filter_by(username=name).first().id
    db.close()
    ref = _case(client, citizen_id=f"citizen_{uid}")
    _run(ref, Model(reply()), monkeypatch)
    url = f"/api/agents/assessor/{ref}"
    asked = client.get(url + "/questions", headers=head).json()["questions"]
    assert len(asked) == 2 and all(q["type"] in ("yesno", "number", "text") for q in asked)
    assert client.post(url + "/answers", headers=head, json={"answers": {"duration": "x"}}).status_code == 422
    r = client.post(url + "/answers", headers=head, json={"answers": {"people_affected": "about 30 homes"}})
    assert r.status_code == 200
    assert client.post(url + "/answers", headers=head, json={"answers": {"danger": "y"}}).status_code == 409
    after = client.get(url + "/questions", headers=head).json()
    assert after["questions"] == [] and [(a["factor"], a["answer"]) for a in after["answered"]] == [("people_affected", "about 30 homes")]
    assert client.get(url, headers=head).status_code == 403

def test_loader_picks_up_the_assessor():
    from app.agents import loader
    assert "assessor" in [a.name for a in loader.collect_agents()]
    assert "assessor" in loader.import_models()
