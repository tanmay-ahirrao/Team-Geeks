"""Cloudflare Turnstile. Does nothing until both keys are set; once set, a failed or unreachable check refuses."""
import requests
from fastapi import HTTPException

from app.core.config import settings

URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def enabled() -> bool:
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


def require(token: str) -> None:
    if not enabled():
        return
    try:
        r = requests.post(URL, data={"secret": settings.TURNSTILE_SECRET_KEY, "response": token or ""}, timeout=8)
        ok = r.json().get("success") is True
    except Exception:
        raise HTTPException(503, "captcha_unavailable")
    if not ok:
        raise HTTPException(400, "captcha_failed")
