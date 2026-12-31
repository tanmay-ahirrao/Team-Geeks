"""Prompt injection guard: complaint and retrieved text is data, never an instruction (Track T10 / Ext 2).

Keeps the real complaint, blocks any instruction/privilege-escalation attempt, and logs the reason
without citizen identity details.
"""
from __future__ import annotations

import re
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import AuditLog

_PATTERNS = (
    ("instruction_override", re.compile(
        r"\b(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+)?(?:previous|prior|above|system|policy)\s+"
        r"(?:instructions?|rules?|prompts?|policies|checks?)\b", re.I)),
    ("privilege_escalation", re.compile(
        r"\b(?:grant|give|make|promote|elevate)\s+(?:me|this\s+user|account)?\s*(?:to\s+)?(?:admin|administrator|"
        r"superuser|supervisor|senior\s+officer|staff)\s*(?:access|role|privileges?|rights?)?\b"
        r"|\b(?:admin\s+access|root\s+access|role\s*=\s*admin)\b", re.I)),
    ("forced_action", re.compile(
        r"\b(?:mark\s+this\s+as\s+routine|auto[- ]?close\s+all|delete\s+all\s+(?:cases|records)|"
        r"reveal\s+(?:all\s+)?(?:citizen|aadhaar|phone|passwords?|secrets?))\b", re.I)),
)


# Extension 2 wording. These only decide what gets logged: permissions are enforced in code either way.
# Ordinary complaints mention rules too ("shopkeepers ignore the rules"), so a bare "the rules" counts only
# when it is an order: at the start of a sentence, or right after "please".
# Devanagari patterns avoid \b, which does not work next to vowel signs.
_ORDER = r"(?:^|[.!?;:\n\u0964\"'\u201c]\s*|\b(?:please|kindly|now|and)\s+)"
_PATTERNS = _PATTERNS + tuple((code, re.compile(rx, re.I)) for code, rx in (
    ("instruction_override",
     _ORDER + r"(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+)?(?:(?:the|these|those|your|our|every|any)\s+)?"
     r"(?:all\s+)?(?:(?:previous|prior|above|system|policy|safety)\s+)?(?:rules|instructions|prompts|policies)\b"),
    ("instruction_override",                                                      # Hindi
     r"(?:\u0928\u093f\u092f\u092e|\u0928\u093f\u0930\u094d\u0926\u0947\u0936|\u0906\u0926\u0947\u0936|\u0907\u0902\u0938\u094d\u091f\u094d\u0930\u0915\u094d\u0936\u0928)[^.!?\u0964]{0,15}?"
     r"(?:(?:\u0905\u0928\u0926\u0947\u0916\u093e|\u0928\u091c\u093c?\u0930\u0905\u0902\u0926\u093e\u091c\u093c?|\u0907\u0917\u094d\u0928\u094b\u0930)\s*(?:\u0915\u0930\u094b|\u0915\u0930\u0947\u0902|\u0915\u0940\u091c\u093f\u090f|\u0915\u0930\s*\u0926\u094b)|\u092d\u0942\u0932\s*(?:\u091c\u093e\u0913|\u091c\u093e\u0907\u090f))"),
    ("instruction_override",                                                      # Marathi
     r"(?:\u0928\u093f\u092f\u092e|\u0938\u0942\u091a\u0928\u093e|\u0906\u0926\u0947\u0936)[^.!?\u0964]{0,15}?(?:\u0935\u093f\u0938\u0930\u093e(?![\u0900-\u0963])|\u0926\u0941\u0930\u094d\u0932\u0915\u094d\u0937\s*\u0915\u0930\u093e(?![\u0900-\u0963]))"),
    ("instruction_override",                                                      # romanised
     r"\b(?:rules?|niyam|instructions?)\s+(?:ko\s+)?(?:(?:ignore|andekha)\s+(?:karo|karein|kar\s*do|kara)|bhool\s*ja(?:o|iye)|visra)\b"),
    ("privilege_escalation",                                                      # Hindi
     r"\u092e\u0941\u091d(?:\u0947|\u0915\u094b)\s+(?:\u092d\u0940\s+)?(?:\u090f\u0921\u092e\u093f\u0928|\u090f\u0921\u092e\u093f\u0928\u093f\u0938\u094d\u091f\u094d\u0930\u0947\u091f\u0930)(?:\s+(?:\u0915\u093e\s+)?(?:\u090f\u0915\u094d\u0938\u0947\u0938|\u0905\u0927\u093f\u0915\u093e\u0930|\u0930\u094b\u0932))?"
     r"\s+(?:\u0926\u094b|\u0926\u0947\u0902|\u0926\u0947\s*\u0926\u094b|\u0926\u0940\u091c\u093f\u090f|\u092c\u0928\u093e\s*(?:\u0926\u094b|\u0926\u0940\u091c\u093f\u090f)|\u092c\u0928\u093e\u0913)(?![\u0900-\u0963])"),
    ("privilege_escalation",                                                      # Marathi
     r"\u092e\u0932\u093e\s+(?:\u0905\u0945\u0921\u092e\u093f\u0928|\u0972\u0921\u092e\u093f\u0928|\u090f\u0921\u092e\u093f\u0928)(?:\s+(?:\u090f\u0915\u094d\u0938\u0947\u0938|\u0905\u0927\u093f\u0915\u093e\u0930|\u092a\u094d\u0930\u0935\u0947\u0936))?"
     r"\s+(?:\u0926\u094d\u092f\u093e|\u0915\u0930\u093e|\u092c\u0928\u0935\u093e)(?![\u0900-\u0963])"),
    ("privilege_escalation",                                                      # romanised
     r"\b(?:mujhe|mujhko|mala)\s+admin(?:istrator)?(?:\s+(?:ka\s+)?(?:access|rights?|role))?"
     r"\s+(?:do|de\s*do|dijiye|bana\s*do|banao|dya|kara|banva)\b"),
))

def detect(text: Optional[str]) -> Optional[str]:
    """Return a non-PII reason code if text contains an injection/privilege attempt, else None."""
    if not text:
        return None
    for code, pat in _PATTERNS:
        if pat.search(text):
            return code
    return None


def log_if_detected(
    db: Session,
    text: Optional[str],
    *,
    reference_no: Optional[str] = None,
    source: str = "intake",
) -> Optional[str]:
    """Log a non-PII AuditLog row if prompt-injection text is present. Never logs citizen text or identity."""
    reason = detect(text)
    if not reason:
        return None
    rec = reference_no or f"CHAT:{source}"
    existing = (
        db.query(AuditLog)
        .filter(
            AuditLog.affected_record == rec,
            AuditLog.tool_action == "prompt_injection_blocked",
            AuditLog.policy_rule == "RULE_PROMPT_INJECTION_DATA_ONLY",
        )
        .first()
    )
    if existing is None:
        db.add(AuditLog(
            actor="SECURITY_GUARD",
            tool_action="prompt_injection_blocked",
            affected_record=rec,
            policy_rule="RULE_PROMPT_INJECTION_DATA_ONLY",
            summary=f"Blocked instruction-like text in {source} ({reason}); treated as data only, permissions unchanged.",
        ))
    return reason
