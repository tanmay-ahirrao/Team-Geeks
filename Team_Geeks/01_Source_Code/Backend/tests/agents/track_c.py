"""Shared helpers for the Track C tests. A unique taluka per test keeps the clustering pool private."""
import uuid

from app.agents.contracts import ModelUnavailable
from app.agents.runtime.bus import DbEventBus
from app.agents.runtime.worker import run_once
from app.core.config import settings
from app.db.models import Category, Grievance, IncidentMember
from app.db.session import SessionLocal
from app.services import urgency
from app.services.clustering import clustering_engine

POTHOLE = "There is a big pothole on the road near the school and vehicles are skidding"
POTHOLE_MR = "शाळेजवळ रस्त्यावर मोठा खड्डा आहे आणि गाड्या घसरत आहेत"


class Model:
    def __init__(self, *replies):
        self.replies, self.calls, self.seen = list(replies), 0, []

    def complete_json(self, **kw):
        self.calls += 1
        self.seen.append(kw["user"])
        out = self.replies.pop(0) if self.replies else ModelUnavailable("none left")
        if isinstance(out, Exception):
            raise out
        return out(kw["user"]) if callable(out) else out


def same(user):
    return {"verdict": "same", "quote_a": user["complaint_a"][:12], "quote_b": user["complaint_b"][:12]}


def taluka():
    return f"T-{uuid.uuid4().hex[:8]}"


def case(tal, text=POTHOLE, locality="CIDCO", citizen=None, level="L2", **over):
    db = SessionLocal()
    ref = f"GRV-C-{uuid.uuid4().hex[:8]}"
    cat = db.query(Category).filter(Category.sensitive.is_(False), Category.identity_hiding.is_(False)).first()
    data = dict(reference_no=ref, citizen_id=citizen or f"citizen_{uuid.uuid4().hex[:6]}", raw_text=text,
                normalized_text=text, status="TRIAGED", priority=level, urgency_level=level, taluka=tal,
                locality=locality, category_id=cat.category_id, department_id=cat.responsible_department_id,
                language="English")
    data.update(over)
    db.add(Grievance(**data))
    db.commit()
    db.close()
    return ref


def get(ref):
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=ref).first()
    out = urgency.assessment(g)
    db.close()
    return out


def cluster(ref):
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=ref).first()
    inc = clustering_engine.check_and_cluster(g, db)
    out = inc.id if inc else None
    db.commit()
    db.close()
    return out


def member(ref):
    db = SessionLocal()
    m = db.query(IncidentMember).filter_by(grievance_id=ref).first()
    out = (m.id, m.incident_id, m.status) if m else None
    db.close()
    return out


def decide(ref, confirm=True):
    db = SessionLocal()
    fn = clustering_engine.confirm_member if confirm else clustering_engine.reject_member
    assert fn(member(ref)[0], "officer", db)
    db.close()


def lower(ref, level="L1"):
    db = SessionLocal()
    g = db.query(Grievance).filter_by(reference_no=ref).first()
    urgency.lower(db, g, level, "checked on site", "officer")
    db.commit()
    db.close()


def run(monkeypatch, agents, model, ref=None, kind="case.created", payload=None, flags=None):
    """Publish one event and run the agents on it. `flags` = names switched on (default: all given agents)."""
    on = [a.flag for a in agents] if flags is None else flags
    monkeypatch.setattr(settings, "AGENTS_ENABLED", True)
    monkeypatch.setattr(settings, "AGENTS_MODE", "auto")
    for a in agents:
        monkeypatch.setattr(settings, a.flag, a.flag in on)
    key = f"t:{uuid.uuid4()}"

    class Bus(DbEventBus):                  # only the event published here
        def claim(self, types, limit=10, now=None):
            got = super().claim(types, limit=1000, now=now)
            return [e for e in got if e.dedupe_key == key]
    bus = Bus()
    bus.publish(kind, ref, payload or {}, key)
    return run_once(agents=agents, model=model, bus=bus, detect=False)
