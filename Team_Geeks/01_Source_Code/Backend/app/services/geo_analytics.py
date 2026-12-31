"""Map, hotspot, equity and nearby-case analytics built on the coordinates citizens share.

Privacy rules (enforced here, not left to the UI):
- Only Admin endpoints call the map / equity functions; officers get `nearby_cases` limited to their department.
- Identity-hidden (sensitive) cases are already stored with ~1 km coordinates. They count towards heat cells and
  hotspots (an unsafe area is exactly what an administrator needs to see) but their reference numbers are never listed.
"""
import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import exists, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Category, Grievance, GrievanceTask, IncidentMember, StatusHistory
from app.services import geo, staff_scope, tasks as task_service

CLOSED = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
CELL_DEG = 0.01          # ~1.1 km grid
HOTSPOT_RADIUS_M = 1000


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _cell_center(lat: float, lon: float):
    return (round(math.floor(lat / CELL_DEG) * CELL_DEG + CELL_DEG / 2, 4),
            round(math.floor(lon / CELL_DEG) * CELL_DEG + CELL_DEG / 2, 4))


def _category_names(db: Session) -> Dict[str, str]:
    return {c.category_id: f"{c.category}" for c in db.query(Category).all()}


def _clusters(rows: List[Grievance]):
    """(category_id, cases) groups where every case is within HOTSPOT_RADIUS_M of the group's densest case.
    Distance-based on purpose: a fixed grid splits neighbours that sit either side of a cell edge."""
    by_cat: Dict[Any, List[Grievance]] = defaultdict(list)
    for g in rows:
        by_cat[g.category_id].append(g)
    for cat, left in by_cat.items():
        while left:
            near = [[o for o in left if geo.haversine_m(g.latitude, g.longitude, o.latitude, o.longitude) <= HOTSPOT_RADIUS_M]
                    for g in left]
            best = max(near, key=len)
            taken = {o.id for o in best}
            left = [o for o in left if o.id not in taken]
            yield cat, best


def geo_overview(db: Session, days: int = 30, category_id: Optional[str] = None) -> Dict[str, Any]:
    """Heat cells (count/open per ~1 km square) + hotspots (>= N same-category cases in one cell recently)."""
    now = _now()
    names = _category_names(db)
    base = db.query(Grievance)
    total = base.filter(Grievance.created_at >= now - timedelta(days=days)).count()
    q = base.filter(Grievance.latitude.isnot(None), Grievance.longitude.isnot(None),
                    Grievance.created_at >= now - timedelta(days=days))
    if category_id:
        q = q.filter(Grievance.category_id == category_id)
    rows = q.all()
    due_by_ref = {}
    if task_service.enabled() and rows:
        refs = [g.reference_no for g in rows]
        tasks_by_ref = {}
        for t in db.query(GrievanceTask).filter(GrievanceTask.reference_no.in_(refs)).order_by(GrievanceTask.id):
            tasks_by_ref.setdefault(t.reference_no, []).append(t)
        due_by_ref = {ref: task_service.effective_due_date(tlist) for ref, tlist in tasks_by_ref.items()}

    cells: Dict[Any, Dict[str, Any]] = {}
    for g in rows:
        key = _cell_center(g.latitude, g.longitude)
        c = cells.setdefault(key, {"lat": key[0], "lon": key[1], "count": 0, "open": 0, "overdue": 0, "cats": Counter(), "talukas": Counter()})
        c["count"] += 1
        is_open = g.status not in CLOSED
        c["open"] += int(is_open)
        eff_due = due_by_ref.get(g.reference_no, g.due_date) if task_service.enabled() else g.due_date
        c["overdue"] += int(is_open and eff_due is not None and _naive(eff_due) < now)
        c["cats"][g.category_id] += 1
        if g.taluka:
            c["talukas"][g.taluka] += 1
    cell_list = []
    for c in cells.values():
        top = c["cats"].most_common(1)[0][0] if c["cats"] else None
        cell_list.append({"lat": c["lat"], "lon": c["lon"], "count": c["count"], "open": c["open"], "overdue": c["overdue"],
                          "top_category": names.get(top, top),
                          "taluka": c["talukas"].most_common(1)[0][0] if c["talukas"] else None})
    cell_list.sort(key=lambda x: -x["count"])

    # Hotspots use their own (shorter) window so they stay actionable
    hs_since = now - timedelta(days=min(days, settings.HOTSPOT_WINDOW_DAYS))
    recent = [g for g in rows if g.created_at and _naive(g.created_at) >= hs_since]
    hotspots = []
    for cat, items in _clusters(recent):
        if len(items) >= settings.HOTSPOT_MIN_CASES:
            center = (round(sum(g.latitude for g in items) / len(items), 4),
                      round(sum(g.longitude for g in items) / len(items), 4))
            hotspots.append({
                "lat": center[0], "lon": center[1], "category_id": cat, "category": names.get(cat, cat),
                "count": len(items), "open": sum(1 for g in items if g.status not in CLOSED),
                "taluka": Counter(g.taluka for g in items if g.taluka).most_common(1)[0][0] if any(g.taluka for g in items) else None,
                "refs": [g.reference_no for g in items if not g.identity_mask][:8],
                "includes_sensitive": any(g.identity_mask for g in items),
            })
    hotspots.sort(key=lambda h: (-h["open"], -h["count"]))
    return {"days": days, "total_cases": total, "with_location": len(rows), "cells": cell_list, "hotspots": hotspots,
            "hotspot_rule": f">= {settings.HOTSPOT_MIN_CASES} cases of one category within ~1 km in {min(days, settings.HOTSPOT_WINDOW_DAYS)} days"}


