"""Passwordless citizen sign-in: an email address and a one-time code. Off unless CITIZEN_EMAIL_LOGIN is set.

Staff never sign in this way. Both steps answer the same for known, unknown and staff addresses, so they cannot be
used to find out who has an account. A new address gets an inactive account that only a correct code activates."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.core import captcha
from app.core.config import settings
from app.core.ratelimit import limit
from app.core.security import create_token, hash_password
from app.db.models import AuditLog, User, UserEmail
from app.db.session import get_db
from app.services import email_otp as svc
from app.services.email_sender import normalize_email

router = APIRouter()
OTP_LIMIT = Depends(limit("otp", settings.RATE_LIMIT_OTP_PER_MIN))
PURPOSE = "CITIZEN_LOGIN"


class CodeRequest(BaseModel):
    email: str = Field(max_length=254)
    language: Optional[str] = None
    captcha: str = Field(default="", max_length=4000)
    portal: Optional[str] = None


class CodeVerify(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(max_length=12)
    full_name: str = Field(default="", max_length=150)
    portal: Optional[str] = None


def _require_on() -> None:
    if not settings.CITIZEN_EMAIL_LOGIN:
        raise HTTPException(404, "not_found")
    # With the console backend in production no code would ever arrive.
    if settings.ENV == "prod" and (settings.EMAIL_BACKEND or "").lower() != "smtp":
        raise HTTPException(503, "email_send_failed")


def _require_citizen_portal(portal: Optional[str]) -> None:
    """Same answer as a wrong password at /auth/login."""
    if not roles.portal_accepts(portal, roles.CITIZEN):
        raise HTTPException(401, "Incorrect username or password")


def _email(raw: str) -> str:
    try:
        return normalize_email(raw)
    except ValueError:
        raise HTTPException(422, "invalid_email")


def _pending_name(email: str) -> str:
    """Keyed, so nobody can register this username in advance."""
    return "em_" + hmac.new(settings.SECRET_KEY.encode(), email.encode(), hashlib.sha256).hexdigest()[:24]


def _account(db: Session, email: str, create: bool) -> Optional[User]:
    """The citizen this address signs in to; None when it must not sign in (staff, or a disabled account)."""
    row = db.query(UserEmail).filter(UserEmail.email == email, UserEmail.verified_at.isnot(None)).first()
    if row:
        u = db.get(User, row.user_id)
        return u if u and u.role == roles.CITIZEN and u.is_active else None
    u = db.query(User).filter(User.username == _pending_name(email)).first()
    if u is None and create:
        u = User(username=_pending_name(email), full_name="", role=roles.CITIZEN, is_active=False,
                 password_hash=hash_password(secrets.token_urlsafe(32)))
        db.add(u)
        db.commit()
    # An account under this name that once had a verified address is not a pending one.
    if u is None or u.role != roles.CITIZEN or svc.get_email(db, u.id) is not None:
        return None
    return u


@router.get("/auth/email/status")
def status():
    return {"enabled": bool(settings.CITIZEN_EMAIL_LOGIN), "account_deletion": bool(settings.ACCOUNT_DELETION_ENABLED),
            "captcha_site_key": settings.TURNSTILE_SITE_KEY if captcha.enabled() else ""}


@router.post("/auth/email/request", dependencies=[OTP_LIMIT])
def request_code(req: CodeRequest, db: Session = Depends(get_db)):
    _require_on()
    _require_citizen_portal(req.portal)
    captcha.require(req.captcha)
    email = _email(req.email)
    u = _account(db, email, create=True)
    if u is not None:
        try:
            svc.issue(db, PURPOSE, u, email, req.language if req.language in ("en", "mr", "hi") else "en")
        except svc.OtpError as e:
            if e.code == "send_failed":
                raise HTTPException(503, "email_send_failed")
            # "wait" and "too_many" stay silent: saying so would show that this address is in use.
    return {"sent": True, "expires_in": settings.EMAIL_OTP_TTL_MINUTES * 60,
            "resend_after": settings.EMAIL_OTP_RESEND_SECONDS}


@router.post("/auth/email/verify", dependencies=[OTP_LIMIT])
def verify_code(req: CodeVerify, db: Session = Depends(get_db)):
    _require_on()
    _require_citizen_portal(req.portal)
    email = _email(req.email)
    bad = HTTPException(400, "invalid_or_expired_code")
    u = _account(db, email, create=False)
    if u is None:
        raise bad
    try:
        row = svc.verify(db, PURPOSE, u, req.code)
    except svc.OtpError:
        raise bad
    if row.email != email or svc.email_taken_by_other(db, email, u.id):
        raise bad
    if not u.is_active:                       # first sign-in
        u.is_active = True
        u.full_name = req.full_name.strip()
        svc.set_trusted_email(db, u, email, "OTP")
    db.add(AuditLog(actor=f"CITIZEN:{u.username}", tool_action="citizen_email_login", affected_record=u.username,
                    summary="Signed in with an email code."))
    db.commit()
    return {"access_token": create_token(u, demo=False),
            "user": {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
                     "department_id": u.department_id, "is_active": u.is_active}}
