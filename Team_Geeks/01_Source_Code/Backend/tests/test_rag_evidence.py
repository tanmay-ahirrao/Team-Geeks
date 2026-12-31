"""Evidence RAG: privacy, fallbacks, grounding and access. The embedder and model are stand-ins."""
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_token
from app.db.models import Grievance, HistoryGrievance, User
from app.db.session import SessionLocal, init_db
from app.main import app
from app.rag import retriever as R, text as T
from app.rag.service import evidence_for_case
from app.rag.store import VectorStore
from app.rag.synthesis import synthesise


class Embedder:
    """Meaning by topic words, in two scripts, so a match needs no shared word."""
    model = "stand-in"
    TOPICS = (("water", "tap", "पानी", "thirsty"), ("garbage", "waste", "कचरा", "trash"), ("road", "pothole", "crater"))

    def __init__(self, fail=False):
        self.fail, self.sent = fail, []

    def embed(self, texts):
        if self.fail:
            return None
        self.sent += texts
        v = np.array([[sum(w in t.lower() for w in words) for words in self.TOPICS] + [0.05] for t in texts],
                     dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)


@pytest.fixture
def db():
    init_db()
    s = SessionLocal()
    yield s
    s.close()


def engine(tmp_path, **kw):
    emb = Embedder(**kw)
    return R.HybridRetriever(emb, VectorStore(tmp_path / "v.db")), emb


def case(db, text, **kw):
    ref = f"GRV-2026-{uuid.uuid4().hex[:6].upper()}"
    db.add(Grievance(reference_no=ref, citizen_id="citizen_rag", raw_text=text, category_id="C004",
                     department_id="D002", status="TRIAGED", **kw))
    db.commit()
    return ref


@pytest.fixture(autouse=True)
def clean(db):
    yield
    db.query(Grievance).filter(Grievance.citizen_id == "citizen_rag").delete()
    db.commit()


def test_dense_search_matches_without_shared_words(db, tmp_path):
    eng, _ = engine(tmp_path)
    found = eng.search(db, "we are thirsty")
    assert found["mode"] == "dense+keyword" and found["hits"]
    assert all("water" in (h["text"] + h["category"] + h["subcategory"]).lower() for h in found["hits"])


def test_embedding_outage_falls_back_to_keywords(db, tmp_path):
    eng, _ = engine(tmp_path, fail=True)
    found = eng.search(db, "garbage not collected from our lane")
    assert found["mode"] == "keyword_only" and found["hits"]


def test_nothing_close_returns_nothing(db, tmp_path):
    eng, _ = engine(tmp_path, fail=True)
    assert eng.search(db, "what is the score of the cricket match")["hits"] == []
    assert eng.search(db, "")["hits"] == []


def test_sensitive_history_is_never_indexed_or_sent(db, tmp_path):
    eng, emb = engine(tmp_path)
    eng.search(db, "water")
    hidden = db.query(HistoryGrievance).filter(HistoryGrievance.sensitive.is_(True)).all()
    assert hidden and not any(h.complaint_text in sent and h.subcategory in sent for h in hidden for sent in emb.sent)


def test_sensitive_case_is_not_searched(db, tmp_path):
    eng, emb = engine(tmp_path)
    ref = case(db, "private matter", identity_mask=True, policy_verdict="SENSITIVE_HOLD")
    out = evidence_for_case(db, ref, retriever=eng)
    assert out["status"] == "not_available" and not out["precedents"] and not emb.sent


def test_phone_numbers_are_removed_before_embedding(db, tmp_path):
    eng, emb = engine(tmp_path)
    evidence_for_case(db, case(db, "no water, call 9876543210"), retriever=eng)
    assert not any("9876543210" in t for t in emb.sent)


