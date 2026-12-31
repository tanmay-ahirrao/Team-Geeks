"""Fixed text. Slots hold only reference_no and status. Marathi/Hindi need native review."""
from __future__ import annotations

_STATUS = {
    "en": {"RESOLVED": "marked resolved", "DISPUTED_REOPENED": "reopened after your feedback"},
    "hi": {"RESOLVED": "निवारण दर्ज", "DISPUTED_REOPENED": "आपकी प्रतिक्रिया के बाद दोबारा खुली"},
    "mr": {"RESOLVED": "निवारण नोंदवलेले", "DISPUTED_REOPENED": "तुमच्या अभिप्रायानंतर पुन्हा उघडलेली"},
}
_OPEN = {"en": "open", "hi": "खुली", "mr": "खुली"}
_HEAD = {
    "en": "Dear citizen,\nRegarding your complaint {ref}. Current status: {status}.",
    "hi": "प्रिय नागरिक,\nआपकी शिकायत {ref} के संबंध में। वर्तमान स्थिति: {status}।",
    "mr": "प्रिय नागरिक,\nआपल्या तक्रारी {ref} बाबत. सध्याची स्थिती: {status}.",
}
_DEFAULT_BODY = {
    "en": "Your complaint is on record with the concerned department.",
    "hi": "आपकी शिकायत संबंधित विभाग के पास दर्ज है।",
    "mr": "आपली तक्रार संबंधित विभागाकडे नोंदलेली आहे.",
}
_SENSITIVE_BODY = {
    "en": "Your matter is being handled confidentially.",
    "hi": "आपके मामले पर गोपनीय रूप से कार्यवाही की जा रही है।",
    "mr": "आपल्या प्रकरणावर गोपनीयपणे कार्यवाही केली जात आहे.",
}
_SIGN = {"en": "Regards,\nGrievance Cell", "hi": "सादर,\nशिकायत निवारण कक्ष",
         "mr": "आपला,\nतक्रार निवारण कक्ष"}


def language_of(value: str) -> str:
    return value if value in _HEAD else "en"


def draft(reference_no: str, status: str, language: str, sensitive: bool, body: str = "") -> str:
    lang = language_of(language)
    label = _STATUS[lang].get(status)
    if label is None:
        label = status if status == "RESOLVED" else _OPEN[lang]
    middle = _SENSITIVE_BODY[lang] if sensitive else (body or _DEFAULT_BODY[lang])
    return "\n\n".join((_HEAD[lang].format(ref=reference_no, status=label), middle, _SIGN[lang]))


# Next steps: the model may only pick a code; the words are fixed here.
STEPS = {
    "review_overdue": "The due date has passed. Review the case and record an update.",
    "review_dispute": "The citizen disputed the resolution. Review the earlier action.",
    "record_update": "Record a progress update on the case.",
    "verify_on_site": "Confirm the problem on site before replying.",
    "reply_citizen": "Review the draft reply and send it if correct.",
    "confidential_review": "Follow the confidential handling procedure.",
}
