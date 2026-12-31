"""PRD v6 Track 13: role dashboards, the in-app inbox and the account tree.

Every query goes through staff_scope, so a dashboard can never count a case its viewer cannot open.
Only plain columns are loaded: no complaint text is read or returned here.
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core import roles
from app.db.models import (ApprovalRequest, AuditLog, Department, FieldTask, Grievance, GrievanceTask,
                           Notification, StatusHistory, User, WorkerFlag)
from app.services import appeals, attention, merge_undo, staff_scope
from app.services import tasks as task_service

DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
OPEN_JOBS = ("ASSIGNED", "STARTED", "DONE", "SENT_BACK")
LOCAL = timedelta(hours=5, minutes=30)      # "due today" means today in India
HIDDEN_NOTE = "A case you were following is no longer in your view."


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _naive(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value is not None and value.tzinfo else value


def _cases(db, user, departments=None):
    """One dict per visible complaint and department. With departments, a task's own status and deadline count."""
    q = db.query(Grievance.reference_no, Grievance.status, Grievance.due_date, Grievance.created_at,
                 Grievance.department_id)
    rows = staff_scope.own_cases(q, user).all()
    refs = [r[0] for r in rows]
    tasks, jobs = {}, {}
    for start in range(0, len(refs), 500):
        part = refs[start:start + 500]
        if task_service.enabled():
            for t in db.query(GrievanceTask).filter(GrievanceTask.reference_no.in_(part)):
                if t.status not in task_service.CANCELLED_STATUSES:
                    tasks.setdefault(t.reference_no, []).append(t)
        for j in db.query(FieldTask).filter(FieldTask.reference_no.in_(part)):
            jobs.setdefault(j.reference_no, []).append(j)

    out = []
    for ref, status, due, created, dept in rows:
        own = [t for t in tasks.get(ref, []) if departments is not None and t.department_id in departments]
        for t in own or [None]:
            done = status in DONE or (t is not None and t.status in task_service.DONE_STATUSES)
            mine = [j for j in jobs.get(ref, [])
                    if (t is None or j.task_id in (t.id, None))]
            states = {j.status for j in mine}
            out.append({"ref": ref, "status": status, "done": done, "created": _naive(created),
                        "department_id": t.department_id if t is not None else dept,
                        "due": _naive(t.due_date if t is not None and t.due_date else due),
                        "stage": ("resolved" if done else "awaiting" if "DONE" in states
                                  else "assigned" if states & set(OPEN_JOBS) else "new")})
    return out


def _overdue(c, now):
    # a case under escalation review runs on the review deadline, shown under Escalations
    return not c["done"] and c["status"] != "DISPUTED_REOPENED" and c["due"] is not None and c["due"] < now


def _counts(cases):
    now = _now()
    today = (now + LOCAL).date()
    refs = lambda test: len({c["ref"] for c in cases if test(c)})
    return {"new": refs(lambda c: c["stage"] == "new"),
            "assigned": refs(lambda c: c["stage"] == "assigned"),
            "awaiting": refs(lambda c: c["stage"] == "awaiting"),
            "due_today": refs(lambda c: not c["done"] and c["due"] is not None and (c["due"] + LOCAL).date() == today),
            "overdue": refs(lambda c: _overdue(c, now)),
            "resolved": refs(lambda c: c["done"])}


def _pending_work(cases, limit=15):
    """What to open first: proof to verify, then overdue, then new, each by deadline."""
    now = _now()
    open_ = [c for c in cases if not c["done"]]
    open_.sort(key=lambda c: (0 if c["stage"] == "awaiting" else 1 if _overdue(c, now) else
                              2 if c["stage"] == "new" else 3, c["due"] or datetime.max))
    out, seen = [], set()
    for c in open_:
        if c["ref"] in seen:
            continue
        seen.add(c["ref"])
        out.append({"reference_no": c["ref"], "stage": c["stage"], "department_id": c["department_id"],
                    "overdue": _overdue(c, now), "due": c["due"].isoformat() + "Z" if c["due"] else None})
        if len(out) >= limit:
            break
    return out