def equity_by_taluka(db: Session, days: int = 90) -> Dict[str, Any]:
    """Per-taluka workload and speed, to show which areas wait longest. Explainable rules, no black box:
    a taluka is flagged SLOW when it has >= 5 resolved cases and its average resolution time is > 1.5x the district median."""
    now = _now()
    since = now - timedelta(days=days)
    gs = db.query(Grievance).filter(Grievance.created_at >= since).all()
    first_done = dict(db.query(StatusHistory.grievance_id, func.min(StatusHistory.timestamp))
                      .filter(StatusHistory.to_status.in_(CLOSED)).group_by(StatusHistory.grievance_id).all())
    per: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total": 0, "open": 0, "resolved": 0, "overdue_open": 0, "reopened": 0, "hours": []})
    for g in gs:
        t = per[g.taluka or "Unknown"]
        t["total"] += 1
        done = first_done.get(g.reference_no)
        if g.status in CLOSED or done:
            t["resolved"] += 1
            if done and g.created_at:
                hrs = (_naive(done) - _naive(g.created_at)).total_seconds() / 3600.0
                if hrs >= 0:
                    t["hours"].append(hrs)
        if g.status not in CLOSED:
            t["open"] += 1
            if g.due_date is not None and _naive(g.due_date) < now:
                t["overdue_open"] += 1
        if g.status == "DISPUTED_REOPENED":
            t["reopened"] += 1
    all_hours = [h for t in per.values() for h in t["hours"]]
    median = statistics.median(all_hours) if all_hours else None
    rows = []
    for name, t in per.items():
        avg = round(sum(t["hours"]) / len(t["hours"]), 1) if t["hours"] else None
        slow = bool(avg is not None and median and len(t["hours"]) >= 5 and avg > 1.5 * median)
        rows.append({"taluka": name, "total": t["total"], "open": t["open"], "resolved": t["resolved"],
                     "overdue_open": t["overdue_open"], "reopened": t["reopened"], "avg_resolution_hours": avg,
                     "overdue_share": round(t["overdue_open"] / t["open"], 2) if t["open"] else 0.0, "slow": slow})
    rows.sort(key=lambda r: (-int(r["slow"]), -r["overdue_open"], -r["open"]))
    return {"days": days, "district_median_hours": round(median, 1) if median else None, "talukas": rows,
            "rule": "SLOW = >= 5 resolved cases and average resolution time > 1.5x the district median"}


