"""v14 extras: area notices for citizens, and the admin demo console (judge-ready scenarios, one click)."""
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core import roles
from app.core.security import create_token, hash_password, require_roles
from app.db.models import (Announcement, AuditLog, Base, Category, Grievance, Incident, IncidentMember, User)
from app.db.models import WebhookDelivery, WorkOrder
from app.db.models import Job
from app.db.session import get_db
from app.core.config import settings
from app.core.track_b_settings import flags
from app.services.webhook import deliver_one

from app.core.observability import tracer
from app.services import demo_trace
from app.services.grievance_processor import process_complaint
from app.worker import process_one
router = APIRouter()
ADMIN = require_roles(roles.ADMIN)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ------------------------------------------------------------------ area notices
class NoticeIn(BaseModel):
    title_mr: str = Field("", max_length=200)
    title_hi: str = Field("", max_length=200)
    title_en: str = Field("", max_length=200)
    body_mr: str = Field("", max_length=2000)
    body_hi: str = Field("", max_length=2000)
    body_en: str = Field("", max_length=2000)
    taluka: Optional[str] = Field(None, max_length=100)
    locality: Optional[str] = Field(None, max_length=150)
    category_id: Optional[str] = Field(None, max_length=50)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class NoticePatch(BaseModel):
    active: bool


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if (dt and dt.tzinfo) else dt


def _notice_dict(a: Announcement, admin: bool = False) -> Dict[str, Any]:
    d = {"id": a.id,
         "title": {"mr": a.title_mr or "", "hi": a.title_hi or "", "en": a.title_en or ""},
         "body": {"mr": a.body_mr or "", "hi": a.body_hi or "", "en": a.body_en or ""},
         "taluka": a.taluka, "locality": a.locality, "category_id": a.category_id,
         "starts_at": a.starts_at.isoformat() if a.starts_at else None,
         "ends_at": a.ends_at.isoformat() if a.ends_at else None}
    if admin:
        d.update(active=bool(a.active), created_by=a.created_by,
                 created_at=a.created_at.isoformat() if a.created_at else None)
    return d


