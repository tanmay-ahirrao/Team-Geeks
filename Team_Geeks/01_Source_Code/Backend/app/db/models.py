from datetime import datetime, timedelta, timezone
from sqlalchemy import (event, 
    event,
    Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, LargeBinary, UniqueConstraint, Index
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy import inspect as sa_inspect, select as sa_select
from app.core import roles
from app.core.crypto import EncryptedText

Base = declarative_base()


def _utcnow_naive() -> datetime:
    """Naive UTC timestamp for TIMESTAMP WITHOUT TIME ZONE columns across SQLite and PostgreSQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(80), unique=True, index=True, nullable=False)
    full_name = Column(String(150), nullable=False, default="")
    password_hash = Column(String(300), nullable=False)
    role = Column(String(20), nullable=False, default=roles.CITIZEN)  # see app/core/roles.py
    department_id = Column(String(50), ForeignKey("departments.department_id"), nullable=True)
    # A JUNIOR's SENIOR. Empty for every other role.
    reports_to = Column(Integer, ForeignKey("users.id", name="fk_users_reports_to"), nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_utcnow_naive)
    # v27.4: raised by "log out everywhere", a password change or an admin password reset. A session token carries the
    # number it was issued under, and stops working as soon as the account's number is higher.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")


class RevokedSession(Base):
    """One session ended by "log out" on that device. Rows are only needed until the token would have expired anyway."""
    __tablename__ = "revoked_sessions"

    jti = Column(String(40), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, default=_utcnow_naive)


class Category(Base):
    __tablename__ = "categories"

    category_id = Column(String(50), primary_key=True)  # C001 to C030
    category = Column(String(100), nullable=False)
    subcategory = Column(String(150), nullable=False)
    responsible_department_id = Column(String(50), ForeignKey("departments.department_id"), nullable=False)
    responsible_department = Column(String(150), nullable=True)
    default_assignee = Column(String(150), nullable=False)
    sla_days = Column(Integer, nullable=False, default=7)
    sensitive = Column(Boolean, nullable=False, default=False)
    identity_hiding = Column(Boolean, nullable=False, default=False)
    default_priority = Column(String(20), nullable=False, default="L3")
    auto_resolution_allowed = Column(Boolean, nullable=False, default=False)
    policy_note = Column(Text, nullable=True)

    department = relationship("Department", back_populates="categories")


class Department(Base):
    __tablename__ = "departments"

    department_id = Column(String(50), primary_key=True)  # D001 to D020
    department_name = Column(String(150), nullable=False)
    service_scope = Column(Text, nullable=False)
    jurisdiction_type = Column(String(50), nullable=False)
    jurisdiction_mapping = Column(Text, nullable=False)
    contact_email_demo = Column(String(100), nullable=False)
    contact_channel = Column(String(50), nullable=False)
    mock_webhook_id = Column(String(100), nullable=False)
    is_real_contact = Column(Boolean, nullable=False, default=False)
    notes = Column(Text, nullable=True)

    categories = relationship("Category", back_populates="department")


class HistoryGrievance(Base):
    __tablename__ = "mock_grievance_history"

    grievance_id = Column(String(50), primary_key=True)
    complaint_text = Column(Text, nullable=False)
    category_id = Column(String(50), ForeignKey("categories.category_id"), nullable=False)
    category = Column(String(100), nullable=False)
    subcategory = Column(String(150), nullable=False)
    department_id = Column(String(50), ForeignKey("departments.department_id"), nullable=False)
    broad_location_taluka = Column(String(100), nullable=False)
    broad_location_locality = Column(String(100), nullable=False)
    submission_date = Column(String(50), nullable=False)
    resolution_date = Column(String(50), nullable=True)
    status = Column(String(50), nullable=False)
    resolution_text = Column(Text, nullable=True)
    citizen_feedback = Column(Text, nullable=True)
    priority = Column(String(20), nullable=False)
    sla_days = Column(Integer, nullable=False)
    sensitive = Column(Boolean, nullable=False)
    identity_hiding = Column(Boolean, nullable=False)
    resolution_actor = Column(String(50), nullable=True)
    ai_auto_closed = Column(Boolean, nullable=False, default=False)
    data_origin = Column(String(50), nullable=True, default="SYNTHETIC_DEMO")


class Grievance(Base):
    __tablename__ = "grievances"
    __table_args__ = (
        UniqueConstraint("citizen_id", "idempotency_key", name="uq_grievance_citizen_idem"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), unique=True, index=True, nullable=False)
    citizen_id = Column(String(50), index=True, nullable=False)
    raw_text = Column(EncryptedText, nullable=False)          # encrypted at rest
    normalized_text = Column(EncryptedText, nullable=True)    # encrypted at rest  # English-normalized text for multilingual RAG
    language = Column(String(20), nullable=False, default="English")
    
    # Classification fields
    category_id = Column(String(50), ForeignKey("categories.category_id"), nullable=True)
    department_id = Column(String(50), ForeignKey("departments.department_id"), index=True, nullable=True)
    secondary_department_id = Column(String(50), index=True, nullable=True)
    taluka = Column(String(100), nullable=True)
    locality = Column(String(100), nullable=True)
    urgency_level = Column(String(20), default="L3")
    priority = Column(String(20), default="L3")
    # Urgency scoring (written only by app/services/urgency.py)
    factor_scores = Column(Text, nullable=True)
    urgency_evidence = Column(Text, nullable=True)
    urgency_confidence = Column(Float, nullable=True)
    needs_review = Column(Boolean, nullable=False, default=False)
    review_reason = Column(String(80), nullable=True)
    urgency_override = Column(String(4), nullable=True)
    urgency_override_inputs = Column(Text, nullable=True)
    status = Column(String(50), default="RECEIVED", index=True)  # RECEIVED, TRIAGED, IN_PROGRESS, RESOLVED, DISPUTED, SENSITIVE_HOLD
    geohash = Column(String(24), nullable=True, index=True)
    incident_token = Column(String(120), nullable=True, index=True)
    citizen_flagged_recurring = Column(Boolean, nullable=False, default=False)
    recurrence_verified = Column(Boolean, nullable=False, default=False)
    recurrence_note = Column(Text, nullable=True)
    
    # Policy and Agent outputs
    confidence = Column(Float, default=0.0)
    policy_verdict = Column(String(50), nullable=True)  # AUTO_HANDLE, HUMAN_REVIEW, SENSITIVE_HOLD
    policy_rule = Column(String(100), nullable=True)
    identity_mask = Column(Boolean, default=False)
    sentiment = Column(String(50), default="NEUTRAL")
    summary = Column(Text, nullable=True)
    ai_auto_closed = Column(Boolean, default=False)
    assigned_to = Column(String(150), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=_utcnow_naive, index=True)
    updated_at = Column(DateTime, default=_utcnow_naive, onupdate=_utcnow_naive)
    due_date = Column(DateTime, nullable=True)
    owner_user_id = Column(Integer, nullable=True)      # a senior who took the case over
    reroute_count = Column(Integer, nullable=False, default=0, server_default="0")

    # Citizen-shared position (browser GPS) or photo EXIF. Sensitive / identity-hidden cases keep
    # only a ~1 km coarse position (location_source ends with _COARSE).
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    location_accuracy_m = Column(Float, nullable=True)
    location_source = Column(String(20), nullable=True)   # GPS | PHOTO_EXIF | GPS_COARSE | PHOTO_EXIF_COARSE

    # Client-generated request id: a retried/double-tapped submit returns the same complaint (per citizen).
    idempotency_key = Column(String(64), nullable=True, index=True)
    idempotency_hash = Column(String(64), nullable=True)
    location_flag = Column(String(60), nullable=True)     # e.g. PHOTO_PIN_MISMATCH_1240M (photo EXIF vs shared pin)
    location_needs_review = Column(Boolean, nullable=False, default=False)  # separate from urgency's needs_review
    location_confirmed_by = Column(String(20), nullable=True)   # CITIZEN once the pin is confirmed on the map
    landmark = Column(String(160), nullable=True)
    location_captured_at = Column(DateTime, nullable=True)
    capture_seconds = Column(Float, nullable=True)              # opening the location screen to confirming
    # Track 2. latitude/longitude above always hold the position in use; after an officer's on-site correction
    # the citizen's own position is kept here, written once and never changed.
    original_latitude = Column(Float, nullable=True)
    original_longitude = Column(Float, nullable=True)
    original_accuracy_m = Column(Float, nullable=True)
    original_source = Column(String(20), nullable=True)
    answers_json = Column(Text, nullable=True)          # T7: citizen JSON answers to policy fields.csv
    asked_fields_json = Column(Text, nullable=True)     # T7: {field_id: constraint} asked once per complaint
    owner_level = Column(String(20), nullable=False, default="OFFICER", server_default="OFFICER")  # T8: OFFICER | SUPERVISOR | SENIOR_OFFICER
    escalation_due_at = Column(DateTime, nullable=True)  # T8: timer for supervisor/senior escalation
    human_intervention_required = Column(Boolean, nullable=False, default=False, server_default="0")
    processed_escalation_triggers_json = Column(Text, nullable=True)  # T8: JSON list of processed trigger keys
    location_reviewed_by = Column(String(100), nullable=True)   # an officer confirmed or corrected the position
    location_reviewed_at = Column(DateTime, nullable=True)
    # Place fields come only from supplied data files (app/services/places.py); blank otherwise.
    ward_or_village = Column(String(100), nullable=True)
    nearby_landmark = Column(String(160), nullable=True)
    nearby_landmark_m = Column(Float, nullable=True)
    asset_number = Column(String(40), nullable=True)            # as the citizen typed it: unverified
    asset_verified = Column(Boolean, nullable=False, default=False)

    # Relationships
    status_history = relationship("StatusHistory", back_populates="grievance")
    work_orders = relationship("WorkOrder", back_populates="grievance")
    notifications = relationship("Notification", back_populates="grievance")


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    root_grievance_id = Column(String(50), nullable=False)
    category_id = Column(String(50), nullable=False)
    taluka = Column(String(100), nullable=False)
    locality = Column(String(100), nullable=False)
    geohash = Column(String(24), nullable=True)
    incident_token = Column(String(120), nullable=True)
    report_count = Column(Integer, nullable=False, default=1)
    status = Column(String(50), default="SUGGESTED")  # SUGGESTED, CONFIRMED, REJECTED
    created_at = Column(DateTime, default=_utcnow_naive)

    members = relationship("IncidentMember", back_populates="incident")


class IncidentMember(Base):
    __tablename__ = "incident_members"
    __table_args__ = (
        UniqueConstraint("incident_id", "grievance_id", name="uq_incident_member_pair"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False)
    grievance_id = Column(String(50), nullable=False)
    similarity = Column(Float, nullable=False)
    status = Column(String(50), default="SUGGESTED")  # SUGGESTED, CONFIRMED, REJECTED
    confirmed_by = Column(String(100), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    raise_on_confirm = Column(Boolean, nullable=False, default=False, server_default="0")  # found by the Reviewer
    ai_says_different = Column(Boolean, nullable=False, default=False, server_default="0")
    location_verdict = Column(String(12), nullable=True)        # LIKELY | UNCERTAIN | UNKNOWN: how the positions compare
    match_reason = Column(String(200), nullable=True)
    task_id = Column(Integer, ForeignKey("grievance_tasks.id", ondelete="SET NULL"), nullable=True, index=True)

    incident = relationship("Incident", back_populates="members")


class LocationHistory(Base):
    """Every position recorded for a case. Rows are added, never replaced."""
    __tablename__ = "location_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)        # DEVICE_FIX (raw phone reading) | CONFIRMED_PIN
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    accuracy_m = Column(Float, nullable=True)
    source = Column(String(20), nullable=False)
    actor = Column(String(100), nullable=False)
    note = Column(Text, nullable=True)
    captured_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class GrievanceTask(Base):
    """One piece of work on a complaint (tracks T1-T4). Holds no complaint text."""
    __tablename__ = "grievance_tasks"
    __table_args__ = (
        UniqueConstraint("reference_no", "category_id", "department_id", name="uq_grievance_task_ref_cat_dept"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), ForeignKey("grievances.reference_no", ondelete="CASCADE"), nullable=False)
    category_id = Column(String(50), nullable=False, default="")   # "" = not classified yet (NULLs would not be unique)
    department_id = Column(String(50), nullable=True, index=True)
    assignee = Column(String(150), nullable=True)
    status = Column(String(50), nullable=False, default="RECEIVED")
    due_date = Column(DateTime, nullable=True)
    depends_on_task_id = Column(Integer, ForeignKey("grievance_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    shared_from_task_id = Column(Integer, ForeignKey("grievance_tasks.id", ondelete="SET NULL"), nullable=True)
    transfer_locked = Column(Boolean, nullable=False, default=False, server_default="0")
    deadline_overridden = Column(Boolean, nullable=False, default=False, server_default="0")
    deadline_override_flagged = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    updated_at = Column(DateTime, nullable=False, default=_utcnow_naive, onupdate=_utcnow_naive)


class GrievanceTaskHistory(Base):
    __tablename__ = "grievance_task_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("grievance_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    reference_no = Column(String(50), nullable=False, index=True)
    actor = Column(String(100), nullable=False)          # who
    field = Column(String(30), nullable=False)           # what
    from_value = Column(String(150), nullable=True)
    to_value = Column(String(150), nullable=True)
    reason = Column(String(200), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)   # when


class StatusHistory(Base):
    __tablename__ = "status_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False)
    from_status = Column(String(50), nullable=True)
    to_status = Column(String(50), nullable=False)
    actor = Column(String(100), nullable=False)  # AI_SYSTEM or OFFICER name
    note = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=_utcnow_naive)

    grievance = relationship("Grievance", back_populates="status_history")


class WorkOrder(Base):
    __tablename__ = "work_orders"
    __table_args__ = (
        UniqueConstraint("grievance_id", "department_id", name="uq_work_order_grievance_dept"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False)
    department_id = Column(String(50), nullable=False)
    assignee = Column(String(150), nullable=False)
    mock_webhook_id = Column(String(100), nullable=False)
    payload = Column(Text, nullable=False)
    status = Column(String(50), default="DISPATCHED")
    created_at = Column(DateTime, default=_utcnow_naive)

    grievance = relationship("Grievance", back_populates="work_orders")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False)
    channel = Column(String(50), nullable=False)  # EMAIL_SIMULATED, WHATSAPP_SIMULATED, EMAIL_SMTP
    recipient = Column(String(100), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(50), default="PENDING")  # PENDING, SENT, DELIVERED, FAILED
    idempotency_key = Column(String(120), unique=True, nullable=True, index=True)
    attempts = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    next_retry_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)
    read_at = Column(DateTime, nullable=True)     # in-app inbox (PRD v6 Track 13)

    grievance = relationship("Grievance", back_populates="notifications")


class ApprovalRequest(Base):
    """Human-approval queue for risky autonomous actions (re-routing, priority downgrade, sensitive)."""
    __tablename__ = "approval_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False, index=True)
    action_type = Column(String(60), nullable=False)
    payload_json = Column(Text, nullable=False, default="{}")
    reason = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="PENDING_APPROVAL", index=True)
    requested_by = Column(String(80), nullable=False, default="AI_AUTONOMY_PLANNER")
    reviewed_by = Column(String(80), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    approver_id = Column(Integer, nullable=True)
    decision_note = Column(String(400), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class SLAAlert(Base):
    __tablename__ = "sla_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), nullable=False)
    breach_probability = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    due_date = Column(DateTime, nullable=False)
    status = Column(String(50), default="ACTIVE")
    acknowledged_by = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=_utcnow_naive)
    actor = Column(String(100), nullable=False)  # AI_SYSTEM or OFFICER username
    agent_name = Column(String(100), nullable=True)
    model_name = Column(String(100), nullable=True)
    tool_action = Column(String(100), nullable=False)
    affected_record = Column(String(100), nullable=False)
    confidence = Column(Float, nullable=True)
    policy_rule = Column(String(100), nullable=True)
    summary = Column(Text, nullable=False)
    trace_id = Column(String(100), nullable=True)


# Every AI action is recorded under one reserved actor; the specific component goes in agent_name (PRD Track 6).
# Done at insert time so no writer can forget it. A new AI actor name must be added here (a test checks the code).
# Rows written by older versions are left as they are.
AI_ACTOR = "AI_SYSTEM"
AI_ACTOR_NAMES = frozenset((
    "AI_AGENT", "AI_ACTION_AGENT", "AI_WORKER", "AI_DUPLICATE_ENGINE", "AI_LEARNING", "AI_DISPATCHER",
    "AI_RECURRENCE_EVALUATOR", "AI_ROUTING", "AI_SAFETY_MODEL", "AI_INTAKE_AGENT", "AI_AUTONOMY_AGENT",
    "AI_AUTONOMY_PLANNER", "AI_SCHEDULER", "AI_SLA_MONITOR"))


@event.listens_for(AuditLog, "before_insert")
def _record_ai_as_ai_system(_mapper, _connection, row):
    name = row.actor or ""
    if name in AI_ACTOR_NAMES or name.startswith("AI_AGENT:"):
        row.agent_name = row.agent_name or name
        row.actor = AI_ACTOR


class Attachment(Base):
    """Citizen-uploaded evidence photo (max 3 per grievance, JPEG/PNG/WebP, validated by magic bytes)."""
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False, index=True)
    kind = Column(String(20), nullable=False, default="CITIZEN")  # CITIZEN | RESOLUTION
    task_id = Column(Integer, nullable=True)      # whose proof photo this is (PRD v6 Track 8)
    content_type = Column(String(40), nullable=False)
    data = Column(LargeBinary, nullable=False)
    phash = Column(String(32), nullable=True, index=True)
    analysis_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class OfficerCorrection(Base):
    """An officer says the AI got the department or category wrong. Feeds the override-rate dashboard and the
    retraining export. It never changes the grievance by itself and never stores text of sensitive cases."""
    __tablename__ = "officer_corrections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), index=True, nullable=False)
    kind = Column(String(20), nullable=False)                      # DEPARTMENT | CATEGORY
    original_value = Column(String(50), nullable=True)
    corrected_value = Column(String(50), nullable=False)
    officer = Column(String(100), nullable=False)
    reason = Column(String(200), nullable=True)
    status = Column(String(20), nullable=False, default="PROPOSED")  # PROPOSED | CONFIRMED | REJECTED
    approval_id = Column(Integer, nullable=True, index=True)
    text_snapshot = Column(Text, nullable=True)                    # only for non-sensitive, non-masked cases
    created_at = Column(DateTime, default=_utcnow_naive)
    resolved_at = Column(DateTime, nullable=True)


class CitizenRating(Base):
    __tablename__ = "citizen_ratings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), unique=True, index=True, nullable=False)
    citizen_id = Column(String(50), index=True, nullable=False)
    stars = Column(Integer, nullable=False)
    comment = Column(String(300), nullable=True)
    department_id = Column(String(50), nullable=True, index=True)
    category_id = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class SensitiveAccessLog(Base):
    """Who opened which confidential case, and why. Append-only."""
    __tablename__ = "sensitive_access_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), index=True, nullable=False)
    staff_username = Column(String(100), nullable=False)
    role = Column(String(20), nullable=False)
    action = Column(String(40), nullable=False)
    reason = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class Consent(Base):
    __tablename__ = "consents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    citizen_id = Column(String(50), index=True, nullable=False)
    reference_no = Column(String(50), index=True, nullable=True)
    purpose = Column(String(60), nullable=False)
    notice_version = Column(String(20), nullable=False)
    language = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class UserEmail(Base):
    """One email address per account. `verified_via` says how it became trusted: OTP (the owner proved they can read it),
    ADMIN (an administrator entered it) or CONFIG (ADMIN_EMAIL bootstrap)."""
    __tablename__ = "user_emails"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    email = Column(String(254), nullable=False, index=True)
    verified_at = Column(DateTime, nullable=True)
    verified_via = Column(String(10), nullable=True)           # OTP | ADMIN | CONFIG
    created_at = Column(DateTime, default=_utcnow_naive)


class EmailOtp(Base):
    """A one-time code challenge. Only a keyed hash of the code is stored, never the code."""
    __tablename__ = "email_otps"

    id = Column(Integer, primary_key=True, autoincrement=True)
    purpose = Column(String(20), nullable=False, index=True)    # VERIFY_EMAIL | STAFF_LOGIN
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    email = Column(String(254), nullable=False, index=True)
    code_hash = Column(String(64), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=_utcnow_naive, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)


class Announcement(Base):
    """Area notice (e.g. planned water cut). Shown to citizens in their language; can be limited to a taluka/locality/category."""
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title_mr = Column(String(200), default="")
    title_hi = Column(String(200), default="")
    title_en = Column(String(200), default="")
    body_mr = Column(Text, default="")
    body_hi = Column(Text, default="")
    body_en = Column(Text, default="")
    taluka = Column(String(100), nullable=True)
    locality = Column(String(150), nullable=True)
    category_id = Column(String(50), nullable=True)
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    active = Column(Boolean, default=True)
    created_by = Column(String(80), default="")
    created_at = Column(DateTime, default=_utcnow_naive)


class QueueAlert(Base):
    """Track D officer alert: at most one per case per kind."""
    __tablename__ = "queue_alerts"
    __table_args__ = (UniqueConstraint("reference_no", "kind"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), nullable=False, index=True)
    kind = Column(String(10), nullable=False)          # L6 | DEADLINE
    created_at = Column(DateTime, default=_utcnow_naive)


class Job(Base):
    """Postgres-first background job queue claimed by workers with FOR UPDATE SKIP LOCKED."""
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_claim", "status", "priority", "run_after", "created_at"),
        UniqueConstraint("complaint_id", "type", name="uq_jobs_complaint_type"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False, index=True)
    type = Column(String(40), nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending | processing | done | review | failed
    priority = Column(Integer, nullable=False, default=50)
    attempts = Column(Integer, nullable=False, default=0)
    run_after = Column(DateTime, nullable=False, default=_utcnow_naive)
    locked_at = Column(DateTime, nullable=True)
    locked_by = Column(String(80), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    updated_at = Column(DateTime, nullable=False, default=_utcnow_naive,
                        onupdate=_utcnow_naive)


class Decision(Base):
    """Structured triage/policy decision ledger per grievance."""
    __tablename__ = "decisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False, index=True)
    category_id = Column(String(50), nullable=True)
    department_id = Column(String(50), nullable=True)
    verdict = Column(String(40), nullable=False)
    confidence = Column(Float, nullable=False, default=0.0)
    rule_id = Column(String(100), nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)


class LearnedExample(Base):
    """Officer-approved, PII-scrubbed examples indexed once without model retraining."""
    __tablename__ = "learned_examples"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=True, index=True)
    category_id = Column(String(50), nullable=False, index=True)
    clean_text = Column(Text, nullable=False)
    approved_by = Column(String(100), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    indexed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)


class WebhookDelivery(Base):
    """Outbox for the department webhook: one row per work order, written in the same transaction as the order."""
    __tablename__ = "webhook_deliveries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(120), nullable=False, unique=True)      # also sent as Idempotency-Key
    work_order_id = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default="pending")   # pending | sending | delivered | failed | skipped
    attempts = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    last_error = Column(String(200), nullable=True)
    delivered_at = Column(DateTime, nullable=True)


@event.listens_for(WorkOrder, "after_insert")
def _queue_webhook(mapper, connection, wo) -> None:
    connection.execute(WebhookDelivery.__table__.insert().values(
        key=f"wo-{wo.id}-{wo.grievance_id}", work_order_id=wo.id))


class FieldTask(Base):
    """One field job per complaint task: who does it and how far it has got."""
    __tablename__ = "field_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("grievance_tasks.id", ondelete="CASCADE"), nullable=True, unique=True)
    worker_id = Column(Integer, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="ASSIGNED")  # ASSIGNED STARTED DONE VERIFIED SENT_BACK CLOSED RETURNED UNASSIGNED
    due_at = Column(DateTime, nullable=False)
    note = Column(String(500), nullable=True)             # worker's report, or the officer's reason for sending back
    assignment_mode = Column(String(10), nullable=False, default="AUTO", server_default="AUTO")  # AUTO or MANUAL
    assigned_by = Column(String(100), nullable=True)
    assigned_at = Column(DateTime, nullable=True, default=_utcnow_naive)
    updated_at = Column(DateTime, nullable=False, default=_utcnow_naive, onupdate=_utcnow_naive)


class CitizenOriginal(Base):
    """The citizen's own chat messages. grievances.raw_text is the summary they confirmed."""
    __tablename__ = "citizen_originals"

    reference_no = Column(String(50), primary_key=True)
    text = Column(EncryptedText, nullable=False)              # encrypted at rest, like raw_text


class PolicyVersion(Base):
    """One imported policy snapshot (Track T5). Exactly one row is active once a policy has been imported."""
    __tablename__ = "policy_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    label = Column(String(30), nullable=False, unique=True)     # folder name: V1, V2, ...
    content_hash = Column(String(64), nullable=False)
    snapshot = Column(Text, nullable=False)                     # JSON of the four files; policy only, no case data
    is_active = Column(Boolean, nullable=False, default=False)
    activated_by = Column(String(100), nullable=False)
    activated_at = Column(DateTime, nullable=False, default=_utcnow_naive)


class PhotoEvidence(Base):
    """T11: facts read from a photo before its metadata is stripped, and the result of checking an "after" photo.
    Never holds coordinates."""
    __tablename__ = "photo_evidence"

    attachment_id = Column(Integer, ForeignKey("attachments.id"), primary_key=True)
    grievance_id = Column(String(50), ForeignKey("grievances.reference_no"), nullable=False, index=True)
    original_sha256 = Column(String(64), nullable=True, index=True)
    captured_at = Column(DateTime, nullable=True)
    distance_m = Column(Integer, nullable=True)
    location_source = Column(String(10), nullable=True)      # DEVICE | PHOTO
    verdict = Column(String(12), nullable=True)              # null for citizen photos
    result_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow_naive)