def nearby_cases(db: Session, g: Grievance, radius_m: int = 500, limit: int = 15, department_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Other OPEN cases close to this one, so a crew can handle them in a single trip. Never lists sensitive cases."""
    if g.latitude is None or g.longitude is None:
        return []
    dlat = radius_m / 111000.0
    dlon = radius_m / (111000.0 * max(0.2, math.cos(math.radians(g.latitude))))
    q = db.query(Grievance).filter(
        Grievance.reference_no != g.reference_no,
        Grievance.latitude.between(g.latitude - dlat, g.latitude + dlat),
        Grievance.longitude.between(g.longitude - dlon, g.longitude + dlon),
        Grievance.identity_mask.isnot(True),
        ~Grievance.status.in_(CLOSED))
    if department_id:
        if task_service.enabled():
            q = q.filter(exists().where(
                (GrievanceTask.reference_no == Grievance.reference_no)
                & (GrievanceTask.department_id == department_id)
            ))
        else:
            q = q.filter((Grievance.department_id == department_id) | (Grievance.secondary_department_id == department_id))
    names = _category_names(db)
    out = []
    for o in q.all():
        d = geo.haversine_m(g.latitude, g.longitude, o.latitude, o.longitude)
        if d <= radius_m:
            out.append({"reference_no": o.reference_no, "category": names.get(o.category_id, o.category_id), "status": o.status,
                        "priority": o.priority, "distance_m": int(round(d)), "locality": o.locality,
                        "same_category": o.category_id == g.category_id})
    out.sort(key=lambda x: (not x["same_category"], x["distance_m"]))
    return out[:limit]


def _same_hotspot_spot(a: Grievance, b: Grievance, radius_m: int) -> tuple[bool, bool]:
    """Return (matches_location, has_gps) for two grievances."""
    if a.latitude is not None and a.longitude is not None and b.latitude is not None and b.longitude is not None:
        return geo.haversine_m(a.latitude, a.longitude, b.latitude, b.longitude) <= radius_m, True
    tal_a = (a.taluka or "").strip().lower()
    tal_b = (b.taluka or "").strip().lower()
    loc_a = (a.locality or "").strip().lower()
    loc_b = (b.locality or "").strip().lower()
    return bool(loc_a and loc_a == loc_b and tal_a == tal_b), False


def recurring_hotspots(
    db: Session,
    user,
    *,
    min_episodes: int = 2,
    min_gap_days: int = 21,
    radius_m: int = 1000,
    window_days: int = 365,
) -> Dict[str, Any]:
    """Detect recurring hotspots: separate incidents over time after earlier repairs (Track T12 / Ext 6).

    Separates many reports of one incident from separate incidents separated by >= min_gap_days
    after at least one earlier resolved/closed repair. Respects department and sensitivity limits.
    """
    from app.services.clustering import is_sensitive_case

    now = _now()
    since = now - timedelta(days=window_days)
    q = staff_scope.own_cases(db.query(Grievance), user).filter(
        Grievance.created_at >= since,
        Grievance.identity_mask.isnot(True),
        Grievance.category_id.isnot(None),
    )
    rows = [g for g in q.order_by(Grievance.created_at).all() if not is_sensitive_case(g, db)]
    if not rows:
        return {"window_days": window_days, "min_gap_days": min_gap_days, "hotspots": []}

    refs = [g.reference_no for g in rows]
    inc_by_ref = {
        m.grievance_id: m.incident_id
        for m in db.query(IncidentMember).filter(
            IncidentMember.grievance_id.in_(refs),
            IncidentMember.status != "REJECTED",
        ).all()
    }
    names = _category_names(db)

    # Group by category, then cluster spatially/by locality
    by_cat: Dict[str, List[Grievance]] = defaultdict(list)
    for g in rows:
        by_cat[g.category_id].append(g)

    hotspots = []
    for cat_id, cat_rows in by_cat.items():
        remaining = list(cat_rows)
        while remaining:
            anchor = remaining[0]
            group = [anchor]
            rest = []
            gps_all = anchor.latitude is not None and anchor.longitude is not None
            for other in remaining[1:]:
                same, has_gps = _same_hotspot_spot(anchor, other, radius_m)
                if same:
                    group.append(other)
                    gps_all = gps_all and has_gps
                else:
                    rest.append(other)
            remaining = rest

            # Partition group into time-separated episodes (collapsing same incident or < min_gap_days)
            group.sort(key=lambda g: _naive(g.created_at) or now)
            episodes: List[List[Grievance]] = []
            for g in group:
                g_inc = inc_by_ref.get(g.reference_no)
                g_dt = _naive(g.created_at) or now
                if not episodes:
                    episodes.append([g])
                    continue
                prev_ep = episodes[-1]
                prev_inc = next((inc_by_ref.get(x.reference_no) for x in prev_ep if inc_by_ref.get(x.reference_no)), None)
                prev_last_dt = _naive(prev_ep[-1].created_at) or now
                prev_resolved = any(x.status in CLOSED for x in prev_ep)
                if (g_inc and prev_inc and g_inc == prev_inc) or not prev_resolved or (g_dt - prev_last_dt).days < min_gap_days:
                    prev_ep.append(g)
                else:
                    episodes.append([g])

            if len(episodes) < min_episodes:
                continue

            uncertainty = (
                "medium: inferred from GPS proximity and time-separated repairs; verify root cause on site"
                if gps_all
                else "high: matched by locality name without GPS on all reports; verify exact site"
            )
            cited = [
                {
                    "reference_no": g.reference_no,
                    "created_at": (_naive(g.created_at) or now).isoformat() + "Z",
                    "status": g.status,
                    "taluka": g.taluka,
                    "locality": g.locality,
                }
                for ep in episodes for g in ep
            ]
            hotspots.append({
                "category_id": cat_id,
                "category_name": names.get(cat_id, cat_id),
                "department_id": anchor.department_id,
                "taluka": anchor.taluka,
                "locality": anchor.locality,
                "episode_count": len(episodes),
                "report_count": len(cited),
                "cases": cited,
                "uncertainty": uncertainty,
                "proposed_action": {
                    "type": "PREVENTIVE_INSPECTION",
                    "requires_officer_review": True,
                    "summary": (
                        f"Propose preventive inspection for {names.get(cat_id, cat_id)} in "
                        f"{anchor.locality or anchor.taluka or 'area'} ({len(episodes)} separate episodes)."
                    ),
                },
            })

    hotspots.sort(key=lambda h: (-h["episode_count"], -h["report_count"]))
    return {"window_days": window_days, "min_gap_days": min_gap_days, "hotspots": hotspots}
