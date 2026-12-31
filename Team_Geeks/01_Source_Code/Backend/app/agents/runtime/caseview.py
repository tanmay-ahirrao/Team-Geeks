"""CaseView builder with redaction (R2). The agent never builds a CaseView itself."""
from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.agents.contracts import CaseView
from app.agents.runtime.util import iso_z
from app.db.models import Category, Grievance
from app.services import tasks as task_service

MAX_TEXT_CHARS = 3000
_LANG = {"marathi": "mr", "hindi": "hi", "english": "en", "mr": "mr", "hi": "hi", "en": "en"}


def is_sensitive(g: Grievance, cat: Optional[Category]) -> bool:
    """Conservative: any sign of confidentiality counts (category flags, policy hold, masked identity)."""
    return bool(
        (cat is not None and (cat.sensitive or cat.identity_hiding))
        or g.identity_mask
        or g.status == "SENSITIVE_HOLD"
        or g.policy_verdict == "SENSITIVE_HOLD"
    )


def build_case_view(db: Session, reference_no: Optional[str]) -> Optional[CaseView]:
    if not reference_no:
        return None
    g = db.query(Grievance).filter(Grievance.reference_no == reference_no).first()
    if g is None:
        return None
    cat = db.query(Category).filter(Category.category_id == g.category_id).first() if g.category_id else None
    sensitive = is_sensitive(g, cat)
    trows = task_service.get_tasks(db, g.reference_no) if task_service.enabled() else []
    eff_due = task_service.effective_due_date(trows, g.due_date) if trows else g.due_date
    eff_dept = (trows[0].department_id if trows and trows[0].department_id else g.department_id)
    eff_assignee = (trows[0].assignee if trows and trows[0].assignee else g.assigned_to)
    facts = {
        "reference_no": g.reference_no,
        "status": g.status,
        "created_at": iso_z(g.created_at),
        "due_date": iso_z(eff_due),
    }
    text = None
    if not sensitive:
        facts["updated_at"] = iso_z(g.updated_at)
        if eff_assignee:
            facts["officer_name"] = eff_assignee
        raw = g.normalized_text or g.raw_text or ""
        text = raw[:MAX_TEXT_CHARS]
    return CaseView(
        reference_no=g.reference_no, status=g.status or "", priority=g.priority, category_id=g.category_id,
        department_id=eff_dept,
        taluka=None if sensitive else g.taluka, locality=None if sensitive else g.locality,
        language=_LANG.get((g.language or "english").strip().lower(), "en"), sensitive=sensitive,
        created_at=iso_z(g.created_at) or "", due_date=iso_z(eff_due), text=text,
        facts={k: v for k, v in facts.items() if v is not None},
    )


def sensitive_refs(db: Session, refs) -> set:
    """Which of these reference numbers belong to sensitive cases (used for tool arguments naming other cases)."""
    out = set()
    for r in {x for x in refs if isinstance(x, str)}:
        cv = build_case_view(db, r)
        if cv is not None and cv.sensitive:
            out.add(r)
    return out
