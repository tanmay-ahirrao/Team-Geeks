"""Choosing the department from the complaint text: word edges, spelling variants, vocabulary, accuracy floor."""
import pytest

from app.db.session import SessionLocal, init_db
from app.services.classifier import classify_category
from app.services.normalizer import fold_devanagari, normalize_to_english
from app.services.safety_guard import safety_guard
from eval.routing_eval import run, HERE


@pytest.fixture(autouse=True, scope="module")
def _db():
    init_db()


def dept(text):
    with SessionLocal() as db:
        return classify_category(text, db, normalized_english=normalize_to_english(text))["department_id"]


@pytest.mark.parametrize("text,expected", [
    ("नकली बीज बेचने की वजह से मेरी पूरी फसल बर्बाद हो गई, कृषि विभाग कोई सुनवाई नहीं कर रहा", "D013"),   # "पूरी" is not "पूर" (flood)
    ("गाईला आजार आहे पण पशुवैद्यकीय अधिकारी येत नाहीत", "D014"),                                       # veterinary is not medical-confidential
    ("हमारे मोहल्ले में पाइप फट गया है और पूरा दिन पानी सड़क पर बह रहा है", "D002"),                       # "on the road" is a place
    ("तेज बारिश से हमारी गली में पानी भर गया और एक दीवार गिर गई", "D019"),
    ("The nala behind our house is clogged and dirty water is entering the rooms", "D003"),
    ("No tanker has come to our colony and the borewell is dry for ten days", "D002"),
    ("My widow pension has not been credited for five months", "D010"),
    ("हमारी गली की स्ट्रीट लाइट महीने भर से बंद पड़ी है", "D005"),
])
def test_routes_to_the_right_department(text, expected):
    assert dept(text) == expected


def test_spelling_variants_fold_together():
    assert fold_devanagari("अँधेरा") == fold_devanagari("अंधेरा")
    assert fold_devanagari("सड़क") == fold_devanagari("सडक")
    assert fold_devanagari("कचऱ्या") == fold_devanagari("कचर्या")
    assert dept("हमारी गली में अँधेरा है, खंभे पर लाइट बंद है") == "D005"


def test_young_boy_working_at_a_stall_is_a_child_safety_case():
    g = safety_guard.inspect("A boy of about ten is working at the tea stall all day instead of going to school")
    assert g.is_sensitive and g.sensitive_category_id == "C018"


def test_ordinary_text_with_hotel_and_child_words_is_not_flagged():
    assert not safety_guard.inspect("Street light not working near Hotel, child friendly park needed").is_sensitive


def test_accuracy_floor_on_dev_and_held_out_sets():
    # v18 scored 0.81 and 0.78 on these two sets. Guard against sliding back.
    for name in ("routing_dev", "routing_test"):
        assert run(HERE / f"{name}.jsonl")["acc"] >= 0.93, name
