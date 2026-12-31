"""PRD Track 4: a landmark must not choose the category, and questions are not duplicate reports."""
import uuid

import pytest

from app.db.models import Category, Grievance
from app.db.session import SessionLocal, init_db
from app.nlp.retrieval import retrieval_engine
from app.services.classifier import classify_category
from app.services.clustering import clustering_engine
from app.services.normalizer import normalize_to_english

LANDMARKS = {"en": ["the bus stand", "the school", "the hospital", "the temple", "the market"],
             "hi": ["बस स्टैंड", "स्कूल", "अस्पताल", "मंदिर", "बाजार"],
             "mr": ["बस स्टँड", "शाळे", "दवाखान्या", "मंदिरा", "बाजारा"]}
PROBLEMS = {
    "en": [("C001", "There is a big pothole near {}, please repair it"), ("C001", "The road near {} is badly damaged"),
           ("C009", "The street light near {} is not working"), ("C003", "A water pipe is leaking near {}"),
           ("C008", "The drain near {} is blocked")],
    "hi": [("C001", "{} के पास सड़क पर गड्ढे हैं"), ("C009", "{} के पास स्ट्रीट लाइट बंद है"),
           ("C003", "{} के पास पानी की पाइप लीक हो रही है"), ("C008", "{} के पास नाली जाम है")],
    "mr": [("C001", "{}जवळ रस्त्यावर खड्डे आहेत"), ("C009", "{}जवळचा पथदिवा बंद आहे"),
           ("C003", "{}जवळ पाण्याची पाईप गळत आहे"), ("C008", "{}जवळ गटार तुंबले आहे")],
}
CASES = [(cid, tpl.format(mark)) for lang, rows in PROBLEMS.items() for cid, tpl in rows for mark in LANDMARKS[lang]]
CASES.append(("C001", "There is a big pothole on the main road near the bus stand, please repair it"))


def _category(db, text):
    norm = normalize_to_english(text)
    ret = retrieval_engine.search(norm, db, top_k=5)
    sim = float(ret["neighbors"][0]["similarity"]) if ret.get("neighbors") else 0.0
    return classify_category(text, db, normalized_english=norm, retrieval_vote=ret.get("top_category_vote"),
                             retrieval_sim=sim)["category_id"]


@pytest.fixture(scope="module", autouse=True)
def _db():
    init_db()


@pytest.mark.parametrize("expected,text", CASES)
def test_landmark_does_not_override_the_problem(expected, text):
    with SessionLocal() as db:
        assert _category(db, text) == expected


@pytest.mark.parametrize("text", ["The bus stop shelter near the school is broken",
                                  "There is no shelter at the bus stand", "बस स्टॉप का शेड टूट गया है"])
def test_real_bus_stop_complaints_stay_in_transport(text):
    with SessionLocal() as db:
        assert _category(db, text) == "C021"


def _file(db, text, taluka, category="C009"):
    g = Grievance(reference_no=f"T4-{uuid.uuid4().hex[:12]}", raw_text=text, normalized_text=normalize_to_english(text),
                  category_id=category, citizen_id="track4", taluka=taluka, locality="Shivaji Nagar", status="TRIAGED")
    db.add(g)
    db.flush()
    return g


@pytest.mark.parametrize("question", ["Which department handles street light complaints?",
                                      "How long does it take to resolve a street light complaint?"])
def test_information_question_is_never_grouped(question):
    with SessionLocal() as db:
        place = f"T4-{uuid.uuid4().hex[:8]}"
        report = _file(db, "The street light in our lane is not working", place)
        asked = _file(db, question, place)
        assert clustering_engine.ranked_matches(asked, db, similarity_threshold=0.0) == []
        assert asked.reference_no not in [c.reference_no for c, _ in
                                          clustering_engine.ranked_matches(report, db, similarity_threshold=0.0)]
        db.rollback()


def test_complaint_phrased_as_a_question_is_still_grouped():
    with SessionLocal() as db:
        place = f"T4-{uuid.uuid4().hex[:8]}"
        report = _file(db, "The street light in our lane is not working", place)
        asked = _file(db, "Why is the street light in our lane not working?", place)
        assert report.reference_no in [c.reference_no for c, _ in clustering_engine.ranked_matches(asked, db)]
        db.rollback()
