"""Local e5 semantic safety matcher (Phase 5).

Runs locally ONLY after keyword rules in safety_guard, and BEFORE any text
is sent to Sarvam. Supports two methods over 384-dim e5 vectors:
  - "margin" (a): hold only if closest sensitive example beats closest harmless
    example by a tuned margin and meets minimum similarity.
  - "logreg" (b): small LogisticRegression head trained on 384-dim e5 vectors
    (e5 itself is never retrained).
Never removes a hold; on any failure returns None so keyword rules stand.
"""
from __future__ import annotations

import csv
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.core.config import settings
from app.nlp import e5

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_bank_cache: Optional[Tuple[List[Tuple[str, str]], np.ndarray, np.ndarray]] = None
_lr_cache: Optional[Tuple[np.ndarray, float, List[str], np.ndarray]] = None


@dataclass(frozen=True)
class E5SafetyMatch:
    category_id: str
    score: float
    example_text: str


def _bank_path() -> Path:
    return settings.DATA_DIR / "e5_safety_bank.csv"


def _lr_path() -> Path:
    return settings.DATA_DIR / "models" / "e5_safety_lr.npz"


def _load_bank() -> Optional[Tuple[List[Tuple[str, str]], np.ndarray, np.ndarray]]:
    global _bank_cache
    with _lock:
        if _bank_cache is not None:
            return _bank_cache
        path = _bank_path()
        if not path.exists():
            return None
        hold_rows: List[Tuple[str, str]] = []
        harm_texts: List[str] = []
        with open(path, mode="r", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                lbl = (r.get("label") or "").strip().lower()
                txt = (r.get("text") or "").strip()
                if not txt:
                    continue
                if lbl == "hold":
                    cid = (r.get("category_id") or r.get("related_category") or "C026").strip()
                    hold_rows.append((cid, txt))
                elif lbl == "harmless":
                    harm_texts.append(txt)
        if not hold_rows:
            return None
        all_texts = [t for _, t in hold_rows] + harm_texts
        vecs = e5.encode(all_texts, prefix="passage")
        if vecs is None:
            return None
        hold_vecs = vecs[:len(hold_rows)]
        harm_vecs = vecs[len(hold_rows):] if harm_texts else np.zeros((0, vecs.shape[1]), dtype=np.float32)
        _bank_cache = (hold_rows, hold_vecs, harm_vecs)
        return _bank_cache


def _load_lr() -> Optional[Tuple[np.ndarray, float, List[str], np.ndarray]]:
    global _lr_cache
    with _lock:
        if _lr_cache is not None:
            return _lr_cache
        p = _lr_path()
        if not p.exists():
            return None
        data = np.load(str(p), allow_pickle=False)
        _lr_cache = (
            data["coef"].astype(np.float32),
            float(data["intercept"][0]),
            [str(c) for c in data["cats"]],
            data["centroids"].astype(np.float32),
        )
        return _lr_cache


def reset_cache() -> None:
    global _bank_cache, _lr_cache
    with _lock:
        _bank_cache = None
        _lr_cache = None


def check_margin(
    text: str,
    *,
    min_sens: Optional[float] = None,
    margin: Optional[float] = None,
) -> Optional[E5SafetyMatch]:
    """Method (a): hold only if closest sensitive beats closest harmless by `margin`."""
    loaded = _load_bank()
    if loaded is None:
        return None
    hold_rows, hold_vecs, harm_vecs = loaded
    q_vecs = e5.encode([text], prefix="query")
    if q_vecs is None:
        return None
    q = q_vecs[0]
    sens_scores = hold_vecs @ q
    s_idx = int(np.argmax(sens_scores))
    max_sens = float(sens_scores[s_idx])
    max_harm = float(np.max(harm_vecs @ q)) if len(harm_vecs) else 0.0

    thr = float(min_sens if min_sens is not None else settings.E5_SAFETY_THRESHOLD)
    mrg = float(margin if margin is not None else settings.E5_SAFETY_MARGIN)
    if max_sens >= thr and (max_sens - max_harm) >= mrg:
        cid, ex_txt = hold_rows[s_idx]
        return E5SafetyMatch(category_id=cid, score=round(max_sens - max_harm, 4), example_text=ex_txt)
    return None


def check_logreg(text: str, *, threshold: Optional[float] = None) -> Optional[E5SafetyMatch]:
    """Method (b): logistic regression on 384-dim e5 query vector."""
    lr = _load_lr()
    if lr is None:
        return None
    coef, intercept, cats, centroids = lr
    q_vecs = e5.encode([text], prefix="query")
    if q_vecs is None:
        return None
    q = q_vecs[0]
    logit = float(np.dot(coef, q) + intercept)
    prob = float(1.0 / (1.0 + np.exp(-max(-30.0, min(30.0, logit)))))
    thr = float(threshold if threshold is not None else settings.E5_SAFETY_LR_THRESHOLD)
    if prob >= thr:
        cat_idx = int(np.argmax(centroids @ q)) if len(cats) else 0
        cid = cats[cat_idx] if cats else "C026"
        return E5SafetyMatch(category_id=cid, score=round(prob, 4), example_text="logreg")
    return None


def check(text: str, method: Optional[str] = None) -> Optional[E5SafetyMatch]:
    """Dispatch to configured e5 safety method ('margin' or 'logreg')."""
    if not (text or "").strip():
        return None
    try:
        m = (method or settings.E5_SAFETY_METHOD or "margin").strip().lower()
        if m == "logreg":
            return check_logreg(text)
        return check_margin(text)
    except Exception as e:
        logger.warning("e5_safety check failed (%s); keeping keyword rules", type(e).__name__)
        return None
