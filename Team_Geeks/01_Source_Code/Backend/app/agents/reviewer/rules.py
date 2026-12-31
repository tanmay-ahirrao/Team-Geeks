"""Code picks the doubtful cases. Unknown factors alone are not doubt."""
import json
import re

from app.agents.assessor.models import AgAssessment
from app.services import urgency

LOW_CONFIDENCE_BELOW = 0.50
_LATIN = re.compile(
    r"\b(fire|sparks?|sparking|shock\w*|electrocut\w*|injur\w*|hurt|accidents?|collaps\w*|fell down|fallen|"
    r"open manhole|live wire|exposed wire|gas leak\w*|drown\w*|bitten|dog bite|died|death|danger\w*|"
    r"aag|current lag\w*|apghat|durghatna|khatra|dhoka|jakhmi|ghayal|maut)\b", re.IGNORECASE)
# Devanagari: \b does not work with vowel signs, so compare whole words or word beginnings.
_WORDS = {"आग", "आगी", "आगीचा", "आगीची"}
_STEMS = ("करंट", "शॉक", "अपघात", "दुर्घटन", "खतर", "धोक", "जखमी", "घायल", "मृत्यू", "मौत", "कोसळ", "बुड")
_SPLIT = re.compile(r"[\s.,;:!?।'\"()\-/]+")


def danger_words(text: str) -> bool:
    if _LATIN.search(text or ""):
        return True
    return any(w in _WORDS or w.startswith(_STEMS) for w in _SPLIT.split(text or ""))


def safety_codes(g, text: str) -> list:
    codes = []
    if urgency.SAFETY_DOUBT in (g.review_reason or "").split(","):
        codes.append(urgency.SAFETY_DOUBT)
    if urgency.rank(g.priority) <= urgency.rank("L3") and danger_words(text):
        codes.append(urgency.DANGER_WORD)
    return codes


def assessment_row(db, ref: str, input_id: str):
    return db.query(AgAssessment).filter_by(reference_no=ref, input_id=input_id).first()


def score_codes(db, g, input_id: str) -> list:
    codes, scores = [], urgency.known_factors(json.loads(g.factor_scores or "{}"))
    conflict = scores.get("danger", 0) >= 30 and urgency.rank(g.priority) < urgency.rank("L4")
    seen = {}
    for row in db.query(AgAssessment).filter_by(reference_no=g.reference_no):
        for name, item in json.loads(row.factors_json).items():
            seen.setdefault(name, []).append(item["points"])
    conflict = conflict or any(max(v) - min(v) >= urgency.FACTORS[k] / 2 for k, v in seen.items())
    if conflict:
        codes.append(urgency.CONFLICT)
    if input_id.startswith("answer:") and (g.urgency_confidence or 0) < LOW_CONFIDENCE_BELOW:
        codes.append(urgency.LOW_CONF)
    return codes
