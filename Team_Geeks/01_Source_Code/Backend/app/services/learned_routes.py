"""Routing that learns from officer corrections.

An officer (or admin) says "this complaint should have been category X". That correction is stored, and from then on
complaints of the same kind are handled in two stages:

  TRIAL   - 1 or 2 similar corrections. A "known trouble spot": the ticket is NEVER auto-handled, and the language model
            gets the corrections as examples for a second opinion.
  TRUSTED - at least LEARN_PROMOTE_MIN similar corrections from at least LEARN_MIN_OFFICERS different people. The
            complaint is routed to the corrected category directly (confidence capped, officer still sees why).

Safeguards: only CONFIRMED corrections count; sensitive cases and sensitive categories are never learned; an admin can
reject a bad example; a rule whose tickets keep being corrected again is demoted to TRIAL on its own. The Category Master
stays the source of truth: we learn a CATEGORY and the department follows from it.
"""
import logging
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuditLog, Category, Grievance, HistoryGrievance, OfficerCorrection
from app.services.normalizer import CIVIC_STEM_MAP, detect_script_info, fold_devanagari, normalize_to_english

logger = logging.getLogger(__name__)

def represent(text: str) -> str:
    """One comparable form for any complaint: its own words plus the English concepts the normalizer finds in it."""
    t = text or ""
    return fold_devanagari(f"{t} {normalize_to_english(t)}".lower())


# ---------------------------------------------------------------------------------------------------- English texts
_EXPANSIONS = sorted({eng for _, eng in CIVIC_STEM_MAP}, key=len, reverse=True)
_FILLER = re.compile(r"\b(?:a|an|the|is|are|was|were|be|been|being|has|have|had|of|in|on|at|to|from|for|and|or|our|my|your|their|"
                     r"we|i|it|its|this|that|there|here|near|beside|please|sir|madam|very|since|with)\b")


def _foreign(text: str) -> bool:
    info = detect_script_info(text)
    return info["script"] != "latin" or bool(info["romanised"])


def english_of(raw: str, stored: Optional[str]) -> Optional[str]:
    """The translation held in `stored` for a non-English complaint, without the appended keyword expansions.
    None when there is no translation: `stored` is then only what the keyword normalizer built from `raw`."""
    raw, stored = raw or "", (stored or "").strip()
    if not stored or not _foreign(raw) or stored == raw.strip() or stored == normalize_to_english(raw):
        return None
    for exp in _EXPANSIONS:
        if stored.endswith(" " + exp):
            stored = stored.replace(" " + exp, "")
    return stored if detect_script_info(stored)["script"] == "latin" else None


def _plain(english: str) -> str:
    """English compared on its own words: no keyword expansions and no filler, which make different problems look alike."""
    return " ".join(_FILLER.sub(" ", english.lower()).split())


# What is wrong, as opposed to what it is about. "leaking", "no water" and "dirty water" share most of their letters.
_SYMPTOMS = {
    "leak": r"\b(?:leak\w*|burst\w*|wast(?:ing|ed))\b",
    "no_supply": (r"\bno (?:\w+ )?(?:water|supply|electricity|power)\b|\bnot (?:getting|receiving)\b|"
                  r"\b(?:water|supply|electricity|power)\b[^.,]{0,20}\bnot (?:coming|come|available|received)\b"),
    "dirty": r"\b(?:dirty|contaminated|muddy|polluted|foul)\b",
    "blocked": r"\b(?:block\w*|choke\w*|clogged)\b",
}


def _different_problem(a: str, b: str) -> bool:
    """True when both English texts name a symptom and they have none in common."""
    x, y = ({k for k, rx in _SYMPTOMS.items() if re.search(rx, t.lower())} for t in (a, b))
    return bool(x and y and not x & y)


@dataclass
class Example:
    correction_id: int
    category_id: str
    officer: str
    text: str                        # the stored snapshot
    original: Optional[str] = None   # the citizen's own words, found through reference_no
    english: Optional[str] = None    # English version of them (the words themselves if written in English)
    translated: bool = False         # `english` is a real translation


@dataclass
class LearnedMatch:
    state: str                      # TRIAL | TRUSTED
    category_id: str
    support: int                    # similar corrections agreeing on this category
    officers: int                   # distinct people behind them
    similarity: float               # best similarity among them
    example_ids: List[int] = field(default_factory=list)
    demoted: bool = False           # was TRUSTED by counts but demoted because its tickets keep being corrected again


# ---------------------------------------------------------------------------------------------------- examples
def _sensitive_categories(db: Session) -> set:
    return {c.category_id for c in db.query(Category).filter(Category.sensitive.is_(True)).all()}


