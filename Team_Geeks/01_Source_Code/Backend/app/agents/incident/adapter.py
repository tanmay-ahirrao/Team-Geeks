"""Incident ports on top of the clustering tables and the notification outbox. Sensitive cases never leave here.

v21 has no incident merge, so merge_candidates is empty and merge_incidents stays unwired."""
from __future__ import annotations

import hashlib

from app.agents import adapter_common as common
from app.agents.incident import ports
from app.agents.runtime.util import iso_z
from app.core.observability import redact_pii
from app.db.models import Incident, IncidentMember
from app.services.clustering import clustering_engine
from app.services.notifications import enqueue_notification

_LANG = {"marathi": "mr", "hindi": "hi", "english": "en", "mr": "mr", "hi": "hi", "en": "en"}
_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")


def _members(db, incident: Incident) -> list:
    return db.query(IncidentMember).filter(IncidentMember.incident_id == incident.id,
                                           IncidentMember.status != "REJECTED").all()


def _counted(m: IncidentMember) -> bool:
    """Same rule as confirm_member: an AI-found member counts only after its own confirmation."""
    return not (m.raise_on_confirm and m.status != "CONFIRMED")


def get_group(db, incident_id):
    try:
        incident = db.get(Incident, int(incident_id))
    except (TypeError, ValueError, OverflowError):
        return []
    if incident is None or incident.status == "REJECTED":
        return []
    rows = _members(db, incident)
    if incident.status == "CONFIRMED":
        rows = [m for m in rows if _counted(m)]
    out = []
    for ref in sorted({m.grievance_id for m in rows}):
        g = common.public_case(db, ref)
        if g is None:
            continue
        out.append(ports.Member(
            reference_no=ref,
            status="RESOLVED" if g.status in _DONE else g.status,     # a confirmed resolution is still resolved
            category_id=g.category_id, taluka=g.taluka, locality=g.locality,
            language=_LANG.get((g.language or "english").strip().lower(), "en"),
            created_at=iso_z(g.created_at) or "", sensitive=False,
            citizen_key=hashlib.sha256(g.citizen_id.encode()).hexdigest(),
            text=str(redact_pii(g.normalized_text or g.raw_text or ""))))
    return out


def _confirmed_incident(db, reference_no):
    """The officer-confirmed incident this case counts in, or None."""
    incident = clustering_engine.incident_of(reference_no, db)
    if incident is None or incident.status != "CONFIRMED":
        return None
    ok = any(m.grievance_id == reference_no and _counted(m) for m in _members(db, incident))
    return incident if ok else None


def incident_for_reference(db, reference_no):
    """Used only to draft closure messages, so only confirmed groups."""
    if common.public_case(db, reference_no) is None:
        return None
    incident = _confirmed_incident(db, reference_no)
    return str(incident.id) if incident else None


def merge_candidates(db, incident_id):
    return []


def enqueue_update(db, reference_no, language, text):
    g = common.require_public(db, reference_no)
    if _confirmed_incident(db, reference_no) is None:
        raise common.Refused("group_not_confirmed")
    digest = hashlib.sha256(text.encode()).hexdigest()[:16]
    enqueue_notification(db, g, text, idempotency_key=f"agent_group:{reference_no}:{digest}")     # no commit


def wire() -> None:
    if ports.PORTS == ports.IncidentPorts():
        ports.configure(get_group=get_group, incident_for_reference=incident_for_reference,
                        merge_candidates=merge_candidates, enqueue_update=enqueue_update)
