"""Policy-driven intake questions (fields.csv) and validation (Track T7)."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuditLog, Grievance, GrievanceTask
from app.services import policy_store, tasks as task_service

CLOSED_STATUSES = frozenset({"RESOLVED", "CITIZEN_SATISFIED", "CLOSED"})


def enabled() -> bool:
    return bool(settings.POLICY_FIELDS_ENABLED)


def parse_answers_json(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def parse_asked_json(raw: Optional[str]) -> Dict[str, str]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return {str(k): str(v) for k, v in parsed.items()} if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def validate_answer(field_def: Dict[str, str], value: Any) -> bool:
    """Validate one answer against a fields.csv row definition."""
    ftype = (field_def.get("type") or "").strip().lower()
    constraint = (field_def.get("constraint") or "").strip()

    if ftype == "text":
        return isinstance(value, str) and bool(value.strip())
    if ftype == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            return False
        if ".." in constraint:
            lo_s, hi_s = constraint.split("..", 1)
            try:
                lo, hi = int(lo_s), int(hi_s)
                return lo <= value <= hi
            except ValueError:
                return False
        return True
    if ftype == "boolean":
        return isinstance(value, bool)
    if ftype == "enum":
        choices = [c for c in constraint.split("|") if c]
        return isinstance(value, str) and value in choices
    return False


def _field_defs(snapshot: Dict[str, list]) -> Dict[str, Dict[str, str]]:
    return {r["field_id"]: r for r in snapshot.get(policy_store.FIELDS, []) if r.get("field_id")}


def required_field_ids(
    db: Session,
    g: Grievance,
    *,
    snapshot: Optional[Dict[str, list]] = None,
) -> List[str]:
    snap = snapshot if snapshot is not None else policy_store.active_snapshot(db)
    if not snap:
        return []
    cats_in_snap = {r["category_id"]: r for r in snap.get(policy_store.CATEGORIES, []) if r.get("category_id")}
    cat_ids: List[str] = []
    if task_service.multi_category_enabled():
        for t in task_service.active_tasks(db, g.reference_no):
            if t.category_id and t.category_id not in cat_ids:
                cat_ids.append(t.category_id)
    if g.category_id and g.category_id not in cat_ids:
        cat_ids.append(g.category_id)

    req: List[str] = []
    for cid in cat_ids:
        row = cats_in_snap.get(cid)
        if not row:
            continue
        for fid in filter(None, (row.get("required_fields") or "").split("|")):
            if fid not in req:
                req.append(fid)
    return req


def missing_or_invalid_fields(
    db: Session,
    g: Grievance,
    *,
    snapshot: Optional[Dict[str, list]] = None,
) -> List[Dict[str, str]]:
    """For open cases only: return active fields.csv rows that are missing or fail validation."""
    if g.status in CLOSED_STATUSES:
        return []
    snap = snapshot if snapshot is not None else policy_store.active_snapshot(db)
    if not snap:
        return []
    defs = _field_defs(snap)
    answers = parse_answers_json(g.answers_json)
    out: List[Dict[str, str]] = []
    for fid in required_field_ids(db, g, snapshot=snap):
        fdef = defs.get(fid)
        if not fdef:
            continue
        if fid not in answers or not validate_answer(fdef, answers[fid]):
            out.append(fdef)
    return out


def pending_questions(
    db: Session,
    g: Grievance,
    *,
    mark_asked: bool = False,
    snapshot: Optional[Dict[str, list]] = None,
) -> List[Dict[str, str]]:
    """Return questions to ask on an open complaint, asking each (field_id, constraint) once per complaint."""
    missing = missing_or_invalid_fields(db, g, snapshot=snapshot)
    if not missing:
        return []
    asked = parse_asked_json(g.asked_fields_json)
    to_ask = [
        f for f in missing
        if f["field_id"] not in asked or asked[f["field_id"]] != (f.get("constraint") or "")
    ]
    if mark_asked and to_ask:
        for f in to_ask:
            asked[f["field_id"]] = f.get("constraint") or ""
        g.asked_fields_json = json.dumps(asked, ensure_ascii=False)
    return to_ask


def submit_answers(
    db: Session,
    g: Grievance,
    raw_answers: str | Dict[str, Any],
    *,
    actor: str,
    snapshot: Optional[Dict[str, list]] = None,
) -> Dict[str, Any]:
    """Parse answers with a JSON parser, validate against active fields.csv, and store valid ones."""
    if isinstance(raw_answers, str):
        try:
            parsed = json.loads(raw_answers)
        except ValueError:
            return {"ok": False, "error": "invalid_json", "accepted": [], "invalid": []}
    elif isinstance(raw_answers, dict):
        parsed = raw_answers
    else:
        return {"ok": False, "error": "invalid_json", "accepted": [], "invalid": []}

    if not isinstance(parsed, dict):
        return {"ok": False, "error": "answers_must_be_object", "accepted": [], "invalid": []}

    snap = snapshot if snapshot is not None else policy_store.active_snapshot(db)
    defs = _field_defs(snap) if snap else {}
    current = parse_answers_json(g.answers_json)
    accepted: List[str] = []
    invalid: List[str] = []

    for fid, val in parsed.items():
        fdef = defs.get(fid)
        if not fdef:
            invalid.append(fid)
            continue
        if validate_answer(fdef, val):
            current[fid] = val
            accepted.append(fid)
        else:
            invalid.append(fid)

    if accepted:
        g.answers_json = json.dumps(current, ensure_ascii=False)
        db.add(AuditLog(
            actor=actor,
            tool_action="submit_policy_answers",
            affected_record=g.reference_no,
            summary=f"Accepted policy answers for: {', '.join(accepted)}",
        ))
    return {"ok": len(invalid) == 0, "accepted": accepted, "invalid": invalid, "answers": current}
