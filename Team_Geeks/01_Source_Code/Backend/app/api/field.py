"""Field work: the worker's task list, and the officer's approval of what was done."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core import roles
from app.api.endpoints import MAX_PHOTO_BYTES, _can_view, _scrub, _staff_ai_limit, _clean_photo, _img_type, _stored_analysis
from app.core.config import settings
from app.core.ratelimit import limiter
from app.core.security import hash_password, require_roles
from app.db.models import Attachment, AuditLog, Category, FieldTask, Grievance, GrievanceTask, StatusHistory, User
from app.db.session import get_db
from app.services import appeals, field_work, photo_evidence, rerouting, staff_scope, tasks as task_service, two_department
from app.services.autonomy import notify_status_change
from app.services.image_analyzer import analyze_image, hamming_distance
from app.services.notifications import flush_outbox
from app.services.safety_guard import case_may_use_ai, may_send_to_ai
from app.services.translation import TranslationError, translation_service

router = APIRouter(prefix="/field")
WORKER = require_roles(roles.WORKER)
STAFF = require_roles(*roles.CASE_STAFF)
STALE = "This assignment has changed. Reload the case and try again."


class Reason(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class Move(BaseModel):
    worker_id: int
    seen: Optional[str] = None       # the "version" the officer was looking at; a mismatch means reload


class NewWorker(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,40}$")
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)
    department_id: str


class TranslateTask(BaseModel):
    what: str = Field(pattern="^(complaint|note|dispute)$")
    target: str = Field(pattern="^(en|hi|mr)$")


class TranslateNote(BaseModel):
    target: str = Field(pattern="^(en|hi|mr)$")


def _worker_ai_limit(user: User = Depends(WORKER)):
    wait = limiter.check(f"ai:{user.id}", settings.RATE_LIMIT_AI_PER_MIN)
    if wait:
        raise HTTPException(429, "You are sending requests too fast. Please wait a moment.",
                            headers={"Retry-After": str(wait)})
    return user


def _translated(db: Session, g: Grievance, text: str, target: str) -> dict:
    """The one way field-work text reaches the translation service. Nothing is stored or changed."""
    if field_work.is_private(g, db):
        raise HTTPException(403, "Confidential cases are not sent to the translation service")
    if not (case_may_use_ai(g) and may_send_to_ai(text)):
        raise HTTPException(403, "Confidential cases are not sent to the translation service")
    try:
        res = translation_service.translate(_scrub(text or ""), "auto", target)
    except TranslationError as e:
        raise HTTPException(e.status, e.message)
    return {"translated_text": res["translated"], "machine_translated": not res.get("same_language", False),
            "verified": res.get("verified", True)}


def _status(db: Session, g: Grievance, new: str, actor: str, note: str) -> None:
    db.add(StatusHistory(grievance_id=g.reference_no, from_status=g.status, to_status=new, actor=actor, note=note))
    g.status = new
    notify_status_change(g, new, db)


def _photos(db: Session, ref: str, task_id: Optional[int] = None) -> list:
    """Citizen photos, plus the proof photos of this task only."""
    rows = db.query(Attachment.id, Attachment.kind, Attachment.task_id).filter(
        Attachment.grievance_id == ref).order_by(Attachment.id)
    return [{"id": i, "kind": "AFTER" if k == "RESOLUTION" else "BEFORE"} for i, k, t in rows.all()
            if k != "RESOLUTION" or not task_id or not t or t == task_id]


def _view(db: Session, task: FieldTask, g: Grievance, gtask: GrievanceTask | None = None) -> dict:
    """What a worker or officer needs about a job. No citizen identity."""
    cat_id = gtask.category_id if (task_service.enabled() and gtask and gtask.category_id) else g.category_id
    dept_id = gtask.department_id if (task_service.enabled() and gtask and gtask.department_id) else g.department_id
    cat = db.get(Category, cat_id) if cat_id else None
    worker = db.get(User, task.worker_id)
    return {"id": task.id, "task_id": task.task_id, "reference_no": g.reference_no, "token": g.incident_token, "status": task.status,
            "due_at": task.due_at.isoformat() + "Z", "note": task.note, "worker_id": task.worker_id,
            "worker": worker.full_name if worker else None, "department_id": dept_id,
            "category": cat.subcategory if cat else None, "locality": g.locality, "taluka": g.taluka,
            "complaint": g.raw_text,
            "dispute": field_work.dispute_info(db, g), "mode": task.assignment_mode,
            "assigned_by": task.assigned_by,
            "assigned_at": task.assigned_at.isoformat() + "Z" if task.assigned_at else None}


def _version(task: Optional[FieldTask]) -> str:
    if task is None:
        return "none"
    return f"{task.id}:{task.worker_id}:{task.status}:{task.updated_at.isoformat()}"


def _history(db: Session, ref: str, user: User, department_id) -> list:
    rows = db.query(AuditLog).filter(AuditLog.affected_record == ref, AuditLog.tool_action.in_(
        ("field_assign", "field_task", "field_cannot_complete"))).order_by(AuditLog.id).all()
    if user.role != roles.ADMIN:
        rows = [r for r in rows if r.summary.startswith(f"[{department_id}] ")]
    return [{"by": r.actor, "what": r.summary} for r in rows]


def _counts(db: Session, worker_ids: list) -> dict:
    """worker id -> [open, overdue] over all of that worker's open jobs."""
    now, out = field_work.utcnow(), {i: [0, 0] for i in worker_ids}
    for t in db.query(FieldTask).filter(FieldTask.worker_id.in_(worker_ids), FieldTask.status.in_(field_work.OPEN)):
        out[t.worker_id][0] += 1
        out[t.worker_id][1] += t.status != "DONE" and t.due_at < now
    return out


