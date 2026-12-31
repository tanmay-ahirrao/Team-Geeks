"""Disable accounts that still use a published demo password (outside local demo mode).

Idempotent. Never prints passwords. The admin account named by ADMIN_USERNAME is left to seed_users(), which replaces
its password from ADMIN_PASSWORD and re-enables it; disabling it here would remove the only way back in.
Each check costs one password hash per demo password per user (~0.2 s per user), so startup runs it only for
small databases; scripts/disable_demo_accounts.py has no limit.
"""
import logging

from app.core.config import settings
from app.core.demo import has_demo_password
from app.db.models import AuditLog, User

logger = logging.getLogger("app")
STARTUP_MAX_USERS = 2000


def disable_demo_accounts(db, limit=None) -> list:
    users = db.query(User).filter(User.is_active == True).order_by(User.id).all()   # noqa: E712
    if limit is not None and len(users) > limit:
        logger.warning("Demo-password check skipped at startup: %d active users (limit %d). "
                       "Run: python -m scripts.disable_demo_accounts", len(users), limit)
        return []
    hit = []
    for u in users:
        if u.username == settings.ADMIN_USERNAME:
            continue
        if has_demo_password(u):
            u.is_active = False
            db.add(AuditLog(actor="SYSTEM", tool_action="disable_demo_account", affected_record=u.username,
                            summary="Account used a published demo password; disabled. An admin must set a new password and re-enable it."))
            hit.append(u.username)
    if hit:
        db.commit()
        logger.warning("Disabled %d account(s) that used a published demo password: %s", len(hit), ", ".join(hit))
    return hit
