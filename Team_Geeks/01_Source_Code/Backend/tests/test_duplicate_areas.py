"""Duplicate grouping: area names, GPS, category, and the batched scan."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Grievance, IncidentMember
from app.db.session import SessionLocal, init_db
from app.nlp.embeddings import SharedEmbeddingEngine
from app.services.clustering import areas_conflict, clustering_engine
from app.services.normalizer import normalize_to_english

TEXT = "water pipeline broken and leaking on the road since two days"


@pytest.fixture
def db():
    init_db()
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def taluka():
    return f"T{uuid.uuid4().hex[:8]}"        # isolates each test's candidate pool


def _case(db, taluka, locality, text=TEXT, **extra):
    fields = dict(reference_no=f"GRV-AREA-{uuid.uuid4().hex[:10]}", citizen_id=uuid.uuid4().hex, raw_text=text,
                  normalized_text=normalize_to_english(text), taluka=taluka, locality=locality,
                  category_id="C003", department_id="D002", status="RECEIVED",
                  created_at=datetime.now(timezone.utc))
    fields.update(extra)
    g = Grievance(**fields)
    db.add(g)
    db.commit()
    return g


def _refs(db, g):
    return [c.reference_no for c, _ in clustering_engine.ranked_matches(g, db)]


def test_same_area_same_words(db, taluka):
    a, b = _case(db, taluka, "Vazirabad"), _case(db, taluka, "Vazirabad")
    incident = clustering_engine.check_and_cluster(b, db)
    assert incident is not None and incident.status == "SUGGESTED"
    assert a.reference_no != b.reference_no
    assert db.query(IncidentMember).filter_by(incident_id=incident.id).count() == 2


@pytest.mark.parametrize("area", ["वजिराबाद", "वज़ीराबाद", "वजिराबादमध्ये", "Wazirabad"])
def test_same_area_in_hindi_or_another_spelling(db, taluka, area):
    a = _case(db, taluka, "Vazirabad")
    b = _case(db, taluka, area)
    assert _refs(db, b) == [a.reference_no]


@pytest.mark.parametrize("other", ["Taroda", "तरोडा"])
def test_two_different_areas(db, taluka, other):
    _case(db, taluka, "Vazirabad")
    b = _case(db, taluka, other)
    assert _refs(db, b) == []
    assert clustering_engine.check_and_cluster(b, db) is None


@pytest.mark.parametrize("area", ["", None, "General Area", "Unknown"])
def test_unknown_area_does_not_block(db, taluka, area):
    a = _case(db, taluka, "Vazirabad")
    assert _refs(db, _case(db, taluka, area)) == [a.reference_no]


@pytest.mark.parametrize("area", ["", "General Area", "Unknown"])
def test_unknown_area_does_not_prove_a_match(db, taluka, area):
    # weakly related wording: a shared placeholder must not push it over the threshold
    _case(db, taluka, area, text="water pipe leaking", category_id="C003", department_id="D002")
    b = _case(db, taluka, area, text="tap water is dirty and smells bad", category_id="C004")
    assert _refs(db, b) == []


def test_unknown_area_cannot_bridge_two_areas(db, taluka):
    _case(db, taluka, "Vazirabad")
    assert clustering_engine.check_and_cluster(_case(db, taluka, "Unknown"), db) is not None
    assert clustering_engine.check_and_cluster(_case(db, taluka, "Taroda"), db) is None


def test_gps_same_spot_overrides_area_names(db, taluka):
    pin = dict(latitude=19.1500, longitude=77.3100, location_accuracy_m=8.0, location_source="GPS")
    a = _case(db, taluka, "Vazirabad", **pin)
    b = _case(db, taluka, "Taroda", **pin)
    assert _refs(db, b) == [a.reference_no]


def test_wrong_category_still_groups(db, taluka):
    a = _case(db, taluka, "Vazirabad")
    b = _case(db, taluka, "Vazirabad", category_id="C001", department_id="D001")
    assert _refs(db, b) == [a.reference_no]


def test_sensitive_taluka_and_date_are_excluded(db, taluka):
    _case(db, taluka, "Vazirabad", identity_mask=True)
    _case(db, taluka + "x", "Vazirabad")
    _case(db, taluka, "Vazirabad", created_at=datetime.now(timezone.utc) - timedelta(days=60))
    assert _refs(db, _case(db, taluka, "Vazirabad")) == []


def test_rejected_pair_is_not_suggested_again(db, taluka):
    _case(db, taluka, "Vazirabad")
    b = _case(db, taluka, "Vazirabad")
    incident = clustering_engine.check_and_cluster(b, db)
    member = db.query(IncidentMember).filter_by(incident_id=incident.id, grievance_id=b.reference_no).one()
    clustering_engine.reject_member(member.id, "officer", db)
    assert _refs(db, b) == []


@pytest.mark.parametrize("a,b,conflict", [
    ("Lakshmi Nagar", "Laxmi Nagar", False), ("Shivaji Nagar", "शिवाजीनगर", False),
    ("Taroda", "Taroda Khurd", False), ("Taroda Khurd", "Taroda Budruk", True),
    ("Ward 3", "Ward 8", True), ("Shivaji Nagar", "Ganesh Nagar", True),
    ("Station Road", "Vazirabad", False),
])
def test_area_names(a, b, conflict):
    assert areas_conflict(a, b) is conflict


def test_batch_similarity_matches_a_two_text_fit():
    """The unfitted fallback must give the scores it gave before (TF-IDF fitted on the pair)."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    texts = [TEXT, "no water in the taps", "पानी की पाइप टूट गई है", TEXT]
    got = SharedEmbeddingEngine().similarities(TEXT, texts)
    for other, value in zip(texts, got):
        m = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform([TEXT, other])
        assert value == pytest.approx(float((m[0] @ m[1].T).toarray()[0, 0]), abs=1e-9)


def test_fitted_vectors_are_computed_once(monkeypatch):
    engine = SharedEmbeddingEngine()
    engine._fit_tfidf([TEXT, "no water in the taps", "garbage not collected"] * 2)
    seen, real = [], engine._transform_tfidf
    monkeypatch.setattr(engine, "_transform_tfidf", lambda t: seen.extend(t) or real(t))
    engine.similarities(TEXT, ["no water in the taps"] * 50)
    engine.similarities(TEXT, ["no water in the taps"])
    assert sorted(seen) == sorted([TEXT, "no water in the taps"])
