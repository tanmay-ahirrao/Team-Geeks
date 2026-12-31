"""Mounted by the loader at /api/agents/assessor/."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.agents.assessor.models import AgAssessment, AgQuestion
from app.agents.assessor.questions import QUESTIONS
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.caseview import build_case_view
from app.core.config import settings
from app.core.observability import redact_pii
from app.core.security import require_roles
from app.db.models import Grievance, User
from app.db.session import get_db
from app.services import tasks as task_service, urgency
from app.services.safety_guard import safety_guard

router = APIRouter()
CITIZEN = require_roles(roles.CITIZEN)
STAFF = require_roles(*roles.CASE_STAFF)


class Answers(BaseModel):
    answers: dict[str, str] = Field(min_length=1, max_length=2)


def _enabled():
    if not (settings.AGENTS_ENABLED and settings.AGENT_ASSESSOR_ENABLED):
        raise HTTPException(404, "not_found")


TYPES = {"danger": "yesno", "vulnerable": "yesno", "essential_service": "yesno", "people_affected": "number"}


def _own(db: Session, ref: str, user: User) -> Grievance:
    g = db.query(Grievance).filter(Grievance.reference_no == ref,
                                   Grievance.citizen_id == f"citizen_{user.id}").first()
    if not g:
        raise HTTPException(404, "not_found")
    return g


@router.get("/{ref}/questions", dependencies=[Depends(_enabled)])
def questions(ref: str, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    _own(db, ref, user)
    q = db.query(AgQuestion).filter_by(reference_no=ref).first()
    if not q:
        return {"questions": [], "answered": []}
    case = build_case_view(db, ref)
    lang = case.language
    if q.answers_json is not None:              # what was kept (redacted); nothing for sensitive cases
        kept = {} if case.sensitive else json.loads(q.answers_json)
        return {"questions": [], "answered": [{"factor": f, "text": QUESTIONS[f][lang], "answer": a}
                                              for f, a in kept.items() if f in QUESTIONS]}
    return {"questions": [{"factor": f, "text": QUESTIONS[f][lang], "type": TYPES.get(f, "text")}
                          for f in json.loads(q.factors_json)], "answered": []}


@router.post("/{ref}/answers", dependencies=[Depends(_enabled)])
def answer(ref: str, req: Answers, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    g = _own(db, ref, user)
    q = db.query(AgQuestion).filter_by(reference_no=ref).first()
    if not q or q.answers_json is not None:
        raise HTTPException(409, "no_open_questions")
    clean = {k: " ".join(v.split()) for k, v in req.answers.items()}
    if any(k not in json.loads(q.factors_json) or not v or len(v) > 300 for k, v in clean.items()):
        raise HTTPException(422, "invalid_answers")
    input_id = f"answer:{q.id}"
    guard = safety_guard.inspect("\n".join(clean.values()))
    floor = urgency.safety_floor(guard)
    if floor:
        urgency.apply(db, g, input_id=input_id, source="safety_guard", floor=floor,
                      reason=guard.escalation_rule, safety_doubt=True)
    # A sensitive answer is neither stored nor sent to the model; the raised level flags it for an officer.
    keep = {} if guard.is_sensitive else {k: str(redact_pii(v)) for k, v in clean.items()}
    q.answers_json = json.dumps(keep, ensure_ascii=False)
    db.commit()
    if keep:
        DbEventBus().publish("assessment.answered", ref, {"answer_id": q.id}, f"assessment.answered:{q.id}")
    return {"received": True, "urgent_help": "112" if floor else None}


@router.get("/{ref}", dependencies=[Depends(_enabled)])
def view(ref: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if not g:
        raise HTTPException(404, "not_found")
    if user.role == roles.JUNIOR:
        if not user.department_id:
            raise HTTPException(404, "not_found")
        if task_service.enabled():
            if not task_service.tasks_for_user(db, ref, user):
                raise HTTPException(404, "not_found")
        elif user.department_id not in (g.department_id, g.secondary_department_id):
            raise HTTPException(404, "not_found")
    from app.services import staff_scope
    if not staff_scope.can_see(db, user, g):
        raise HTTPException(404, "not_found")
    case = build_case_view(db, ref)
    rows = [] if case.sensitive else db.query(AgAssessment).filter_by(reference_no=ref).order_by(AgAssessment.id)
    return {**urgency.assessment(g),
            "quotes": [{"input": r.input_id, "factors": json.loads(r.factors_json)} for r in rows]}
