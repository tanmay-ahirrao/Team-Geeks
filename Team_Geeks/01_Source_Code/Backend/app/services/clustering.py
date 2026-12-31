"""
Duplicate Detection & Suggested Incident Grouping Engine (Module 04, Feature C).
- Cross-lingual semantic similarity of normalized_text (via shared embeddings + token Jaccard)
- Fuzzy locality similarity (case-insensitive + Devanagari<->Latin transliteration + SequenceMatcher)
- Category / department compatibility (allows mis-categorised duplicates in same department)
- Scores ALL candidates in window and selects the best match above calibrated threshold (fixes B5a-d)
- Attaches to the exact Incident containing the matched candidate (fixes B5e)
- Consolidated work order + per-member notifications on officer confirmation
- Remembers rejected pairs so they are never re-suggested
- Recurrence hint when a similar issue in the same place was recently resolved
- STRICT SAFETY RULE: Zero silent merges; sensitive complaints are never grouped or returned as matches.
"""
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from functools import lru_cache
import json
import re
from typing import Optional, Dict, Any, List
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.services import geo, location, urgency
from app.core.config import settings
from app.db.models import (
    Category,
    Grievance, Incident, IncidentMember, WorkOrder, Notification, Department, AuditLog, Attachment, StatusHistory
)
from app.nlp.embeddings import embedding_engine
from app.services import place_match
from app.nlp.retrieval import tokenize
from app.services.image_analyzer import hamming_distance
from app.services import place_extractor

DEVANAGARI_LOCALITY_MAP = {
    "वजिराबाद": "vazirabad",
    "सिडको": "cidco",
    "तरोडा": "taroda",
    "नांदेड": "nanded",
    "किनवट": "kinwat",
    "हडगाव": "hadgaon",
    "मुदखेड": "mudkhed",
    "भोकर": "bhokar",
    "बिलोली": "biloli",
    "देगलूर": "degloor",
    "कंधार": "kandhar",
    "लोहा": "loha",
    "स्टेशन रोड": "station road",
    "बस स्टँड": "bus stand",
    "बस स्टैंड": "bus stand",
    "बाजार चौक": "bazar chowk",
    "शिवाजी नगर": "shivaji nagar",
}


def normalize_locality(loc: Optional[str]) -> str:
    s = (loc or "").strip().lower()
    for dev, lat in DEVANAGARI_LOCALITY_MAP.items():
        if dev in s:
            s = s.replace(dev, lat)
    return " ".join(s.split())


def fuzzy_locality_sim(loc_a: Optional[str], loc_b: Optional[str]) -> float:
    a, b = normalize_locality(loc_a), normalize_locality(loc_b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.90
    return round(SequenceMatcher(None, a, b).ratio(), 3)


# --- Are two area names the same place? ------------------------------------------------------------------------------
_UNKNOWN_AREAS = {"", "general area", "unknown", "na", "n/a"}
_AREA_FILLER = {"near", "opposite", "opp", "behind", "area"}
# landmarks exist inside many areas, so they cannot show that two reports are from different areas
_LANDMARKS = {"Station Road", "Bazar Chowk", "Bus Stand Area", "Railway Station Area"}
_LANDMARK_GROUPS = {
    "Station Road": "station",
    "Railway Station Area": "station",
    "Bazar Chowk": "bazar",
    "Bus Stand Area": "bus_stand",
}
_SPECIFIC_PLACE_SUFFIXES = {"road", "chowk", "marg", "lane", "galli", "stand", "station", "airport", "gate", "bazar", "bazaar", "market"}


def _plain(name: str) -> str:
    return " ".join(name.replace("\u093c", "").replace("\u200c", "").replace("\u200d", "").lower().split())


_ALIASES = {_plain(a): canon for canon, (_, aliases) in place_extractor._LOCALITIES.items() for a in (canon, *aliases)}
_TALUKA_NAMES = {_plain(a) for canon, (lat, dev) in place_extractor._TALUKAS.items() for a in (canon, *lat, *dev)}


def _fold(word: str) -> str:
    """Common Latin spelling variants of one name: Laxmi/Lakshmi, Wazirabad/Vazirabad, Sheetal/Shital."""
    word = word.replace("x", "ksh").replace("w", "v").replace("ee", "i").replace("oo", "u")
    return re.sub(r"(\D)\1+", r"\1", word)


@lru_cache(maxsize=4096)
def _area_key(locality: Optional[str]):
    """(gazetteer name or None, comparable words). None when the area is not known."""
    name = _plain(locality or "")
    if name in _UNKNOWN_AREAS or name in _TALUKA_NAMES:      # a taluka name says nothing about the area in it
        return None
    canon = _ALIASES.get(name)
    if canon is None:                                        # "वजिराबादमध्ये" and similar
        canon = next((c for c, _, rx in place_extractor._LOCALITY_RES if rx.fullmatch(name)), None)
    if canon in _LANDMARKS:
        return None
    latin = canon or place_extractor._clean_name(name)
    words = tuple(_fold(w) for w in re.findall(r"\w+", latin.lower()) if w not in _AREA_FILLER)
    return (canon, words) if words else None


@lru_cache(maxsize=16384)
def areas_conflict(loc_a: Optional[str], loc_b: Optional[str]) -> bool:
    """True only when both areas are known and clearly different."""
    na, nb = _plain(loc_a or ""), _plain(loc_b or "")
    if na and nb and na not in _UNKNOWN_AREAS and nb not in _UNKNOWN_AREAS:
        ca = _ALIASES.get(na) or next((c for c, _, rx in place_extractor._LOCALITY_RES if rx.fullmatch(na)), None)
        cb = _ALIASES.get(nb) or next((c for c, _, rx in place_extractor._LOCALITY_RES if rx.fullmatch(nb)), None)
        ga, gb = _LANDMARK_GROUPS.get(ca), _LANDMARK_GROUPS.get(cb)
        if ga and gb:
            return ga != gb
        if ga or gb:
            other_words = set(re.findall(r"\w+", nb if ga else na))
            if other_words & _SPECIFIC_PLACE_SUFFIXES:
                return True
    a, b = _area_key(loc_a), _area_key(loc_b)
    if a is None or b is None:
        return False
    (canon_a, x), (canon_b, y) = a, b
    if canon_a and canon_b:                                  # both in the gazetteer: it is decisive,
        return canon_a != canon_b and not (set(x) < set(y) or set(y) < set(x))   # except "Taroda" / "Taroda Khurd"
    if re.findall(r"\d+", " ".join(x)) != re.findall(r"\d+", " ".join(y)):
        return True                                          # Ward 3 is not Ward 8
    if "".join(x) == "".join(y) or set(x) <= set(y) or set(y) <= set(x):
        return False
    return not (len(x) == len(y) and all(SequenceMatcher(None, p, q).ratio() >= 0.8 for p, q in zip(x, y)))


# --- Same area, for the recurrence hint ------------------------------------------------------------------------------
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# generic words written in Marathi/Hindi, or two ways in English; "" means the word adds nothing
_AREA_WORDS = {"वॉर्ड": "ward", "वार्ड": "ward", "प्रभाग": "ward", "prabhag": "ward", "कॉलनी": "colony", "कॉलोनी": "colony",
               "कालनी": "colony", "रोड": "road", "रस्ता": "road", "चौक": "chowk", "गल्ली": "galli", "गली": "galli",
               "gali": "galli", "gully": "galli", "सेक्टर": "sector", "प्लॉट": "plot", "फेज": "phase", "नंबर": "",
               "क्रमांक": "", "क्र": "", "नं": "", "no": "", "number": "", "जवळ": "", "समोर": "", "पास": "", "के": ""}
_DEV_CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलळवशषसह",
                           "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l l v sh sh s h".split()))
