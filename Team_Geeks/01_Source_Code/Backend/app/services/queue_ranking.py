"""Track D: queue ranking. Calculated by code on every request, never stored, never by a model.

Order: level (L6 first), then rank score inside the level, then the older case.
rank score = severity + 1 per waiting day (max 15) + 2 per extra citizen (max 10).
Nothing here changes a level, messages a citizen or escalates a case.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy.orm import Session, defer

from app.core import roles
from app.agents.duplicate.service import distinct_extra_citizens
from app.core.config import settings
from app.db.models import AuditLog, Category, Grievance, GrievanceTask, Incident, IncidentMember, QueueAlert
from app.services import tasks as task_service
from app.services import urgency
from app.services.clustering import is_sensitive_case

OPEN = ("RECEIVED", "TRIAGED", "IN_PROGRESS", "ESCALATED", "DISPUTED_REOPENED", "SENSITIVE_HOLD")
MAX_WAITING_DAYS, MAX_CITIZEN_POINTS, POINTS_PER_CITIZEN = 15, 10, 2
L6 = urgency.rank("L6")
_BAND_FLOOR = {level: floor for floor, level in urgency.BANDS}


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _now(now: Optional[datetime]) -> datetime:
    return _naive(now or datetime.now(timezone.utc))


def level_of(g) -> str:
    return urgency.normalize(g.priority) or urgency.normalize(g.urgency_level) or urgency.DEFAULT_LEVEL


def _factors(g) -> dict:
    try:
        return urgency.known_factors(json.loads(g.factor_scores or "{}"))
    except ValueError:
        return {}


def severity(g) -> int:
    """Known factor total, held inside the score band of the current level."""
    level = level_of(g)
    low = _BAND_FLOOR[level]
    high = 100 if level == "L6" else _BAND_FLOOR[urgency.LEVELS[urgency.rank(level)]] - 1
    return min(max(sum(_factors(g).values()), low), high)


class _Case:
    """One open case with everything ranking needs."""

    def __init__(self, g, category, sensitive, task_rows=None):
        self.g, self.category, self.sensitive = g, category, sensitive
        self.ref = g.reference_no
        self.rank = urgency.rank(level_of(g))
        self.severity = severity(g)
        self.created = _naive(g.created_at)
        self.task_rows = task_rows or []
        if task_service.enabled() and self.task_rows:
            due = task_service.effective_due_date(self.task_rows, g.due_date)
            self.department_ids = sorted({t.department_id for t in self.task_rows if t.department_id})
        else:
            due = g.due_date
            self.department_ids = [g.department_id] if g.department_id else []
        self.due = _naive(due) or self.created + timedelta(days=(category.sla_days if category else 7) or 7)


def _open_cases(db: Session) -> dict:
    categories = {c.category_id: c for c in db.query(Category)}
    rows = (db.query(Grievance).options(defer(Grievance.raw_text), defer(Grievance.normalized_text))
            .filter(Grievance.status.in_(OPEN)).all())           # complaint text is never loaded
    tasks_by_ref = {}
    if task_service.enabled() and rows:
        refs = [g.reference_no for g in rows]
        for t in db.query(GrievanceTask).filter(GrievanceTask.reference_no.in_(refs)).order_by(GrievanceTask.id):
            tasks_by_ref.setdefault(t.reference_no, []).append(t)
    cache = dict(categories)
    return {g.reference_no: _Case(g, categories.get(g.category_id), is_sensitive_case(g, db, cache),
                                  tasks_by_ref.get(g.reference_no)) for g in rows}


def rank_queue(db: Session, now: Optional[datetime] = None) -> List[dict]:
    """THE ranking: every open entry in order, unfiltered. A confirmed incident is one entry."""
    now = _now(now)
    cases = _open_cases(db)
    groups, taken = {}, set()
    rows = (db.query(IncidentMember, Incident.root_grievance_id)
            .join(Incident, IncidentMember.incident_id == Incident.id)
            .filter(Incident.status == "CONFIRMED", IncidentMember.status != "REJECTED")
            .order_by(Incident.id, IncidentMember.id))
    for member, root in rows:
        case = cases.get(member.grievance_id)
        counted = member.status == "CONFIRMED" or member.grievance_id == root
        if case and counted and not case.sensitive and case.ref not in taken:
            groups.setdefault(member.incident_id, []).append(case)
            taken.add(case.ref)

    entries = [(None, [c]) for ref, c in cases.items() if ref not in taken] + list(groups.items())
    ranked = []
    for incident_id, members in entries:
        top = max(c.rank for c in members)
        lead = min((c for c in members if c.rank == top), key=lambda c: (-c.severity, c.created, c.ref))
        created = min(c.created for c in members)
        days = max(0, (now - created).days)
        extra = distinct_extra_citizens(db, incident_id) if incident_id is not None else 0
        waiting, citizens = min(days, MAX_WAITING_DAYS), min(POINTS_PER_CITIZEN * extra, MAX_CITIZEN_POINTS)
        ranked.append({"incident_id": incident_id, "members": members, "lead": lead, "rank": top,
                       "created": created, "days": days, "extra": extra, "waiting_points": waiting,
                       "citizen_points": citizens, "score": lead.severity + waiting + citizens})
    ranked.sort(key=lambda e: (-e["rank"], -e["score"], e["created"], e["lead"].ref))
    return ranked


def sees(user, g, task_rows=None) -> bool:
    """Kept for callers; the rule itself is staff_scope.can_see."""
    from app.services import staff_scope
    return staff_scope.can_see(None, user, g)


def _details(case: _Case) -> dict:
    """Place, category and due date are withheld for sensitive cases."""
    if case.sensitive or case.g.identity_mask:
        hidden = {"sentiment": None}
    else:
        hidden = {"sentiment": case.g.sentiment or "NEUTRAL"}
    if case.sensitive:
        return hidden
    return {"category": case.category.subcategory if case.category else None, "taluka": case.g.taluka,
            "locality": case.g.locality, "due_date": case.due.isoformat() + "Z", **hidden}


def _render(entry: dict, visible: list, now: datetime) -> dict:
    lead = entry["lead"] if entry["lead"] in visible else min(visible, key=lambda c: (-c.rank, -c.severity, c.created))
    top = entry["lead"]
    missed = any(c.due < now for c in visible)
    reasons = [{"code": "SEVERITY", "points": top.severity}, {"code": "WAITING", "points": entry["waiting_points"]},
               {"code": "EXTRA_CITIZENS", "points": entry["citizen_points"]}]
    flags = (("EMERGENCY", entry["rank"] == L6), ("CONFIRMED_INCIDENT", entry["incident_id"] is not None),
             ("OFFICER_OVERRIDE", top.g.urgency_override is not None),
             ("FACTORS_UNKNOWN", len(_factors(top.g)) < len(urgency.FACTORS)),
             ("HELD_IN_LEVEL_BAND", sum(_factors(top.g).values()) != top.severity),
             ("DEADLINE_MISSED", missed))
    reasons += [{"code": code} for code, on in flags if on]
    review = {r for c in visible for r in (c.g.review_reason or "").split(",") if r}
    return {"reference_no": lead.ref, "reference_nos": [c.ref for c in visible],
            "other_department_reports": len(entry["members"]) - len(visible), "incident_id": entry["incident_id"],
            "level": urgency.LEVELS[entry["rank"] - 1], "rank_score": entry["score"], "severity": top.severity,
            "waiting_days": entry["days"], "extra_citizens": entry["extra"],
            "department_ids": sorted({d for c in visible for d in c.department_ids}),
            "sensitive": lead.sensitive, "deadline_missed": missed, "reasons": reasons,
            "review_reasons": sorted(review), **_details(lead)}


def queue_for(db: Session, user, *, limit: int = 50, offset: int = 0, now: Optional[datetime] = None) -> dict:
    now = _now(now)
    seen = []
    for entry in rank_queue(db, now):
        visible = [c for c in entry["members"] if sees(user, c.g, c.task_rows)]
        if visible:
            seen.append((entry, visible))
    items = [{"position": offset + i + 1, **_render(e, v, now)} for i, (e, v) in enumerate(seen[offset:offset + limit])]
    return {"computed_at": now.isoformat() + "Z", "total": len(seen), "items": items}


def raise_alerts(db: Session, now: Optional[datetime] = None) -> int:
    """One alert per case per kind (L6, DEADLINE), ever. Writes only the alert and its audit row."""
    if not settings.QUEUE_RANKING_ENABLED:
        return 0
    now = _now(now)
    have = {(a.reference_no, a.kind) for a in db.query(QueueAlert)}
    new = 0
    for case in _open_cases(db).values():
        for kind, on in (("L6", case.rank == L6), ("DEADLINE", case.due < now)):
            if on and (case.ref, kind) not in have:
                db.add(QueueAlert(reference_no=case.ref, kind=kind, created_at=now))
                db.add(AuditLog(actor="SYSTEM", tool_action=f"queue_alert_{kind.lower()}", affected_record=case.ref,
                                policy_rule="RULE_QUEUE_ALERT", summary=f"Queue alert raised: {kind}."))
                new += 1
    db.commit()
    return new


def alerts_for(db: Session, user, *, limit: int = 100, offset: int = 0, now: Optional[datetime] = None) -> dict:
    """Alerts for open cases, newest first, under the same department and sensitive rules as the queue."""
    now = _now(now)
    cases = _open_cases(db)
    out = []
    for a in db.query(QueueAlert).order_by(QueueAlert.id.desc()):
        case = cases.get(a.reference_no)
        if case is None or not sees(user, case.g, case.task_rows):
            continue
        out.append({"id": a.id, "kind": a.kind, "reference_no": case.ref, "level": level_of(case.g),
                    "department_id": case.department_ids[0] if case.department_ids else case.g.department_id,
                    "sensitive": case.sensitive,
                    "waiting_days": max(0, (now - case.created).days),
                    "still_applies": case.rank == L6 if a.kind == "L6" else case.due < now,
                    "created_at": _naive(a.created_at).isoformat() + "Z", **_details(case)})
    return {"total": len(out), "items": out[offset:offset + limit]}
