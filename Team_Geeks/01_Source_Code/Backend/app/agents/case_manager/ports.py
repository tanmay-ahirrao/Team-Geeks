"""The ONLY place Track B touches existing v21 code. Methods left unwired raise NotWired (tool result 'not_wired').
Wire them by subclassing Ports and calling configure(). Tools never edit existing services."""
from __future__ import annotations


class NotWired(Exception):
    pass


class Ports:
    def timeline(self, ctx) -> list:
        """Facts only: no remarks or free text (safe for sensitive cases)."""
        if ctx.db is None:
            return []
        from app.db.models import StatusHistory
        rows = (ctx.db.query(StatusHistory).filter(StatusHistory.grievance_id == ctx.case.reference_no)
                .order_by(StatusHistory.timestamp.desc()).limit(10).all())
        return [{"to_status": r.to_status, "at": str(r.timestamp), "by_ai": str(r.actor).startswith("AI_")} for r in rows]

    # Unwired defaults. adapter.py (installed by app/agents/wiring.py) is what the application uses.
    def nudge_assignee(self, ctx): raise NotWired
    def raise_priority(self, ctx): raise NotWired
    def escalate_supervisor(self, ctx): raise NotWired
    def send_notice(self, ctx, kind: str, text: str): raise NotWired
    def add_officer_note(self, ctx, note: str): raise NotWired
    def run_ladder(self, ctx): raise NotWired


_ports = Ports()


def configure(ports: Ports) -> None:
    global _ports
    _ports = ports


def get() -> Ports:
    return _ports