def _worker_load(db, departments):
    workers = (db.query(User).filter(User.role == roles.WORKER, User.is_active.is_(True),
                                     User.department_id.in_(list(departments))).order_by(User.full_name).all())
    ids = [w.id for w in workers]
    load = {i: [0, 0, 0] for i in ids}
    now = _now()
    for j in db.query(FieldTask).filter(FieldTask.worker_id.in_(ids), FieldTask.status.in_(OPEN_JOBS)):
        load[j.worker_id][0] += 1
        load[j.worker_id][1] += j.status != "DONE" and _naive(j.due_at) < now
    for (i,) in db.query(WorkerFlag.worker_id).filter(WorkerFlag.worker_id.in_(ids), WorkerFlag.cleared_at.is_(None)):
        load[i][2] += 1
    return [{"name": w.full_name or w.username, "department_id": w.department_id, "open": load[w.id][0],
             "overdue": load[w.id][1], "flags": load[w.id][2]} for w in workers]


def junior(db, user):
    depts = staff_scope.departments(db, user)
    cases = _cases(db, user, depts)
    mine = (db.query(ApprovalRequest)
            .filter(ApprovalRequest.requested_by == f"{user.role}:{user.username}"[:80])
            .order_by(ApprovalRequest.id.desc()).limit(10).all())
    visible = staff_scope.allowed_refs(db, user, [r.grievance_id for r in mine])
    return {"counts": _counts(cases), "work": _pending_work(cases), "workers": _worker_load(db, depts),
            "requests": [{"reference_no": r.grievance_id, "type": r.action_type, "status": r.status,
                          "note": r.decision_note} for r in mine if r.grievance_id in visible]}


def _average_days(db, cases):
    created = {c["ref"]: c["created"] for c in cases if c["done"]}
    refs, last = list(created), {}
    for start in range(0, len(refs), 500):
        q = db.query(StatusHistory.grievance_id, StatusHistory.timestamp).filter(
            StatusHistory.grievance_id.in_(refs[start:start + 500]), StatusHistory.to_status == "RESOLVED")
        for ref, at in q:
            last[ref] = max(_naive(at), last.get(ref, datetime.min))
    days = [(at - created[ref]).total_seconds() / 86400 for ref, at in last.items() if created[ref]]
    return round(sum(days) / len(days), 1) if days else None


def senior(db, user, junior_id=None, department_id=None):
    depts = staff_scope.departments(db, user)
    people = db.query(User).filter(User.role == roles.JUNIOR, User.reports_to == user.id).order_by(User.full_name).all()
    chosen = people
    if junior_id is not None:
        chosen = [p for p in chosen if p.id == junior_id]
        if not chosen:
            raise HTTPException(404, "Junior officer not found")
    if department_id:
        if department_id not in depts:
            raise HTTPException(404, "Department not found")
        chosen = [p for p in chosen if p.department_id == department_id]
    wanted = {p.department_id for p in chosen} if (junior_id or department_id) else depts
    cases = [c for c in _cases(db, user, depts) if not (junior_id or department_id) or c["department_id"] in wanted]
    refs = {c["ref"] for c in cases}
    narrowed = bool(junior_id or department_id)
    inside = lambda ref: not narrowed or ref in refs

    pending = db.query(ApprovalRequest).filter(ApprovalRequest.status == "PENDING_APPROVAL").all()
    approvals = [r for r in pending if staff_scope.can_decide(db, user, r) and inside(r.grievance_id)]
    escalations = [e for e in appeals.listing(db, user) if inside(e["reference_no"])]
    flags = [f for f in attention.listing(db, user)["items"] if inside(f["reference_no"])]
    merges = [m for m in merge_undo.list_merges(db, user)
              if not narrowed or any(inside(x["grievance_id"]) for x in m["members"])]

    now = _now()
    table = []
    for p in chosen:
        own = [c for c in cases if c["department_id"] == p.department_id]
        sent_back = 0
        prefix = f"[{p.department_id}] "
        for (ref,) in db.query(AuditLog.affected_record).filter(
                AuditLog.tool_action == "field_send_back", AuditLog.summary.startswith(prefix)):
            sent_back += ref in {c["ref"] for c in own}
        table.append({"id": p.id, "name": p.full_name or p.username, "department_id": p.department_id,
                      "open": len({c["ref"] for c in own if not c["done"]}),
                      "overdue": len({c["ref"] for c in own if _overdue(c, now)}),
                      "average_days": _average_days(db, own), "sent_back": sent_back})

    return {"waiting": {"approvals": len(approvals), "escalations": len(escalations),
                        "attention": len(flags), "merges": len(merges)},
            "counts": _counts(cases), "work": _pending_work(cases), "juniors": table,
            "filters": {"juniors": [{"id": p.id, "name": p.full_name or p.username} for p in people],
                        "departments": sorted(depts)}}