def _mine(db: Session, task_id: int, user: User):
    task = db.get(FieldTask, task_id)
    g = task and db.query(Grievance).filter(Grievance.reference_no == task.reference_no).first()
    gtask = db.get(GrievanceTask, task.task_id) if (task and task.task_id and task_service.enabled()) else None
    if not g or task.worker_id != user.id or task.status in ("CLOSED",) + field_work.PARKED or field_work.is_private(g, db) \
            or not field_work.eligible(g, db, gtask) and task.status in ("ASSIGNED", "STARTED", "SENT_BACK"):
        raise HTTPException(404, "Task not found")
    return task, g


def _case(db: Session, ref: str, user: User, task_id: Optional[int] = None):
    g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
    if not g:
        raise HTTPException(404, "Grievance not found")
    if task_service.enabled():
        rows = [t for t in task_service.tasks_for_user(db, ref, user)
                if t.status not in task_service.CANCELLED_STATUSES]
        if task_id is not None:
            rows = [t for t in rows if t.id == task_id]
        # prefer the task waiting for verification, then one still open
        waiting = {i for (i,) in db.query(FieldTask.task_id).filter(FieldTask.reference_no == ref,
                                                                     FieldTask.status == "DONE")}
        rows.sort(key=lambda t: (t.id not in waiting, t.status in task_service.DONE_STATUSES, t.id))
        gtask = rows[0] if rows else None
        if not gtask:
            raise HTTPException(404, "Grievance not found")
        ft = db.query(FieldTask).filter(FieldTask.task_id == gtask.id).first()
        if ft is None:
            ft = db.query(FieldTask).filter(FieldTask.reference_no == ref, FieldTask.task_id.is_(None)).first()
        return g, ft, gtask
    if not _can_view(g, user):
        raise HTTPException(404, "Grievance not found")
    return g, db.query(FieldTask).filter(FieldTask.reference_no == ref).first(), None


@router.get("/tasks")
def my_tasks(db: Session = Depends(get_db), user: User = Depends(WORKER)):
    tasks = db.query(FieldTask).filter(FieldTask.worker_id == user.id, FieldTask.status.in_(field_work.OPEN)) \
        .order_by(FieldTask.due_at).all()
    items = []
    for t in tasks:
        g = db.query(Grievance).filter(Grievance.reference_no == t.reference_no).first()
        if g and g.status in field_work.WORKABLE and not field_work.is_private(g, db):
            gtask = db.get(GrievanceTask, t.task_id) if t.task_id else None
            items.append(_view(db, t, g, gtask) | {"photos": _photos(db, g.reference_no, t.task_id)})
    return {"items": items, "translate": settings.WORKER_TRANSLATE_ENABLED, "photo_location": photo_evidence.enabled()}


@router.post("/tasks/{task_id}/translate")
def translate_task(task_id: int, req: TranslateTask, db: Session = Depends(get_db),
                   user: User = Depends(_worker_ai_limit)):
    if not settings.WORKER_TRANSLATE_ENABLED:
        raise HTTPException(404, "Translation is switched off")
    task, g = _mine(db, task_id, user)
    if req.what == "complaint":
        text = g.raw_text
    elif req.what == "note":
        text = task.note
    else:
        text = (field_work.dispute_info(db, g) or {}).get("reason")
    return _translated(db, g, text, req.target)


