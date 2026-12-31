"""Senior review and undo of duplicate merges (PRD v6 Track 9).

A merge only links complaints: it does not change their owner, state, deadline or worker. Undo therefore
removes the link and leaves those four as they are now, so work done since the merge is not overwritten.
"""
from datetime import datetime, timezone

from app.core import roles
from app.db.models import AuditLog, Grievance, GrievanceTask, Incident, IncidentMember, StatusHistory, User
from app.services import lifecycle, staff_scope
from app.services import tasks as task_service
from app.services.autonomy import notify_status_change
from app.services.clustering import is_approved_member, undo_approval
from app.services.token_service import release_incident_token

_DONE = ("RESOLVED",) + lifecycle.CLOSED


def _case(db, ref):
    return db.query(Grievance).filter(Grievance.reference_no == ref).first()


def merged_children(db, incident):
    """Linked complaints of a confirmed group, without the parent."""
    if incident.status != "CONFIRMED":
        return []
    rows = (db.query(IncidentMember).filter(IncidentMember.incident_id == incident.id)
            .order_by(IncidentMember.id).all())
    return [m for m in rows if m.grievance_id != incident.root_grievance_id and is_approved_member(m)]


def list_merges(db, user, limit=100):
    """Every merge a senior may review: made by their juniors, or wholly inside their departments."""
    juniors = set()
    if user.role == roles.SENIOR:
        juniors = {u for (u,) in db.query(User.username).filter(
            User.reports_to == user.id, User.role == roles.JUNIOR)}
    out = []
    query = db.query(Incident).filter(Incident.status == "CONFIRMED").order_by(Incident.created_at.desc())
    for inc in query.yield_per(100):
        children = merged_children(db, inc)
        if not children:
            continue
        whole = staff_scope.group_is_own(db, user, inc.id)
        if not whole and not any(m.confirmed_by in juniors for m in children):
            continue
        refs = [inc.root_grievance_id] + [m.grievance_id for m in children]
        visible = set(refs) if user.role == roles.ADMIN else staff_scope.allowed_refs(db, user, refs)
        out.append({
            "incident_id": inc.id,
            "parent": inc.root_grievance_id if inc.root_grievance_id in visible else None,
            "can_undo": whole,
            "members": [{"member_id": m.id, "grievance_id": m.grievance_id, "similarity": m.similarity,
                         "merged_by": m.confirmed_by,
                         "merged_at": m.confirmed_at.isoformat() if m.confirmed_at else None}
                        for m in children if m.grievance_id in visible],
        })
        if len(out) >= limit:
            break
    return out


def _resolved_after(db, ref, since):
    """True if the complaint was resolved after it was merged."""
    last = (db.query(StatusHistory.timestamp)
            .filter(StatusHistory.grievance_id == ref, StatusHistory.to_status == "RESOLVED",
                    StatusHistory.from_status != "RESOLVED")
            .order_by(StatusHistory.timestamp.desc()).first())
    if last is None or since is None:
        return False
    return last[0].replace(tzinfo=None) >= since.replace(tzinfo=None)


def _reopen(db, g, actor, note):
    """RESOLVED back to IN_PROGRESS. Owner, deadline and worker are not touched."""
    old = g.status
    if task_service.enabled():
        rows = db.query(GrievanceTask).filter(GrievanceTask.reference_no == g.reference_no).all()
        for t in rows:
            if t.status in task_service.DONE_STATUSES:
                task_service.update_task_fields(db, t, actor=actor, reason=note[:200], status="IN_PROGRESS")
    lifecycle.transition(db, g, "IN_PROGRESS", old=old, actor=actor, note=note)
    notify_status_change(g, "IN_PROGRESS", db)


def undo(db, incident, members, actor, reason):
    """Remove the given children from the group in one transaction. The caller commits."""
    from app.agents.duplicate.service import on_member_decided

    root = _case(db, incident.root_grievance_id)
    group_resolved = root is not None and root.status in _DONE
    merge_times = [m.confirmed_at for m in merged_children(db, incident) if m.confirmed_at]
    first_merge = min(merge_times) if merge_times else None
    removed, reopened, still_closed = [], [], []

    for m in members:
        since = m.confirmed_at or first_merge
        ref = m.grievance_id
        m.status = "REJECTED"
        m.raise_on_confirm = False
        m.confirmed_by = actor
        m.confirmed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        g = _case(db, ref)
        if g is not None:
            release_incident_token(g, db)
        on_member_decided(db, m, confirmed=False)
        undo_approval(db, incident, ref, actor)
        db.add(AuditLog(actor=actor, tool_action="undo_merge", affected_record=ref,
                        summary=f"Removed from Incident #{incident.id}. Reason: {reason}"))
        removed.append(ref)
        if g is None or not group_resolved:
            continue
        if g.status == "RESOLVED" and _resolved_after(db, ref, since):
            _reopen(db, g, actor, f"Merge undone: {reason}")
            reopened.append(ref)
        elif g.status in lifecycle.CLOSED:
            still_closed.append(ref)
    return {"incident_id": incident.id, "removed": removed, "reopened": reopened,
            "still_closed": still_closed}
