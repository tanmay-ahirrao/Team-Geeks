"""Similar complaints nearby + citizen-confirmed join of an existing incident.

Extends (does not replace) the duplicate engine in clustering.py: scoring reuses
`compute_composite_similarity`; joining writes the same Incident / IncidentMember rows that officers
already review, so staff merge/confirm/reject keeps working unchanged.

Invariants
- Nothing is ever merged from a score alone: the citizen must tap "Add my report" (the browser then
  sends the signed handle with the normal submit).
- Every joiner still gets their own complaint and reference number; text, photos and status stay private.
- One citizen counts once per incident; repeating the request never inflates `report_count`.
- Sensitive / identity-hidden complaints are never suggested and can never be joined.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuditLog, Category, Grievance, Incident, IncidentMember
from app.nlp.embeddings import embedding_engine
from app.services import geo, location, place_match, places
from app.services import similar_core as core
from app.services.clustering import (
    calculate_token_similarity, compute_composite_similarity, fuzzy_locality_sim, is_approved_member,
    recount_incident,
)
from app.services.normalizer import normalize_to_english
from app.services.token_service import ensure_grievance_token


class JoinError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _aware(d: Optional[datetime]) -> datetime:
    if d is None:
        return datetime.now(timezone.utc)
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d


def _report_count(db: Session, ref: str) -> int:
    m = (db.query(IncidentMember).join(Incident, IncidentMember.incident_id == Incident.id)
         .filter(IncidentMember.grievance_id == ref, IncidentMember.status != "REJECTED",
                 Incident.status.in_(["SUGGESTED", "CONFIRMED"])).first())
    if not m or not is_approved_member(m):          # an unapproved join is still a report on its own
        return 1
    return recount_incident(db, db.get(Incident, m.incident_id))


def find_similar(db: Session, user_id: int, citizen_id: str, description: str, taluka: Optional[str],
                 locality: Optional[str], category_id: Optional[str], lat: Optional[float], lon: Optional[float],
                 accuracy: Optional[float] = None, location_source: Optional[str] = None,
                 asset_number: Optional[str] = None) -> List[Dict[str, Any]]:
    now = datetime.now(timezone.utc)
    cat = db.get(Category, category_id) if category_id else None
    if cat is not None and (cat.sensitive or cat.identity_hiding):
        return []                                   # sensitive complaints never look for / join public groups
    norm = normalize_to_english(description)
    draft = Grievance(raw_text=description, normalized_text=norm, taluka=(taluka or "").strip() or None,
                      locality=(locality or "").strip() or None, category_id=category_id,
                      department_id=cat.responsible_department_id if cat else None, created_at=now, identity_mask=False)
    use_pin = geo.valid_coords(lat, lon) and geo.in_district(float(lat), float(lon))
    if use_pin:                          # the citizen's own pin, compared by the same rules officers' matching uses
        shared = location.shared_pin(lat, lon, accuracy, location_source, None, None)
        if shared:
            draft.latitude, draft.longitude, draft.location_accuracy_m, draft.location_source = shared
        draft.asset_number = places.clean_asset(asset_number)

    cutoff = now - timedelta(days=settings.CLUSTER_WINDOW_DAYS)
    rows = (db.query(Grievance)
            .filter(Grievance.created_at >= cutoff, Grievance.status.in_(core.OPEN_STATUSES),
                    Grievance.citizen_id != citizen_id, Grievance.identity_mask == False)   # noqa: E712
            .order_by(Grievance.created_at.desc()).limit(400).all())
    rejected = {r.affected_record for r in db.query(AuditLog)
                .filter(AuditLog.actor == citizen_id, AuditLog.tool_action == "citizen_similar_rejected").all()}
    tal = (draft.taluka or "").lower()
    pool = []
    for c in rows:
        if tal and (c.taluka or "").strip().lower() != tal:
            continue
        if c.reference_no in rejected:
            continue
        same_cat = bool(category_id and c.category_id == category_id)
        loc_sim = fuzzy_locality_sim(draft.locality, c.locality)
        if not (same_cat or (draft.department_id and c.department_id == draft.department_id) or loc_sim >= 0.7):
            continue
        pool.append((c, same_cat, loc_sim))

    scored = []
    for c, same_cat, loc_sim in pool[:150]:
        place = place_match.compare(draft, c)
        if place.kind == "SEPARATE":
            continue                     # a different place: not offered as "the same problem"
        dist = None
        if use_pin and c.latitude is not None and c.longitude is not None and not (c.location_source or "").endswith("_COARSE"):
            dist = core.haversine_m(float(lat), float(lon), c.latitude, c.longitude)
        base = compute_composite_similarity(draft, c, window_days=settings.CLUSTER_WINDOW_DAYS)
        score = base
        age = (now - _aware(c.created_at)).total_seconds() / 86400.0
        text_sim = 0.65 * embedding_engine.pair_similarity(norm, (c.normalized_text or c.raw_text or "")) \
            + 0.35 * calculate_token_similarity(norm, (c.normalized_text or c.raw_text or ""))
        scored.append({"g": c, "score": score, "dist_m": dist, "age_days": age,
                       "reasons": core.reasons(text_sim, same_cat, loc_sim, dist, age)})

    top = core.rank(scored, settings.CLUSTER_SIMILARITY_THRESHOLD)
    cats = {x.category_id: x.category for x in db.query(Category).all()}
    out = []
    for s in top:
        g = s["g"]
        out.append({
            "handle": core.make_handle(settings.SECRET_KEY, user_id, g.reference_no, s["score"]),
            "match": core.confidence_label(s["score"]),
            "confidence": round(s["score"], 2),
            "reasons": s["reasons"],
            "category": cats.get(g.category_id) or "",
            "taluka": g.taluka, "locality": g.locality,
            "status": g.status, "age_days": int(s["age_days"]),
            "distance_m": core.distance_round(s["dist_m"]),
            "report_count": _report_count(db, g.reference_no),
        })
    return out


def precheck_join(db: Session, user_id: int, citizen_id: str, handle: str) -> Grievance:
    """Validate a join request BEFORE the citizen's own complaint is created. Raises JoinError."""
    info = core.read_handle(settings.SECRET_KEY, handle, user_id)
    if not info:
        raise JoinError(422, "This suggestion has expired. Please check again.")
    target = db.query(Grievance).filter(Grievance.reference_no == info["ref"]).first()
    if not target:
        raise JoinError(404, "That complaint is no longer available.")
    if target.status not in core.OPEN_STATUSES:
        raise JoinError(409, "That complaint is already resolved or closed. Please file a new complaint.")
    if target.identity_mask:
        raise JoinError(409, "This complaint cannot be joined.")
    if target.citizen_id == citizen_id:
        raise JoinError(409, "This is your own complaint.")
    inc = _incident_of(db, target.reference_no)
    if inc is not None:
        for m in db.query(IncidentMember).filter(IncidentMember.incident_id == inc.id, IncidentMember.status != "REJECTED").all():
            g = db.query(Grievance).filter(Grievance.reference_no == m.grievance_id).first()
            if g is not None and g.citizen_id == citizen_id:
                raise JoinError(409, "You have already added your report to this incident.")
    return target


