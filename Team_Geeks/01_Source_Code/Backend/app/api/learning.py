"""Admin view of what the routing has learned from officer corrections, and the switch to reject a bad lesson."""
from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.security import require_roles
from app.db.models import AuditLog, Category, OfficerCorrection, User
from app.db.session import get_db
from app.services import learned_routes

router = APIRouter()
ADMIN = require_roles(roles.ADMIN)


@router.get("/learning/rules")
def learned_rules(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Every category officers have taught the router, with how far each lesson has got."""
    examples = learned_routes.learnable_examples(db)
    by_cat: Dict[str, List[learned_routes.Example]] = {}
    for e in examples:
        by_cat.setdefault(e.category_id, []).append(e)
    names = {c.category_id: c.category for c in db.query(Category).all()}
    rules = []
    for cat, exs in sorted(by_cat.items()):
        officers = len({e.officer for e in exs})
        apps, redone = learned_routes.rule_health(db, cat)
        trusted = len(exs) >= settings.LEARN_PROMOTE_MIN and officers >= settings.LEARN_MIN_OFFICERS
        demoted = trusted and learned_routes._demoted(db, cat)
        rules.append({
            "category_id": cat, "category": names.get(cat), "corrections": len(exs), "officers": officers,
            "state": "TRUSTED" if trusted and not demoted else "TRIAL", "demoted": demoted,
            "times_applied": apps, "corrected_again": redone,
            "examples": [{"correction_id": e.correction_id, "officer": e.officer, "text": e.text[:160]} for e in exs[-5:]],
        })
    return {"rules": rules, "needs_for_trust": {"corrections": settings.LEARN_PROMOTE_MIN, "officers": settings.LEARN_MIN_OFFICERS},
            "note": "A lesson counts only for complaints that look like its examples. Reject a bad example to stop it teaching."}


@router.post("/learning/corrections/{correction_id}/reject")
def reject_example(correction_id: int, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Admin removes one example from what the router learns from."""
    row = db.get(OfficerCorrection, correction_id)
    if not row:
        raise HTTPException(404, "Correction not found")
    if row.status == "REJECTED":
        return {"correction_id": correction_id, "status": "REJECTED", "changed": False}
    before = row.status
    row.status, row.resolved_at = "REJECTED", datetime.now(timezone.utc)
    db.add(AuditLog(actor=f"ADMIN:{user.username}", tool_action="reject_learning_example", affected_record=row.reference_no,
                    summary=f"Admin rejected correction #{correction_id} ({row.kind} {row.original_value}->{row.corrected_value}); it no longer teaches routing."))
    db.commit()
    learned_routes.reset_cache()
    return {"correction_id": correction_id, "status": "REJECTED", "was": before, "changed": True}
