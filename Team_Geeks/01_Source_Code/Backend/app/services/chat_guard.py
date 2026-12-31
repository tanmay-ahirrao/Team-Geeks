"""
Chatbot reliability rules (Part C). Pure code, no model.

 * reply language: the selected interface language is the default; a turn written clearly in another
   supported script is mirrored; mixed-script turns get the interface language
 * the reply script must match the reply language, otherwise a fixed translated sentence is used
 * sensitive-looking messages get one calm translated message: a human officer will review, no promised outcome,
   and nothing in a reply may ever ask for Aadhaar, OTP, passwords or bank details
 * one question at a time; empty, too long and repeated messages are answered in the citizen's language
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.services.normalizer import detect_language

LANGS = ("mr", "hi", "en")
NAME = {"mr": "Marathi", "hi": "Hindi", "en": "English"}
MAX_MESSAGE_CHARS = 2000
REPEAT_LIMIT = 2          # the same message may be sent twice; the third is answered with a nudge

M: Dict[str, Dict[str, str]] = {
    "greeting": {
        "mr": "नमस्कार! तुमची समस्या काय आहे आणि ती कुठे आहे ते सांगा.",
        "hi": "नमस्ते! अपनी समस्या और वह कहाँ है, यह बताइए।",
        "en": "Hello! Please tell me the problem and where it is.",
    },
    "use_button": {
        "mr": "तक्रार पाठवण्यासाठी वरील तपशील तपासून खात्रीचे बटण दाबा.",
        "hi": "शिकायत भेजने के लिए ऊपर का विवरण जाँचकर पुष्टि का बटन दबाएँ।",
        "en": "To file it, check the details above and press the confirm button.",
    },
    "ask_location_again": {
        "mr": "मला ठिकाण समजले नाही. कृपया गाव, परिसर किंवा खूण लिहा, उदा. वजिराबाद, बस स्थानकाजवळ.",
        "hi": "मुझे जगह समझ नहीं आई। कृपया गाँव, इलाका या पहचान लिखें, जैसे वजीराबाद, बस स्टैंड के पास।",
        "en": "I could not work out the place. Please type a village, area or landmark, for example: Vazirabad, near the bus stand.",
    },
    "type_location": {
        "mr": "ठिकाण समजले नाही. खालील ठिकाणाच्या रकान्यात ते लिहा आणि खात्री करा.",
        "hi": "जगह समझ नहीं आई। नीचे स्थान वाले खाने में लिखकर पुष्टि करें।",
        "en": "I could not work out the place. Please type it in the location box below, then confirm.",
    },
    "too_short": {
        "mr": "कृपया तुमच्या समस्येबद्दल थोडे अधिक तपशील लिहा.",
        "hi": "कृपया अपनी समस्या के बारे में थोड़ा और विवरण लिखें।",
        "en": "Please add a little more detail about your issue.",
    },
    "no_words": {
        "mr": "कृपया फक्त आकडे किंवा चिन्हे नव्हे, शब्दांत समस्या सांगा.",
        "hi": "कृपया केवल अंक या चिह्न नहीं, शब्दों में समस्या बताइए।",
        "en": "Please describe the problem in words, not only numbers or symbols.",
    },
    "too_long": {
        "mr": "संदेश खूप मोठा आहे (कमाल २००० अक्षरे). कृपया थोडक्यात लिहा; तुमचा मजकूर जसा आहे तसाच राहील.",
        "hi": "संदेश बहुत लंबा है (अधिकतम २००० अक्षर)। कृपया संक्षेप में लिखें; आपका पाठ जैसा है वैसा ही रहेगा।",
        "en": "That message is too long (maximum 2,000 characters). Please shorten it; your text has not been changed.",
    },
    "repeat": {
        "mr": "हा संदेश आम्हाला आधीच मिळाला आहे. कृपया नवीन तपशील जोडा, उदा. ठिकाण किंवा किती दिवसांपासून.",
        "hi": "यह संदेश हमें पहले ही मिल चुका है। कृपया नया विवरण जोड़ें, जैसे स्थान या कब से।",
        "en": "We already have this message. Please add something new, such as the place or how long it has lasted.",
    },
    "ask_location": {
        "mr": "ही समस्या नेमकी कुठे आहे? (गाव/परिसर/खूण)",
        "hi": "यह समस्या ठीक कहाँ है? (गाँव/इलाका/पहचान)",
        "en": "Where exactly is this problem? (village, area, landmark)",
    },
    "ask_more": {
        "mr": "कृपया समस्येबद्दल थोडे अधिक सांगा.",
        "hi": "कृपया समस्या के बारे में थोड़ा और बताइए।",
        "en": "Please tell us a little more about the problem.",
    },
    "sensitive": {
        "mr": "तुम्ही सांगितलेल्या गोष्टीची आम्ही गंभीर दखल घेतो. ही तक्रार एका अधिकाऱ्याकडून पाहिली जाईल. "
              "कृपया खालील तपशील तपासून खात्री करा.",
        "hi": "आपने जो बताया उसे हम गंभीरता से लेते हैं। इस शिकायत को एक अधिकारी देखेंगे। "
              "कृपया नीचे दिया विवरण जाँचकर पुष्टि करें।",
        "en": "We take what you have shared seriously. A human officer will review this complaint. "
              "Please check the details below and confirm.",
    },
    "ai_down": {
        "mr": "क्षमस्व, सहाय्यक सध्या उत्तर देऊ शकत नाही. तुम्ही लिहिलेला मजकूर सुरक्षित आहे. कृपया जलद फॉर्मने तक्रार नोंदवा; तो सहाय्यकाशिवायही चालतो.",
        "hi": "क्षमा करें, सहायक अभी जवाब नहीं दे पा रहा। आपका लिखा हुआ पाठ सुरक्षित है। कृपया त्वरित फॉर्म से शिकायत दर्ज करें; वह सहायक के बिना भी काम करता है।",
        "en": "Sorry, the assistant can't reply right now. What you typed is saved. Please use the Quick form to file your complaint; it works without the assistant.",
    },
}

_SENSITIVE_ASK = re.compile(
    r"aadhaar|aadhar|\botp\b|password|passcode|\bcvv\b|\bpin number\b|bank|account number|card number|"
    r"आधार|ओटीपी|पासवर्ड|बँक|बैंक|खाते क्रमांक|खाता संख्या|कार्ड", re.I)


def _letters(text: str):
    dev = sum(1 for c in text if "\u0900" <= c <= "\u097F" and c.isalpha())
    lat = sum(1 for c in text if c.isascii() and c.isalpha())
    return dev, lat


def script_ok(text: str, lang: str) -> bool:
    """Does the reply use the script that belongs to `lang`? Latin names and reference numbers are tolerated."""
    dev, lat = _letters(text)
    if dev + lat == 0:
        return True
    share = dev / (dev + lat)
    return share <= 0.10 if lang == "en" else share >= 0.50


def resolve_reply_lang(interface: Optional[str], text: str) -> str:
    iface = interface if interface in LANGS else None
    dev, lat = _letters(text or "")
    tot = dev + lat
    mixed = tot > 0 and min(dev, lat) / tot > 0.15
    if iface is None:
        return {"Marathi": "mr", "Hindi": "hi"}.get(detect_language(text or ""), "en")
    if mixed or tot == 0:
        return iface
    if dev > lat:                                  # clearly Devanagari: mirror, keep Hindi/Marathi apart
        guess = {"Marathi": "mr", "Hindi": "hi"}.get(detect_language(text), None)
        if iface in ("mr", "hi"):
            return guess or iface
        return guess or "mr"
    return iface                                   # Latin text (English or romanised): interface language


_GREETING = re.compile(r"^(?:hi+|hey+|hello+|namaste|namaskar|good (?:morning|afternoon|evening)|नमस्ते|नमस्कार)(?: (?:sir|madam))?[\s!.,।]*$", re.I)
_YES = re.compile(r"^(?:yes|yeah|ok|okay|confirm|हो|होय|हाँ|हां|ठीक है|ठीक आहे)[\s!.,।]*$", re.I)


def small_talk(message: str) -> Optional[str]:
    """'greeting' or 'use_button' for a message that carries no complaint, else None."""
    m = (message or "").strip()
    return "greeting" if _GREETING.match(m) else "use_button" if _YES.match(m) else None


def stop_repeating(turn: Dict[str, Any], history: List[Dict[str, Any]], lang: str) -> Dict[str, Any]:
    """Never ask for the place in the same words twice, and after two questions let the citizen type it."""
    d = turn.get("draft") or {}
    if (turn.get("action_required") != "FOLLOWUP" or d.get("is_multi_issue")
            or not set(d.get("missing_details") or []) <= {"location"}):
        return turn
    said = sum(1 for h in history if h.get("role") == "user" and not small_talk(str(h.get("content", ""))))
    if said >= 2:
        turn["action_required"], turn["assistant_reply"] = "CONFIRMATION", M["type_location"][lang]
        d["missing_details"], d["followup_question"], d["is_ready_for_confirmation"] = [], None, True
    elif any(h.get("role") == "assistant" and h.get("content") == turn.get("assistant_reply") for h in history):
        turn["assistant_reply"] = M["ask_location_again"][lang]
    return turn


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def precheck(message: str, history: List[Dict[str, Any]], lang: str) -> Optional[Dict[str, Any]]:
    """Return an ERROR turn (in `lang`) for empty / symbol-only / too long / spammed input, else None."""
    m = (message or "").strip()
    err = None
    if small_talk(m):
        err = small_talk(m)
    elif len(m) > MAX_MESSAGE_CHARS:
        err = "too_long"
    elif len(m) < 5:
        err = "too_short"
    elif sum(1 for c in m if c.isalpha()) < 3:
        err = "no_words"
    else:
        same = sum(1 for h in history if h.get("role") == "user" and _norm(str(h.get("content", ""))) == _norm(m))
        if same >= REPEAT_LIMIT:
            err = "repeat"
    if not err:
        return None
    return {"draft": None, "assistant_reply": M[err][lang], "action_required": "ERROR",
            "reply_language": lang, "error_code": err}


def one_question(reply: str) -> str:
    """Keep only the first question when a reply asks several."""
    if len(re.findall(r"[?？]", reply)) <= 1:
        return reply
    m = re.search(r"[^?？\n]*[?？]", reply)
    return m.group(0).strip() if m else reply


def ai_unavailable_turn(lang: str) -> Dict[str, Any]:
    return {"draft": None, "assistant_reply": M["ai_down"][lang], "action_required": "AI_UNAVAILABLE",
            "reply_language": lang, "ai_mode": "unavailable"}


def localize_turn(turn: Dict[str, Any], lang: str, sensitive: bool) -> Dict[str, Any]:
    """Make the reply obey the language, script, safety and one-question rules."""
    from app.services.intake_agent import build_confirmation_reply
    if not turn:
        return turn
    reply = str(turn.get("assistant_reply") or "")
    action = turn.get("action_required")
    d = turn.get("draft") or {}
    if action == "CONFIRMATION" and sensitive:
        reply = M["sensitive"][lang]                                  # calm, no outcome promised
    elif _SENSITIVE_ASK.search(reply) or not script_ok(reply, lang):
        if action == "CONFIRMATION":
            reply = build_confirmation_reply(NAME[lang], d.get("description"), d.get("locality"),
                                             d.get("taluka"), d.get("urgency"))
        elif "location" in (d.get("missing_details") or ["location"]):
            reply = M["ask_location"][lang]
        else:
            reply = M["ask_more"][lang]
    elif action == "FOLLOWUP":
        reply = one_question(reply)
    turn["assistant_reply"] = reply
    turn["reply_language"] = lang
    return turn
