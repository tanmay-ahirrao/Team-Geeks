"""Six-level urgency: the only place that sets or compares levels.

A level only ever goes UP, except through lower() (an officer, with a note).
Evidence is identified by the INPUT it came from ("complaint", "report:<ref>", "dispute:<n>",
"sla", "recurrence", "photo:<id>"), not by its result. After an officer lowers a level, inputs that
already existed can never raise it again; only an input received afterwards can.
Reasons are codes: complaint text never goes into evidence or audit summaries from here.
"""
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.db.models import AuditLog

LEVELS = ("L1", "L2", "L3", "L4", "L5", "L6")
NAMES = dict(zip(LEVELS, ("Minimal", "Low", "Moderate", "High", "Severe", "Emergency")))
BANDS = ((75, "L6"), (60, "L5"), (45, "L4"), (30, "L3"), (15, "L2"), (0, "L1"))
FACTORS = {"danger": 40, "people_affected": 20, "vulnerable": 15, "duration": 15, "essential_service": 10}
LEGACY = {"LOW": "L2", "MEDIUM": "L3", "HIGH": "L4", "CRITICAL": "L6"}
TOKEN_LEGACY = {"U1": "L2", "U2": "L3", "U3": "L4", "U4": "L6"}
DANGER_CATEGORIES = ("C010", "C017", "C018", "C026")
DEFAULT_LEVEL = "L3"
ESCALATION_CAP = "L5"
UNKNOWN = "unknown"
NOT_SCORED = "FACTORS_NOT_SCORED"
SAFETY_DOUBT = "SAFETY_DOUBT"
# Track C officer reason codes. All codes joined must fit grievances.review_reason (80 characters).
LOW_CONF, DANGER_WORD, CONFLICT, AI_DOWN, DUP_CHECK = "LOW_CONF", "DANGER_WORD", "CONFLICT", "AI_DOWN", "DUP_CHECK"
REVIEW_ORDER = (SAFETY_DOUBT, NOT_SCORED, LOW_CONF, DANGER_WORD, CONFLICT, AI_DOWN, DUP_CHECK)
# cleared when an officer lowers the level (a duplicate question is answered on the group, not by the level)
CLEARED_BY_LOWER = (SAFETY_DOUBT, LOW_CONF, DANGER_WORD, CONFLICT, AI_DOWN)


def normalize(value: Optional[str]) -> Optional[str]:
    v = (value or "").strip().upper()
    return v if v in LEVELS else LEGACY.get(v)


def rank(value: Optional[str]) -> int:
    level = normalize(value)
    return LEVELS.index(level) + 1 if level else 0


def highest(*values: Optional[str]) -> Optional[str]:
    return max((normalize(v) for v in values), key=rank, default=None)


def label(value: Optional[str]) -> str:
    level = normalize(value)
    return f"{level} {NAMES[level]}" if level else "-"


def token_level(code: Optional[str]) -> Optional[str]:
    """Urgency position of a token: U1-U4 (old) or L1-L6 (new)."""
    return TOKEN_LEGACY.get(code or "") or (code if code in LEVELS else None)


def sla_bucket(value: Optional[str]) -> int:
    """The delay predictor's 0-3 scale, unchanged for legacy values."""
    return {1: 0, 2: 0, 3: 1, 4: 2, 5: 2, 6: 3}.get(rank(value), 1)


def known_factors(factor_scores: Optional[Dict[str, Any]]) -> Dict[str, int]:
    """Only whole numbers within range count; anything else is unknown (never guessed or clipped)."""
    src = factor_scores or {}
    return {k: src[k] for k, top in FACTORS.items() if type(src.get(k)) is int and 0 <= src[k] <= top}


def score_band(total: int) -> str:
    return next(level for floor, level in BANDS if total >= floor)


def category_floor(category) -> str:
    return (normalize(category.default_priority) if category is not None else None) or DEFAULT_LEVEL


def safety_floor(guard) -> Optional[str]:
    if guard is None:
        return None
    if guard.is_sensitive:
        # C030 is private medical access: L4 unless a danger category is detected instead
        return "L4" if guard.sensitive_category_id == "C030" else "L6"
    return "L4" if guard.escalation_rule == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION" else None


def preview(category, guard) -> str:
    """What the citizen sees before confirming."""
    return highest(category_floor(category), safety_floor(guard))