@router.get("/tasks/{task_id}/photos/{photo_id}")
def task_photo(task_id: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(WORKER)):
    task, g = _mine(db, task_id, user)
    a = db.get(Attachment, photo_id)
    if not a or a.grievance_id != g.reference_no or (a.task_id and a.task_id != task.task_id):
        raise HTTPException(404, "Photo not found")
    return Response(a.data, media_type=a.content_type, headers={"Cache-Control": "private, no-store"})


@router.post("/tasks/{task_id}/start")
def start(task_id: int, db: Session = Depends(get_db), user: User = Depends(WORKER)):
    task, g = _mine(db, task_id, user)
    if task.status not in ("ASSIGNED", "SENT_BACK"):
        raise HTTPException(409, "This task is already started or finished")
    task.status = "STARTED"
    if g.status != "IN_PROGRESS":
        _status(db, g, "IN_PROGRESS", f"WORKER:{user.username}", "Field work started")
    db.commit()
    flush_outbox(db)
    return {"status": task.status}


@router.post("/tasks/{task_id}/done")
async def done(task_id: int, note: str = Form(..., min_length=3, max_length=500), file: UploadFile = File(...),
               db: Session = Depends(get_db), user: User = Depends(WORKER),
               lat: Optional[float] = Form(None), lon: Optional[float] = Form(None),
               accuracy: Optional[float] = Form(None), location_denied: bool = Form(False)):
    task, g = _mine(db, task_id, user)
    if task.status != "STARTED":
        raise HTTPException(409, "Start the task first")
    data = await file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo too large (max 3 MB)")
    kind = _img_type(data)
    if not kind:
        raise HTTPException(415, "Only JPEG, PNG or WebP photos are allowed")
    analysis = analyze_image(data)
    if analysis.get("hard"):
        raise HTTPException(422, analysis["reasons"][0])
    mine = analysis.get("phash")
    before = db.query(Attachment.phash).filter(Attachment.grievance_id == g.reference_no, Attachment.kind == "CITIZEN")
    if mine and any(p and hamming_distance(mine, p) <= 4 for (p,) in before.all()):
        raise HTTPException(422, "This looks like the citizen's own photo. Take a photo of the finished work.")
    after = Attachment(grievance_id=g.reference_no, kind="RESOLUTION", content_type=kind, phash=mine,
                       data=_clean_photo(data, kind), analysis_json=_stored_analysis(analysis), task_id=task.task_id)
    db.add(after)
    task.status, task.note = "DONE", note.strip()
    db.add(AuditLog(actor=f"WORKER:{user.username}", tool_action="field_done", affected_record=g.reference_no,
                    summary="Work reported done; waiting for officer approval"))
    gtask = db.get(GrievanceTask, task.task_id) if (task.task_id and task_service.enabled()) else None
    dept = gtask.department_id if gtask else g.department_id
    db.flush()
    field_work.notify_officers(db, g.reference_no, dept, f"done:{task.id}:{after.id}",
                               f"Work on case {g.reference_no} is waiting for your verification.", to="junior")
    db.commit()
    if photo_evidence.enabled():       # the result is for the officer; the worker is told nothing about other cases
        await run_in_threadpool(photo_evidence.evaluate, db, g, after.id, data, analysis,
                                {"lat": lat, "lon": lon, "accuracy": accuracy}, location_denied,
                                f"WORKER:{user.username}")
    return {"status": task.status}


@router.post("/tasks/{task_id}/cannot-complete")
def cannot_complete(task_id: int, req: Reason, db: Session = Depends(get_db), user: User = Depends(WORKER)):
    """Give the job back to the officers. The deadline is not touched."""
    task, g = _mine(db, task_id, user)
    if task.status not in ("ASSIGNED", "STARTED", "SENT_BACK"):
        raise HTTPException(409, "This task can no longer be returned")
    gtask = db.get(GrievanceTask, task.task_id) if (task.task_id and task_service.enabled()) else None
    dept = gtask.department_id if gtask else g.department_id
    task.status, task.note = "RETURNED", req.reason.strip()
    db.add(AuditLog(actor=f"WORKER:{user.username}", tool_action="field_cannot_complete",
                    affected_record=g.reference_no, summary=f"[{dept}] Cannot complete: {task.note}"))
    db.flush()
    field_work.notify_officers(db, g.reference_no, dept, f"cannot:{task.id}:{_version(task)[-26:]}",
                               f"A field worker could not complete case {g.reference_no}.")
    db.commit()
    return {"status": task.status}


