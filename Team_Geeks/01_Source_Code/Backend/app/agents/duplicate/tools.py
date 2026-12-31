"""Duplicate Agent tools. Candidates come from the existing clustering engine; nothing here scores text itself."""
from __future__ import annotations

from app.agents.contracts import Autonomy, ToolResult, ToolSpec
from app.agents.duplicate import place, service
from app.agents.duplicate.models import AgDuplicatePair
from app.core.observability import redact_pii
from app.db.models import Grievance, Incident, IncidentMember
from app.services import urgency
from app.services.clustering import clustering_engine, is_sensitive_case

CANDIDATE_THRESHOLD = 0.40       # below the clustering threshold, so other-language repeats reach the model
MAX_PAIRS = 3                    # one model call each
MAX_NEW_MATCHES = 2


def _obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def _case(db, ref):
    return db.query(Grievance).filter(Grievance.reference_no == ref).first()


def _members(db, incident):
    return db.query(IncidentMember).filter(IncidentMember.incident_id == incident.id,
                                           IncidentMember.status != "REJECTED").order_by(IncidentMember.id).all()


def _together(db, a: str, b: str) -> bool:
    rows = db.query(IncidentMember).join(Incident, IncidentMember.incident_id == Incident.id).filter(
        IncidentMember.grievance_id.in_([a, b]), IncidentMember.status != "REJECTED",
        Incident.status != "REJECTED").all()
    ids = {}
    for r in rows:
        ids.setdefault(r.incident_id, set()).add(r.grievance_id)
    return any(len(v) == 2 for v in ids.values())


def _text(g) -> str:
    return str(redact_pii(g.raw_text or ""))[:1500]


def _candidates(ctx, args):
    db, incident_id = ctx.db, args["incident_id"]
    wanted = []                                             # (newer case, the one it is compared with)
    if incident_id is not None:
        incident = db.get(Incident, incident_id)
        if incident is not None and incident.status != "REJECTED":
            wanted = [(m.grievance_id, incident.root_grievance_id) for m in _members(db, incident)
                      if m.status == "SUGGESTED" and m.grievance_id != incident.root_grievance_id]
    else:
        g = _case(db, ctx.case.reference_no)
        incident = clustering_engine.incident_of(g.reference_no, db)
        if incident is not None:
            root = incident.root_grievance_id
            if root != g.reference_no:
                wanted.append((g.reference_no, root))
            else:
                wanted += [(m.grievance_id, root) for m in _members(db, incident)
                           if m.status == "SUGGESTED" and m.grievance_id != root]
        matches = clustering_engine.ranked_matches(g, db, similarity_threshold=CANDIDATE_THRESHOLD)
        new = [c.reference_no for c, _ in matches if not _together(db, g.reference_no, c.reference_no)]
        wanted += [(g.reference_no, ref) for ref in new[:MAX_NEW_MATCHES]]

    pairs = []
    for a_ref, b_ref in wanted:
        if len(pairs) == MAX_PAIRS:
            break
        a, b = _case(db, a_ref), _case(db, b_ref)
        if a is None or b is None or service.find_pair(db, a_ref, b_ref):
            continue
        if is_sensitive_case(a, db) or is_sensitive_case(b, db):
            continue
        if clustering_engine._is_rejected_pair(a_ref, b_ref, db) or clustering_engine._is_rejected_pair(b_ref, a_ref, db):
            continue
        pairs.append({"a": a_ref, "b": b_ref, "a_text": _text(a), "b_text": _text(b), "place": place.compare(a, b)})
    return ToolResult(ok=True, data={"pairs": pairs})


def _record(ctx, args):
    db = ctx.db
    a_ref, b_ref = args["reference_nos"]
    a, b = _case(db, a_ref), _case(db, b_ref)
    if a is None or b is None or is_sensitive_case(a, db) or is_sensitive_case(b, db):
        return ToolResult(ok=False, error="not_comparable")
    if service.find_pair(db, a_ref, b_ref):
        return ToolResult(ok=True)
    verdict, together = args["verdict"], _together(db, a_ref, b_ref)
    if verdict == "model_down":                              # nothing is remembered, so it can be judged later
        urgency.flag(db, a, (urgency.DUP_CHECK, urgency.AI_DOWN), actor=ctx.actor)
        db.commit()
        return ToolResult(ok=True)
    x, y = service.key(a_ref, b_ref)
    quotes = {a_ref: args["quote_a"], b_ref: args["quote_b"]}
    row = AgDuplicatePair(ref_a=x, ref_b=y, verdict=verdict, judged_by=args["judged_by"],
                          quote_a=quotes[x], quote_b=quotes[y])
    if verdict == "same" and not together:
        made = clustering_engine.suggest_pair(a, b, db)
        if made:
            row.incident_id, row.joiner_ref, row.raise_pending = made[0].id, made[1], True
        else:                                                # already in two different groups
            urgency.flag(db, a, (urgency.DUP_CHECK,), actor=ctx.actor)
    elif verdict == "unsure" or (verdict == "different" and together):
        urgency.flag(db, a, (urgency.DUP_CHECK,), actor=ctx.actor)
    db.add(row)
    db.commit()
    return ToolResult(ok=True, data={"together": together})


_REFS = {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}
TOOLS = (
    ToolSpec("dup_candidates", "Candidate pairs from the clustering engine",
             _obj(incident_id={"type": ["integer", "null"]}), Autonomy.L0_SUGGEST, True, _candidates),
    ToolSpec("dup_record", "Record a verdict; suggest a group or send to an officer",
             _obj(reference_nos=_REFS, verdict={"type": "string", "enum": ["same", "different", "unsure", "model_down"]},
                  judged_by={"type": "string", "enum": ["model", "place"]},
                  quote_a={"type": "string", "maxLength": 100}, quote_b={"type": "string", "maxLength": 100}),
             Autonomy.L1_ACT_NOTIFY, False, _record),
)
