"""The officer case view. case_query() is the ONE place that applies access limits, filters and ordering.

The list, the sidebar counts, and later CSV export and search must all go through it. Filters read database
columns, never the incident token: a token can be older than the case's current department or category.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, case, exists, func, or_
from sqlalchemy.orm import Session

from app.core import roles
from app.db.models import Category, Department, Grievance, GrievanceTask, Incident, IncidentMember, User
from app.services import case_search, staff_scope, tasks as task_service, urgency

CLOSED = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
URGENT_RANK = urgency.rank("L5")          # L5 Severe and L6 Emergency
UNROUTED = "none"                         # department filter value for cases with no department
IST = timedelta(hours=5, minutes=30)      # date filters are Indian calendar days; the database stores UTC


@dataclass(frozen=True)
class Filters:
    department_id: Optional[str] = None
    area: Optional[str] = None            # part of the taluka or locality name
    category_id: Optional[str] = None
    date_from: Optional[date] = None      # day the case was filed, both ends included
    date_to: Optional[date] = None
    serial: Optional[int] = None          # last part of the token
    include_closed: bool = False
    q: Optional[str] = None               # search words; applied by search(), not by case_query()

    @property
    def searching(self) -> bool:
        return bool(self.q and self.q.strip())


def _sensitive():
    """SQL form of caseview.is_sensitive (needs the Category outer join)."""
    return or_(func.coalesce(Category.sensitive, False), func.coalesce(Category.identity_hiding, False),
               func.coalesce(Grievance.identity_mask, False), func.coalesce(Grievance.status, "") == "SENSITIVE_HOLD",
               func.coalesce(Grievance.policy_verdict, "") == "SENSITIVE_HOLD")


def _level_rank():
    level = func.upper(func.coalesce(Grievance.priority, Grievance.urgency_level, urgency.DEFAULT_LEVEL))
    values = [*urgency.LEVELS, *urgency.LEGACY]
    return case(*[(level == v, urgency.rank(v)) for v in values], else_=urgency.rank(urgency.DEFAULT_LEVEL))


def _groups(db: Session):
    """One incident per case: a confirmed one if there is one, otherwise the oldest suggested one."""
    confirmed = case((and_(Incident.status == "CONFIRMED", IncidentMember.status != "REJECTED"), Incident.id))
    return (db.query(IncidentMember.grievance_id.label("ref"),
                     func.coalesce(func.min(confirmed), func.min(Incident.id)).label("incident_id"))
            .join(Incident, Incident.id == IncidentMember.incident_id)
            .filter(IncidentMember.status != "REJECTED", Incident.status != "REJECTED")
            .group_by(IncidentMember.grievance_id).subquery())


def case_query(db: Session, user: User, f: Filters, ordered: bool = True):
    """Rows of (Grievance, incident_id, level, sensitive, incident_size) the user may see.

    Order: category blocks, inside them incident blocks, inside them cases. Every level sorts by the most
    urgent level, then the earliest due date. A sensitive case is never grouped with other reports, and is
    listed only for its primary department.
    """
    sensitive, level, groups = _sensitive(), _level_rank(), _groups(db)
    incident = case((sensitive, None), else_=groups.c.incident_id)
    q = (db.query(Grievance)
         .outerjoin(Category, Category.category_id == Grievance.category_id)
         .outerjoin(groups, groups.c.ref == Grievance.reference_no))
    q = staff_scope.own_cases(q, user)
    if task_service.enabled():
        if user.role != roles.ADMIN:
            q = q.filter(or_(exists().where(
                (GrievanceTask.reference_no == Grievance.reference_no)
                & (GrievanceTask.department_id == user.department_id)
            ), ~sensitive))
        if f.department_id == UNROUTED:
            q = q.filter(~exists().where(
                (GrievanceTask.reference_no == Grievance.reference_no)
                & GrievanceTask.department_id.isnot(None)
            ))
        elif f.department_id:
            q = q.filter(exists().where(
                (GrievanceTask.reference_no == Grievance.reference_no)
                & (GrievanceTask.department_id == f.department_id)
            ))
    else:
        if user.role != roles.ADMIN:
            q = q.filter(or_(Grievance.department_id == user.department_id, ~sensitive))
        if f.department_id == UNROUTED:
            q = q.filter(Grievance.department_id.is_(None))
        elif f.department_id:
            q = q.filter(or_(Grievance.department_id == f.department_id,
                             and_(Grievance.secondary_department_id == f.department_id, ~sensitive)))
    if not f.include_closed:
        q = q.filter(func.coalesce(Grievance.status, "").notin_(CLOSED))
    if f.category_id:
        q = q.filter(Grievance.category_id == f.category_id)
    if f.area and f.area.strip():
        word = f.area.strip().lower()
        q = q.filter(or_(func.lower(Grievance.taluka).contains(word, autoescape=True),
                         func.lower(Grievance.locality).contains(word, autoescape=True)))
    if f.date_from:
        q = q.filter(Grievance.created_at >= datetime.combine(f.date_from, time.min) - IST)
    if f.date_to:
        q = q.filter(Grievance.created_at < datetime.combine(f.date_to, time.min) + timedelta(days=1) - IST)
    if f.serial is not None:
        # a grouped case carries the serial of the incident's first report in its token
        root = (db.query(Grievance.reference_no).filter(Grievance.id == f.serial).scalar_subquery())
        members = db.query(groups.c.ref).join(Incident, Incident.id == groups.c.incident_id).filter(
            Incident.root_grievance_id == root)
        q = q.filter(or_(Grievance.id == f.serial, and_(Grievance.reference_no.in_(members), ~sensitive)))

    block = [Grievance.category_id, func.coalesce(incident, -Grievance.id)]     # ungrouped: a block of one
    q = q.add_columns(incident.label("incident_id"), level.label("level"), sensitive.label("sensitive"),
                      func.count().over(partition_by=block).label("incident_size"))
    if not ordered:
        return q
    by_category = dict(partition_by=Grievance.category_id)
    by_incident = dict(partition_by=block)
    return q.order_by(
        func.max(level).over(**by_category).desc(), func.min(Grievance.due_date).over(**by_category).asc().nulls_last(),
        Grievance.category_id.asc().nulls_last(),
        func.max(level).over(**by_incident).desc(), func.min(Grievance.due_date).over(**by_incident).asc().nulls_last(),
        block[1].asc(),
        level.desc(), Grievance.due_date.asc().nulls_last(), Grievance.id.asc())


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _department_names(db: Session) -> dict:
    return {d.department_id: d.department_name for d in db.query(Department)}


def search(db: Session, user: User, f: Filters) -> case_search.Result:
    """Every case matching f.q inside case_query()'s limits: exact matches first, then possibly related."""
    base = case_query(db, user, f, ordered=False).order_by(
        _level_rank().desc(), Grievance.due_date.asc().nulls_last(), Grievance.id.asc())
    return case_search.run(db, base, f.q, _sensitive(), _level_rank())


