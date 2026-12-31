"""Phase 3: Logistic regression duplicate-suggestion scorer over e5 + current features.

Combines:
  1. e5 cosine similarity on raw text with place names removed
  2. Current text similarity (TF-IDF + token Jaccard on normalized text)
  3. Same category (0/1) & same department (0/1)
  4. Issue-type concept match (from normalizer CIVIC_STEM_MAP / romanised_concepts)
  5. Negation mismatch (0/1)
  6. Time proximity (1 - days_apart / window_days)

Suggestions only (`E5_DUP_ENABLED` default False). Never merges or changes tokens.
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from app.core.config import settings
from app.nlp import e5
from app.services import place_extractor
from app.services.normalizer import _AFFIRMATIVE_RE, _FAULT_WORDS_RE, _NEGATION_RE, CIVIC_STEM_MAP, romanised_concepts, stem_in_text

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_lr_cache: Optional[Tuple[np.ndarray, float]] = None
_pattern_cache: Optional[Tuple[np.ndarray, float]] = None

_TALUKA_PLACE_RES = [
    re.compile(rf"(?<!\w){re.escape(v)}(?!\w)", re.I)
    for _c, (lat, dev) in place_extractor._TALUKAS.items()
    for v in (_c, *lat, *dev)
    if len(v) >= 3
]


def _model_path() -> Path:
    return settings.DATA_DIR / "models" / "e5_dup_lr.npz"


def _pattern_model_path() -> Path:
    return settings.DATA_DIR / "models" / "e5_dup_pattern.npz"


def strip_places(text: str, *extra_places: Optional[str]) -> str:
    """Remove taluka, locality, and known gazetteer place names before e5 similarity."""
    out = text or ""
    for p in extra_places:
        if p:
            for tok in re.findall(r"[^\s,.\-/()]+", p):
                if len(tok) >= 3:
                    out = re.sub(rf"(?<!\w){re.escape(tok)}(?!\w)", " ", out, flags=re.I)
    for _c, _l, rx in place_extractor._LOCALITY_RES:
        out = rx.sub(" ", out)
    for rx in _TALUKA_PLACE_RES:
        out = rx.sub(" ", out)
    return " ".join(out.split()) or (text or "")


def issue_type_signature(text: str) -> set[int]:
    """Return matched CIVIC_STEM_MAP indices for the complaint's issue type."""
    low = (text or "").lower()
    hits = set()
    for idx, (stems, _exp) in enumerate(CIVIC_STEM_MAP):
        if any(stem_in_text(s, text, low) for s in stems):
            hits.add(idx)
    if not hits:
        for exp in romanised_concepts(text):
            for idx, (_stems, m_exp) in enumerate(CIVIC_STEM_MAP):
                if m_exp == exp:
                    hits.add(idx)
    return hits


def negation_state(text: str) -> int:
    """1 = negated/problem absent, -1 = affirmative service working, 0 = neutral/fault."""
    t = text or ""
    if _NEGATION_RE.search(t):
        return 1
    if _AFFIRMATIVE_RE.search(t) and not _FAULT_WORDS_RE.search(t):
        return -1
    return 0


def extract_features(
    *,
    raw_a: str,
    raw_b: str,
    norm_a: str,
    norm_b: str,
    taluka_a: Optional[str],
    locality_a: Optional[str],
    taluka_b: Optional[str],
    locality_b: Optional[str],
    cat_a: Optional[str],
    cat_b: Optional[str],
    dept_a: Optional[str],
    dept_b: Optional[str],
    days_apart: float,
    window_days: int,
    current_text_sim: float,
    e5_sim_override: Optional[float] = None,
) -> np.ndarray:
    """Compute the 7-feature vector for duplicate suggestion scoring."""
    if e5_sim_override is not None:
        e5_sim = float(e5_sim_override)
    else:
        sa = strip_places(raw_a, taluka_a, locality_a)
        sb = strip_places(raw_b, taluka_b, locality_b)
        sim = e5.similarity(sa, sb)
        e5_sim = float(sim) if sim is not None else float(current_text_sim)

    same_cat = 1.0 if (cat_a and cat_b and cat_a == cat_b) else 0.0
    same_dept = 1.0 if (dept_a and dept_b and dept_a == dept_b) else 0.0

    sig_a, sig_b = issue_type_signature(raw_a), issue_type_signature(raw_b)
    if sig_a and sig_b:
        issue_match = len(sig_a & sig_b) / len(sig_a | sig_b)
    else:
        issue_match = 0.0

    neg_a, neg_b = negation_state(raw_a), negation_state(raw_b)
    neg_mismatch = 1.0 if (neg_a != neg_b and (neg_a == -1 or neg_b == -1 or (neg_a != neg_b and same_cat))) else 0.0
    time_prox = max(0.0, 1.0 - (max(0.0, days_apart) / max(window_days, 1)))

    return np.array(
        [e5_sim, float(current_text_sim), same_cat, same_dept, issue_match, neg_mismatch, time_prox],
        dtype=np.float32,
    )


def _load_lr() -> Optional[Tuple[np.ndarray, float]]:
    global _lr_cache
    with _lock:
        if _lr_cache is not None:
            return _lr_cache
        p = _model_path()
        if not p.exists():
            return None
        data = np.load(str(p), allow_pickle=False)
        _lr_cache = (data["coef"].astype(np.float32), float(data["intercept"][0]))
        return _lr_cache


def _load_pattern_lr() -> Optional[Tuple[np.ndarray, float]]:
    global _pattern_cache
    with _lock:
        if _pattern_cache is not None:
            return _pattern_cache
        p = _pattern_model_path()
        if not p.exists():
            return None
        data = np.load(str(p), allow_pickle=False)
        _pattern_cache = (data["coef"].astype(np.float32), float(data["intercept"][0]))
        return _pattern_cache


def reset_cache() -> None:
    global _lr_cache, _pattern_cache
    with _lock:
        _lr_cache = None
        _pattern_cache = None


def pattern_scores(raw_a: str, raw_bs: List[str]) -> Optional[List[float]]:
    """Score candidate texts against raw_a using |a-b| and a*b of e5 vectors. Returns None if e5 or model fails."""
    if not raw_bs:
        return []
    lr = _load_pattern_lr()
    if lr is None:
        return None
    vecs = e5.encode([raw_a or "", *[b or "" for b in raw_bs]], prefix="query")
    if vecs is None or len(vecs) != len(raw_bs) + 1:
        return None
    va = vecs[0]
    coef, intercept = lr
    out: List[float] = []
    for vb in vecs[1:]:
        feats = np.concatenate([np.abs(va - vb), va * vb]).astype(np.float32)
        logit = float(np.dot(coef, feats) + intercept)
        out.append(round(float(1.0 / (1.0 + np.exp(-max(-30.0, min(30.0, logit))))), 4))
    return out


def predict_probability(features: np.ndarray) -> Optional[float]:
    lr = _load_lr()
    if lr is None:
        return None
    coef, intercept = lr
    logit = float(np.dot(coef, features) + intercept)
    return round(float(1.0 / (1.0 + np.exp(-max(-30.0, min(30.0, logit))))), 4)
