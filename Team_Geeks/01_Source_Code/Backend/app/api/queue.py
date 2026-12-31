"""Track D: staff-only queue API. 404 while QUEUE_RANKING_ENABLED is off."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.security import require_roles
from app.db.models import User
from app.db.session import get_db
from app.services import queue_ranking

router = APIRouter()
STAFF = require_roles(*roles.CASE_STAFF)


def _enabled():
    if not settings.QUEUE_RANKING_ENABLED:
        raise HTTPException(404, "not_found")


@router.get("/queue", dependencies=[Depends(_enabled)])
def queue(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
          db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return queue_ranking.queue_for(db, user, limit=limit, offset=offset)


@router.get("/queue/alerts", dependencies=[Depends(_enabled)])
def alerts(limit: int = Query(100, ge=1, le=300), offset: int = Query(0, ge=0),
           db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return queue_ranking.alerts_for(db, user, limit=limit, offset=offset)
