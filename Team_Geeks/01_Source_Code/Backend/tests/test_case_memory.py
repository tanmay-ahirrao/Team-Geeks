"""Phase 2 tests: Hybrid Case Memory, locality boost, embedding fallback, and 'what worked' intelligence."""
import uuid
from app.db.session import SessionLocal, init_db
from app.db.models import HistoryGrievance
from app.nlp.embeddings import SharedEmbeddingEngine
from app.nlp.retrieval import retrieval_engine


def test_embedding_api_failure_falls_back_to_tfidf(monkeypatch):
    eng = SharedEmbeddingEngine()
    eng.backend = "auto"
    eng.api_url = "https://invalid.local/v1/embeddings"
    eng.api_key = "fake-key"

    def _fail(*args, **kwargs):
        raise RuntimeError("Network down")

    monkeypatch.setattr("app.nlp.embeddings.requests.post", _fail)
    eng.fit_corpus(["broken water pipeline in vazirabad", "potholes on main road"])
    assert eng.active_mode == "tfidf"
    sims = eng.query_similarities("water pipe leak vazirabad")
    assert len(sims) == 2
    assert sims[0] > sims[1]


def test_what_worked_fields_and_suggested_note():
    init_db()
    db = SessionLocal()
    try:
        res = retrieval_engine.search("potholes on road near vazirabad", db, top_k=5, taluka_filter="Nanded")
        assert res["neighbors"], "Expected neighbors"
        top = res["neighbors"][0]
        assert "days_to_resolve" in top
        assert "resolution_quality" in top
        assert "citizen_feedback" in top
        assert res["suggested_resolution_note"] is not None
        assert top["grievance_id"] in res["suggested_resolution_note"] or "precedent" in res["suggested_resolution_note"].lower()
    finally:
        db.close()


def test_not_satisfied_precedent_ranked_lower_than_satisfied():
    init_db()
    db = SessionLocal()
    try:
        phrase = f"uniquedrainageblockage{uuid.uuid4().hex[:6]}"
        id_bad = f"HIST-BAD-{uuid.uuid4().hex[:6]}"
        id_good = f"HIST-GOOD-{uuid.uuid4().hex[:6]}"
        db.add(HistoryGrievance(
            grievance_id=id_bad, complaint_text=f"{phrase} in main lane",
            category_id="C008", category="Drainage", subcategory="Blocked drainage",
            department_id="D004", broad_location_taluka="Nanded", broad_location_locality="Shivaji Nagar",
            submission_date="2026-01-01", resolution_date="2026-01-10",
            status="Resolved", resolution_text="Temporary patch only",
            citizen_feedback="Not satisfied", priority="MEDIUM", sla_days=5,
            sensitive=False, identity_hiding=False,
        ))
        db.add(HistoryGrievance(
            grievance_id=id_good, complaint_text=f"{phrase} in main lane",
            category_id="C008", category="Drainage", subcategory="Blocked drainage",
            department_id="D004", broad_location_taluka="Nanded", broad_location_locality="Shivaji Nagar",
            submission_date="2026-01-01", resolution_date="2026-01-03",
            status="Resolved", resolution_text="Full desilting completed",
            citizen_feedback="Satisfied", priority="MEDIUM", sla_days=5,
            sensitive=False, identity_hiding=False,
        ))
        db.commit()
        retrieval_engine.build_index(db)

        res = retrieval_engine.search(phrase, db, top_k=5, taluka_filter="Nanded")
        ids = [n["grievance_id"] for n in res["neighbors"]]
        assert ids.index(id_good) < ids.index(id_bad)
    finally:
        db.close()
