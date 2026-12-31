"""Password hashing, JWT tokens and role-based access dependencies."""
from datetime import datetime, timedelta, timezone
from typing import Callable

import uuid

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.demo import DEMO_PASSWORDS, demo_allowed, has_demo_password
from app.db.models import RevokedSession, User
from app.db.session import get_db
from app.core.security_hash import hash_password, verify_password  # re-export

ROLES = roles.ROLES
_bearer = HTTPBearer(auto_error=False)


def create_token(user: User, demo: bool = None) -> str:
    """`demo` marks a session opened with a published demo password; it is only honoured locally."""
    if demo is None:
        demo = has_demo_password(user)
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.id), "role": user.role, "iat": now, "demo": demo,
               "jti": uuid.uuid4().hex, "tv": int(user.token_version or 0),       # v27.4: lets a session be revoked
               "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login required",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        data = jwt.decode(creds.credentials, settings.SECRET_KEY, algorithms=["HS256"],
                          options={"require": ["exp", "iat", "sub"]})
        if data.get("typ") == "mfa":                       # password was right but the email code was not entered yet
            raise ValueError("mfa token is not a session")
        # Tokens without the mark predate this check and could come from a demo password: sign in again.
        if "demo" not in data or (data["demo"] and not demo_allowed(request)):
            raise ValueError("session not allowed here")
        user = db.get(User, int(data["sub"]))
        # Revoked sessions. A token from before v27.4 has no number and counts as 0, so it works until the first revocation.
        if user and int(data.get("tv", 0)) != int(user.token_version or 0):
            raise ValueError("all sessions of this account were ended")
        if data.get("jti") and db.get(RevokedSession, data["jti"]):
            raise ValueError("this session was logged out")
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account disabled")
    # Fail closed: see roles.SENIOR_ALLOWED_PATHS.
    route_path = getattr(request.scope.get("route"), "path", None)
    if route_path and not route_path.startswith("/api/") and request.url.path.startswith("/api/"):
        route_path = "/api" + route_path
    route = (request.method, route_path)
    if (user.role == roles.SENIOR and request.url.path not in roles.SENIOR_ALLOWED_PATHS
            and route not in roles.SENIOR_ALLOWED_ROUTES):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this resource")
    return user


def _deny_unassigned_officer(user: User) -> User:
    """An officer's access comes from their department, so an account with none has no staff access."""
    if user.role == roles.JUNIOR and not user.department_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account has no department. Ask an admin to assign one.")
    return user


def current_case_viewer(user: User = Depends(get_current_user)) -> User:
    """For routes that citizens and staff share."""
    return _deny_unassigned_officer(user)


def require_roles(*allowed: str) -> Callable:
    def dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this resource")
        return _deny_unassigned_officer(user)
    dep.allowed_roles = allowed          # lets the permission tests find every staff route
    return dep


def config_problems(cfg=None) -> list:
    """Unsafe settings for a production deployment, as plain messages (never the secret values)."""
    cfg = cfg or settings
    out = []
    if cfg.SECRET_KEY.startswith("dev-only") or len(cfg.SECRET_KEY) < 32:
        out.append("SECRET_KEY must be set to a random 32+ char value")
    if not (cfg.DATA_ENCRYPTION_KEY or "").strip():
        out.append("DATA_ENCRYPTION_KEY must be set (a Fernet key); it is not derived from SECRET_KEY in prod")
    origins = [o.strip() for o in (cfg.ALLOWED_ORIGINS or "").split(",") if o.strip()]
    if not origins or "*" in origins:
        out.append("ALLOWED_ORIGINS must list your domain(s), not be empty or contain *")
    if cfg.DEMO_MODE:
        out.append("DEMO_MODE is for a local demo and cannot be used with ENV=prod")
    if cfg.ADMIN_PASSWORD in DEMO_PASSWORDS:
        out.append("ADMIN_PASSWORD is a published demo password; choose another")
    elif len(cfg.ADMIN_PASSWORD or "") < 10:
        out.append("ADMIN_PASSWORD (10+ chars) must be set")
    if cfg.DATABASE_URL.lower().startswith("sqlite"):
        out.append("DATABASE_URL is SQLite; use PostgreSQL in prod")
    if (cfg.STAFF_EMAIL_2FA or "off").lower() != "off" and (cfg.EMAIL_BACKEND or "console").lower() != "smtp":
        out.append("STAFF_EMAIL_2FA needs EMAIL_BACKEND=smtp (console only prints codes to the log)")
    if (cfg.STAFF_EMAIL_2FA or "off").lower() == "required" and not cfg.ADMIN_EMAIL:
        out.append("STAFF_EMAIL_2FA=required needs ADMIN_EMAIL, or the admin could not log in")
    return out


def validate_runtime_config():
    """ENV must be exactly dev or prod (a typo such as 'production' used to skip every prod check).
    In prod any problem stops the start; in dev the same problems are only logged."""
    import logging
    if settings.ENV not in ("dev", "prod"):
        raise RuntimeError("ENV must be 'dev' or 'prod'")
    problems = config_problems()
    if settings.ENV == "prod":
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))
    elif problems:
        logging.getLogger("app").warning("Dev configuration would be refused in prod: %s", "; ".join(problems))