_DEV_VOWELS = dict(zip("अआइईउऊऋएऐओऔऑ", "a aa i ee u oo ru e ai o au o".split()))
_DEV_MATRAS = dict(zip("ािीुूृेैोौॉॅ", "aa i ee u oo ru e ai o au o e".split()))
_NUMBERED_PART = re.compile(r"(?:\b(?:ward|sector|plot|galli|lane|phase)\s*)?\b\d+[a-z]?\b")


def _romanise(word: str) -> str:
    """Rough Latin spelling of a Devanagari name, close enough for a fuzzy comparison."""
    out, schwa = [], False
    for ch in word:
        if ch in _DEV_CONSONANTS:
            out.append(("a" if schwa else "") + _DEV_CONSONANTS[ch])
            schwa = True
        elif ch in _DEV_MATRAS:
            out.append(_DEV_MATRAS[ch])
            schwa = False
        elif ch in "ंँ":
            out.append(("a" if schwa else "") + "n")
            schwa = False
        elif ch == "्":
            schwa = False
        elif ch != "\u093c":
            out.append(("a" if schwa else "") + _DEV_VOWELS.get(ch, ch))
            schwa = False
    return "".join(out)                  # the final inherent "a" is silent


def _recurrence_area(locality: Optional[str]) -> str:
    """One Latin form of an area name, so Marathi/Hindi and English spellings can be compared."""
    name = _plain((locality or "").translate(_DEV_DIGITS))
    for canon, _, rx in place_extractor._LOCALITY_RES:
        name = rx.sub(lambda m: m.group(0) if m.group(0).isascii() else canon.lower(), name)
    name = normalize_locality(name)
    words = []
    for w in re.split(r"[\s,.\-/()]+", name):
        w = _AREA_WORDS.get(w, w)
        if w:
            words.append(w if w.isascii() else _romanise(w))
    name = re.sub(r"\b0+(?=\d)", "", " ".join(words))
    canon = _ALIASES.get(name)
    return canon.lower() if canon else name


def _same_recurrence_area(loc_a: Optional[str], loc_b: Optional[str]) -> bool:
    a, b = _recurrence_area(loc_a), _recurrence_area(loc_b)
    if not a or not b:
        return False
    if a == b:
        return True
    num_a, num_b = re.findall(r"\d+[a-z]?", a), re.findall(r"\d+[a-z]?", b)
    if num_a and num_b and num_a != num_b:
        return False                                          # Ward 3 is not Ward 8
    if bool(num_a) != bool(num_b):                            # "Shivaji Nagar Ward 3" is inside "Shivaji Nagar"
        a, b = (" ".join(_NUMBERED_PART.sub(" ", x).split()) for x in (a, b))
        if not a or not b:
            return False
    if _area_key(a) and _area_key(b):
        return not areas_conflict(a, b)
    return fuzzy_locality_sim(a, b) >= 0.70                   # landmarks and taluka names


def _different_areas(a: Grievance, b: Grievance, place) -> bool:
    return place.kind != "LIKELY" and areas_conflict(a.locality, b.locality)    # LIKELY: GPS shows the same spot


def _match_text(g: Grievance) -> str:
    return (g.normalized_text or g.raw_text or "").strip()


def calculate_token_similarity(text1: str, text2: str) -> float:
    """Calculates Jaccard/overlap similarity between two normalized text token sets."""
    return _jaccard(set(tokenize(text1)), set(tokenize(text2)))


def _jaccard(s1: set, s2: set) -> float:
    if not s1 or not s2:
        return 0.0
    return round(len(s1 & s2) / len(s1 | s2), 3)


def compute_composite_similarity(
    g1: Grievance,
    g2: Grievance,
    window_days: int = 15,
) -> float:
    t1, t2 = _match_text(g1), _match_text(g2)
    text_sim = 0.65 * embedding_engine.pair_similarity(t1, t2) + 0.35 * calculate_token_similarity(t1, t2)
    return _score(g1, g2, text_sim, place_match.compare(g1, g2), window_days)


