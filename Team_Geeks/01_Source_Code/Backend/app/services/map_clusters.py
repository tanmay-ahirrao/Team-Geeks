"""Staff map (PRD Phase 4): 100 m circles, the groups they form, and per-department hotspots.

A circle is drawn round every complaint and shows only if it holds MIN_COUNT or more, itself included. Shown
circles that overlap form one group. A group's count is the distinct complaints inside any of its circles.
Sensitive and not-yet-screened complaints are never loaded into a result.
"""
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.api.public_data import left_out
from app.core import roles
from app.db.models import Category, Department, Grievance, GrievanceTask, User
from app.services import geo, staff_scope
from app.services import tasks as task_service
from app.services.policy_fields import CLOSED_STATUSES

RADIUS_M = 100
MIN_COUNT = 5
CLOSED = CLOSED_STATUSES | {"REJECTED"}      # anything else is unresolved


def cluster(items: List[tuple]) -> List[Dict[str, Any]]:
    """items: (key, lat, lon). Returns [{"members": set of keys, "circles": [(lat, lon)]}], largest first."""
    spots: Dict[tuple, set] = defaultdict(set)          # complaints at one position share one circle
    for key, lat, lon in items:
        spots[(lat, lon)].add(key)
    if not spots:
        return []
    # Grid with cells wider than two radii, so anything within reach is in the 3x3 cells around a spot.
    step_lat = 2 * RADIUS_M * 1.05 / 111_000
    step_lon = step_lat / max(0.01, math.cos(math.radians(max(abs(lat) for lat, _ in spots))))

    def cell(p):
        return math.floor(p[0] / step_lat), math.floor(p[1] / step_lon)

    grid: Dict[tuple, list] = defaultdict(list)
    for p in spots:
        grid[cell(p)].append(p)

    def within(p, metres):
        row, col = cell(p)
        return [q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in grid.get((row + i, col + j), ())
                if geo.haversine_m(p[0], p[1], q[0], q[1]) <= metres]

    inside = {p: within(p, RADIUS_M) for p in spots}
    shown = {p for p in spots if sum(len(spots[q]) for q in inside[p]) >= MIN_COUNT}
    groups, seen = [], set()
    for start in sorted(shown):
        if start in seen:
            continue
        seen.add(start)
        circles, stack = [], [start]
        while stack:
            p = stack.pop()
            circles.append(p)
            for q in within(p, 2 * RADIUS_M):           # two circles overlap (or touch)
                if q in shown and q not in seen:
                    seen.add(q)
                    stack.append(q)
        members = set().union(*(spots[q] for p in circles for q in inside[p]))
        groups.append({"members": members, "circles": sorted(circles)})
    groups.sort(key=lambda g: (-len(g["members"]), g["circles"]))
    return groups


def _rows(db: Session, user: User, department_id: Optional[str], since=None, unresolved=False):
    """Screened, non-sensitive complaints this user may see, narrowed to one department if given."""
    q = db.query(Grievance.reference_no, Grievance.category_id, Grievance.department_id,
                 Grievance.secondary_department_id, Grievance.latitude, Grievance.longitude, Grievance.status,
                 Grievance.policy_verdict, Grievance.identity_mask, Grievance.location_source,
                 Grievance.location_accuracy_m, Grievance.created_at)
    q = staff_scope.own_cases(q.filter(Grievance.policy_verdict.isnot(None)), user)
    if department_id:
        # the same rule that limits an officer, so "a department's cases" means one thing everywhere
        q = staff_scope.own_cases(q, SimpleNamespace(role=roles.JUNIOR, department_id=department_id))
    if since is not None:
        q = q.filter(Grievance.created_at >= since)
    if unresolved:
        q = q.filter(Grievance.status.notin_(CLOSED))
    categories = {c.category_id: c for c in db.query(Category).all()}
    rows = [g for g in q.yield_per(1000) if not left_out(g, categories.get(g.category_id))]
    return rows, categories


def _departments(db: Session, rows) -> Dict[str, Dict[str, str]]:
    """reference_no -> {department_id: category_id}, following the same source as staff_scope.own_cases."""
    out: Dict[str, Dict[str, str]] = defaultdict(dict)
    if task_service.enabled():
        refs = [g.reference_no for g in rows]
        primary = {g.reference_no: g.category_id for g in rows}
        for i in range(0, len(refs), 500):
            for ref, dept, cat in (db.query(GrievanceTask.reference_no, GrievanceTask.department_id,
                                            GrievanceTask.category_id)
                                   .filter(GrievanceTask.reference_no.in_(refs[i:i + 500]))
                                   .order_by(GrievanceTask.id)):
                if dept:
                    out[ref].setdefault(dept, cat or primary[ref])
    else:
        for g in rows:
            for dept in (g.department_id, g.secondary_department_id):
                if dept:
                    out[g.reference_no][dept] = g.category_id
    return out


def _located(rows) -> list:
    return [g for g in rows if geo.valid_coords(g.latitude, g.longitude)]


def _circles(group) -> List[Dict[str, float]]:
    return [{"lat": lat, "lon": lon} for lat, lon in group["circles"]]


def clusters(db: Session, user: User, days: int, department_id: Optional[str] = None) -> Dict[str, Any]:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    rows, categories = _rows(db, user, department_id, since=since)
    located = _located(rows)
    by_ref = {g.reference_no: g for g in located}

    def counted(group) -> Dict[str, Any]:
        return {"count": len(group["members"]),
                "open": sum(1 for r in group["members"] if by_ref[r].status not in CLOSED),
                "circles": _circles(group)}

    groups = [counted(g) for g in cluster([(g.reference_no, g.latitude, g.longitude) for g in located])]

    departments = _departments(db, located)
    per_department: Dict[str, list] = defaultdict(list)
    for g in located:
        for dept in departments.get(g.reference_no, {}):
            if not department_id or dept == department_id:
                per_department[dept].append((g.reference_no, g.latitude, g.longitude))
    names = dict(db.query(Department.department_id, Department.department_name).all())
    hotspots = []
    for dept, items in per_department.items():
        for group in cluster(items):
            tally = Counter(departments[r][dept] for r in group["members"])
            top = min(tally, key=lambda c: (-tally[c], c or ""))
            row = counted(group)
            hotspots.append({"department_id": dept, "department_name": names.get(dept, dept),
                             "count": row["count"], "open": row["open"],
                             "top_category": categories[top].category if top in categories else "",
                             "circles": row["circles"],
                             "refs": sorted(group["members"])})   # for the CSV; the map route drops it
    hotspots.sort(key=lambda h: (-h["count"], h["department_id"], h["refs"]))
    return {"days": days, "min": MIN_COUNT, "radius_m": RADIUS_M, "without_location": len(rows) - len(located),
            "groups": groups, "hotspots": hotspots}


def points(db: Session, user: User, department_id: str) -> Dict[str, Any]:
    """Every unresolved complaint of one department, of any age."""
    rows, categories = _rows(db, user, department_id, unresolved=True)
    located = _located(rows)
    departments = _departments(db, located)
    out = []
    for g in sorted(located, key=lambda g: (g.created_at or datetime.min, g.reference_no), reverse=True):
        cat = categories.get(departments.get(g.reference_no, {}).get(department_id) or g.category_id)
        out.append({"reference_no": g.reference_no, "lat": g.latitude, "lon": g.longitude,
                    "category": cat.category if cat else "", "status": g.status,
                    "source": g.location_source, "accuracy_m": g.location_accuracy_m,
                    "filed_at": g.created_at.isoformat() + "Z" if g.created_at else None})
    return {"without_location": len(rows) - len(located), "points": out}
