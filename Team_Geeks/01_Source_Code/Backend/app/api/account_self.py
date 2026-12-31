"""What a citizen can do for themself: reset a forgotten password by email, and delete their account."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.api.email_login import OTP_LIMIT, _email, _require_on
from app.core import captcha
from app.core.config import settings
from app.core.demo import DEMO_PASSWORDS
from app.core.security import hash_password, require_roles
from app.db.models import AuditLog, User, UserEmail
from app.core.password_rules import password_problem
from app.db.session import get_db
from app.services import email_otp as svc
from app.services.erasure import erase_account, open_cases

router = APIRouter()
CITIZEN = require_roles(roles.CITIZEN)
PURPOSE = "PWD_RESET"


class Forgot(BaseModel):
    email: str = Field(max_length=254)
    language: Optional[str] = None
    captcha: str = Field(default="", max_length=4000)


class Reset(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(max_length=12)
    new_password: str = Field(min_length=8, max_length=128)


class Delete(BaseModel):
    confirm: str = Field(max_length=20)


def _citizen(db: Session, email: str) -> Optional[User]:
    row = db.query(UserEmail).filter(UserEmail.email == email, UserEmail.verified_at.isnot(None)).first()
    u = db.get(User, row.user_id) if row else None
    return u if u and u.role == roles.CITIZEN and u.is_active else None


@router.post("/auth/password/forgot", dependencies=[OTP_LIMIT])
def forgot(req: Forgot, db: Session = Depends(get_db)):
    _require_on()
    captcha.require(req.captcha)
    email = _email(req.email)
    u = _citizen(db, email)
    if u is not None:
        try:
            svc.issue(db, PURPOSE, u, email, req.language if req.language in ("en", "mr", "hi") else "en")
        except svc.OtpError as e:
            if e.code == "send_failed":
                raise HTTPException(503, "email_send_failed")
    return {"sent": True}          # the same for every address


@router.post("/auth/password/reset", dependencies=[OTP_LIMIT])
def reset(req: Reset, db: Session = Depends(get_db)):
    _require_on()
    u = _citizen(db, _email(req.email))
    if u is None:
        raise HTTPException(400, "invalid_or_expired_code")
    if req.new_password in DEMO_PASSWORDS:
        raise HTTPException(422, "password_publicly_known")
    problem = password_problem(req.new_password, u.username, u.full_name)
    if problem:
        raise HTTPException(422, problem)
    try:
        row = svc.verify(db, PURPOSE, u, req.code)
    except svc.OtpError:
        raise HTTPException(400, "invalid_or_expired_code")
    if row.email != _email(req.email):
        raise HTTPException(400, "invalid_or_expired_code")
    u.password_hash = hash_password(req.new_password)
    u.token_version = int(u.token_version or 0) + 1                # old sessions end
    db.add(AuditLog(actor=f"CITIZEN:{u.username}", tool_action="password_reset", affected_record=u.username,
                    summary="Password reset with an email code."))
    db.commit()
    return {"reset": True, "username": u.username}


@router.post("/my/delete-account")
def delete_account(req: Delete, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    if not settings.ACCOUNT_DELETION_ENABLED:
        raise HTTPException(404, "not_found")
    if req.confirm != "DELETE":
        raise HTTPException(422, "confirmation_required")
    if open_cases(db, f"citizen_{user.id}"):
        raise HTTPException(409, "open_cases")
    u = db.get(User, user.id)
    erased = erase_account(db, u)
    db.commit()
    return {"deleted": True, "cases_erased": erased}