def _score(g1: Grievance, g2: Grievance, text_sim: float, place, window_days: int) -> float:
    a, b = _area_key(g1.locality), _area_key(g2.locality)
    # unknown areas prove nothing; known ones are compared in Latin letters, so scripts and spellings agree
    loc_sim = fuzzy_locality_sim(" ".join(a[1]), " ".join(b[1])) if a and b else 0.0
    if place.kind == "LIKELY":          # positions say they are the same spot, whatever the area is called
        loc_sim = max(loc_sim, 0.9)

    c1 = g1.created_at.replace(tzinfo=timezone.utc) if g1.created_at and g1.created_at.tzinfo is None else (g1.created_at or datetime.now(timezone.utc))
    c2 = g2.created_at.replace(tzinfo=timezone.utc) if g2.created_at and g2.created_at.tzinfo is None else (g2.created_at or datetime.now(timezone.utc))
    days_apart = abs((c1 - c2).total_seconds()) / 86400.0
    time_sim = max(0.0, 1.0 - (days_apart / max(window_days, 1)))

    if g1.category_id and g1.category_id == g2.category_id:
        cat_compat = 1.0
    elif g1.department_id and g1.department_id == g2.department_id:
        cat_compat = 0.75
    else:
        cat_compat = 0.0

    score = (0.50 * text_sim) + (0.25 * loc_sim) + (0.15 * cat_compat) + (0.10 * time_sim)
    if settings.E5_DUP_ENABLED:
        try:
            from app.services import e5_duplicates
            feats = e5_duplicates.extract_features(
                raw_a=g1.raw_text or "", raw_b=g2.raw_text or "",
                norm_a=_match_text(g1), norm_b=_match_text(g2),
                taluka_a=g1.taluka, locality_a=g1.locality,
                taluka_b=g2.taluka, locality_b=g2.locality,
                cat_a=g1.category_id, cat_b=g2.category_id,
                dept_a=g1.department_id, dept_b=g2.department_id,
                days_apart=days_apart, window_days=window_days,
                current_text_sim=text_sim,
            )
            prob = e5_duplicates.predict_probability(feats)
            if prob is not None:
                score = prob
        except Exception:
            pass
    if cat_compat == 0.0 and text_sim < settings.CLUSTER_CROSS_CATEGORY_MIN_TEXT_SIM:
        # Different category AND different department: shared place words ("near the bus stand") must not group
        # unrelated problems. Only a near-identical text (a mis-categorised duplicate) may cross that line.
        score = min(score, 0.40)
    if g1.geohash and g2.geohash and g1.geohash == g2.geohash and g1.department_id == g2.department_id:
        score = min(1.0, score + 0.12)
    # a shared area name must not group reports from different places, nor identical words from different areas
    if place.kind == "SEPARATE" or _different_areas(g1, g2, place):
        score = min(score, 0.40)
    return round(score, 4)


def _photo_distances(ref: str, others: list, db: Session) -> Dict[str, int]:
    """Closest photo-hash distance from `ref` to each other case. Cases without photos are absent."""
    mine = [h for (h,) in db.query(Attachment.phash)
            .filter(Attachment.grievance_id == ref, Attachment.phash.isnot(None)).all()]
    best: Dict[str, int] = {}
    if not mine or not others:
        return best
    for other, phash in (db.query(Attachment.grievance_id, Attachment.phash)
                         .filter(Attachment.grievance_id.in_(others), Attachment.phash.isnot(None)).all()):
        d = min(hamming_distance(h, phash) for h in mine)
        best[other] = min(d, best.get(other, d))
    return best


_RESOLVED = ("RESOLVED", "CITIZEN_SATISFIED", "CLOSED")
_INFO_ANSWER = "RULE_07_INFORMATION_AUTO_RESOLVE"      # a question answered, not a fault resolved


def _not_info_answer():
    return or_(Grievance.policy_rule.is_(None), Grievance.policy_rule != _INFO_ANSWER)
_GENERIC_PLACES = {"", "general area", "unknown", "na", "n/a"}


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def _resolved_at(g: Grievance, db: Session):
    """When the case was last marked resolved, from its history. No record means it does not count."""
    for state in _RESOLVED:
        row = (db.query(StatusHistory)
               .filter(StatusHistory.grievance_id == g.reference_no, StatusHistory.to_status == state)
               .order_by(StatusHistory.id.desc()).first())
        if row is not None:
            return _utc(row.timestamp)
    return None


def _usable_position(g: Grievance) -> bool:
    return location.usable_position(g, settings.RECURRENCE_MAX_ACCURACY_M)


def _same_area_name(a: str, b: str) -> bool:
    """Stricter than fuzzy_locality_sim, which treats "Ward 3" and "Ward 8" as alike: every word must match
    (small spelling differences allowed) and numbers must be identical."""
    def words(name):
        return [w for w in normalize_locality(name).split() if w not in ("near", "opposite", "opp", "behind")]
    x, y = words(a), words(b)
    if not x or len(x) != len(y):
        return False
    return all(p == q or (not any(c.isdigit() for c in p + q) and SequenceMatcher(None, p, q).ratio() >= 0.85)
               for p, q in zip(x, y))


def _same_place(a: Grievance, b: Grievance) -> bool:
    if (a.taluka or "").strip().lower() != (b.taluka or "").strip().lower():
        return False
    if _usable_position(a) and _usable_position(b):
        return geo.haversine_m(a.latitude, a.longitude, b.latitude, b.longitude) <= settings.RECURRENCE_RADIUS_M
    for g in (a, b):
        name = (g.locality or "").strip().lower()
        if name in _GENERIC_PLACES or name == (g.taluka or "").strip().lower():
            return False
    # strict word-for-word match (this one can raise urgency), after Marathi/Hindi names are put in English
    if not _same_area_name(_recurrence_area(a.locality), _recurrence_area(b.locality)):
        return False
    text_a = (a.normalized_text or a.raw_text or "").strip()
    text_b = (b.normalized_text or b.raw_text or "").strip()
    return embedding_engine.pair_similarity(text_a, text_b) >= settings.RECURRENCE_MIN_SIMILARITY


def _escalate_urgency_one_step(g: Grievance, db: Session, input_id: str) -> Optional[str]:
    """One level up (max L5) for new duplicate or recurrence evidence."""
    return urgency.step_up(db, g, input_id=input_id, source="duplicate", reason="matching report")


def is_sensitive_case(g: Grievance, db: Session, categories: Optional[dict] = None) -> bool:
    """The same definition the agent platform uses (category flags, masked identity, sensitive hold)."""
    from app.agents.runtime.caseview import is_sensitive
    cache = {} if categories is None else categories      # one lookup per category in a scan
    if g.category_id and g.category_id not in cache:
        cache[g.category_id] = db.query(Category).filter(Category.category_id == g.category_id).first()
    return is_sensitive(g, cache.get(g.category_id))


def _duplicate_agent_on() -> bool:
    return bool(settings.DUP_AI_ENABLED or (settings.AGENTS_ENABLED and settings.AGENT_DUPLICATE_ENABLED))


def is_private(g: Grievance, db: Session) -> bool:
    return is_sensitive_case(g, db)


def is_approved_member(m: IncidentMember) -> bool:
    """A suggestion (citizen join or AI match) counts only once an officer confirms it. The other rows
    (the group's first report, older data) were never waiting for approval."""
    return m.status != "REJECTED" and (not m.raise_on_confirm or m.status == "CONFIRMED")