def admin(db, user):
    cases = _cases(db, user)
    now = _now()
    names = {d.department_id: d.department_name for d in db.query(Department)}
    rows = []
    for dept in sorted(names) + [None]:
        own = [c for c in cases if c["department_id"] == dept]
        if dept is None and not own:
            continue
        rows.append({"department_id": dept, "name": names.get(dept, "No department"),
                     "open": sum(not c["done"] for c in own), "overdue": sum(_overdue(c, now) for c in own),
                     "resolved": sum(c["done"] for c in own)})
    pending = db.query(ApprovalRequest.id).filter(ApprovalRequest.status == "PENDING_APPROVAL").count()
    return {"waiting": {"approvals": pending, "escalations": len(appeals.listing(db, user)),
                        "attention": len(attention.listing(db, user)["items"])},
            "counts": _counts(cases), "work": _pending_work(cases), "departments": rows}


def account_tree(db):
    staff = db.query(User).filter(User.role != roles.CITIZEN).order_by(User.full_name, User.username).all()
    one = lambda u: {"id": u.id, "username": u.username, "name": u.full_name or u.username,
                     "department_id": u.department_id, "active": bool(u.is_active)}
    seniors = [u for u in staff if u.role == roles.SENIOR]
    juniors = [u for u in staff if u.role == roles.JUNIOR]
    known = {s.id for s in seniors}
    workers = {}
    for w in (u for u in staff if u.role == roles.WORKER):
        workers.setdefault(w.department_id, []).append(one(w))
    under = lambda ids: [one(j) | {"workers": workers.get(j.department_id, [])} for j in juniors if ids(j.reports_to)]
    return {"admins": [one(u) for u in staff if u.role == roles.ADMIN],
            "seniors": [one(s) | {"juniors": under(lambda r: r == s.id)} for s in seniors],
            "unassigned_juniors": under(lambda r: r not in known)}


def _mine(db, user):
    return db.query(Notification).filter(Notification.channel == "IN_APP", Notification.recipient == user.username)


def inbox(db, user, limit=50):
    rows = _mine(db, user).order_by(Notification.id.desc()).limit(limit).all()
    refs = list({n.grievance_id for n in rows})
    visible = set(refs) if user.role == roles.ADMIN else staff_scope.allowed_refs(db, user, refs)
    secret = {r for (r,) in db.query(Grievance.reference_no).filter(
        Grievance.reference_no.in_(refs), staff_scope.sensitive_clause())} if refs else set()
    items = []
    for n in rows:
        seen = n.grievance_id in visible
        text = (HIDDEN_NOTE if not seen else
                f"Update on confidential case {n.grievance_id}." if n.grievance_id in secret else
                staff_scope.redact(db, user, n.message))
        items.append({"id": n.id, "reference_no": n.grievance_id if seen else None, "message": text,
                      "at": n.created_at.isoformat() + "Z" if n.created_at else None, "read": n.read_at is not None})
    return {"unread": _mine(db, user).filter(Notification.read_at.is_(None)).count(), "items": items}


def mark_read(db, user, ids=None):
    """Only the viewer's own rows can be marked. ids=None means all of them."""
    q = _mine(db, user).filter(Notification.read_at.is_(None))
    if ids is not None:
        q = q.filter(Notification.id.in_(ids))
    q.update({Notification.read_at: _now()}, synchronize_session=False)
    db.commit()
    return {"unread": _mine(db, user).filter(Notification.read_at.is_(None)).count()}
