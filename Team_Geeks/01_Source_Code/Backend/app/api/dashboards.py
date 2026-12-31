"""PRD v6 Track 13 routes."""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.core.security import require_roles
from app.db.models import User
from app.db.session import get_db
from app.services import admin_edit, dashboards

router = APIRouter()
STAFF = require_roles(*roles.CASE_STAFF)
ADMIN = require_roles(roles.ADMIN)


class ReadRequest(BaseModel):
    ids: Optional[List[int]] = Field(default=None, max_length=200)


class AdminEdit(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    department_id: Optional[str] = Field(default=None, max_length=50)
    owner_user_id: Optional[int] = None
    worker_id: Optional[int] = None
    state: Optional[str] = Field(default=None, max_length=20)
    urgency: Optional[str] = Field(default=None, pattern="^L[1-6]$")
    due_date: Optional[datetime] = None


@router.get("/dashboard")
def get_dashboard(junior_id: Optional[int] = None, department_id: Optional[str] = None,
                  db: Session = Depends(get_db), user: User = Depends(STAFF)):
    if user.role == roles.ADMIN:
        return dashboards.admin(db, user)
    if user.role == roles.SENIOR:
        return dashboards.senior(db, user, junior_id, department_id)
    return dashboards.junior(db, user)


@router.get("/notifications")
def get_notifications(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return dashboards.inbox(db, user)


@router.post("/notifications/read")
def read_notifications(req: ReadRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return dashboards.mark_read(db, user, req.ids)


@router.get("/admin/account-tree")
def get_account_tree(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return dashboards.account_tree(db)


@router.get("/admin/grievances/{ref_no}/edit")
def get_edit_form(ref_no: str, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return admin_edit.form(db, ref_no)


@router.post("/admin/grievances/{ref_no}/edit")
def post_edit(ref_no: str, req: AdminEdit, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return admin_edit.apply(db, user, ref_no, req.reason.strip(), department_id=req.department_id,
                            owner_user_id=req.owner_user_id, worker_id=req.worker_id, state=req.state,
                            level=req.urgency, due_date=req.due_date)
