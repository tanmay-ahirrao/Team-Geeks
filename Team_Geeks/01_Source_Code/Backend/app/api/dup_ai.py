"""AI duplicate suggestions, at /api/dup-ai. Off unless DUP_AI_ENABLED."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.ratelimit import limit
from app.core.security import require_roles
from app.db.models import User
from app.db.session import get_db
from app.services import dup_ai

STAFF = require_roles(*roles.CASE_STAFF)


def _enabled(user: User = Depends(STAFF)):
    if not settings.DUP_AI_ENABLED:
        raise HTTPException(404, "not_found")


router = APIRouter(prefix="/dup-ai", dependencies=[Depends(_enabled)])


class Decision(BaseModel):
    other: str = Field(max_length=50)
    same: bool


def _case(ref: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    g = dup_ai.visible_case(db, user, ref)
    if g is None:
        raise HTTPException(404, "not_found")
    return g


@router.get("/cases/{ref}")
def count(g=Depends(_case), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return {"borderline": len(dup_ai.borderline(db, user, g))}      # no AI call


@router.post("/cases/{ref}/check", dependencies=[Depends(limit("dup_ai", 20))])
def check(g=Depends(_case), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return dup_ai.check(db, user, g)


@router.post("/cases/{ref}/decide")
def decide(body: Decision, g=Depends(_case), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    if not dup_ai.decide(db, user, g, body.other, body.same):
        raise HTTPException(409, "This pair can no longer be grouped. Refresh the case.")
    return {"same": body.same}