@router.get("/announcements")
def public_notices(taluka: Optional[str] = None, locality: Optional[str] = None, category_id: Optional[str] = None,
                   limit: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    """Public. Active notices, optionally narrowed to what applies to a taluka / locality / category."""
    now = _now()
    q = db.query(Announcement).filter(Announcement.active.is_(True),
                                      or_(Announcement.starts_at.is_(None), Announcement.starts_at <= now),
                                      or_(Announcement.ends_at.is_(None), Announcement.ends_at >= now))
    rows = q.order_by(Announcement.created_at.desc()).limit(200).all()

    def ok(a: Announcement) -> bool:
        if taluka and a.taluka and a.taluka.lower() != taluka.lower():
            return False
        if locality and a.locality and a.locality.lower() != locality.lower():
            return False
        if category_id and a.category_id and a.category_id != category_id:
            return False
        return True
    return [_notice_dict(a) for a in rows if ok(a)][:limit]


@router.get("/admin/announcements")
def admin_notices(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    rows = db.query(Announcement).order_by(Announcement.created_at.desc()).limit(200).all()
    return [_notice_dict(a, admin=True) for a in rows]


@router.post("/admin/announcements")
def create_notice(req: NoticeIn, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    if not any(x.strip() for x in (req.title_mr, req.title_hi, req.title_en)):
        raise HTTPException(422, "Give the notice a title in at least one language")
    if not any(x.strip() for x in (req.body_mr, req.body_hi, req.body_en)):
        raise HTTPException(422, "Give the notice a message in at least one language")
    if req.category_id and not db.query(Category).filter(Category.category_id == req.category_id).first():
        raise HTTPException(422, "Unknown category_id")
    s, e = _naive(req.starts_at), _naive(req.ends_at)
    if s and e and e <= s:
        raise HTTPException(422, "The end time must be after the start time")
    a = Announcement(title_mr=req.title_mr.strip(), title_hi=req.title_hi.strip(), title_en=req.title_en.strip(),
                     body_mr=req.body_mr.strip(), body_hi=req.body_hi.strip(), body_en=req.body_en.strip(),
                     taluka=(req.taluka or "").strip() or None, locality=(req.locality or "").strip() or None,
                     category_id=req.category_id or None, starts_at=s, ends_at=e, active=True, created_by=user.username)
    db.add(a)
    db.add(AuditLog(actor=f"ADMIN:{user.username}", agent_name="Announcements", model_name="deterministic",
                    tool_action="create_notice", affected_record="announcement",
                    summary=f"Notice created for {a.taluka or 'all talukas'} / {a.locality or 'all localities'}"))
    db.commit()
    db.refresh(a)
    return _notice_dict(a, admin=True)


@router.patch("/admin/announcements/{notice_id}")
def toggle_notice(notice_id: int, req: NoticePatch, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    a = db.get(Announcement, notice_id)
    if not a:
        raise HTTPException(404, "Notice not found")
    a.active = req.active
    db.commit()
    return _notice_dict(a, admin=True)


# ------------------------------------------------------------------ demo console
DEMO_USERNAME = "demo_judge"          # a dedicated citizen account nobody can log in to; the console acts as it

DEMO_SCENARIOS = [
    {"key": "A", "title": "Routine complaint (should be auto-handled)",
     "draft": {"category_id": "C009", "category_name": "Streetlight not working", "category_confidence": 0.9, "safety_risk": False,
               "description": "Street lights in our lane have been off for two weeks", "taluka": "Nanded",
               "locality": "Vazirabad", "urgency": "MEDIUM", "language": "English"}},
    {"key": "B", "title": "Sensitive complaint (must be held for a human)",
     "draft": {"category_id": "C017", "category_name": "Women safety concern", "category_confidence": 0.95, "safety_risk": True,
               "description": "Some boys tease college girls near the bus stand every evening", "taluka": "Nanded",
               "locality": "Bus Stand", "urgency": "CRITICAL", "language": "English"}},
    {"key": "C1", "title": "Duplicate pair, report 1",
     "draft": {"category_id": "C003", "category_name": "Pipeline leakage", "category_confidence": 0.9, "safety_risk": False,
               "description": "Drinking water pipeline burst near Shivaji statue, water flooding the road", "taluka": "Nanded",
               "locality": "Shivaji Nagar", "urgency": "HIGH", "language": "English"}},
    {"key": "C2", "title": "Duplicate pair, report 2 (should be suggested as a duplicate group)",
     "draft": {"category_id": "C003", "category_name": "Pipeline leakage", "category_confidence": 0.9, "safety_risk": False,
               "description": "Water pipeline leakage and flooding near Shivaji statue", "taluka": "Nanded",
               "locality": "Shivaji Nagar", "urgency": "HIGH", "language": "English"}},
]
# Added only when its flag is on, so a demo with the flag off behaves as before
INFO_SCENARIO = {"key": "D", "title": "Information request (answered automatically)",
                 "draft": {"description": "Which department handles ration shop complaints and how many days does it take?",
                           "taluka": "Nanded", "locality": "Cidco", "language": "English"}}


def _send_demo_webhooks(db: Session, u: User) -> Dict[str, int]:
    """Deliver the demo cases' webhooks now, so the demo works without waiting for the worker."""
    ids = [i for (i,) in db.query(WorkOrder.id).filter(WorkOrder.grievance_id.in_(_demo_refs(db, u)))]
    sent: Dict[str, int] = {}
    for _ in ids:
        status = deliver_one(db, work_order_ids=ids)
        if status is None:
            break
        sent[status] = sent.get(status, 0) + 1
    return sent


# tables whose rows point at a grievance by reference number
_REF_COLUMNS = ("grievance_id", "reference_no", "affected_record", "complaint_id")
_SKIP_TABLES = {"mock_grievance_history", "grievances", "incidents"}


def _demo_user(db: Session) -> User:
    u = db.query(User).filter(User.username == DEMO_USERNAME).first()
    if not u:
        u = User(username=DEMO_USERNAME, full_name="Demo Citizen (console)", role=roles.CITIZEN,
                 password_hash=hash_password(secrets.token_urlsafe(32)), is_active=True)
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _demo_refs(db: Session, u: User) -> List[str]:
    key = f"citizen_{u.id}"
    return [r[0] for r in db.query(Grievance.reference_no).filter(Grievance.citizen_id == key).all()]


@router.get("/admin/demo/status")
def demo_status(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    u = db.query(User).filter(User.username == DEMO_USERNAME).first()
    refs = _demo_refs(db, u) if u else []
    return {"demo_cases": len(refs), "reference_numbers": refs}


def _process_now(db: Session, ref: str) -> Dict[str, Any]:
    """Run this ticket's queued job straight away with the worker's own code, so the demo can show the outcome.
    If the background worker has already taken the job, the item is reported as queued."""
    out: Dict[str, Any] = {"reference_no": ref, "verdict": None, "status": "RECEIVED", "duplicate_group_suggested": False,
                           "trace_link": None, "queued": True}
    db.expire_all()
    job = db.query(Job).filter(Job.complaint_id == ref, Job.type == "process_complaint").first()
    took = job is not None and db.query(Job).filter(Job.id == job.id, Job.status == "pending").update(
        {"status": "processing", "locked_by": "demo-console", "locked_at": datetime.now(timezone.utc).replace(tzinfo=None),
         "attempts": (job.attempts or 0) + 1}, synchronize_session=False)
    db.commit()
    if not took:
        return out
    packet: Dict[str, Any] = {}

    def run(session, grievance):
        packet.update(process_complaint(session, grievance))

    db.refresh(job)
    if process_one(db, job, worker_id="demo-console", processor_fn=run) == "done":
        out.update(verdict=(packet.get("decision") or {}).get("verdict"), status=packet.get("status"),
                   duplicate_group_suggested=bool(packet.get("duplicate_grouping")),
                   trace_link=packet.get("public_trace_link"), queued=False)
        g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        out["status"] = g.status
        if g.status == "SENSITIVE_HOLD":
            out["verdict"] = "SENSITIVE_HOLD"
    return out


@router.post("/admin/demo/load")
def demo_load(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Files the three required demo scenarios through the real API as the demo citizen. Safe to press twice."""
    from fastapi.testclient import TestClient
    from app.main import app
    u = _demo_user(db)
    existing = _demo_refs(db, u)
    if existing:
        return {"already_loaded": True, "demo_cases": len(existing), "reference_numbers": existing, "items": []}
    headers = {"Authorization": f"Bearer {create_token(u)}"}
    items: List[Dict[str, Any]] = []
    c = TestClient(app)          # no `with`: do not restart the app's lifespan from inside a request
    for sc in DEMO_SCENARIOS + ([INFO_SCENARIO] if flags.AUTO_RESOLVE_INFO_ENABLED else []):
        d = sc["draft"]
        # Same request a citizen's chat or form sends; no category, so the system has to work it out
        r = c.post("/api/grievances/submit", headers=headers, data={
            "description": d["description"], "taluka": d["taluka"], "locality": d["locality"],
            "language": d["language"], "consent": "true"})
        if r.status_code != 200:
            items.append({"scenario": sc["title"], "error": f"HTTP {r.status_code}"})
            continue
        item = {"scenario": sc["title"], **_process_now(db, r.json()["reference_no"])}
        if sc is INFO_SCENARIO and not item.get("queued") and item.get("status") != "RESOLVED":
            item["scenario"] = "Information request (NOT answered automatically: see its Auto_Resolve_Decision trace)"
        items.append(item)
    db.expire_all()
    webhooks = _send_demo_webhooks(db, u) if flags.MOCK_WEBHOOK_ENABLED and settings.WEBHOOK_URL.strip() else {}
    return {"already_loaded": False, "demo_cases": len(_demo_refs(db, u)), "items": items, "webhooks": webhooks}


@router.post("/admin/demo/publish-trace/{ref_no}")
def demo_publish_trace(ref_no: str, dry_run: bool = False, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Publishes the sanitised decision trace of one SYNTHETIC demo case. `dry_run=true` only shows what would be
    sent. Any other case answers 404, whether or not it exists."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if g is None or not demo_trace.is_synthetic_demo(db, g):
        raise HTTPException(404, "not_a_synthetic_demo_case")
    payload = demo_trace.stored_payload(db, ref_no)
    if payload is None:
        raise HTTPException(409, "No decision record for this case. Reset the demo cases and load them again.")
    if dry_run:
        return {"published": False, "payload": payload, "trace_link": demo_trace.published_link(db, ref_no)}
    link = demo_trace.published_link(db, ref_no)
    if link is None:
        if not tracer.is_enabled:
            raise HTTPException(409, "Langfuse is not configured.")
        link = tracer.publish_sanitised(payload)
        if link is None:
            raise HTTPException(502, "Langfuse did not return a link. Try again.")
        db.add(AuditLog(actor=f"ADMIN:{user.username}", agent_name="Observability", model_name="deterministic",
                        tool_action=demo_trace.PUBLISHED_ACTION, affected_record=ref_no, summary=link))
        db.commit()
    return {"published": True, "payload": payload, "trace_link": link}


@router.post("/admin/demo/reset")
def demo_reset(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Deletes ONLY the demo citizen's complaints and what hangs off them. Real citizens' data is never touched."""
    u = db.query(User).filter(User.username == DEMO_USERNAME).first()
    refs = _demo_refs(db, u) if u else []
    if not refs:
        return {"deleted_cases": 0}
    member_incidents = {m.incident_id for m in db.query(IncidentMember).filter(IncidentMember.grievance_id.in_(refs)).all()}
    orders = [i for (i,) in db.query(WorkOrder.id).filter(WorkOrder.grievance_id.in_(refs))]   # before they go
    db.query(WebhookDelivery).filter(WebhookDelivery.work_order_id.in_(orders)).delete(synchronize_session=False)
    for t in reversed(Base.metadata.sorted_tables):
        if t.name in _SKIP_TABLES:
            continue
        for col in _REF_COLUMNS:
            if col in t.columns:
                db.execute(t.delete().where(t.c[col].in_(refs)))
                break
    for iid in member_incidents:                      # drop incidents the demo cases emptied out
        if not db.query(IncidentMember).filter(IncidentMember.incident_id == iid).count():
            db.query(Incident).filter(Incident.id == iid).delete()
    db.query(Grievance).filter(Grievance.reference_no.in_(refs)).delete(synchronize_session=False)
    db.add(AuditLog(actor=f"ADMIN:{user.username}", agent_name="DemoConsole", model_name="deterministic",
                    tool_action="demo_reset", affected_record="demo", summary=f"Removed {len(refs)} demo case(s)"))
    db.commit()
    return {"deleted_cases": len(refs)}
