"""Email OTP endpoints: verify your own email, finish a staff login, and let an admin set a staff member's email."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.ratelimit import otp_allow, otp_guesses
from app.core.security import create_token, get_current_user, require_roles
from app.db.models import AuditLog, User
from app.db.session import get_db
from app.services import email_otp as svc
from app.services.email_sender import mask, normalize_email

router = APIRouter()
ADMIN = require_roles(roles.ADMIN)


def _lang(v: Optional[str]) -> str:
    return v if v in ("en", "mr", "hi") else "en"


def raise_for(e: svc.OtpError):
    """One place that turns service errors into HTTP answers (no detail that helps an attacker)."""
    if e.code in ("wait", "too_many"):
        raise HTTPException(429, e.code, headers={"Retry-After": str(e.retry_after)})
    if e.code == "send_failed":
        raise HTTPException(503, "email_send_failed")
    if e.code == "email_not_set":
        raise HTTPException(403, "mfa_email_not_set")
    if e.code == "locked":
        raise HTTPException(429, "too_many_attempts")
    raise HTTPException(400, "invalid_or_expired_code")


def _mfa_limit(request: Request, token: str) -> None:
    try:
        uid = svc.read_mfa_token(token)[0]           # signature and expiry checked
    except svc.OtpError:
        uid = None
    otp_allow(request, uid)


def _user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
            "department_id": u.department_id, "is_active": u.is_active}


# ---------------------------------------------------------------- your own email
class EmailRequest(BaseModel):
    email: str = Field(max_length=254)
    language: Optional[str] = None


class CodeRequest(BaseModel):
    code: str = Field(max_length=12)


@router.get("/me/email")
def my_email(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e = svc.get_email(db, user.id)
    return {"email_masked": mask(e.email) if e else None, "verified": bool(e and e.verified_at),
            "verified_via": e.verified_via if e else None}


@router.post("/me/email/request")
def request_email_code(req: EmailRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    otp_allow(request, user.id)
    try:
        email = normalize_email(req.email)
    except ValueError:
        raise HTTPException(422, "invalid_email")
    try:
        svc.issue(db, svc.VERIFY_EMAIL, user, email, _lang(req.language))
    except svc.OtpError as e:
        raise_for(e)
    # Same answer whether or not the address already belongs to someone else (no account discovery).
    return {"sent": True, "email_masked": mask(email), "expires_in": settings.EMAIL_OTP_TTL_MINUTES * 60,
            "resend_after": settings.EMAIL_OTP_RESEND_SECONDS}


@router.post("/me/email/verify")
def verify_email_code(req: CodeRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    otp_allow(request, user.id)
    try:
        with otp_guesses(request, "email", svc.OtpError):
            row = svc.verify(db, svc.VERIFY_EMAIL, user, req.code)
    except svc.OtpError as e:
        raise_for(e)
    if svc.email_taken_by_other(db, row.email, user.id):
        raise HTTPException(409, "email_in_use")                    # only someone who read the code ever sees this
    svc.set_trusted_email(db, user, row.email, "OTP")
    db.add(AuditLog(actor=f"{user.role}:{user.username}", tool_action="email_verified", affected_record=user.username,
                    summary="Email address verified by one-time code."))
    db.commit()
    return {"verified": True, "email_masked": mask(row.email)}


# ---------------------------------------------------------------- staff login, second step
class MfaVerify(BaseModel):
    mfa_token: str = Field(max_length=2000)
    code: str = Field(max_length=12)
    portal: Optional[str] = None


class MfaResend(BaseModel):
    mfa_token: str = Field(max_length=2000)
    portal: Optional[str] = None
    language: Optional[str] = None


def _mfa_user(db: Session, token: str, portal: Optional[str]) -> User:
    try:
        uid, first_step_portal = svc.read_mfa_token(token)
    except svc.OtpError:
        raise HTTPException(401, "mfa_session_expired")
    u = db.get(User, uid)
    # the same portal at both steps, and still the right one for the account's role now
    if (not u or not u.is_active or portal != first_step_portal or not roles.portal_accepts(portal, u.role)
            or u.role not in roles.EMAIL_CODE_ROLES):
        raise HTTPException(401, "mfa_session_expired")
    return u


@router.post("/auth/login/verify")
def login_verify(req: MfaVerify, request: Request, db: Session = Depends(get_db)):
    _mfa_limit(request, req.mfa_token)
    u = _mfa_user(db, req.mfa_token, req.portal)
    try:
        with otp_guesses(request, "login", svc.OtpError):
            svc.verify(db, svc.STAFF_LOGIN, u, req.code)
    except svc.OtpError as e:
        raise_for(e)
    db.add(AuditLog(actor=f"{u.role}:{u.username}", tool_action="staff_login_2fa", affected_record=u.username,
                    summary="Staff login completed with an email code."))
    db.commit()
    return {"access_token": create_token(u), "user": _user_out(u)}


@router.post("/auth/login/resend")
def login_resend(req: MfaResend, request: Request, db: Session = Depends(get_db)):
    _mfa_limit(request, req.mfa_token)
    u = _mfa_user(db, req.mfa_token, req.portal)
    e = svc.get_email(db, u.id)
    if not e or not e.verified_at:
        raise HTTPException(401, "mfa_session_expired")
    try:
        svc.issue(db, svc.STAFF_LOGIN, u, e.email, _lang(req.language))
    except svc.OtpError as er:
        raise_for(er)
    return {"sent": True, "email_masked": mask(e.email), "resend_after": settings.EMAIL_OTP_RESEND_SECONDS}


# ---------------------------------------------------------------- admin: set a staff member's email
class AdminEmail(BaseModel):
    email: str = Field(max_length=254)


@router.put("/admin/users/{user_id}/email")
def admin_set_email(user_id: int, req: AdminEmail, db: Session = Depends(get_db), admin: User = Depends(ADMIN)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    try:
        email = normalize_email(req.email)
    except ValueError:
        raise HTTPException(422, "invalid_email")
    if svc.email_taken_by_other(db, email, u.id):
        raise HTTPException(409, "email_in_use")
    svc.set_trusted_email(db, u, email, "ADMIN")
    db.add(AuditLog(actor=f"ADMIN:{admin.username}", tool_action="admin_set_email", affected_record=u.username,
                    summary=f"Email for {u.username} set by an administrator ({mask(email)})."))
    db.commit()
    return {"user_id": u.id, "email_masked": mask(email), "verified_via": "ADMIN"}
