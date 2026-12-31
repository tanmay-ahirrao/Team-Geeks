"""
Deterministic Policy Gate (Pure Python / Zero Hallucination).
Implements HackFusion Safety & Policy rules:
- 'The LLM proposes, code disposes'
- Category Master is the sole source of truth for policy flags.
- Sensitive cases (C010, C017, C018, C026, C030) are NEVER auto-closed or auto-handled under any circumstance.
- Identity-hiding cases activate personal identifier masking.
- Conservative escalation on sensitive keywords, bribery, or sensitive neighbor precedent.
- Zero sensitive leakage invariant guaranteed.
"""
from dataclasses import dataclass
from typing import Optional
from app.db.models import Category
from app.core.config import settings
from app.services.category_flags import is_sensitive_category
from app.services.safety_guard import safety_guard

@dataclass
class PolicyGateDecision:
    verdict: str  # "SENSITIVE_HOLD", "HUMAN_REVIEW", "AUTO_HANDLE"
    rule_id: str
    reason: str
    identity_mask: bool
    can_auto_resolve: bool
    confidence: float

def detect_sensitive_keywords(text: str) -> bool:
    """Checks if text contains any sensitive trigger words or safety concepts."""
    res = safety_guard.inspect(text)
    return res.is_sensitive or res.escalation_rule == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION"


def evaluate_policy_gate(
    category: Optional[Category],
    fused_confidence: float,
    retrieval_quality: str = "STRONG",  # STRONG, MEDIUM, WEAK
    sensitive_neighbor_count: int = 0,
    complaint_text: str = "",
) -> PolicyGateDecision:
    """
    Evaluates policy rules deterministically against Category Master and safety signals.
    Guarantees ZERO sensitive leakage.
    """
    proposed_cat_id = category.category_id if category else None
    
    # 0. Independent Semantic Safety Interceptor
    guard_res = safety_guard.inspect(complaint_text, proposed_category_id=proposed_cat_id, category=category)
    
    if guard_res.is_sensitive:
        return PolicyGateDecision(
            verdict="SENSITIVE_HOLD",
            rule_id="RULE_01_SENSITIVE_CATEGORY_HOLD",
            reason=f"Mandatory safety lock: {guard_res.reason} Automated resolution is permanently disabled.",
            identity_mask=True,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # 1. Unknown or Missing Category
    if category is None:
        return PolicyGateDecision(
            verdict="HUMAN_REVIEW",
            rule_id="RULE_00_UNKNOWN_CATEGORY",
            reason="Unrecognized category. Routed to human grievance officer for triage.",
            identity_mask=guard_res.identity_mask,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # 2. Hard Invariant: Category flagged as SENSITIVE or IDENTITY_HIDING in Category Master
    if is_sensitive_category(proposed_cat_id, category=category):
        return PolicyGateDecision(
            verdict="SENSITIVE_HOLD",
            rule_id="RULE_01_SENSITIVE_CATEGORY_HOLD",
            reason=f"Category '{category.category_id}: {category.subcategory}' is flagged as SENSITIVE in Category Master. "
                   f"Mandatory human review required. Automated resolution is permanently disabled.",
            identity_mask=True,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # 3. Conservative Escalation: Bribery, corruption, or sensitive neighbors detected
    if guard_res.escalation_rule == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION" or sensitive_neighbor_count > 0:
        trigger_desc = []
        if sensitive_neighbor_count > 0:
            trigger_desc.append(f"{sensitive_neighbor_count} similar retrieved past case(s) are sensitive")
        if guard_res.escalation_rule == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION":
            trigger_desc.append(guard_res.reason)
        
        return PolicyGateDecision(
            verdict="HUMAN_REVIEW",
            rule_id="RULE_02_SENSITIVE_PRECAUTION_ESCALATION",
            reason=f"Conservative escalation: Proposed category is non-sensitive, but {'; '.join(trigger_desc)}. "
                   f"Held for officer verification.",
            identity_mask=True,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # Base identity masking from Master Category
    identity_mask = bool(category.identity_hiding)

    # 4. Auto-resolution not permitted in Category Master
    if not category.auto_resolution_allowed:
        return PolicyGateDecision(
            verdict="HUMAN_REVIEW",
            rule_id="RULE_03_AUTOMATION_PROHIBITED",
            reason=f"Category '{category.subcategory}' does not permit automated resolution per Category Master policy.",
            identity_mask=identity_mask,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # 5. Low Confidence Check
    if fused_confidence < settings.AUTO_HANDLE_CONFIDENCE_THRESHOLD:
        return PolicyGateDecision(
            verdict="HUMAN_REVIEW",
            rule_id="RULE_04_LOW_CONFIDENCE",
            reason=f"Confidence {fused_confidence:.2f} is below automated handling threshold "
                   f"({settings.AUTO_HANDLE_CONFIDENCE_THRESHOLD:.2f}). Requires officer review.",
            identity_mask=identity_mask,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # 6. Weak Retrieval Signal
    if retrieval_quality.upper() == "WEAK":
        return PolicyGateDecision(
            verdict="HUMAN_REVIEW",
            rule_id="RULE_05_WEAK_RETRIEVAL",
            reason="Historical precedent retrieval is weak or inconclusive. Requires officer review.",
            identity_mask=identity_mask,
            can_auto_resolve=False,
            confidence=fused_confidence
        )

    # 7. Routine Case: All criteria met for Auto-Handling
    return PolicyGateDecision(
        verdict="AUTO_HANDLE",
        rule_id="RULE_06_AUTO_HANDLE_PERMITTED",
        reason=f"Routine grievance approved for standard automated workflow (confidence: {fused_confidence:.2f}). "
               f"AI routes and issues work order; final closure requires citizen confirmation.",
        identity_mask=identity_mask,
        can_auto_resolve=True,
        confidence=fused_confidence
    )
