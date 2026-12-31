"""T1: one task per complaint, in step with it, and a migration that backfills and reverses."""
import os
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.db.models import Grievance, GrievanceTask, GrievanceTaskHistory
from app.db.session import SessionLocal, init_db

ROOT = Path(__file__).resolve().parent.parent


def _make(db, **kw):
    g = Grievance(reference_no=f"T1-{uuid.uuid4().hex[:10]}", citizen_id="citizen_t1", raw_text="synthetic", **kw)
    db.add(g)
    db.commit()
    return g


def _tasks(db, ref):
    return db.query(GrievanceTask).filter(GrievanceTask.reference_no == ref).all()


def _history(db, ref):
    return (db.query(GrievanceTaskHistory).filter(GrievanceTaskHistory.reference_no == ref)
            .order_by(GrievanceTaskHistory.id).all())


def test_new_complaint_gets_one_task():
    init_db()
    with SessionLocal() as db:
        g = _make(db)
        [t] = _tasks(db, g.reference_no)
        assert (t.category_id, t.department_id, t.status) == ("", None, "RECEIVED")
        assert [h.field for h in _history(db, g.reference_no)] == ["created"]


def test_task_follows_the_complaint_without_a_second_task():
    init_db()
    with SessionLocal() as db:
        g = _make(db)
        due = datetime(2027, 1, 5, 12, 0)
        g.category_id, g.department_id, g.assigned_to, g.due_date, g.status = (
            "C001", "D001", "Officer A", due, "TRIAGED")
        db.commit()
        [t] = _tasks(db, g.reference_no)
        assert (t.category_id, t.department_id, t.assignee, t.due_date, t.status) == (
            "C001", "D001", "Officer A", due, "TRIAGED")
        moved = {h.field: (h.from_value, h.to_value) for h in _history(db, g.reference_no)}
        assert moved["status"] == ("RECEIVED", "TRIAGED") and moved["category_id"] == (None, "C001")


def test_unrelated_change_writes_no_history_and_rollback_leaves_nothing():
    init_db()
    with SessionLocal() as db:
        g = _make(db)
        g.summary = "changed"
        db.commit()
        assert len(_history(db, g.reference_no)) == 1
        lost = Grievance(reference_no=f"T1-{uuid.uuid4().hex[:10]}", citizen_id="c", raw_text="synthetic")
        db.add(lost)
        db.flush()
        ref = lost.reference_no
        db.rollback()
        assert _tasks(db, ref) == [] and _history(db, ref) == []


def test_migration_backfills_one_task_per_complaint_and_reverses(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"

    def alembic(*args):
        subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, check=True,
                       env={**os.environ, "DATABASE_URL": url}, capture_output=True)

    alembic("upgrade", "d91b4e7c2a35")
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS grievance_task_history"))
        c.execute(text("DROP TABLE IF EXISTS grievance_tasks"))
        cols = [x for x in inspect(c).get_columns("grievances") if not x["nullable"] and x["name"] != "id"]
        for n, dept in ((1, "D001"), (2, None)):
            row = {x["name"]: 0 for x in cols}
            row.update(reference_no=f"OLD-{n}", citizen_id="c", raw_text="x", language="English",
                       department_id=dept, secondary_department_id="D002", status="TRIAGED")
            c.execute(text(f"INSERT INTO grievances ({', '.join(row)}) VALUES ({', '.join(':' + k for k in row)})"), row)

    def rows():
        with eng.connect() as c:
            return c.execute(text("SELECT reference_no, department_id, status FROM grievance_tasks "
                                  "ORDER BY reference_no")).fetchall()

    for _ in range(2):   # up, down, up again
        alembic("upgrade", "f4a7c2e19b63")
        assert [tuple(r) for r in rows()] == [("OLD-1", "D001", "TRIAGED"), ("OLD-2", None, "TRIAGED")]
        alembic("downgrade", "d91b4e7c2a35")
        assert "grievance_tasks" not in inspect(eng).get_table_names()
    eng.dispose()
