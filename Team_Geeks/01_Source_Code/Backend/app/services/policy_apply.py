"""Apply active policy versions to intake and open tasks, and support manual deadline overrides (Track T6)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    AuditLog, Category, Department, FieldTask, Grievance, GrievanceTask,
    Incident, IncidentMember, WorkOrder,
)
from app.services import policy_store, tasks as task_service

CLOSED_COMPLAINT_STATUSES = frozenset({"RESOLVED", "CITIZEN_SATISFIED", "CLOSED"})


def enabled() -> bool:
    return bool(settings.POLICY_APPLY_ENABLED)


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo is not None else dt


def _duty_officer_for_dept(db: Session, department_id: str, snapshot: Optional[Dict[str, list]] = None) -> str:
    if snapshot:
        for row in snapshot.get(policy_store.CATEGORIES, []):
            if row.get("responsible_department_id") == department_id and row.get("default_assignee"):
                return row["default_assignee"]
    cat = db.query(Category).filter(Category.responsible_department_id == department_id).first()
    if cat and cat.default_assignee:
        return cat.default_assignee
    dept = db.get(Department, department_id)
    if dept and dept.department_name:
        return f"{dept.department_name} - Duty Officer"
    return "Duty Officer"


def resolve_rule(
    db: Session,
    category_id: Optional[str],
    taluka: Optional[str],
    *,
    snapshot: Optional[Dict[str, list]] = None,
) -> Dict[str, Any]:
    """Return effective {department_id, sla_days, duty_officer, require_review, human_review, local_rule_matched}."""
    snap = snapshot if snapshot is not None else policy_store.active_snapshot(db)
    cat = db.get(Category, category_id) if category_id else None
    dept_id = cat.responsible_department_id if cat else None
    sla_days = int(cat.sla_days or 7) if cat else 7
    duty_officer = cat.default_assignee if (cat and cat.default_assignee) else (
        _duty_officer_for_dept(db, dept_id, snap) if dept_id else None
    )
    sensitive = bool(cat.sensitive) if cat else False
    identity_hiding = bool(cat.identity_hiding) if cat else False
    auto_allowed = bool(cat.auto_resolution_allowed) if cat else False

    matched_rule = None
    if snap and category_id and taluka:
        for r in snap.get(policy_store.RULES, []):
            if r.get("category_id") == category_id and r.get("taluka") == taluka:
                matched_rule = r
                break

    local_require_review = False
    if matched_rule is not None:
        dept_id = matched_rule["department_id"]
        sla_days = int(matched_rule["sla_days"])
        local_require_review = matched_rule.get("require_review") == "True"
        duty_officer = _duty_officer_for_dept(db, dept_id, snap)

    human_review = sensitive or identity_hiding or (not auto_allowed) or local_require_review
    return {
        "department_id": dept_id,
        "sla_days": sla_days,
        "duty_officer": duty_officer,
        "require_review": local_require_review,
        "human_review": human_review,
        "sensitive": sensitive,
        "identity_hiding": identity_hiding,
        "protected": sensitive or identity_hiding or (not auto_allowed),
        "local_rule_matched": matched_rule is not None,
    }


def _mask_newly_sensitive_case(db: Session, g: Grievance, *, sensitive: bool, actor: str, version_label: str) -> bool:
    """Mask an existing case when its category becomes sensitive or identity-hiding (Track T7)."""
    from app.services.clustering import recount_incident
    from app.services.token_service import release_incident_token

    changed = False
    if not g.identity_mask:
        g.identity_mask = True
        changed = True
    if sensitive:
        if g.status not in CLOSED_COMPLAINT_STATUSES and g.status != "SENSITIVE_HOLD":
            g.status = "SENSITIVE_HOLD"
            changed = True
        if g.policy_verdict != "SENSITIVE_HOLD":
            g.policy_verdict = "SENSITIVE_HOLD"
            changed = True
        if not g.needs_review:
            g.needs_review = True
            changed = True

    # Hide from field workers
    for ft in db.query(FieldTask).filter(FieldTask.reference_no == g.reference_no, FieldTask.status != "CLOSED").all():
        ft.status = "CLOSED"
        changed = True

    # Remove from duplicate suggestions and shared tokens
    touched_incidents = set()
    for m in db.query(IncidentMember).filter(
        IncidentMember.grievance_id == g.reference_no,
        IncidentMember.status != "REJECTED",
    ).all():
        m.status = "REJECTED"
        touched_incidents.add(m.incident_id)
        changed = True

    # Also release any other cases sharing this case's incident token if it was the root
    for inc in db.query(Incident).filter(Incident.root_grievance_id == g.reference_no).all():
        touched_incidents.add(inc.id)
        for m in db.query(IncidentMember).filter(
            IncidentMember.incident_id == inc.id,
            IncidentMember.status != "REJECTED",
        ).all():
            m.status = "REJECTED"
            other_g = db.query(Grievance).filter(Grievance.reference_no == m.grievance_id).first()
            if other_g:
                release_incident_token(other_g, db)
            changed = True

    for inc_id in touched_incidents:
        inc = db.get(Incident, inc_id)
        if inc:
            recount_incident(db, inc)

    if release_incident_token(g, db):
        changed = True

    if changed:
        db.add(AuditLog(
            actor=actor,
            tool_action="mask_newly_sensitive_case",
            affected_record=g.reference_no,
            summary=f"Masked case under policy {version_label} (newly sensitive/identity_hiding)",
        ))
    return changed


def _update_work_order(
    db: Session,
    ref_no: str,
    old_dept: Optional[str],
    new_dept: Optional[str],
    assignee: Optional[str],
    due_dt: Optional[datetime],
) -> None:
    """Update an existing WorkOrder in place when policy changes department or deadline; never create a second one."""
    if not new_dept:
        return
    wo = (
        db.query(WorkOrder).filter(WorkOrder.grievance_id == ref_no, WorkOrder.department_id == old_dept).first()
        if old_dept else None
    )
    if wo is None:
        wo = db.query(WorkOrder).filter(WorkOrder.grievance_id == ref_no, WorkOrder.department_id == new_dept).first()
    if wo is None:
        return

    dept = db.get(Department, new_dept)
    wo.department_id = new_dept
    if assignee:
        wo.assignee = assignee
    if dept and dept.mock_webhook_id:
        wo.mock_webhook_id = dept.mock_webhook_id
    try:
        payload = json.loads(wo.payload) if wo.payload else {}
    except ValueError:
        payload = {}
    payload["department"] = dept.department_name if dept else new_dept
    if assignee:
        payload["assignee"] = assignee
    if due_dt:
        payload["due_date"] = due_dt.strftime("%Y-%m-%d")
    wo.payload = json.dumps(payload, ensure_ascii=False)


def apply_to_open_cases(
    db: Session,
    snapshot: Dict[str, list],
    *,
    actor: str,
    version_label: str,
) -> Dict[str, int]:
    """Re-evaluate all open tasks (including overdue ones) under the newly activated snapshot."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = (
        db.query(GrievanceTask, Grievance)
        .join(Grievance, Grievance.reference_no == GrievanceTask.reference_no)
        .filter(
            GrievanceTask.status.notin_(list(task_service.DONE_STATUSES | task_service.CANCELLED_STATUSES)),
            Grievance.status.notin_(list(CLOSED_COMPLAINT_STATUSES)),
        )
        .order_by(GrievanceTask.id)
        .all()
    )

    updated_tasks = 0
    flagged_overrides = 0
    masked_cases = 0
    touched_refs = set()
    newly_sensitive_refs: Dict[str, bool] = {}

    for task, g in rows:
        cat_id = task.category_id or g.category_id
        if not cat_id:
            continue
        rule = resolve_rule(db, cat_id, g.taluka, snapshot=snapshot)
        if settings.POLICY_FIELDS_ENABLED and (rule["sensitive"] or rule["identity_hiding"]):
            newly_sensitive_refs[g.reference_no] = newly_sensitive_refs.get(g.reference_no, False) or rule["sensitive"]
        old_dept = task.department_id
        new_dept = rule["department_id"]
        created = _naive(g.created_at) or now
        new_due = created + timedelta(days=rule["sla_days"])

        updates: Dict[str, Any] = {}
        if new_dept and new_dept != old_dept:
            dup = db.query(GrievanceTask.id).filter(
                GrievanceTask.reference_no == task.reference_no,
                GrievanceTask.category_id == task.category_id,
                GrievanceTask.department_id == new_dept,
                GrievanceTask.id != task.id,
            ).first()
            if not dup:
                updates["department_id"] = new_dept
                updates["assignee"] = rule["duty_officer"]
        elif not task.assignee and rule["duty_officer"]:
            updates["assignee"] = rule["duty_officer"]

        if getattr(task, "deadline_overridden", False):
            if _naive(task.due_date) != new_due:
                task.deadline_override_flagged = True
                flagged_overrides += 1
        else:
            if _naive(task.due_date) != new_due:
                updates["due_date"] = new_due

        if updates:
            task_service.update_task_fields(
                db, task, actor=actor, reason=f"policy {version_label} activated", **updates
            )
            updated_tasks += 1

        eff_due = task.due_date or new_due
        _update_work_order(db, g.reference_no, old_dept, new_dept or old_dept, task.assignee, eff_due)

        # require_review=True adds review; False removes nothing.
        if rule["human_review"]:
            g.needs_review = True
            if g.policy_verdict == "AUTO_HANDLE":
                g.policy_verdict = "HUMAN_REVIEW"

        touched_refs.add(g.reference_no)

    for ref_no, is_sens in newly_sensitive_refs.items():
        g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
        if g and _mask_newly_sensitive_case(db, g, sensitive=is_sens, actor=actor, version_label=version_label):
            masked_cases += 1

    for ref_no in touched_refs:
        g = db.query(Grievance).filter(Grievance.reference_no == ref_no).first()
        if not g:
            continue
        trows = task_service.get_tasks(db, ref_no)
        if trows:
            if len(trows) == 1:
                g.department_id = trows[0].department_id
                g.assigned_to = trows[0].assignee
                if g.status == "SENSITIVE_HOLD" and trows[0].status not in task_service.DONE_STATUSES:
                    trows[0].status = "SENSITIVE_HOLD"
            task_service.sync_complaint_due_date(db, g)

    db.flush()
    return {
        "tasks_updated": updated_tasks,
        "overrides_flagged": flagged_overrides,
        "masked_cases": masked_cases,
        "cases_touched": len(touched_refs),
    }


