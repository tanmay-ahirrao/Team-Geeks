"""Phase 3 duplicate suggestion evaluation: current matching vs e5 alone vs combined logreg.

    python eval/e5_dup_eval.py

Keeps situations separate across train, tune, and test splits.
Reports true duplicate in top-1, top-3, and wrong suggestions per query.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.nlp import e5                                                      # noqa: E402
from app.nlp.embeddings import embedding_engine                             # noqa: E402
from app.services import e5_duplicates                                        # noqa: E402
from app.services.clustering import calculate_token_similarity                # noqa: E402
from app.services.normalizer import normalize_to_english                    # noqa: E402


def _current_score(r: dict) -> float:
    na, nb = normalize_to_english(r["text_a"]), normalize_to_english(r["text_b"])
    text_sim = 0.65 * embedding_engine.pair_similarity(na, nb) + 0.35 * calculate_token_similarity(na, nb)
    loc_sim = 1.0  # same locality within pool
    time_sim = max(0.0, 1.0 - (float(r["days_apart"]) / 15.0))
    if r["cat_a"] == r["cat_b"]:
        cat_compat = 1.0
    elif r["dept_a"] == r["dept_b"]:
        cat_compat = 0.75
    else:
        cat_compat = 0.0
    score = (0.50 * text_sim) + (0.25 * loc_sim) + (0.15 * cat_compat) + (0.10 * time_sim)
    if cat_compat == 0.0 and text_sim < 0.85:
        score = min(score, 0.40)
    return round(score, 4)


def _e5_only_score(r: dict) -> float:
    sa = e5_duplicates.strip_places(r["text_a"], r["taluka"], r["locality"])
    sb = e5_duplicates.strip_places(r["text_b"], r["taluka"], r["locality"])
    s = e5.similarity(sa, sb)
    return round(float(s or 0.0), 4)


def _features(r: dict) -> np.ndarray:
    na, nb = normalize_to_english(r["text_a"]), normalize_to_english(r["text_b"])
    cur_txt = 0.65 * embedding_engine.pair_similarity(na, nb) + 0.35 * calculate_token_similarity(na, nb)
    return e5_duplicates.extract_features(
        raw_a=r["text_a"], raw_b=r["text_b"],
        norm_a=na, norm_b=nb,
        taluka_a=r["taluka"], locality_a=r["locality"],
        taluka_b=r["taluka"], locality_b=r["locality"],
        cat_a=r["cat_a"], cat_b=r["cat_b"],
        dept_a=r["dept_a"], dept_b=r["dept_b"],
        days_apart=float(r["days_apart"]), window_days=15,
        current_text_sim=cur_txt,
    )


def _eval_ranking(name: str, test_rows, scores, thr: float):
    # Pair-level errors
    wrong = sum(1 for r, s in zip(test_rows, scores) if s >= thr and r["same_incident"] == "0")
    missed = sum(1 for r, s in zip(test_rows, scores) if s < thr and r["same_incident"] == "1")
    pos_n = sum(1 for r in test_rows if r["same_incident"] == "1")
    neg_n = len(test_rows) - pos_n

    # Query-level top-1 and top-3 over a shared candidate pool (each positive query sees its true match + all negative distractors)
    neg_pool = [(r["text_b"], r["cat_b"], r["dept_b"], r["days_apart"], r["taluka"], r["locality"]) for r in test_rows if r["same_incident"] == "0"]
    pos_rows = [r for r in test_rows if r["same_incident"] == "1"]
    top1 = top3 = wrong_sug = 0
    for pr in pos_rows:
        cands = [(True, pr)]
        for idx, (tb, cb, db_, da, tal, loc) in enumerate(neg_pool):
            cands.append((False, {**pr, "same_incident": "0", "text_b": tb, "cat_b": cb, "dept_b": db_, "days_apart": da}))
        ranked = sorted(
            ((is_true, _score_with(name, r)) for is_true, r in cands),
            key=lambda x: x[1],
            reverse=True,
        )
        above = [x for x in ranked if x[1] >= thr]
        if above and above[0][0]:
            top1 += 1
        if any(x[0] for x in above[:3]):
            top3 += 1
        wrong_sug += sum(1 for x in above[:3] if not x[0])

    print(
        f"  {name:24s} (thr={thr:.2f}) | pair wrong={wrong}/{neg_n}, missed={missed}/{pos_n} "
        f"| top1={top1}/{len(pos_rows)}, top3={top3}/{len(pos_rows)}, wrong_top3_sug={wrong_sug}"
    )


_SCORERS = {}


def _score_with(name: str, r: dict) -> float:
    return _SCORERS[name](r)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    embedding_engine.backend = "tfidf"
    with open(ROOT / "eval" / "e5" / "dup_situations.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    train = [r for r in rows if r["split"] == "train"]
    tune = [r for r in rows if r["split"] == "tune"]
    test = [r for r in rows if r["split"] == "test"]
    assert not ({r["situation"] for r in train} & {r["situation"] for r in tune})
    assert not ({r["situation"] for r in train} & {r["situation"] for r in test})
    assert not ({r["situation"] for r in tune} & {r["situation"] for r in test})

    # Train LogisticRegression on train split only
    X_train = np.vstack([_features(r) for r in train])
    y_train = np.array([int(r["same_incident"]) for r in train], dtype=np.int32)
    clf = LogisticRegression(max_iter=1000, class_weight="balanced")
    clf.fit(X_train, y_train)
    out = ROOT / "data" / "models" / "e5_dup_lr.npz"
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(str(out), coef=clf.coef_[0].astype(np.float32), intercept=np.array([clf.intercept_[0]], dtype=np.float32))
    e5_duplicates.reset_cache()

    def _combined_score(r: dict) -> float:
        p = e5_duplicates.predict_probability(_features(r))
        return 0.0 if p is None else p

    _SCORERS["Current matching"] = _current_score
    _SCORERS["e5 alone (no places)"] = _e5_only_score
    _SCORERS["Combined (e5 + logreg)"] = _combined_score

    # Tune thresholds on tune split only
    def _tune_thr(fn):
        ts = [fn(r) for r in tune]
        return min(
            (i / 100 for i in range(35, 96)),
            key=lambda t: (
                sum((1 if s < t and r["same_incident"] == "1" else 0) + 2 * (1 if s >= t and r["same_incident"] == "0" else 0)
                    for r, s in zip(tune, ts)),
                -t,
            ),
        )

    thr_cur = 0.52
    thr_e5 = _tune_thr(_e5_only_score)
    thr_comb = _tune_thr(_combined_score)

    print(f"Splits (separate situations): train={len(train)}, tune={len(tune)}, test={len(test)}")
    print(f"Tuned thresholds: current={thr_cur:.2f} | e5_alone={thr_e5:.2f} | combined={thr_comb:.2f}\n")

    for label, thr in (
        ("Current matching", thr_cur),
        ("e5 alone (no places)", thr_e5),
        ("Combined (e5 + logreg)", thr_comb),
    ):
        scores = [_SCORERS[label](r) for r in test]
        _eval_ranking(label, test, scores, thr)
