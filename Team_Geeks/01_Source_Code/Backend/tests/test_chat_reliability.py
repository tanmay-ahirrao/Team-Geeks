"""Part C: chatbot reliability rules, checked through the real API with the model faked where needed."""
import json
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import chat_guard
from app.services.intake_agent import intake_agent
from app.services.sarvam import sarvam_client


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def h(client):
    r = client.post("/api/auth/register", json={"username": f"cit_{uuid.uuid4().hex[:8]}",
                                                "password": "Passw0rd!x", "full_name": "T"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def chat(client, h, msg, lang="en", history=None):
    r = client.post("/api/intake/chat", headers=h,
                    json={"message": msg, "language": lang, "conversation_history": history or []})
    assert r.status_code == 200, r.text
    return r.json()


def fake_model(monkeypatch, **fields):
    """Make the model return a fixed structured draft (the deterministic mock otherwise answers)."""
    base = {"category_id": "C005", "category_confidence": 0.8, "description": "x", "normalized_english": "street light",
            "taluka": None, "locality": None, "urgency": "MEDIUM", "missing_details": ["location"],
            "followup_question": "Where is it?", "language": "English", "is_ready_for_confirmation": False}
    base.update(fields)
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: json.dumps(base))


# ---------------------------------------------------------------- empty / too long / spam
@pytest.mark.parametrize("lang,frag", [("mr", "तपशील"), ("hi", "विवरण"), ("en", "more detail")])
def test_empty_input_is_answered_in_the_selected_language(client, h, lang, frag):
    for empty in ("", "   ", "\n\n"):
        t = chat(client, h, empty, lang)
        assert t["action_required"] == "ERROR" and frag in t["assistant_reply"]
        assert chat_guard.script_ok(t["assistant_reply"], lang)


def test_5000_char_input_gets_a_translated_message_not_a_422(client, h):
    t = chat(client, h, "पाणी " * 1000, "mr")
    assert t["action_required"] == "ERROR" and t["error_code"] == "too_long"
    assert "२०००" in t["assistant_reply"]
    t = chat(client, h, "water " * 900, "en")
    assert t["error_code"] == "too_long" and "2,000" in t["assistant_reply"]


def test_exactly_2000_chars_is_accepted(client, h):
    t = chat(client, h, ("street light broken " * 100)[:2000], "en")
    assert t["action_required"] != "ERROR"


def test_repeated_message_is_nudged_not_processed_again(client, h):
    msg = "Streetlight broken near the bus stand"
    hist = [{"role": "user", "content": msg}, {"role": "assistant", "content": "Where?"}] * 2
    t = chat(client, h, msg, "en", hist)
    assert t["error_code"] == "repeat" and "something new" in t["assistant_reply"]
    t = chat(client, h, msg, "mr", hist)
    assert chat_guard.script_ok(t["assistant_reply"], "mr")


def test_symbols_only_is_rejected_in_language(client, h):
    t = chat(client, h, "12345 !!!! 6789", "hi")
    assert t["error_code"] == "no_words" and chat_guard.script_ok(t["assistant_reply"], "hi")


# ---------------------------------------------------------------- language and script
def test_wrong_language_model_reply_is_replaced_by_the_selected_language(client, h, monkeypatch):
    fake_model(monkeypatch, followup_question="Please tell me the taluka and locality?", language="Marathi")
    t = chat(client, h, "रस्त्यावरचा दिवा बंद आहे", "mr")
    assert t["reply_language"] == "mr" and chat_guard.script_ok(t["assistant_reply"], "mr")
    assert "?" in t["assistant_reply"] or "कुठे" in t["assistant_reply"]


def test_english_interface_never_gets_devanagari_back_for_latin_input(client, h, monkeypatch):
    fake_model(monkeypatch, followup_question="कृपया ठिकाण सांगा?")
    t = chat(client, h, "street light is broken", "en")
    assert chat_guard.script_ok(t["assistant_reply"], "en") and t["reply_language"] == "en"


def test_mixed_script_message_uses_the_interface_language(client, h, monkeypatch):
    fake_model(monkeypatch, followup_question="Where is it?")
    assert chat_guard.resolve_reply_lang("mr", "पाणी नाही near Vazirabad bus stand") == "mr"
    assert chat_guard.resolve_reply_lang("hi", "street light बंद है near station road") == "hi"
    t = chat(client, h, "पाणी नाही near Vazirabad bus stand", "mr")
    assert t["reply_language"] == "mr" and chat_guard.script_ok(t["assistant_reply"], "mr")


def test_clear_devanagari_turn_is_mirrored_when_interface_is_english():
    assert chat_guard.resolve_reply_lang("en", "रस्त्यावर खड्डे आहेत आणि पाणी साचले") == "mr"
    assert chat_guard.resolve_reply_lang("en", "सड़क पर गड्ढा है") == "hi"
    assert chat_guard.resolve_reply_lang("mr", "road has potholes") == "mr"      # Latin text: interface wins


def test_only_one_question_is_asked_at_a_time(client, h, monkeypatch):
    fake_model(monkeypatch, followup_question="Where is it? Since when? Is anyone hurt?")
    t = chat(client, h, "street light is broken", "en")
    assert t["assistant_reply"].count("?") == 1


# ---------------------------------------------------------------- sensitive messages
@pytest.mark.parametrize("lang,msg", [
    ("en", "Boys tease the girls near the bus stand every evening and pass obscene comments"),
    ("mr", "बस थांब्याजवळ टवाळखोर मुले मुलींची छेड काढतात आणि पाठलाग करून त्रास देतात"),
    ("hi", "बस स्टैंड के पास लड़के रोज शाम को लड़कियों को छेड़ते हैं और फब्तियां कसते हैं"),
])
def test_sensitive_message_gets_calm_officer_review_reply(client, h, lang, msg):
    t = chat(client, h, msg, lang)
    r = t["assistant_reply"]
    assert r == chat_guard.M["sensitive"][lang]
    assert not chat_guard._SENSITIVE_ASK.search(r)                       # never asks for Aadhaar/OTP/bank/password
    assert not any(w in r.lower() for w in ("resolved", "will be fixed", "within", "guarantee"))


def test_a_model_reply_that_asks_for_aadhaar_or_otp_is_never_shown(client, h, monkeypatch):
    fake_model(monkeypatch, followup_question="Please send your Aadhaar number and the OTP?")
    t = chat(client, h, "street light is broken near my house", "en")
    assert "aadhaar" not in t["assistant_reply"].lower() and "otp" not in t["assistant_reply"].lower()


# ---------------------------------------------------------------- AI failure / filing without AI
def test_model_exception_gives_ai_unavailable_signal_not_a_500(client, h, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model down")
    monkeypatch.setattr(sarvam_client, "chat_completion", boom)
    t = chat(client, h, "street light is broken near station road", "hi")
    assert t["action_required"] == "AI_UNAVAILABLE" and chat_guard.script_ok(t["assistant_reply"], "hi")


def test_filing_works_with_no_ai_at_all(client, h, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model down")
    monkeypatch.setattr(sarvam_client, "chat_completion", boom)
    monkeypatch.setattr(intake_agent.sarvam, "chat_completion", boom)
    r = client.post("/api/grievances/submit", headers=h, data={
        "description": "Streetlight broken pole lamp bulb dark", "taluka": "Nanded", "locality": "Vazirabad",
        "language": "English", "idempotency_key": uuid.uuid4().hex})
    assert r.status_code == 200, r.text
    assert r.json()["reference_no"].startswith("GRV-")                    # from the database, not invented


# ---------------------------------------------------------------- duplicate complaint (idempotent filing)
def test_same_idempotency_key_files_once(client, h):
    key = uuid.uuid4().hex
    data = {"description": "Garbage not collected for a week on Station Road", "taluka": "Nanded",
            "locality": "Station Road", "language": "English", "idempotency_key": key}
    a = client.post("/api/grievances/submit", headers=h, data=data).json()
    b = client.post("/api/grievances/submit", headers=h, data=data).json()
    assert a["reference_no"] == b["reference_no"]
    lst = client.get("/api/my/grievances?limit=100", headers=h).json()["items"]
    assert [g["reference_no"] for g in lst].count(a["reference_no"]) == 1