def approved_refs(db: Session, incident_id: int) -> List[str]:
    db.flush()
    rows = (db.query(IncidentMember).filter(IncidentMember.incident_id == incident_id)
            .order_by(IncidentMember.id).all())
    return [m.grievance_id for m in rows if is_approved_member(m)]


def recount_incident(db: Session, incident: Incident) -> int:
    """report_count = distinct citizens over the approved members."""
    refs = approved_refs(db, incident.id)
    citizens = {c for (c,) in db.query(Grievance.citizen_id).filter(Grievance.reference_no.in_(refs)).all() if c}
    incident.report_count = max(1, len(citizens) or len(refs))
    return incident.report_count


def undo_approval(db: Session, incident: Incident, released_ref: str, actor: str) -> None:
    """Follow-up when an approved member leaves a group: count, combined work order, officer flag.
    Priority and deadlines are never changed here. No commit."""
    recount_incident(db, incident)
    refs = approved_refs(db, incident.id)
    for wo in db.query(WorkOrder).filter(WorkOrder.grievance_id == incident.root_grievance_id).all():
        try:
            payload = json.loads(wo.payload or "{}")
        except ValueError:
            continue
        if payload.get("incident_id") == incident.id:
            payload["linked_grievances"] = refs
            wo.payload = json.dumps(payload)
    still_confirmed = db.query(IncidentMember.id).filter(
        IncidentMember.incident_id == incident.id, IncidentMember.status == "CONFIRMED",
        IncidentMember.grievance_id != incident.root_grievance_id).first()
    if incident.status == "CONFIRMED" and not still_confirmed:
        incident.status = "SUGGESTED"
    for ref in dict.fromkeys((released_ref, incident.root_grievance_id)):
        g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
        if g is None or is_sensitive_case(g, db):       # a sensitive hold keeps its own review reason
            continue
        urgency.flag(db, g, (urgency.DUP_CHECK,), actor=actor)
        db.add(AuditLog(actor=actor, tool_action="duplicate_link_undone", affected_record=ref,
                        policy_rule="RULE_DUPLICATE_UNDO",
                        summary="An approved duplicate link was undone. Priority was not lowered; an officer must check it."))


