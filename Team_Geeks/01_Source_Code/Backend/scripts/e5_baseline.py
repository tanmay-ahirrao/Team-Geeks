"""Compare current text matching with e5 (raw and normalized) on eval/e5/pairs.csv.

    python scripts/e5_baseline.py

- Same-locality pairs (`type != 'different_locality'`) are evaluated for text similarity:
  thresholds are selected on `tune` split only and evaluated on `test` split.
- `different_locality` pairs are evaluated through the real `clustering.py` composite
  similarity (with location filter) so locality separation is tested end-to-end.
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import settings                                        # noqa: E402
from app.db.models import Grievance                                         # noqa: E402
from app.db.session import SessionLocal, init_db                            # noqa: E402
from app.nlp import e5                                                      # noqa: E402
from app.nlp.embeddings import embedding_engine                             # noqa: E402
from app.services.clustering import (                                       # noqa: E402
    calculate_token_similarity,
    compute_composite_similarity,
)
from app.services.normalizer import normalize_to_english                    # noqa: E402


def current(a: str, b: str) -> float:
    """The text part of clustering.compute_composite_similarity, offline."""
    a_n, b_n = normalize_to_english(a), normalize_to_english(b)
    return 0.65 * embedding_engine.pair_similarity(a_n, b_n) + 0.35 * calculate_token_similarity(a_n, b_n)


def e5_raw(a: str, b: str) -> float:
    s = e5.similarity(a, b)
    return 0.0 if s is None else s


def e5_normalized(a: str, b: str) -> float:
    s = e5.similarity(normalize_to_english(a), normalize_to_english(b))
    return 0.0 if s is None else s


def errors(rows, scores, thr):
    wrong = sum(1 for r, s in zip(rows, scores) if s >= thr and r["same_incident"] == "0")
    missed = sum(1 for r, s in zip(rows, scores) if s < thr and r["same_incident"] == "1")
    return wrong, missed


def report_text_only(name, rows, score_fn):
    same_loc = [r for r in rows if r["type"] != "different_locality"]
    tune = [r for r in same_loc if r["split"] == "tune"]
    test = [r for r in same_loc if r["split"] == "test"]

    ts = [score_fn(r["text_a"], r["text_b"]) for r in tune]
    thr = min(
        (i / 100 for i in range(20, 100)),
        key=lambda t: (sum(errors(tune, ts, t)), errors(tune, ts, t)[0], -t),
    )

    xs = [score_fn(r["text_a"], r["text_b"]) for r in test]
    wrong, missed = errors(test, xs, thr)
    pos_scores = [s for r, s in zip(test, xs) if r["same_incident"] == "1"]
    neg_scores = [s for r, s in zip(test, xs) if r["same_incident"] == "0"]
    min_true = min(pos_scores) if pos_scores else 0.0
    max_false = max(neg_scores) if neg_scores else 0.0

    print(f"\n=== {name} (same-locality text-only) ===")
    print(f"  threshold from tune ({len(tune)} pairs): {thr:.2f}")
    print(f"  test ({len(test)} pairs): wrong={wrong}/{len(neg_scores)}, missed={missed}/{len(pos_scores)}")
    print(f"  lowest true match={min_true:.4f}, highest false match={max_false:.4f}, margin={min_true - max_false:+.4f}")

    print("  All test pair scores:")
    for r, s in zip(test, xs):
        pred = "1" if s >= thr else "0"
        mark = "OK    " if pred == r["same_incident"] else ("WRONG " if pred == "1" else "MISSED")
        print(f"    {mark} {s:.4f} [y={r['same_incident']} {r['type']}/{r['lang_pair']}] {r['text_a']} | {r['text_b']}")

    for group_col in ("type", "lang_pair"):
        buckets = defaultdict(lambda: [0, 0, 0])  # total, wrong, missed
        for r, s in zip(test, xs):
            b = buckets[r[group_col]]
            b[0] += 1
            if s >= thr and r["same_incident"] == "0":
                b[1] += 1
            elif s < thr and r["same_incident"] == "1":
                b[2] += 1
        print(f"  By {group_col}:")
        for k in sorted(buckets):
            tot, w, m = buckets[k]
            print(f"    {k:18s}: total={tot:2d}, wrong={w}, missed={m}")


def report_different_locality(rows):
    diff_loc = [r for r in rows if r["type"] == "different_locality"]
    init_db()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    thr = float(settings.CLUSTER_SIMILARITY_THRESHOLD)
    wrong = 0
    print(f"\n=== REAL GROUPING LOGIC on different_locality ({len(diff_loc)} pairs, thr={thr:.2f}) ===")
    with SessionLocal() as db:
        for i, r in enumerate(diff_loc):
            g1 = Grievance(
                reference_no=f"E5-A-{i}", citizen_id="c1",
                raw_text=r["text_a"], normalized_text=normalize_to_english(r["text_a"]),
                taluka=r["taluka_a"], locality=r["locality_a"],
                category_id="C001", department_id="D001", created_at=now,
            )
            g2 = Grievance(
                reference_no=f"E5-B-{i}", citizen_id="c2",
                raw_text=r["text_b"], normalized_text=normalize_to_english(r["text_b"]),
                taluka=r["taluka_b"], locality=r["locality_b"],
                category_id="C001", department_id="D001", created_at=now,
            )
            sim = compute_composite_similarity(g1, g2)
            is_wrong = sim >= thr
            wrong += int(is_wrong)
            print(
                f"    {'WRONG ' if is_wrong else 'OK    '} {sim:.4f} [{r['split']} {r['taluka_a']}/{r['locality_a']} vs {r['taluka_b']}/{r['locality_b']}] "
                f"{r['text_a']} | {r['text_b']}"
            )
    print(f"  different_locality wrongly grouped: {wrong}/{len(diff_loc)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with open(ROOT / "eval" / "e5" / "pairs.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    embedding_engine.backend = "tfidf"
    report_text_only("CURRENT matching", rows, current)
    if e5.encode(["test"]) is None:
        print("\ne5: not available yet (install requirements-e5.txt and run scripts/fetch_e5.py)")
    else:
        report_text_only("e5-small (RAW text)", rows, e5_raw)
        report_text_only("e5-small (NORMALIZED text)", rows, e5_normalized)
    report_different_locality(rows)
