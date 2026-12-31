"""
Leave-One-Out (LOO) Evaluation & Calibration for Case Memory Retrieval (Feature B / B4).
Evaluates BM25-only vs Hybrid (BM25 + TF-IDF RRF) over the 800 rows in data/mock_grievance_history.csv,
and derives calibrated STRONG / MEDIUM / WEAK similarity thresholds from precision targets.
"""
import csv
import json
from pathlib import Path
from typing import Dict, Any, List

import numpy as np
from rank_bm25 import BM25Okapi
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from app.nlp.retrieval import tokenize

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "mock_grievance_history.csv"


def run_loo_eval() -> Dict[str, Any]:
    with open(DATA_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Query = complaint_text only (realistic citizen query without leaking category label)
    # Index = category + subcategory + locality + complaint_text (same as production index)
    docs_index = [f"{r['category']} {r['subcategory']} {r['broad_location_locality']} {r['complaint_text']}" for r in rows]
    queries = [r["complaint_text"] for r in rows]
    cats = [r["category_id"] for r in rows]

    tokenized_docs = [tokenize(d) for d in docs_index]
    bm25 = BM25Okapi(tokenized_docs)

    word_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=4096, sublinear_tf=True)
    char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=6144, sublinear_tf=True)
    doc_mat = normalize(hstack([word_vec.fit_transform(docs_index) * 0.65, char_vec.fit_transform(docs_index) * 0.35]).tocsr())
    q_mat = normalize(hstack([word_vec.transform(queries) * 0.65, char_vec.transform(queries) * 0.35]).tocsr())
    sem_all = (q_mat @ doc_mat.T).toarray()

    n = len(rows)
    bm25_top1 = bm25_top5 = 0
    hyb_top1 = hyb_top5 = 0
    hyb_sims_correct: List[float] = []
    hyb_sims_wrong: List[float] = []

    k_rrf = 60.0
    for i in range(n):
        q_tok = tokenize(queries[i])
        b_scores = np.asarray(bm25.get_scores(q_tok), dtype=float)
        s_scores = np.asarray(sem_all[i], dtype=float)

        # Exclude self (leave-one-out)
        b_scores[i] = -1e9
        s_scores[i] = -1e9

        b_order = np.argsort(-b_scores)
        s_order = np.argsort(-s_scores)

        # BM25-only
        b_top5_cats = [cats[idx] for idx in b_order[:5]]
        if b_top5_cats[0] == cats[i]:
            bm25_top1 += 1
        if cats[i] in b_top5_cats:
            bm25_top5 += 1

        # Hybrid RRF
        b_ranks = np.empty(n, dtype=float)
        b_ranks[b_order] = np.arange(1, n + 1)
        s_ranks = np.empty(n, dtype=float)
        s_ranks[s_order] = np.arange(1, n + 1)

        rrf = (1.0 / (k_rrf + b_ranks)) + (1.0 / (k_rrf + s_ranks))
        rrf[i] = -1e9
        h_order = np.argsort(-rrf)

        h_top5_cats = [cats[idx] for idx in h_order[:5]]
        if h_top5_cats[0] == cats[i]:
            hyb_top1 += 1
            hyb_sims_correct.append(float(s_scores[h_order[0]]))
        else:
            hyb_sims_wrong.append(float(s_scores[h_order[0]]))
        if cats[i] in h_top5_cats:
            hyb_top5 += 1

    # Calibrate semantic similarity cutoffs for precision targets
    all_pairs = [(s, 1) for s in hyb_sims_correct] + [(s, 0) for s in hyb_sims_wrong]
    calibration = {}
    for thr in (0.20, 0.25, 0.30, 0.35, 0.40, 0.45):
        sub = [y for s, y in all_pairs if s >= thr]
        if sub:
            calibration[f"{thr:.2f}"] = {"count": len(sub), "top1_precision": round(sum(sub) / len(sub), 3)}

    return {
        "n_cases": n,
        "bm25_only": {
            "top1_accuracy": round(bm25_top1 / n, 4),
            "top5_accuracy": round(bm25_top5 / n, 4),
        },
        "hybrid_rrf": {
            "top1_accuracy": round(hyb_top1 / n, 4),
            "top5_accuracy": round(hyb_top5 / n, 4),
        },
        "top1_cosine_calibration": calibration,
    }


if __name__ == "__main__":
    print(json.dumps(run_loo_eval(), indent=2))
