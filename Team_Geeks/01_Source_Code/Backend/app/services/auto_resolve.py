"""The one narrow auto-resolve: a routine question, "which department handles X / how long does it take".

It answers only from the Category Master and the department directory. No model is used.
It never says anything was repaired, and it creates no work order.

Recognising the question is a CLOSED vocabulary: every word must be a known question word or a name of the
category's service. A word outside the list ("broken", "not", "since", "my", "please fix") means an officer
handles the complaint as usual. It errs towards refusing; widen it only with tests.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.track_b_settings import flags
from app.db.models import Attachment, AuditLog, Category, Department, Grievance
from app.services.clustering import detect_secondary_department
from app.services.category_flags import is_sensitive_category
from app.services.policy_gate import PolicyGateDecision

RULE_ID = "RULE_07_INFORMATION_AUTO_RESOLVE"
AUDIT_ACTION = "auto_resolve_information"


def _words(s: str) -> frozenset:
    return frozenset(unicodedata.normalize("NFC", s).split())


# Names of the service only. No words for a fault state.
TOPICS = {
    "C001": _words("road roads pothole potholes damaged सड़क गड्ढा गड्ढे रस्ता रस्त्याच्या खड्डे खड्ड्यांच्या"),
    "C003": _words("water pipeline pipe leak leakage पानी पाइप पाइपलाइन लीकेज पाणी पाईप पाईपलाईन गळती"),
    "C006": _words("waste garbage collection कचरा संग्रह संकलन"),
    "C009": _words("street light lights streetlight streetlights स्ट्रीट लाइट लाईट पथदिवे पथदिव्यांच्या"),
    "C013": _words("certificate certificates record records प्रमाणपत्र प्रमाणपत्राच्या दाखला दाखल्याच्या"),
    "C014": _words("land record records correction भूमि जमीन रिकॉर्ड सुधार नोंद दुरुस्ती"),
    "C019": _words("welfare scheme application कल्याण योजना आवेदन अर्ज"),
    "C021": _words("bus stop public transport facility बस स्टॉप थांबा"),
    "C025": _words("ration shop राशन दुकान रेशन दुकानाच्या"),
}

_EN_WORDS = _words(
    "which who what how long many days time limit department office handles handle deals with looks after is are a an "
    "and of for to do does it take takes complaint complaints service services about related resolve repair target "
    "please can could you tell me i want would like know thank thanks")
_EN_START = re.compile(
    r"^(please )?((can|could) you )?(please )?(tell me |i (want|would like) to know )?(which|who|what|how long|how many)\b")
_EN_DEPT = re.compile(r"\b(which|what) (department|office)\b|\bwho (handles|deals with|looks after)\b")
_EN_TIME = re.compile(r"\bhow long\b|\bhow many days\b|\btime limit\b|\btarget time\b")

_DEV_WORDS = _words(
    "कौन कौनसा सा सी विभाग कार्यालय देखता देखती है हैं संभालता करता की के का को से लिए शिकायत शिकायतें किस कितने "
    "कितना दिन समय लगता लगते लगेंगे कृपया बताइए बताएं बताओ और होता "
    "कोणता कोणते विभाग कार्यालय पाहतो पाहते बघतो हाताळतो किती दिवस वेळ लागतात लागतो लागेल तक्रार तक्रारी "
    "तक्रारीसाठी तक्रारींसाठी साठी आणि सांगा")
_DEV_COMPLAINT = _words("शिकायत शिकायतें तक्रार तक्रारी तक्रारीसाठी तक्रारींसाठी")
_DEV_DEPT = re.compile(r"(कौन ?सा|कौन सी|किस|कोणता|कोणते) (विभाग|कार्यालय)|कौन (विभाग|कार्यालय)")
_DEV_TIME = re.compile(r"(कितने|कितना) (दिन|समय)|किती (दिवस|वेळ)")

_WHOLE = re.compile(r"[a-z\u0900-\u0963\u0971-\u097f\s?.!।]+")


def is_information_request(text: str, category_id: str) -> bool:
    """True only when every sentence asks for the department or the time limit, about this category's service."""
    t = unicodedata.normalize("NFC", text or "").strip().lower()
    topics = TOPICS.get(category_id)
    if not topics or not t or len(t) > 200 or not _WHOLE.fullmatch(t):
        return False
    sentences = [s.split() for s in re.split(r"[?.!।]+", t) if s.strip()]
    if not sentences or len(sentences) > 2:
        return False
    words = [w for s in sentences for w in s]
    english = all(w.isascii() for w in words)
    if not english and any(w.isascii() for w in words):
        return False
    allowed = topics | (_EN_WORDS if english else _DEV_WORDS)
    if any(w not in allowed for w in words) or not any(w in topics for w in words):
        return False
    if english:
        return all(_EN_START.search(s) and (_EN_DEPT.search(s) or _EN_TIME.search(s))
                   for s in (" ".join(x) for x in sentences))
    if not any(w in _DEV_COMPLAINT for w in words):
        return False
    for s in sentences:
        if any(a in topics and b in ("है", "हैं") for a, b in zip(s, s[1:])):   # "लीकेज है" states a fault
            return False
        joined = " ".join(s)
        if not (_DEV_DEPT.search(joined) or _DEV_TIME.search(joined)):
            return False
    return True


