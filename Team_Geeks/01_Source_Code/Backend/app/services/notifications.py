"""
Notification Outbox & Provider Interface (Feature E / B6).
- NotificationProvider interface with ConsoleProvider (default) and optional SmtpProvider.
- Multilingual templates (English, Marathi, Hindi) for status changes, escalations, and reminders.
- Outbox pattern with PENDING / SENT / FAILED states, exponential backoff retries, and idempotency keys.
- Never sends identifying details or complaint text for sensitive (identity_mask=True) cases.
"""
import logging
import re
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from typing import Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services import email_sender
from app.db.models import Grievance, Notification, UserEmail

logger = logging.getLogger(__name__)


PLACEHOLDER = "@demo-citizen.gov.in"


class NotificationProvider:
    name: str = "BASE"

    def send(self, recipient: str, subject: str, message: str) -> bool:
        raise NotImplementedError


class ConsoleProvider(NotificationProvider):
    name: str = "CONSOLE"

    def send(self, recipient: str, subject: str, message: str) -> bool:
        logger.info(f"[Notification:{self.name}] To={recipient} | {subject} | {message}")
        return True


class SmtpProvider(NotificationProvider):
    name: str = "EMAIL_SMTP"

    def send(self, recipient: str, subject: str, message: str) -> bool:
        sender = settings.SMTP_FROM or settings.EMAIL_FROM
        if not (settings.SMTP_HOST and sender):
            return False
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient
        msg.set_content(message)
        try:
            email_sender._smtp(msg)          # one SMTP path: honours SMTP_SECURITY, never logs credentials
        except email_sender.EmailSendError:
            return False
        return True


def get_active_provider() -> NotificationProvider:
    if settings.SMTP_HOST and (settings.SMTP_FROM or settings.EMAIL_FROM):
        return SmtpProvider()
    return ConsoleProvider()


