"""Gate for model-written text. Stricter than R5: the model body may hold no figures at all,
because every fact already sits in the fixed template around it. Word lists are best effort."""
from __future__ import annotations

import unicodedata

PROMISE_TOKENS = frozenset("""
tomorrow within guarantee guaranteed soon shortly promise promised assure assured today tonight
कल उद्या आत आतमध्ये भीतर अंदर तक पर्यंत आज
""".split())
PROMISE_STEMS = ("गारंटी", "गॅरंटी", "हमी", "वादा", "जल्द", "शीघ्र", "लवकर", "आश्वासन", "आश्वस्त",
                 "उद्यापर्यंत")
PROMISE_PHRASES = ("will be", "we will", "we'll", "will get", "shall ", "going to be")
NUMBER_WORDS = frozenset("""
two three four five six seven eight nine ten twenty thirty hundred
monday tuesday wednesday thursday friday saturday sunday week weeks month months
january february march april june july august september october november december
तीन चार पाँच पांच सात आठ नौ दस दोन पाच सहा नऊ दहा
सोमवार मंगलवार मंगळवार बुधवार गुरुवार शुक्रवार शनिवार रविवार हफ्ते सप्ताह आठवडा आठवड्यात महीने महिना महिन्यात
""".split())
DONE_STEMS = ("resolved", "has been fixed", "completed", "closed", "सोडव", "निवारण झाल",
              "हल कर दि", "हल हो", "समाधान हो", "पूर्ण झाल", "पूरा हो")


def _tokens(text: str) -> list:
    """Split on anything that is not a letter, combining mark or digit (\\b breaks Devanagari)."""
    return "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split()


def _script_ok(text: str, language: str) -> bool:
    letters = [c for c in text if unicodedata.category(c)[0] == "L"]
    if not letters:
        return False
    deva = sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters)
    return deva >= 0.8 if language in ("mr", "hi") else deva == 0


def body_problem(body: str, language: str, status: str) -> str:
    """'' when the body is acceptable, else a short code."""
    body = unicodedata.normalize("NFC", body).strip()
    if not body or len(body) > 600:
        return "length"
    if any(unicodedata.category(c)[0] == "N" for c in body):
        return "number"
    low = body.lower()
    tokens = set(_tokens(low))
    if tokens & NUMBER_WORDS:
        return "number_word"
    if (tokens & PROMISE_TOKENS or any(s in low for s in PROMISE_STEMS)
            or any(p in low for p in PROMISE_PHRASES)):
        return "promise"
    if status != "RESOLVED" and any(s in low for s in DONE_STEMS):
        return "false_status"
    if "http" in low or "www." in low or "@" in low:
        return "link"
    return "" if _script_ok(body, language) else "language"
