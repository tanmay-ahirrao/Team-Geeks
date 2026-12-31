"""Mounted at /api/agents/duplicate/. Read-only: an officer removes a member with the existing reject endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core import roles
from app.agents.duplicate import service
from app.agents.duplicate.models import AgDuplicatePair
from app.core.config import settings
from app.core.security import require_roles
from app.db.models import Grievance, Incident, IncidentMember, User
from app.db.session import get_db
from app.services import staff_scope
from app.services.clustering import is_sensitive_case

router = APIRouter()
STAFF = require_roles(*roles.CASE_STAFF)
LABELS = {"same": "AI says same", "different": "AI says different", "unsure": "AI is unsure"}


def _enabled():
    if not (settings.AGENTS_ENABLED and settings.AGENT_DUPLICATE_ENABLED):
        raise HTTPException(404, "not_found")


@router.get("/incidents/{incident_id}", dependencies=[Depends(_enabled)])
def view(incident_id: int, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "not_found")
    members = db.query(IncidentMember).filter(IncidentMember.incident_id == incident_id).all()
    cases = {g.reference_no: g for g in db.query(Grievance).filter(
        Grievance.reference_no.in_([m.grievance_id for m in members]))}
    mine = set(cases) if user.role == roles.ADMIN else staff_scope.allowed_refs(db, user, cases)
    if not mine:
        raise HTTPException(404, "not_found")        # none of this group's cases is the officer's own
    root_ok = incident.root_grievance_id in mine
    out = []
    for m in members:
        g = cases.get(m.grievance_id)
        if g is None or m.grievance_id not in mine or is_sensitive_case(g, db) or m.grievance_id == incident.root_grievance_id:
            continue
        row = service.find_pair(db, m.grievance_id, incident.root_grievance_id)
        quotes = {r: q for r, q in ({row.ref_a: row.quote_a, row.ref_b: row.quote_b} if row else {}).items() if r in mine}
        out.append({"member_id": m.id, "reference_no": m.grievance_id, "status": m.status,
                    "compared_with": incident.root_grievance_id if root_ok else None, "verdict": row.verdict if row else None,
                    "label": LABELS[row.verdict] if row else None, "judged_by": row.judged_by if row else None,
                    "quotes": quotes})
    return {"incident_id": incident_id, "members": out,
            "distinct_extra_citizens": service.distinct_extra_citizens(db, incident_id)}


@router.get("/cases/{ref}", dependencies=[Depends(_enabled)])
def case_pairs(ref: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Every verdict about one case, so an officer can see what an 'unsure' flag refers to."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if not g or is_sensitive_case(g, db) or (user.role != roles.ADMIN and not staff_scope.allowed_refs(db, user, [ref])):
        raise HTTPException(404, "not_found")
    rows = db.query(AgDuplicatePair).filter(or_(AgDuplicatePair.ref_a == ref, AgDuplicatePair.ref_b == ref))
    out = []
    for r in rows.order_by(AgDuplicatePair.id):
        other = db.query(Grievance).filter(Grievance.reference_no == (r.ref_b if r.ref_a == ref else r.ref_a)).first()
        if other is not None and not is_sensitive_case(other, db) and (
                user.role == roles.ADMIN or staff_scope.allowed_refs(db, user, [other.reference_no])):
            out.append({"other": other.reference_no, "verdict": r.verdict, "label": "Officer says different" if r.judged_by == "officer" else LABELS[r.verdict],
                        "judged_by": r.judged_by})
    return {"reference_no": ref, "pairs": out}
