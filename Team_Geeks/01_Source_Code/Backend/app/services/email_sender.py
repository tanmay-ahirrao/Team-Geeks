"""
Sends the one-time-code email. Three backends, chosen by EMAIL_BACKEND:
  console  prints the message (including the code) to the server log. Development only; production refuses to boot with it
           when email 2FA is required.
  smtp     real delivery through any SMTP account. The code is NEVER logged in this mode.
  memory   keeps messages in `outbox` (used by tests).
"""
import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from typing import List

from app.core.config import settings

logger = logging.getLogger(__name__)
outbox: List[EmailMessage] = []

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,24}$")


class EmailSendError(Exception):
    """Delivery failed. The message never contains credentials or provider text."""


def normalize_email(raw: str) -> str:
    e = (raw or "").strip().lower()
    if len(e) > 254 or not EMAIL_RE.match(e) or ".." in e:       # the regex also rules out CR/LF and spaces
        raise ValueError("invalid_email")
    return e


def mask(email: str) -> str:
    name, _, dom = email.partition("@")
    return f"{name[:1]}{'*' * max(1, len(name) - 1)}@{dom}"


MESSAGES = {
    "en": ("Your verification code", "Your Shikayat Sarathi verification code is {code}.\nIt is valid for {minutes} minutes. "
           "Do not share it with anyone. If you did not ask for it, ignore this email."),
    "mr": ("तुमचा पडताळणी कोड", "तुमचा शिकायत सारथी पडताळणी कोड {code} आहे.\nतो {minutes} मिनिटे वैध आहे. "
           "हा कोड कोणालाही सांगू नका. तुम्ही मागितला नसल्यास हा ईमेल दुर्लक्षित करा."),
    "hi": ("आपका सत्यापन कोड", "आपका शिकायत सारथी सत्यापन कोड {code} है।\nयह {minutes} मिनट तक मान्य है। "
           "इसे किसी को न बताएँ। यदि आपने इसे नहीं माँगा है तो इस ईमेल को अनदेखा करें।"),
}


def send_code(to: str, code: str, language: str = "en") -> None:
    subject, body = MESSAGES.get(language, MESSAGES["en"])
    msg = EmailMessage()
    msg["To"] = to
    msg["From"] = settings.EMAIL_FROM or settings.SMTP_USER or "no-reply@localhost"
    msg["Subject"] = subject
    msg.set_content(body.format(code=code, minutes=settings.EMAIL_OTP_TTL_MINUTES))
    backend = (settings.EMAIL_BACKEND or "console").lower()
    if backend == "memory":
        outbox.append(msg)
    elif backend == "smtp":
        _smtp(msg)
    else:
        if settings.ENV == "prod":      # never write a sign-in code or a full address to production logs
            local, _, dom = to.partition("@")
            logger.error("EMAIL_BACKEND=console in prod: the message to %s***@%s was NOT sent. Set EMAIL_BACKEND=smtp.", local[:1], dom)
        else:
            logger.warning("EMAIL_BACKEND=console (development only). To=%s Code=%s", to, code)


def _smtp(msg: EmailMessage) -> None:
    if not settings.SMTP_HOST:
        raise EmailSendError("smtp_not_configured")
    try:
        mode = (settings.SMTP_SECURITY or "starttls").lower()
        if mode == "ssl":
            cx = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15, context=ssl.create_default_context())
        else:
            cx = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)
        with cx as s:
            if mode == "starttls":
                s.starttls(context=ssl.create_default_context())
            if settings.SMTP_USER:
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)
    except Exception as e:                                         # never echo provider text or credentials
        logger.error("SMTP send failed: %s", type(e).__name__)
        raise EmailSendError("send_failed") from None
