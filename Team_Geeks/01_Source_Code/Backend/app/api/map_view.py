"""Staff map routes (PRD Phase 4). Admins may pick any department; juniors only their own."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core import roles
from app.core.security import require_roles
from app.db.models import User
from app.db.session import get_db
from app.services import map_clusters

router = APIRouter()
STAFF = require_roles(roles.JUNIOR, roles.ADMIN)
MAP_DAYS = (30, 90, 365)


def _department(user: User, requested: Optional[str]) -> Optional[str]:
    """The department to show. None means all of them, which only an admin can get."""
    if user.role == "ADMIN":
        return requested or None
    if requested and requested != user.department_id:
        raise HTTPException(403, "You can only see your own department.")
    return user.department_id


@router.get("/analytics/map/clusters")
def map_groups(days: int = Query(90), department_id: Optional[str] = Query(None, max_length=50),
               db: Session = Depends(get_db), user: User = Depends(STAFF)):
    if days not in MAP_DAYS:
        raise HTTPException(422, "days must be 30, 90 or 365")
    data = map_clusters.clusters(db, user, days, _department(user, department_id))
    for hotspot in data["hotspots"]:
        del hotspot["refs"]
    return data


@router.get("/analytics/map/points")
def map_points(department_id: Optional[str] = Query(None, max_length=50),
               db: Session = Depends(get_db), user: User = Depends(STAFF)):
    department = _department(user, department_id)
    if not department:
        raise HTTPException(422, "department_id is required")
    return map_clusters.points(db, user, department)