def test_every_precedent_says_why_and_copies_are_collapsed(db, tmp_path):
    eng, _ = engine(tmp_path, fail=True)
    out = evidence_for_case(db, case(db, "garbage not collected from our lane"), retriever=eng)
    assert out["status"] == "ok" and all(p["why"] and p["id"] for p in out["precedents"])
    actions = [p["action_taken"] for p in out["precedents"] if p["action_taken"]]
    assert all(actions.count(a) <= 2 for a in actions)


def test_vector_store_embeds_each_text_once(tmp_path):
    store, emb = VectorStore(tmp_path / "v.db"), Embedder()
    store.matrix(["water", "road"], emb)
    store.matrix(["water", "road", "garbage"], emb)
    assert emb.sent == ["water", "road", "garbage"]


HIT = {"id": "H1", "text": "pipe leak", "resolution": "Pipe repaired", "days": 2, "feedback": "Satisfied"}


class Model:
    def __init__(self, out):
        self.out = out

    def complete_json(self, **kw):
        return self.out


@pytest.mark.parametrize("point", [
    {"text": "Pipe repaired.", "ids": ["MADE-UP"]},
    {"text": "Pipe repaired in 9 days.", "ids": ["H1"]},
    {"text": "We will repair it tomorrow.", "ids": ["H1"]},
])
def test_ungrounded_summary_points_are_dropped(point):
    out = synthesise(Model({"relevant": ["H1", "MADE-UP"], "points": [point]}), "leak", [HIT])
    assert out == {"relevant": {"H1"}, "points": []}


def test_grounded_point_survives_and_a_broken_model_is_harmless():
    good = {"text": "Pipe repaired in 2 days.", "ids": ["H1"]}
    assert synthesise(Model({"relevant": ["H1"], "points": [good]}), "leak", [HIT])["points"] == [good]
    assert synthesise(Model("nonsense"), "leak", [HIT]) is None


def test_second_problem_and_hinglish_are_picked_up():
    assert len(T.parts("No water since Monday. Garbage is also piling up near the gate")) > 1
    assert "water supply" in T.expand("gali me paani nahi aa raha")


def test_route_is_off_by_default_and_scoped(db, monkeypatch, tmp_path):
    monkeypatch.setattr(R, "_default", engine(tmp_path, fail=True)[0])
    client, ref = TestClient(app), case(db, "garbage not collected")

    def get(role, dept):
        u = User(username=f"rag_{uuid.uuid4().hex[:8]}", full_name="T", password_hash="x", role=role,
                 department_id=dept)
        db.add(u)
        db.commit()
        head = {"Authorization": f"Bearer {create_token(u, demo=False)}"}
        res = client.get(f"/api/grievances/{ref}/evidence", headers=head)
        db.delete(u)
        db.commit()
        return res
    assert settings.RAG_EVIDENCE_ENABLED is False and get("ADMIN", None).status_code == 404
    monkeypatch.setattr(settings, "RAG_EVIDENCE_ENABLED", True)
    assert get("ADMIN", None).status_code == 200
    assert get("JUNIOR", "D002").status_code == 200
    assert get("JUNIOR", "D001").status_code == 404
    assert get("CITIZEN", None).status_code == 403


def test_agents_get_the_same_pack_through_the_copilot(db, monkeypatch, tmp_path):
    monkeypatch.setattr(R, "_default", engine(tmp_path, fail=True)[0])
    for flag in ("AGENTS_ENABLED", "AGENT_COPILOT_ENABLED", "RAG_EVIDENCE_ENABLED"):
        monkeypatch.setattr(settings, flag, True)
    ref = case(db, "garbage not collected from our lane")
    user = User(username=f"rag_{uuid.uuid4().hex[:8]}", full_name="T", password_hash="x", role="ADMIN")
    db.add(user)
    db.commit()
    head = {"Authorization": f"Bearer {create_token(user, demo=False)}"}
    res = TestClient(app).post(f"/api/agents/copilot/{ref}/precedents", headers=head)
    db.delete(user)
    db.commit()
    assert res.status_code == 200 and res.json()["precedents"][0]["why"]
