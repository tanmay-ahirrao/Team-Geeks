"""
Quality and privacy endpoints (all free, code only):
  * officer feedback loop: corrections, override-rate dashboard, retraining export
  * citizen satisfaction ratings (public average only when enough ratings exist)
  * sensitive-case access log (who opened which confidential case, and why)
  * consent records and the citizen's own data export

Nothing here changes a grievance's verdict, status or category.
"""
import csv
from app.core import roles
from app.services.csv_safe import cell as csv_cell
import io
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import require_roles
from app.db.models import (
    CitizenOriginal,
    AuditLog, Category, CitizenRating, Consent, Grievance, OfficerCorrection,
    SensitiveAccessLog, StatusHistory, User,
)
from app.db.session import get_db

router = APIRouter()
CITIZEN = require_roles(roles.CITIZEN)
STAFF = require_roles(*roles.CASE_STAFF)
ADMIN = require_roles(roles.ADMIN)
RATEABLE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")


def _cid(user: User) -> str:
    return f"citizen_{user.id}"


def _is_confidential(g: Grievance) -> bool:
    return g.policy_verdict == "SENSITIVE_HOLD" or bool(g.identity_mask)


def _staff_can_view(g: Grievance, user: User) -> bool:
    from app.services import staff_scope
    return staff_scope.can_see(None, user, g)


# ---------------------------------------------------------------- feedback loop (helpers used by endpoints.py)
def record_correction(db: Session, g: Grievance, kind: str, original: Optional[str], corrected: str, officer: str,
                      reason: str = "", status: str = "PROPOSED", approval_id: Optional[int] = None) -> OfficerCorrection:
    snapshot = None if _is_confidential(g) else (g.normalized_text or g.raw_text or "")[:1500]
    row = OfficerCorrection(reference_no=g.reference_no, kind=kind, original_value=original, corrected_value=corrected,
                            officer=officer, reason=(reason or "")[:200], status=status, approval_id=approval_id,
                            text_snapshot=snapshot,
                            resolved_at=datetime.now(timezone.utc) if status != "PROPOSED" else None)
    db.add(row)
    return row


def mark_correction_outcome(db: Session, approval_id: int, approved: bool) -> int:
    """A re-route approval was decided: the matching DEPARTMENT correction becomes CONFIRMED or REJECTED."""
    rows = db.query(OfficerCorrection).filter(OfficerCorrection.approval_id == approval_id,
                                              OfficerCorrection.status == "PROPOSED").all()
    for r in rows:
        r.status = "CONFIRMED" if approved else "REJECTED"
        r.resolved_at = datetime.now(timezone.utc)
    return len(rows)


class CategoryCorrection(BaseModel):
    category_id: str = Field(pattern=r"^C\d{3}$")
    reason: str = Field(default="", max_length=200)


