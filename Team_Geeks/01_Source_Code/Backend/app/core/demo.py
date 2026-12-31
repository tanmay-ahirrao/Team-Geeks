"""The publicly known demo passwords, and the only situation in which they work.

All three must hold: DEMO_MODE=true, ENV=dev, and the request comes from the same machine. The check is made at
sign-in against the password typed, so it covers any account already in the database that still has one.
"""
from app.core.config import settings
from app.core.security_hash import verify_password

DEMO_PASSWORDS = ("Admin@12345", "Officer@12345", "Citizen@12345")
LOCAL_CLIENTS = {"127.0.0.1", "::1"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_FORWARDED = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")


def demo_mode() -> bool:
    return bool(settings.DEMO_MODE) and settings.ENV == "dev"


def demo_allowed(request) -> bool:
    """Demo mode, asked for from this machine directly (a proxy or tunnel on this machine does not count)."""
    return (demo_mode() and request.client is not None and request.client.host in LOCAL_CLIENTS
            and request.url.hostname in LOCAL_HOSTS and not any(h in request.headers for h in _FORWARDED))


def has_demo_password(user) -> bool:
    return any(verify_password(p, user.password_hash) for p in DEMO_PASSWORDS)
