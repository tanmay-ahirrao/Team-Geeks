"""Insight ports. Every figure and filter value leaves sensitive cases out, so totals are lower than the admin
dashboard's. Keys are master-data or gazetteer labels, never text a citizen typed."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_

from app.core import roles
from app.agents import adapter_common as common
from app.agents import adapter_web as web
from app.agents.insight import ports
from app.agents.runtime.caseview import is_sensitive
from app.core.config import settings
from app.db.models import Category, CitizenRating, Grievance, OfficerCorrection, StatusHistory, User, UserEmail
from app.services import clustering, geo
from app.services.notifications import get_active_provider

_DONE = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
_DAYS = {"last_7_days": 7, "last_30_days": 30, "last_90_days": 90, "all": None}


def enabled() -> bool:
    return bool(settings.AGENTS_ENABLED and settings.AGENT_INSIGHT_ENABLED)


def current_user(request) -> ports.User:
    u = web.staff_user(request)
    return ports.User(str(u.id), (u.role or "").lower())


def _taluka(name) -> str:
    return geo.canonical_taluka(name) or "Unknown"


def _locality(name) -> str:
    """A gazetteer name or 'Other': the stored locality can be anything the citizen typed."""
    key = clustering._ALIASES.get(clustering._plain(name or ""))
    return key or "Other"


def _cases(db) -> list:
    """Non-sensitive cases, with labels only. Complaint text is never selected."""
    cats = {c.category_id: c for c in db.query(Category)}
    rows = db.query(Grievance.reference_no, Grievance.category_id, Grievance.taluka, Grievance.locality,
                    Grievance.status, Grievance.identity_mask, Grievance.policy_verdict, Grievance.created_at,
                    Grievance.due_date)
    out = []
    for g in rows:
        cat = cats.get(g.category_id)
        if is_sensitive(g, cat):
            continue
        out.append({"ref": g.reference_no, "category": cat.category[:64] if cat else "Unclassified",
                    "taluka": _taluka(g.taluka), "locality": _locality(g.locality), "status": g.status,
                    "created": common.naive(g.created_at), "due": common.naive(g.due_date)})
    return out


def _resolved_at(db) -> dict:
    """Latest time each case was marked resolved."""
    out: dict = {}
    for ref, at in db.query(StatusHistory.grievance_id, StatusHistory.timestamp).filter(
            StatusHistory.to_status == "RESOLVED",
            or_(StatusHistory.from_status.is_(None), StatusHistory.from_status != "RESOLVED")).order_by(StatusHistory.id):
        out[ref] = common.naive(at)
    return out


def _select(db, group_by, filters):
    """{group key: cases} after every filter. Anything not understood raises."""
    filters = dict(filters or {})
    period = filters.pop("period", "all")
    if period not in _DAYS or set(filters) - {"taluka", "category", "status"}:
        raise ValueError("unsupported_filter")
    if group_by not in (None, "taluka", "category", "status", "locality", "week", "month"):
        raise ValueError("unsupported_group")
    since = None
    if _DAYS[period]:
        since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=_DAYS[period])
    groups: dict = defaultdict(list)
    for c in _cases(db):
        if since and (c["created"] is None or c["created"] < since):
            continue
        if any(c[k] != v for k, v in filters.items()):
            continue
        if group_by in ("week", "month"):
            if c["created"] is None:
                continue
            y, w, _ = c["created"].isocalendar()
            key = f"{y}-W{w:02d}" if group_by == "week" else f"{c['created']:%Y-%m}"
        else:
            key = c[group_by] if group_by else "all"
        groups[key].append(c)
    return groups


def _metric(values_of):
    """values_of(db) -> fn(case) returning a number, or None to leave the case out of the average."""
    def fn(db, group_by, filters):
        value = values_of(db)
        out = []
        for key, cases in _select(db, group_by, filters).items():
            found = [v for v in map(value, cases) if v is not None]
            if found:
                out.append({"key": key, "value": sum(found) / len(found), "n": len(found)})
        return out
    return fn


def complaint_count(db, group_by, filters):
    return [{"key": k, "value": len(v), "n": len(v)} for k, v in _select(db, group_by, filters).items()]


def _resolution_days(db):
    done = _resolved_at(db)

    def value(c):
        if c["status"] not in _DONE or c["ref"] not in done or c["created"] is None:
            return None
        return max(0.0, (done[c["ref"]] - c["created"]).total_seconds() / 86400)
    return value


def _breach(db):
    done, now = _resolved_at(db), datetime.now(timezone.utc).replace(tzinfo=None)

    def value(c):
        if c["due"] is None:
            return None
        if c["status"] in _DONE:
            return None if c["ref"] not in done else float(done[c["ref"]] > c["due"])
        return float(now > c["due"])
    return value


def _rating(db):
    stars = dict(db.query(CitizenRating.reference_no, CitizenRating.stars))
    return lambda c: stars.get(c["ref"])


def _override(db):
    corrected = {r for (r,) in db.query(OfficerCorrection.reference_no).filter(OfficerCorrection.status != "REJECTED")}
    return lambda c: float(c["ref"] in corrected)


METRICS = {"complaint_count": complaint_count, "avg_resolution_days": _metric(_resolution_days),
           "sla_breach_rate": _metric(_breach), "rating_avg": _metric(_rating), "override_rate": _metric(_override)}


def vocabulary(db) -> dict:
    cases = _cases(db)
    return {d: sorted({c[d] for c in cases if c[d]}) for d in ("taluka", "category", "status")}


def admin_emails(db) -> list:
    rows = db.query(UserEmail.email).join(User, User.id == UserEmail.user_id).filter(
        User.role == roles.ADMIN, User.is_active.is_(True), UserEmail.verified_at.isnot(None))
    return [e for (e,) in rows]


def enqueue_email(db, address, subject, body):
    """The v21 outbox holds only messages tied to a case, so the digest goes straight to the existing provider.
    A failure raises, which releases the send claim so the digest is retried."""
    if not get_active_provider().send(address, subject, body):
        raise RuntimeError("send_failed")


def wire() -> None:
    if ports.PORTS == ports.InsightPorts():
        ports.configure(enabled=enabled, current_user=current_user, open_db=web.open_db,
                        make_context=web.make_context, metrics=dict(METRICS), vocabulary=vocabulary,
                        admin_emails=admin_emails, enqueue_email=enqueue_email)
