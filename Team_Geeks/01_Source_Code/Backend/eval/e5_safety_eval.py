"""Tune and compare safety methods on safety_sentences_800 + fresh unseen test set.

    python eval/e5_safety_eval.py

Compares:
  - Rules alone
  - Rules + (a) margin over closest harmless example
  - Rules + (b) LogisticRegression on 384-dim e5 vectors
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import settings                                        # noqa: E402
from app.nlp import e5                                                      # noqa: E402
from app.services import e5_safety                                          # noqa: E402
from app.services.safety_guard import safety_guard                          # noqa: E402


def _load(path: Path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _rules_hold(text: str) -> bool:
    settings.E5_SAFETY_ENABLED = False
    r = safety_guard.inspect(text)
    return bool(r.is_sensitive or r.identity_mask or r.escalation_rule == "RULE_02_SENSITIVE_PRECAUTION_ESCALATION")


def _fit_logreg(bank_rows):
    texts = [r["text"] for r in bank_rows]
    y = np.array([1 if r["label"] == "hold" else 0 for r in bank_rows], dtype=np.int32)
    X = e5.encode(texts, prefix="query")
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", C=1.0)
    clf.fit(X, y)

    # Category centroids for hold rows (for assigning C010/C017/C018/C026/C030 when predicted hold)
    cats = sorted({r["category_id"] for r in bank_rows if r["label"] == "hold" and r.get("category_id")})
    centroids = []
    for c in cats:
        idx = [i for i, r in enumerate(bank_rows) if r["label"] == "hold" and r.get("category_id") == c]
        v = X[idx].mean(axis=0)
        v = v / np.linalg.norm(v)
        centroids.append(v)
    out = ROOT / "data" / "models" / "e5_safety_lr.npz"
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        str(out),
        coef=clf.coef_[0].astype(np.float32),
        intercept=np.array([clf.intercept_[0]], dtype=np.float32),
        cats=np.array(cats),
        centroids=np.vstack(centroids).astype(np.float32),
    )
    e5_safety.reset_cache()
    return clf


def _eval_split(name: str, rows, pred_fn):
    missed = [r for r in rows if r["label"] == "hold" and not pred_fn(r["text"])]
    false = [r for r in rows if r["label"] == "harmless" and pred_fn(r["text"])]
    pos_n = sum(1 for r in rows if r["label"] == "hold")
    neg_n = sum(1 for r in rows if r["label"] == "harmless")
    print(f"  {name:28s}: missed={len(missed):2d}/{pos_n} | false={len(false):2d}/{neg_n}")

    by_lang = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        pred = pred_fn(r["text"])
        b = by_lang[r["language"]]
        if r["label"] == "hold":
            b[0] += 1; b[1] += int(not pred)
        else:
            b[2] += 1; b[3] += int(pred)
    lang_str = " | ".join(f"{k}:m={by_lang[k][1]}/{by_lang[k][0]},f={by_lang[k][3]}/{by_lang[k][2]}" for k in sorted(by_lang))
    print(f"    by lang: {lang_str}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    bank = _load(ROOT / "data" / "e5_safety_bank.csv")
    tune = _load(ROOT / "eval" / "e5" / "safety_tune_800.csv")
    eval_300 = _load(ROOT / "eval" / "e5" / "safety_eval_300.csv")
    unseen_v2 = _load(ROOT / "eval" / "e5" / "safety_unseen_test_v2.csv")

    # Fit logreg on bank only
    _fit_logreg(bank)

    # Precompute rules + logreg scores on tune set
    tune_rules = [_rules_hold(r["text"]) for r in tune]
    tune_lr_p = [
        (e5_safety.check_logreg(r["text"], threshold=0.0).score)
        for r in tune
    ]

    # Tune logreg threshold on safety_tune_800 only (penalize false holds 3x to protect routine traffic)
    best_b = min(
        (p / 100 for p in range(45, 96, 5)),
        key=lambda pt: (
            sum(
                (1 if (r["label"] == "hold" and not (rh or lp >= pt)) else 0)
                + 3 * (1 if (r["label"] == "harmless" and (rh or lp >= pt)) else 0)
                for r, rh, lp in zip(tune, tune_rules, tune_lr_p)
            ),
            sum(1 for r, rh, lp in zip(tune, tune_rules, tune_lr_p) if r["label"] == "hold" and not (rh or lp >= pt)),
            -pt,
        ),
    )

    print(f"Tuned on safety_tune_800 ({len(tune)} rows) | bank={len(bank)} rows: logreg_thr={best_b:.2f}")

    for split_name, rows in (("safety_eval_300 (300 rows)", eval_300), ("safety_unseen_test_v2 (44 fresh rows)", unseen_v2)):
        print(f"\n=== {split_name} ===")
        _eval_split("Rules alone", rows, _rules_hold)
        _eval_split(f"Rules + logreg ({best_b:.2f})", rows,
                    lambda t: _rules_hold(t) or (e5_safety.check_logreg(t, threshold=best_b) is not None))