def is_question_only(text: str) -> bool:
    """A plain question about a service (department or time limit), in any covered category. Not a problem report."""
    return any(is_information_request(text, category_id) for category_id in TOPICS)


@dataclass
class AutoResolveDecision:
    approved: bool
    code: str
    reason: str
    department_name: str = ""


def _no(code: str, reason: str) -> AutoResolveDecision:
    return AutoResolveDecision(False, code, reason)


def already_answered(db: Session, reference_no: str) -> bool:
    return db.query(AuditLog.id).filter(AuditLog.affected_record == reference_no,
                                        AuditLog.tool_action == AUDIT_ACTION).first() is not None


def decide(grievance: Grievance, category: Optional[Category], decision: PolicyGateDecision, db: Session,
           sensitive: bool) -> AutoResolveDecision:
    """Every condition must pass. The first one that fails is the recorded reason."""
    if not flags.AUTO_RESOLVE_INFO_ENABLED:
        return _no("switched_off", "Automatic information replies are switched off.")
    if category is None:
        return _no("no_category", "The category is unknown.")
    if sensitive or decision.verdict == "SENSITIVE_HOLD" or category.sensitive:
        return _no("sensitive", "The case or its category is sensitive.")
    if category.identity_hiding or grievance.identity_mask or decision.identity_mask:
        return _no("identity_hidden", "The case hides the citizen's identity.")
    if not category.auto_resolution_allowed:
        return _no("not_allowed", "The category does not allow automatic resolution.")
    if decision.confidence < settings.AUTO_HANDLE_CONFIDENCE_THRESHOLD:
        return _no("low_confidence", f"Confidence {decision.confidence:.2f} is below "
                                     f"{settings.AUTO_HANDLE_CONFIDENCE_THRESHOLD:.2f}.")
    if decision.verdict != "AUTO_HANDLE":
        return _no("policy_gate", f"The policy gate asked for review ({decision.rule_id}).")
    if grievance.status != "RECEIVED":
        return _no("not_new", "Only a newly received case can be answered automatically.")
    if (grievance.citizen_flagged_recurring or grievance.asset_number
            or db.query(Attachment.id).filter(Attachment.grievance_id == grievance.reference_no).first()):
        return _no("fault_evidence", "A photo, asset number or repeat claim points to a fault on the ground.")
    if not is_information_request(grievance.raw_text, category.category_id):
        return _no("not_information_request", "The text is not a plain question about department or time limit.")
    if detect_secondary_department(grievance.normalized_text or grievance.raw_text,
                                   category.responsible_department_id):
        return _no("two_departments", "The question touches more than one department.")
    dept = db.get(Department, category.responsible_department_id)
    if dept is None or not category.sla_days:
        return _no("no_approved_data", "No approved department or time limit is on file.")
    return AutoResolveDecision(True, "approved", "Routine information request answered from the Category Master "
                               "and department directory. No physical work was ordered or marked as done.",
                               dept.department_name)


_ANSWER = {
    "en": "Answer for {ref}: {topic} complaints are handled by the {dept}. The target time is {days} day(s). "
          "This is an automatic information reply: no work has been ordered and nothing has been marked as repaired. "
          "If this does not answer you, or something needs fixing, dispute this case on the portal to reopen it.",
    "mr": "{ref} साठी उत्तर: {topic} संबंधी तक्रारी {dept} हाताळतो. अपेक्षित कालावधी {days} दिवस आहे. "
          "हे फक्त माहितीचे स्वयंचलित उत्तर आहे: कोणतेही काम सांगितलेले नाही आणि काहीही दुरुस्त झाल्याचे नोंदवलेले नाही. "
          "उत्तर पुरेसे नसेल किंवा दुरुस्ती हवी असेल, तर पोर्टलवर ही तक्रार विवादित करून पुन्हा उघडा.",
    "hi": "{ref} के लिए उत्तर: {topic} संबंधी शिकायतें {dept} देखता है। निर्धारित समय {days} दिन है। "
          "यह केवल जानकारी का स्वचालित उत्तर है: कोई काम नहीं सौंपा गया है और कुछ भी ठीक हुआ दर्ज नहीं किया गया है। "
          "यदि उत्तर पर्याप्त न हो या मरम्मत चाहिए, तो पोर्टल पर इस शिकायत पर आपत्ति दर्ज करके इसे दोबारा खोलें।",
}


def answer_text(grievance: Grievance, category: Category, department_name: str) -> str:
    lang = (grievance.language or "").strip().lower()
    code = "mr" if lang == "mr" or "marathi" in lang else "hi" if lang == "hi" or "hindi" in lang else "en"
    return _ANSWER[code].format(ref=grievance.reference_no, topic=category.subcategory, dept=department_name,
                                days=category.sla_days)