class DuplicateClusteringEngine:
    def _is_rejected_pair(self, ref_a: str, ref_b: str, db: Session) -> bool:
        """Checks if ref_a was explicitly rejected from an incident containing ref_b (or vice versa)."""
        rejected_inc_ids = [
            m.incident_id
            for m in db.query(IncidentMember)
            .filter(IncidentMember.grievance_id == ref_a, IncidentMember.status == "REJECTED")
            .all()
        ]
        if rejected_inc_ids:
            hit = (
                db.query(IncidentMember)
                .filter(
                    IncidentMember.incident_id.in_(rejected_inc_ids),
                    IncidentMember.grievance_id == ref_b,
                )
                .first()
            )
            if hit:
                return True
        if _duplicate_agent_on():
            from app.agents.duplicate.service import is_different
            return is_different(db, ref_a, ref_b)
        return False

    def find_best_match(
        self,
        grievance: Grievance,
        db: Session,
        similarity_threshold: Optional[float] = None,
        window_days: Optional[int] = None,
    ):
        """READ-ONLY duplicate scan: returns (best_candidate_or_None, score). Writes nothing."""
        found = self.ranked_matches(grievance, db, similarity_threshold, window_days)
        return found[0] if found else (None, -1.0)

    def ranked_matches(
        self,
        grievance: Grievance,
        db: Session,
        similarity_threshold: Optional[float] = None,
        window_days: Optional[int] = None,
    ) -> list:
        """READ-ONLY: every (candidate, score) at or above the threshold, best first. Sensitive cases never match."""
        from app.services.auto_resolve import is_question_only      # imported here: avoids an import cycle
        categories: dict = {}
        if is_sensitive_case(grievance, db, categories) or is_question_only(grievance.raw_text):
            return []
        default_thr = settings.E5_DUP_THRESHOLD if settings.E5_DUP_ENABLED else settings.CLUSTER_SIMILARITY_THRESHOLD
        thr = similarity_threshold if similarity_threshold is not None else default_thr
        win = window_days if window_days is not None else settings.CLUSTER_WINDOW_DAYS
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=win)

        # Candidate pool: filtered in the database. Deliberately not by category (mis-filed duplicates must group).
        query = db.query(Grievance).filter(
            Grievance.id != grievance.id,
            Grievance.created_at >= cutoff,
            Grievance.status.in_(["RECEIVED", "TRIAGED", "IN_PROGRESS", "SENSITIVE_HOLD"]),
        )
        tal_low = (grievance.taluka or "").strip().lower()
        if tal_low:
            query = query.filter(func.lower(func.trim(Grievance.taluka)) == tal_low)
        else:
            query = query.filter(or_(Grievance.taluka.is_(None), func.trim(Grievance.taluka) == ""))

        pool = []                                   # (candidate, place verdict) that may still match
        for candidate in query.all():
            if is_sensitive_case(candidate, db, categories) or is_question_only(candidate.raw_text):
                continue
            place = place_match.compare(grievance, candidate)
            if place.kind == "SEPARATE" or _different_areas(grievance, candidate, place):
                continue            # not even a matching photo makes two different places one incident
            pool.append((candidate, place))
        if not pool:
            return []

        rejected = self._rejected_partners(grievance.reference_no, db)
        pool = [(c, p) for c, p in pool if c.reference_no not in rejected]
        photos = _photo_distances(grievance.reference_no, [c.reference_no for c, _ in pool], db)

        # every text is vectorised and tokenised once, not once per pair
        text = _match_text(grievance)
        others = [_match_text(c) for c, _ in pool]
        sems = embedding_engine.similarities(text, others)
        tokens = set(tokenize(text))
        token_sets = {t: set(tokenize(t)) for t in set(others)}

        found = []
        for (candidate, place), other, sem in zip(pool, others, sems):
            text_sim = 0.65 * sem + 0.35 * _jaccard(tokens, token_sets[other])
            sim = _score(grievance, candidate, text_sim, place, win)
            h_dist = photos.get(candidate.reference_no)
            if h_dist is not None and h_dist <= 12:
                # Visual phash match boosts similarity even across different wording/languages
                sim = max(sim, round(1.0 - (h_dist / 64.0), 4))
            if sim >= thr:
                found.append((candidate, sim))

        found = self._drop_conflicting_groups(grievance, found, db)
        if settings.E5_DUP_ORDER_ENABLED and found:
            try:
                from app.services import e5_duplicates
                pscores = e5_duplicates.pattern_scores(
                    grievance.raw_text or "",
                    [c.raw_text or "" for c, _ in found],
                )
                if pscores is not None and len(pscores) == len(found):
                    paired = sorted(
                        zip(found, pscores),
                        key=lambda item: (-item[1], -item[0][1]),
                    )
                    return [pair for pair, _ in paired]
            except Exception:
                pass
        return sorted(found, key=lambda pair: -pair[1])       # stable: ties keep query order, as before

    def top_suggestions(self, grievance: Grievance, db: Session, limit: int = 3) -> tuple[list, str]:
        """Return up to `limit` duplicate suggestions for an officer, and which ranker ordered them."""
        found = self.ranked_matches(grievance, db)
        mine = self.incident_of(grievance.reference_no, db)
        if mine:
            confirmed_in_mine = {
                m.grievance_id
                for m in db.query(IncidentMember)
                .filter(IncidentMember.incident_id == mine.id, IncidentMember.status == "CONFIRMED")
                .all()
            }
            found = [(c, s) for c, s in found if c.reference_no not in confirmed_in_mine]
        ordered_by = "current"
        if settings.E5_DUP_ORDER_ENABLED and found:
            try:
                from app.services import e5_duplicates
                pscores = e5_duplicates.pattern_scores(
                    grievance.raw_text or "",
                    [c.raw_text or "" for c, _ in found],
                )
                if pscores is not None and len(pscores) == len(found):
                    ordered_by = "e5_pattern"
            except Exception:
                pass
        return found[:limit], ordered_by

    def _rejected_partners(self, ref: str, db: Session) -> set:
        """Every reference an officer (or the Duplicate Agent) has said is not the same as `ref`."""
        mine = dict(db.query(IncidentMember.incident_id, IncidentMember.status)
                    .filter(IncidentMember.grievance_id == ref).all())
        out = set()
        if mine:
            rows = db.query(IncidentMember).filter(IncidentMember.incident_id.in_(list(mine))).all()
            out = {m.grievance_id for m in rows
                   if m.grievance_id != ref and "REJECTED" in (m.status, mine[m.incident_id])}
        if _duplicate_agent_on():
            from app.agents.duplicate.service import different_from
            out |= different_from(db, ref)
        return out

    def _drop_conflicting_groups(self, grievance: Grievance, found: list, db: Session) -> list:
        """A candidate with no known area may already sit in a group from another area: joining through it
        would group the two areas after all."""
        if not found or _area_key(grievance.locality) is None:
            return found
        refs = [c.reference_no for c, _ in found]
        groups = dict(db.query(IncidentMember.grievance_id, IncidentMember.incident_id)
                      .join(Incident, Incident.id == IncidentMember.incident_id)
                      .filter(IncidentMember.grievance_id.in_(refs), IncidentMember.status != "REJECTED",
                              Incident.status.in_(["SUGGESTED", "CONFIRMED"])).all())
        if not groups:
            return found
        blocked = self._conflicting_incidents(grievance, set(groups.values()), db)
        return [(c, s) for c, s in found if groups.get(c.reference_no) not in blocked]

    def _conflicting_incidents(self, grievance: Grievance, incident_ids: set, db: Session) -> set:
        rows = (db.query(IncidentMember.incident_id, Grievance)
                .join(Grievance, Grievance.reference_no == IncidentMember.grievance_id)
                .filter(IncidentMember.incident_id.in_(list(incident_ids)), IncidentMember.status != "REJECTED",
                        Grievance.reference_no != grievance.reference_no).all())
        return {i for i, g in rows if _different_areas(grievance, g, place_match.compare(grievance, g))}

    def check_and_cluster(
        self,
        grievance: Grievance,
        db: Session,
        similarity_threshold: Optional[float] = None,
        window_days: Optional[int] = None,
    ) -> Optional[Incident]:
        """
        Scans all recent open grievances in the same taluka within window_days,
        scores every candidate, and attaches to the best match above threshold.
        """
        if grievance.status == "RESOLVED" and grievance.policy_rule == _INFO_ANSWER:
            return None
        best_candidate, best_sim = self.find_best_match(grievance, db, similarity_threshold, window_days)
        if not best_candidate:
            return None

        incident, added = self._attach(grievance, best_candidate, best_sim, db)
        if added:
            db.add(AuditLog(
                actor="AI_DUPLICATE_ENGINE",
                model_name=embedding_engine.last_model,
                tool_action="suggest_incident_cluster",
                affected_record=grievance.reference_no,
                confidence=best_sim,
                policy_rule="RULE_SUGGESTED_DUPLICATE_GROUP",
                summary=(
                    f"Grievance {grievance.reference_no} suggested for Incident #{incident.id} "
                    f"(matches {best_candidate.reference_no} in {grievance.locality or 'Nanded'}, score: {best_sim:.2f}). "
                    f"Urgency unchanged until an officer confirms; report_count={incident.report_count}. "
                    f"Preserved independent ticket record."
                ),
            ))
            db.commit()
        return incident

    def incident_of(self, reference_no: str, db: Session) -> Optional[Incident]:
        """The live incident this case belongs to, if any."""
        return (
            db.query(Incident)
            .join(IncidentMember, IncidentMember.incident_id == Incident.id)
            .filter(
                IncidentMember.grievance_id == reference_no,
                IncidentMember.status != "REJECTED",
                Incident.status.in_(["SUGGESTED", "CONFIRMED"]),
            )
            .first()
        )

    def _attach(self, grievance: Grievance, best_candidate: Grievance, best_sim: float, db: Session):
        """Put `grievance` into the SUGGESTED group of `best_candidate`. Returns (incident, newly_added).
        No escalation and no commit: the caller decides both."""
        now = datetime.now(timezone.utc)
        from app.services.token_service import ensure_grievance_token, adopt_incident_token
        ensure_grievance_token(best_candidate, db)
        ensure_grievance_token(grievance, db)

        # Find the exact Incident containing best_candidate (fixes B5e)
        incident = self.incident_of(best_candidate.reference_no, db)

        if not incident:
            incident = Incident(
                root_grievance_id=best_candidate.reference_no,
                category_id=best_candidate.category_id or grievance.category_id or "C001",
                taluka=grievance.taluka or "Nanded",
                locality=grievance.locality or "General Area",
                geohash=best_candidate.geohash or grievance.geohash,
                incident_token=best_candidate.incident_token,
                report_count=1,
                status="SUGGESTED",
                created_at=now,
            )
            db.add(incident)
            db.flush()

            db.add(IncidentMember(
                incident_id=incident.id,
                grievance_id=best_candidate.reference_no,
                similarity=1.0,
                status="SUGGESTED",
            ))

        existing_member = (
            db.query(IncidentMember)
            .filter(
                IncidentMember.incident_id == incident.id,
                IncidentMember.grievance_id == grievance.reference_no,
            )
            .first()
        )
        if existing_member:
            return incident, False
        place = place_match.compare(grievance, best_candidate)
        matched_task_id = None
        if settings.MULTI_CATEGORY_ENABLED:
            from app.db.models import GrievanceTask
            t = (
                db.query(GrievanceTask)
                .filter(GrievanceTask.reference_no == grievance.reference_no,
                        GrievanceTask.category_id == (incident.category_id or grievance.category_id or ""),
                        GrievanceTask.status != "CANCELLED")
                .first()
            )
            if t is None:
                t = (
                    db.query(GrievanceTask)
                    .filter(GrievanceTask.reference_no == grievance.reference_no, GrievanceTask.status != "CANCELLED")
                    .order_by(GrievanceTask.id)
                    .first()
                )
            matched_task_id = t.id if t else None
        db.add(IncidentMember(
            incident_id=incident.id,
            grievance_id=grievance.reference_no,
            similarity=best_sim,
            status="SUGGESTED",
            raise_on_confirm=True,      # urgency rises when an officer confirms, not before
            location_verdict=place.kind,
            match_reason=place.reason[:200] or None,
            task_id=matched_task_id,
        ))
        recount_incident(db, incident)
        if not incident.incident_token:
            incident.incident_token = best_candidate.incident_token
        return incident, True

    def suggest_pair(self, a: Grievance, b: Grievance, db: Session):
        """A match found by the Duplicate Agent: SUGGESTED group, NO escalation (that waits for an officer).
        Returns (incident, joiner_reference) or None when nothing may be created. No commit."""
        from app.services.auto_resolve import is_question_only
        if is_sensitive_case(a, db) or is_sensitive_case(b, db) or is_question_only(a.raw_text) or is_question_only(b.raw_text):
            return None
        group_a, group_b = self.incident_of(a.reference_no, db), self.incident_of(b.reference_no, db)
        if group_a and group_b:
            return None                      # two groups (or already together): merging is not done here
        joiner, anchor = (b, a) if group_a else (a, b)
        if _different_areas(a, b, place_match.compare(a, b)):
            return None
        group = group_a or group_b
        if group and self._conflicting_incidents(joiner, {group.id}, db):
            return None
        incident, added = self._attach(joiner, anchor, compute_composite_similarity(a, b), db)
        return (incident, joiner.reference_no) if added else None

    def detect_recurrence(self, grievance: Grievance, db: Session, narrow=None) -> Optional[Dict[str, Any]]:
        """Checks if a similar issue in the same taluka+locality was resolved in the last N days."""
        if is_private(grievance, db):
            return None
        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.CLUSTER_RECURRENCE_DAYS)
        resolved = (
            db.query(Grievance)
            .filter(
                Grievance.id != grievance.id,
                Grievance.status.in_(["RESOLVED", "CITIZEN_SATISFIED", "CLOSED"]),
                _not_info_answer(),
                Grievance.updated_at >= cutoff,
            )
        )
        if narrow is not None:      # e.g. only the viewing officer's departments
            resolved = narrow(resolved)
        resolved = resolved.all()
        tal_low = (grievance.taluka or "").strip().lower()
        t1 = (grievance.normalized_text or grievance.raw_text or "").strip()
        for prev in resolved:
            if tal_low and (prev.taluka or "").strip().lower() != tal_low:
                continue
            if is_private(prev, db):                  # never name a sensitive case as the earlier one
                continue
            if not _same_recurrence_area(grievance.locality, prev.locality):
                continue
            t2 = (prev.normalized_text or prev.raw_text or "").strip()
            if embedding_engine.pair_similarity(t1, t2) >= 0.45:
                return {
                    "possible_recurrence": True,
                    "prior_reference_no": prev.reference_no,
                    "prior_resolved_at": prev.updated_at.isoformat() if prev.updated_at else None,
                    "note": f"Possible recurrence of recently resolved {prev.reference_no} in {prev.locality}.",
                }
        return None

    def resolved_same_problem(self, grievance: Grievance, db: Session) -> List[str]:
        """Live cases with the same problem at the same place, resolved within the window before this report.
        Open cases never count, and neither does the historical corpus. Sensitive cases are not matched."""
        if is_private(grievance, db) or not grievance.category_id:
            return []
        filed = _utc(grievance.created_at) or datetime.now(timezone.utc)
        since = filed - timedelta(days=settings.CLUSTER_RECURRENCE_DAYS)
        rows = (db.query(Grievance)
                .filter(Grievance.id != grievance.id, Grievance.category_id == grievance.category_id,
                        Grievance.status.in_(_RESOLVED), _not_info_answer())
                .all())
        found = []
        for prev in rows:
            done = _resolved_at(prev, db)
            if done is None or not since <= done <= filed or is_private(prev, db):
                continue
            if _same_place(grievance, prev):
                found.append((done, prev.reference_no))
        return [ref for _, ref in sorted(found, reverse=True)]

    def verify_recurrence_claim(self, grievance: Grievance, db: Session) -> Dict[str, Any]:
        """A citizen says the problem keeps recurring. Urgency rises one level (never above L5, once per case)
        only if the same problem at the same place was recently resolved. Otherwise the claim is just recorded."""
        matches = self.resolved_same_problem(grievance, db)
        verified = bool(matches)
        grievance.citizen_flagged_recurring = True
        grievance.recurrence_verified = verified
        raised = bool(verified and _escalate_urgency_one_step(grievance, db, "recurrence"))
        if not verified:
            note = ("Citizen says this keeps recurring. No recently resolved report of the same problem at this "
                    "place was found; urgency not raised.")
        else:
            note = (f"Citizen says this keeps recurring. Same problem here resolved within the last "
                    f"{settings.CLUSTER_RECURRENCE_DAYS} days ({', '.join(matches[:3])}). "
                    + ("Urgency raised one level." if raised else "Urgency not raised (already at L5 or higher, "
                       "or this claim was already counted)."))
        grievance.recurrence_note = note
        db.add(AuditLog(
            actor="AI_RECURRENCE_EVALUATOR",
            tool_action="verify_recurrence_claim",
            affected_record=grievance.reference_no,
            confidence=1.0 if verified else 0.0,
            policy_rule="RULE_RECURRENCE_VERIFICATION",
            summary=note,
        ))
        db.commit()
        return {"verified": verified, "raised": raised, "matching_past_count": len(matches),
                "prior_reference_nos": matches[:5], "note": note}

    def confirm_member(self, member_id: int, officer_name: str, db: Session) -> bool:
        """Officer confirms duplicate grouping -> consolidates work order & notifies each member."""
        member = db.query(IncidentMember).filter(IncidentMember.id == member_id).first()
        if not member:
            return False
        now = datetime.now(timezone.utc)
        member.status = "CONFIRMED"
        member.confirmed_by = officer_name
        member.confirmed_at = now

        incident = db.query(Incident).filter(Incident.id == member.incident_id).first()
        if incident:
            incident.status = "CONFIRMED"
            members = (
                db.query(IncidentMember)
                .filter(IncidentMember.incident_id == incident.id, IncidentMember.status != "REJECTED")
                .all()
            )
            # An AI-found member is linked only by its own confirmation, never by confirming a neighbour.
            members = [m for m in members if not (m.raise_on_confirm and m.status != "CONFIRMED")]
            member_refs = [m.grievance_id for m in members]
            if member.raise_on_confirm:
                new_g = db.query(Grievance).filter(Grievance.reference_no == member.grievance_id).first()
                if new_g and incident.root_grievance_id != new_g.reference_no:
                    root = db.query(Grievance).filter(Grievance.reference_no == incident.root_grievance_id).first()
                    if root:
                        # Count distinct citizens already confirmed (including root) before this member
                        prior_refs = {incident.root_grievance_id} | {
                            m.grievance_id for m in members if m.grievance_id != new_g.reference_no
                        }
                        prior_citizens = {
                            c for (c,) in db.query(Grievance.citizen_id)
                            .filter(Grievance.reference_no.in_(list(prior_refs))).all()
                            if c
                        }
                        if not new_g.citizen_id or new_g.citizen_id not in prior_citizens:
                            # One pair raises each report once, and never past an officer's lowering.
                            from app.agents.duplicate.service import raise_once
                            raise_once(db, new_g, root)
                            raise_once(db, root, new_g)
                        from app.services.token_service import adopt_incident_token
                        allow_full_token = True
                        if settings.MULTI_CATEGORY_ENABLED:
                            from app.db.models import GrievanceTask
                            root_cats = {
                                c for (c,) in db.query(GrievanceTask.category_id)
                                .filter(GrievanceTask.reference_no == root.reference_no, GrievanceTask.status != "CANCELLED").all()
                                if c
                            }
                            new_cats = {
                                c for (c,) in db.query(GrievanceTask.category_id)
                                .filter(GrievanceTask.reference_no == new_g.reference_no, GrievanceTask.status != "CANCELLED").all()
                                if c
                            }
                            if root_cats and new_cats and root_cats != new_cats:
                                allow_full_token = False
                        if allow_full_token:
                            adopt_incident_token(new_g, incident, db)
                all_confirmed_refs = {incident.root_grievance_id} | set(member_refs)
                distinct_citizens = {
                    c for (c,) in db.query(Grievance.citizen_id)
                    .filter(Grievance.reference_no.in_(list(all_confirmed_refs))).all()
                    if c
                }
                incident.report_count = max(1, len(distinct_citizens)) if distinct_citizens else len(members)
            root_g = db.query(Grievance).filter(Grievance.reference_no == incident.root_grievance_id).first()
            dept_id = root_g.department_id if root_g and root_g.department_id else "D001"
            dept = db.query(Department).filter(Department.department_id == dept_id).first()

            # Create or update ONE consolidated work order for the incident
            wo_tag = f"WO-INC-{incident.id}"
            existing_wo = (
                db.query(WorkOrder).filter(
                    WorkOrder.grievance_id == root_g.reference_no,
                    WorkOrder.department_id == dept_id,
                ).first()
                if root_g
                else None
            )
            if root_g:
                payload = {
                    "work_order_id": wo_tag,
                    "incident_id": incident.id,
                    "linked_grievances": member_refs,
                    "department": dept.department_name if dept else dept_id,
                    "assignee": root_g.assigned_to or "Duty Officer",
                    "location": "PROTECTED" if root_g.identity_mask else f"{incident.locality}, {incident.taluka}",
                    "timestamp": now.isoformat(),
                }
                if existing_wo:
                    existing_wo.payload = json.dumps(payload)
                else:
                    db.add(WorkOrder(
                        grievance_id=root_g.reference_no,
                        department_id=dept_id,
                        assignee=root_g.assigned_to or "Duty Officer",
                        mock_webhook_id=dept.mock_webhook_id if dept else f"MOCK-WEBHOOK-{dept_id}",
                        payload=json.dumps(payload),
                        status="DISPATCHED",
                    ))

            # Send each member their OWN notification (never exposing other complainants)
            for ref in member_refs:
                g = db.query(Grievance).filter(Grievance.reference_no == ref).first()
                if g:
                    msg = (
                        f"Your grievance {g.reference_no} has been linked to Incident #{incident.id} "
                        f"for coordinated field resolution. Your ticket remains tracked independently."
                    )
                    db.add(Notification(
                        grievance_id=g.reference_no,
                        channel="EMAIL_SIMULATED",
                        recipient=f"{g.citizen_id}@demo-citizen.gov.in",
                        message=msg,
                        status="SENT",
                    ))

            db.add(AuditLog(
                actor=officer_name,
                tool_action="confirm_incident_cluster",
                affected_record=f"INC-{incident.id}",
                confidence=member.similarity,
                policy_rule="RULE_CONFIRMED_CLUSTER_WORK_ORDER",
                summary=f"Officer {officer_name} confirmed Incident #{incident.id} ({len(member_refs)} tickets); consolidated WorkOrder {wo_tag} created.",
            ))

        from app.agents.duplicate.service import on_member_decided, publish_evidence
        matched = on_member_decided(db, member, confirmed=True)
        db.commit()
        publish_evidence(matched)
        return True

    def reject_member(self, member_id: int, officer_name: str, db: Session) -> bool:
        """Officer rejects duplicate grouping; remembered so pair is never re-suggested."""
        member = db.query(IncidentMember).filter(IncidentMember.id == member_id).first()
        if member:
            was_approved = member.status == "CONFIRMED"
            was_counted = is_approved_member(member)
            member.status = "REJECTED"
            member.raise_on_confirm = False         # a rejected match never raises urgency
            member.confirmed_by = officer_name
            member.confirmed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            from app.services.token_service import release_incident_token
            _g = db.query(Grievance).filter(Grievance.reference_no == member.grievance_id).first()
            if _g:
                release_incident_token(_g, db)
            from app.agents.duplicate.service import on_member_decided
            on_member_decided(db, member, confirmed=False)
            incident = db.get(Incident, member.incident_id)
            if incident is not None and was_approved:
                undo_approval(db, incident, member.grievance_id, officer_name)
            elif incident is not None and was_counted:
                recount_incident(db, incident)
            db.add(AuditLog(
                actor=officer_name,
                tool_action="reject_incident_cluster",
                affected_record=member.grievance_id,
                policy_rule="RULE_REJECTED_DUPLICATE_PAIR",
                summary=f"Officer {officer_name} rejected duplicate suggestion for {member.grievance_id} in Incident #{member.incident_id}.",
            ))
            db.commit()
            return True
        return False

    def decide_suggestion(
        self,
        grievance: Grievance,
        other: Grievance,
        approve: bool,
        officer_name: str,
        db: Session,
    ) -> dict:
        """Officer approves or rejects a suggested duplicate candidate without ever touching sensitive cases."""
        if is_sensitive_case(grievance, db) or is_sensitive_case(other, db):
            return {"ok": False, "reason": "sensitive_excluded"}
        if grievance.reference_no == other.reference_no:
            return {"ok": False, "reason": "same_case"}
        if other.reference_no in self._rejected_partners(grievance.reference_no, db):
            return {"ok": False, "reason": "already_rejected"}

        matches = self.ranked_matches(grievance, db)
        score = next((s for c, s in matches if c.reference_no == other.reference_no), 0.52)

        # If both already sit in the same active incident, act on the non-root member so the root stays intact.
        inc_g = self.incident_of(grievance.reference_no, db)
        inc_o = self.incident_of(other.reference_no, db)
        if inc_g and inc_o and inc_g.id == inc_o.id:
            target_ref = other.reference_no if inc_g.root_grievance_id == grievance.reference_no else grievance.reference_no
            member = (
                db.query(IncidentMember)
                .filter(IncidentMember.incident_id == inc_g.id, IncidentMember.grievance_id == target_ref)
                .first()
            )
            if not member:
                return {"ok": False, "reason": "member_missing"}
            if approve:
                ok = self.confirm_member(member.id, officer_name, db)
                return {"ok": ok, "status": "CONFIRMED", "incident_id": inc_g.id, "member_id": member.id}
            ok = self.reject_member(member.id, officer_name, db)
            return {"ok": ok, "status": "REJECTED", "incident_id": inc_g.id, "member_id": member.id}

        if approve:
            incident, _ = self._attach(grievance, other, score, db)
            member = (
                db.query(IncidentMember)
                .filter(IncidentMember.incident_id == incident.id, IncidentMember.grievance_id == grievance.reference_no)
                .first()
            )
            if not member:
                return {"ok": False, "reason": "member_missing"}
            ok = self.confirm_member(member.id, officer_name, db)
            return {"ok": ok, "status": "CONFIRMED", "incident_id": incident.id, "member_id": member.id}

        # Reject: attach `other` as a member against `grievance` and mark `other` REJECTED so `grievance` keeps its incident/token.
        incident, _ = self._attach(other, grievance, score, db)
        member = (
            db.query(IncidentMember)
            .filter(IncidentMember.incident_id == incident.id, IncidentMember.grievance_id == other.reference_no)
            .first()
        )
        if not member:
            return {"ok": False, "reason": "member_missing"}
        ok = self.reject_member(member.id, officer_name, db)
        return {"ok": ok, "status": "REJECTED", "incident_id": incident.id, "member_id": member.id}


