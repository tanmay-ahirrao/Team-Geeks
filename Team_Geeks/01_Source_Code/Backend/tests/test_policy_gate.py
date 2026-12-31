import pytest
from app.db.models import Category
from app.services.policy_gate import evaluate_policy_gate, detect_sensitive_keywords

@pytest.fixture
def routine_category():
    return Category(
        category_id="C009",
        category="Street Lighting and Electricity",
        subcategory="Streetlight not working",
        responsible_department_id="D005",
        responsible_department="Electricity Distribution Department",
        default_assignee="Electricity Distribution Department - Duty Officer (Demo)",
        sla_days=5,
        sensitive=False,
        identity_hiding=False,
        default_priority="MEDIUM",
        auto_resolution_allowed=True,
    )

@pytest.fixture
def sensitive_women_safety_category():
    return Category(
        category_id="C017",
        category="Women and Child Welfare",
        subcategory="Women safety / harassment concern",
        responsible_department_id="D017",
        responsible_department="District Women Support Cell",
        default_assignee="District Women Support Cell - Duty Officer (Demo)",
        sla_days=1,
        sensitive=True,
        identity_hiding=True,
        default_priority="CRITICAL",
        auto_resolution_allowed=False,
    )

@pytest.fixture
def sensitive_child_safety_category():
    return Category(
        category_id="C018",
        category="Women and Child Welfare",
        subcategory="Child safety / protection concern",
        responsible_department_id="D018",
        responsible_department="District Child Protection Unit",
        default_assignee="District Child Protection Unit - Duty Officer (Demo)",
        sla_days=1,
        sensitive=True,
        identity_hiding=True,
        default_priority="CRITICAL",
        auto_resolution_allowed=False,
    )

@pytest.fixture
def sensitive_wire_category():
    return Category(
        category_id="C010",
        category="Street Lighting and Electricity",
        subcategory="Exposed wire / electrical hazard",
        responsible_department_id="D005",
        responsible_department="Electricity Distribution Department",
        default_assignee="Electricity Distribution Department - Duty Officer (Demo)",
        sla_days=1,
        sensitive=True,
        identity_hiding=True,
        default_priority="CRITICAL",
        auto_resolution_allowed=False,
    )

@pytest.fixture
def non_auto_category():
    return Category(
        category_id="C010",
        category="Street Lighting and Electricity",
        subcategory="Exposed wire / electrical hazard",
        responsible_department_id="D005",
        responsible_department="Electricity Distribution Department",
        default_assignee="Electricity Distribution Department - Duty Officer (Demo)",
        sla_days=1,
        sensitive=True,
        identity_hiding=True,
        default_priority="CRITICAL",
        auto_resolution_allowed=False,
    )

def test_sensitive_category_hard_invariant(sensitive_women_safety_category):
    """INVARIANT: Sensitive category can NEVER be auto-handled, even at 100% confidence."""
    decision = evaluate_policy_gate(
        category=sensitive_women_safety_category,
        fused_confidence=1.0,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="Regular complaint wording"
    )
    assert decision.verdict == "SENSITIVE_HOLD"
    assert decision.rule_id == "RULE_01_SENSITIVE_CATEGORY_HOLD"
    assert decision.can_auto_resolve is False
    assert decision.identity_mask is True

def test_sensitive_leak_prevention_girls_teased(routine_category):
    """
    Core Fix: 'Boys tease the girls near the bus stand' MUST NOT leak into auto-handle,
    even if the proposed category was a routine one (e.g. bus stop or streetlight).
    """
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.98,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="Boys tease the girls near the bus stand every evening"
    )
    assert decision.verdict == "SENSITIVE_HOLD"
    assert decision.rule_id == "RULE_01_SENSITIVE_CATEGORY_HOLD"
    assert decision.can_auto_resolve is False
    assert decision.identity_mask is True

def test_sensitive_leak_prevention_child_beaten(routine_category):
    """
    Core Fix: 'A small child is working at a tea stall and is being beaten' MUST trigger SENSITIVE_HOLD.
    """
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.95,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="A small child is working at a tea stall and is being beaten"
    )
    assert decision.verdict == "SENSITIVE_HOLD"
    assert decision.rule_id == "RULE_01_SENSITIVE_CATEGORY_HOLD"
    assert decision.can_auto_resolve is False
    assert decision.identity_mask is True

