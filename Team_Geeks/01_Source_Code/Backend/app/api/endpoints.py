import hashlib
import re
import json
import uuid
from types import SimpleNamespace
from fastapi.responses import JSONResponse
import os
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Header, UploadFile, File, Form, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, case, exists, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.core.ratelimit import limiter, client_ip, login_wait, login_failed, login_ok
from app.core.demo import DEMO_PASSWORDS, demo_allowed, demo_mode
from app.core.security import (
    current_case_viewer,
    create_token, get_current_user, require_roles, hash_password, verify_password,
)
from app.db.session import get_db
from app.core.password_rules import password_problem
from app.core.observability import scrub_text
from app.db.models import (
    CitizenOriginal,
    Category, Department, HistoryGrievance, Grievance, GrievanceTask, StatusHistory, WorkOrder,
    AuditLog, SLAAlert, Incident, IncidentMember, User, ApprovalRequest, Job
)
from app.services.classifier import classify_category  # noqa: F401 - tests patch it here to prove submit never calls it
from app.services import case_query, case_search
from sqlalchemy.orm import object_session
from app.services import attention
from app.services import sla_timers
from app.services import appeals
from app.services.clustering import is_sensitive_case
from app.services.intake_agent import intake_agent, is_valid_input
from app.services.orchestrator import orchestrator
from app.services.sarvam import sarvam_client, SttError
from app.services import geo, geo_analytics
from app.services import tasks as task_service
from app.services import two_department
from app.services import urgency as urgency_levels
from app.services import queue_ranking
from app.services.self_harm import is_self_harm, notice_for
from app.services.safety_guard import safety_guard, may_send_to_ai, case_may_use_ai
from app.services.intake_agent import build_confirmation_reply
from app.services.sla_predictor import sla_predictor
from app.services import location, places, photo_evidence
from starlette.concurrency import run_in_threadpool
from app.services import approvals, csv_export, map_clusters, merge_undo, rerouting, staff_scope
from app.services.clustering import clustering_engine
from app.core import captcha as bot_check
from app.nlp.retrieval import retrieval_engine
from app.rag.service import evidence_for_case
from app.services.autonomy import notify_status_change, propose_reroute, resolve_approval_request, validate_and_execute
from app.services.notifications import flush_outbox
from app.services.scheduler import run_periodic_cycle
from app.services import silent_citizens
from app.services.image_analyzer import analyze_image, hamming_distance, strip_metadata
from app.services.voice_errors import record_failure, last_failures
from app.services.token_service import compute_area_geohash, ensure_grievance_token, reissue_token_on_reroute
from app.services.normalizer import normalize_to_english, detect_language
from app.services.translation import translation_service, TranslationError
from app.services import tts as tts_service
from app.services import similar as similar_service
from app.services import chat_guard
from app.api import quality as quality_api
from app.api.public_data import left_out
from app.api import otp as otp_api
from app.services import email_otp as email_otp_service
import logging
from app.services import enhance as enhance_service
from app.services import accounts
from app.services import knowledge as knowledge_service
from app.services.similar_core import valid_idempotency_key

from app.services import lifecycle
router = APIRouter()

CITIZEN = require_roles(roles.CITIZEN)
STAFF = require_roles(*roles.CASE_STAFF)
ADMIN = require_roles(roles.ADMIN)
DECIDER = require_roles(roles.SENIOR, roles.ADMIN)


def _not_junior(user: User = Depends(STAFF)) -> None:
    if user.role == roles.JUNIOR:
        raise HTTPException(403, "Department changes need approval. Send a request from the Approvals tab.")

OFFICER_SETTABLE = {"TRIAGED", "IN_PROGRESS", "RESOLVED"}     # no manual Escalate (PRD v6 T11.1)
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")
MAX_VOICE_BYTES = 5 * 1024 * 1024


# --- Request / Response Models ---
class RegisterRequest(BaseModel):
    username: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=150)
    captcha: str = Field(default="", max_length=4000)

class LoginRequest(BaseModel):
    username: str
    password: str
    language: Optional[str] = None      # only chooses the language of the email code
    portal: Optional[str] = None        # required; optional here so that leaving it out gives the 401 below, not a 422

class ChatTurnRequest(BaseModel):
    conversation_history: List[Dict[str, str]] = Field(default=[], max_length=30)
    # Length is judged in code (chat_guard) so the citizen gets a translated answer instead of a raw 422.
    message: str = Field(default="", max_length=20000)
    language: Optional[str] = None      # interface language: mr | hi | en
    # Optional pin the citizen shared: {"lat": .., "lon": .., "taluka": "Nanded", "locality": ".."}.
    location: Optional[Dict[str, Any]] = None

class ConfirmDraftRequest(BaseModel):
    draft: Dict[str, Any]

class DisputeRequest(BaseModel):
    dispute_reason: str = Field(min_length=3, max_length=1000)

class StatusUpdateRequest(BaseModel):
    task_id: Optional[int] = None
    status: str
    note: Optional[str] = Field(default=None, max_length=1000)

class AssignUpdateRequest(BaseModel):
    department_id: str
    assignee: str = Field(max_length=150)

class MemberActionRequest(BaseModel):
    pass

class UserCreateRequest(BaseModel):
    username: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=150)
    role: str
    department_id: Optional[str] = None
    reports_to: Optional[int] = None

class UserUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[str] = None
    department_id: Optional[str] = None
    reports_to: Optional[int] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


def _user_dict(u: User) -> Dict[str, Any]:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
            "department_id": u.department_id, "reports_to": u.reports_to, "is_active": u.is_active}


# --- 0. Health & Auth ---
from app.services import field_work

@router.get("/health")
def health():
    """Liveness probe (no DB). Used by load balancers / Docker."""
    return {"status": "ok"}

def _queue_health_stats(db: Session) -> Dict[str, Any]:
    pending_jobs = db.query(func.count(Job.id)).filter(Job.status == "pending").scalar() or 0
    processing_jobs = db.query(func.count(Job.id)).filter(Job.status == "processing").scalar() or 0
    review_jobs = db.query(func.count(Job.id)).filter(Job.status == "review").scalar() or 0
    oldest_ts = db.query(func.min(Job.created_at)).filter(Job.status == "pending").scalar()
    oldest_age = None
    if oldest_ts is not None:
        if oldest_ts.tzinfo is None:
            oldest_ts = oldest_ts.replace(tzinfo=timezone.utc)
        oldest_age = round(max(0.0, (datetime.now(timezone.utc) - oldest_ts).total_seconds()), 2)
    return {
        "queue_length": int(pending_jobs + processing_jobs),
        "pending_jobs": int(pending_jobs),
        "processing_jobs": int(processing_jobs),
        "review_jobs": int(review_jobs),
        "oldest_pending_age_seconds": oldest_age,
    }


@router.get("/ready")
def ready(response: Response, db: Session = Depends(get_db)):
    """Readiness: 503 when the database is down or queued complaints are not being picked up.
    /health stays a pure liveness probe."""
    try:
        db.query(func.count(Category.category_id)).scalar()
        stats = _queue_health_stats(db)
    except Exception:
        response.status_code = 503
        return {"status": "unavailable"}
    age = stats["oldest_pending_age_seconds"]
    if age is not None and age > 120:
        response.status_code = 503
        return {"status": "worker_behind", **stats}
    return {"status": "ready", **stats}


