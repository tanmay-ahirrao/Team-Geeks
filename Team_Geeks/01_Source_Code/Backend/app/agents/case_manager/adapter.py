"""Case Manager ports on top of services/autonomy.py and the notification outbox."""
from __future__ import annotations

from datetime import timezone

from app.agents import adapter_common as common
from app.agents.case_manager import ports
from app.core.observability import redact_pii
from app.db.models import Notification, StatusHistory
from app.services import autonomy
from app.services.notifications import enqueue_notification

OPEN = ("RECEIVED", "TRIAGED", "IN_PROGRESS", "DISPUTED_REOPENED")
# Ends up in audit rows and, for escalation, in a note the citizen can read. Never model text.
REASON = "Requested by the case manager agent."


def _open_case(ctx):
    g = common.require_public(ctx.db, ctx.case.reference_no)
    if g.status not in OPEN:
        raise common.Refused("not_open")
    return g


def _execute(ctx, tool: str, g) -> None:
    autonomy.validate_and_execute(tool, g, {}, REASON, ctx.db, actor=ctx.actor)


class V21Ports(ports.Ports):
    def nudge_assignee(self, ctx):
        _execute(ctx, "nudge_assignee", _open_case(ctx))

    def raise_priority(self, ctx):
        _execute(ctx, "raise_breach_priority", _open_case(ctx))

    def escalate_supervisor(self, ctx):
        g = _open_case(ctx)
        # The service writes "SLA breached" and tells the citizen there is a delay: only true once overdue.
        if g.due_date is None or common.naive(g.due_date) >= common.naive(ctx.now):
            raise common.Refused("not_overdue")
        _execute(ctx, "escalate_to_supervisor", g)

    def send_notice(self, ctx, kind: str, text: str):
        g = _open_case(ctx)
        ref = g.reference_no
        if kind == "delay":
            # Shares the ladder's key; also stays quiet if the ladder already reported the breach.
            if ctx.db.query(Notification.id).filter(Notification.idempotency_key == f"sla_breach:{ref}").first():
                return
            key = f"delay_notice:{ref}"
        else:
            key = f"agent_info:{kind}:{ref}"
        enqueue_notification(ctx.db, g, text, idempotency_key=key)
        ctx.db.commit()

    def add_officer_note(self, ctx, note: str):
        g = _open_case(ctx)
        # A history row on a disputed case counts as one more dispute (detector key and urgency floor).
        if g.status == "DISPUTED_REOPENED":
            raise common.Refused("disputed")
        note = str(redact_pii(" ".join(note.split())))[:300]
        dup = ctx.db.query(StatusHistory.id).filter(
            StatusHistory.grievance_id == g.reference_no, StatusHistory.actor == ctx.actor, StatusHistory.note == note)
        if dup.first() is None:      # actor is not AI_AUTONOMY_AGENT, so citizens never see the note
            ctx.db.add(StatusHistory(grievance_id=g.reference_no, from_status=g.status, to_status=g.status,
                                     actor=ctx.actor, note=note))
            ctx.db.commit()

    def run_ladder(self, ctx):
        # The one port that accepts sensitive cases: it is exactly what the scheduler already does to them.
        g = common.find(ctx.db, ctx.case.reference_no)
        if g is None:
            raise common.Refused("missing")
        now = common.naive(ctx.now).replace(tzinfo=timezone.utc)
        autonomy.evaluate_ticket_ladder(g, ctx.db, now=now)


def wire() -> None:
    if type(ports.get()) is ports.Ports:        # never replace something already configured
        ports.configure(V21Ports())
