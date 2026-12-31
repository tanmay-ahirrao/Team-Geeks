"""Verifier ports on top of the attachment table, urgency flags and the notification outbox.

Not stored by v21, so not supplied: after_location, before_label, after_label. Without them the rules can never
return CONSISTENT."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import or_, update

from app.agents import adapter_common as common
from app.agents.verifier import agent, ports
from app.core.config import settings
from app.db.models import Attachment, Grievance, StatusHistory
from app.services import urgency
from app.services.autonomy import notify_status_change
from app.services.image_analyzer import hamming_distance
from app.services.notifications import enqueue_notification

_CONFIRMATION = {"CITIZEN_SATISFIED": "CONFIRMED", "DISPUTED_REOPENED": "DISPUTED", "RESOLVED": "PENDING"}
REOPEN_NOTE = "Reopened after officer approval: resolution evidence did not match."


def _hashes(db, ref: str, kind: str) -> list:
    return [h for (h,) in db.query(Attachment.phash).filter(
        Attachment.grievance_id == ref, Attachment.kind == kind, Attachment.phash.isnot(None)
    ).order_by(Attachment.id)]


def _resolved_since(db, ref: str):
    row = (db.query(StatusHistory.timestamp)
           .filter(StatusHistory.grievance_id == ref, StatusHistory.to_status == "RESOLVED",
                   or_(StatusHistory.from_status.is_(None), StatusHistory.from_status != "RESOLVED"))
           .order_by(StatusHistory.id.desc()).first())
    return common.naive(row[0]) if row else None


class V21Ports(ports.Ports):
    def evidence(self, ctx) -> dict:
        g = common.require_public(ctx.db, ctx.case.reference_no)
        out: dict = {}
        before = _hashes(ctx.db, g.reference_no, "CITIZEN")
        after = _hashes(ctx.db, g.reference_no, "RESOLUTION")
        if after:
            out["after_hash"] = after[-1]
        if before:     # the citizen photo most like the "after" photo, so a reused one is caught
            out["before_hash"] = (min(before, key=lambda h: hamming_distance(h, after[-1])) if after else before[-1])
        if g.latitude is not None and g.longitude is not None and not (g.location_source or "").endswith("_COARSE"):
            out["pin"] = (g.latitude, g.longitude)
        if g.status in _CONFIRMATION:
            out["confirmation"] = _CONFIRMATION[g.status]
        return out

    def flag_for_officer(self, ctx, reasons: list):
        g = common.require_public(ctx.db, ctx.case.reference_no)
        common.keep_updated_at(g)
        urgency.flag(ctx.db, g, [urgency.CONFLICT], actor=ctx.actor)     # shown to officers as "Evidence disagrees"
        ctx.db.commit()

    def send_reminder(self, ctx):
        g = common.require_public(ctx.db, ctx.case.reference_no)
        since = _resolved_since(ctx.db, g.reference_no) or common.naive(g.updated_at)
        # The resolved message has only just gone out; an early reminder would also use up the ladder's one.
        due = since is not None and common.naive(ctx.now) - since >= timedelta(days=settings.CONFIRM_REMINDER_DAYS)
        if g.status != "RESOLVED" or not due:
            raise common.Refused("reminder_not_due")
        enqueue_notification(ctx.db, g, agent.render(ctx.case), idempotency_key=f"confirm_rem:{g.reference_no}")
        ctx.db.commit()

    def reopen(self, ctx):
        g = common.require_public(ctx.db, ctx.case.reference_no)
        # IN_PROGRESS, not DISPUTED_REOPENED: the citizen did not dispute anything.
        moved = ctx.db.execute(update(Grievance).where(Grievance.id == g.id, Grievance.status == "RESOLVED")
                               .values(status="IN_PROGRESS"))
        if moved.rowcount != 1:
            raise common.Refused("not_resolved")
        ctx.db.refresh(g)
        ctx.db.add(StatusHistory(grievance_id=g.reference_no, from_status="RESOLVED", to_status="IN_PROGRESS",
                                 actor=ctx.actor, note=REOPEN_NOTE))
        notify_status_change(g, "IN_PROGRESS", ctx.db)
        ctx.db.commit()


def wire() -> None:
    if type(ports.get()) is ports.Ports:
        ports.configure(V21Ports())