def infer_category_for_department(db: Session, text: str, department_id: str) -> Optional[str]:
    """A department-only correction ("this belongs to Water") becomes a category lesson only when it is unambiguous:
    the department has one learnable category, or exactly one of its categories has keyword evidence in the text."""
    from app.services.classifier import keyword_hits_ctx
    sens = _sensitive_categories(db)
    cands = [c.category_id for c in db.query(Category).filter(Category.responsible_department_id == department_id).all()
             if c.category_id not in sens and c.category_id not in ("C028", "C029")]
    if len(cands) == 1:
        return cands[0]
    combined = represent(text)
    scored = sorted(((keyword_hits_ctx(cid, combined)[0], cid) for cid in cands), reverse=True)
    if scored and scored[0][0] >= 1 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


def learnable_examples(db: Session) -> List[Example]:
    sens = _sensitive_categories(db)
    out: List[Example] = []
    rows = (db.query(OfficerCorrection)
            .filter(OfficerCorrection.status == "CONFIRMED", OfficerCorrection.text_snapshot.isnot(None))
            .order_by(OfficerCorrection.id).all())
    refs = [r.reference_no for r in rows]
    cases = {g.reference_no: g for g in db.query(Grievance).filter(Grievance.reference_no.in_(refs)).all()} if refs else {}
    for r in rows:
        text = (r.text_snapshot or "").strip()
        if len(text) < 8 or "placeholder" in (r.reason or "").lower():
            continue                                   # no text, or a department the machine made up, not the officer
        if r.kind == "CATEGORY":
            cat = r.corrected_value
        elif r.kind == "DEPARTMENT":
            cat = infer_category_for_department(db, text, r.corrected_value)
        else:
            continue
        if not cat or cat in sens or cat in ("C028", "C029"):
            continue
        ex = Example(r.id, cat, r.officer or "?", text)
        g = cases.get(r.reference_no)
        # a case that has become confidential since the correction is not read again
        if g and g.raw_text and not g.identity_mask and g.status != "SENSITIVE_HOLD":
            ex.original = g.raw_text
            tr = english_of(g.raw_text, g.normalized_text)
            ex.english, ex.translated = (tr, True) if tr else (None if _foreign(g.raw_text) else g.raw_text, False)
        out.append(ex)
    return out


# ---------------------------------------------------------------------------------------------------- similarity
_cache: Dict[str, object] = {"key": None, "vec": None, "mat": None}


def _index(db: Session):
    examples = learnable_examples(db)
    # every field is in the key, so a stored translation that changes rebuilds the index
    key = tuple((e.correction_id, e.category_id, e.officer, e.text, e.original, e.english, e.translated) for e in examples)
    if _cache["key"] == key:
        return _cache["vec"], _cache["mat"], examples
    if not examples:
        _cache.update(key=key, vec=None, mat=None)
        return None, None, []
    # IDF is learned from the 800 history complaints too, so a handful of corrections does not distort the weights
    background = [represent(h.complaint_text) for h in db.query(HistoryGrievance).limit(800).all()]
    docs = {"snapshot": [represent(e.text) for e in examples],
            "original": [represent(e.original) if e.original else "" for e in examples],
            "english": [_plain(e.english) if e.english else "" for e in examples]}
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)   # copes with Marathi/Hindi endings
    vec.fit(background + [d for group in docs.values() for d in group])
    mat = {name: normalize(vec.transform(group)) for name, group in docs.items()}
    _cache.update(key=key, vec=vec, mat=mat)
    return vec, mat, examples


def reset_cache() -> None:
    _cache.update(key=None, vec=None, mat=None)


def _similarities(vec, mat, examples: List[Example], text: str, stored_english: Optional[str]) -> List[float]:
    """Best score per example across the original texts and the English texts."""
    def score(name: str, doc: str):
        return (mat[name] @ normalize(vec.transform([doc])).T).toarray().ravel()

    translation = english_of(text, stored_english)
    english = translation or (None if _foreign(text) else text)
    mine = represent(text)
    snap, orig = score("snapshot", mine), score("original", mine)
    eng = score("english", _plain(english)) if english else None
    out = []
    for i, e in enumerate(examples):
        if not (translation or e.translated):
            out.append(snap[i])                  # no translation on either side: exactly the old comparison
            continue
        if english and e.english and _different_problem(english, e.english):
            out.append(0.0)
            continue
        best = orig[i]
        if english and e.english:
            best = max(best, eng[i])
        # A translated correction's snapshot is English plus keyword expansions, which would match different
        # problems that share words. It is used only when there is no English of the new complaint to compare.
        if not (e.translated and english):
            best = max(best, snap[i])
        out.append(best)
    return out


# ---------------------------------------------------------------------------------------------------- health of a rule
def rule_health(db: Session, category_id: str) -> Tuple[int, int]:
    """(times the rule routed a ticket to this category, how many of those tickets were corrected again)."""
    refs = [r.affected_record for r in db.query(AuditLog).filter(
        AuditLog.tool_action == "route_by_learning", AuditLog.summary.like(f"%->{category_id}%")).all()]
    if not refs:
        return 0, 0
    redone = db.query(OfficerCorrection).filter(OfficerCorrection.reference_no.in_(refs),
                                                OfficerCorrection.status == "CONFIRMED").count()
    return len(refs), redone


