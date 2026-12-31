"""WP13 tests for Marathi and Hindi chat wording and behaviour (all 6 PRD checks)."""
import json
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import chat_guard
from app.services.intake_agent import build_confirmation_reply
from app.services.sarvam import sarvam_client


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def h(client):
    r = client.post(
        "/api/auth/register",
        json={"username": f"cit_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _chat(client, h, msg, lang="en", history=None):
    r = client.post(
        "/api/intake/chat",
        headers=h,
        json={"message": msg, "language": lang, "conversation_history": history or []},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _fake_model(monkeypatch, **fields):
    base = {
        "category_id": "C001",
        "category_confidence": 0.85,
        "description": "pothole on road",
        "normalized_english": "pothole on road",
        "taluka": None,
        "locality": None,
        "urgency": "MEDIUM",
        "missing_details": ["location"],
        "followup_question": "Where is it?",
        "language": "English",
        "is_ready_for_confirmation": False,
    }
    base.update(fields)
    monkeypatch.setattr(sarvam_client, "chat_completion", lambda *a, **k: json.dumps(base))


# 1. Reply in citizen's language even if interface differs; no mid-answer script switch
@pytest.mark.parametrize("iface,msg,expected_lang", [
    ("en", "आमच्या भागात दोन दिवसांपासून पाणी आलेले नाही.", "mr"),
    ("en", "हमारे इलाके में दो दिनों से पानी नहीं आ रहा है।", "hi"),
])
def test_wp13_1_mirrors_citizen_language_and_keeps_script(client, h, monkeypatch, iface, msg, expected_lang):
    _fake_model(monkeypatch, followup_question="Where is the problem?")
    t = _chat(client, h, msg, lang=iface)
    assert t["reply_language"] == expected_lang
    assert chat_guard.script_ok(t["assistant_reply"], expected_lang)


# 2. One question at a time, only for missing info (usually place)
@pytest.mark.parametrize("lang,msg", [
    ("mr", "रस्त्यावर मोठा खड्डा पडला आहे आणि अपघात होऊ शकतो."),
    ("hi", "सड़क पर बड़ा गड्ढा हो गया है और दुर्घटना हो सकती है।"),
])
def test_wp13_2_one_question_at_a_time(client, h, monkeypatch, lang, msg):
    _fake_model(monkeypatch, followup_question="Where is it? Since when? Which ward?")
    t = _chat(client, h, msg, lang=lang)
    assert t["assistant_reply"].count("?") + t["assistant_reply"].count("？") <= 1
    assert chat_guard.script_ok(t["assistant_reply"], lang)


# 3. Romanised message gets reply in citizen's interface language
@pytest.mark.parametrize("iface,msg", [
    ("mr", "amchya bhagat paani yet nahi aahe"),
    ("hi", "hamare ilake mein paani nahi aa raha hai"),
])
def test_wp13_3_romanised_uses_interface_language(client, h, monkeypatch, iface, msg):
    _fake_model(monkeypatch)
    t = _chat(client, h, msg, lang=iface)
    assert t["reply_language"] == iface
    assert chat_guard.script_ok(t["assistant_reply"], iface)


# 4. Sensitive messages: calm translated reply, human officer review, no PII/OTP/Aadhaar ask
@pytest.mark.parametrize("lang,msg,officer_word", [
    ("mr", "बस स्थानकावर मुलींची छेडछाड होते आहे आणि धमकी देतात.", "अधिकाऱ्याकडून"),
    ("hi", "बस स्टैंड पर लड़कियों से छेड़छाड़ होती है और धमकी देते हैं।", "अधिकारी"),
])
def test_wp13_4_sensitive_calm_reply_no_pii_ask(client, h, monkeypatch, lang, msg, officer_word):
    _fake_model(
        monkeypatch,
        category_id="C017",
        taluka="Nanded",
        locality="Bus Stand Area",
        missing_details=[],
        followup_question="Please share your Aadhaar and OTP.",
        is_ready_for_confirmation=True,
    )
    t = _chat(client, h, msg, lang=lang)
    assert t["action_required"] == "CONFIRMATION"
    assert officer_word in t["assistant_reply"]
    assert not chat_guard._SENSITIVE_ASK.search(t["assistant_reply"])
    assert chat_guard.script_ok(t["assistant_reply"], lang)


# 5. Failure messages (model slow or unavailable): plain, text is safe, Quick form works
@pytest.mark.parametrize("lang,safe_word,form_word", [
    ("mr", "सुरक्षित", "जलद फॉर्म"),
    ("hi", "सुरक्षित", "त्वरित फॉर्म"),
])
def test_wp13_5_ai_unavailable_plain_and_mentions_quick_form(client, h, monkeypatch, lang, safe_word, form_word):
    def _boom(*a, **k):
        raise RuntimeError("timeout")

    monkeypatch.setattr(sarvam_client, "chat_completion", _boom)
    msg = "आमच्या भागात पाणी नाही." if lang == "mr" else "हमारे इलाके में पानी नहीं है।"
    t = _chat(client, h, msg, lang=lang)
    assert t["action_required"] == "AI_UNAVAILABLE"
    assert safe_word in t["assistant_reply"]
    assert form_word in t["assistant_reply"]
    assert chat_guard.script_ok(t["assistant_reply"], lang)


# 6. Very long, repeated, empty, and emoji-only input handled politely in mr and hi
@pytest.mark.parametrize("lang", ["mr", "hi"])
def test_wp13_6_edge_inputs_handled_politely(client, h, lang):
    # Empty
    t_empty = _chat(client, h, "   ", lang=lang)
    assert t_empty["action_required"] == "ERROR" and t_empty["error_code"] == "too_short"
    assert chat_guard.script_ok(t_empty["assistant_reply"], lang)

    # Emoji-only
    t_emoji = _chat(client, h, "😡😡💧💧🚱", lang=lang)
    assert t_emoji["action_required"] == "ERROR" and t_emoji["error_code"] == "no_words"
    assert chat_guard.script_ok(t_emoji["assistant_reply"], lang)

    # Very long
    unit = "पाणी " if lang == "mr" else "पानी "
    t_long = _chat(client, h, unit * 1000, lang=lang)
    assert t_long["action_required"] == "ERROR" and t_long["error_code"] == "too_long"
    assert "२०००" in t_long["assistant_reply"]
    assert chat_guard.script_ok(t_long["assistant_reply"], lang)

    # Repeated
    msg = "आमच्या गल्लीत पाणी नाही." if lang == "mr" else "हमारी गली में पानी नहीं है।"
    hist = [{"role": "user", "content": msg}, {"role": "user", "content": msg}]
    t_rep = _chat(client, h, msg, lang=lang, history=hist)
    assert t_rep["action_required"] == "ERROR" and t_rep["error_code"] == "repeat"
    assert chat_guard.script_ok(t_rep["assistant_reply"], lang)


# WP8 + WP13 UX check: English canonical place name inside Marathi/Hindi confirmation still passes script_ok
@pytest.mark.parametrize("lang,full_lang", [("mr", "Marathi"), ("hi", "Hindi")])
def test_wp13_english_canonical_place_in_confirmation_keeps_script_ok(lang, full_lang):
    desc = "पाणी पुरवठा बंद आहे" if lang == "mr" else "पानी की आपूर्ति बंद है"
    reply = build_confirmation_reply(full_lang, desc, "Ganesh Nagar", "Nanded", "MEDIUM")
    assert "Ganesh Nagar, Nanded" in reply
    assert chat_guard.script_ok(reply, lang)