def _incident_of(db: Session, ref: str) -> Optional[Incident]:
    m = (db.query(IncidentMember).join(Incident, IncidentMember.incident_id == Incident.id)
         .filter(IncidentMember.grievance_id == ref, IncidentMember.status != "REJECTED",
                 Incident.status.in_(["SUGGESTED", "CONFIRMED"])).first())
    return db.get(Incident, m.incident_id) if m else None


def join_incident(db: Session, grievance: Grievance, target: Grievance, score: float, citizen_id: str) -> Optional[Incident]:
    """Record a SUGGESTION that the citizen's NEW complaint matches the target. Idempotent.
    Tokens, counts, priority and deadlines stay as they are until an officer confirms."""
    from app.services.clustering import is_sensitive_case
    if is_sensitive_case(grievance, db) or is_sensitive_case(target, db):
        return None                                 # sensitive cases never go into a duplicate group
    now = datetime.now(timezone.utc)
    ensure_grievance_token(target, db)          # the group's token is the earlier report's, never the joiner's
    inc = _incident_of(db, target.reference_no)
    if inc is None:
        inc = Incident(root_grievance_id=target.reference_no, category_id=target.category_id or grievance.category_id or "C001",
                       taluka=target.taluka or grievance.taluka or "Nanded", locality=target.locality or grievance.locality or "General Area",
                       geohash=target.geohash, incident_token=target.incident_token, report_count=1, status="SUGGESTED", created_at=now)
        db.add(inc)
        db.flush()
        db.add(IncidentMember(incident_id=inc.id, grievance_id=target.reference_no, similarity=1.0, status="SUGGESTED"))
    existing = db.query(IncidentMember).filter(IncidentMember.incident_id == inc.id,
                                               IncidentMember.grievance_id == grievance.reference_no).first()
    if existing is None:
        place = place_match.compare(grievance, target)
        db.add(IncidentMember(incident_id=inc.id, grievance_id=grievance.reference_no, similarity=float(score), status="SUGGESTED",
                              raise_on_confirm=True, location_verdict=place.kind, match_reason=place.reason[:200] or None))
        recount_incident(db, inc)
        db.add(AuditLog(actor=citizen_id, tool_action="citizen_join_incident", affected_record=grievance.reference_no,
                        confidence=float(score), policy_rule="RULE_CITIZEN_CONFIRMED_JOIN",
                        summary=f"Citizen suggested report {grievance.reference_no} for Incident #{inc.id}; waiting for officer approval "
                                f"(report_count={inc.report_count}). Own ticket and token kept; urgency unchanged until an officer confirms."))
    return inc


def record_not_same(db: Session, user_id: int, citizen_id: str, handle: str) -> bool:
    info = core.read_handle(settings.SECRET_KEY, handle, user_id)
    if not info:
        return False
    db.add(AuditLog(actor=citizen_id, tool_action="citizen_similar_rejected", affected_record=info["ref"],
                    policy_rule="RULE_CITIZEN_NOT_SAME",
                    summary="Citizen said a suggested complaint is not the same issue; it will not be suggested to them again."))
    db.commit()
    return True