class AttentionFlag(Base):
    """PRD v6 Track 12. One row per complaint and type."""
    __tablename__ = "attention_flags"
    __table_args__ = (UniqueConstraint("reference_no", "flag_type", name="uq_attention_ref_type"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), nullable=False, index=True)
    flag_type = Column(String(20), nullable=False)          # SENSITIVE | UNCLASSIFIED | BOUNCING
    departments = Column(String(400), nullable=False, default="", server_default="")
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    renotified_at = Column(DateTime, nullable=True)
    released_to = Column(Integer, nullable=True)            # junior allowed to see a sensitive complaint
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(80), nullable=True)
    note = Column(String(400), nullable=True)


class SlaEvent(Base):
    """PRD v6 Track 10. A timer stage that has fired for one deadline."""
    __tablename__ = "sla_events"
    __table_args__ = (UniqueConstraint("reference_no", "stage", "due_at", name="uq_sla_event"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), nullable=False, index=True)
    stage = Column(String(20), nullable=False)
    due_at = Column(DateTime, nullable=False)
    fired_at = Column(DateTime, nullable=False, default=_utcnow_naive)


class WorkerFlag(Base):
    __tablename__ = "worker_flags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    worker_id = Column(Integer, nullable=False, index=True)
    reference_no = Column(String(50), nullable=False, index=True)
    reason = Column(String(200), nullable=False)
    due_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    cleared_by = Column(String(80), nullable=True)
    cleared_at = Column(DateTime, nullable=True)
    clear_reason = Column(String(400), nullable=True)


