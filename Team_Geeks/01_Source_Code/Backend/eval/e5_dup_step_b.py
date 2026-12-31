"""Step B evaluation on e5_pairs_full_v3.csv:
Compare on test split:
  1. Current matching
  2. Existing combined scorer (7-feature logreg)
  3. Pattern classifier (logreg on |a - b| and a * b, strong regularisation)
  4. Current top 3 + Pattern top 3 (compared against Current top 5)

Tunes hyperparameters and thresholds on `tune` only. Keeps everything off by default.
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
from app.db.models import Category                                          # noqa: E402
from app.db.session import SessionLocal                                     # noqa: E402
from app.nlp import e5                                                      # noqa: E402
from app.nlp.embeddings import embedding_engine                             # noqa: E402
from app.services import e5_duplicates                                        # noqa: E402
from app.services.classifier import classify_category                       # noqa: E402
from app.services.clustering import areas_conflict, calculate_token_similarity  # noqa: E402
from app.services.normalizer import normalize_to_english                    # noqa: E402


def _passes_location_time_filter(tal_a: str, loc_a: str, tal_b: str, loc_b: str, days_apart: float, window_days: int = 15) -> bool:
    if (tal_a or "").strip().lower() != (tal_b or "").strip().lower():
        return False
    if areas_conflict(loc_a, loc_b):
        return False
    if days_apart > window_days:
        return False
    return True


def _lang_bucket(lang: str) -> str:
    if lang in ("mr-Latn", "hi-Latn", "mixed"):
        return "romanised/mixed"
    return lang


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    embedding_engine.backend = "tfidf"

    csv_path = ROOT / "e5_pairs_full_v3.csv"
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        all_rows = list(csv.DictReader(f))

    # 1. Location filter check on filter_only rows
    fo_rows = [r for r in all_rows if r["type"] == "filter_only"]
    fo_blocked = sum(
        1 for r in fo_rows
        if not _passes_location_time_filter(
            r["taluka_a"], r["locality_a"], r["taluka_b"], r["locality_b"], float(r["time_gap_days"])
        )
    )
    print(f"Location/time filter check on filter_only rows: {fo_blocked}/{len(fo_rows)} blocked")

    rows = [r for r in all_rows if r["type"] != "filter_only"]
    train = [r for r in rows if r["split"] == "train"]
    tune = [r for r in rows if r["split"] == "tune"]
    test = [r for r in rows if r["split"] == "test"]

    assert not ({r["family_id"] for r in train} & {r["family_id"] for r in tune})
    assert not ({r["family_id"] for r in train} & {r["family_id"] for r in test})
    assert not ({r["family_id"] for r in tune} & {r["family_id"] for r in test})

    # 2. Precompute normalized text, category/dept, and e5 embeddings for all unique texts
    db = SessionLocal()
    try:
        cat_count = db.query(Category).count()
        assert cat_count > 0, "Category table is empty; run python -m scripts.prestart first."

        unique_texts = sorted({r["text_a"] for r in rows} | {r["text_b"] for r in rows})
        norm_cache = {}
        cls_cache = {}
        for t in unique_texts:
            nt = normalize_to_english(t)
            norm_cache[t] = nt
            res = classify_category(t, db, normalized_english=nt)
            cls_cache[t] = (res["category_id"], res["department_id"])
    finally:
        db.close()

    # Raw e5 vectors for pattern classifier (|a - b|, a * b)
    raw_vecs = e5.encode(unique_texts, prefix="query")
    assert raw_vecs is not None, "e5 model failed to load!"
    e5_raw_map = {t: raw_vecs[i] for i, t in enumerate(unique_texts)}

    # Place-stripped e5 vectors for existing combined scorer
    stripped_texts = sorted({
        e5_duplicates.strip_places(r["text_a"], r["taluka_a"], r["locality_a"]) for r in rows
    } | {
        e5_duplicates.strip_places(r["text_b"], r["taluka_b"], r["locality_b"]) for r in rows
    })
    stripped_vecs = e5.encode(stripped_texts, prefix="query")
    e5_strip_map = {t: stripped_vecs[i] for i, t in enumerate(stripped_texts)}

    def _current_score(ta: str, tb: str, tal_a: str, loc_a: str, tal_b: str, loc_b: str, days: float) -> float:
        na, nb = norm_cache[ta], norm_cache[tb]
        text_sim = 0.65 * embedding_engine.pair_similarity(na, nb) + 0.35 * calculate_token_similarity(na, nb)
        loc_sim = 1.0 if (loc_a == loc_b) else 0.7
        time_sim = max(0.0, 1.0 - (days / 15.0))
        ca, da = cls_cache[ta]
        cb, db_ = cls_cache[tb]
        cat_compat = 1.0 if ca == cb else (0.75 if da == db_ else 0.0)
        score = (0.50 * text_sim) + (0.25 * loc_sim) + (0.15 * cat_compat) + (0.10 * time_sim)
        if cat_compat == 0.0 and text_sim < settings.CLUSTER_CROSS_CATEGORY_MIN_TEXT_SIM:
            score = min(score, 0.40)
        return round(score, 4)

    def _comb_features(ta: str, tb: str, tal_a: str, loc_a: str, tal_b: str, loc_b: str, days: float) -> np.ndarray:
        na, nb = norm_cache[ta], norm_cache[tb]
        cur_txt = 0.65 * embedding_engine.pair_similarity(na, nb) + 0.35 * calculate_token_similarity(na, nb)
        ca, da = cls_cache[ta]
        cb, db_ = cls_cache[tb]
        sa = e5_duplicates.strip_places(ta, tal_a, loc_a)
        sb = e5_duplicates.strip_places(tb, tal_b, loc_b)
        e5_sim = float(e5_strip_map[sa] @ e5_strip_map[sb])
        return e5_duplicates.extract_features(
            raw_a=ta, raw_b=tb, norm_a=na, norm_b=nb,
            taluka_a=tal_a, locality_a=loc_a, taluka_b=tal_b, locality_b=loc_b,
            cat_a=ca, cat_b=cb, dept_a=da, dept_b=db_,
            days_apart=days, window_days=15, current_text_sim=cur_txt,
            e5_sim_override=e5_sim,
        )

    def _pattern_features(ta: str, tb: str) -> np.ndarray:
        va = e5_raw_map[ta]
        vb = e5_raw_map[tb]
        return np.concatenate([np.abs(va - vb), va * vb]).astype(np.float32)

    # 3. Train Existing Combined Scorer on train; tune threshold on tune
    X_comb_train = np.vstack([
        _comb_features(r["text_a"], r["text_b"], r["taluka_a"], r["locality_a"], r["taluka_b"], r["locality_b"], float(r["time_gap_days"]))
        for r in train
    ])
    y_train = np.array([int(r["label"]) for r in train], dtype=np.int32)
    comb_clf = LogisticRegression(max_iter=1000, class_weight="balanced")
    comb_clf.fit(X_comb_train, y_train)

    def _comb_score(ta: str, tb: str, tal_a: str, loc_a: str, tal_b: str, loc_b: str, days: float) -> float:
        x = _comb_features(ta, tb, tal_a, loc_a, tal_b, loc_b, days).reshape(1, -1)
        return float(comb_clf.predict_proba(x)[0, 1])

    # 4. Train Pattern Classifier on train; tune C (strong regularisation) and threshold on tune
    X_pat_train = np.vstack([_pattern_features(r["text_a"], r["text_b"]) for r in train])
    X_pat_tune = np.vstack([_pattern_features(r["text_a"], r["text_b"]) for r in tune])
    y_tune = np.array([int(r["label"]) for r in tune], dtype=np.int32)

    def _best_thr(scores, labels):
        best_t, best_loss = 0.5, 1e9
        for i in range(30, 96):
            t = i / 100.0
            fn = sum(1 for s, y in zip(scores, labels) if s < t and y == 1)
            fp = sum(1 for s, y in zip(scores, labels) if s >= t and y == 0)
            loss = fn + 2 * fp
            if (loss, -t) < (best_loss, -best_t):
                best_loss, best_t = loss, t
        return best_t, best_loss

    best_C, best_pat_clf, best_pat_thr, best_pat_loss = None, None, 0.5, 1e9
    for C in (0.001, 0.005, 0.01, 0.02, 0.05, 0.1, 0.25, 0.5, 1.0):
        clf = LogisticRegression(C=C, max_iter=1000, class_weight="balanced")
        clf.fit(X_pat_train, y_train)
        p_tune = clf.predict_proba(X_pat_tune)[:, 1]
        thr, loss = _best_thr(p_tune, y_tune)
        if loss < best_pat_loss:
            best_C, best_pat_clf, best_pat_thr, best_pat_loss = C, clf, thr, loss

    def _pat_score(ta: str, tb: str) -> float:
        x = _pattern_features(ta, tb).reshape(1, -1)
        return float(best_pat_clf.predict_proba(x)[0, 1])

    tune_cur_scores = [
        _current_score(r["text_a"], r["text_b"], r["taluka_a"], r["locality_a"], r["taluka_b"], r["locality_b"], float(r["time_gap_days"]))
        for r in tune
    ]
    tune_comb_scores = [
        _comb_score(r["text_a"], r["text_b"], r["taluka_a"], r["locality_a"], r["taluka_b"], r["locality_b"], float(r["time_gap_days"]))
        for r in tune
    ]
    thr_cur = settings.CLUSTER_SIMILARITY_THRESHOLD  # 0.52
    thr_comb, _ = _best_thr(tune_comb_scores, y_tune)

    print(f"\nTuned on `tune` ({len(tune)} pairs):")
    print(f"  Current matching thr = {thr_cur:.2f} (production default)")
    print(f"  Existing combined thr = {thr_comb:.2f}")
    print(f"  Pattern classifier best C = {best_C}, thr = {best_pat_thr:.2f}")

    # 5. Pair-level evaluation on test (including negation errors on opposite pairs)
    test_cur = [_current_score(r["text_a"], r["text_b"], r["taluka_a"], r["locality_a"], r["taluka_b"], r["locality_b"], float(r["time_gap_days"])) for r in test]
    test_comb = [_comb_score(r["text_a"], r["text_b"], r["taluka_a"], r["locality_a"], r["taluka_b"], r["locality_b"], float(r["time_gap_days"])) for r in test]
    test_pat = [_pat_score(r["text_a"], r["text_b"]) for r in test]

    print(f"\n=== PAIR-LEVEL TEST RESULTS (n={len(test)}: pos={sum(r['label']=='1' for r in test)}, neg={sum(r['label']=='0' for r in test)}, opposite={sum(r['type']=='opposite' for r in test)}) ===")
    for name, scores, thr in [
        ("Current matching", test_cur, thr_cur),
        ("Existing combined", test_comb, thr_comb),
        ("Pattern classifier", test_pat, best_pat_thr),
    ]:
        fp = sum(1 for r, s in zip(test, scores) if s >= thr and r["label"] == "0")
        fn = sum(1 for r, s in zip(test, scores) if s < thr and r["label"] == "1")
        opp_err = sum(1 for r, s in zip(test, scores) if r["type"] == "opposite" and s >= thr)
        opp_n = sum(1 for r in test if r["type"] == "opposite")
        print(f"  {name:20s} (thr={thr:.2f}) | wrong_pos={fp}/45 | missed={fn}/38 | negation_err={opp_err}/{opp_n}")

    # 6. Build per-query candidate pools in test (filtered by taluka, locality, time <= 15 days; ranked WITHOUT cut-off)
    # Collect all unique complaint items in test with their metadata
    pos_pairs = [r for r in test if r["label"] == "1"]
    # Map (family_id, text) -> set of true-duplicate texts in that family
    true_partners = defaultdict(set)
    for r in test:
        if r["label"] == "1":
            true_partners[(r["family_id"], r["text_a"])].add(r["text_b"])
            true_partners[(r["family_id"], r["text_b"])].add(r["text_a"])

    # Unique candidate texts per (taluka, locality) in test
    loc_texts = defaultdict(list)
    seen_lt = set()
    for r in test:
        for t, tal, loc in [
            (r["text_a"], r["taluka_a"], r["locality_a"]),
            (r["text_b"], r["taluka_b"], r["locality_b"]),
        ]:
            key = (tal.strip().lower(), loc.strip().lower(), t)
            if key not in seen_lt:
                seen_lt.add(key)
                loc_texts[(tal.strip().lower(), loc.strip().lower())].append((t, tal, loc, r["family_id"]))

    # Also build time lookup for pairs from test (default 7 days for cross-family same-locality distractors)
    pair_meta = {}
    for r in test:
        pair_meta[(r["text_a"], r["text_b"])] = (float(r["time_gap_days"]), r["type"])
        pair_meta[(r["text_b"], r["text_a"])] = (float(r["time_gap_days"]), r["type"])

    query_results = []
    for pr in pos_pairs:
        qa = pr["text_a"]
        qb_true = pr["text_b"]
        fam = pr["family_id"]
        tal_q, loc_q = pr["taluka_a"], pr["locality_a"]

        # Pool: all texts in test passing taluka, locality, time filter, excluding qa and OTHER true duplicates of qa
        other_trues = true_partners[(fam, qa)] - {qb_true}
        cands = []
        for tb, tal_b, loc_b, fam_b in loc_texts[(tal_q.strip().lower(), loc_q.strip().lower())]:
            if tb == qa or tb in other_trues:
                continue
            days, ptype = pair_meta.get((qa, tb), (7.0, "cross_family_same_loc"))
            if not _passes_location_time_filter(tal_q, loc_q, tal_b, loc_b, days, 15):
                continue
            is_true = (tb == qb_true)
            is_opp = (ptype == "opposite")
            s_cur = _current_score(qa, tb, tal_q, loc_q, tal_b, loc_b, days)
            s_comb = _comb_score(qa, tb, tal_q, loc_q, tal_b, loc_b, days)
            s_pat = _pat_score(qa, tb)
            cands.append({
                "text": tb, "is_true": is_true, "is_opp": is_opp,
                "cur": s_cur, "comb": s_comb, "pat": s_pat,
            })

        r_cur = sorted(cands, key=lambda c: -c["cur"])
        r_comb = sorted(cands, key=lambda c: -c["comb"])
        r_pat = sorted(cands, key=lambda c: -c["pat"])

        # Current top 3 + Pattern top 3 (deduplicated, preserving order)
        merged_3_3 = []
        seen_t = set()
        for c in r_cur[:3] + r_pat[:3]:
            if c["text"] not in seen_t:
                seen_t.add(c["text"])
                merged_3_3.append(c)

        top5_cur = r_cur[:5]
        query_results.append({
            "pair": pr, "pool_size": len(cands),
            "r_cur": r_cur, "r_comb": r_comb, "r_pat": r_pat,
            "merged_3_3": merged_3_3, "top5_cur": top5_cur,
        })

    pool_sizes = [q["pool_size"] for q in query_results]
    print(f"\n=== RANKING WITHOUT CUT-OFF ({len(query_results)} queries; pool size min={min(pool_sizes)}, mean={np.mean(pool_sizes):.1f}, max={max(pool_sizes)}) ===")

    for label, key in [("Current matching", "r_cur"), ("Existing combined", "r_comb"), ("Pattern classifier", "r_pat")]:
        t1 = sum(1 for q in query_results if q[key][0]["is_true"])
        t3 = sum(1 for q in query_results if any(c["is_true"] for c in q[key][:3]))
        wrong_in_t3 = sum(sum(1 for c in q[key][:3] if not c["is_true"]) for q in query_results)
        opp_in_t3 = sum(sum(1 for c in q[key][:3] if c["is_opp"]) for q in query_results)
        print(f"  {label:20s} | top1={t1}/{len(query_results)} ({t1/len(query_results)*100:.1f}%) | top3={t3}/{len(query_results)} ({t3/len(query_results)*100:.1f}%) | wrong_in_top3={wrong_in_t3} | opp_in_top3={opp_in_t3} | list_len=3.0")

    # Compare Current top 3 + Pattern top 3 vs Current top 5
    m_hit = sum(1 for q in query_results if any(c["is_true"] for c in q["merged_3_3"]))
    m_wrong = sum(sum(1 for c in q["merged_3_3"] if not c["is_true"]) for q in query_results)
    m_opp = sum(sum(1 for c in q["merged_3_3"] if c["is_opp"]) for q in query_results)
    m_lens = [len(q["merged_3_3"]) for q in query_results]

    c5_hit = sum(1 for q in query_results if any(c["is_true"] for c in q["top5_cur"]))
    c5_wrong = sum(sum(1 for c in q["top5_cur"] if not c["is_true"]) for q in query_results)
    c5_opp = sum(sum(1 for c in q["top5_cur"] if c["is_opp"]) for q in query_results)
    c5_lens = [len(q["top5_cur"]) for q in query_results]

    print(f"\n=== COMBINED LIST (Current top 3 + Pattern top 3) vs CURRENT TOP 5 ===")
    print(f"  {'Current top 3 + Pattern top 3':30s} | recall={m_hit}/{len(query_results)} ({m_hit/len(query_results)*100:.1f}%) | wrong_in_list={m_wrong} | opp_in_list={m_opp} | list_len min={min(m_lens)}, mean={np.mean(m_lens):.2f}, max={max(m_lens)}")
    print(f"  {'Current top 5':30s} | recall={c5_hit}/{len(query_results)} ({c5_hit/len(query_results)*100:.1f}%) | wrong_in_list={c5_wrong} | opp_in_list={c5_opp} | list_len min={min(c5_lens)}, mean={np.mean(c5_lens):.2f}, max={max(c5_lens)}")

    # Results by language (same-lang vs cross-lang, and by language pair buckets)
    print(f"\n=== RESULTS BY LANGUAGE (Query Top-1 / Top-3) ===")
    buckets = defaultdict(list)
    for q in query_results:
        la, lb = q["pair"]["lang_a"], q["pair"]["lang_b"]
        same_sc = "same_lang" if la == lb else "cross_lang"
        buckets[same_sc].append(q)
        for b in {_lang_bucket(la), _lang_bucket(lb)}:
            buckets[f"involves:{b}"].append(q)

    for bname in sorted(buckets):
        qs = buckets[bname]
        n = len(qs)
        c_t1 = sum(1 for q in qs if q["r_cur"][0]["is_true"])
        c_t3 = sum(1 for q in qs if any(c["is_true"] for c in q["r_cur"][:3]))
        cb_t1 = sum(1 for q in qs if q["r_comb"][0]["is_true"])
        cb_t3 = sum(1 for q in qs if any(c["is_true"] for c in q["r_comb"][:3]))
        p_t1 = sum(1 for q in qs if q["r_pat"][0]["is_true"])
        p_t3 = sum(1 for q in qs if any(c["is_true"] for c in q["r_pat"][:3]))
        m_rec = sum(1 for q in qs if any(c["is_true"] for c in q["merged_3_3"]))
        c5_rec = sum(1 for q in qs if any(c["is_true"] for c in q["top5_cur"]))
        print(f"  {bname:25s} (n={n:2d}) | Cur {c_t1}/{c_t3} | Comb {cb_t1}/{cb_t3} | Pat {p_t1}/{p_t3} | Cur3+Pat3={m_rec}/{n} vs Cur5={c5_rec}/{n}")


if __name__ == "__main__":
    main()
