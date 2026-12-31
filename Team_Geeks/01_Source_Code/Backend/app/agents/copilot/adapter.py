"""Copilot ports. Sensitive cases are answered as 'not found', so opening one still goes only through the
existing case screen, with its access reason and access log."""
from __future__ import annotations

from app.core import roles
from app.agents import adapter_common as common
from app.agents import adapter_web as web
from app.agents.copilot import ports
from app.agents.runtime.caseview import build_case_view
from app.agents.runtime.util import iso_z
from app.core.config import settings
from app.db.models import StatusHistory
from app.services.queue_ranking import sees


def enabled() -> bool:
    return bool(settings.AGENTS_ENABLED and settings.AGENT_COPILOT_ENABLED)


def current_user(request) -> ports.User:
    u = web.staff_user(request)
    # the copilot ports keep v21's vocabulary: "officer" means a junior officer
    role = "officer" if u.role == roles.JUNIOR else (u.role or "").lower()
    if role == "officer" and not u.department_id:      # v21 gives such an account no staff access
        role = "unassigned"
    return ports.User(str(u.id), role, u.department_id)


class _Scope:
    """What queue_ranking.sees() reads, in v21's spelling of the role."""
    def __init__(self, user: ports.User):
        self.id = int(user.id) if str(getattr(user, "id", "")).isdigit() else None
        self.role = roles.JUNIOR if user.role == "officer" else user.role.upper()
        self.department_id = user.department_id


def load_case(db, user: ports.User, reference_no: str):
    g = common.public_case(db, reference_no)
    if g is None or not sees(_Scope(user), g):
        return None
    return build_case_view(db, reference_no)


def timeline(db, reference_no: str) -> list:
    if common.public_case(db, reference_no) is None:
        return []
    rows = db.query(StatusHistory).filter(StatusHistory.grievance_id == reference_no).order_by(
        StatusHistory.timestamp, StatusHistory.id)
    return [ports.TimelineEntry(str(r.id), iso_z(r.timestamp) or "", r.to_status) for r in rows]


def wire() -> None:
    if ports.PORTS == ports.CopilotPorts():
        ports.configure(enabled=enabled, current_user=current_user, open_db=web.open_db, load_case=load_case,
                        timeline=timeline, make_context=web.make_context)