def _demoted(db: Session, category_id: str) -> bool:
    apps, redone = rule_health(db, category_id)
    return apps >= settings.LEARN_DEMOTE_MIN_APPLICATIONS and redone / apps > settings.LEARN_DEMOTE_OVERRIDE_RATE


# ---------------------------------------------------------------------------------------------------- the lookup
def match(db: Session, text: str, english: Optional[str] = None) -> Optional[LearnedMatch]:
    """Has an officer already corrected complaints like this one? Returns the strongest lesson, or None."""
    if not settings.LEARNING_ENABLED or not (text or "").strip():
        return None
    vec, mat, examples = _index(db)
    if mat is None or not examples:
        return None
    sims = _similarities(vec, mat, examples, text, english)
    groups: Dict[str, List[Tuple[float, Example]]] = {}
    for s, e in zip(sims, examples):
        if s >= settings.LEARN_SIM_THRESHOLD:
            groups.setdefault(e.category_id, []).append((float(s), e))
    if not groups:
        return None
    ranked = sorted(groups.items(), key=lambda kv: (len(kv[1]), max(s for s, _ in kv[1])), reverse=True)
    cat, hits = ranked[0]
    contested = len(ranked) > 1 and len(ranked[1][1]) == len(hits)          # two lessons point different ways
    officers = len({e.officer for _, e in hits})
    trusted = (len(hits) >= settings.LEARN_PROMOTE_MIN and officers >= settings.LEARN_MIN_OFFICERS and not contested)
    demoted = trusted and _demoted(db, cat)
    return LearnedMatch(
        state="TRUSTED" if trusted and not demoted else "TRIAL", category_id=cat, support=len(hits), officers=officers,
        similarity=round(max(s for s, _ in hits), 3), example_ids=[e.correction_id for _, e in hits][:10], demoted=demoted)


# ---------------------------------------------------------------------------------------------------- using a lesson
@dataclass
class Decision:
    category_id: str
    confidence: float
    routed_by: Optional[str] = None          # "learned" when a trusted lesson replaced the category
    trial: bool = False                      # known trouble spot: held for an officer, model gets the lesson as a hint
    match: Optional[LearnedMatch] = None

    def info(self) -> Optional[dict]:
        m = self.match
        if not m:
            return None
        return {"state": m.state, "category_id": m.category_id, "support": m.support, "officers": m.officers,
                "similarity": m.similarity, "example_ids": m.example_ids, "demoted": m.demoted,
                "applied": self.routed_by == "learned", "trouble_spot": self.trial}


def apply(db: Session, text: str, category_id: str, confidence: float, english: Optional[str] = None) -> Decision:
    """Compare a proposed category with what officers taught us about complaints like this one."""
    d = Decision(category_id, confidence)
    if not settings.LEARNING_ENABLED or category_id in _sensitive_categories(db):
        return d                                               # safety-sensitive routing is never touched by learning
    m = match(db, text, english)
    if not m:
        return d
    d.match = m
    if m.category_id == category_id:
        return d                                               # the lesson agrees with the proposal
    if m.state == "TRUSTED":
        d.category_id = m.category_id
        d.confidence = round(min(settings.LEARN_MAX_CONFIDENCE, 0.6 + 0.05 * m.support), 3)
        d.routed_by = "learned"
    else:
        d.trial = True
        d.confidence = round(min(confidence, settings.LEARN_TRIAL_MAX_CONFIDENCE), 3)
    return d


def record_audit(db: Session, reference_no: str, info: Optional[dict], routed_by: Optional[str],
                 confidence: float, proposed_category: str) -> None:
    """One audit row whenever learning changed or restricted a decision. `info` is Decision.info(); the complaint's
    text is not stored."""
    if not info:
        return
    if info["applied"]:
        db.add(AuditLog(actor="AI_LEARNING", tool_action="route_by_learning", affected_record=reference_no,
                        confidence=confidence, policy_rule="RULE_LEARNED_ROUTE",
                        summary=(f"Learned from {info['support']} officer correction(s) by {info['officers']} people: routed "
                                 f"->{info['category_id']} (keywords said {proposed_category}). Officer review applies.")))
    elif info["trouble_spot"]:
        db.add(AuditLog(actor="AI_LEARNING", tool_action="route_trouble_spot", affected_record=reference_no,
                        confidence=confidence, policy_rule="RULE_LEARNED_TROUBLE_SPOT",
                        summary=(f"Known trouble spot: {info['support']} similar case(s) were corrected to {info['category_id']} "
                                 f"(proposed {proposed_category}). Not auto-handled; officer must confirm the department.")))