def _load(text: Optional[str], default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def _reasons(g) -> list:
    return [r for r in (g.review_reason or "").split(",") if r]


def _set_review(g, reasons) -> None:
    ordered = [r for r in REVIEW_ORDER if r in reasons]
    g.review_reason = ",".join(ordered) or None
    g.needs_review = bool(ordered)


def _set_level(g, level: str) -> None:
    g.priority = level
    g.urgency_level = level


def _audit(db, g, action: str, summary: str, actor: str) -> None:
    db.add(AuditLog(actor=actor, tool_action=action, affected_record=g.reference_no,
                    policy_rule="RULE_URGENCY", summary=summary))


def _covered(g, input_id: str) -> bool:
    return g.urgency_override is not None and input_id in _load(g.urgency_override_inputs, [])


def apply(db, g, *, input_id: str, source: str, floor: str, reason: str,
          safety_doubt: bool = False, actor: str = "SYSTEM") -> Optional[str]:
    """Record evidence and raise to at least `floor`. Returns the new level only if it rose."""
    current = normalize(g.priority) or normalize(g.urgency_level)
    if _covered(g, input_id):
        _set_level(g, current)
        return None
    evidence = _load(g.urgency_evidence, [])
    is_new = not any(e["input"] == input_id and e["source"] == source for e in evidence)
    if is_new:
        evidence.append({"input": input_id, "source": source, "level": normalize(floor),
                         "reason": reason, "at": datetime.now(timezone.utc).isoformat()})
        g.urgency_evidence = json.dumps(evidence)
    reasons = set(_reasons(g))
    if not known_factors(_load(g.factor_scores, {})):
        reasons.add(NOT_SCORED)
    if safety_doubt and is_new:              # evidence already seen cannot re-raise a reviewed flag
        reasons.add(SAFETY_DOUBT)
    _set_review(g, reasons)
    new = highest(current, floor)
    _set_level(g, new)
    if new == current:
        return None
    action = "urgency_raised_after_override" if g.urgency_override else "urgency_change"
    _audit(db, g, action, f"Urgency {current or 'unset'} -> {new}: {source} ({reason}); input {input_id}.", actor)
    return new


def step_up(db, g, *, input_id: str, source: str, reason: str, safety_doubt: bool = False) -> Optional[str]:
    """One level up, never above L5 and never down. Each input counts once."""
    if any(e["input"] == input_id for e in _load(g.urgency_evidence, [])) or _covered(g, input_id):
        return None
    current = rank(g.priority) or rank(g.urgency_level) or rank(DEFAULT_LEVEL)
    target = LEVELS[min(current + 1, rank(ESCALATION_CAP)) - 1]
    return apply(db, g, input_id=input_id, source=source, floor=target, reason=reason, safety_doubt=safety_doubt)


def assess_submission(db, g, category, guard, model_check=None) -> None:
    """Category, keyword guard and model screen all read the same input: the complaint."""
    def add(source, floor, reason, doubt=False):
        apply(db, g, input_id="complaint", source=source, floor=floor, reason=reason, safety_doubt=doubt)

    add("category", category_floor(category), f"default for {g.category_id}")
    floor = safety_floor(guard)
    if floor:
        add("safety_guard", floor, guard.escalation_rule, True)
    if model_check:
        level = normalize(model_check.get("priority"))
        if level:
            if g.category_id == "C030" and level == "L6":
                level = "L4"          # the model's word alone is not a separate danger signal
            add("safety_model", level, "model screen", bool(model_check.get("category_id")) or level == "L6")


def score(db, g, factor_scores: Dict[str, Any], *, input_id: str) -> Optional[str]:
    """Entry point for factor scores (Track B). Missing factors stay unknown and add no points."""
    new = known_factors(factor_scores)
    merged = {**known_factors(_load(g.factor_scores, {})), **new}
    g.factor_scores = json.dumps(merged)
    g.urgency_confidence = round(sum(FACTORS[k] for k in merged) / 100, 2)
    # after an override, only the new input's own points may count
    counted = new if g.urgency_override else merged
    floor = score_band(sum(counted.values())) if counted else normalize(g.priority) or DEFAULT_LEVEL
    raised = apply(db, g, input_id=input_id, source="score", floor=floor, reason="factor scores")
    if not _covered(g, input_id):
        reasons = set(_reasons(g))
        reasons.discard(NOT_SCORED)
        if len(merged) < len(FACTORS):
            reasons.add(NOT_SCORED)
        _set_review(g, reasons)
    return raised


def lower(db, g, level: str, note: str, actor: str) -> str:
    """Officer override. The caller checks the role. Raises ValueError on a bad request."""
    new, current, note = normalize(level), normalize(g.priority), (note or "").strip()
    if not new or not current or rank(new) >= rank(current):
        raise ValueError("level must be one of L1-L6 and lower than the current level")
    if len(note) < 3:
        raise ValueError("a note is required")
    seen = {"complaint", *(e["input"] for e in _load(g.urgency_evidence, []))}
    seen.update(_load(g.urgency_override_inputs, []))
    g.urgency_override = new
    g.urgency_override_inputs = json.dumps(sorted(seen))
    _set_level(g, new)
    _set_review(g, set(_reasons(g)) - set(CLEARED_BY_LOWER))  # an officer has now looked at it
    _audit(db, g, "urgency_lowered", f"Urgency {current} -> {new} by officer. Note: {note}", actor)
    return new


def _note(note: str) -> str:
    note = (note or "").strip()
    if len(note) < 3:
        raise ValueError("a note is required")
    return note


def raise_level(db, g, level: str, note: str, actor: str) -> str:
    """Officer raise, up to L6. Levels only go up elsewhere, so re-scoring cannot undo it."""
    new, current = normalize(level), normalize(g.priority)
    if not new or not current or rank(new) <= rank(current):
        raise ValueError("level must be one of L1-L6 and higher than the current level")
    note = _note(note)
    evidence = _load(g.urgency_evidence, [])
    evidence.append({"input": f"officer:{len(evidence) + 1}", "source": "officer", "level": new,
                     "reason": "raised by officer", "at": datetime.now(timezone.utc).isoformat()})
    g.urgency_evidence = json.dumps(evidence)
    if g.urgency_override is not None:
        g.urgency_override = new
    _set_level(g, new)
    _audit(db, g, "urgency_raised_by_officer", f"Urgency {current} -> {new} by officer. Note: {note}", actor)
    return new


def mark_reviewed(db, g, code: str, note: str, actor: str) -> None:
    """Clear one current review flag. Never changes level or grouping; new evidence can raise it again."""
    have = set(_reasons(g))
    if code == NOT_SCORED or code not in have:
        raise ValueError("that flag is not open for review")
    note = _note(note)
    _set_review(g, have - {code})
    _audit(db, g, "urgency_flag_reviewed", f"Review flag {code} marked reviewed. Note: {note}", actor)


def flag(db, g, codes, *, actor: str = "SYSTEM") -> None:
    """Send to an officer with reason codes. Never changes the level."""
    have = set(_reasons(g))
    added = [c for c in REVIEW_ORDER if c in codes and c not in have]
    if added:
        _set_review(g, have | set(added))
        _audit(db, g, "urgency_review_flag", f"Review needed: {','.join(added)}.", actor)


def unflag(g, codes) -> None:
    _set_review(g, set(_reasons(g)) - set(codes))


def _utc_naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def predates_override(db, g, input_id: str, when: Optional[datetime]) -> bool:
    """True if this input already existed when an officer lowered the level, so it may not raise it again."""
    if g.urgency_override is None:
        return False
    if _covered(g, input_id):
        return True
    db.flush()
    row = (db.query(AuditLog.timestamp).filter(AuditLog.affected_record == g.reference_no,
                                               AuditLog.tool_action == "urgency_lowered")
           .order_by(AuditLog.id.desc()).first())
    return row is None or when is None or _utc_naive(when) <= _utc_naive(row[0])


def assessment(g) -> Dict[str, Any]:
    """The agreed output format."""
    scores = known_factors(_load(g.factor_scores, {}))
    reasons = _reasons(g)
    if len(scores) < len(FACTORS) and NOT_SCORED not in reasons:
        reasons.append(NOT_SCORED)          # rows from before this change
    return {"factor_scores": {k: scores.get(k, UNKNOWN) for k in FACTORS},
            "level": normalize(g.priority), "evidence": _load(g.urgency_evidence, []),
            "confidence": g.urgency_confidence or 0.0, "needs_review": bool(reasons),
            "review_reason": reasons}


def migrate_legacy_levels(engine) -> int:
    """LOW..CRITICAL -> L-codes. Safe to run repeatedly. Never touches incident tokens."""
    case = " ".join(f"WHEN '{old}' THEN '{new}'" for old, new in LEGACY.items())
    old_values = ",".join(f"'{v}'" for v in LEGACY)
    changed = 0
    with engine.begin() as conn:
        for table, column in (("grievances", "priority"), ("grievances", "urgency_level"),
                              ("categories", "default_priority"), ("mock_grievance_history", "priority")):
            changed += conn.exec_driver_sql(
                f"UPDATE {table} SET {column} = CASE UPPER({column}) {case} END "
                f"WHERE UPPER({column}) IN ({old_values})").rowcount
    return changed
