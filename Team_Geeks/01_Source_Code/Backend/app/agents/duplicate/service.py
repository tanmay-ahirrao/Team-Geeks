"""Deterministic duplicate logic used outside the agent: pair memory, officer confirmation, citizen count."""
from __future__ import annotations

import json

from sqlalchemy import inspect, or_

from app.agents.duplicate.models import AgDuplicatePair
from app.core.config import settings
from app.db.models import Grievance, Incident, IncidentMember
from app.services import urgency


def key(a: str, b: str):
    return tuple(sorted((a, b)))


def find_pair(db, a: str, b: str):
    x, y = key(a, b)
    return db.query(AgDuplicatePair).filter_by(ref_a=x, ref_b=y).first()


def is_different(db, a: str, b: str) -> bool:
    row = find_pair(db, a, b)
    return row is not None and row.verdict == "different"


def different_from(db, ref: str) -> set:
    """is_different for every partner of `ref`, in one query."""
    rows = db.query(AgDuplicatePair).filter(
        AgDuplicatePair.verdict == "different", or_(AgDuplicatePair.ref_a == ref, AgDuplicatePair.ref_b == ref)).all()
    return {r.ref_b if r.ref_a == ref else r.ref_a for r in rows}


def _case(db, ref):
    return db.query(Grievance).filter(Grievance.reference_no == ref).first()


def _counted_by_clustering(g) -> bool:
    return any(e["source"] == "duplicate" and e["input"].startswith("report:")
               for e in json.loads(g.urgency_evidence or "[]"))


def _raise_once(db, g, other) -> None:
    input_id = f"report:{other.reference_no}"
    if _counted_by_clustering(g) or urgency.predates_override(db, g, input_id, other.created_at):
        return
    urgency.step_up(db, g, input_id=input_id, source="duplicate", reason="officer-confirmed match")


raise_once = _raise_once        # one pair raises each report once; an officer's lowering is respected


def on_member_decided(db, member, *, confirmed: bool) -> list:
    """Called inside the officer's confirm/reject, before commit. Returns [(case, other report)] to re-review."""
    from app.services.clustering import is_sensitive_case
    db.flush()
    g = _case(db, member.grievance_id)
    if g is None:
        return []
    if g.department_id:                                     # PRD v6 T13.5
        from app.services.field_work import notify_officers
        word = "merged" if confirmed else "removed from a merge"
        notify_officers(db, g.reference_no, g.department_id,
                        f"merge:{member.id}:{int(confirmed)}", f"Case {g.reference_no} was {word}.")
    urgency.unflag(g, (urgency.DUP_CHECK,))                 # the officer has answered the question
    if not inspect(db.connection()).has_table(AgDuplicatePair.__tablename__):
        return []
    for row in db.query(AgDuplicatePair).filter_by(incident_id=member.incident_id, joiner_ref=g.reference_no,
                                                   raise_pending=True).all():
        row.raise_pending = False
        if not confirmed:
            continue
        other = _case(db, row.ref_b if row.ref_a == g.reference_no else row.ref_a)
        rejected = other is not None and db.query(IncidentMember.id).filter_by(
            incident_id=member.incident_id, grievance_id=other.reference_no, status="REJECTED").first()
        if other is None or rejected or is_sensitive_case(g, db) or is_sensitive_case(other, db):
            continue
        _raise_once(db, g, other)
        _raise_once(db, other, g)
    incident = db.get(Incident, member.incident_id)
    if not confirmed or incident is None or incident.root_grievance_id == g.reference_no:
        return []
    root = incident.root_grievance_id
    return [(g.reference_no, root), (root, g.reference_no)]


def publish_evidence(pairs) -> None:
    """After the officer's commit: tell the Reviewer that a confirmed report is now evidence."""
    if not (pairs and settings.AGENTS_ENABLED and settings.AGENT_REVIEWER_ENABLED):
        return
    from app.agents.runtime.bus import DbEventBus
    for ref, other in pairs:
        DbEventBus().publish("case.evidence", ref, {"report": other}, f"case.evidence:{ref}:{other}")


def distinct_extra_citizens(db, incident_id: int) -> int:
    """For Track D: distinct citizens beyond the first, over the first report and OFFICER-CONFIRMED members."""
    from app.services.clustering import is_sensitive_case
    incident = db.get(Incident, incident_id)
    if incident is None or incident.status == "REJECTED":
        return 0
    status = {m.grievance_id: m.status
              for m in db.query(IncidentMember).filter(IncidentMember.incident_id == incident_id)}
    refs = {ref for ref, s in status.items() if s == "CONFIRMED"}
    if not refs:
        return 0
    if status.get(incident.root_grievance_id) != "REJECTED":
        refs.add(incident.root_grievance_id)
    cases = db.query(Grievance).filter(Grievance.reference_no.in_(refs)).all()
    citizens = {g.citizen_id for g in cases if not is_sensitive_case(g, db)}
    return max(0, len(citizens) - 1)