def override_deadline(
    db: Session,
    task: GrievanceTask,
    *,
    new_due_date: datetime,
    reason: str,
    actor: str,
) -> GrievanceTask:
    """Admin/Supervisor manual deadline override with reason; old date stays in history."""
    clean_due = _naive(new_due_date)
    old_due = _naive(task.due_date)
    from fastapi import HTTPException
    filed = db.query(Grievance.created_at).filter(Grievance.reference_no == task.reference_no).scalar()
    if clean_due <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(409, "The new deadline would be in the past.")
    if filed and clean_due > _naive(filed) + timedelta(days=14):
        raise HTTPException(409, "The deadline cannot be more than 14 days after filing.")
    task.deadline_overridden = True
    task.deadline_override_flagged = False
    if old_due != clean_due:
        task_service.update_task_fields(db, task, actor=actor, reason=reason, due_date=clean_due)
    else:
        task_service.record_history(
            db, task, actor=actor, field="due_date",
            from_value=old_due, to_value=clean_due, reason=reason,
        )
    g = db.query(Grievance).filter(Grievance.reference_no == task.reference_no).first()
    if g:
        task_service.sync_complaint_due_date(db, g)
    db.add(AuditLog(
        actor=actor,
        tool_action="override_deadline",
        affected_record=task.reference_no,
        summary=f"Overrode task #{task.id} deadline {old_due} -> {clean_due}: {reason}",
    ))
    db.flush()
    return task
