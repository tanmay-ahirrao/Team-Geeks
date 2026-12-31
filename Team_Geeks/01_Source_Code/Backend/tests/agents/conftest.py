"""Agent tests share the session-wide sqlite test DB with the 517 existing tests. Everything an agent test module inserts
is removed again afterwards (rows are identified by autoincrement ids above the pre-module high-water mark), so no existing
test can see it."""
import importlib

import pytest
from sqlalchemy import func

from app.db.session import SessionLocal, init_db
from tests.conftest import delete_newer_rows


# Every agent track keeps its connection to the application in a module global.
_PORT_MODULES = [importlib.import_module(f"app.agents.{t}.ports")
                 for t in ("case_manager", "verifier", "incident", "copilot", "insight", "sentinel")]


@pytest.fixture(autouse=True)
def _restore_agent_ports():
    """Agent tests configure and reset ports. Put back what was there, or the application stays unwired for every
    later test (the copilot route then answers 404)."""
    names = [(mod, "PORTS" if hasattr(mod, "PORTS") else "_ports") for mod in _PORT_MODULES]
    saved = [(mod, name, getattr(mod, name)) for mod, name in names]
    yield
    for mod, name, value in saved:
        setattr(mod, name, value)


def _tables():
    from app.agents.runtime.models import AgEvent, AgPending, AgRun
    from app.db import models as m
    return [m.Grievance, m.StatusHistory, m.ApprovalRequest, m.AuditLog, m.Notification, m.SLAAlert, m.Incident,
            m.IncidentMember, m.User, AgEvent, AgRun, AgPending]


@pytest.fixture(autouse=True, scope="module")
def _isolate_shared_db():
    init_db()
    tables = _tables()
    db = SessionLocal()
    marks = {t: (db.query(func.max(t.id)).scalar() or 0) for t in tables}
    db.close()
    yield
    db = SessionLocal()
    try:
        delete_newer_rows(db, marks)
    finally:
        db.close()
