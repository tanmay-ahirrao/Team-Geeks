"""v27.4 Track 3: your own account. Change password, log out (this device or all), edit your name.

Sessions are signed tokens. Two things end one before it expires:
  * "log out" on a device stores that token's id in `revoked_sessions`;
  * "log out everywhere", a password change and an admin password reset raise `users.token_version`, and every token
    issued under the old number stops working at once.
"""
import re
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.demo import DEMO_PASSWORDS, demo_mode
from app.core.ratelimit import limiter
from app.core.security import _bearer, create_token, get_current_user, require_roles, hash_password, verify_password
from app.db.models import AuditLog, RevokedSession, User
from app.core.password_rules import password_problem
from app.db.session import get_db

router = APIRouter()
CITIZEN = require_roles(roles.CITIZEN)
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
            "department_id": u.department_id, "is_active": u.is_active}


def _naive_utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _audit(db: Session, u: User, action: str, summary: str) -> None:
    db.add(AuditLog(actor=f"{u.role}:{u.username}", tool_action=action, affected_record=u.username, summary=summary))


# ---------------------------------------------------------------- change password
class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/auth/change-password")
def change_password(req: ChangePasswordRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Needs the current password. Ends every other session and returns a new token for this one.
    A wrong current password is a 400, not a 401, so that it does not look like an expired session."""
    wait = limiter.check(f"pw:{user.id}", 5)                      # five tries a minute per account
    if wait:
        raise HTTPException(429, "too_many_attempts", headers={"Retry-After": str(wait)})
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(400, "wrong_current_password")
    if req.new_password == req.current_password:
        raise HTTPException(400, "password_unchanged")
    if req.new_password in DEMO_PASSWORDS and not demo_mode():
        raise HTTPException(422, "publicly_known_password")
    if req.new_password.strip().lower() == user.username.lower():
        raise HTTPException(422, "password_is_username")
    problem = password_problem(req.new_password, user.username, user.full_name) if user.role == roles.CITIZEN else None
    if problem:
        raise HTTPException(422, problem)
    user.password_hash = hash_password(req.new_password)
    user.token_version = int(user.token_version or 0) + 1
    _audit(db, user, "change_password", "Password changed by the account owner; other sessions ended.")
    db.commit()
    db.refresh(user)
    return {"access_token": create_token(user), "user": _out(user), "other_sessions_ended": True}


# ---------------------------------------------------------------- log out
@router.post("/auth/logout")
def logout(creds: HTTPAuthorizationCredentials = Depends(_bearer), db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    """Ends the session this request was made with. Other devices stay signed in."""
    try:
        data = jwt.decode(creds.credentials, settings.SECRET_KEY, algorithms=["HS256"])
    except Exception:
        raise HTTPException(401, "Invalid or expired session")
    jti = data.get("jti")
    if not jti:                      # issued before v27.4: cannot be ended one by one; it expires on its own
        return {"revoked": False, "reason": "legacy_token"}
    db.query(RevokedSession).filter(RevokedSession.expires_at < _naive_utc_now()).delete()   # rows past their expiry
    if not db.get(RevokedSession, jti):
        db.add(RevokedSession(jti=jti, user_id=user.id,
                              expires_at=datetime.fromtimestamp(int(data["exp"]), timezone.utc).replace(tzinfo=None)))
    db.commit()
    return {"revoked": True}


@router.post("/auth/logout-all")
def logout_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Ends every session of this account, this one included."""
    user.token_version = int(user.token_version or 0) + 1
    _audit(db, user, "logout_all", "All sessions of this account were ended by its owner.")
    db.commit()
    return {"revoked": True, "all": True}


# ---------------------------------------------------------------- your name
class ProfileRequest(BaseModel):
    full_name: str = Field(max_length=150)


@router.patch("/auth/me")
def update_profile(req: ProfileRequest, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    """Citizens edit their own display name. Staff names are kept by an admin, because they appear in assignments."""
    name = " ".join(req.full_name.split())
    if _CONTROL.search(req.full_name) or len(name) > 150:
        raise HTTPException(422, "invalid_name")
    user.full_name = name
    db.commit()
    return _out(user)