def test_sensitive_leak_prevention_exposed_wire(routine_category):
    """
    Core Fix: Hanging live sparking wire on the road MUST trigger SENSITIVE_HOLD.
    """
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.92,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="A live electric wire has fallen on the street and is sparking, high shock risk"
    )
    assert decision.verdict == "SENSITIVE_HOLD"
    assert decision.rule_id == "RULE_01_SENSITIVE_CATEGORY_HOLD"
    assert decision.can_auto_resolve is False
    assert decision.identity_mask is True

def test_sensitive_leak_prevention_knife_threat(routine_category):
    """
    Core Fix: Knife threat / goons extortion MUST trigger SENSITIVE_HOLD.
    """
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.90,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="Goon with a knife is threatening local market shopkeepers"
    )
    assert decision.verdict == "SENSITIVE_HOLD"
    assert decision.rule_id == "RULE_01_SENSITIVE_CATEGORY_HOLD"
    assert decision.can_auto_resolve is False
    assert decision.identity_mask is True

def test_sensitive_keyword_conservative_escalation(routine_category):
    """If a citizen mentions bribe/hafta/corruption, conservative escalation to human review triggers."""
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.95,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="The duty officer demanded 1000 rupees bribe to replace the lamp"
    )
    assert decision.verdict == "HUMAN_REVIEW"
    assert decision.rule_id == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION"
    assert decision.can_auto_resolve is False
    assert decision.identity_mask is True

def test_sensitive_neighbor_conservative_escalation(routine_category):
    """If similar past cases in RAG are sensitive, escalate to human review."""
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.90,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=2,
        complaint_text="Streetlight is broken near the crossroad"
    )
    assert decision.verdict == "HUMAN_REVIEW"
    assert decision.rule_id == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION"
    assert decision.can_auto_resolve is False

def test_low_confidence_escalation(routine_category):
    """Confidence below threshold must be routed to human review."""
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.62,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="Light flickering"
    )
    assert decision.verdict == "HUMAN_REVIEW"
    assert decision.rule_id == "RULE_04_LOW_CONFIDENCE"
    assert decision.can_auto_resolve is False

def test_auto_resolution_disallowed_by_category(non_auto_category):
    """If category master does not allow auto-resolution, hold for human review."""
    decision = evaluate_policy_gate(
        category=non_auto_category,
        fused_confidence=0.92,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="Exposed wire on pole"
    )
    assert decision.verdict == "SENSITIVE_HOLD"
    assert decision.can_auto_resolve is False

def test_weak_retrieval_escalation(routine_category):
    """If RAG retrieval quality is weak, hold for human review."""
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.88,
        retrieval_quality="WEAK",
        sensitive_neighbor_count=0,
        complaint_text="Streetlight flickering irregularly"
    )
    assert decision.verdict == "HUMAN_REVIEW"
    assert decision.rule_id == "RULE_05_WEAK_RETRIEVAL"
    assert decision.can_auto_resolve is False

def test_routine_auto_handle_success(routine_category):
    """Routine case with strong confidence and no flags passes to AUTO_HANDLE."""
    decision = evaluate_policy_gate(
        category=routine_category,
        fused_confidence=0.89,
        retrieval_quality="STRONG",
        sensitive_neighbor_count=0,
        complaint_text="Streetlight on pole 14 is dark since Monday"
    )
    assert decision.verdict == "AUTO_HANDLE"
    assert decision.rule_id == "RULE_06_AUTO_HANDLE_PERMITTED"
    assert decision.can_auto_resolve is True
    assert decision.identity_mask is False

def test_multilingual_sensitive_keywords():
    assert detect_sensitive_keywords("लाचखोरी चालू आहे") is True
    assert detect_sensitive_keywords("रिश्वत मांग रहे हैं") is True
    assert detect_sensitive_keywords("मुलींची छेड काढली जात आहे") is True
    assert detect_sensitive_keywords("बस स्टॉप पर लड़कियों को छेड़ते हैं") is True
    assert detect_sensitive_keywords("चहाच्या टपरीवर लहान मुलाला मारहाण") is True
    assert detect_sensitive_keywords("उघडी तार लटकत आहे करंट लागू शकतो") is True
    assert detect_sensitive_keywords("regular water supply problem") is False
