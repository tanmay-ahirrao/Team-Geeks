"""Chart figures for the Reports screen (district wide) and the staff overview (own scope). Counts only:
no text, place or person. The public figures leave out sensitive and identity-hiding cases and merge
categories under MIN_CELL cases into Other."""
from collections import Counter
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import roles
from app.api.endpoints import STAFF, _scope
from app.db.models import Category, Department, Grievance, User
from app.db.session import get_db

router = APIRouter()
MIN_CELL = 3
RESOLVED = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
COLUMNS = (Grievance.category_id, Grievance.status, Grievance.created_at, Grievance.updated_at)


def _charts(rows, names, top_n, min_cell):
    now = datetime.utcnow()
    months = []
    for back in range(11, -1, -1):
        y, m = divmod(now.year * 12 + now.month - 1 - back, 12)
        months.append(f"{y:04d}-{m + 1:02d}")
    filed, resolved, cats = Counter(), Counter(), Counter()
    for cat, status, created, updated in rows:
        if created:
            filed[created.strftime("%Y-%m")] += 1
        if status in RESOLVED and updated:
            resolved[updated.strftime("%Y-%m")] += 1
        if cat:
            cats[cat] += 1
    top = [(k, v) for k, v in cats.most_common() if v >= min_cell][:top_n]
    other = sum(cats.values()) - sum(v for _, v in top)
    out = [{"name": names.get(k, k), "count": v} for k, v in top]
    if other >= min_cell:
        out.append({"name": None, "count": other})
    return {"months": [{"month": k, "filed": filed[k], "resolved": resolved[k]} for k in months], "categories": out}


@router.get("/public/charts")
def public_charts(db: Session = Depends(get_db)):
    categories = db.query(Category).all()
    hidden = {c.category_id for c in categories if c.sensitive or c.identity_hiding}
    names = {c.category_id: c.subcategory for c in categories}
    rows = [r for r in db.query(*COLUMNS) if r[1] != "SENSITIVE_HOLD" and r[0] not in hidden]
    return _charts(rows, names, 4, MIN_CELL)


@router.get("/staff/charts")
def staff_charts(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    names = {c.category_id: c.subcategory for c in db.query(Category).all()}
    q = _scope(db.query(Grievance), user)
    out = _charts(q.with_entities(*COLUMNS), names, 5, 1)
    now = datetime.utcnow()
    departments = {d.department_id: d.department_name for d in db.query(Department).all()}
    status, urgency, sla, talukas, dept = Counter(), Counter(), Counter(), Counter(), Counter()
    for st, level, taluka, did, due in q.with_entities(Grievance.status, Grievance.priority, Grievance.taluka,
                                                       Grievance.department_id, Grievance.due_date):
        status[st or "RECEIVED"] += 1
        urgency[level or "-"] += 1
        talukas[taluka or "-"] += 1
        dept[departments.get(did, "-")] += 1
        if st not in RESOLVED and due:
            left = (due.replace(tzinfo=None) - now).total_seconds()
            sla["overdue" if left < 0 else "soon" if left < 48 * 3600 else "ontime"] += 1
    return out | {"status": status.most_common(), "urgency": sorted(urgency.items()),
                  "sla": {k: sla[k] for k in ("ontime", "soon", "overdue")},
                  "talukas": talukas.most_common(16), "departments": dept.most_common() if user.role == roles.ADMIN else []}
