"""
Delay Prediction Backtest (Feature D / B1).
Compares the old heuristic (B1) vs Empirical Survival/Quantile baseline vs
scikit-learn LogisticRegression / HistGradientBoostingClassifier on a chronological
70/30 split of data/mock_grievance_history.csv.
"""
import csv
import math
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "mock_grievance_history.csv"
PRIO_MAP = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def _parse_date(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


def load_resolved_history(csv_path: Path = DATA_PATH) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    resolved: List[Dict[str, Any]] = []
    hist_open_by_dept: Dict[str, int] = defaultdict(int)
    with open(csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            st = (r.get("status") or "").strip().lower()
            if st in ("in progress", "submitted", "open", "triaged"):
                hist_open_by_dept[r["department_id"]] += 1
            if st in ("resolved", "closed"):
                sd = _parse_date(r.get("submission_date"))
                rd = _parse_date(r.get("resolution_date"))
                if sd and rd:
                    days = max(0, (rd - sd).days)
                    sla = int(r.get("sla_days") or 7)
                    resolved.append({
                        **r,
                        "sd": sd,
                        "rd": rd,
                        "days": days,
                        "sla": sla,
                        "breach": int(days > sla),
                    })
    resolved.sort(key=lambda x: x["sd"])
    return resolved, dict(hist_open_by_dept)


def old_heuristic_prob(sla_days: int, elapsed_days: float, dept_open_count: int = 0) -> float:
    """Exact reproduction of the old B1 heuristic (where avg_hist_days fell back to sla_days)."""
    backlog_penalty = min(dept_open_count * 0.03, 0.25)
    remaining_ratio = (sla_days - elapsed_days) / max(sla_days, 1)
    expected_total_days = elapsed_days + (float(sla_days) * 0.5)
    if expected_total_days > sla_days:
        prob = min(0.70 + backlog_penalty + (0.30 * (1 - max(remaining_ratio, 0))), 0.99)
    elif remaining_ratio < 0.35:
        prob = min(0.55 + backlog_penalty, 0.85)
    else:
        prob = max(0.10 + backlog_penalty, 0.05)
    return round(prob, 4)


def empirical_survival_predict(
    train_by_cat: Dict[str, List[int]],
    global_days: List[int],
    cat_id: str,
    sla_days: int,
    elapsed_days: float,
) -> Tuple[float, float]:
    """Returns (breach_prob, predicted_total_days) using empirical conditional survival."""
    samples = train_by_cat.get(cat_id) or global_days
    # Conditional on T >= floor(elapsed_days)
    cond = [d for d in samples if d >= elapsed_days]
    if len(cond) < 3:
        cond = samples
    # Laplace-smoothed breach probability
    breaches = sum(1 for d in cond if d > sla_days)
    prob = (breaches + 1.0) / (len(cond) + 2.0)
    pred_total = float(statistics.median(cond)) if cond else float(sla_days)
    return round(min(max(prob, 0.02), 0.98), 4), round(max(pred_total, elapsed_days), 2)


def _metrics_at_threshold(y_true: List[int], y_prob: List[float], thr: float) -> Dict[str, float]:
    tp = sum(1 for yt, yp in zip(y_true, y_prob) if yp >= thr and yt == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_prob) if yp >= thr and yt == 0)
    fn = sum(1 for yt, yp in zip(y_true, y_prob) if yp < thr and yt == 1)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3)}


def run_backtest() -> Dict[str, Any]:
    resolved, hist_open = load_resolved_history()
    split_idx = int(len(resolved) * 0.70)
    train, test = resolved[:split_idx], resolved[split_idx:]

    train_by_cat: Dict[str, List[int]] = defaultdict(list)
    for r in train:
        train_by_cat[r["category_id"]].append(r["days"])
    global_days = [r["days"] for r in train]

    # Evaluate at mid-flight (elapsed = min(days, max(1, int(sla * 0.5)))) with zero outcome leakage
    def make_features(rows: List[Dict[str, Any]]):
        X, y, meta = [], [], []
        for r in rows:
            sla = r["sla"]
            elapsed = float(min(r["days"], max(1, sla // 2)))
            cat_samples = train_by_cat.get(r["category_id"]) or global_days
            cat_med = statistics.median(cat_samples)
            cat_p80 = float(np.percentile(cat_samples, 80))
            cat_br = sum(1 for d in cat_samples if d > sla) / len(cat_samples)
            dept_open = hist_open.get(r["department_id"], 0)
            prio = PRIO_MAP.get(r["priority"], 1)
            X.append([sla, elapsed, elapsed / max(sla, 1), prio, dept_open, cat_med, cat_p80, cat_br])
            y.append(r["breach"])
            meta.append((r["category_id"], sla, elapsed, dept_open))
        return np.array(X, dtype=float), y, meta

    X_train, y_train, _ = make_features(train)
    X_test, y_test, test_meta = make_features(test)

    # 1. Old heuristic
    old_probs = [old_heuristic_prob(sla, elapsed, 0) for _, sla, elapsed, _ in test_meta]

    # 2. Empirical survival baseline
    emp_probs = [
        empirical_survival_predict(train_by_cat, global_days, cid, sla, elapsed)[0]
        for cid, sla, elapsed, _ in test_meta
    ]

    # 3. Logistic Regression
    lr = LogisticRegression(max_iter=1000)
    lr.fit(X_train, y_train)
    lr_probs = [float(p) for p in lr.predict_proba(X_test)[:, 1]]

    # 4. HistGradientBoostingClassifier
    gb = HistGradientBoostingClassifier(max_depth=3, max_iter=50, random_state=42)
    gb.fit(X_train, y_train)
    gb_probs = [float(p) for p in gb.predict_proba(X_test)[:, 1]]

    results = {}
    for name, probs in [
        ("old_heuristic_B1", old_probs),
        ("empirical_survival", emp_probs),
        ("logistic_regression", lr_probs),
        ("hist_gradient_boosting", gb_probs),
    ]:
        brier = round(float(brier_score_loss(y_test, probs)), 4)
        auc = round(float(roc_auc_score(y_test, probs)), 4)
        m65 = _metrics_at_threshold(y_test, probs, 0.65)
        m60 = _metrics_at_threshold(y_test, probs, 0.60)
        results[name] = {
            "brier_score": brier,
            "roc_auc": auc,
            "at_0.65": m65,
            "at_0.60": m60,
        }

    return {
        "train_size": len(train),
        "test_size": len(test),
        "test_breach_rate": round(sum(y_test) / len(y_test), 3),
        "models": results,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run_backtest(), indent=2))
