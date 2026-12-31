"""Public map and open data: aggregated counts, no sign-in. 404 while PUBLIC_MAP_ENABLED is off.

Only categories, talukas, ~1 km cell centres and counts leave this module. Sensitive cases are left out,
and so is every group smaller than PUBLIC_MIN_CELL.

Periods are whole calendar months in India time. The minimum is applied to each month on its own and only the
months that pass are added up, so comparing two periods shows nothing beyond the published monthly figures.
The running month is left out unless PUBLIC_INCLUDE_CURRENT_MONTH is on.
"""
from collections import defaultdict
from datetime import datetime, time, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.agents.runtime.caseview import is_sensitive
from app.core.config import settings
from app.core.ratelimit import limit
from app.db.models import Category, Grievance
from app.db.session import get_db
from app.services import csv_export, geo
from app.services.case_query import IST
from app.services.geo_analytics import CLOSED, _cell_center
from app.services.category_flags import is_sensitive_category

PERIODS = (1, 3, 12)     # calendar months


def _enabled():
    if not settings.PUBLIC_MAP_ENABLED:
        raise HTTPException(404, "Not Found")


def _rate(request: Request):
    limit("public_data", settings.RATE_LIMIT_PUBLIC_PER_MIN)(request)


def _months(months: int = Query(3)) -> int:
    if months not in PERIODS:
        raise HTTPException(422, "months must be 1, 3 or 12")
    return months


# Order matters: a switched-off feature answers 404 before anything else is looked at.
router = APIRouter(dependencies=[Depends(_enabled), Depends(_rate)])


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _month_start(index: int) -> datetime:
    """UTC moment (naive, as stored) at which an India calendar month begins. index = year * 12 + month - 1."""
    year, month = divmod(index, 12)
    return datetime.combine(datetime(year, month + 1, 1), time.min) - IST


def _window(months: int):
    """(start, end) in UTC: the last `months` completed months, plus the running one if the flag is on."""
    today = _now() + IST
    current = today.year * 12 + today.month - 1
    end = current + 1 if settings.PUBLIC_INCLUDE_CURRENT_MONTH else current
    return _month_start(current - months), _month_start(end)


def _published(groups: Dict[tuple, list], smallest: int) -> Dict[tuple, list]:
    """Drop each (key, month) below the minimum, then add up the months that are left."""
    totals: Dict[tuple, list] = defaultdict(lambda: [0, 0])
    for (key, _month), (n, is_open) in groups.items():
        if n >= smallest:
            totals[key][0] += n
            totals[key][1] += is_open
    return totals


def left_out(g, cat) -> bool:
    """True if a complaint must not feed a map: unknown category or any sign of a sensitive case.
    Also used by the staff heat map (/analytics/heat), so the two cannot drift apart."""
    return cat is None or is_sensitive_category(g.category_id, category=cat) or is_sensitive(g, cat)


def _aggregate(db: Session, months: int) -> Dict[str, Any]:
    start, end = _window(months)
    categories = {c.category_id: c for c in db.query(Category).all()}
    # Named columns only: complaint text and other personal fields are never loaded.
    # policy_verdict is empty until a complaint has been screened, so an unscreened one is not published.
    query = (db.query(Grievance.category_id, Grievance.taluka, Grievance.latitude, Grievance.longitude,
                      Grievance.status, Grievance.policy_verdict, Grievance.identity_mask,
                      Grievance.created_at)
             .filter(Grievance.created_at >= start, Grievance.created_at < end,
                     Grievance.policy_verdict.isnot(None)))

    cells: Dict[tuple, list] = defaultdict(lambda: [0, 0])     # (key, month) -> [count, open]
    groups: Dict[tuple, list] = defaultdict(lambda: [0, 0])
    for g in query.yield_per(1000):
        cat = categories.get(g.category_id)
        if left_out(g, cat):
            continue
        is_open = int(g.status not in CLOSED)
        local = g.created_at + IST
        month = (local.year, local.month)
        # only the fixed taluka names are published, never what was typed
        hits = [groups[((g.category_id, geo.canonical_taluka(g.taluka) or "Unknown"), month)]]
        if geo.valid_coords(g.latitude, g.longitude):
            hits.append(cells[(_cell_center(g.latitude, g.longitude), month)])
        for hit in hits:
            hit[0] += 1
            hit[1] += is_open

    smallest = settings.PUBLIC_MIN_CELL
    return {
        "months": months,
        "min_cell": smallest,
        "cells": [{"lat": lat, "lon": lon, "count": n, "open": o}
                  for (lat, lon), (n, o) in sorted(_published(cells, smallest).items())],
        "rows": [{"category_id": cid, "category": categories[cid].category, "taluka": taluka, "count": n, "open": o}
                 for (cid, taluka), (n, o) in sorted(_published(groups, smallest).items())],
    }


def _attachment(months: int, ext: str) -> Dict[str, str]:
    return {"Content-Disposition": f"attachment; filename=open-data-{months}m.{ext}"}


@router.get("/public/map")
def public_map(months: int = Depends(_months), db: Session = Depends(get_db)):
    return _aggregate(db, months)


@router.get("/public/open-data.json")
def open_data_json(months: int = Depends(_months), db: Session = Depends(get_db)):
    return JSONResponse(_aggregate(db, months), headers=_attachment(months, "json"))


@router.get("/public/open-data.csv")
def open_data_csv(months: int = Depends(_months), db: Session = Depends(get_db)):
    columns = ["category_id", "category", "taluka", "count", "open"]
    rows = [[r[c] for c in columns] for r in _aggregate(db, months)["rows"]]
    # BOM so Excel reads Marathi and Hindi; _lines applies the formula guard to every cell
    return Response("\ufeff" + csv_export._lines([columns, *rows]), media_type="text/csv; charset=utf-8",
                    headers=_attachment(months, "csv"))