def render_status_message(grievance: Grievance, event: str, extra: str = "") -> str:
    ref = grievance.reference_no
    lang = (grievance.language or "English").strip().lower()
    is_mr = lang == "mr" or "marathi" in lang
    is_hi = lang == "hi" or "hindi" in lang

    if grievance.identity_mask:
        if is_mr:
            ev_mr = {
                "RECEIVED": "नोंदवली",
                "TRIAGED": "पुनरावलोकन",
                "SENSITIVE_HOLD": "विशेष पुनरावलोकन",
                "IN_PROGRESS": "कार्यवाही सुरू",
                "ESCALATED": "वरिष्ठांकडे पाठवली",
                "DISPUTED_REOPENED": "पुन्हा उघडली",
                "RESOLVED": "निकाली काढली",
                "CITIZEN_SATISFIED": "बंद केली",
                "CLOSED": "बंद केली",
                "SLA_DELAY": "विलंब सूचना",
                "CONFIRM_REMINDER": "खात्री स्मरणपत्र",
            }.get(event, event)
            return f"तुमची गोपनीय तक्रार {ref} बाबत अद्यतन: {ev_mr}. तुमची ओळख सुरक्षित ठेवली आहे."
        if is_hi:
            ev_hi = {
                "RECEIVED": "दर्ज",
                "TRIAGED": "समीक्षा",
                "SENSITIVE_HOLD": "विशेष समीक्षा",
                "IN_PROGRESS": "कार्रवाई जारी",
                "ESCALATED": "वरिष्ठ अधिकारी को भेजी गई",
                "DISPUTED_REOPENED": "पुनः खोली गई",
                "RESOLVED": "समाधान हो गया",
                "CITIZEN_SATISFIED": "बंद की गई",
                "CLOSED": "बंद की गई",
                "SLA_DELAY": "देरी सूचना",
                "CONFIRM_REMINDER": "पुष्टि अनुस्मारक",
            }.get(event, event)
            return f"आपकी गोपनीय शिकायत {ref} पर अपडेट: {ev_hi}। आपकी पहचान सुरक्षित रखी गई है।"
        return f"Confidential update for reference {ref}: {event}. Your identity remains protected."

    if is_mr:
        base = {
            "RECEIVED": f"तुमची तक्रार {ref} नोंदवली गेली आहे.",
            "IN_PROGRESS": f"तुमची तक्रार {ref} संबंधित विभागाकडे सोपवली असून कार्यवाही सुरू आहे.",
            "TRIAGED": f"तुमची तक्रार {ref} अधिकारी पुनरावलोकनासाठी पाठवली आहे.",
            "SENSITIVE_HOLD": f"तुमची तक्रार {ref} अधिकाऱ्यांच्या विशेष पुनरावलोकनासाठी ठेवली आहे.",
            "ESCALATED": f"तक्रार {ref} वरिष्ठ अधिकाऱ्याकडे पाठवली आहे.",
            "RESOLVED": f"तुमची तक्रार {ref} निकाली काढली आहे. कृपया पोर्टलवर खात्री करा किंवा असमाधानी असल्यास तक्रार पुन्हा उघडा.",
            "CITIZEN_SATISFIED": f"तक्रार {ref} बाबत तुम्ही दिलेल्या प्रतिसादाबद्दल धन्यवाद. ही तक्रार बंद केली आहे.",
            "CLOSED": f"तक्रार {ref} चा पुनरावलोकन कालावधी संपला असून ती बंद केली आहे.",
            "DISPUTED_REOPENED": f"तुमच्या विनंतीनुसार तक्रार {ref} उच्च प्राधान्याने पुन्हा उघडली आहे.",
            "SLA_DELAY": f"तक्रार {ref} च्या निराकरणास विलंब होत आहे; ती वरिष्ठ अधिकाऱ्याकडे पाठवली आहे. {extra}".strip(),
            "CONFIRM_REMINDER": f"तक्रार {ref} निकाली काढली आहे. कृपया कामाची खात्री करा.",
        }
        return base.get(event, f"तक्रार {ref} स्थिती: {event}. {extra}".strip())

    if is_hi:
        base = {
            "RECEIVED": f"आपकी शिकायत {ref} दर्ज कर ली गई है।",
            "IN_PROGRESS": f"आपकी शिकायत {ref} संबंधित विभाग को सौंप दी गई है और कार्रवाई जारी है।",
            "TRIAGED": f"आपकी शिकायत {ref} नोडल अधिकारी की समीक्षा में है।",
            "SENSITIVE_HOLD": f"आपकी शिकायत {ref} अधिकारी की विशेष समीक्षा के लिए रखी गई है।",
            "ESCALATED": f"शिकायत {ref} वरिष्ठ अधिकारी को भेजी गई है।",
            "RESOLVED": f"आपकी शिकायत {ref} का समाधान कर दिया गया है। कृपया पोर्टल पर पुष्टि करें या असंतुष्ट होने पर दोबारा खोलें।",
            "CITIZEN_SATISFIED": f"शिकायत {ref} पर आपकी पुष्टि के लिए धन्यवाद। यह शिकायत बंद कर दी गई है।",
            "CLOSED": f"शिकायत {ref} की समीक्षा अवधि समाप्त होने पर इसे बंद कर दिया गया है।",
            "DISPUTED_REOPENED": f"आपके अनुरोध पर शिकायत {ref} उच्च प्राथमिकता के साथ पुनः खोली गई है।",
            "SLA_DELAY": f"शिकायत {ref} के समाधान में देरी हो रही है; इसे वरिष्ठ अधिकारी को भेजा गया है। {extra}".strip(),
            "CONFIRM_REMINDER": f"शिकायत {ref} का समाधान हो चुका है। कृपया पुष्टि करें।",
        }
        return base.get(event, f"शिकायत {ref} स्थिति: {event}। {extra}".strip())

    base = {
        "RECEIVED": f"Your grievance {ref} has been registered.",
        "IN_PROGRESS": f"Your grievance {ref} has been assigned and is now in progress.",
        "TRIAGED": f"Your grievance {ref} is under review by our nodal officer desk.",
        "SENSITIVE_HOLD": f"Your grievance {ref} is held for priority officer review.",
        "ESCALATED": f"Your grievance {ref} has been escalated to a senior officer.",
        "RESOLVED": f"Your grievance {ref} has been marked resolved. Please confirm resolution or dispute on the portal.",
        "CITIZEN_SATISFIED": f"Thank you for confirming resolution of grievance {ref}. This case is now closed.",
        "CLOSED": f"Your grievance {ref} has been closed because the 7-day review period ended.",
        "DISPUTED_REOPENED": f"Your grievance {ref} has been reopened with elevated priority.",
        "SLA_DELAY": f"Your grievance {ref} is experiencing a delay and has been escalated to a supervisor. {extra}".strip(),
        "CONFIRM_REMINDER": f"Reminder: Your grievance {ref} was resolved. Please confirm if the issue is fixed.",
    }
    return base.get(event, f"Update on grievance {ref}: {event}. {extra}".strip())