def totals(db: Session, user: User, f: Filters) -> dict:
    """Counts for the WHOLE filtered result. Each breakdown adds up to the total; a case counts under its
    primary department."""
    sub = (case_query(db, user, f, ordered=False)
           .with_entities(_level_rank().label("level"), Grievance.status.label("status"),
                          Grievance.department_id.label("dept")).subquery())
    return _summary(db, db.query(sub.c.level, sub.c.status, sub.c.dept, func.count()).group_by(
        sub.c.level, sub.c.status, sub.c.dept))


def _summary(db: Session, groups) -> dict:
    """groups: rows of (level rank, status, primary department, how many)."""
    by_level, by_status, by_dept, total = Counter(), Counter(), Counter(), 0
    for level, status, dept, n in groups:
        by_level[level] += n
        by_status[status or "UNKNOWN"] += n
        by_dept[dept or ""] += n
        total += n
    names = _department_names(db)
    return {"total": total,
            "urgency": [{"label": f"{urgency.LEVELS[r - 1]} {urgency.NAMES[urgency.LEVELS[r - 1]]}", "count": by_level[r]}
                        for r in sorted(by_level, reverse=True)],
            "status": [{"label": k, "count": v} for k, v in sorted(by_status.items())],
            "department": [{"label": names.get(k, "No department yet"), "count": v} for k, v in sorted(by_dept.items())]}


EXPORT_HEADER = ["reference_no", "serial", "incident_token", "department_id", "department_name",
                 "secondary_department_id", "secondary_department_name", "category_id", "category_name", "incident_id",
                 "urgency", "status", "taluka", "locality", "created_at_utc", "due_date_utc", "overdue", "sensitive",
                 "complaint_text"]
WITHHELD = "[confidential: open the case to read]"


def ordered_ids(db: Session, user: User, f: Filters) -> list:
    if f.searching:
        return [h.id for h in search(db, user, f).hits]
    return [i for (i,) in case_query(db, user, f).with_entities(Grievance.id)]


def export_rows(db: Session, user: User, f: Filters, ids: list) -> dict:
    """{id: CSV row}. Confidential cases are listed, but their words and locality are not put in a file: reading them
    on screen is recorded case by case."""
    departments = _department_names(db)
    categories = {c.category_id: c.subcategory for c in db.query(Category)}
    now, out = _now(), {}
    q = case_query(db, user, f, ordered=False).filter(Grievance.id.in_(ids))
    for g, incident_id, level, sensitive, _ in q:
        out[g.id] = [
            g.reference_no, g.id, g.incident_token or "", g.department_id or "", departments.get(g.department_id, ""),
            g.secondary_department_id or "", departments.get(g.secondary_department_id, ""), g.category_id or "",
            categories.get(g.category_id, "Not yet classified"), incident_id or "", urgency.LEVELS[level - 1],
            g.status or "", g.taluka or "", "" if sensitive else g.locality or "",
            g.created_at.isoformat() + "Z" if g.created_at else "", g.due_date.isoformat() + "Z" if g.due_date else "",
            bool(g.due_date and g.due_date < now and g.status not in CLOSED), bool(sensitive),
            WITHHELD if sensitive else g.raw_text or ""]
    return out


