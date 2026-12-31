"""T9: citizens who have not replied.

A case is waiting on the citizen when a follow-up question is unanswered, or when it was marked resolved and the
citizen has not said whether it is fixed. Silence is never read as agreement: nothing here closes a case, changes
its status or changes its urgency.

- Urgent (L4 and above), silent for SILENT_FLAG_HOURS: flagged for a person.
- Unanswered question, silent for SILENT_REMINDER_HOURS: one reminder.
- Masked and confidential cases get no message; they are flagged instead (after SILENT_REMINDER_HOURS if not urgent).
Resolved cases already have their own reminder in the autonomy ladder, so no second one is sent here.

The officer list is worked out when it is read, so a case leaves it as soon as the citizen replies.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuditLog, Grievance, StatusHistory
from app.services import urgency
from app.services.auto_resolve import RULE_ID as INFO_ANSWER_RULE
from app.services.notifications import enqueue_notification

OPEN = ("RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED", "SENSITIVE_HOLD")
ACTOR = "SILENT_CHECK"
REMINDER = {
    "en": "A question is waiting on your complaint {ref}. Please open My complaints and answer it. Your complaint stays open.",
    "hi": "आपकी शिकायत {ref} पर एक सवाल का जवाब बाकी है। कृपया मेरी शिकायतें खोलकर जवाब दें। आपकी शिकायत खुली रहेगी।",
    "mr": "तुमच्या तक्रारी {ref} वरील एका प्रश्नाचे उत्तर बाकी आहे. कृपया माझ्या तक्रारी उघडून उत्तर द्या. तुमची तक्रार खुली राहील.",
}


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _lang(g: Grievance) -> str:
    v = (g.language or "").strip().lower()
    return "mr" if v in ("mr", "marathi") else "hi" if v in ("hi", "hindi") else "en"


def _waiting(db: Session) -> List[tuple]:
    """(case, what it waits for, since when, id of this particular wait)."""
    out = []
    if settings.AGENTS_ENABLED and settings.AGENT_ASSESSOR_ENABLED:     # otherwise the citizen cannot see the question
        from app.agents.assessor.models import AgQuestion
        rows = (db.query(Grievance, AgQuestion).join(AgQuestion, AgQuestion.reference_no == Grievance.reference_no)
                .filter(AgQuestion.answers_json.is_(None), Grievance.status.in_(OPEN)).all())
        out += [(g, "answer", q.created_at, f"q{q.id}") for g, q in rows]
    resolved = (db.query(Grievance).filter(
        Grievance.status == "RESOLVED",
        or_(Grievance.policy_rule.is_(None), Grievance.policy_rule != INFO_ANSWER_RULE)).all())
    for g in resolved:
        row = (db.query(StatusHistory)
               .filter(StatusHistory.grievance_id == g.reference_no, StatusHistory.to_status == "RESOLVED",
                       or_(StatusHistory.from_status.is_(None), StatusHistory.from_status != "RESOLVED"))
               .order_by(StatusHistory.id.desc()).first())
        since = row.timestamp if row else g.updated_at
        if since:
            out.append((g, "confirmation", since, f"r{row.id if row else g.id}"))
    return out


def find_silent(db: Session, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    now = _naive(now or datetime.now(timezone.utc))
    out = []
    for g, waiting_for, since, trigger in _waiting(db):
        hours = (now - _naive(since)).total_seconds() / 3600
        masked = bool(g.identity_mask) or g.status == "SENSITIVE_HOLD"
        urgent = urgency.rank(g.priority) >= urgency.rank("L4")
        flag = (urgent and hours >= settings.SILENT_FLAG_HOURS) or (masked and hours >= settings.SILENT_REMINDER_HOURS)
        remind = waiting_for == "answer" and not masked and hours >= settings.SILENT_REMINDER_HOURS
        if flag or remind:
            out.append({"case": g, "reference_no": g.reference_no, "waiting_for": waiting_for, "hours": int(hours),
                        "urgent": urgent, "needs_human": flag, "remind": remind, "trigger": trigger})
    return out


def run(db: Session, now: Optional[datetime] = None) -> Dict[str, int]:
    from app.services.clustering import is_sensitive_case      # imported late: clustering imports notifications
    flagged = reminded = 0
    for item in find_silent(db, now):
        g, ref, trigger = item["case"], item["reference_no"], item["trigger"]
        if item["needs_human"]:
            summary = f"Citizen silent, needs a person ({trigger})."
            seen = db.query(AuditLog.id).filter(AuditLog.affected_record == ref, AuditLog.tool_action == "silent_flag",
                                                AuditLog.summary == summary).first()
            if not seen:
                db.add(AuditLog(actor=ACTOR, tool_action="silent_flag", affected_record=ref,
                                policy_rule="RULE_SILENT_CITIZEN", summary=summary))
                db.add(StatusHistory(grievance_id=ref, from_status=g.status, to_status=g.status, actor=ACTOR,
                                     note=f"No reply from the citizen after {item['hours']} hours. A person should "
                                          "follow up. This is not agreement that the problem is fixed."))
                flagged += 1
        if item["remind"] and not is_sensitive_case(g, db):
            if enqueue_notification(db, g, REMINDER[_lang(g)].format(ref=ref),
                                    idempotency_key=f"silent_rem:{ref}:{trigger}", channel="IN_APP",
                                    recipient=g.citizen_id):
                reminded += 1
        db.commit()
    return {"flagged": flagged, "reminded": reminded}