@router.post("/grievances/{ref_no}/correct-category")
def correct_category(ref_no: str, req: CategoryCorrection, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Officer states the category the AI should have chosen. Recorded for learning only: the case is not changed."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _staff_can_view(g, user):
        raise HTTPException(404, "Grievance not found")
    cat = db.query(Category).filter(Category.category_id == req.category_id).first()
    if not cat:
        raise HTTPException(422, "Unknown category")
    if req.category_id == g.category_id:
        raise HTTPException(409, "That is already the case's category.")
    is_sens_target = bool(cat.sensitive or cat.identity_hiding)
    if is_sens_target:
        # Officer flagging a case into a sensitive category later must immediately lock & mask it
        # so it can never be auto-resolved, auto-closed, auto-merged, or sent to external AI.
        g.status = "SENSITIVE_HOLD"
        g.identity_mask = True
        g.policy_verdict = "SENSITIVE_HOLD"
        g.policy_rule = "RULE_01_SENSITIVE_CATEGORY_HOLD"
        g.needs_review = True

        # Remove from any shared incident / token and coarsen location
        from app.db.models import Incident, IncidentMember
        from app.services import location
        from app.services.clustering import is_approved_member, undo_approval
        from app.services.token_service import release_incident_token
        memberships = db.query(IncidentMember).filter(
            IncidentMember.grievance_id == ref_no,
            IncidentMember.status != "REJECTED",
        ).all()
        approved = [m for m in memberships if is_approved_member(m)]
        for mem in memberships:
            mem.status = "REJECTED"
            mem.raise_on_confirm = False
        release_incident_token(g, db)
        for mem in approved:
            inc = db.get(Incident, mem.incident_id)
            if inc is not None:
                undo_approval(db, inc, ref_no, f"{user.role}:{user.username}")
        location.protect(db, g)

        # Record if a public trace was already published before this case became sensitive
        if db.query(AuditLog.id).filter(
            AuditLog.affected_record == ref_no,
            AuditLog.tool_action == "publish_public_trace",
        ).first():
            db.add(AuditLog(
                actor=f"{user.role}:{user.username}",
                tool_action="public_trace_prior_to_sensitive_flag",
                affected_record=ref_no,
                policy_rule="RULE_01_SENSITIVE_CATEGORY_HOLD",
                summary="Case had a public trace before officer flagged it sensitive; no further spans will be attached.",
            ))
    row = record_correction(db, g, "CATEGORY", g.category_id, req.category_id, f"{user.role}:{user.username}",
                            req.reason, status="CONFIRMED")
    db.add(AuditLog(actor=f"{user.role}:{user.username}", tool_action="correct_category", affected_record=ref_no,
                    summary=f"Officer says category should be {req.category_id} (AI chose {g.category_id})."
                    + (" Locked as SENSITIVE_HOLD." if is_sens_target else " Case unchanged.")))
    db.commit()
    return {"reference_no": ref_no, "correction_id": row.id, "recorded": True, "case_changed": is_sens_target}


@router.get("/analytics/overrides")
def override_rates(days: int = Query(90, ge=1, le=730), db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Where do officers disagree with the AI? Override rate = confirmed or pending corrections / cases of that category."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    cases = dict(db.query(Grievance.category_id, func.count(Grievance.id)).filter(Grievance.created_at >= since)
                 .group_by(Grievance.category_id).all())
    rows = db.query(OfficerCorrection).filter(OfficerCorrection.created_at >= since,
                                              OfficerCorrection.status != "REJECTED").all()
    per: Dict[str, Dict[str, Any]] = {}
    pairs: Dict[str, int] = {}
    for r in rows:
        key = r.original_value or "UNKNOWN"
        d = per.setdefault(key, {"category_id": key, "corrections": 0, "department": 0, "category": 0})
        d["corrections"] += 1
        d["department" if r.kind == "DEPARTMENT" else "category"] += 1
        pk = f"{r.kind}:{r.original_value}->{r.corrected_value}"
        pairs[pk] = pairs.get(pk, 0) + 1
    out = []
    for k, d in per.items():
        n = cases.get(k, 0)
        d["cases"] = n
        d["override_rate_pct"] = round(100 * d["corrections"] / n, 1) if n else None
        out.append(d)
    out.sort(key=lambda x: (x["override_rate_pct"] is None, -(x["override_rate_pct"] or 0), -x["corrections"]))
    total_cases = sum(cases.values())
    return {"days": days, "cases": total_cases, "corrections": len(rows),
            "overall_override_rate_pct": round(100 * len(rows) / total_cases, 1) if total_cases else None,
            "by_category": out, "top_confusions": sorted(({"pair": k, "count": v} for k, v in pairs.items()),
                                                         key=lambda x: -x["count"])[:10],
            "note": "Corrections are officer opinions recorded for review; they are not ground-truth labels until checked."}


@router.get("/analytics/corrections.csv")
def corrections_csv(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """CONFIRMED corrections of non-sensitive cases, ready for the next retraining / retrieval-refresh round."""
    rows = db.query(OfficerCorrection).filter(OfficerCorrection.status == "CONFIRMED",
                                              OfficerCorrection.text_snapshot.isnot(None)).order_by(OfficerCorrection.id).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["reference_no", "kind", "ai_value", "officer_value", "text"])
    for r in rows:
        txt = (r.text_snapshot or "").replace("\r", " ").replace("\n", " ")
        w.writerow([csv_cell(c) for c in (r.reference_no, r.kind, r.original_value, r.corrected_value, txt)])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=officer_corrections.csv"})


# ---------------------------------------------------------------- citizen ratings
class RatingRequest(BaseModel):
    stars: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=300)


@router.post("/grievances/{ref_no}/rate")
def rate_resolution(ref_no: str, req: RatingRequest, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no, Grievance.citizen_id == _cid(user)).first()
    if not g:
        raise HTTPException(404, "Grievance not found")
    if g.status not in RATEABLE:
        raise HTTPException(409, "You can rate a complaint after it is marked resolved.")
    if db.query(CitizenRating).filter(CitizenRating.reference_no == ref_no).first():
        raise HTTPException(409, "You have already rated this complaint.")
    db.add(CitizenRating(reference_no=ref_no, citizen_id=g.citizen_id, stars=req.stars,
                         comment=req.comment.strip() or None, department_id=g.department_id, category_id=g.category_id))
    db.commit()
    return {"reference_no": ref_no, "stars": req.stars}


