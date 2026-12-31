"""v6 Track 4: fair automatic assignment, manual override, cannot-complete and stale writes."""
from account_helpers import senior_id
from app.db.models import FieldTask, Notification, User
from app.services.field_work import sweep
from test_field_work import case, env, task_of, user  # noqa: F401  (env is a fixture)


def assign(client, headers, g, worker, **kw):
    return client.post(f"/api/field/cases/{g.reference_no}/assign", json={"worker_id": worker.id} | kw,
                       headers=headers)


def test_fair_spread_and_override_survives_the_sweep(env):
    client, db, dept = env
    a, _ = user(db, "WORKER", dept)
    b, _ = user(db, "WORKER", dept)
    _, junior = user(db, "JUNIOR", dept)
    first, second = case(db, dept), case(db, dept)
    sweep(db)
    assert {task_of(db, first).worker_id, task_of(db, second).worker_id} == {a.id, b.id}

    other = b if task_of(db, first).worker_id == a.id else a
    assert assign(client, junior, first, other).status_code == 200
    sweep(db)
    t = task_of(db, first)
    assert (t.worker_id, t.assignment_mode) == (other.id, "MANUAL")

    db.get(User, other.id).is_active = False
    db.commit()
    sweep(db)
    t = task_of(db, first)
    assert t.worker_id != other.id and t.assignment_mode == "AUTO"


def test_other_department_and_stale_screen_are_refused(env):
    client, db, dept = env
    a, _ = user(db, "WORKER", dept)
    stranger, _ = user(db, "WORKER", "D001")
    _, junior = user(db, "JUNIOR", dept)
    g = case(db, dept)
    sweep(db)
    assert assign(client, junior, g, stranger).status_code == 422
    seen = client.get(f"/api/field/cases/{g.reference_no}", headers=junior).json()["version"]
    assert assign(client, junior, g, a, seen=seen).status_code == 200
    assert assign(client, junior, g, a, seen=seen).status_code == 409


def test_cannot_complete_returns_it_and_keeps_the_deadline(env):
    client, db, dept = env
    a, worker = user(db, "WORKER", dept)
    junior, _ = user(db, "JUNIOR", dept)
    junior.reports_to = senior_id()
    db.commit()
    g = case(db, dept)
    sweep(db)
    t = task_of(db, g)
    due = t.due_at
    r = client.post(f"/api/field/tasks/{t.id}/cannot-complete", json={"reason": "No material"}, headers=worker)
    assert r.status_code == 200
    sweep(db)
    t = task_of(db, g)
    assert (t.status, t.due_at) == ("RETURNED", due)
    told = {n.recipient for n in db.query(Notification).filter_by(grievance_id=g.reference_no, channel="IN_APP")}
    assert junior.username in told and len(told) >= 2


def test_no_worker_notifies_once_and_sensitive_is_never_assigned(env):
    _, db, dept = env
    user(db, "JUNIOR", dept)
    g = case(db, dept)
    sweep(db)
    count = db.query(Notification).filter_by(grievance_id=g.reference_no, channel="IN_APP").count()
    sweep(db)
    assert count and db.query(Notification).filter_by(grievance_id=g.reference_no, channel="IN_APP").count() == count

    user(db, "WORKER", dept)
    hidden = case(db, dept, status="SENSITIVE_HOLD")
    sweep(db)
    assert db.query(FieldTask).filter_by(reference_no=hidden.reference_no).first() is None
