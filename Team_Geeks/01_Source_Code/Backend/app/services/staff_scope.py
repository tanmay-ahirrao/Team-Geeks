"""Department limits for what staff can see.

An officer's cases are those whose primary or secondary department is theirs. An officer account with no
department gets nothing (routes refuse it in app.core.security). Admins are not limited.
"""
import json
import re
from typing import Any, Iterable, Set

from sqlalchemy import and_, exists, false, func, or_, true
from sqlalchemy.orm import Session, aliased, object_session

from app.core import roles
from app.db.models import ApprovalRequest, AttentionFlag, Category, Grievance, GrievanceTask, HistoryGrievance, Incident, IncidentMember, User
from app.services import tasks as task_service

_REF = re.compile(r"\bGRV-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
_HIDDEN = "another department's case"
UNROUTED_OWNER = "D020"          # this department's senior also gets complaints with no department
_OWN_WORDS = {"raw_text"}          # the complainant's own text is never rewritten

# Approval payload keys that name a duplicate group: approving such a request acts on every case in it.
_GROUP_KEYS = ("incident_id", "merge_with")


def departments(db: Session, user: User) -> Set[str]:
    """A junior's own department, or the departments of every junior (disabled too) reporting to a senior."""
    if user.role == roles.JUNIOR:
        return {user.department_id} if user.department_id else set()
    if user.role == roles.SENIOR:
        uid = getattr(user, "id", None)
        if uid is None:
            return set()
        return {d for (d,) in db.query(User.department_id).filter(
            User.reports_to == uid, User.role == roles.JUNIOR) if d}
    return set()


def sensitive_clause():
    """SQL form of caseview.is_sensitive. Aliased so it can sit inside queries that already join categories."""
    cat = aliased(Category)
    return or_(
        exists().where(and_(cat.category_id == Grievance.category_id,
                            or_(cat.sensitive.is_(True), cat.identity_hiding.is_(True)))),
        func.coalesce(Grievance.identity_mask, false()) == true(),
        func.coalesce(Grievance.status, "") == "SENSITIVE_HOLD",
        func.coalesce(Grievance.policy_verdict, "") == "SENSITIVE_HOLD")


def _flag(*conditions):
    return exists().where(and_(AttentionFlag.reference_no == Grievance.reference_no, *conditions))


def own_cases(q, user: User):
    """THE database filter. Limit a query that selects from (or joins) Grievance."""
    if user.role == roles.ADMIN:
        return q
    depts = departments(q.session, user)
    if not depts:
        return q.filter(false())
    task_row = GrievanceTask.reference_no == Grievance.reference_no
    if task_service.enabled():
        mine = exists().where(task_row & GrievanceTask.department_id.in_(depts))
        unrouted = and_(Grievance.department_id.is_(None),
                        ~exists().where(task_row & GrievanceTask.department_id.isnot(None)))
    else:
        mine = or_(Grievance.department_id.in_(depts), Grievance.secondary_department_id.in_(depts))
        unrouted = and_(Grievance.department_id.is_(None), Grievance.secondary_department_id.is_(None))
    if user.role == roles.SENIOR and UNROUTED_OWNER in depts:
        mine = or_(mine, unrouted)
    uid = getattr(user, "id", None)
    if user.role == roles.SENIOR:           # cases this senior took over
        if uid is not None:
            mine = or_(mine, Grievance.owner_user_id == uid)
        # Track 12: flags that involve this senior's group, whatever the current department
        mine = or_(mine, _flag(AttentionFlag.resolved_at.is_(None),
                               or_(*[AttentionFlag.departments.like(f"%{d}%") for d in depts])))
    if user.role == roles.JUNIOR:           # Track 12: sensitive only when released; unclassified waits for a senior
        released = _flag(AttentionFlag.released_to == uid) if uid is not None else false()
        unclear = _flag(AttentionFlag.flag_type == "UNCLASSIFIED", AttentionFlag.resolved_at.is_(None))
        mine = and_(mine, or_(~sensitive_clause(), released), ~unclear)
    return q.filter(mine)


def can_see(db: Session, user: User, g: Grievance) -> bool:
    """THE single-complaint check. Same rule as own_cases, because it runs it."""
    if user.role == roles.ADMIN:
        return True
    db = db or object_session(g)
    if db is None or g.id is None:
        return False
    return own_cases(db.query(Grievance.id).filter(Grievance.id == g.id), user).first() is not None


def allowed_refs(db: Session, user: User, refs: Iterable[str]) -> Set[str]:
    refs = list(set(refs))
    if not refs:
        return set()
    q = db.query(Grievance.reference_no).filter(Grievance.reference_no.in_(refs))
    return {r for (r,) in own_cases(q, user).all()}


def history_allowed(user: User, department_id, sensitive, identity_hiding) -> bool:
    """Historical rows: own department only, and never sensitive ones."""
    if user.role == roles.ADMIN:
        return True
    return user.role != roles.SENIOR and bool(user.department_id) and department_id == user.department_id and not sensitive and not identity_hiding


def own_history(q, user: User):
    """The same rule as history_allowed, for a HistoryGrievance query."""
    if user.role == roles.ADMIN:
        return q
    if user.role == roles.SENIOR or not user.department_id:
        return q.filter(false())
    return q.filter(HistoryGrievance.department_id == user.department_id,
                    HistoryGrievance.sensitive.is_(False), HistoryGrievance.identity_hiding.is_(False))


def redact(db: Session, user: User, data: Any) -> Any:
    """Replace every case reference the officer may not see, wherever it appears in a JSON-like response.
    Stored notes and agent records are written for the whole system and can name any case."""
    if user.role == roles.ADMIN:
        return data
    found: Set[str] = set()

    def walk(x, change):
        if isinstance(x, str):
            return change(x)
        if isinstance(x, dict):
            return {walk(k, change): v if k in _OWN_WORDS else walk(v, change) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [walk(v, change) for v in x]
        return x

    walk(data, lambda s: found.update(_REF.findall(s)) or s)
    if not found:
        return data
    visible = allowed_refs(db, user, found)
    q = db.query(HistoryGrievance.grievance_id).filter(HistoryGrievance.grievance_id.in_(list(found)))
    visible |= {r for (r,) in own_history(q, user).all()}
    return walk(data, lambda s: _REF.sub(lambda m: m.group(0) if m.group(0) in visible else _HIDDEN, s))


def group_is_own(db: Session, user: User, incident_id) -> bool:
    """True only if the group exists and every case in it (root and non-rejected members) is the user's."""
    if user.role == roles.ADMIN:
        return True
    try:
        incident = db.get(Incident, int(incident_id))
    except (TypeError, ValueError, OverflowError):
        return False
    if incident is None:
        return False
    refs = {m.grievance_id for m in db.query(IncidentMember).filter(
        IncidentMember.incident_id == incident.id, IncidentMember.status != "REJECTED")}
    refs.add(incident.root_grievance_id)
    return refs <= allowed_refs(db, user, refs)


def can_decide(db: Session, user: User, req: ApprovalRequest) -> bool:
    """May this user see and approve/reject the request?"""
    if user.role == roles.ADMIN:
        return True
    if not allowed_refs(db, user, [req.grievance_id]):
        return False
    try:
        payload = json.loads(req.payload_json or "{}")
    except ValueError:
        return False
    if not isinstance(payload, dict):
        return False
    return all(group_is_own(db, user, payload[k]) for k in _GROUP_KEYS if k in payload)
