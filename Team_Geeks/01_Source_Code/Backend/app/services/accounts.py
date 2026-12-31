"""Rules for staff accounts and the junior -> senior reporting line. Used by the admin user routes.

Holds after every admin change: an active JUNIOR created or edited here has one department and an active SENIOR, and
reports_to never points anywhere else. Accounts converted by the migration may have no senior yet; they keep working,
and any change to their place in the hierarchy has to supply one.
"""
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import roles
from app.db.models import AuditLog, Department, User


def _require_active_senior(db: Session, senior_id: Optional[int]) -> None:
    if senior_id is None:
        raise HTTPException(422, "A junior must report to a senior")
    # the row lock makes "disable this senior" and "give this senior a junior" wait for each other on Postgres
    senior = db.get(User, senior_id, with_for_update=True, populate_existing=True)
    if senior is None or senior.role != roles.SENIOR or not senior.is_active:
        raise HTTPException(422, "reports_to must be an active senior")


def _require_department(db: Session, department_id: Optional[str]) -> None:
    if not department_id:
        raise HTTPException(422, "This role needs a department")
    if not db.get(Department, department_id):
        raise HTTPException(422, "Unknown department")


def check_new_account(db: Session, role: str, department_id: Optional[str], reports_to: Optional[int]) -> None:
    if role not in roles.ROLES:
        raise HTTPException(422, f"Role must be one of {', '.join(roles.ROLES)}")
    if role in roles.DEPARTMENT_BOUND:
        _require_department(db, department_id)
    elif role == roles.SENIOR and department_id:
        raise HTTPException(422, "A senior has no department of their own")
    elif department_id and not db.get(Department, department_id):
        raise HTTPException(422, "Unknown department")
    if role == roles.JUNIOR:
        _require_active_senior(db, reports_to)
    elif reports_to is not None:
        raise HTTPException(422, "Only a junior reports to a senior")


def apply_update(db: Session, u: User, *, admin_name: str, role: Optional[str], department_id: Optional[str],
                 reports_to: Optional[int], is_active: Optional[bool]) -> List[str]:
    """Validates, then changes role, department, senior and active flag. None means "leave as it is".
    Returns one "field: old -> new" line per change, for the audit log."""
    if role is not None and role not in roles.ROLES:
        raise HTTPException(422, "Invalid role")
    new_role = role or u.role
    new_active = u.is_active if is_active is None else is_active
    new_dept = u.department_id if department_id is None else (department_id or None)
    new_senior = u.reports_to if reports_to is None else reports_to
    changing_role = new_role != u.role
    reactivating = new_active and not u.is_active

    leaving_senior = u.role == roles.SENIOR and (new_role != roles.SENIOR or (u.is_active and not new_active))
    if leaving_senior:
        db.get(User, u.id, with_for_update=True, populate_existing=True)
        n = db.query(User).filter(User.reports_to == u.id, User.role == roles.JUNIOR, User.is_active.is_(True)).count()
        if n:
            raise HTTPException(409, f"This senior still has {n} active junior(s). Move them to another senior first.")

    if new_role == roles.SENIOR:
        if department_id:
            raise HTTPException(422, "A senior has no department of their own")
        if changing_role:
            new_dept = None
    elif department_id and not db.get(Department, department_id):
        raise HTTPException(422, "Unknown department")

    if new_role == roles.JUNIOR:
        if changing_role or department_id is not None or reports_to is not None or reactivating:
            _require_department(db, new_dept)
            _require_active_senior(db, new_senior)
    else:
        if reports_to is not None:
            raise HTTPException(422, "Only a junior reports to a senior")
        new_senior = None
        if new_role == roles.WORKER and (changing_role or department_id is not None):
            _require_department(db, new_dept)

    changes = []
    for field, value in (("role", new_role), ("department_id", new_dept), ("reports_to", new_senior),
                         ("is_active", new_active)):
        old = getattr(u, field)
        if old != value:
            changes.append(f"{field}: {old} -> {value}")
            setattr(u, field, value)

    if leaving_senior:          # only disabled juniors are left; do not leave them pointing at a non-senior
        for j in db.query(User).filter(User.reports_to == u.id).all():
            j.reports_to = None
            db.add(AuditLog(actor=f"ADMIN:{admin_name}", tool_action="update_user", affected_record=j.username,
                            summary=f"reports_to: {u.id} -> None (senior '{u.username}' disabled or role changed)"))
    return changes
