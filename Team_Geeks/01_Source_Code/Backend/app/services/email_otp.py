"""
Email one-time codes. Rules (all enforced here, in code):
  * 6 digits from `secrets`; only an HMAC(SECRET_KEY, "<challenge id>:<code>") is stored, never the code
  * valid EMAIL_OTP_TTL_MINUTES; at most EMAIL_OTP_MAX_ATTEMPTS wrong guesses, then the challenge is dead
  * one send per EMAIL_OTP_RESEND_SECONDS per user and purpose; at most EMAIL_OTP_MAX_PER_HOUR per address and purpose
  * a new code cancels the older one; a used code cannot be used again
  * the code is never logged in smtp/memory mode and is never returned by any API
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.db.models import AuditLog, EmailOtp, User, UserEmail
from app.services import email_sender
from app.services.email_sender import EmailSendError, mask, normalize_email

VERIFY_EMAIL = "VERIFY_EMAIL"
STAFF_LOGIN = "STAFF_LOGIN"
STAFF_ROLES = roles.EMAIL_CODE_ROLES
MFA_TOKEN_MINUTES = 10


class OtpError(Exception):
    def __init__(self, code: str, retry_after: int = 0):
        super().__init__(code)
        self.code, self.retry_after = code, retry_after


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)          # naive UTC, like the rest of the stored timestamps


def _hash(challenge_id: int, code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def issue(db: Session, purpose: str, user: User, email: str, language: str = "en") -> EmailOtp:
    email = normalize_email(email)                                  # ValueError("invalid_email")
    now = _now()
    last = (db.query(EmailOtp).filter(EmailOtp.purpose == purpose, EmailOtp.user_id == user.id)
            .order_by(EmailOtp.id.desc()).first())
    if last and last.created_at and (now - last.created_at).total_seconds() < settings.EMAIL_OTP_RESEND_SECONDS:
        raise OtpError("wait", max(1, int(settings.EMAIL_OTP_RESEND_SECONDS - (now - last.created_at).total_seconds())))
    recent = db.query(EmailOtp).filter(EmailOtp.purpose == purpose, EmailOtp.email == email,
                                       EmailOtp.created_at >= now - timedelta(hours=1)).count()
    if recent >= settings.EMAIL_OTP_MAX_PER_HOUR:
        raise OtpError("too_many", 3600)
    for old in db.query(EmailOtp).filter(EmailOtp.purpose == purpose, EmailOtp.user_id == user.id,
                                         EmailOtp.used_at.is_(None)).all():
        old.used_at = now                                           # a new code cancels the previous one
    code = f"{secrets.randbelow(10 ** 6):06d}"
    row = EmailOtp(purpose=purpose, user_id=user.id, email=email, code_hash="-", created_at=now,
                   expires_at=now + timedelta(minutes=settings.EMAIL_OTP_TTL_MINUTES))
    db.add(row)
    db.flush()
    row.code_hash = _hash(row.id, code)
    try:
        email_sender.send_code(email, code, language)
    except EmailSendError:
        row.used_at = now                                           # nothing was delivered: the challenge is void
        db.commit()
        raise OtpError("send_failed")
    db.commit()
    return row


def verify(db: Session, purpose: str, user: User, code: str) -> EmailOtp:
    """Returns the consumed challenge, or raises OtpError('invalid') / OtpError('locked')."""
    now = _now()
    code = (code or "").strip()
    row = (db.query(EmailOtp).filter(EmailOtp.purpose == purpose, EmailOtp.user_id == user.id, EmailOtp.used_at.is_(None))
           .order_by(EmailOtp.id.desc()).first())
    if not row or row.expires_at < now:
        raise OtpError("invalid")
    if row.attempts >= settings.EMAIL_OTP_MAX_ATTEMPTS:
        row.used_at = now
        db.commit()
        raise OtpError("locked")
    row.attempts += 1                                               # counted before comparing, so a crash cannot grant a free guess
    ok = len(code) == 6 and code.isdigit() and hmac.compare_digest(row.code_hash, _hash(row.id, code))
    if not ok:
        if row.attempts >= settings.EMAIL_OTP_MAX_ATTEMPTS:
            row.used_at = now
        db.commit()
        raise OtpError("invalid")
    row.used_at = now
    db.commit()
    return row


# ---------------------------------------------------------------- account email
def get_email(db: Session, user_id: int) -> Optional[UserEmail]:
    return db.query(UserEmail).filter(UserEmail.user_id == user_id).first()


def set_trusted_email(db: Session, user: User, email: str, via: str) -> UserEmail:
    email = normalize_email(email)
    row = get_email(db, user.id)
    if row:
        row.email, row.verified_at, row.verified_via = email, _now(), via
    else:
        row = UserEmail(user_id=user.id, email=email, verified_at=_now(), verified_via=via)
        db.add(row)
    return row


def email_taken_by_other(db: Session, email: str, user_id: int) -> bool:
    return db.query(UserEmail).filter(UserEmail.email == email, UserEmail.user_id != user_id,
                                      UserEmail.verified_at.isnot(None)).first() is not None


# ---------------------------------------------------------------- staff login second factor
def create_mfa_token(user: User, portal: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "typ": "mfa", "portal": portal, "iat": now, "exp": now + timedelta(minutes=MFA_TOKEN_MINUTES)},
                      settings.SECRET_KEY, algorithm="HS256")


def read_mfa_token(token: str) -> tuple:
    """(user id, portal the password was entered on)."""
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if data.get("typ") != "mfa":
            raise ValueError
        return int(data["sub"]), data.get("portal")
    except Exception:
        raise OtpError("invalid_token")


def staff_second_factor_needed(db: Session, user: User) -> Optional[UserEmail]:
    """None = normal login. A UserEmail = send a code there. Raises OtpError('email_not_set') when 2FA is required but missing."""
    mode = (settings.STAFF_EMAIL_2FA or "off").lower()
    if mode == "off" or user.role not in STAFF_ROLES:
        return None
    e = get_email(db, user.id)
    if e and e.verified_at:
        return e
    if mode == "required":
        raise OtpError("email_not_set")
    return None


def begin_staff_login(db: Session, user: User, portal: str, language: str = "en") -> dict:
    e = staff_second_factor_needed(db, user)
    if not e:
        return {}
    issue(db, STAFF_LOGIN, user, e.email, language)
    return {"mfa_required": True, "mfa_token": create_mfa_token(user, portal), "email_masked": mask(e.email),
            "expires_in": settings.EMAIL_OTP_TTL_MINUTES * 60, "resend_after": settings.EMAIL_OTP_RESEND_SECONDS}


def bootstrap_admin_email(db: Session) -> None:
    """ADMIN_EMAIL in the environment is the trust anchor that lets 'required' mode work without locking the admin out."""
    if not settings.ADMIN_EMAIL:
        return
    try:
        e = normalize_email(settings.ADMIN_EMAIL)
    except ValueError:
        return
    admin = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    if admin:
        cur = get_email(db, admin.id)
        if not cur or cur.email != e:
            set_trusted_email(db, admin, e, "CONFIG")
            db.add(AuditLog(actor="SYSTEM", tool_action="admin_email_bootstrap", affected_record=admin.username,
                            summary="Admin email set from ADMIN_EMAIL."))
            db.commit()