@router.get("/cases/{ref}")
def case_field(ref: str, task_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    g, task, gtask = _case(db, ref, user, task_id)
    dept_id = gtask.department_id if (task_service.enabled() and gtask) else g.department_id
    workers = db.query(User).filter(User.role == roles.WORKER, User.is_active.is_(True),
                                    User.department_id == dept_id).order_by(User.full_name).all()
    counts = _counts(db, [w.id for w in workers])
    return {"task": _view(db, task, g, gtask) if task else None, "photos": _photos(db, ref, gtask.id if gtask else None),
            "task_id": gtask.id if gtask else None,
            "tasks": [{"id": t.id, "department_id": t.department_id} for t in task_service.tasks_for_user(db, ref, user)
                      if t.status not in task_service.CANCELLED_STATUSES] if task_service.enabled() else [],
            "waiting_for": two_department.waiting_for(db, ref) if task_service.enabled() else [],
            "assignable": field_work.eligible(g, db, gtask),
            "translate_note": bool(settings.NOTE_TRANSLATE_ENABLED and task and task.note
                                   and task.status in ("DONE", "VERIFIED") and not field_work.is_private(g, db)),
            "version": _version(task), "history": _history(db, ref, user, dept_id),
            "workers": [{"id": w.id, "name": w.full_name, "open": counts[w.id][0], "overdue": counts[w.id][1]}
                        for w in workers]}


@router.post("/cases/{ref}/translate-note")
def translate_note(ref: str, req: TranslateNote, db: Session = Depends(get_db), user: User = Depends(_staff_ai_limit)):
    if not settings.NOTE_TRANSLATE_ENABLED:
        raise HTTPException(404, "Translation is switched off")
    g, task, _ = _case(db, ref, user)
    if not task or task.status not in ("DONE", "VERIFIED") or not task.note:
        raise HTTPException(409, "There is no worker note to translate")
    return _translated(db, g, task.note, req.target)


@router.post("/cases/{ref}/approve")
def approve(ref: str, task_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    g, task, gtask = _case(db, ref, user, task_id)
    appeals.guard(db, user, ref)
    if not task or task.status != "DONE" or g.status not in field_work.WORKABLE:
        raise HTTPException(409, "Nothing is waiting for approval")
    actor = f"{user.role}:{user.username}"
    if gtask is not None:
        two_department.require_unblocked(db, gtask)
    task.status = "VERIFIED"
    if task_service.enabled() and gtask is not None:
        task_service.update_task_fields(db, gtask, actor=actor, reason=f"Field work approved: {task.note}", status="RESOLVED")
        prev = g.status
        new_status = task_service.sync_complaint_closing(db, g, target_status="RESOLVED")
        if new_status != prev:
            _status(db, g, new_status, actor, f"Field work approved: {task.note}")
    else:
        _status(db, g, "RESOLVED", actor, f"Field work approved: {task.note}")
    db.add(AuditLog(actor=actor, tool_action="field_approve", affected_record=ref,
                    summary="Approved field work"))
    db.commit()
    flush_outbox(db)
    rerouting.assign_now(db)    # a task that was waiting for this one can now be assigned
    return {"status": g.status,
            "waiting_for": two_department.open_departments(db, ref) if task_service.enabled() else []}


@router.post("/cases/{ref}/send-back")
def send_back(ref: str, req: Reason, task_id: Optional[int] = None, db: Session = Depends(get_db),
              user: User = Depends(STAFF)):
    g, task, gtask = _case(db, ref, user, task_id)
    appeals.guard(db, user, ref)
    if not task or task.status != "DONE" or g.status not in field_work.WORKABLE:
        raise HTTPException(409, "Nothing is waiting for approval")
    dept = gtask.department_id if (task_service.enabled() and gtask) else g.department_id
    mark = f"[{dept}] #{task.id} "
    # same worker, same due_at: sending back never restarts the clock
    task.status, task.note = "SENT_BACK", req.reason.strip()
    db.add(AuditLog(actor=f"{user.role}:{user.username}", tool_action="field_send_back", affected_record=ref,
                    summary=f"{mark}Sent back: {task.note}"))
    db.flush()
    times = db.query(AuditLog.id).filter(AuditLog.affected_record == ref, AuditLog.tool_action == "field_send_back",
                                         AuditLog.summary.startswith(mark)).count()
    if times >= 2:
        field_work.notify_officers(db, ref, dept, f"sentback:{task.id}:{times}",
                                   f"Work on case {ref} has been sent back {times} times.", to="senior")
    db.commit()
    return {"status": task.status}


@router.post("/cases/{ref}/assign")
def assign(ref: str, req: Move, task_id: Optional[int] = None, db: Session = Depends(get_db),
           user: User = Depends(STAFF)):
    g, task, gtask = _case(db, ref, user, task_id)
    appeals.guard(db, user, ref)
    dept_id = gtask.department_id if (task_service.enabled() and gtask) else g.department_id
    w = db.get(User, req.worker_id)
    if not w or w.role != roles.WORKER or not w.is_active or w.department_id != dept_id:
        raise HTTPException(422, "Choose an active worker of this department")
    if not field_work.eligible(g, db, gtask):
        raise HTTPException(409, "This case cannot go to a field worker")
    actor = f"{user.role}:{user.username}"
    if req.seen is not None and req.seen != _version(task):
        raise HTTPException(409, STALE)
    now = field_work.utcnow()
    choice = {"worker_id": w.id, "status": "ASSIGNED", "assignment_mode": "MANUAL",
              "assigned_by": actor, "assigned_at": now}
    previous = db.get(User, task.worker_id) if task else None
    if task is None:
        db.query(Grievance.id).filter(Grievance.id == g.id).with_for_update().first()   # one creator at a time
        if _case(db, ref, user, task_id)[1] is not None:
            raise HTTPException(409, STALE)
        db.add(FieldTask(reference_no=ref, task_id=gtask.id if gtask else None,
                         due_at=field_work._due(g, now, gtask), **choice))
    else:
        if task.status in field_work.PARKED:
            choice["note"] = None
        # write only if nobody changed the row since it was read
        if not db.query(FieldTask).filter(
                FieldTask.id == task.id, FieldTask.worker_id == task.worker_id, FieldTask.status == task.status,
                FieldTask.updated_at == task.updated_at).update(choice, synchronize_session=False):
            db.rollback()
            raise HTTPException(409, STALE)
    field_work.tell_assigned(db, ref, dept_id, w)
    db.add(AuditLog(actor=actor, tool_action="field_assign", affected_record=ref,
                    summary=f"[{dept_id}] Assigned to {w.username}" + (f" (was {previous.username})" if previous else "")))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, STALE)
    return {"status": "ASSIGNED"}


@router.get("/board")
def board(db: Session = Depends(get_db), user: User = Depends(STAFF)):
    workers = db.query(User).filter(User.role == roles.WORKER)
    if user.role != roles.ADMIN:
        workers = workers.filter(User.department_id.in_(staff_scope.departments(db, user)))
    workers = workers.order_by(User.full_name).all()
    tasks = db.query(FieldTask).filter(FieldTask.worker_id.in_([w.id for w in workers]),
                                       FieldTask.status.in_(field_work.OPEN + field_work.PARKED)).order_by(FieldTask.due_at).all()
    now, items = field_work.utcnow(), []
    for t in tasks:
        g = db.query(Grievance).filter(Grievance.reference_no == t.reference_no).first()
        if g and _can_view(g, user) and not field_work.is_private(g, db):
            items.append(_view(db, t, g, db.get(GrievanceTask, t.task_id) if t.task_id else None) | {"overdue": t.status != "DONE" and t.due_at < now})
    counts = _counts(db, [w.id for w in workers])
    return {"tasks": items, "workers": [{"id": w.id, "name": w.full_name, "department_id": w.department_id,
                                         "active": w.is_active, "open": counts[w.id][0], "overdue": counts[w.id][1]}
                                        for w in workers]}


@router.post("/workers")
def add_worker(req: NewWorker, db: Session = Depends(get_db), user: User = Depends(STAFF)):
    if user.role != roles.ADMIN and req.department_id != user.department_id:
        raise HTTPException(403, "You can add workers only to your own department")
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(409, "That username is taken")
    w = User(username=req.username, full_name=req.full_name, password_hash=hash_password(req.password),
             role=roles.WORKER, department_id=req.department_id, is_active=True)
    db.add(w)
    db.add(AuditLog(actor=f"{user.role}:{user.username}", tool_action="add_worker", affected_record=req.username,
                    summary=f"Field worker added to {req.department_id}"))
    db.commit()
    return {"id": w.id}