# PRD v6 T10.2: no deadline may pass 14 days from filing, whoever writes it. Only changed values are capped.
MAX_SLA_DAYS = 14


def _cap(target, created):
    due = target.due_date
    if due is None or created is None or not sa_inspect(target).attrs.due_date.history.has_changes():
        return
    limit = created.replace(tzinfo=None) + timedelta(days=MAX_SLA_DAYS)
    naive = due.astimezone(timezone.utc).replace(tzinfo=None) if due.tzinfo else due
    if naive > limit:
        target.due_date = limit


@event.listens_for(Grievance, "before_insert")
@event.listens_for(Grievance, "before_update")
def _cap_grievance(mapper, connection, target):
    if target.created_at is None:
        target.created_at = _utcnow_naive()
    _cap(target, target.created_at)


@event.listens_for(GrievanceTask, "before_insert")
@event.listens_for(GrievanceTask, "before_update")
def _cap_task(mapper, connection, target):
    _cap(target, connection.execute(
        sa_select(Grievance.created_at).where(Grievance.reference_no == target.reference_no)).scalar())


@event.listens_for(Category, "before_insert")
@event.listens_for(Category, "before_update")
def _cap_category(mapper, connection, target):
    if target.sla_days and target.sla_days > MAX_SLA_DAYS:
        target.sla_days = MAX_SLA_DAYS


class EscalationReview(Base):
    """PRD v6 Track 11. One per complaint and level."""
    __tablename__ = "escalation_reviews"
    __table_args__ = (UniqueConstraint("reference_no", "level", name="uq_escalation_level"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    reference_no = Column(String(50), nullable=False, index=True)
    level = Column(String(10), nullable=False)              # SENIOR | ADMIN
    reason = Column(EncryptedText, nullable=False)          # the citizen's own words
    photo_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    due_at = Column(DateTime, nullable=False)
    closed_at = Column(DateTime, nullable=True)
    outcome = Column(String(20), nullable=True)             # RESOLVED | REJECTED | MISSED
    closed_by = Column(String(80), nullable=True)
    note = Column(String(500), nullable=True)               # rejection reason, shown to the citizen
