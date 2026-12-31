"""Needs attention (PRD v6 Track 12): sensitive, unclassified and bouncing complaints.

One row per (complaint, type). A cleared row is reopened only by a new move or transfer request.
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError

from app.core import roles
from app.db.models import AttentionFlag, AuditLog, Category, Department, Grievance, Notification, User
from app.services import staff_scope

SENSITIVE, UNCLASSIFIED, BOUNCING = "SENSITIVE", "UNCLASSIFIED", "BOUNCING"
BOUNCE_MOVES = 2
LOW_CONFIDENCE = 0.45          # below this the classifier itself falls back to the Coordination Cell
PENDING_HOURS = 1              # a new complaint may still be waiting for classification
REMIND_HOURS = 24
_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _admins(db):
    return db.query(User).filter(User.role == roles.ADMIN, User.is_active.is_(True)).all()


def _seniors(db, departments):
    juniors = db.query(User).filter(User.role == roles.JUNIOR, User.department_id.in_(list(departments))).all()
    ids = {j.reports_to for j in juniors if j.reports_to}
    return db.query(User).filter(User.id.in_(ids), User.role == roles.SENIOR, User.is_active.is_(True)).all()


def _tell(db, user, ref, key, message):
    key = f"{key}:{user.id}"[:120]
    if not db.query(Notification.id).filter(Notification.idempotency_key == key).first():
        db.add(Notification(grievance_id=ref, channel="IN_APP", recipient=user.username[:100],
                            message=message, status="DELIVERED", idempotency_key=key))


def get(db, ref, flag_type):
    return db.query(AttentionFlag).filter(AttentionFlag.reference_no == ref,
                                          AttentionFlag.flag_type == flag_type).first()


def is_open(db, ref, flag_type):
    row = get(db, ref, flag_type)
    return row is not None and row.resolved_at is None


def raise_flag(db, g, flag_type, departments=(), reopen=False):
    """Create (or, after a new event, reopen) the flag and tell the right people. The caller commits."""
    db.flush()
    involved = {d for d in departments if d} | {g.department_id or staff_scope.UNROUTED_OWNER}
    if flag_type == UNCLASSIFIED:
        involved = {staff_scope.UNROUTED_OWNER}
    row = get(db, g.reference_no, flag_type)
    if row is not None:
        involved |= set((row.departments or "").split(",")) - {""}
        row.departments = ",".join(sorted(involved))[:400]
        if row.resolved_at is None or not reopen:
            return row
        row.created_at, row.renotified_at = _now(), None
        row.resolved_at = row.resolved_by = row.note = None
    else:
        row = AttentionFlag(reference_no=g.reference_no, flag_type=flag_type, created_at=_now(),
                            departments=",".join(sorted(involved))[:400])
        try:
            with db.begin_nested():
                db.add(row)
        except IntegrityError:          # another process raised it first
            return get(db, g.reference_no, flag_type)
    key = f"attn:{row.id}:{int(row.created_at.timestamp())}"
    for user in _seniors(db, involved) + _admins(db):
        _tell(db, user, g.reference_no, key, f"Case {g.reference_no} needs attention ({flag_type.lower()}).")
    db.add(AuditLog(actor="SYSTEM", tool_action="attention_flag", affected_record=g.reference_no,
                    summary=f"Flagged {flag_type}."))
    return row


def after_move(db, g, old, new):
    """A move ends any release to a junior, and may make the complaint sensitive for a new group or bouncing."""
    row = get(db, g.reference_no, SENSITIVE)
    if row is not None:
        row.released_to = None
        raise_flag(db, g, SENSITIVE, (new,), reopen=True)
    if (g.reroute_count or 0) >= BOUNCE_MOVES:
        raise_flag(db, g, BOUNCING, (old, new), reopen=True)


def sync(db, limit=200):
    """Raise missing flags and remind admins about old ones. Safe to run repeatedly."""
    open_case = func.coalesce(Grievance.status, "").notin_(_DONE)

    def missing(flag_type):
        return ~db.query(AttentionFlag.id).filter(AttentionFlag.reference_no == Grievance.reference_no,
                                                  AttentionFlag.flag_type == flag_type).exists()

    def find(flag_type, condition):
        return db.query(Grievance).filter(open_case, condition, missing(flag_type)).limit(limit).all()

    for g in find(SENSITIVE, staff_scope.sensitive_clause()):
        raise_flag(db, g, SENSITIVE)
    cleared = db.query(AttentionFlag.id).filter(AttentionFlag.reference_no == Grievance.reference_no,
                                                AttentionFlag.resolved_at.isnot(None)).exists()
    unclear = or_(
        and_(Grievance.department_id.is_(None),
             or_(Grievance.category_id.isnot(None),
                 Grievance.created_at <= _now() - timedelta(hours=PENDING_HOURS))),
        and_(Grievance.category_id.isnot(None), Grievance.confidence > 0, Grievance.confidence < LOW_CONFIDENCE))
    for g in find(UNCLASSIFIED, and_(unclear, ~cleared)):
        raise_flag(db, g, UNCLASSIFIED)
    for g in find(BOUNCING, Grievance.reroute_count >= BOUNCE_MOVES):
        raise_flag(db, g, BOUNCING)

    late = (db.query(AttentionFlag).join(Grievance, Grievance.reference_no == AttentionFlag.reference_no)
            .filter(open_case, AttentionFlag.resolved_at.is_(None), AttentionFlag.renotified_at.is_(None),
                    AttentionFlag.created_at <= _now() - timedelta(hours=REMIND_HOURS))
            .order_by((AttentionFlag.flag_type == SENSITIVE).desc(), AttentionFlag.created_at).limit(limit).all())
    for row in late:
        for admin in _admins(db):
            _tell(db, admin, row.reference_no, f"attn24:{row.id}:{int(row.created_at.timestamp())}",
                  f"Case {row.reference_no} has needed attention for over 24 hours.")
        row.renotified_at = _now()
    db.commit()


def _visible_to(db, user, row):
    """Which senior gets which flag. Admins get all."""
    if user.role == roles.ADMIN:
        return True
    return bool(staff_scope.departments(db, user) & set((row.departments or "").split(",")))


def listing(db, user):
    sync(db)
    rows = (db.query(AttentionFlag, Grievance)
            .join(Grievance, Grievance.reference_no == AttentionFlag.reference_no)
            .filter(AttentionFlag.resolved_at.is_(None), func.coalesce(Grievance.status, "").notin_(_DONE))
            .order_by((AttentionFlag.flag_type == SENSITIVE).desc(), AttentionFlag.created_at).all())
    items = [{"id": f.id, "reference_no": f.reference_no, "type": f.flag_type, "department_id": g.department_id,
              "moves": g.reroute_count or 0, "since": f.created_at.isoformat() + "Z",
              "overdue": f.created_at <= _now() - timedelta(hours=REMIND_HOURS)}
             for f, g in rows if _visible_to(db, user, f) and staff_scope.can_see(db, user, g)]
    q = db.query(User).filter(User.role == roles.JUNIOR, User.is_active.is_(True))
    if user.role == roles.SENIOR:
        q = q.filter(User.reports_to == user.id)
    owners = [{"id": u.id, "name": u.full_name or u.username, "department_id": u.department_id} for u in q.all()]
    owners.append({"id": user.id, "name": "Me", "department_id": None})
    return {"items": items, "owners": owners}


def clear(db, user, flag_id, department_id, owner_user_id, note):
    """A senior or admin classifies the complaint, names its owner and closes the flag."""
    from app.services import rerouting

    row = db.query(AttentionFlag).filter(AttentionFlag.id == flag_id).with_for_update().first()
    g = db.query(Grievance).filter(Grievance.reference_no == row.reference_no).first() if row else None
    if g is None or not _visible_to(db, user, row) or not staff_scope.can_see(db, user, g):
        raise HTTPException(404, "Flag not found")
    if row.resolved_at is not None:
        raise HTTPException(409, "This flag has already been cleared.")
    if g.status in _DONE:
        raise HTTPException(409, "This complaint is already resolved.")
    if not db.get(Department, department_id):
        raise HTTPException(422, "Unknown department.")
    owner = db.get(User, owner_user_id)
    junior = (owner is not None and owner.is_active and owner.role == roles.JUNIOR
              and owner.department_id == department_id
              and (user.role == roles.ADMIN or owner.reports_to == user.id))
    if not junior and owner_user_id != user.id:
        raise HTTPException(422, "Choose a junior officer of that department, or yourself.")

    actor = f"{user.role}:{user.username}"
    if department_id != g.department_id:
        rerouting.move(db, g, department_id, actor, f"Classified: {note}", count=False)
    g.owner_user_id = owner.id
    g.owner_level = "OFFICER" if junior else "SUPERVISOR"
    g.assigned_to = owner.username
    cat = db.get(Category, g.category_id) if g.category_id else None
    from app.agents.runtime.caseview import is_sensitive
    if junior and is_sensitive(g, cat):
        secret = raise_flag(db, g, SENSITIVE)
        secret.released_to = owner.id
        secret.resolved_at, secret.resolved_by, secret.note = _now(), actor[:80], note
    for other in (row, get(db, g.reference_no, UNCLASSIFIED)):
        if other is not None and other.resolved_at is None:
            other.resolved_at, other.resolved_by, other.note = _now(), actor[:80], note
    if junior:
        _tell(db, owner, g.reference_no, f"attnown:{row.id}:{int(_now().timestamp())}",
              f"Case {g.reference_no} has been given to you.")
    db.add(AuditLog(actor=actor, tool_action="attention_cleared", affected_record=g.reference_no,
                    summary=f"{row.flag_type} cleared, owner {owner.username}, {department_id}. Note: {note}"))
    db.commit()
    rerouting.assign_now(db)
    return {"reference_no": g.reference_no, "department_id": department_id}