@router.get("/admin/queue-health")
def admin_queue_health(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Queue depth, oldest pending job age, and failed/review job counts for the admin health panel."""
    return _queue_health_stats(db)

def _refuse_demo_password(password: str) -> None:
    if password in DEMO_PASSWORDS and not demo_mode():
        raise HTTPException(422, "This password is publicly known. Please choose another.")


@router.post("/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    """Public sign-up. Always creates a CITIZEN account - staff are created by an admin."""
    bot_check.require(req.captcha)
    if not USERNAME_RE.match(req.username):
        raise HTTPException(422, "Username must be 3-40 chars: letters, digits, _ . -")
    if db.query(User).filter(func.lower(User.username) == req.username.lower()).first():
        raise HTTPException(409, "Username already taken")
    _refuse_demo_password(req.password)
    problem = password_problem(req.password, req.username, req.full_name)
    if problem:
        raise HTTPException(422, problem)
    u = User(username=req.username, full_name=req.full_name.strip(), role=roles.CITIZEN,
             password_hash=hash_password(req.password))
    db.add(u); db.commit(); db.refresh(u)
    return {"access_token": create_token(u, demo=req.password in DEMO_PASSWORDS), "user": _user_dict(u)}

_DUMMY_HASH = hash_password("dummy-password-for-timing")      # verified when the user does not exist, so timing matches

@router.post("/auth/login")
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    # Failed attempts per IP, across all usernames: stops one password being tried on many accounts.
    fail_key = f"loginfail:{client_ip(request)}"
    wait = limiter.peek(fail_key, settings.RATE_LIMIT_LOGIN_FAILS_PER_MIN)
    if wait:
        raise HTTPException(429, "Too many failed attempts. Please wait and try again.", headers={"Retry-After": str(wait)})
    wait = login_wait(req.username)
    if wait:                                   # temporary, per username, grows with repeated failures and is capped
        raise HTTPException(429, "Too many failed attempts. Please wait and try again.", headers={"Retry-After": str(wait)})
    u = db.query(User).filter(func.lower(User.username) == req.username.strip().lower()).first()
    demo = req.password in DEMO_PASSWORDS
    pw_ok = verify_password(req.password, u.password_hash if u else _DUMMY_HASH)
    if (not u or not u.is_active or not pw_ok or (demo and not demo_allowed(request))
            or not roles.portal_accepts(req.portal, u.role)):
        login_failed(req.username)
        limiter.check(fail_key, settings.RATE_LIMIT_LOGIN_FAILS_PER_MIN)
        raise HTTPException(401, "Incorrect username or password")
    login_ok(req.username)
    try:                                                   # staff may need an email code before they get a session
        step2 = email_otp_service.begin_staff_login(db, u, req.portal, req.language if req.language in ("en", "mr", "hi") else "en")
    except email_otp_service.OtpError as e:
        otp_api.raise_for(e)
    if step2:
        return step2
    return {"access_token": create_token(u, demo=demo), "user": _user_dict(u)}

@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return _user_dict(user)


def _ai_limit(user: User = Depends(CITIZEN)):
    """Per-user throttle on the expensive AI endpoints."""
    wait = limiter.check(f"ai:{user.id}", settings.RATE_LIMIT_AI_PER_MIN)
    if wait:
        raise HTTPException(429, "You are sending requests too fast. Please wait a moment.",
                            headers={"Retry-After": str(wait)})
    return user


def _staff_ai_limit(user: User = Depends(STAFF)):
    """Same per-user throttle, for the staff-side AI helpers (case translation)."""
    wait = limiter.check(f"ai:{user.id}", settings.RATE_LIMIT_AI_PER_MIN)
    if wait:
        raise HTTPException(429, "You are sending requests too fast. Please wait a moment.",
                            headers={"Retry-After": str(wait)})
    return user


def _scope(q, user: User):
    """Officers only see their department's grievances (including mixed-dept); admins see all."""
    return staff_scope.own_cases(q, user)


def _cid(user: User) -> str:
    return f"citizen_{user.id}"   # matches the tracer's PII-redaction pattern


def _can_view(g: Grievance, user: User, db: Optional[Session] = None) -> bool:
    if user.role == roles.CITIZEN:
        return g.citizen_id == _cid(user)
    return user.role in roles.CASE_STAFF and staff_scope.can_see(db, user, g)


# --- 1. Master Data Endpoints (Guide Section 6) ---
@router.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    """Source of truth for grievance categories, SLAs, and policy flags."""
    categories = db.query(Category).all()
    return [
        {
            "category_id": c.category_id, "category": c.category, "subcategory": c.subcategory,
            "responsible_department_id": c.responsible_department_id,
            "default_assignee": c.default_assignee, "sla_days": c.sla_days,
            "sensitive": c.sensitive, "identity_hiding": c.identity_hiding,
            "default_priority": c.default_priority,
            "auto_resolution_allowed": c.auto_resolution_allowed,
        }
        for c in categories
    ]

@router.get("/departments")
def get_departments(db: Session = Depends(get_db)):
    """Department directory (public fields only - no contact/webhook internals)."""
    return [
        {"department_id": d.department_id, "department_name": d.department_name,
         "service_scope": d.service_scope, "jurisdiction_type": d.jurisdiction_type,
         "jurisdiction_mapping": d.jurisdiction_mapping}
        for d in db.query(Department).all()
    ]

@router.get("/grievances/history")
def get_grievance_history(
    limit_: int = Query(50, alias="limit", ge=1, le=200),
    category_id: Optional[str] = None,
    taluka: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(STAFF),
):
    """Sample historical cases (staff only). Officers see their department's non-sensitive rows."""
    q = staff_scope.own_history(db.query(HistoryGrievance), user)
    if category_id:
        q = q.filter(HistoryGrievance.category_id == category_id)
    if taluka:
        q = q.filter(HistoryGrievance.broad_location_taluka == taluka)
    return q.limit(limit_).all()


# --- 2. Conversational Intake Endpoints (citizens) ---
def _clean_photo(data: bytes, content_type: str) -> bytes:
    """Pixels only: drops EXIF/GPS/XMP before anything is stored."""
    try:
        return strip_metadata(data, content_type)
    except Exception:
        raise HTTPException(422, "Could not process the image")


def _stored_analysis(analysis: dict) -> str:
    """Analysis JSON for the database: the photo's exact GPS is used once for the pin check and not kept."""
    return json.dumps({k: v for k, v in analysis.items() if k != "gps"} | {"had_gps": bool(analysis.get("gps"))})


def _scrub(t: str) -> str:
    """Never let an email, a 12-digit (Aadhaar-like) or a phone number reach the AI or the database."""
    return scrub_text(t)


def _location_hint(raw: Any) -> Optional[Dict[str, Any]]:
    """Validate the citizen's shared pin. Anything malformed or outside the district is ignored."""
    if not isinstance(raw, dict):
        return None
    try:
        lat, lon = float(raw.get("lat")), float(raw.get("lon"))
    except (TypeError, ValueError):
        return None
    if not geo.valid_coords(lat, lon) or not geo.in_district(lat, lon):
        return None
    tal = str(raw.get("taluka") or "").strip()
    return {"lat": lat, "lon": lon,
            "taluka": tal if tal in geo._TALUKA_ALIASES else None,
            "locality": (str(raw.get("locality") or "").strip()[:100] or None)}


def _apply_location_hint(turn: Dict[str, Any], hint: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Code (not the model) uses the pin: fill a missing taluka/locality, and skip the 'where is this?'
    follow-up ONLY when location was the single missing detail."""
    d = (turn or {}).get("draft")
    if not hint or not d:
        return turn
    if hint["taluka"] and not d.get("taluka"):
        d["taluka"] = hint["taluka"]
    if hint["locality"] and not d.get("locality"):
        d["locality"] = hint["locality"]
    missing = set(d.get("missing_details") or [])
    if (turn.get("action_required") == "FOLLOWUP" and missing and missing <= {"location"}
            and d.get("taluka") and not d.get("is_multi_issue")):
        d["locality"] = d.get("locality") or "GPS location"
        d["missing_details"], d["followup_question"], d["is_ready_for_confirmation"] = [], None, True
        turn["action_required"] = "CONFIRMATION"
        turn["assistant_reply"] = build_confirmation_reply(
            d.get("language"), d.get("description"), d.get("locality"), d.get("taluka"), d.get("urgency"))
    return turn


@router.get("/geo/resolve")
def geo_resolve(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180),
                user: User = Depends(_ai_limit)):
    """After the citizen taps the pin: is it inside Nanded district, and which taluka/locality is it?
    Best-effort suggestion only (taluka/locality may be null); the citizen can always change it."""
    if not geo.valid_coords(lat, lon):
        raise HTTPException(422, "Invalid coordinates")
    return geo.resolve(lat, lon)


@router.get("/geo/search")
def geo_search(q: str = Query(..., min_length=3, max_length=100), user: User = Depends(CITIZEN)):
    """Landmark search for placing a pin by hand."""
    return {"items": geo.search_places(q.strip())}


@router.get("/geo/map-config")
def geo_map_config():
    """Satellite imagery is offered only when the deployment has set a provider."""
    url = settings.SATELLITE_TILE_URL
    return {"satellite_url": url if url.startswith("https://") else "", "satellite_attribution": settings.SATELLITE_ATTRIBUTION}


@router.post("/intake/chat")
def intake_chat_turn(req: ChatTurnRequest, db: Session = Depends(get_db), user: User = Depends(_ai_limit)):
    """Citizen chat turn in Marathi, Hindi, or English."""
    history = [{"role": str(h.get("role", ""))[:20], "content": _scrub(str(h.get("content", ""))[:2000])}
               for h in req.conversation_history[-30:]]
    lang = chat_guard.resolve_reply_lang(req.language, req.message)
    # Self-harm said anywhere in this chat: the helpline notice is shown on every path, including errors
    said = [str(h.get("content", "")) for h in history if h.get("role") == "user"] + [req.message]
    notice = notice_for(req.message, req.language) if is_self_harm(*said) else None

    def _noticed(t):
        if notice:
            if t.get("action_required") == "AI_UNAVAILABLE":
                t["action_required"] = "ERROR"      # the page shows the reply text only for this and normal turns
            t["safety_notice"] = notice
            t["assistant_reply"] = notice if t.get("action_required") != "CONFIRMATION" else f"{notice}\n\n{t['assistant_reply']}"
        return t

    pre = chat_guard.precheck(req.message, history, lang)
    if pre:
        return _noticed(pre)
    msg = _scrub(req.message)
    from app.services import prompt_injection
    if prompt_injection.log_if_detected(db, msg, source="chat"):
        db.commit()
    try:
        turn = intake_agent.process_turn(conversation_history=history, current_message=msg, db=db)
    except Exception:
        logging.getLogger(__name__).exception("intake turn failed")
        return _noticed(chat_guard.ai_unavailable_turn(lang))
    sensitive = safety_guard.inspect(msg).is_sensitive
    turn = chat_guard.stop_repeating(chat_guard.localize_turn(turn, lang, sensitive), history, lang)
    return _noticed(_apply_location_hint(turn, _location_hint(req.location)))

@router.post("/intake/confirm")
def intake_confirm_draft(req: ConfirmDraftRequest, db: Session = Depends(get_db), user: User = Depends(_ai_limit)):
    """Citizen confirms draft. Registered, clustered for duplicates, then processed by the Orchestrator."""
    desc = _scrub(str(req.draft.get("description", "")).strip())
    req.draft["description"] = desc
    if not desc or len(desc) > 3000:
        raise HTTPException(422, "Draft description is missing or too long")
    grievance = intake_agent.confirm_and_submit(draft_data=req.draft, citizen_id=_cid(user), db=db)
    grievance.geohash = compute_area_geohash(grievance.taluka, grievance.locality)
    raw_conf = req.draft.get("category_confidence", 0.55)
    try:
        llm_conf = round(max(0.0, min(1.0, float(raw_conf))), 3)
    except (TypeError, ValueError):
        llm_conf = 0.55
    evidence_packet = orchestrator.process_grievance(grievance=grievance, db=db, llm_confidence=llm_conf)
    # Own token is minted once; clustering makes the grievance adopt the incident token if it joins one.
    ensure_grievance_token(grievance, db)
    suggested_incident = clustering_engine.check_and_cluster(grievance=grievance, db=db)
    if suggested_incident and not suggested_incident.geohash:
        suggested_incident.geohash = grievance.geohash
    db.commit()
    if is_self_harm(desc):
        evidence_packet["safety_notice"] = notice_for(desc)
    evidence_packet["geohash"] = grievance.geohash
    evidence_packet["incident_token"] = grievance.incident_token
    if suggested_incident:
        evidence_packet["duplicate_grouping"] = {
            "incident_id": suggested_incident.id, "status": "SUGGESTED",
            "report_count": suggested_incident.report_count,
            "incident_token": suggested_incident.incident_token,
            "note": "Possible match with nearby complaints. Not linked until an officer confirms."
        }
    return evidence_packet

def _voice_error_response(status: int, code: str, debug: Optional[str] = None) -> JSONResponse:
    """Return a short machine code for voice errors; attach `debug` only when DEBUG_VOICE=1."""
    body: Dict[str, Any] = {"detail": code, "code": code}
    if os.getenv("DEBUG_VOICE") == "1" and debug:
        body["debug"] = debug
    return JSONResponse(status_code=status, content=body)


@router.post("/intake/voice")
async def intake_voice(file: UploadFile = File(...), conversation_history: str = Form("[]"),
                       confirm_transcript: bool = Form(False), stt_mode: Optional[str] = Form(None),
                       language: Optional[str] = Form(None),
                       db: Session = Depends(get_db), user: User = Depends(_ai_limit)):
    """Transcribes audio (format detected from content). By default returns the transcript for
    citizen confirmation/editing; pass confirm_transcript=True to proceed straight into intake."""
    contents = await file.read(MAX_VOICE_BYTES + 1)
    if len(contents) > MAX_VOICE_BYTES:
        return _voice_error_response(413, "audio_too_long", f"bytes>{MAX_VOICE_BYTES}")
    try:
        raw = json.loads(conversation_history or "[]")
        if not isinstance(raw, list):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "conversation_history must be a JSON list")
    history = [{"role": str(h.get("role", ""))[:20], "content": _scrub(str(h.get("content", ""))[:2000])}
               for h in raw[-30:] if isinstance(h, dict)]
    try:
        stt_res = sarvam_client.transcribe_audio(contents, mode=stt_mode, language=language)
    except SttError as e:
        record_failure("stt", e.status, e.code)
        return _voice_error_response(e.status, e.code, e.debug)
    if not confirm_transcript:
        return {
            "transcription": stt_res,
            "action_required": "TRANSCRIPT_CONFIRMATION",
            "assistant_reply": "Please verify or edit the transcribed text before submitting.",
            "ai_mode": getattr(sarvam_client, "last_ai_mode", "live"),
        }
    turn_res = intake_agent.process_turn(conversation_history=history, current_message=_scrub(stt_res["transcript"][:2000]), db=db)
    turn_res["transcription"] = stt_res
    return turn_res


@router.post("/grievances/submit")
async def direct_submit_grievance(
    description: str = Form(...),
    taluka: str = Form("Unknown"),
    locality: str = Form("General Area"),
    pincode: Optional[str] = Form(None),
    additional_info: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    category_id: Optional[str] = Form(None),
    urgency: Optional[str] = Form(None),          # accepted from old clients and ignored
    is_recurring: bool = Form(False),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    accuracy: Optional[float] = Form(None),
    location_source: Optional[str] = Form(None),        # GPS | MANUAL_PIN
    location_confirmed: bool = Form(False),             # the citizen confirmed the pin on the map
    landmark: Optional[str] = Form(None),
    asset_number: Optional[str] = Form(None),           # pole or asset number as the citizen read it: unverified
    captured_at: Optional[str] = Form(None),
    capture_seconds: Optional[float] = Form(None),
    device_latitude: Optional[float] = Form(None),      # the phone's own reading, kept if the pin was moved
    device_longitude: Optional[float] = Form(None),
    device_accuracy: Optional[float] = Form(None),
    join_handle: Optional[str] = Form(None),
    idempotency_key: Optional[str] = Form(None),
    idempotency_key_hdr: Optional[str] = Header(None, alias="Idempotency-Key"),
    consent: bool = Form(False),
    original: Optional[str] = Form(None),           # the citizen's own chat messages; description is the summary
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(_ai_limit),
):
    """
    Direct structured grievance submission (Form + optional Photo):
    Validates input & photo bytes, runs cheap keyword-only sensitive/urgent check (no AI/ML),
    and atomically persists the grievance + Attachment + AuditLog + Consent + background Job.
    """
    taluka = geo.canonical_taluka(taluka) or taluka          # "nanded" / "NANDED" -> "Nanded"
    clean_desc = _scrub(description.strip())
    valid, err_msg = is_valid_input(clean_desc)
    if not valid or len(clean_desc) > 3000:
        raise HTTPException(422, err_msg if not valid else "Description is too long (max 3000 chars)")

    if settings.CONSENT_REQUIRED and not consent:
        raise HTTPException(422, "consent_required")

    taluka_clean = taluka.strip()[:100] or "Unknown"
    locality_clean = locality.strip()[:100] or "General Area"
    clean_extra = _scrub((additional_info or "").strip())[:500]
    full_desc = f"{clean_desc} ({clean_extra})" if clean_extra else clean_desc
    own_words = _scrub((original or "").strip())[:6000]

    photo_bytes: Optional[bytes] = None
    photo_ct: Optional[str] = None
    if photo is not None and photo.filename:
        photo_bytes = await photo.read(MAX_PHOTO_BYTES + 1)
        if len(photo_bytes) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "Photo too large (max 3 MB)")
        photo_ct = _img_type(photo_bytes)
        if not photo_ct:
            raise HTTPException(415, "Only JPEG, PNG or WebP photos are allowed")

    idem = valid_idempotency_key(idempotency_key_hdr or idempotency_key)
    idem_hash = None
    if idem:
        photo_sha = hashlib.sha256(photo_bytes).hexdigest() if photo_bytes is not None else ""
        idem_payload = json.dumps({
            "description": full_desc,
            "taluka": taluka_clean,
            "locality": locality_clean,
            "pincode": (pincode or "").strip(),
            "language": language or "",
            "category_id": category_id or "",
            "is_recurring": bool(is_recurring),
            "latitude": latitude,
            "longitude": longitude,
            "location_source": location_source or "",
            "location_confirmed": bool(location_confirmed),
            "landmark": _scrub((landmark or "").strip())[:160],
            "asset_number": (places.clean_asset(_scrub((asset_number or "").strip())) or ""),
            "join_handle": join_handle or "",
            "consent": bool(consent),
            "photo_sha256": photo_sha,
        }, sort_keys=True, separators=(",", ":"))
        idem_hash = hashlib.sha256(idem_payload.encode("utf-8")).hexdigest()

    def _replay_or_409(prior: Grievance) -> Dict[str, Any]:
        if prior.idempotency_hash and idem_hash and prior.idempotency_hash != idem_hash:
            raise HTTPException(409, "idempotency_key_conflict")
        prior_job = db.query(Job).filter(Job.complaint_id == prior.reference_no, Job.type == "process_complaint").first()
        return {
            "reference_no": prior.reference_no,
            "job_id": prior_job.id if prior_job else None,
            "status": prior.status,
            "status_message": "received, waiting for processing" if prior.status in ("RECEIVED", "SENSITIVE_HOLD") and prior.category_id is None else prior.status,
            "priority": prior.priority,
            "incident_token": prior.incident_token,
            "idempotent_replay": True,
            **({"safety_notice": notice_for(prior.raw_text)} if is_self_harm(prior.raw_text) else {}),
            "queued": True,
        }

    if idem:
        prior = db.query(Grievance).filter(Grievance.citizen_id == _cid(user), Grievance.idempotency_key == idem).first()
        if prior is not None:
            return _replay_or_409(prior)

    if join_handle:
        try:
            similar_service.precheck_join(db, user.id, _cid(user), join_handle)
        except similar_service.JoinError as e:
            raise HTTPException(e.status, e.message)

    det_lang = (language or detect_language(full_desc))[:20]   # column is VARCHAR(20); Postgres enforces it
    draft_data = {
        "description": full_desc,
        "taluka": taluka_clean,
        "locality": locality_clean,
        "language": det_lang,
        "original": own_words,
    }

    pin = location.shared_pin(latitude, longitude, accuracy, location_source, device_latitude, device_longitude)
    shared = pin is not None
    taken = location.captured_time(captured_at) if shared else None

    grievance = None
    job = None
    for attempt in range(3):
        ref_no = f"GRV-2026-{uuid.uuid4().hex[:10].upper()}"
        try:
            grievance = intake_agent.confirm_and_submit(
                draft_data=draft_data,
                citizen_id=_cid(user),
                db=db,
                defer_classification=True,
                ref_no=ref_no,
            )
            if own_words:
                db.add(CitizenOriginal(reference_no=grievance.reference_no, text=own_words))
            if idem:
                grievance.idempotency_key = idem
                grievance.idempotency_hash = idem_hash
            if consent:
                quality_api.record_consent(db, _cid(user), grievance.reference_no, det_lang)

            grievance.geohash = compute_area_geohash(
                grievance.taluka, grievance.locality,
                lat=pin[0] if pin else None,
                lon=pin[1] if pin else None,
                pincode=pincode,
            )
            if pin:
                plat, plon, pacc, psrc = pin
                if grievance.identity_mask:
                    plat, plon = geo.coarsen(plat, plon)
                    pacc, psrc = None, psrc + "_COARSE"
                grievance.latitude, grievance.longitude = plat, plon
                grievance.location_accuracy_m = round(float(pacc), 1) if pacc is not None and 0 <= float(pacc) <= 100000 else None
                grievance.location_source = psrc
            if shared:
                grievance.location_confirmed_by = "CITIZEN" if location_confirmed else None
                grievance.location_captured_at = taken
                if capture_seconds is not None and 0 <= capture_seconds <= 600:
                    grievance.capture_seconds = round(capture_seconds, 1)
                if geo.valid_coords(device_latitude, device_longitude) and geo.in_district(device_latitude, device_longitude):
                    location.record(db, grievance, "DEVICE_FIX", device_latitude, device_longitude, device_accuracy, "GPS", taken)
                location.record(db, grievance, "CONFIRMED_PIN" if location_confirmed else "SHARED_PIN",
                                pin[0], pin[1], pin[2], pin[3], taken)
            grievance.landmark = _scrub((landmark or "").strip())[:160] or None
            grievance.asset_number = places.clean_asset(_scrub((asset_number or "").strip()))
            location.protect(db, grievance)
            places.enrich(grievance)

            if photo_bytes is not None and photo_ct is not None:
                first_photo = Attachment(
                    grievance_id=grievance.reference_no,
                    content_type=photo_ct,
                    data=_clean_photo(photo_bytes, photo_ct),
                )
                db.add(first_photo)
                photo_evidence.note_citizen_photo(db, first_photo, photo_bytes)

            job_priority = 100 if grievance.status == "SENSITIVE_HOLD" else (75 if grievance.priority == "L4" else 50)
            job = Job(
                complaint_id=grievance.reference_no,
                type="process_complaint",
                status="pending",
                priority=job_priority,
            )
            db.add(job)
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            if idem:
                prior = db.query(Grievance).filter(
                    Grievance.citizen_id == _cid(user),
                    Grievance.idempotency_key == idem,
                ).first()
                if prior is not None:
                    return _replay_or_409(prior)
            if attempt == 2:
                raise HTTPException(500, "Could not allocate unique ticket reference")

    return {
        "reference_no": grievance.reference_no,
        "job_id": job.id if job else None,
        "status": grievance.status,
        "status_message": notice_for(grievance.raw_text) if is_self_harm(grievance.raw_text) else "received, waiting for processing",
        "priority": grievance.priority,
        "incident_token": None,
        "queued": True,
        **({"safety_notice": notice_for(grievance.raw_text)} if is_self_harm(grievance.raw_text) else {}),
    }


def _silent_enabled() -> None:
    if not settings.SILENT_CITIZEN_ENABLED:
        raise HTTPException(404, "not_found")


# the flag is checked before sign-in, so a switched-off feature answers 404 to everyone
@router.get("/silent-cases", dependencies=[Depends(_silent_enabled)])
def silent_cases(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """T9: cases waiting on a silent citizen that need a person. Own departments only; references, no complaint text."""
    items = [i for i in silent_citizens.find_silent(db) if i["needs_human"]]
    mine = staff_scope.allowed_refs(db, user, [i["reference_no"] for i in items])
    return {"items": [{k: i[k] for k in ("reference_no", "waiting_for", "hours", "urgent")}
                      for i in sorted(items, key=lambda i: -i["hours"]) if i["reference_no"] in mine]}


# --- 2b. Similar complaints, translation, voice output ---
class SimilarRequest(BaseModel):
    description: str = Field(min_length=5, max_length=3000)
    taluka: Optional[str] = Field(default=None, max_length=100)
    locality: Optional[str] = Field(default=None, max_length=100)
    category_id: Optional[str] = Field(default=None, max_length=10)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    accuracy: Optional[float] = Field(default=None, ge=0, le=100000)
    location_source: Optional[str] = Field(default=None, max_length=20)
    asset_number: Optional[str] = Field(default=None, max_length=40)

class SimilarFeedback(BaseModel):
    handle: str = Field(min_length=10, max_length=1200)

class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    target: str = Field(min_length=2, max_length=10)
    source: Optional[str] = Field(default="auto", max_length=10)

class KnowledgeRequest(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    language: Optional[str] = Field(default="en", max_length=10)

class EnhanceRequest(BaseModel):
    text: str = Field(min_length=5, max_length=2000)
    language: str = Field(min_length=2, max_length=10)

class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str = Field(min_length=2, max_length=10)


@router.post("/grievances/similar")
def similar_complaints(req: SimilarRequest, db: Session = Depends(get_db), user: User = Depends(_ai_limit)):
    """Before filing: active nearby complaints that look like the same issue. Suggestions only; the citizen decides.
    Returns opaque handles (never other citizens' reference numbers, text or exact coordinates)."""
    if not settings.SIMILAR_ENABLED:
        return {"items": []}
    cat = req.category_id if (req.category_id and re.fullmatch(r"C\d{3}", req.category_id)) else None
    desc = _scrub(req.description.strip())
    if cat is None:
        ret = retrieval_engine.search(normalize_to_english(desc), db, top_k=3, taluka_filter=req.taluka, locality_filter=req.locality)
        cat = ret.get("top_category_vote") or None
    items = similar_service.find_similar(db, user.id, _cid(user), desc, req.taluka, req.locality, cat, req.latitude, req.longitude,
                                       req.accuracy, req.location_source, _scrub(req.asset_number or ""))
    return {"items": items}


@router.post("/grievances/similar/not-same")
def similar_not_same(req: SimilarFeedback, db: Session = Depends(get_db), user: User = Depends(_ai_limit)):
    if not similar_service.record_not_same(db, user.id, _cid(user), req.handle):
        raise HTTPException(422, "This suggestion has expired.")
    return {"ok": True}


@router.post("/translate")
def translate_text(req: TranslateRequest, user: User = Depends(_ai_limit)):
    """User-requested machine translation en/hi/mr. Returns a translation only; the original is never modified."""
    try:
        if not may_send_to_ai(req.text):
            raise HTTPException(403, "Machine translation is off for sensitive text.")
        res = translation_service.translate(_scrub(req.text), req.source, req.target)
    except TranslationError as e:
        raise HTTPException(e.status, e.message)
    res["machine_translated"] = True
    return res


@router.post("/knowledge")
def civic_knowledge(req: KnowledgeRequest, db: Session = Depends(get_db), user: User = Depends(_ai_limit)):
    """'Which department handles water leakage?' Answered only from the category master + department directory.
    Never files a complaint; `matched: false` means 'not sure' and the UI says so."""
    q = normalize_to_english(_scrub(req.question.strip()))
    cats = [{"category_id": c.category_id, "category": c.category, "subcategory": c.subcategory,
             "responsible_department_id": c.responsible_department_id, "responsible_department": c.responsible_department,
             "sla_days": c.sla_days, "sensitive": c.sensitive} for c in db.query(Category).all()]
    deps = [{"department_id": d.department_id, "department_name": d.department_name, "service_scope": d.service_scope}
            for d in db.query(Department).all()]
    res = knowledge_service.answer(q, cats, deps)
    for it in res["items"]:
        it.pop("score", None)
    return res


@router.post("/intake/enhance")
def enhance_complaint(req: EnhanceRequest, user: User = Depends(_ai_limit)):
    """Optional clearer wording. Returns `enhanced: null` when the rewrite would add facts; the citizen picks original or enhanced."""
    try:
        if not may_send_to_ai(req.text):
            return {"enhanced": None}          # sensitive wording is not sent to the model
        return enhance_service.enhance(_scrub(req.text), req.language[:2].lower())
    except enhance_service.EnhanceError as e:
        raise HTTPException(e.status, e.message)


@router.post("/tts")
def text_to_speech(req: TtsRequest, user: User = Depends(_ai_limit)):
    """Spoken version of text in en/hi/mr (WAV). 503 means: use the browser voice or just read the text."""
    # App's own fixed confirmation templates skip e5 (keyword rules still run); citizen text uses full check.
    if not may_send_to_ai(req.text, use_e5=not tts_service.is_app_fixed_message(req.text)):
        return _voice_error_response(503, "sensitive_text", None)     # the page then uses the browser's own voice
    try:
        audio = tts_service.synthesize(_scrub(req.text), req.language)
    except tts_service.TtsError as e:
        record_failure("tts", e.status, e.code)
        return _voice_error_response(e.status, e.code, e.debug)
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "private, no-store"})


class CaseTranslateRequest(BaseModel):
    text: Optional[str] = Field(default=None, max_length=1500)   # an officer's note; omit to translate the complaint itself
    target: Optional[str] = Field(default=None, max_length=10)    # en | mr | hi (default: English / citizen's language)


@router.post("/grievances/{ref_no}/translate")
def translate_grievance(ref_no: str, req: CaseTranslateRequest, db: Session = Depends(get_db),
                        user: User = Depends(_staff_ai_limit)):
    """Staff only. No text -> the complaint translated to English (or `target`). With text -> an officer note
    translated into the citizen's language so they can read the update. The original is never modified."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(status_code=404, detail="Grievance not found")
    if is_sensitive_case(g, db):
        raise HTTPException(403, "Confidential cases are not sent to the translation service")
    citizen_lang = g.language or "English"
    if not case_may_use_ai(g) or not may_send_to_ai(req.text):
        raise HTTPException(403, "This case is protected, so machine translation is off.")
    try:
        if req.text and req.text.strip():
            # officer-authored text is sent as written (scrubbing would mangle a phone number meant for the citizen)
            res = translation_service.translate(req.text.strip(), "auto", req.target or citizen_lang)
        else:
            res = translation_service.translate(_scrub(g.raw_text or ""), citizen_lang, req.target or "en")
    except TranslationError as e:
        raise HTTPException(e.status, e.message)
    res["translated_text"] = res.get("translated")       # field name the staff desk reads
    res["citizen_language"] = citizen_lang
    res["machine_translated"] = True
    return res


@router.get("/grievances/{ref_no}/nearby")
def grievance_nearby(ref_no: str, radius_m: int = Query(500, ge=50, le=2000), db: Session = Depends(get_db),
                     user: User = Depends(STAFF)):
    """Other open cases within `radius_m`, so one crew can clear several in a single trip. Officers only see their
    own department's cases; sensitive cases are never listed."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(status_code=404, detail="Grievance not found")
    dept = None if user.role == roles.ADMIN else user.department_id
    return {"radius_m": radius_m, "has_location": g.latitude is not None,
            "cases": geo_analytics.nearby_cases(db, g, radius_m=radius_m, department_id=dept)}


class LocationCorrection(BaseModel):
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    accuracy_m: Optional[float] = Field(default=None, ge=0, le=100000)
    note: str = Field(min_length=1, max_length=300)


def _location_case(ref_no: str, db: Session, user: User) -> Grievance:
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(status_code=404, detail="Grievance not found")
    return g


@router.get("/grievances/{ref_no}/location")
def grievance_location(ref_no: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Position, accuracy, source, review flag, place fields, history and directions for the officer map."""
    return location.staff_view(db, _location_case(ref_no, db, user))


@router.post("/grievances/{ref_no}/location/correct")
def grievance_location_correct(ref_no: str, req: LocationCorrection, db: Session = Depends(get_db),
                               user: User = Depends(STAFF)):
    """On-site correction. With latitude and longitude the pin moves; without them the position is confirmed as
    it is. A note is required. The citizen's own position is kept, and every step is recorded."""
    g = _location_case(ref_no, db, user)
    try:
        result = location.officer_correct(db, g, user, req.latitude, req.longitude, req.accuracy_m, _scrub(req.note))
    except location.CorrectionError as e:
        db.rollback()
        raise HTTPException(e.status, e.message)
    db.commit()
    return {**result, "location": location.staff_view(db, g)}


@router.get("/analytics/geo")
def analytics_geo(days: int = Query(30, ge=1, le=365), category: Optional[str] = Query(None, max_length=20),
                  db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Admin map: ~1 km heat cells + hotspots. Sensitive cases only ever appear as counts."""
    return geo_analytics.geo_overview(db, days=days, category_id=category)


@router.get("/analytics/equity")
def analytics_equity(days: int = Query(90, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Per-taluka workload and resolution speed (which areas wait longest)."""
    return geo_analytics.equity_by_taluka(db, days=days)


HEAT_DAYS = (30, 90, 365)


@router.get("/analytics/heat")
def analytics_heat(days: int = Query(90), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Pin positions for the staff heat map: coordinates only. Officers get their department's cases, admins all.
    Sensitive and not-yet-screened complaints are left out for everyone."""
    if days not in HEAT_DAYS:
        raise HTTPException(422, "days must be 30, 90 or 365")
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    categories = {c.category_id: c for c in db.query(Category).all()}
    # Named columns only. policy_verdict stays empty until a complaint has been screened.
    query = _scope(db.query(Grievance.category_id, Grievance.latitude, Grievance.longitude, Grievance.status,
                            Grievance.policy_verdict, Grievance.identity_mask), user)
    query = query.filter(Grievance.created_at >= since, Grievance.policy_verdict.isnot(None))
    points = [{"lat": g.latitude, "lon": g.longitude} for g in query.yield_per(1000)
              if geo.valid_coords(g.latitude, g.longitude) and not left_out(g, categories.get(g.category_id))]
    return {"days": days, "points": points}


# --- 3. Grievance Queue & Evidence ---
def _sentiment(g: Grievance) -> Optional[str]:
    """Tone badge for staff. None for held and identity-hidden cases: a tone label has no place on them."""
    held = g.identity_mask or "SENSITIVE_HOLD" in (g.status, g.policy_verdict)
    return None if held else (g.sentiment or "NEUTRAL")


def _row(g: Grievance, citizen_view: bool = False) -> Dict[str, Any]:
    d = {
        "reference_no": g.reference_no,
        "raw_text": g.raw_text,
        "category_id": g.category_id,
        "department_id": g.department_id,
        "secondary_department_id": g.secondary_department_id,
        "taluka": g.taluka, "locality": g.locality,
        "priority": g.priority, "status": g.status,
        "status_message": "received, waiting for processing" if (g.status in ("RECEIVED", "SENSITIVE_HOLD") and g.category_id is None) else g.status,
        "assigned_to": g.assigned_to,
        "incident_token": g.incident_token,
        "citizen_flagged_recurring": g.citizen_flagged_recurring,
        "recurrence_verified": g.recurrence_verified,
        "created_at": g.created_at.isoformat() if g.created_at else None,
        "due_date": g.due_date.isoformat() if g.due_date else None,
    }
    if not citizen_view and is_sensitive_case(g, object_session(g)):
        d["raw_text"] = "Confidential: open the case to read it."
    if not citizen_view:
        d.update({
            "citizen_id": "ANONYMOUS_PROTECTED" if g.identity_mask else g.citizen_id,
            "confidence": g.confidence, "policy_verdict": g.policy_verdict,
            "policy_rule": g.policy_rule, "identity_mask": g.identity_mask,
            "needs_review": bool(g.needs_review), "review_reason": g.review_reason,
            "sentiment": _sentiment(g),
            "safety_doubt": urgency_levels.SAFETY_DOUBT in (g.review_reason or ""),
            "latitude": g.latitude, "longitude": g.longitude,
            "location_accuracy_m": g.location_accuracy_m, "location_source": g.location_source,
            "location_flag": g.location_flag, "location_needs_review": g.location_needs_review,
            "location_confirmed_by": g.location_confirmed_by, "landmark": g.landmark,
            "location_captured_at": g.location_captured_at.isoformat() if g.location_captured_at else None,
        })
    return d

def _open_question_counts(db: Session, refs: list) -> Dict[str, int]:
    """Unanswered follow-up questions per case; nothing when the assessor is switched off."""
    if not refs or not (settings.AGENTS_ENABLED and settings.AGENT_ASSESSOR_ENABLED):
        return {}
    from app.agents.assessor.models import AgQuestion
    rows = db.query(AgQuestion).filter(AgQuestion.reference_no.in_(refs), AgQuestion.answers_json.is_(None)).all()
    return {q.reference_no: len(json.loads(q.factors_json)) for q in rows}


@router.get("/my/grievances")
def my_grievances(
    limit_: int = Query(50, alias="limit", ge=1, le=100), offset: int = Query(0, ge=0),
    db: Session = Depends(get_db), user: User = Depends(CITIZEN),
):
    """A citizen's own complaints."""
    q = db.query(Grievance).filter(Grievance.citizen_id == _cid(user))
    total = q.count()
    rows = q.order_by(Grievance.created_at.desc()).offset(offset).limit(limit_).all()
    refs = [g.reference_no for g in rows]
    photos = dict(db.query(Attachment.grievance_id, func.count(Attachment.id))
                  .filter(Attachment.grievance_id.in_(refs), Attachment.kind == "CITIZEN")
                  .group_by(Attachment.grievance_id).all()) if refs else {}
    asked = _open_question_counts(db, refs)
    items = [_row(g, citizen_view=True) | {"updated_at": g.updated_at.isoformat() if g.updated_at else None,
                                           "photo_count": photos.get(g.reference_no, 0),
                                           "open_questions": asked.get(g.reference_no, 0)} for g in rows]
    return {"total": total, "items": items}

def _queue_search(db: Session, ordered_query, user: User, text: str) -> case_search.Result:
    """Search inside an already scoped and filtered Grievance query."""
    base = ordered_query.outerjoin(Category, Category.category_id == Grievance.category_id)
    primary = None if user.role == roles.ADMIN else Grievance.department_id.in_(staff_scope.departments(db, user))
    return case_search.run(db, base, text, case_query._sensitive(), case_query._level_rank(), primary)


@router.get("/grievances")
def list_grievances(
    status: Optional[str] = None,
    department_id: Optional[str] = None,
    verdict: Optional[str] = None,
    q: Optional[str] = Query(None, max_length=100),
    overdue: bool = False,
    sort: str = Query("urgency", pattern="^(urgency|due|newest)$"),
    limit_: int = Query(50, alias="limit", ge=1, le=200),
    offset: int = Query(0, ge=0),
    tab: Optional[str] = Query(None, pattern="^(active|awaiting|escalated|resolved|closed)$"),
    db: Session = Depends(get_db),
    user: User = Depends(STAFF),
):
    """Paginated queue. Officers are scoped to their department; sensitive identities are masked."""
    qry = _scope(db.query(Grievance), user)
    if status:
        qry = qry.filter(Grievance.status == status)
    if department_id:
        if task_service.enabled():
            qry = qry.filter(exists().where(
                (GrievanceTask.reference_no == Grievance.reference_no)
                & (GrievanceTask.department_id == department_id)
            ))
        else:
            qry = qry.filter(or_(Grievance.department_id == department_id, Grievance.secondary_department_id == department_id))
    if verdict:
        qry = qry.filter(Grievance.policy_verdict == verdict)
    text_q = q.strip() if (q and q.strip()) else None   # complaint text is encrypted: see services/case_search.py
    if overdue:
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        if task_service.enabled():
            qry = qry.filter(exists().where(
                (GrievanceTask.reference_no == Grievance.reference_no)
                & (GrievanceTask.due_date < now_naive)
                & GrievanceTask.status.notin_(list(task_service.DONE_STATUSES | task_service.CANCELLED_STATUSES))
            ))
        else:
            qry = qry.filter(Grievance.due_date < now_naive,
                             Grievance.status.notin_(("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")))
    tabs = lifecycle.tab_filters(staff_scope.departments(db, user) if (user.role != roles.ADMIN and task_service.enabled()) else None)
    if text_q:
        found_ids = [h.id for h in _queue_search(db, qry, user, text_q).hits]
        base = db.query(Grievance).filter(Grievance.id.in_(found_ids))
    else:
        base = qry
    counts = {name: base.filter(cond).count() for name, cond in tabs.items()}
    if tab:
        qry = qry.filter(tabs[tab])
    total = qry.count() if not text_q else 0
    prio_rank = case(
        *[(Grievance.priority == level, urgency_levels.rank(level)) for level in reversed(urgency_levels.LEVELS)],
        else_=0,
    )
    if sort == "due":
        if task_service.enabled():
            task_due = (db.query(func.min(GrievanceTask.due_date))
                        .filter(GrievanceTask.reference_no == Grievance.reference_no)
                        .correlate(Grievance).scalar_subquery())
            order = (task_due.asc().nulls_last(), prio_rank.desc())
        else:
            order = (Grievance.due_date.asc().nulls_last(), prio_rank.desc())
    elif sort == "newest":
        order = (Grievance.created_at.desc(),)
    else:      # within one priority, confidential safety holds come first
        held_first = case((Grievance.policy_verdict == "SENSITIVE_HOLD", 1), else_=0)
        order = (prio_rank.desc(), held_first.desc(), Grievance.created_at.desc())
    if tab == "active":
        now_n = datetime.now(timezone.utc).replace(tzinfo=None)
        order = (case((Grievance.status == "ESCALATED", 1), else_=0).desc(),
                 case((Grievance.due_date < now_n, 1), else_=0).desc(),
                 prio_rank.desc(), Grievance.due_date.asc().nulls_last())
    elif tab in ("resolved", "closed") and sort == "urgency":
        order = (Grievance.updated_at.desc(),) if hasattr(Grievance, "updated_at") else (Grievance.id.desc(),)
    if text_q:
        hits = _queue_search(db, qry.order_by(*order), user, text_q).hits
        chosen = hits[offset:offset + limit_]
        found = {g.id: g for g in db.query(Grievance).filter(Grievance.id.in_([h.id for h in chosen]))}
        items = [_row(found[h.id]) | {"match": h.match, "match_reason": h.reason} for h in chosen if h.id in found]
        return staff_scope.redact(db, user, {"total": len(hits), "items": items, "counts": counts})
    rows = qry.order_by(*order).offset(offset).limit(limit_).all()
    return staff_scope.redact(db, user, {"total": total, "counts": counts,
                                        "items": [_row(g) | _resolution(db, g, user) | _transfer_mark(db, g)
                                                  | ({"waiting_for": two_department.waiting_for(db, g.reference_no)}
                                                     if task_service.enabled() else {}) for g in rows]})


def _resolution(db: Session, g: Grievance, user: User) -> Dict[str, Any]:
    if g.status not in ("RESOLVED",) + lifecycle.CLOSED:
        return {}
    h = (db.query(StatusHistory).filter(StatusHistory.grievance_id == g.reference_no,
                                        StatusHistory.to_status == "RESOLVED")
         .order_by(StatusHistory.id.desc()).first())
    if h is None:
        return {}
    at = h.timestamp.replace(tzinfo=None)
    proofs = db.query(Attachment).filter(Attachment.grievance_id == g.reference_no,
                                         Attachment.kind == "RESOLUTION").order_by(Attachment.id.desc())
    photo = next((a.id for a in proofs if two_department.may_see_photo(db, user, a)), None)
    return {"resolution": {"by": h.actor, "at": at.isoformat() + "Z", "photo_id": photo,
                           "days": (at - g.created_at.replace(tzinfo=None)).days,
                           "on_time": at <= g.due_date.replace(tzinfo=None) if g.due_date else None}}


def _incident_report_count(db: Session, ref_no: str) -> int:
    """Live frequency: number of active reports in the incident this grievance belongs to (1 if none)."""
    from app.db.models import Incident, IncidentMember
    m = (
        db.query(IncidentMember)
        .filter(IncidentMember.grievance_id == ref_no, IncidentMember.status != "REJECTED")
        .first()
    )
    inc = db.get(Incident, m.incident_id) if m else None
    return inc.report_count if inc and inc.report_count else 1

@router.get("/grievances/{ref_no}/evidence")
def get_case_evidence(ref_no: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Similar past cases with the reason for each. Supporting evidence; changes nothing on the case."""
    if not settings.RAG_EVIDENCE_ENABLED:
        raise HTTPException(404, "not_found")
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if g is None or not _can_view(g, user, db):
        raise HTTPException(404, "not_found")
    model = None
    if settings.RAG_SYNTHESIS_ENABLED:
        from app.agents.loader import get_model_client
        model = get_model_client()
    return evidence_for_case(db, ref_no, model=model, allow=lambda r: staff_scope.history_allowed(
        user, r["department_id"], r["sensitive"], r["identity_hiding"]))


@router.get("/grievances/{ref_no}")
def get_grievance_details(ref_no: str, request: Request, db: Session = Depends(get_db), user: User = Depends(current_case_viewer)):
    """Detail view. Citizens: own cases only, without internal AI/policy internals."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user, db):
        raise HTTPException(status_code=404, detail="Grievance not found")  # 404 not 403: don't leak existence
    quality_api.log_sensitive_access(db, g, user, request)      # staff opening a confidential case is recorded

    cat = db.query(Category).filter(Category.category_id == g.category_id).first() if g.category_id else None
    history = db.query(StatusHistory).filter(StatusHistory.grievance_id == ref_no).order_by(StatusHistory.timestamp).all()
    pending_job = db.query(Job).filter(
        Job.complaint_id == ref_no,
        Job.status.in_(("pending", "processing")),
    ).first()
    review_job = db.query(Job).filter(
        Job.complaint_id == ref_no,
        Job.status == "review",
    ).first()
    status_message = (
        "received, waiting for processing"
        if (g.status in ("RECEIVED", "SENSITIVE_HOLD") and (pending_job is not None or g.category_id is None))
        else g.status
    )
    is_staff = user.role in roles.CASE_STAFF
    citizen_photos = db.query(Attachment).filter(Attachment.grievance_id == ref_no, Attachment.kind == "CITIZEN").all()
    retake_reason = None
    for cp in citizen_photos:
        if cp.analysis_json:
            try:
                pa = json.loads(cp.analysis_json)
                if pa.get("hard") or not pa.get("ok", True):
                    retake_reason = (pa.get("reasons") or ["Photo quality too low"])[0]
                    break
            except ValueError:
                pass

    out: Dict[str, Any] = {
        **({"safety_notice": notice_for(g.raw_text)} if is_self_harm(g.raw_text, g.normalized_text) else {}),
        "grievance": {
            "reference_no": g.reference_no, "raw_text": g.raw_text,
            "taluka": g.taluka, "locality": g.locality, "status": g.status,
            "status_message": status_message,
            "priority": g.priority, "assigned_to": g.assigned_to,
            "geohash": g.geohash, "incident_token": g.incident_token,
            "incident_report_count": _incident_report_count(db, g.reference_no),
            "photo_needs_retake": retake_reason is not None,
            "photo_retake_reason": retake_reason,
            "due_date": g.due_date.isoformat() if g.due_date else None,
            "created_at": g.created_at.isoformat() if g.created_at else None,
        },
        "category": {
            "category_id": cat.category_id if cat else None,
            "category": cat.category if cat else None,
            "subcategory": cat.subcategory if cat else None,
            "sla_days": cat.sla_days if cat else None,
        },
        "status_history": [
            {"from_status": sh.from_status, "to_status": sh.to_status,
             "actor": sh.actor if is_staff else ("Citizen" if sh.actor.startswith("CITIZEN") else ("Autonomous Agent" if sh.actor == "AI_AUTONOMY_AGENT" else "Department")),
             "note": sh.note if (is_staff or (sh.actor == "AI_AUTONOMY_AGENT" and not g.identity_mask)) else None,
             "timestamp": sh.timestamp.isoformat()}
            for sh in history
        ],
    }
    own = db.get(CitizenOriginal, ref_no)
    out["citizen_original"] = own.text if own else None
    if settings.POLICY_FIELDS_ENABLED:
        from app.services import policy_fields
        qs = policy_fields.pending_questions(db, g, mark_asked=False)
        out["policy_questions"] = [
            {"field_id": q["field_id"], "prompt": q["prompt"], "type": q["type"], "constraint": q.get("constraint", "")}
            for q in qs
        ]
        out["policy_answers"] = {} if (g.identity_mask and not is_staff) else policy_fields.parse_answers_json(g.answers_json)
    if task_service.multi_category_enabled():
        act_tasks = task_service.active_tasks(db, ref_no)
        eff_due = task_service.effective_due_date(act_tasks, g.due_date)
        out["grievance"]["due_date"] = eff_due.isoformat() if eff_due else None
        depts = {d.department_id: d.department_name for d in db.query(Department).all()}
        cats = {c.category_id: c.subcategory for c in db.query(Category).all()}
        out["department_progress"] = [
            {
                "task_id": t.id,
                "department_id": t.department_id,
                "department_name": depts.get(t.department_id, t.department_id or "Pending"),
                "category_id": t.category_id,
                "category_name": cats.get(t.category_id, t.category_id),
                "status": t.status,
                "due_date": t.due_date.isoformat() if t.due_date else None,
            }
            for t in act_tasks
        ]
        if user.role in (roles.JUNIOR, roles.SENIOR):     # another department: which one and how far, no more
            mine = two_department.visible_ids(db, ref_no, user)
            out["department_progress"] = [
                p if p["task_id"] in mine else {k: p[k] for k in ("department_id", "department_name", "status")}
                for p in out["department_progress"]]
    if is_staff:
        work_orders = db.query(WorkOrder).filter(WorkOrder.grievance_id == ref_no).all()
        mem = db.query(IncidentMember).filter(
            IncidentMember.grievance_id == ref_no, IncidentMember.status != "REJECTED"
        ).first()
        inc = db.query(Incident).filter(Incident.id == mem.incident_id).first() if mem else None
        report_count = inc.report_count if inc else 1
        photos = db.query(Attachment).filter(Attachment.grievance_id == ref_no).all()
        out["grievance"].update({
            "citizen_id": "ANONYMOUS_PROTECTED" if g.identity_mask else g.citizen_id,
            "department_id": g.department_id,
            "secondary_department_id": g.secondary_department_id,
            "confidence": g.confidence, "policy_verdict": g.policy_verdict,
            "policy_rule": g.policy_rule, "identity_mask": g.identity_mask,
            "sentiment": _sentiment(g),
            "urgency_assessment": urgency_levels.assessment(g),
            "safety_doubt": urgency_levels.SAFETY_DOUBT in (g.review_reason or ""),
            "worker_review_error": review_job.last_error if review_job else None,
            "report_count": report_count,
            "incident_id": inc.id if inc else None,
            "citizen_flagged_recurring": g.citizen_flagged_recurring,
            "recurrence_verified": g.recurrence_verified,
            "recurrence_note": g.recurrence_note, "language": g.language,
            "latitude": g.latitude, "longitude": g.longitude,
            "location_accuracy_m": g.location_accuracy_m, "location_source": g.location_source,
            "location_flag": g.location_flag, "location_needs_review": g.location_needs_review,
            "location_confirmed_by": g.location_confirmed_by, "landmark": g.landmark,
            "location_captured_at": g.location_captured_at.isoformat() if g.location_captured_at else None,
        })
        out["photos"] = [
            {"id": p.id, "kind": p.kind, "content_type": p.content_type, "phash": p.phash,
             "analysis": json.loads(p.analysis_json) if p.analysis_json else None}
            for p in photos
        ]
        out["category"].update({
            "sensitive": cat.sensitive if cat else False,
            "identity_hiding": cat.identity_hiding if cat else False,
            "auto_resolution_allowed": cat.auto_resolution_allowed if cat else False,
        })
        if photo_evidence.enabled():
            out["photo_evidence"] = photo_evidence.view(db, user, ref_no)
        if task_service.enabled():
            visible_tasks = task_service.tasks_for_user(db, ref_no, user)
            out["tasks"] = [task_service.visible_task_dict(t, db) | {"primary": t.department_id == g.department_id}
                            for t in visible_tasks]
            out["other_tasks"] = two_department.others(db, g, user)
            out["waiting_for"] = two_department.waiting_for(db, ref_no)
            out["status_history"] = two_department.history_for(db, g, user, out["status_history"])
            out["photos"] = [p for p in out["photos"]
                             if two_department.may_see_photo(db, user, db.get(Attachment, p["id"]))]
            if out.get("photo_evidence") and user.role in (roles.JUNIOR, roles.SENIOR):
                shown = {p["id"] for p in out["photos"]}
                if any(p.kind == "RESOLUTION" and p.id not in shown for p in photos):
                    out.pop("photo_evidence")
            if visible_tasks:
                primary_t = visible_tasks[0]
                eff_due = task_service.effective_due_date(visible_tasks, g.due_date)
                out["grievance"]["department_id"] = primary_t.department_id
                out["grievance"]["assigned_to"] = primary_t.assignee
                out["grievance"]["due_date"] = eff_due.isoformat() if eff_due else None
        out["work_orders"] = [
            {"id": wo.id, "department_id": wo.department_id, "assignee": wo.assignee,
             "webhook_id": wo.mock_webhook_id, "status": wo.status, "created_at": wo.created_at.isoformat()}
            for wo in work_orders
            if not task_service.enabled() or user.role not in (roles.JUNIOR, roles.SENIOR)
            or wo.department_id in staff_scope.departments(db, user)
        ]
        out["delay_prediction"] = sla_predictor.predict_case_delay(g, db)
        if g.category_id is not None:
            out["recurrence_hint"] = clustering_engine.detect_recurrence(g, db, narrow=lambda q: staff_scope.own_cases(q, user))
            ret = retrieval_engine.search(
                query=g.normalized_text or g.raw_text,
                db=db,
                top_k=3,
                taluka_filter=g.taluka,
                locality_filter=g.locality,
                allow=lambda r: staff_scope.history_allowed(user, r["department_id"], r["sensitive"], r["identity_hiding"]),
            )
            out["precedents"] = {
                "retrieval_quality": ret["retrieval_quality"],
                "suggested_resolution_note": ret.get("suggested_resolution_note"),
                "similar_precedents": [
                    {
                        "grievance_id": n["grievance_id"],
                        "similarity": n["similarity"],
                        "subcategory": n["subcategory"],
                        "taluka": n["taluka"],
                        "locality": n["locality"],
                        "resolution_summary": n["resolution_text"],
                        "citizen_feedback": n["citizen_feedback"],
                        "resolution_quality": n.get("resolution_quality", "NEUTRAL"),
                        "days_to_resolve": n.get("days_to_resolve"),
                        "sensitive": n["sensitive"],
                    }
                    for n in ret["neighbors"]
                ],
            }
        else:
            out["recurrence_hint"] = {"possible_recurrence": False}
            out["precedents"] = {"retrieval_quality": "PENDING", "suggested_resolution_note": None, "similar_precedents": []}
    else:
        out["policy_verdict_public"] = "PRIORITY_REVIEW" if g.policy_verdict == "SENSITIVE_HOLD" else "ROUTED"
        rated = db.query(quality_api.CitizenRating).filter(quality_api.CitizenRating.reference_no == ref_no).first()
        out["my_rating"] = {"stars": rated.stars} if rated else None
    out["escalation"] = appeals.citizen_view(db, g)
    if is_staff:
        out["sla"] = sla_timers.summary(g)
    return staff_scope.redact(db, user, out) if is_staff else out


# --- 4. Officer Actions & State Transitions ---
class LowerUrgencyRequest(BaseModel):
    level: str = Field(max_length=2)
    note: str = Field(max_length=1000)


@router.post("/grievances/{ref_no}/urgency/lower")
def lower_urgency(ref_no: str, req: LowerUrgencyRequest, db: Session = Depends(get_db),
                  user: User = Depends(require_roles(roles.JUNIOR))):
    """The only way a level goes down. Officer of the case's department, with a note; audit logged."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(status_code=404, detail="Grievance not found")
    try:
        urgency_levels.lower(db, g, req.level, req.note, actor=user.username)
    except ValueError as err:
        raise HTTPException(422, str(err))
    db.commit()
    return {"reference_no": ref_no, **urgency_levels.assessment(g)}


def _direct_resolve_guard(user: User, note: Optional[str]) -> None:
    """Resolving without verifying a worker's proof: senior or admin only, with a written reason."""
    if user.role not in (roles.SENIOR, roles.ADMIN):
        raise HTTPException(403, "Resolve this case by verifying the worker's proof. Only a senior or admin "
                                 "can resolve without it.")
    if len((note or "").strip()) < 3:
        raise HTTPException(422, "Write the reason for resolving without the worker's proof.")


@router.patch("/grievances/{ref_no}/status")
def update_grievance_status(ref_no: str, req: StatusUpdateRequest, db: Session = Depends(get_db),
                            user: User = Depends(STAFF)):
    """Officer status update. The actor is taken from the login, never from the request body."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user, db):
        raise HTTPException(status_code=404, detail="Grievance not found")
    if req.status not in OFFICER_SETTABLE:
        raise HTTPException(422, f"Status must be one of {sorted(OFFICER_SETTABLE)}")
    if g.status in lifecycle.CLOSED:
        raise HTTPException(409, "This case is closed: the citizen already confirmed the resolution.")
    appeals.guard(db, user, ref_no)

    prev_status = g.status
    actor = f"{user.role}:{user.username}"
    lifecycle.check(prev_status, req.status)
    if req.status == "RESOLVED":
        _direct_resolve_guard(user, req.note)
    waiting_for = []
    if task_service.enabled():
        # Work on tasks that are still open: the first visible task may already be done.
        open_rows = [t for t in task_service.tasks_for_user(db, ref_no, user)
                     if t.status not in task_service.DONE_STATUSES | task_service.CANCELLED_STATUSES]
        if not open_rows:
            open_rows = task_service.tasks_for_user(db, ref_no, user)
        if req.task_id is not None:
            open_rows = [t for t in task_service.tasks_for_user(db, ref_no, user) if t.id == req.task_id]
            if not open_rows:
                raise HTTPException(404, "Task not found")
        if req.status == "RESOLVED" and open_rows:
            two_department.require_unblocked(db, open_rows[0])
        for t in [t for t in open_rows if t.department_id == open_rows[0].department_id]:
            task_service.update_task_fields(db, t, actor=actor, reason=req.note, status=req.status)
        new_status = task_service.sync_complaint_closing(db, g, target_status=req.status)
        if req.status == "RESOLVED" and new_status != "RESOLVED":
            waiting_for = sorted({t.department_id or "unassigned" for t in task_service.get_tasks(db, ref_no)
                                  if t.status not in task_service.DONE_STATUSES | task_service.CANCELLED_STATUSES})
    else:
        new_status = req.status
    lifecycle.transition(db, g, new_status, old=prev_status, actor=actor,
                         note=req.note or f"Status transitioned from {prev_status} to {new_status}")
    notify_status_change(g, new_status, db)
    db.commit()
    flush_outbox(db)
    return {"reference_no": ref_no, "new_status": new_status, "waiting_for": waiting_for}

def _transfer_mark(db: Session, g: Grievance) -> dict:
    return {"transfer_pending": db.query(ApprovalRequest.id).filter(
        ApprovalRequest.grievance_id == g.reference_no, ApprovalRequest.action_type == "reroute_department",
        ApprovalRequest.status == "PENDING_APPROVAL").first() is not None}


@router.patch("/grievances/{ref_no}/assign")
def reassign_grievance(ref_no: str, req: AssignUpdateRequest, db: Session = Depends(get_db),
                       user: User = Depends(ADMIN)):
    """Admin re-routes a grievance to another department / assignee."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g:
        raise HTTPException(404, "Grievance not found")
    if not db.get(Department, req.department_id):
        raise HTTPException(422, "Unknown department")
    old = g.department_id
    g.department_id, g.assigned_to = req.department_id, req.assignee
    actor = f"ADMIN:{user.username}"
    if task_service.enabled():
        trows = task_service.get_tasks(db, ref_no)
        if trows:
            task_service.update_task_fields(
                db, trows[0], actor=actor, reason="admin re-route",
                department_id=req.department_id, assignee=req.assignee,
            )
    if old and old != req.department_id:
        # an admin choosing the department is the clearest "the AI got it wrong" signal there is
        quality_api.record_correction(db, g, "DEPARTMENT", old, req.department_id, actor, "admin re-route", status="CONFIRMED")
    reissue_token_on_reroute(g, db, actor=actor)
    if old != req.department_id:
        rerouting.after_move(db, g, old, req.department_id, actor, keep_assignee=True)
    db.add(StatusHistory(grievance_id=ref_no, from_status=g.status, to_status=g.status, actor=actor,
                         note=f"Re-routed {old} -> {req.department_id} ({req.assignee})"))
    db.add(AuditLog(actor=actor, tool_action="reassign", affected_record=ref_no,
                    summary=f"Re-routed from {old} to {req.department_id}, assignee {req.assignee}"))
    db.commit()
    return {"reference_no": ref_no, "department_id": g.department_id, "assigned_to": g.assigned_to, "incident_token": g.incident_token}


class TaskUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, max_length=50)
    assignee: Optional[str] = Field(default=None, max_length=150)
    note: Optional[str] = Field(default=None, max_length=500)


class TaskAddRequest(BaseModel):
    category_id: str = Field(..., min_length=1, max_length=50)
    reason: Optional[str] = Field(default=None, max_length=200)


class TaskCancelRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=200)


def _multi_category_enabled():
    if not task_service.multi_category_enabled():
        raise HTTPException(404, detail="Multi-category tasks are disabled")


@router.post("/grievances/{ref_no}/tasks", dependencies=[Depends(_multi_category_enabled), Depends(_not_junior)])
def add_case_task(ref_no: str, req: TaskAddRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Officer/Admin adds a category task to an existing complaint (Track T3)."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user, db):
        raise HTTPException(status_code=404, detail="Grievance not found")
    if g.status in lifecycle.CLOSED:
        raise HTTPException(409, "This case is closed: the citizen already confirmed the resolution.")
    cat = db.get(Category, req.category_id)
    if not cat:
        raise HTTPException(422, detail="Unknown category")
    existing = (
        db.query(GrievanceTask)
        .filter(GrievanceTask.reference_no == ref_no, GrievanceTask.category_id == req.category_id)
        .first()
    )
    if existing is not None:
        raise HTTPException(409, detail="Task for this category already exists")

    base_created = g.created_at or datetime.now(timezone.utc).replace(tzinfo=None)
    if base_created.tzinfo is not None:
        base_created = base_created.astimezone(timezone.utc).replace(tzinfo=None)
    t_due = base_created + timedelta(days=int(cat.sla_days or 7))
    actor = f"{user.role}:{user.username}"
    task = task_service.create_or_ensure_task(
        db,
        reference_no=ref_no,
        category_id=cat.category_id,
        department_id=cat.responsible_department_id,
        status="TRIAGED",
        due_date=t_due,
        actor=actor,
        reason=req.reason or "officer added category task",
    )
    any_sens, any_mask, _ = task_service.category_protection_flags(db, ref_no)
    if any_mask:
        g.identity_mask = True
    if any_sens:
        g.status = "SENSITIVE_HOLD"
        g.identity_mask = True
        g.needs_review = True
        g.policy_verdict = "SENSITIVE_HOLD"
    else:
        task_service.sync_complaint_closing(db, g, target_status="TRIAGED")
    task_service.sync_complaint_due_date(db, g)
    db.add(AuditLog(actor=actor, tool_action="add_task", affected_record=ref_no,
                    summary=f"Added task #{task.id} for {cat.category_id} ({cat.responsible_department_id})"))
    db.commit()
    return {"task": task_service.visible_task_dict(task, db), "grievance_status": g.status,
            "due_date": g.due_date.isoformat() if g.due_date else None}


def _task_routing_enabled():
    if not task_service.routing_enabled():
        raise HTTPException(404, detail="Task routing is disabled")


class TaskTransferRequest(BaseModel):
    target_department_id: str = Field(..., min_length=1, max_length=50)
    reason: str = Field(..., min_length=2, max_length=200)
    category_id: Optional[str] = Field(default=None, max_length=50)
    depends_on_task_id: Optional[int] = None


class TaskDependRequest(BaseModel):
    depends_on_task_id: Optional[int] = None
    reason: Optional[str] = Field(default=None, max_length=200)


@router.post("/tasks/{task_id}/share", dependencies=[Depends(_task_routing_enabled), Depends(_not_junior)])
def share_case_task(task_id: int, req: TaskTransferRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Share a task with another department (creates a linked task and keeps yours)."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    actor = f"{user.role}:{user.username}"
    try:
        linked = task_service.share_task(
            db, task, target_department_id=req.target_department_id, actor=actor,
            reason=req.reason, category_id=req.category_id, depends_on_task_id=req.depends_on_task_id,
        )
    except ValueError as e:
        code = 403 if str(e) == "sensitive_excluded" else (409 if str(e) == "duplicate_task" else 422)
        raise HTTPException(code, detail=str(e))
    db.commit()
    return {"task": task_service.visible_task_dict(linked, db), "source_task": task_service.visible_task_dict(task, db)}


@router.post("/tasks/{task_id}/forward", dependencies=[Depends(_task_routing_enabled), Depends(_not_junior)])
def forward_case_task(task_id: int, req: TaskTransferRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Forward a task to another department with a reason; stops A -> B -> A loops."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    actor = f"{user.role}:{user.username}"
    try:
        res = task_service.forward_task(
            db, task, target_department_id=req.target_department_id, actor=actor, reason=req.reason,
        )
    except ValueError as e:
        code = 403 if str(e) == "sensitive_excluded" else (409 if str(e) == "transfer_locked" else 422)
        raise HTTPException(code, detail=str(e))
    db.commit()
    if res.get("loop_detected"):
        return JSONResponse(status_code=409, content={
            "detail": "transfer_loop_stopped",
            "loop_detected": True,
            "responsible": res["responsible"],
            "task": task_service.visible_task_dict(task, db),
        })
    return {"loop_detected": False, "task": task_service.visible_task_dict(task, db)}


@router.post("/tasks/{task_id}/depend", dependencies=[Depends(_task_routing_enabled), Depends(_not_junior)])
def set_case_task_dependency(task_id: int, req: TaskDependRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Set or clear a task's prerequisite task on the same complaint."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    actor = f"{user.role}:{user.username}"
    try:
        task_service.set_task_dependency(
            db, task, depends_on_task_id=req.depends_on_task_id, actor=actor, reason=req.reason,
        )
    except ValueError as e:
        raise HTTPException(422, detail=str(e))
    db.commit()
    return {"task": task_service.visible_task_dict(task, db)}


@router.get("/tasks/{task_id}/history", dependencies=[Depends(_task_routing_enabled)])
def get_task_history(task_id: int, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Full transfer and change history for a task."""
    from app.db.models import GrievanceTaskHistory
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    rows = (
        db.query(GrievanceTaskHistory)
        .filter(GrievanceTaskHistory.task_id == task_id)
        .order_by(GrievanceTaskHistory.id)
        .all()
    )
    return {
        "task_id": task_id,
        "history": [
            {
                "id": h.id,
                "actor": h.actor,
                "field": h.field,
                "from_value": h.from_value,
                "to_value": h.to_value,
                "reason": h.reason,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in rows
        ],
    }


def _policy_apply_enabled():
    if not settings.POLICY_APPLY_ENABLED:
        raise HTTPException(404, detail="Policy apply is disabled")


class TaskDeadlineRequest(BaseModel):
    due_date: datetime
    reason: str = Field(..., min_length=2, max_length=200)


@router.post("/tasks/{task_id}/deadline", dependencies=[Depends(_policy_apply_enabled)])
def override_task_deadline(
    task_id: int,
    req: TaskDeadlineRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(roles.ADMIN)),
):
    """Admin overrides a task's deadline (SENIOR gets this back with group scoping, Track 2) with a reason; old date stays in history."""
    from app.services import policy_apply
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    actor = f"{user.role}:{user.username}"
    policy_apply.override_deadline(db, task, new_due_date=req.due_date, reason=req.reason, actor=actor)
    db.commit()
    return {"task": task_service.visible_task_dict(task, db)}


def _policy_fields_enabled():
    if not settings.POLICY_FIELDS_ENABLED:
        raise HTTPException(404, detail="Policy fields are disabled")


class PolicyAnswersRequest(BaseModel):
    answers_json: str | Dict[str, Any]


@router.get("/grievances/{ref_no}/policy-questions", dependencies=[Depends(_policy_fields_enabled)])
def get_policy_questions(
    ref_no: str,
    mark_asked: bool = Query(True),
    db: Session = Depends(get_db),
    user: User = Depends(current_case_viewer),
):
    """Return missing or newly invalid policy fields.csv questions for an open case (asked once per complaint)."""
    from app.services import policy_fields
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user, db):
        raise HTTPException(status_code=404, detail="Grievance not found")
    qs = policy_fields.pending_questions(db, g, mark_asked=mark_asked)
    if mark_asked:
        db.commit()
    return {"reference_no": ref_no, "questions": qs}


@router.post("/grievances/{ref_no}/policy-answers", dependencies=[Depends(_policy_fields_enabled)])
def post_policy_answers(
    ref_no: str,
    req: PolicyAnswersRequest,
    db: Session = Depends(get_db),
    user: User = Depends(CITIZEN),
):
    """Citizen submits JSON answers for policy fields.csv questions."""
    from app.services import policy_fields
    g = _own_grievance(ref_no, db, user)
    res = policy_fields.submit_answers(db, g, req.answers_json, actor=f"CITIZEN:{user.username}")
    db.commit()
    if not res["ok"] and not res["accepted"]:
        raise HTTPException(422, detail=res)
    return res


@router.post("/tasks/{task_id}/cancel", dependencies=[Depends(_multi_category_enabled), Depends(_not_junior)])
def cancel_case_task(task_id: int, req: TaskCancelRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Officer/Admin cancels a task (never deletes) and recalculates complaint due date and closing."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    g = db.query(Grievance).filter(Grievance.reference_no == task.reference_no).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if g.status in lifecycle.CLOSED:
        raise HTTPException(409, "This case is closed: the citizen already confirmed the resolution.")

    actor = f"{user.role}:{user.username}"
    if not task_service.cancel_task(db, task, actor=actor, reason=req.reason):
        raise HTTPException(409, detail="Task is already cancelled")
    task_service.sync_complaint_due_date(db, g)
    prev_status = g.status
    new_status = task_service.sync_complaint_closing(db, g)
    if new_status != prev_status:
        db.add(StatusHistory(grievance_id=g.reference_no, from_status=prev_status, to_status=new_status, actor=actor,
                             note=f"Task #{task.id} cancelled; complaint {new_status}"))
        notify_status_change(g, new_status, db)
    db.add(AuditLog(actor=actor, tool_action="cancel_task", affected_record=g.reference_no,
                    summary=f"Cancelled task #{task.id} ({req.reason})"))
    db.commit()
    flush_outbox(db)
    return {"task": task_service.visible_task_dict(task, db), "grievance_status": g.status,
            "due_date": g.due_date.isoformat() if g.due_date else None}


@router.get("/grievances/{ref_no}/tasks")
def list_case_tasks(ref_no: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """List tasks for a grievance, scoped strictly to the caller's department (ADMIN sees all)."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user, db):
        raise HTTPException(status_code=404, detail="Grievance not found")
    return {"reference_no": ref_no, "tasks": [task_service.visible_task_dict(t, db) for t in task_service.tasks_for_user(db, ref_no, user)]}


class DepartmentRemove(BaseModel):
    reason: str = Field(..., min_length=3, max_length=200)


class TaskPlan(BaseModel):
    after_task_id: Optional[int] = None      # sent as null to clear the order; left out to keep it
    due_date: Optional[datetime] = None
    reason: str = Field(..., min_length=3, max_length=200)


@router.get("/grievances/{ref_no}/departments")
def case_departments(ref_no: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Own tasks in full, other departments as status only. Holds no complaint text."""
    g = _department_case(db, ref_no, user)
    return {"reference_no": ref_no, "primary": g.department_id,
            "tasks": [task_service.visible_task_dict(t, db) for t in task_service.tasks_for_user(db, ref_no, user)
                      if t.status not in task_service.CANCELLED_STATUSES],
            "other_tasks": two_department.others(db, g, user),
            "waiting_for": two_department.waiting_for(db, ref_no)}


@router.post("/grievances/{ref_no}/departments/{department_id}/remove")
def remove_department(ref_no: str, department_id: str, req: DepartmentRemove, db: Session = Depends(get_db),
                      user: User = Depends(DECIDER)):
    g = _department_case(db, ref_no, user)
    two_department.remove(db, user, g, department_id, req.reason)
    return {"reference_no": ref_no, "removed": department_id, "status": g.status}


@router.post("/tasks/{task_id}/plan", dependencies=[Depends(_task_routing_enabled)])
def plan_task(task_id: int, req: TaskPlan, db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    """Order of work and a task's own deadline, for a senior or admin."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    g = _department_case(db, task.reference_no, user)
    after = req.after_task_id if "after_task_id" in req.model_fields_set else ...
    two_department.plan(db, user, g, task, after, req.due_date, req.reason)
    rerouting.assign_now(db)
    return {"task": task_service.visible_task_dict(task, db)}


@router.get("/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Fetch one task; another department's officer is refused with 403."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    return task_service.visible_task_dict(task, db)


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, req: TaskUpdateRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Update a department's own task; complaint closes only when all required tasks are done."""
    task = db.get(GrievanceTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_service.can_view_task(user, task):
        raise HTTPException(status_code=403, detail="Task belongs to another department")
    if req.status is not None and req.status not in OFFICER_SETTABLE:
        raise HTTPException(422, f"Status must be one of {sorted(OFFICER_SETTABLE)}")
    g = db.query(Grievance).filter(Grievance.reference_no == task.reference_no).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if g.status in lifecycle.CLOSED:
        raise HTTPException(409, "This case is closed: the citizen already confirmed the resolution.")

    appeals.guard(db, user, g.reference_no)
    if req.status == "RESOLVED":
        _direct_resolve_guard(user, req.note)
        two_department.require_unblocked(db, task)
    actor = f"{user.role}:{user.username}"
    updates = {}
    if req.status is not None:
        updates["status"] = req.status
    if req.assignee is not None:
        updates["assignee"] = req.assignee
    if updates:
        task_service.update_task_fields(db, task, actor=actor, reason=req.note, **updates)
    prev_status = g.status
    new_status = task_service.sync_complaint_closing(db, g, target_status=req.status) if task_service.enabled() else g.status
    if new_status != prev_status:
        db.add(StatusHistory(grievance_id=g.reference_no, from_status=prev_status, to_status=new_status, actor=actor,
                             note=req.note or f"Task #{task.id} updated; complaint {new_status}"))
        notify_status_change(g, new_status, db)
    db.add(AuditLog(actor=actor, tool_action="update_task", affected_record=g.reference_no,
                    summary=f"Task #{task.id} updated ({updates})"))
    db.commit()
    flush_outbox(db)
    return {"task": task_service.visible_task_dict(task), "grievance_status": g.status}


# --- 5. Citizen Dispute Loop (PRD R25 / Module 07) ---
def _own_grievance(ref_no: str, db: Session, user: User) -> Grievance:
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no, Grievance.citizen_id == _cid(user)).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")
    return g

@router.post("/grievances/{ref_no}/dispute")
def dispute_resolution(ref_no: str, req: DisputeRequest, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    """Citizen disputes the resolution. Reopens with elevated priority."""
    g = _own_grievance(ref_no, db, user)
    if g.status != "RESOLVED":          # CITIZEN_SATISFIED is closed, for the citizen as for officers
        raise HTTPException(409, "Only a resolved case can be disputed.")
    if not field_work.review_open(db, ref_no):
        raise HTTPException(409, "The 7-day review period for this case has ended.")
    prev_status = g.status
    earlier = db.query(StatusHistory).filter(StatusHistory.grievance_id == ref_no,
                                             StatusHistory.to_status == "DISPUTED_REOPENED",
                                             StatusHistory.from_status != StatusHistory.to_status).count()
    lifecycle.check(g.status, "DISPUTED_REOPENED")
    level = appeals.next_level(db, g)          # senior first, then admin; refuses a third time
    g.status = "DISPUTED_REOPENED"
    # a repeat dispute goes one step further; apply() can only raise
    floor = "L5" if earlier >= 1 else "L4"
    urgency_levels.apply(db, g, input_id=f"dispute:{earlier + 1}", source="dispute", floor=floor,
                         reason="citizen dispute", actor="CITIZEN_DISPUTE")
    if earlier >= 1:
        db.add(AuditLog(actor="SYSTEM", tool_action="repeat_dispute_escalation", affected_record=ref_no,
                        summary=f"Dispute number {earlier + 1} on {ref_no}: urgency at least L5 for senior review."))
    db.add(StatusHistory(grievance_id=ref_no, from_status=prev_status, to_status="DISPUTED_REOPENED",
                         actor="CITIZEN_DISPUTE",
                         note=f"Citizen disputed resolution: '{req.dispute_reason}'. Reopened automatically."))
    appeals.start(db, g, level, req.dispute_reason)
    db.add(AuditLog(actor="CITIZEN", tool_action="dispute_resolution", affected_record=ref_no,
                    summary=f"Citizen disputed resolution for {ref_no}. Case reopened with elevated priority."))
    notify_status_change(g, "DISPUTED_REOPENED", db)
    db.commit()
    flush_outbox(db)
    return {"reference_no": ref_no, "status": "DISPUTED_REOPENED",
            "message": "Your dispute has been registered. The case has been reopened and escalated to senior oversight."}

@router.post("/grievances/{ref_no}/confirm-resolution")
def confirm_resolution(ref_no: str, db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    """Citizen confirms resolution (only valid while the case is RESOLVED)."""
    g = _own_grievance(ref_no, db, user)
    if g.status != "RESOLVED":
        raise HTTPException(409, "Only a case marked RESOLVED can be confirmed.")
    if not field_work.review_open(db, ref_no):
        raise HTTPException(409, "The 7-day review period for this case has ended.")
    lifecycle.transition(db, g, "CITIZEN_SATISFIED", actor="CITIZEN_FEEDBACK",
                         note="Citizen confirmed successful resolution.")
    db.commit()
    return {"reference_no": ref_no, "status": "CITIZEN_SATISFIED"}


# --- 6. Duplicate Detection / Incident Clusters (Module 04) ---
class ReviewedRequest(BaseModel):
    code: str = Field(max_length=20)
    note: str = Field(max_length=1000)


def _department_case(db: Session, ref_no: str, user: User) -> Grievance:
    """Admins, or an officer of the case's own department. 404 so existence is not leaked."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not queue_ranking.sees(user, g):
        raise HTTPException(status_code=404, detail="Grievance not found")
    return g


@router.post("/grievances/{ref_no}/urgency/raise")
def raise_urgency(ref_no: str, req: LowerUrgencyRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    g = _department_case(db, ref_no, user)
    try:
        urgency_levels.raise_level(db, g, req.level, req.note, actor=user.username)
    except ValueError as err:
        raise HTTPException(422, str(err))
    db.commit()
    return {"reference_no": ref_no, **urgency_levels.assessment(g)}


@router.post("/grievances/{ref_no}/review/reviewed")
def mark_flag_reviewed(ref_no: str, req: ReviewedRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    g = _department_case(db, ref_no, user)
    try:
        urgency_levels.mark_reviewed(db, g, req.code, req.note, actor=user.username)
    except ValueError as err:
        raise HTTPException(422, str(err))
    db.commit()
    return {"reference_no": ref_no, **urgency_levels.assessment(g)}


@router.get("/incidents")
def list_incidents(limit_: int = Query(50, alias="limit", ge=1, le=200), db: Session = Depends(get_db),
                   user: User = Depends(STAFF)):
    """Suggested and confirmed duplicate groups (members loaded in one query). An officer sees a group only if
    it holds one of their department's cases, and only those cases inside it."""
    q = db.query(Incident)
    if user.role != roles.ADMIN:
        mine = staff_scope.own_cases(
            db.query(IncidentMember.incident_id).join(Grievance, Grievance.reference_no == IncidentMember.grievance_id), user)
        q = q.filter(Incident.id.in_(mine))
    incidents = q.order_by(Incident.created_at.desc()).limit(limit_).all()
    ids = [i.id for i in incidents]
    by_inc: Dict[int, list] = {}
    if ids:
        for m in db.query(IncidentMember).filter(IncidentMember.incident_id.in_(ids)).all():
            by_inc.setdefault(m.incident_id, []).append(m)
    refs = [m.grievance_id for ms in by_inc.values() for m in ms] + [i.root_grievance_id for i in incidents]
    visible = staff_scope.allowed_refs(db, user, refs) if user.role != roles.ADMIN else set(refs)
    out = []
    for inc in incidents:
        members = [m for m in by_inc.get(inc.id, []) if m.grievance_id in visible]
        root_visible = inc.root_grievance_id in visible
        category_id, taluka, locality = inc.category_id, inc.taluka, inc.locality
        if not root_visible:          # these were copied from another department's case: show our own instead
            own = db.query(Grievance).filter(Grievance.reference_no == members[0].grievance_id).first()
            category_id, taluka, locality = own.category_id, own.taluka, own.locality
        whole = staff_scope.group_is_own(db, user, inc.id)
        out.append(
            {"incident_id": inc.id, "root_grievance_id": inc.root_grievance_id if root_visible else None,
             "category_id": category_id, "taluka": taluka, "locality": locality, "status": inc.status,
             "created_at": inc.created_at.isoformat() if inc.created_at else None,
             "confirmed_count": sum(1 for m in members if m.status == "CONFIRMED"),
             "members": [{"member_id": m.id, "grievance_id": m.grievance_id, "similarity": m.similarity,
                          "status": m.status, "confirmed_by": m.confirmed_by, "can_confirm": whole,
                          "ai_found": bool(m.raise_on_confirm), "ai_says_different": bool(m.ai_says_different),
                          "location_verdict": m.location_verdict, "match_reason": m.match_reason if whole else None} for m in members]})
    return out


def _own_member(member_id: int, db: Session, user: User) -> IncidentMember:
    """The member, if its case is the user's. Missing and foreign look the same (404)."""
    m = db.get(IncidentMember, member_id)
    if m is None or (user.role != roles.ADMIN and not staff_scope.allowed_refs(db, user, [m.grievance_id])):
        raise HTTPException(status_code=404, detail="Incident member not found")
    return m


@router.post("/incidents/members/{member_id}/confirm")
def confirm_duplicate_member(member_id: int, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    m = _own_member(member_id, db, user)
    # Confirming links the whole group, creates one work order and notifies every member.
    if not staff_scope.group_is_own(db, user, m.incident_id):
        raise HTTPException(403, "This group includes cases outside your department. An admin has to confirm it.")
    if not clustering_engine.confirm_member(member_id, user.username, db):
        raise HTTPException(status_code=404, detail="Incident member not found")
    return {"member_id": member_id, "status": "CONFIRMED"}

@router.post("/incidents/members/{member_id}/reject")
def reject_duplicate_member(member_id: int, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    m = _own_member(member_id, db, user)
    _junior_cannot_undo(user, m)
    if not clustering_engine.reject_member(member_id, user.username, db):
        raise HTTPException(status_code=404, detail="Incident member not found")
    return {"member_id": member_id, "status": "REJECTED"}


def _junior_cannot_undo(user: User, m: IncidentMember) -> None:
    if user.role == roles.JUNIOR and m.status == "CONFIRMED":
        raise HTTPException(403, "Only a senior officer or admin can undo a merge.")


class MergeUndo(BaseModel):
    reason: str = Field(min_length=3, max_length=200)
    member_id: Optional[int] = None          # empty = undo the whole group


@router.get("/merges")
def get_merges(db: Session = Depends(get_db), user: User = Depends(require_roles(roles.SENIOR, roles.ADMIN))):
    return merge_undo.list_merges(db, user)


@router.post("/incidents/{incident_id}/undo")
def undo_merge(incident_id: int, req: MergeUndo, db: Session = Depends(get_db),
               user: User = Depends(require_roles(roles.SENIOR, roles.ADMIN))):
    incident = db.get(Incident, incident_id)
    if incident is None or not staff_scope.group_is_own(db, user, incident_id):
        raise HTTPException(404, "Merge not found")
    reason = req.reason.strip()
    if len(reason) < 3:
        raise HTTPException(422, "A reason is required.")
    members = merge_undo.merged_children(db, incident)
    if req.member_id is not None:
        members = [m for m in members if m.id == req.member_id]
    if not members:
        raise HTTPException(409, "Nothing to undo. Refresh the list.")
    result = merge_undo.undo(db, incident, members, user.username, reason)
    db.commit()
    flush_outbox(db)
    return result


class DuplicateSuggestionDecision(BaseModel):
    other_ref: str = Field(max_length=50)
    approve: bool


@router.get("/grievances/{ref_no}/duplicate-suggestions")
def get_duplicate_suggestions(ref_no: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Top 3 duplicate suggestions for an officer (ordered by pattern classifier when E5_DUP_ORDER_ENABLED)."""
    g = _department_case(db, ref_no, user)
    from app.services.clustering import is_sensitive_case
    if is_sensitive_case(g, db):
        return {"reference_no": ref_no, "ordered_by": "current", "suggestions": []}
    found, ordered_by = clustering_engine.top_suggestions(g, db, limit=3)
    refs = [c.reference_no for c, _ in found]
    allowed = staff_scope.allowed_refs(db, user, refs) if user.role != roles.ADMIN else set(refs)
    suggestions = []
    for c, sim in found:
        if c.reference_no not in allowed:
            continue
        suggestions.append({
            "reference_no": c.reference_no,
            "similarity": sim,
            "category_id": c.category_id,
            "department_id": c.department_id,
            "taluka": c.taluka,
            "locality": c.locality,
            "priority": c.priority,
            "incident_token": c.incident_token,
            "raw_text": (c.raw_text or "")[:240],
        })
    return {"reference_no": ref_no, "ordered_by": ordered_by, "suggestions": suggestions[:3]}


@router.post("/grievances/{ref_no}/duplicate-suggestions/decide")
def decide_duplicate_suggestion(
    ref_no: str,
    req: DuplicateSuggestionDecision,
    db: Session = Depends(get_db),
    user: User = Depends(STAFF),
):
    """Officer approves or rejects one of the top duplicate suggestions."""
    g = _department_case(db, ref_no, user)
    other = _department_case(db, req.other_ref, user)
    # Either case may already be in a group that reaches outside this officer's departments.
    groups = [i for i in (clustering_engine.incident_of(x.reference_no, db) for x in (g, other)) if i]
    if not all(staff_scope.group_is_own(db, user, i.id) for i in groups):
        raise HTTPException(403, "This group includes cases outside your department. A senior or admin has to decide.")
    if not req.approve:
        for i in groups:
            for m in db.query(IncidentMember).filter(IncidentMember.incident_id == i.id,
                                                     IncidentMember.grievance_id.in_([g.reference_no, other.reference_no]),
                                                     IncidentMember.grievance_id != i.root_grievance_id):
                _junior_cannot_undo(user, m)
    res = clustering_engine.decide_suggestion(g, other, req.approve, user.username, db)
    if not res.get("ok"):
        raise HTTPException(status_code=409, detail=res.get("reason", "Cannot decide duplicate suggestion"))
    return res


# --- 7. Predictive SLA Intelligence & Alerts (Module 05) ---
@router.get("/sla/alerts")
def get_sla_alerts(status: str = "ACTIVE", limit_: int = Query(100, alias="limit", ge=1, le=300),
                   db: Session = Depends(get_db), user: User = Depends(STAFF)):
    q = db.query(SLAAlert).filter(SLAAlert.status == status)
    if user.role != roles.ADMIN:
        q = staff_scope.own_cases(q.join(Grievance, Grievance.reference_no == SLAAlert.grievance_id), user)
    alerts = q.order_by(SLAAlert.breach_probability.desc()).limit(limit_).all()
    return staff_scope.redact(db, user, [
        {"id": a.id, "grievance_id": a.grievance_id, "breach_probability": a.breach_probability,
         "reason": a.reason, "due_date": a.due_date.isoformat() if a.due_date else None,
         "created_at": a.created_at.isoformat() if a.created_at else None, "status": a.status}
        for a in alerts
    ])

@router.post("/sla/scan")
def trigger_sla_scan(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Evaluates open grievances (capped batch) and raises pre-emptive alerts."""
    open_cases = db.query(Grievance).filter(
        Grievance.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED"])
    ).limit(500).all()
    raised = []
    for g in open_cases:
        alert = sla_predictor.evaluate_case_sla(g, db)
        if alert:
            raised.append({"grievance_id": g.reference_no, "prob": alert.breach_probability})
    return {"scanned_count": len(open_cases), "alerts_raised": raised}

@router.get("/analytics/bottlenecks")
def get_bottlenecks(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return sla_predictor.get_department_bottlenecks(db)


def _recurring_hotspots_enabled():
    if not settings.RECURRING_HOTSPOTS_ENABLED:
        raise HTTPException(404, detail="Recurring hotspots analytics is disabled")


@router.get("/analytics/recurring-hotspots", dependencies=[Depends(_recurring_hotspots_enabled)])
def get_recurring_hotspots(
    window_days: int = Query(365, ge=30, le=730),
    min_gap_days: int = Query(21, ge=7, le=180),
    db: Session = Depends(get_db),
    user: User = Depends(STAFF),
):
    """Recurring hotspots separated from single-incident duplicates (Track T12 / Ext 6)."""
    data = geo_analytics.recurring_hotspots(db, user, window_days=window_days, min_gap_days=min_gap_days)
    return staff_scope.redact(db, user, data)


# --- 8. Audit Logs ---
@router.get("/audit-logs")
def get_audit_logs(limit_: int = Query(50, alias="limit", ge=1, le=300), db: Session = Depends(get_db),
                   user: User = Depends(ADMIN)):
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit_).all()
    return [
        {"id": l.id, "timestamp": l.timestamp.isoformat(), "actor": l.actor, "agent_name": l.agent_name, "model_name": l.model_name,
         "tool_action": l.tool_action, "affected_record": l.affected_record, "policy_rule": l.policy_rule,
         "confidence": l.confidence, "summary": l.summary}
        for l in logs
    ]


# --- 9. Admin: users & system stats ---
@router.get("/admin/users")
def admin_list_users(db: Session = Depends(get_db), user: User = Depends(ADMIN),
                     role: Optional[str] = None, limit_: int = Query(100, alias="limit", ge=1, le=500)):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    return [_user_dict(u) for u in q.order_by(User.id).limit(limit_).all()]

@router.post("/admin/users")
def admin_create_user(req: UserCreateRequest, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    if not USERNAME_RE.match(req.username):
        raise HTTPException(422, "Username must be 3-40 chars: letters, digits, _ . -")
    accounts.check_new_account(db, req.role, req.department_id, req.reports_to)
    if db.query(User).filter(func.lower(User.username) == req.username.lower()).first():
        raise HTTPException(409, "Username already taken")
    _refuse_demo_password(req.password)
    u = User(username=req.username, full_name=req.full_name, role=req.role, department_id=req.department_id or None,
             reports_to=req.reports_to, password_hash=hash_password(req.password))
    db.add(u)
    db.add(AuditLog(actor=f"{roles.ADMIN}:{user.username}", tool_action="create_user", affected_record=req.username,
                    summary=f"Created {req.role} account '{req.username}' "
                            f"(dept={u.department_id}, reports_to={u.reports_to})"))
    db.commit(); db.refresh(u)
    return _user_dict(u)

@router.patch("/admin/users/{user_id}")
def admin_update_user(user_id: int, req: UserUpdateRequest, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == user.id and (req.is_active is False or (req.role and req.role != roles.ADMIN)):
        raise HTTPException(409, "You cannot disable or demote your own admin account")
    if req.password:
        _refuse_demo_password(req.password)
    changes = accounts.apply_update(db, u, admin_name=user.username, role=req.role, department_id=req.department_id,
                                    reports_to=req.reports_to, is_active=req.is_active)
    if req.password:
        u.password_hash = hash_password(req.password)
        changes.append("password reset")
    if req.password or req.is_active is False:
        u.token_version = int(u.token_version or 0) + 1          # old sessions must not stay open
    db.add(AuditLog(actor=f"{roles.ADMIN}:{user.username}", tool_action="update_user", affected_record=u.username,
                    summary=f"Updated account '{u.username}' (role={u.role}, active={u.is_active}, "
                            f"dept={u.department_id}): {'; '.join(changes) or 'no change'}"))
    db.commit()
    return _user_dict(u)

@router.get("/admin/stats")
def admin_stats(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Headline numbers for the admin dashboard (grouped queries, no row loading)."""
    by_status = dict(db.query(Grievance.status, func.count()).group_by(Grievance.status).all())
    by_verdict = dict(db.query(Grievance.policy_verdict, func.count()).group_by(Grievance.policy_verdict).all())
    users_by_role = dict(db.query(User.role, func.count()).group_by(User.role).all())
    return {
        "total_grievances": sum(by_status.values()),
        "by_status": by_status,
        "by_verdict": {str(k): v for k, v in by_verdict.items()},
        "users_by_role": users_by_role,
        "active_sla_alerts": db.query(func.count(SLAAlert.id)).filter(SLAAlert.status == "ACTIVE").scalar(),
        "pending_duplicate_suggestions": db.query(func.count(IncidentMember.id)).filter(IncidentMember.status == "SUGGESTED").scalar(),
        "pending_approvals": db.query(func.count(ApprovalRequest.id)).filter(ApprovalRequest.status == "PENDING_APPROVAL").scalar(),
    }


# --- 8b. Autonomous Workflow, Scheduler & Approval Queue (Feature E) ---
@router.post("/autonomy/run-now")
def trigger_autonomy_cycle(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Admin trigger for demos: runs the periodic SLA/escalation/outbox cycle immediately."""
    return run_periodic_cycle(db)


@router.get("/autonomy/approvals")
def list_approvals(
    status: str = "PENDING_APPROVAL",
    limit_: int = Query(50, alias="limit", ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(STAFF),
):
    q = db.query(ApprovalRequest)
    if status != "ALL":
        q = q.filter(ApprovalRequest.status == status)
    if user.role != roles.ADMIN:
        q = staff_scope.own_cases(q.join(Grievance, Grievance.reference_no == ApprovalRequest.grievance_id), user)
    rows = []
    for r in q.order_by(ApprovalRequest.created_at.desc()):
        if staff_scope.can_decide(db, user, r):
            rows.append(r)
            if len(rows) == limit_:
                break
    return staff_scope.redact(db, user, [
        {
            "id": r.id,
            "grievance_id": r.grievance_id,
            "action_type": r.action_type,
            "payload": json.loads(r.payload_json or "{}"),
            "reason": r.reason,
            "status": r.status,
            "requested_by": r.requested_by,
            "reviewed_by": r.reviewed_by,
            "decision_note": r.decision_note,
            "mine": r.requested_by == f"{user.role}:{user.username}"[:80],
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "sla": _sla_of(db, r.grievance_id) if r.action_type == "extend_sla" else None,
        }
        for r in rows
    ])


def _sla_of(db: Session, ref: str):
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    return sla_timers.summary(g) if g else None


def _own_approval(approval_id: int, db: Session, user: User) -> None:
    """Check before anything is written. Missing and foreign look the same (404)."""
    req = db.get(ApprovalRequest, approval_id)
    if req is None or not staff_scope.can_decide(db, user, req):
        raise HTTPException(404, "Pending approval request not found")


class ApprovalDecision(BaseModel):
    note: Optional[str] = Field(default=None, max_length=400)
    value: Optional[str] = Field(default=None, max_length=50)     # approve with a changed value


class ApprovalCreate(BaseModel):
    reference_no: str = Field(max_length=50)
    action_type: str = Field(max_length=60)
    value: str = Field(max_length=50)          # department id, or days (negative to shorten)
    reason: str = Field(min_length=5, max_length=400)


def _decide(approval_id: int, approve: bool, body: Optional[ApprovalDecision], db: Session, user: User):
    _own_approval(approval_id, db, user)
    body = body or ApprovalDecision()
    req = approvals.decide(db, user, approval_id, approve, body.note, body.value)
    if not req:
        raise HTTPException(404, "Pending approval request not found")
    if req.status != "OUTDATED":
        quality_api.mark_correction_outcome(db, approval_id, approve)
        db.commit()
        flush_outbox(db)
    out = {"id": req.id, "status": req.status}
    if req.status == "APPROVED" and req.action_type == "reroute_department":
        due = db.query(Grievance.due_date).filter(Grievance.reference_no == req.grievance_id).scalar()
        if due:          # the deadline did not restart: the senior may want to extend it
            out["hours_left"] = int((due.replace(tzinfo=None) - datetime.now(timezone.utc).replace(tzinfo=None))
                                    .total_seconds() // 3600)
    return out


@router.post("/autonomy/approvals/{approval_id}/approve")
def approve_autonomy_action(approval_id: int, body: Optional[ApprovalDecision] = None,
                            db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return _decide(approval_id, True, body, db, user)


@router.post("/autonomy/approvals/{approval_id}/reject")
def reject_autonomy_action(approval_id: int, body: Optional[ApprovalDecision] = None,
                           db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return _decide(approval_id, False, body, db, user)


@router.post("/autonomy/approvals/{approval_id}/withdraw")
def withdraw_approval(approval_id: int, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    req = approvals.withdraw(db, user, approval_id)
    return {"id": req.id, "status": req.status}


@router.post("/approval-requests")
def create_approval_request(body: ApprovalCreate, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """A junior's request waits for the senior; a senior's or admin's is applied at once."""
    g = _department_case(db, body.reference_no.strip(), user)
    return approvals.create(db, user, g, body.action_type, body.value, body.reason)


class WrongDepartment(BaseModel):
    department_id: str = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=5, max_length=400)


class SendBack(BaseModel):
    reason: str = Field(min_length=5, max_length=200)


@router.get("/grievances/{ref_no}/department-suggestion")
def suggest_department(ref_no: str, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """A hint only. The officer always chooses."""
    g = _department_case(db, ref_no, user)
    ret = retrieval_engine.search(g.normalized_text or g.raw_text, db, top_k=5, taluka_filter=g.taluka)
    found = next((n["department_id"] for n in ret["neighbors"]
                  if n["department_id"] and n["department_id"] != g.department_id), None)
    return {"department_id": found}


@router.post("/grievances/{ref_no}/flag-wrong-dept")
def flag_wrong_department(ref_no: str, req: WrongDepartment, db: Session = Depends(get_db),
                          user: User = Depends(STAFF)):
    """A junior's choice waits for the senior; an admin's is applied at once."""
    g = _department_case(db, ref_no, user)
    res = approvals.create(db, user, g, "reroute_department", req.department_id, req.reason)
    return {"reference_no": ref_no, "proposed_department_id": req.department_id, **res}


@router.get("/transfers")
def get_transfers(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return rerouting.list_transfers(db, user)


@router.post("/transfers/{approval_id}/send-back")
def send_back_transfer(approval_id: int, req: SendBack, db: Session = Depends(get_db),
                       user: User = Depends(DECIDER)):
    return rerouting.send_back(db, user, approval_id, req.reason.strip())


class TakeOver(BaseModel):
    department_id: str = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=5, max_length=200)


@router.post("/grievances/{ref_no}/take-over")
def take_over_case(ref_no: str, req: TakeOver, db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    g = _department_case(db, ref_no, user)
    if not db.get(Department, req.department_id):
        raise HTTPException(422, "Unknown department.")
    return rerouting.take_over(db, user, g, req.department_id, req.reason.strip())


class AttentionClear(BaseModel):
    department_id: str = Field(min_length=1, max_length=50)
    owner_user_id: int
    note: str = Field(min_length=5, max_length=300)


@router.get("/attention")
def get_attention(db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return attention.listing(db, user)


@router.post("/attention/{flag_id}/clear")
def clear_attention(flag_id: int, req: AttentionClear, db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return attention.clear(db, user, flag_id, req.department_id, req.owner_user_id, req.note.strip())


class FlagClear(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


@router.get("/worker-flags")
def get_worker_flags(db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return sla_timers.flags(db, user)


@router.post("/worker-flags/{flag_id}/clear")
def clear_worker_flag(flag_id: int, req: FlagClear, db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return sla_timers.clear_flag(db, user, flag_id, req.reason.strip())


class EscalationReject(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


@router.get("/escalations")
def get_escalations(db: Session = Depends(get_db), user: User = Depends(DECIDER)):
    return appeals.listing(db, user)


@router.post("/escalations/{review_id}/reject")
def reject_escalation(review_id: int, req: EscalationReject, db: Session = Depends(get_db),
                      user: User = Depends(DECIDER)):
    return appeals.reject(db, user, review_id, req.reason.strip())


@router.post("/grievances/{ref_no}/escalation-photo")
async def escalation_photo(ref_no: str, file: UploadFile = File(...), db: Session = Depends(get_db),
                           user: User = Depends(CITIZEN)):
    """One optional photo with an open escalation."""
    g = _own_grievance(ref_no, db, user)
    review = appeals.open_review(db, ref_no)
    if review is None or review.photo_id is not None:
        raise HTTPException(409, "A photo cannot be added now.")
    data = await file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo too large (max 3 MB)")
    ct = _img_type(data)
    if not ct:
        raise HTTPException(415, "Only JPEG, PNG or WebP photos are allowed")
    analysis = analyze_image(data)
    if analysis.get("hard"):
        raise HTTPException(422, analysis["reasons"][0])
    a = Attachment(grievance_id=g.reference_no, kind="ESCALATION", content_type=ct, data=_clean_photo(data, ct),
                   phash=analysis.get("phash"), analysis_json=_stored_analysis(analysis))
    db.add(a)
    db.flush()
    review.photo_id = a.id
    db.commit()
    return {"id": a.id}


# --- 9. Evidence photos (citizen extras) ---
from app.db.models import Attachment
MAX_PHOTO_BYTES = 3 * 1024 * 1024
MAX_PHOTOS = 3

def _img_type(b: bytes) -> Optional[str]:
    if b[:3] == b"\xff\xd8\xff": return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n": return "image/png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP": return "image/webp"
    return None

@router.post("/grievances/{ref_no}/photo")
async def upload_photo(ref_no: str, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(CITIZEN)):
    g = _own_grievance(ref_no, db, user)
    data = await file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo too large (max 3 MB)")
    ct = _img_type(data)
    if not ct:
        raise HTTPException(415, "Only JPEG, PNG or WebP photos are allowed")
    if db.query(func.count(Attachment.id)).filter(Attachment.grievance_id == ref_no,
                                                  Attachment.kind == "CITIZEN").scalar() >= MAX_PHOTOS:     # not the officer's
        raise HTTPException(409, "Maximum 3 photos per complaint")

    analysis = analyze_image(data)
    if analysis.get("hard"):
        raise HTTPException(422, analysis["reasons"][0])

    a = Attachment(
        grievance_id=ref_no,
        content_type=ct,
        data=_clean_photo(data, ct),
        phash=analysis.get("phash"),
        analysis_json=_stored_analysis(analysis),
    )
    db.add(a)
    photo_evidence.note_citizen_photo(db, a, data)
    location.check_photo(g, analysis.get("gps"))
    if analysis.get("gps") and not g.identity_mask:
        # Refine the live geohash column only. The token is immutable and is never rebuilt here.
        g.geohash = compute_area_geohash(g.taluka, g.locality, analysis["gps"]["lat"], analysis["gps"]["lon"])
    ensure_grievance_token(g, db)
    db.commit()
    db.refresh(a)

    matched_inc = clustering_engine.check_and_cluster(g, db) if analysis.get("phash") else None
    return {
        "id": a.id,
        "analysis": analysis,
        "matched_incident_id": matched_inc.id if matched_inc else None,
        "incident_token": g.incident_token,
    }

@router.get("/grievances/{ref_no}/photos")
def list_photos(ref_no: str, db: Session = Depends(get_db), user: User = Depends(current_case_viewer)):
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(404, "Grievance not found")
    rows = db.query(Attachment).filter(Attachment.grievance_id == ref_no).order_by(Attachment.id).all()
    return {"items": [{"id": a.id, "kind": a.kind or "CITIZEN"} for a in rows
                      if two_department.may_see_photo(db, user, a)]}

@router.get("/photos/{photo_id}")
def get_photo(photo_id: int, db: Session = Depends(get_db), user: User = Depends(current_case_viewer)):
    a = db.get(Attachment, photo_id)
    g = db.query(Grievance).filter(Grievance.reference_no == a.grievance_id).first() if a else None
    if not a or not g or not _can_view(g, user) or not two_department.may_see_photo(db, user, a):
        raise HTTPException(404, "Photo not found")
    return Response(content=a.data, media_type=a.content_type,
                    headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


# --- 10. Public Transparency, Hotspots, CSV Export, SLA Extension & Before/After Photos ---
@router.get("/public/stats")
def public_transparency_stats(db: Session = Depends(get_db)):
    """Public, zero-PII district transparency stats for the citizen portal."""
    total = db.query(func.count(Grievance.id)).scalar() or 0
    resolved = db.query(func.count(Grievance.id)).filter(
        Grievance.status.in_(["RESOLVED", "CITIZEN_SATISFIED", "CLOSED"])
    ).scalar() or 0
    hist_total = db.query(func.count(HistoryGrievance.grievance_id)).scalar() or 0
    hist_res = db.query(func.count(HistoryGrievance.grievance_id)).filter(
        HistoryGrievance.status.in_(["Resolved", "Closed", "RESOLVED", "CLOSED"])
    ).scalar() or 0
    tot_all = total + hist_total
    res_all = resolved + hist_res
    rate = round((res_all / tot_all) * 100, 1) if tot_all else 0.0

    dept_rows = (
        db.query(Department.department_id, Department.department_name, func.count(Grievance.id))
        .outerjoin(Grievance, Grievance.department_id == Department.department_id)
        .group_by(Department.department_id, Department.department_name)
        .order_by(func.count(Grievance.id).desc())
        .limit(6)
        .all()
    )
    return {
        "live_total": total,
        "live_resolved": resolved,
        "historical_total": hist_total,
        "overall_resolution_rate_pct": rate,
        "satisfaction": quality_api.public_satisfaction(db),
        "top_departments": [
            {"department_id": d_id, "department_name": d_name, "live_cases": cnt}
            for d_id, d_name, cnt in dept_rows
        ],
    }


@router.get("/analytics/hotspots")
def get_taluka_locality_hotspots(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Taluka & locality hotspot analytics (sector-scoped for officers)."""
    q = _scope(db.query(Grievance), user)
    rows = q.all()
    buckets: Dict[tuple, Dict[str, Any]] = {}
    for g in rows:
        taluka = " ".join((g.taluka or "Nanded").split())
        locality = " ".join((g.locality or "General Area").split())
        dept = g.department_id or "D020"
        key = (taluka.casefold(), locality.casefold(), dept)     # "Vazirabad" and "vazirabad" are one place
        b = buckets.setdefault(key, {
            "taluka": geo.canonical_taluka(taluka) or taluka, "locality": locality, "department_id": dept,
            "total_reports": 0, "open_count": 0, "recurring_count": 0, "critical_count": 0,
        })
        b["total_reports"] += 1
        if g.status not in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED"):
            b["open_count"] += 1
        if g.citizen_flagged_recurring or g.recurrence_verified:
            b["recurring_count"] += 1
        if urgency_levels.rank(g.priority) >= urgency_levels.rank("L4"):
            b["critical_count"] += 1
    ranked = sorted(buckets.values(), key=lambda x: (x["total_reports"], x["recurring_count"], x["open_count"]), reverse=True)
    return ranked[:50]


from app.services.csv_safe import cell as _csv_cell      # one guard for every CSV (formula injection)


def _csv_response(header: List[str], rows, filename: str) -> Response:
    """UTF-8 with BOM so Excel shows Marathi/Hindi correctly; every cell passes the injection guard."""
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([_csv_cell(c) for c in r])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}", "Cache-Control": "private, no-store"},
    )


def _audit_export(db: Session, user: User, action: str, rows: int) -> None:
    db.add(AuditLog(actor=f"{user.role}:{user.username}", tool_action=action, affected_record="export",
                    summary=f"{rows} rows exported."))
    db.commit()


@router.get("/export/grievances.csv")
def export_grievances_csv(
    status: Optional[str] = Query(None, max_length=30),
    taluka: Optional[str] = Query(None, max_length=60),
    days: Optional[int] = Query(None, ge=1, le=3650),
    q: Optional[str] = Query(None, max_length=100),
    overdue: bool = False,
    department_id: Optional[str] = Query(None, max_length=30),
    verdict: Optional[str] = Query(None, max_length=40),
    db: Session = Depends(get_db), user: User = Depends(STAFF),
):
    """Sector-scoped CSV export for collector/officer review (all matching rows, newest first).
    Sensitive cases: no citizen id, and coordinates stay at the ~1 km precision they were stored with."""
    viewer = SimpleNamespace(id=user.id, role=user.role, department_id=user.department_id)
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days) if days else None

    def matching(session, *what):
        query = _scope(session.query(*what), viewer)
        if status:
            query = query.filter(Grievance.status == status.upper())
        if department_id:            # the same rules as the list's filters in list_grievances()
            query = query.filter(or_(Grievance.department_id == department_id,
                                     Grievance.secondary_department_id == department_id))
        if verdict:
            query = query.filter(Grievance.policy_verdict == verdict)
        if taluka:
            query = query.filter(func.lower(Grievance.taluka) == taluka.strip().lower())
        if since:
            query = query.filter(Grievance.created_at >= since)
        if overdue:
            query = query.filter(Grievance.due_date < datetime.now(timezone.utc).replace(tzinfo=None),
                                 Grievance.status.notin_(("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")))
        return query

    newest = (Grievance.created_at.desc(), Grievance.id.desc())
    found = None
    if q and q.strip():
        found = {h.id: h for h in _queue_search(db, matching(db, Grievance).order_by(*newest), viewer, q).hits}
        ids = list(found)
    else:
        ids = [i for (i,) in matching(db, Grievance.id).order_by(*newest)]
    _audit_export(db, user, "export_grievances_csv", len(ids))

    def load(session, chunk):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = {}
        for g in matching(session, Grievance).filter(Grievance.id.in_(chunk)):
            due = g.due_date.replace(tzinfo=None) if g.due_date is not None and g.due_date.tzinfo else g.due_date
            overdue = bool(due is not None and due < now and g.status not in ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED"))
            rows[g.id] = [
                g.reference_no, g.incident_token or "", g.department_id or "", g.secondary_department_id or "",
                g.category_id or "", g.priority or "", g.status or "", g.taluka or "", g.locality or "",
                g.geohash or "",
                "" if g.latitude is None else round(g.latitude, 5), "" if g.longitude is None else round(g.longitude, 5),
                g.location_source or "", g.location_flag or "", g.language or "",
                bool(g.identity_mask), bool(g.recurrence_verified), overdue,
                g.created_at.isoformat() if g.created_at else "",
                g.due_date.isoformat() if g.due_date else "",
            ]
            if found is not None:
                rows[g.id] += [found[g.id].match, found[g.id].reason]
        return rows

    return csv_export.stream(
        ["reference_no", "incident_token", "department_id", "secondary_department_id",
         "category_id", "priority", "status", "taluka", "locality", "geohash",
         "latitude", "longitude", "location_source", "location_flag", "language",
         "sensitive", "recurrence_verified", "overdue", "created_at", "due_date"]
        + (["match", "match_reason"] if found is not None else []),
        ids, load, "grievances_export.csv")


@router.get("/export/equity.csv")
def export_equity_csv(days: int = Query(90, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Taluka equity table (Map & Equity tab) as CSV."""
    e = geo_analytics.equity_by_taluka(db, days=days)
    _audit_export(db, user, "export_equity_csv", len(e["talukas"]))
    rows = [[t["taluka"], t["total"], t["open"], t["overdue_open"], t["resolved"], t["reopened"],
             "" if t["avg_resolution_hours"] is None else t["avg_resolution_hours"], t["overdue_share"],
             "SLOW" if t["slow"] else ""] for t in e["talukas"]]
    return _csv_response(["taluka", "total", "open", "overdue_open", "resolved", "reopened",
                          "avg_resolution_hours", "overdue_share", "flag"], rows, f"taluka_equity_{days}d.csv")


@router.get("/export/hotspots.csv")
def export_hotspots_csv(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Map hotspots as CSV, one row per department hotspot (same rule as the staff map). lat/lon is a complaint
    position inside the hotspot. Sensitive and unscreened cases are neither counted nor listed."""
    found = map_clusters.clusters(db, user, days)["hotspots"]
    _audit_export(db, user, "export_hotspots_csv", len(found))
    rows = [[h["department_id"], h["department_name"], h["top_category"], h["circles"][0]["lat"],
             h["circles"][0]["lon"], h["count"], h["open"], " ".join(h["refs"])] for h in found]
    return _csv_response(["department_id", "department_name", "top_category", "lat", "lon", "cases", "open",
                          "reference_nos"], rows, f"hotspots_{days}d.csv")


class SlaExtensionRequest(BaseModel):
    extra_days: int = Field(..., ge=1, le=14)
    reason: str = Field(..., min_length=5, max_length=400)


@router.post("/grievances/{ref_no}/request-sla-extension")
def request_sla_extension(ref_no: str, req: SlaExtensionRequest, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """Officer requests an approval-gated SLA deadline extension."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(404, "Grievance not found")
    res = approvals.create(db, user, g, "extend_sla", req.extra_days,
                           f"Officer {user.username} requested +{req.extra_days}d SLA extension: {req.reason}"[:400],
                           apply_now=False)
    return {"reference_no": ref_no, **res}


@router.post("/grievances/{ref_no}/resolution-photo")
async def upload_resolution_photo(ref_no: str, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(STAFF),
                                  lat: Optional[float] = Form(None), lon: Optional[float] = Form(None),
                                  accuracy: Optional[float] = Form(None), location_denied: bool = Form(False)):
    """Before-and-after photo verification on resolution: checks quality & ensures it differs from citizen's 'before' photo."""
    g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
    if not g or not _can_view(g, user):
        raise HTTPException(404, "Grievance not found")
    data = await file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo too large (max 3 MB)")
    ct = _img_type(data)
    if not ct:
        raise HTTPException(415, "Only JPEG, PNG or WebP photos are allowed")
    analysis = analyze_image(data)
    if analysis.get("hard"):
        raise HTTPException(422, analysis["reasons"][0])

    new_ph = analysis.get("phash")
    if new_ph:
        before_hashes = [
            a.phash for a in db.query(Attachment).filter(
                Attachment.grievance_id == ref_no, Attachment.kind == "CITIZEN", Attachment.phash.isnot(None)
            ).all()
        ]
        if any(hamming_distance(new_ph, bh) <= 4 for bh in before_hashes):
            raise HTTPException(422, "Resolution photo appears identical to the citizen's original 'before' photo. Please upload an after-fix photo.")

    a = Attachment(
        grievance_id=ref_no, kind="RESOLUTION", content_type=ct, data=_clean_photo(data, ct),
        phash=new_ph, analysis_json=_stored_analysis(analysis),
    )
    if task_service.enabled():
        own = task_service.task_for_user(db, ref_no, user)
        a.task_id = own.id if own and user.role != roles.ADMIN else None
    db.add(a)
    db.add(AuditLog(
        actor=f"{user.role}:{user.username}", tool_action="upload_resolution_photo",
        affected_record=ref_no, policy_rule="RULE_BEFORE_AFTER_PHOTO_VERIFICATION",
        summary=f"Uploaded verified resolution ('after') photo for {ref_no} (phash={new_ph}).",
    ))
    db.commit()
    db.refresh(a)
    out = {"id": a.id, "kind": "RESOLUTION", "analysis": analysis}
    if photo_evidence.enabled():
        await run_in_threadpool(photo_evidence.evaluate, db, g, a.id, data, analysis,
                                {"lat": lat, "lon": lon, "accuracy": accuracy}, location_denied,
                                f"{user.role}:{user.username}")
        out["evidence"] = photo_evidence.view(db, user, ref_no)
    return staff_scope.redact(db, user, out)


# --- Diagnostics (admin): why is voice / AI not working? Never returns keys or provider text. ---
@router.get("/admin/diagnostics")
def admin_diagnostics(user: User = Depends(ADMIN)):
    from app.core.observability import tracer
    from app.services.tts import tts_config_warning
    email_otp = {"backend": settings.EMAIL_BACKEND, "smtp_configured": bool(settings.SMTP_HOST and (settings.EMAIL_FROM or settings.SMTP_USER)),
                 "staff_2fa_mode": settings.STAFF_EMAIL_2FA}
    return {
        "sarvam": {
            "key_configured": bool(sarvam_client.is_configured),
            "chat_model": sarvam_client.chat_model,
            "stt_model": sarvam_client.stt_model,
            "tts_model": settings.SARVAM_TTS_MODEL,
            "tts_speaker": settings.SARVAM_TTS_SPEAKER,
            "tts_config_warning": tts_config_warning(),
        },
        "langfuse": {"enabled": bool(getattr(tracer, "client", None)), "host": getattr(tracer, "host", None)},
        "email_otp": email_otp,
        "last_failures": last_failures(),
        "database": {"dialect": settings.DATABASE_URL.split(":", 1)[0].split("+", 1)[0]},
        "note": "last_failures is kept in memory per worker process; it resets on restart.",
    }
