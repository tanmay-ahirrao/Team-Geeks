"""Approval workflow (PRD v6 Track 6): juniors request, seniors or admin decide."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core import roles
from app.db.models import ApprovalRequest, AuditLog, Department, Grievance, Notification, User
from app.services import attention, tasks as task_service, two_department
from app.services.autonomy import resolve_approval_request
from app.services.field_work import notify_officers

TYPES = ("reroute_department", "extend_sla", "add_department")
PENDING = "PENDING_APPROVAL"
CAP_DAYS = 14                       # from filing, for every role
REMIND_HOURS, ADMIN_HOURS = 24, 48
_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive(value):
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _due(db, g):
    rows = task_service.get_tasks(db, g.reference_no) if task_service.enabled() else []
    return _naive(task_service.effective_due_date(rows, g.due_date) if rows else g.due_date)


def _departments(db, g):
    if task_service.enabled():
        return {t.department_id for t in task_service.get_tasks(db, g.reference_no)
                if t.department_id and t.status not in task_service.CANCELLED_STATUSES}
    return {d for d in (g.department_id, g.secondary_department_id) if d}


def current_value(db, g, action):
    """What the request would change, as text. Used to show the old value and to spot outdated requests."""
    if action == "reroute_department":
        return g.department_id or ""
    if action == "add_department":
        return ",".join(sorted(_departments(db, g)))
    due = _due(db, g)
    return due.isoformat(timespec="seconds") if due else ""


def _check(db, g, action, value):
    """Validate the requested value. Returns the payload keys that resolve_approval_request reads."""
    if action == "extend_sla":
        try:
            days = int(value)
        except (TypeError, ValueError):
            raise HTTPException(422, "Give the change as a whole number of days.")
        if days == 0 or abs(days) > CAP_DAYS:
            raise HTTPException(422, "Days must be between -14 and 14, and not zero.")
        new_due = (_due(db, g) or _now()) + timedelta(days=days)
        if new_due <= _now():
            raise HTTPException(409, "The new deadline would be in the past.")
        if new_due > (_naive(g.created_at) or _now()) + timedelta(days=CAP_DAYS):
            raise HTTPException(409, "The deadline cannot be more than 14 days after filing.")
        return {"extra_days": days, "new_value": new_due.isoformat(timespec="seconds")}
    dept = str(value or "").strip()
    if not db.get(Department, dept):
        raise HTTPException(422, "Unknown department.")
    taken = {g.department_id} if action == "reroute_department" else _departments(db, g)
    if dept in taken:
        raise HTTPException(409, "The complaint already has that department.")
    if action == "add_department" and not task_service.enabled() and g.secondary_department_id:
        raise HTTPException(409, "The complaint already has two departments.")
    return {"target_department_id": dept, "new_value": dept}


def _tell(db, username, ref, key, message):
    if not db.query(Notification.id).filter(Notification.idempotency_key == key[:120]).first():
        db.add(Notification(grievance_id=ref, channel="IN_APP", recipient=username[:100],
                            message=message, status="DELIVERED", idempotency_key=key[:120]))


def create(db, user, g, action, value, reason, apply_now=True):
    """Queue a request. A senior's or admin's own request is applied at once when apply_now is set."""
    if action not in TYPES:
        raise HTTPException(422, "Unknown request type.")
    from app.services import appeals
    appeals.guard(db, user, g.reference_no)
    reason = (reason or "").strip()
    if not reason:
        raise HTTPException(422, "A reason is required.")
    if g.status in _DONE:
        raise HTTPException(409, "This complaint is already resolved.")
    if action == "reroute_department":
        two_department.require_primary(db, user, g)
    junior_transfer = user.role == roles.JUNIOR and action == "reroute_department"
    if junior_transfer and attention.is_open(db, g.reference_no, attention.BOUNCING):
        raise HTTPException(409, "This complaint keeps moving. A senior officer must decide its department.")
    existing = db.query(ApprovalRequest).filter(
        ApprovalRequest.grievance_id == g.reference_no, ApprovalRequest.action_type == action,
        ApprovalRequest.status == PENDING).first()
    if existing:
        return {"status": "ALREADY_PENDING", "approval_id": existing.id}
    payload = {"old_value": current_value(db, g, action), **_check(db, g, action, value)}
    req = ApprovalRequest(grievance_id=g.reference_no, action_type=action, payload_json=json.dumps(payload),
                          reason=reason, status=PENDING, requested_by=f"{user.role}:{user.username}"[:80],
                          approver_id=user.reports_to if user.role == roles.JUNIOR else user.id)
    db.add(req)
    db.flush()
    if action == "reroute_department":                 # routing feedback, confirmed or rejected on decision
        from app.api.quality import record_correction
        record_correction(db, g, "DEPARTMENT", g.department_id, payload["target_department_id"],
                          req.requested_by, reason, approval_id=req.id)
    db.add(AuditLog(actor=req.requested_by, tool_action=f"queue_approval:{action}",
                    affected_record=g.reference_no, summary=f"Request #{req.id}: {reason}"))
    if junior_transfer and db.query(ApprovalRequest.id).filter(
            ApprovalRequest.grievance_id == g.reference_no, ApprovalRequest.action_type == action,
            ApprovalRequest.status == "REJECTED").first():
        attention.raise_flag(db, g, attention.BOUNCING, (payload["target_department_id"],), reopen=True)
    if user.role == roles.JUNIOR:
        senior = db.get(User, user.reports_to) if user.reports_to else None
        if senior and senior.is_active:
            _tell(db, senior.username, g.reference_no, f"apprnew:{req.id}",
                  f"Approval needed for case {g.reference_no}.")
    elif apply_now:
        done = decide(db, user, req.id, True, reason)
        if done.status == "APPROVED":
            from app.api.quality import mark_correction_outcome
            mark_correction_outcome(db, req.id, True)
            db.commit()
        return {"status": done.status, "approval_id": req.id}
    db.commit()
    return {"status": PENDING, "approval_id": req.id}


def decide(db, user, approval_id, approve, note=None, value=None):
    """Decide and apply in one transaction. Returns the request, or None if it is no longer pending."""
    req = (db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id)
           .with_for_update().first())
    if req is None or req.status != PENDING:
        return None
    note = (note or "").strip()
    if not approve and not note:
        raise HTTPException(422, "A reason is required to reject.")
    actor = f"{user.role}:{user.username}"
    g = db.query(Grievance).filter(Grievance.reference_no == req.grievance_id).first()
    payload = json.loads(req.payload_json or "{}")

    if approve and g is not None and req.action_type in TYPES:
        old = payload.get("old_value")          # absent on requests queued by the AI
        if g.status in _DONE or (old is not None and old != current_value(db, g, req.action_type)):
            req.status, req.reviewed_by, req.reviewed_at = "OUTDATED", actor, _now()
            req.decided_at, req.decision_note = _now(), "The complaint changed after this request."
            db.add(AuditLog(actor=actor, tool_action="approval_outdated", affected_record=req.grievance_id,
                            summary=f"Request #{req.id} was outdated; nothing applied."))
            db.commit()
            return req
        if value is None or str(value).strip() == "":
            value = payload.get("extra_days" if req.action_type == "extend_sla" else "target_department_id")
        payload.update(_check(db, g, req.action_type, value))
        req.payload_json = json.dumps(payload)
        if req.action_type == "add_department":
            _add_department(db, g, payload["target_department_id"], actor, req.reason, payload.get("category_id"))
        if req.action_type == "reroute_department":     # the approver may have chosen another department
            from app.db.models import OfficerCorrection
            db.query(OfficerCorrection).filter(OfficerCorrection.approval_id == req.id).update(
                {"corrected_value": payload["target_department_id"]}, synchronize_session=False)

    req.approver_id, req.decision_note, req.decided_at = user.id, note or None, _now()
    who = (req.requested_by or "").split(":", 1)
    if len(who) == 2 and who[1] != user.username:
        _tell(db, who[1], req.grievance_id, f"apprdone:{req.id}",
              f"Your request for case {req.grievance_id} was {'approved' if approve else 'rejected'}.")
    done = resolve_approval_request(req.id, approve, actor, db)        # applies and commits
    if approve and done is not None and done.action_type == "reroute_department":
        from app.services import rerouting
        rerouting.assign_now(db)
    return done


def _add_department(db, g, department_id, actor, reason, category_id=None):
    if task_service.enabled():
        rows = [t for t in task_service.get_tasks(db, g.reference_no)
                if t.status not in task_service.CANCELLED_STATUSES]
        if not rows:
            raise HTTPException(409, "This complaint has no task to share.")
        try:
            primary = next((t for t in rows if t.department_id == g.department_id), rows[0])
            task_service.share_task(db, primary, target_department_id=department_id, category_id=category_id,
                                    actor=actor, reason=reason[:200])
        except ValueError as err:
            raise HTTPException(409, f"The department could not be added: {err}")
    if not g.secondary_department_id:
        g.secondary_department_id = department_id
    db.add(AuditLog(actor=actor, tool_action="add_department", affected_record=g.reference_no,
                    summary=f"Added department {department_id}: {reason}"))
    db.flush()
    notify_officers(db, g.reference_no, department_id, f"added:{department_id}:{g.reference_no}",
                    f"Your department was added to case {g.reference_no}.")


def withdraw(db, user, approval_id):
    req = (db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id)
           .with_for_update().first())
    if req is None or req.requested_by != f"{user.role}:{user.username}"[:80]:
        raise HTTPException(404, "Request not found")
    if req.status != PENDING:
        raise HTTPException(409, "This request has already been decided.")
    req.status, req.decided_at = "WITHDRAWN", _now()
    senior = db.get(User, req.approver_id) if req.approver_id else None
    if senior and senior.is_active and senior.id != user.id:
        _tell(db, senior.username, req.grievance_id, f"apprgone:{req.id}",
              f"A request on case {req.grievance_id} was withdrawn.")
    db.add(AuditLog(actor=req.requested_by, tool_action="withdraw_approval",
                    affected_record=req.grievance_id, summary=f"Request #{req.id} withdrawn."))
    db.commit()
    return req


def remind(db):
    """24 hours pending: remind the senior. 48 hours: tell the admins. Once each; the deadline keeps running."""
    late = db.query(ApprovalRequest).filter(
        ApprovalRequest.status == PENDING,
        ApprovalRequest.created_at <= _now() - timedelta(hours=REMIND_HOURS)).all()
    if not late:
        return
    admins = db.query(User).filter(User.role == roles.ADMIN, User.is_active.is_(True)).all()
    for req in late:
        g = db.query(Grievance).filter(Grievance.reference_no == req.grievance_id).first()
        if g is None:
            continue
        message = f"A request on case {g.reference_no} has waited over 24 hours."
        senior = db.get(User, req.approver_id) if req.approver_id else None
        if senior and senior.is_active:
            _tell(db, senior.username, g.reference_no, f"appr24:{req.id}", message)
        else:
            notify_officers(db, g.reference_no, g.department_id or "D020", f"appr24:{req.id}",
                            message, to="senior")
        if _naive(req.created_at) <= _now() - timedelta(hours=ADMIN_HOURS):
            for admin in admins:
                _tell(db, admin.username, g.reference_no, f"appr48:{req.id}:{admin.id}",
                      f"A request on case {g.reference_no} has waited over 48 hours.")
    db.commit()
