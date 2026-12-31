"""
Fact-checker for tools marked citizen_facing (R5). Defence in depth: fixed templates are the primary control.

A text passes only if ALL of these hold:
  * it is a non-empty string with no link;
  * it contains no promise wording (English, Hindi, Marathi: list below, extend it, never loosen it);
  * every reference number in it (like GRV-2026-AB12CD) is present in case.facts;
  * every ISO date in it is present in case.facts;
  * every other number (Latin or Devanagari digits) is a number that appears in case.facts.
"""
from __future__ import annotations

import re
from typing import Any, Dict

_DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")

PROMISE_WORDS = (
    # English
    "tomorrow", "tonight", "within", "guarantee", "promise", "assure", "definitely", "certainly", "for sure",
    "immediately", "right away", "by end of day",
    # Hindi
    "कल", "गारंटी", "वादा", "भरोसा", "निश्चित", "अवश्य", "तुरंत", "के भीतर", "के अंदर",
    # Marathi
    "उद्या", "हमी", "वचन", "नक्कीच", "लगेच", "च्या आत",
)
_REF = re.compile(r"\b[A-Z]{2,}-[A-Z0-9][A-Z0-9-]{2,}\b")
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_NUM = re.compile(r"\d+")


def has_promise_wording(text: str) -> bool:
    low = text.lower()
    return any(p in low for p in PROMISE_WORDS)


def check(text: Any, facts: Dict[str, Any]) -> bool:
    if not isinstance(text, str) or not text.strip():
        return False
    low = text.lower()
    if "http" in low or "www." in low:
        return False
    if has_promise_wording(text):
        return False
    blob = " ".join(str(v) for v in (facts or {}).values()).translate(_DEVANAGARI)
    norm = text.translate(_DEVANAGARI)
    for ref in _REF.findall(norm):
        if ref not in blob:
            return False
    norm = _REF.sub(" ", norm)
    for d in _ISO.findall(norm):
        if d not in blob:
            return False
    norm = _ISO.sub(" ", norm)
    allowed = set(_NUM.findall(blob))
    return all(n in allowed for n in _NUM.findall(norm))
