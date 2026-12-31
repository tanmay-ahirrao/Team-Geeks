"""Chatbot failures reproduced on 24 Dec 2026, and the hospital / translation fixes. No network."""
import json

import pytest

from app.db.session import SessionLocal, init_db
from app.services import chat_guard, grievance_processor
from app.services.intake_agent import intake_agent
from app.services.safety_guard import safety_guard
from app.services.sarvam import sarvam_client


@pytest.fixture(scope="module")
def db():
    init_db()
    with SessionLocal() as s:
        yield s


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "")


def chat(db, messages, lang="en"):
    history, turn = [], None
    for m in messages:
        turn = chat_guard.precheck(m, history, lang) or chat_guard.stop_repeating(
            chat_guard.localize_turn(intake_agent.process_turn(history, m, db), lang, False), history, lang)
        history += [{"role": "user", "content": m}, {"role": "assistant", "content": turn["assistant_reply"]}]
    return turn


@pytest.mark.parametrize("word", ["hello", "Hi", "नमस्कार"])
def test_greeting_is_answered_as_a_greeting(db, word):
    assert chat(db, [word])["error_code"] == "greeting"


def test_greeting_does_not_become_the_complaint(db):
    turn = chat(db, ["hello", "there is no water in our area", "Vazirabad"])
    assert turn["draft"]["description"].startswith("there is no water")


def test_place_question_is_not_repeated_word_for_word(db):
    first = chat(db, ["there is garbage lying everywhere"])
    second = chat(db, ["there is garbage lying everywhere", "near my house"])
    assert first["assistant_reply"] != second["assistant_reply"]
    third = chat(db, ["there is garbage lying everywhere", "near my house", "where I told you"])
    assert third["action_required"] == "CONFIRMATION"


def test_corrected_place_is_kept(db):
    turn = chat(db, ["road has big potholes near Shivaji Nagar", "no, it is Anand Nagar not Shivaji Nagar"])
    assert turn["draft"]["locality"] == "Anand Nagar"


def test_json_wrapped_in_words_is_read(db, monkeypatch):
    reply = "Here is the draft:\n" + json.dumps({"description": "No water", "taluka": "Nanded", "locality": "Vazirabad",
                                                "category_id": "C004", "is_ready_for_confirmation": True,
                                                "missing_details": None, "language": "English"})
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: reply)
    assert chat(db, ["no water since two days in Vazirabad"])["action_required"] == "CONFIRMATION"


def test_broken_reply_keeps_the_conversation(db, monkeypatch):
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: "sorry")
    turn = chat(db, ["there is no water in our area", "Vazirabad"])
    assert turn["action_required"] == "CONFIRMATION" and turn["draft"]["category_id"] == "C004"


def test_reasoning_is_switched_off(monkeypatch):
    sent = {}

    class R:
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")
    monkeypatch.setattr("app.services.sarvam.requests.post", lambda *a, **k: sent.update(k["json"]) or R())
    sarvam_client.chat_completion([{"role": "user", "content": "hi"}])
    assert "reasoning_effort" in sent and sent["reasoning_effort"] is None


@pytest.mark.parametrize("text", ["सरकारी रुग्णालय बाहेर कचरा साचला आहे", "रुग्णालयाजवळचा पथदिवा बंद आहे"])
def test_hospital_as_landmark_is_not_confidential_medical(db, text):
    from app.services.classifier import classify_category
    assert classify_category(text, db)["category_id"] != "C030"
    assert not safety_guard.inspect(text).is_sensitive


def test_patient_records_still_held():
    assert safety_guard.inspect("रुग्णाची माहिती उघड केली").is_sensitive


def test_translation_helper(monkeypatch):
    monkeypatch.setattr(sarvam_client, "api_key", "test-key-123456")

    def fake(*a, **k):
        sarvam_client.last_ai_mode = "live"
        return "There is no water in our lane"

    monkeypatch.setattr(sarvam_client, "chat_completion", fake)
    assert grievance_processor._translate("हमारी गली में पानी नहीं आ रहा") == "There is no water in our lane"
    assert grievance_processor._translate("There is no water in our lane") is None


def test_worker_routes_and_holds_on_the_translation(db, monkeypatch):
    monkeypatch.setattr(grievance_processor, "_translate", lambda t: "A live electric wire has fallen on the road")
    g = intake_agent.confirm_and_submit({"description": "तिथे काहीतरी धोकादायक पडले आहे"}, "cit-tr", db,
                                        defer_classification=True)
    db.commit()
    grievance_processor.process_complaint(db, g)
    db.refresh(g)
    assert g.status == "SENSITIVE_HOLD" and g.category_id == "C010" and g.identity_mask
    assert g.raw_text == "तिथे काहीतरी धोकादायक पडले आहे"
