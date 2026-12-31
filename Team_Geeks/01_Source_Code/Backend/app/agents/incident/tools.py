"""Track D tools. fn(ctx, args) -> ToolResult. Errors are short codes only."""
from __future__ import annotations

import json
from dataclasses import asdict

from sqlalchemy import delete, insert
from sqlalchemy.exc import IntegrityError

from app.agents.contracts import Autonomy, ToolResult, ToolSpec

from . import models, ports
from .brief import RESOLVED, build_brief, checked_hypothesis, visible
from .templates import CLOSURE

_ID = {"type": "string", "minLength": 1, "maxLength": 64}


def _schema(**props):
    return {"type": "object", "properties": props, "required": list(props),
            "additionalProperties": False}


def _group(ctx, incident_id):
    return visible(ports.PORTS.get_group(ctx.db, incident_id))


def _guard(fn):
    def run(ctx, args):
        try:
            return fn(ctx, args)
        except ports.NotWired:
            return ToolResult(ok=False, error="not_wired")
        except Exception:  # never leak provider or complaint text
            return ToolResult(ok=False, error="port_error")
    return run


@_guard
def get_group(ctx, args):
    members = _group(ctx, args["incident_id"])
    return ToolResult(ok=True, data={"members": [asdict(m) for m in members]})


@_guard
def draft_brief(ctx, args):
    """L0: stores a suggestion for staff. Facts are rebuilt here, not taken from args."""
    if ctx.db is None:
        return ToolResult(ok=False, error="no_db")
    members = _group(ctx, args["incident_id"])
    if not members:
        return ToolResult(ok=False, error="empty_group")
    body = build_brief(members)
    body["root_cause"] = checked_hypothesis(
        {"hypothesis": args["hypothesis"], "cited_refs": args["cited_refs"]},
        body["members"])
    models.ensure_tables(ctx.db)
    t = models.briefs
    ctx.db.execute(delete(t).where(t.c.incident_id == args["incident_id"]))
    ctx.db.execute(insert(t).values(incident_id=args["incident_id"],
                                    body=json.dumps(body, ensure_ascii=False),
                                    updated_at=ctx.now.isoformat()))
    return ToolResult(ok=True, data={"brief": body})


@_guard
def propose_merge(ctx, args):
    """L2: runs only after approval."""
    a, b = args["incident_id"], args["merge_with"]
    if a == b or b not in ports.PORTS.merge_candidates(ctx.db, a):
        return ToolResult(ok=False, error="not_a_candidate")
    ports.PORTS.merge_incidents(ctx.db, a, b)
    return ToolResult(ok=True, data={"merged": [a, b]})


def recipients(members, language):
    """One entry per citizen, using the language of their newest complaint."""
    newest = {}
    for m in sorted(members, key=lambda m: (m.created_at, m.reference_no)):
        newest[m.citizen_key] = m
    return [m for m in newest.values() if m.language == language]


@_guard
def send_group_update(ctx, args):
    """L2: runs only after approval. Re-checks the group at send time."""
    incident_id, language = args["incident_id"], args["language"]
    if CLOSURE.get(language) != args["text"]:
        return ToolResult(ok=False, error="not_template")
    if ctx.db is None:
        return ToolResult(ok=False, error="no_db")
    members = _group(ctx, incident_id)
    if not members or any(m.status != RESOLVED for m in members):
        return ToolResult(ok=False, error="group_not_resolved")
    models.ensure_tables(ctx.db)
    sent = duplicate = failed = 0
    for m in recipients(members, language):
        key = f"incident:{incident_id}:closure:{m.citizen_key}"
        claimed = False
        try:
            # Claim and enqueue share one savepoint: both happen or neither does.
            with ctx.db.begin_nested():
                ctx.db.execute(insert(models.sends).values(
                    dedupe_key=key, reference_no=m.reference_no,
                    sent_at=ctx.now.isoformat()))
                claimed = True
                ports.PORTS.enqueue_update(ctx.db, m.reference_no, language, args["text"])
            sent += 1
        except IntegrityError:
            if claimed:
                failed += 1
            else:
                duplicate += 1
        except ports.NotWired:
            return ToolResult(ok=False, error="not_wired")
        except Exception:
            failed += 1
    data = {"sent": sent, "duplicate": duplicate, "failed": failed}
    return ToolResult(ok=not failed, data=data, error="send_failed" if failed else None)


TOOLS = (
    ToolSpec("inc_get_group", "Read the non-sensitive members of an incident.",
             _schema(incident_id=_ID), Autonomy.L0_SUGGEST, True, get_group),
    ToolSpec("inc_draft_brief", "Save a suggested incident brief for officers.",
             _schema(incident_id=_ID, hypothesis={"type": "string"},
                     cited_refs={"type": "array", "items": {"type": "string"}}),
             Autonomy.L0_SUGGEST, False, draft_brief),
    ToolSpec("inc_propose_merge", "Propose merging two incidents (needs approval).",
             _schema(incident_id=_ID, merge_with=_ID),
             Autonomy.L2_APPROVAL, False, propose_merge),
    ToolSpec("inc_send_group_update", "Send the fixed closure message (needs approval).",
             _schema(incident_id=_ID, language={"type": "string", "enum": ["mr", "hi", "en"]},
                     text={"type": "string"}),
             Autonomy.L2_APPROVAL, False, send_group_update, citizen_facing=True),
)
