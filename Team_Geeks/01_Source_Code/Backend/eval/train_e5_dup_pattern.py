"""Train and save the lightweight e5 pattern classifier (|a - b|, a * b) on train split of e5_pairs_full_v3.csv.

Does NOT retrain e5. Uses C=0.5 (chosen on tune split in eval/e5_dup_step_b.py).
Saves weights to data/models/e5_dup_pattern.npz.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.nlp import e5  # noqa: E402


def main() -> None:
    csv_path = ROOT / "e5_pairs_full_v3.csv"
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        train = [r for r in csv.DictReader(f) if r["split"] == "train" and r["type"] != "filter_only"]

    texts = sorted({r["text_a"] for r in train} | {r["text_b"] for r in train})
    vecs = e5.encode(texts, prefix="query")
    assert vecs is not None, "e5 failed to encode train texts"
    vec_map = {t: vecs[i] for i, t in enumerate(texts)}

    X = np.vstack([
        np.concatenate([np.abs(vec_map[r["text_a"]] - vec_map[r["text_b"]]), vec_map[r["text_a"]] * vec_map[r["text_b"]]])
        for r in train
    ]).astype(np.float32)
    y = np.array([int(r["label"]) for r in train], dtype=np.int32)

    clf = LogisticRegression(C=0.5, max_iter=1000, class_weight="balanced")
    clf.fit(X, y)

    out = ROOT / "data" / "models" / "e5_dup_pattern.npz"
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(str(out), coef=clf.coef_[0].astype(np.float32), intercept=np.array([clf.intercept_[0]], dtype=np.float32))
    print(f"Saved {out} (train n={len(train)}, features={X.shape[1]})")


if __name__ == "__main__":
    main()