def public_satisfaction(db: Session) -> Optional[Dict[str, Any]]:
    """Average only once enough ratings exist, so a single citizen can never be identified from it."""
    n = db.query(func.count(CitizenRating.id)).scalar() or 0
    if n < settings.SATISFACTION_PUBLIC_MIN_COUNT:
        return None
    avg = db.query(func.avg(CitizenRating.stars)).scalar() or 0
    return {"average": round(float(avg), 2), "count": n}


@router.get("/analytics/satisfaction")
def satisfaction(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    rows = db.query(CitizenRating).all()
    by: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if user.role == roles.JUNIOR and user.department_id and r.department_id != user.department_id:
            continue
        d = by.setdefault(r.department_id or "UNKNOWN", {"department_id": r.department_id or "UNKNOWN", "count": 0, "sum": 0, "low": 0})
        d["count"] += 1
        d["sum"] += r.stars
        d["low"] += 1 if r.stars <= 2 else 0
    out = [{"department_id": d["department_id"], "ratings": d["count"], "average": round(d["sum"] / d["count"], 2),
            "low_ratings_1_2": d["low"]} for d in by.values()]
    out.sort(key=lambda x: x["average"])
    return {"by_department": out, "total_ratings": sum(d["count"] for d in by.values())}


# ---------------------------------------------------------------- sensitive-case access log
def log_sensitive_access(db: Session, g: Grievance, user: User, request: Request, action: str = "VIEW_DETAIL") -> None:
    """Called when staff open a confidential case. Raises 428 if a reason is required and missing."""
    from app.services.clustering import is_sensitive_case
    if user.role not in roles.CASE_STAFF or not is_sensitive_case(g, db):
        return
    reason = (request.headers.get("X-Access-Reason") or "").strip()[:200]
    if settings.SENSITIVE_ACCESS_REASON_REQUIRED and not reason:
        raise HTTPException(428, "access_reason_required")
    db.add(SensitiveAccessLog(reference_no=g.reference_no, staff_username=user.username, role=user.role,
                              action=action, reason=reason or "unspecified"))
    db.commit()


@router.get("/admin/sensitive-access")
def sensitive_access(ref: Optional[str] = None, limit: int = Query(100, ge=1, le=500),
                     db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    q = db.query(SensitiveAccessLog)
    if ref:
        q = q.filter(SensitiveAccessLog.reference_no == ref)
    rows = q.order_by(SensitiveAccessLog.id.desc()).limit(limit).all()
    return [{"reference_no": r.reference_no, "staff": r.staff_username, "role": r.role, "action": r.action,
             "reason": r.reason, "at": r.created_at.isoformat() if r.created_at else None} for r in rows]


# ---------------------------------------------------------------- consent + data export
def record_consent(db: Session, citizen_id: str, reference_no: Optional[str], language: Optional[str]) -> None:
    db.add(Consent(citizen_id=citizen_id, reference_no=reference_no, purpose="grievance_processing",
                   notice_version=settings.CONSENT_NOTICE_VERSION, language=language))


@router.get("/my/data-export")
def my_data_export(db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    """The citizen's own data (right of access). Nothing about anyone else."""
    cid = _cid(user)
    gs = db.query(Grievance).filter(Grievance.citizen_id == cid).order_by(Grievance.created_at).all()
    refs = [g.reference_no for g in gs]
    originals = {o.reference_no: o.text for o in db.query(CitizenOriginal).filter(CitizenOriginal.reference_no.in_(refs))} if refs else {}
    hist = db.query(StatusHistory).filter(StatusHistory.grievance_id.in_(refs)).order_by(StatusHistory.timestamp).all() if refs else []
    return {
        "account": {"username": user.username, "full_name": user.full_name},
        "grievances": [{"reference_no": g.reference_no, "text": g.raw_text, "your_messages": originals.get(g.reference_no), "status": g.status, "taluka": g.taluka,
                        "locality": g.locality, "created_at": g.created_at.isoformat() if g.created_at else None} for g in gs],
        "status_history": [{"reference_no": h.grievance_id, "to_status": h.to_status,
                            "at": h.timestamp.isoformat() if h.timestamp else None} for h in hist],
        "ratings": [{"reference_no": r.reference_no, "stars": r.stars, "comment": r.comment}
                    for r in db.query(CitizenRating).filter(CitizenRating.citizen_id == cid).all()],
        "consents": [{"purpose": c.purpose, "notice_version": c.notice_version, "reference_no": c.reference_no,
                      "at": c.created_at.isoformat() if c.created_at else None}
                     for c in db.query(Consent).filter(Consent.citizen_id == cid).all()],
    }