def _item(g, incident_id, level, sensitive, size, names: dict, now) -> dict:
    return {
        "reference_no": g.reference_no, "serial": g.id, "incident_token": g.incident_token,
        "category_id": g.category_id, "category_name": names.get(g.category_id) or "Not yet classified",
        "incident_id": incident_id, "incident_size": size if incident_id is not None else 1,
        "department_id": g.department_id, "taluka": g.taluka, "locality": g.locality,
        "level": urgency.LEVELS[level - 1], "status": g.status, "sensitive": bool(sensitive),
        "created_at": g.created_at.isoformat() + "Z" if g.created_at else None,
        "due_date": g.due_date.isoformat() + "Z" if g.due_date else None,
        "overdue": bool(g.due_date and g.due_date < now and g.status not in CLOSED)}


def page(db: Session, user: User, f: Filters, limit: int, offset: int) -> dict:
    if f.searching:
        return _search_page(db, user, f, limit, offset)
    q = case_query(db, user, f)
    summary = totals(db, user, f)
    total = summary["total"]
    names = {c.category_id: c.subcategory for c in db.query(Category)}
    now = _now()
    items = [_item(*row, names=names, now=now) for row in q.offset(offset).limit(limit)]
    return {"total": total, "limit": limit, "offset": offset, "items": items, "summary": summary}


def _in_department(h: case_search.Hit, dept_id: str) -> bool:
    """The same rule as the department filter in case_query()."""
    if dept_id == UNROUTED:
        return h.department_id is None
    return h.department_id == dept_id or (h.secondary_department_id == dept_id and not h.sensitive)


def _search_page(db: Session, user: User, f: Filters, limit: int, offset: int) -> dict:
    """One scan serves the list, the totals and the sidebar, so they cannot disagree."""
    result = search(db, user, replace(f, department_id=None))
    hits = [h for h in result.hits if not f.department_id or _in_department(h, f.department_id)]
    groups = Counter((h.level, h.status, h.department_id) for h in hits)
    chosen = hits[offset:offset + limit]
    names = {c.category_id: c.subcategory for c in db.query(Category)}
    now = _now()
    rows = {row[0].id: row for row in
            case_query(db, user, f, ordered=False).filter(Grievance.id.in_([h.id for h in chosen]))}
    items = [_item(g, None, level, sensitive, 1, names, now) | {"match": h.match, "match_reason": h.reason}
             for h in chosen if h.id in rows for g, _, level, sensitive, _ in [rows[h.id]]]
    return {"total": len(hits), "limit": limit, "offset": offset, "items": items,
            "summary": _summary(db, ((*k, n) for k, n in groups.items())),
            "exact": sum(h.match == "exact" for h in hits), "related": sum(h.match == "related" for h in hits),
            "unreadable": result.unreadable, "departments": _sidebar(db, user, result.hits)}


def _department_entries(db: Session, user: User) -> list:
    rows = db.query(Department).order_by(Department.department_id).all()
    entries = [(d.department_id, d.department_name) for d in rows
               if user.role == roles.ADMIN or d.department_id == user.department_id]
    if user.role == roles.ADMIN:
        entries.append((UNROUTED, "No department yet"))
    return entries


def _sidebar(db: Session, user: User, hits: list) -> list:
    now, out = _now(), []
    opened = [h for h in hits if (h.status or "") not in CLOSED]
    for dept_id, name in _department_entries(db, user):
        mine = [h for h in opened if _in_department(h, dept_id)]
        out.append({"department_id": dept_id, "department_name": name, "open": len(mine),
                    "overdue": sum(bool(h.due_date and h.due_date < now) for h in mine),
                    "urgent": sum(h.level >= URGENT_RANK for h in mine)})
    return out


def department_counts(db: Session, user: User, f: Filters) -> list:
    """Sidebar: open, overdue and urgent cases per department, under the same filters as the list.
    A case with a secondary department is counted in both."""
    if f.searching:
        return _sidebar(db, user, search(db, user, replace(f, department_id=None)).hits)
    base = replace(f, department_id=None, include_closed=False)
    now, out = _now(), []
    for dept_id, name in _department_entries(db, user):
        q = case_query(db, user, replace(base, department_id=dept_id), ordered=False)
        sub = q.with_entities(Grievance.due_date.label("due"), _level_rank().label("level")).subquery()
        opened, overdue, urgent = db.query(
            func.count(), func.sum(case((sub.c.due < now, 1), else_=0)),
            func.sum(case((sub.c.level >= URGENT_RANK, 1), else_=0))).select_from(sub).one()
        out.append({"department_id": dept_id, "department_name": name, "open": opened,
                    "overdue": int(overdue or 0), "urgent": int(urgent or 0)})
    return out
