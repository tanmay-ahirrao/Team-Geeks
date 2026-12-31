"""Officer case view, grouped by department. It changes no case (an export adds an audit record). All access limits live in services/case_query.py."""
from datetime import date
from types import SimpleNamespace
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core import roles
from app.core.security import require_roles
from app.db.models import AuditLog, User
from app.db.session import get_db
from app.services import case_query, csv_export

router = APIRouter(prefix="/case-view")
STAFF = require_roles(*roles.CASE_STAFF)


def filters(
    department_id: Optional[str] = Query(None, max_length=50),
    area: Optional[str] = Query(None, max_length=100),
    category_id: Optional[str] = Query(None, max_length=50),
    date_from: Optional[date] = Query(None, ge=date(2000, 1, 1), le=date(2100, 1, 1)),
    date_to: Optional[date] = Query(None, ge=date(2000, 1, 1), le=date(2100, 1, 1)),
    serial: Optional[int] = Query(None, ge=1, le=2_000_000_000),
    include_closed: bool = False,
    q: Optional[str] = Query(None, max_length=200),
    user: User = Depends(STAFF),
) -> case_query.Filters:
    if user.role != roles.ADMIN and department_id and department_id != user.department_id:
        raise HTTPException(403, "You can only open your own department")
    return case_query.Filters(department_id, area, category_id, date_from, date_to, serial, include_closed, q)


@router.get("/departments")
def departments(f: case_query.Filters = Depends(filters), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return {"departments": case_query.department_counts(db, user, f)}


@router.get("/cases")
def cases(f: case_query.Filters = Depends(filters), limit: int = Query(50, ge=1, le=200),
          offset: int = Query(0, ge=0, le=1_000_000), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    return case_query.page(db, user, f, limit, offset)


@router.get("/export.csv")
def export_csv(f: case_query.Filters = Depends(filters), db: Session = Depends(get_db), user: User = Depends(STAFF)):
    """The whole filtered result, in the order of the list."""
    viewer = SimpleNamespace(id=user.id, role=user.role, department_id=user.department_id)   # survives the commit below
    found = {h.id: h for h in case_query.search(db, viewer, f).hits} if f.searching else None
    ids = list(found) if f.searching else case_query.ordered_ids(db, viewer, f)
    used = {"department": f.department_id, "category": f.category_id, "from": f.date_from, "to": f.date_to,
            "serial": f.serial, "area": "yes" if f.area else None, "closed": "yes" if f.include_closed else None,
            "search": "yes" if f.searching else None}
    db.add(AuditLog(actor=f"{user.role}:{user.username}", tool_action="export_cases_csv", affected_record="cases",
                    summary=f"{len(ids)} cases. Filters: "
                            + (", ".join(f"{k}={v}" for k, v in used.items() if v is not None) or "none")))
    db.commit()
    if not f.searching:
        return csv_export.stream(case_query.EXPORT_HEADER, ids,
                                 lambda s, chunk: case_query.export_rows(s, viewer, f, chunk), "cases.csv")

    def load(session, chunk):
        rows = case_query.export_rows(session, viewer, f, chunk)
        return {i: row + [found[i].match, found[i].reason] for i, row in rows.items()}

    return csv_export.stream(case_query.EXPORT_HEADER + ["match", "match_reason"], ids, load, "cases.csv")