DEPT_KEYWORD_RULES = [
    ("D001", ("pothole", "damaged road", "asphalt", "footpath", "sidewalk")),
    ("D002", ("water pipeline", "pipe leak", "pipe burst", "drinking water", "water supply", "tap dry")),
    ("D003", ("garbage", "waste collection", "trash", "litter", "open dumping", "blocked drainage", "sewage", "gutter", "drain overflowing")),
    ("D004", ("health centre", "phc", "hospital", "dispensary", "public toilet", "epidemic", "mosquito")),
    ("D005", ("streetlight", "street light", "electric pole", "bulb fused", "live wire", "exposed wire")),
    ("D006", ("land record", "7/12", "satbara", "certificate", "mutation", "revenue")),
    ("D007", ("gram panchayat", "sarpanch", "gramsevak", "village")),
    ("D008", ("public park", "garden", "playground", "municipal")),
    ("D010", ("welfare scheme", "pension", "scholarship", "disability")),
    ("D011", ("government school", "school infrastructure", "classroom", "teacher")),
    ("D012", ("bus stand", "bus stop", "bus shelter", "public transport")),
    ("D013", ("agriculture", "farmer", "crop", "irrigation", "canal")),
    ("D014", ("veterinary", "livestock", "cattle", "stray")),
    ("D015", ("ration shop", "fair price", "grain quota", "pds")),
    ("D019", ("flood", "flooding", "storm damage", "cyclone", "waterlogging")),
]


def detect_secondary_department(normalized_text: str, primary_dept_id: Optional[str]) -> Optional[str]:
    """Detects if a complaint clearly spans a second department so both departments can be notified."""
    low = (normalized_text or "").lower()
    for dept_id, kws in DEPT_KEYWORD_RULES:
        if dept_id == primary_dept_id:
            continue
        if any(k in low for k in kws):
            return dept_id
    return None


clustering_engine = DuplicateClusteringEngine()
