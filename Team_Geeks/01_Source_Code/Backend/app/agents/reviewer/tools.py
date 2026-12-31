"""Reviewer tools: collect doubtful inputs, then record the outcome. Nothing here can lower a level."""
from __future__ import annotations

import json

from app.agents.assessor.models import AgQuestion
from app.agents.contracts import Autonomy, ToolResult, ToolSpec
from app.agents.duplicate import service as duplicates
from app.agents.reviewer import rules
from app.agents.reviewer.models import AgReview
from app.agents.runtime.caseview import is_sensitive
from app.agents.runtime.models import AgEvent
from app.core.observability import redact_pii
from app.db.models import Category, Grievance, Incident, IncidentMember, StatusHistory
from app.services import urgency

OPEN = ("RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED")
MAX_ITEMS = 6
_DISPUTE_PREFIX, _DISPUTE_SUFFIX = "Citizen disputed resolution: '", "'. Reopened automatically."


def _obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def _case(db, ref):
    return db.query(Grievance).filter(Grievance.reference_no == ref).first()


def _sensitive(db, g) -> bool:
    cat = db.query(Category).filter(Category.category_id == g.category_id).first() if g.category_id else None
    return is_sensitive(g, cat)


def _source(db, g, input_id):
    """(text, when it was received) for one input, or (None, None) if there is nothing to read."""
    kind, _, key = input_id.partition(":")
    if kind == "complaint":
        return g.raw_text, g.created_at
    if kind == "answer":
        q = db.query(AgQuestion).filter_by(id=int(key), reference_no=g.reference_no).first()
        if not q or not q.answers_json:
            return None, None
        event = db.query(AgEvent).filter_by(dedupe_key=f"assessment.answered:{q.id}").first()
        return "\n".join(json.loads(q.answers_json).values()), (event or q).created_at
    if kind == "dispute":
        rows = db.query(StatusHistory).filter_by(grievance_id=g.reference_no, to_status="DISPUTED_REOPENED") \
            .filter(StatusHistory.from_status != StatusHistory.to_status) \
            .order_by(StatusHistory.id).all()
        n = int(key)
        if not 0 < n <= len(rows):
            return None, None
        note = (rows[n - 1].note or "").removeprefix(_DISPUTE_PREFIX).removesuffix(_DISPUTE_SUFFIX)
        return note, rows[n - 1].timestamp
    if kind == "report":
        other = _case(db, key)
        if other is None or _sensitive(db, other):
            return None, None
        return other.raw_text, other.created_at
    return None, None


def _group_inputs(db, incident_id):
    """A report counts as evidence only once clustering counted it or an officer confirmed it."""
    incident = db.get(Incident, incident_id)
    if incident is None or incident.status == "REJECTED":
        return []
    out, root = [], incident.root_grievance_id
    members = db.query(IncidentMember).filter(IncidentMember.incident_id == incident_id,
                                              IncidentMember.status != "REJECTED").order_by(IncidentMember.id)
    for m in members:
        if m.grievance_id == root or duplicates.is_different(db, m.grievance_id, root):
            continue
        for ref, other in ((root, m.grievance_id), (m.grievance_id, root)):
            g = _case(db, ref)
            counted = g is not None and any(e["input"] == f"report:{other}" and e["source"] == "duplicate"
                                            for e in json.loads(g.urgency_evidence or "[]"))
            if counted or m.status == "CONFIRMED":
                out.append((ref, f"report:{other}"))
    return out


def _doubts(ctx, args):
    db = ctx.db
    if args["incident_id"] is not None:
        inputs = _group_inputs(db, args["incident_id"])
    else:
        inputs = [(ctx.case.reference_no, args["input_id"])]
    items, more = [], False
    for ref, input_id in inputs:
        g = _case(db, ref)
        if g is None or g.status not in OPEN or _sensitive(db, g):
            continue
        done = {k for k, in db.query(AgReview.kind).filter_by(reference_no=ref, input_id=input_id)}
        kinds = [] if "safety" in done else ["safety"]
        if "scores" not in done and rules.assessment_row(db, ref, input_id):
            kinds.append("scores")
        if not kinds:
            continue
        text, when = _source(db, g, input_id)
        if text is None or urgency.predates_override(db, g, input_id, when):
            continue
        if len(items) == MAX_ITEMS:
            more = True
            break
        text = str(redact_pii(text))[:3000]
        codes = rules.safety_codes(g, text) if "safety" in kinds else []
        if "scores" in kinds:
            codes += rules.score_codes(db, g, input_id)
        items.append({"reference_no": ref, "input_id": input_id, "text": text, "kinds": kinds, "codes": codes,
                      "level": urgency.normalize(g.priority)})
    return ToolResult(ok=True, data={"items": items, "more": more})


def _raise(ctx, g, input_id, emergency: bool) -> None:
    evidence = json.loads(g.urgency_evidence or "[]")
    if any(e["input"] == input_id and e["source"] == "reviewer" for e in evidence):
        return
    current = urgency.rank(g.priority) or urgency.rank(urgency.DEFAULT_LEVEL)
    if emergency:
        floor = "L6"
    else:
        counted = any(e["input"] == input_id and e["source"] == "duplicate" for e in evidence)
        if counted or current >= urgency.rank(urgency.ESCALATION_CAP):
            return                                        # one report, one step; never past L5
        floor = urgency.LEVELS[current]
    urgency.apply(ctx.db, g, input_id=input_id, source="reviewer", floor=floor,
                  reason="threat to life" if emergency else "reviewed danger", safety_doubt=emergency, actor=ctx.actor)


def _record(ctx, args):
    db = ctx.db
    for item in args["items"]:
        g = _case(db, item["reference_no"])
        input_id = item["input_id"]
        if g is None or _sensitive(db, g):
            continue
        text, when = _source(db, g, input_id)
        if text is None or urgency.predates_override(db, g, input_id, when):
            continue
        if item["decision"] in ("raise", "emergency"):
            _raise(ctx, g, input_id, item["decision"] == "emergency")
        codes = list(item["codes"])
        if codes and item["decision"] == "model_down":
            codes.append(urgency.AI_DOWN)
        urgency.flag(db, g, codes, actor=ctx.actor)          # a model "keep" never clears a code-selected doubt
        for kind in item["kinds"]:
            if not db.query(AgReview.id).filter_by(reference_no=g.reference_no, input_id=input_id, kind=kind).first():
                db.add(AgReview(reference_no=g.reference_no, input_id=input_id, kind=kind,
                                codes=",".join(codes), decision=item["decision"]))
        db.flush()
    db.commit()
    return ToolResult(ok=True)


_STR = {"type": "string", "maxLength": 80}
_ITEM = _obj(reference_no=_STR, input_id=_STR,
             kinds={"type": "array", "items": {"type": "string", "enum": ["safety", "scores"]}},
             codes={"type": "array", "items": _STR},
             decision={"type": "string", "enum": ["raise", "emergency", "keep", "unsure", "model_down", "not_asked"]})
TOOLS = (
    ToolSpec("rev_doubts", "Inputs not yet reviewed, with the doubts code found",
             _obj(input_id={"type": ["string", "null"], "maxLength": 80}, incident_id={"type": ["integer", "null"]}),
             Autonomy.L0_SUGGEST, True, _doubts),
    ToolSpec("rev_record", "Record reviews; raise by the rules or send to an officer",
             _obj(items={"type": "array", "maxItems": MAX_ITEMS, "items": _ITEM},
                  reference_nos={"type": "array", "items": _STR}),
             Autonomy.L1_ACT_NOTIFY, False, _record),
)
