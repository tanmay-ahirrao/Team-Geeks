"""Officer-triggered AI check of borderline duplicate pairs. Current matching is not changed.

The model only suggests. Nothing is grouped until an officer says so. Complaint text is data; it is never logged.
"""
from app.agents.contracts import ModelInvalidOutput, ModelUnavailable
from app.agents.duplicate import service
from app.agents.duplicate.agent import OPEN, SCHEMA, SYSTEM, verified
from app.agents.duplicate.models import AgDuplicatePair
from app.agents.duplicate.tools import _together
from app.agents.model.client import SarvamModelClient
from app.core.config import settings
from app.core.observability import redact_pii
from app.db.models import AuditLog, Grievance, IncidentMember
from app.services import staff_scope
from app.services.safety_guard import case_may_use_ai
from app.services.clustering import clustering_engine, is_sensitive_case

_client = None


def model():
    global _client
    _client = _client or SarvamModelClient()      # one instance, so its circuit breaker and rate limit hold
    return _client


def _taluka(g):
    return (g.taluka or "").strip().lower()


def visible_case(db, user, ref):
    """The open, non-sensitive case if this officer may see it, otherwise None."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if g is None or g.status not in OPEN or is_sensitive_case(g, db) or not staff_scope.allowed_refs(db, user, [ref]):
        return None
    return g


def borderline(db, user, g):
    """Pairs the rules allow but current matching scores too low to group. Best first, no AI call."""
    found = clustering_engine.ranked_matches(g, db, similarity_threshold=settings.DUP_AI_MIN_SCORE)
    allowed = staff_scope.allowed_refs(db, user, [c.reference_no for c, _ in found])
    ruled_out = service.different_from(db, g.reference_no)
    mine = clustering_engine.incident_of(g.reference_no, db)
    out = []
    for c, score in found:
        ref = c.reference_no
        if (score >= settings.CLUSTER_SIMILARITY_THRESHOLD or ref not in allowed or ref in ruled_out
                or _taluka(c) != _taluka(g) or _together(db, g.reference_no, ref)):
            continue
        theirs = clustering_engine.incident_of(ref, db)
        group = mine or theirs
        if (mine and theirs) or (group and not staff_scope.group_is_own(db, user, group.id)):
            continue                                   # no merging of groups, no other department's group
        out.append(c)
    return out


def _text(g):
    return str(redact_pii(g.raw_text or ""))[:1500]


def check(db, user, g):
    # sensitive or identity-hidden text is never sent to the model, on either side of a pair
    safe = [c for c in borderline(db, user, g) if case_may_use_ai(c)] if case_may_use_ai(g) else []
    pairs = [(c.reference_no, _text(c)) for c in safe[:settings.DUP_AI_MAX_CALLS]]
    ref, text = g.reference_no, _text(g)
    db.commit()                                        # do not hold a transaction while waiting for the model
    results, calls, available = [], 0, True
    for other, other_text in pairs:
        try:
            calls += 1
            raw = model().complete_json(system=SYSTEM, schema=SCHEMA,
                                        user={"complaint_a": text, "complaint_b": other_text})
        except ModelUnavailable:
            available = False
            break
        except ModelInvalidOutput:
            continue
        verdict, quote_a, quote_b = verified(raw, text, other_text)
        if verdict == "same":
            results.append({"reference_no": other, "quote_this": quote_a, "quote_other": quote_b})
    # a case may have become confidential or moved while the model was answering
    db.expire_all()
    g = visible_case(db, user, ref)
    still = {c.reference_no for c in borderline(db, user, g)} if g else set()
    return {"available": available, "checked": calls,
            "suggestions": [r for r in results if r["reference_no"] in still]}


def decide(db, user, g, other_ref, same):
    """The officer's answer. False when the pair is no longer allowed."""
    other = next((c for c in borderline(db, user, g) if c.reference_no == other_ref), None)
    if other is None:
        return False
    if same:
        made = clustering_engine.suggest_pair(other, g, db)
        if not made:
            return False
        from app.services import staff_scope
        if not staff_scope.group_is_own(db, user, made[0].id):
            return False
        member = db.query(IncidentMember).filter_by(incident_id=made[0].id, grievance_id=made[1]).first()
        return clustering_engine.confirm_member(member.id, user.username, db)
    a, b = service.key(g.reference_no, other_ref)
    row = service.find_pair(db, a, b) or AgDuplicatePair(ref_a=a, ref_b=b)
    row.verdict, row.judged_by = "different", "officer"
    db.add(row)
    db.add(AuditLog(actor=user.username, tool_action="reject_ai_duplicate", affected_record=g.reference_no,
                    summary=f"Officer marked {g.reference_no} and {other_ref} as different."))
    db.commit()
    return True
