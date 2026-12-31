"""v40.8: a sanitised, public trace for SYNTHETIC demo cases only, so judges can see how a sensitive or
identity-masked case was decided. Real cases are never published by this module.

A case qualifies only if BOTH hold: the console's demo citizen filed it (nobody can sign in to that account), and its
text is exactly one of the fixed demo scenarios in the code. What is published is rebuilt field by field from the
allow-list below. It has no complaint text, location, account id or reference number, and a new random trace id.
"""
import json
import logging
import re
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core import roles
from app.db.models import AuditLog, Grievance, HistoryGrievance, User

logger = logging.getLogger(__name__)

RECORD_ACTION = "demo_trace_record"
PUBLISHED_ACTION = "demo_trace_published"

_RULE = re.compile(r"RULE_[A-Z0-9_]{1,60}")
_CODE = re.compile(r"[a-z_]{1,40}")
_CATEGORY = re.compile(r"C\d{3}")
_HISTORY_ID = re.compile(r"GRV-\d{5}")          # history rows only; a citizen reference (GRV-2026-...) cannot match
_VERDICTS = ("AUTO_HANDLE", "HUMAN_REVIEW", "SENSITIVE_HOLD")
_QUALITIES = ("STRONG", "MEDIUM", "WEAK")


def is_synthetic_demo(db: Session, grievance: Grievance) -> bool:
    from app.api.extras import DEMO_SCENARIOS, DEMO_USERNAME, INFO_SCENARIO   # the api package imports services
    u = db.query(User).filter(User.username == DEMO_USERNAME).first()
    if u is None or u.role != roles.CITIZEN or grievance.citizen_id != f"citizen_{u.id}":
        return False
    fixed = {s["draft"]["description"] for s in DEMO_SCENARIOS + [INFO_SCENARIO]}
    return (grievance.raw_text or "") in fixed


def _match(pattern: "re.Pattern", value: Any) -> Optional[str]:
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def _number(value: Any) -> Optional[float]:
    return round(float(value), 3) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def sanitise(db: Session, raw: Dict[str, Any]) -> Dict[str, Any]:
    """The allow-list. Anything not named here, or not of the expected shape, is dropped."""
    d = raw.get("decision") or {}
    ids = [i for i in (raw.get("retrieved_case_ids") or []) if _match(_HISTORY_ID, i)][:5]
    synthetic = set()
    if ids:
        synthetic = {r[0] for r in db.query(HistoryGrievance.grievance_id).filter(
            HistoryGrievance.grievance_id.in_(ids), HistoryGrievance.data_origin == "SYNTHETIC_DEMO")}
    steps = []
    for s in (raw.get("steps") or [])[:20]:
        if s.get("phase") in ("triage", "write") and _match(_CODE, s.get("tool")):
            steps.append({"phase": s["phase"], "tool": s["tool"], "blocked": bool(s.get("blocked"))})
    auto = raw.get("auto_resolve") or {}
    return {
        "rules": [r for r in (raw.get("rules") or []) if _match(_RULE, r)][:5],
        "decision": {
            "verdict": d.get("verdict") if d.get("verdict") in _VERDICTS else None,
            "category_id": _match(_CATEGORY, d.get("category_id")),
            "identity_masked": bool(d.get("identity_masked")),
            "can_auto_resolve": bool(d.get("can_auto_resolve")),
            "auto_answered": bool(auto.get("approved")),
            "auto_answer_code": _match(_CODE, auto.get("code")),
        },
        "confidence": _number(raw.get("confidence")),
        "retrieval_quality": raw.get("retrieval_quality") if raw.get("retrieval_quality") in _QUALITIES else None,
        "retrieved_case_ids": [i for i in ids if i in synthetic],
        "steps": steps,
    }


def _row(db: Session, ref: str, action: str) -> Optional[AuditLog]:
    return db.query(AuditLog).filter(AuditLog.affected_record == ref, AuditLog.tool_action == action).first()


def record(db: Session, grievance: Grievance, raw: Dict[str, Any]) -> None:
    """Called by the orchestrator. Keeps the sanitised decision of a synthetic demo case so an admin can publish it.
    Does nothing for any other case."""
    if not is_synthetic_demo(db, grievance):
        return
    ref = grievance.reference_no
    text = json.dumps(sanitise(db, raw), sort_keys=True)
    row = _row(db, ref, RECORD_ACTION)
    if row is None:
        db.add(AuditLog(actor="OBSERVABILITY", tool_action=RECORD_ACTION, affected_record=ref, summary=text))
    elif row.summary != text:                    # processed again: an earlier published copy is out of date
        row.summary = text
        old = _row(db, ref, PUBLISHED_ACTION)
        if old is not None:
            db.delete(old)


def stored_payload(db: Session, ref: str) -> Optional[Dict[str, Any]]:
    """Sanitised a second time on the way out, so an edited row cannot add a field."""
    row = _row(db, ref, RECORD_ACTION)
    if row is None:
        return None
    try:
        return sanitise(db, json.loads(row.summary))
    except (ValueError, TypeError, AttributeError):
        return None


def published_link(db: Session, ref: str) -> Optional[str]:
    row = _row(db, ref, PUBLISHED_ACTION)
    return row.summary if row is not None else None