def enqueue_notification(
    db: Session,
    grievance: Grievance,
    message: str,
    idempotency_key: str,
    channel: Optional[str] = None,
    recipient: Optional[str] = None,
) -> Optional[Notification]:
    existing = db.query(Notification).filter(Notification.idempotency_key == idempotency_key).first()
    if existing:
        return None
    prov = get_active_provider()
    ch = channel or ("EMAIL_SMTP" if isinstance(prov, SmtpProvider) else "EMAIL_SIMULATED")
    rec = recipient or _verified_email(db, grievance) or f"{grievance.citizen_id}{PLACEHOLDER}"
    notif = Notification(
        grievance_id=grievance.reference_no,
        channel=ch,
        recipient=rec,
        message=message,
        status="PENDING",
        idempotency_key=idempotency_key,
        attempts=0,
    )
    db.add(notif)
    return notif


def _verified_email(db: Session, grievance: Grievance) -> Optional[str]:
    """The filer's own verified address. Never for confidential cases: a shared inbox would reveal that one exists."""
    who = re.fullmatch(r"citizen_(\d+)", grievance.citizen_id or "")
    if not settings.CITIZEN_EMAIL_LOGIN or not who:
        return None
    from app.services.clustering import is_sensitive_case      # imported late: clustering imports this module
    if is_sensitive_case(grievance, db):
        return None
    row = db.query(UserEmail).filter(UserEmail.user_id == int(who.group(1)), UserEmail.verified_at.isnot(None)).first()
    return row.email if row else None


def flush_outbox(db: Session, now: Optional[datetime] = None, provider: Optional[NotificationProvider] = None) -> dict:
    """Delivers PENDING or due FAILED notifications with exponential backoff."""
    now = now or datetime.now(timezone.utc)
    prov = provider or get_active_provider()
    pending = (
        db.query(Notification)
        .filter(Notification.status.in_(["PENDING", "FAILED"]))
        .order_by(Notification.created_at)
        .limit(100)
        .with_for_update(skip_locked=True)   # api and scheduler both flush: never send one row twice (Postgres)
        .populate_existing()
        .all()
    )
    sent = 0
    failed = 0
    for n in pending:
        if n.attempts >= 5:
            continue
        if n.next_retry_at:
            nra = n.next_retry_at.replace(tzinfo=timezone.utc) if n.next_retry_at.tzinfo is None else n.next_retry_at
            if nra > now:
                continue
        if isinstance(prov, SmtpProvider) and n.recipient.endswith(PLACEHOLDER):
            n.status = "SKIPPED"      # not a real mailbox: sending would only bounce and use up the daily quota
            continue
        try:
            ok = prov.send(n.recipient, f"Shikayat Sarathi Update: {n.grievance_id}", n.message)
            if ok:
                n.status = "SENT"
                n.attempts += 1
                n.last_error = None
                sent += 1
            else:
                raise RuntimeError("Provider returned False")
        except Exception as e:
            n.attempts += 1
            n.status = "FAILED"
            n.last_error = str(e)[:300]
            n_retry = now + timedelta(minutes=2 ** n.attempts)
            n.next_retry_at = n_retry.astimezone(timezone.utc).replace(tzinfo=None) if n_retry.tzinfo else n_retry
            failed += 1
    db.commit()
    return {"sent": sent, "failed": failed}
