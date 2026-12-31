"""A small persistent vector store: SQLite for the vectors, NumPy for cosine search.

Rows are keyed by (model, hash of the text), so an edited record is re-embedded and nothing stale is reused.
Exact search over a few thousand rows takes milliseconds; swap this class for pgvector if the history grows."""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np


class VectorStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cx = sqlite3.connect(self.path, timeout=10)
        cx.execute("create table if not exists vectors(model text, key text, vec blob, primary key(model, key))")
        return cx

    def matrix(self, texts: list, embedder):
        """Vectors for texts, embedding only the ones not stored yet. None if they cannot all be had."""
        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
        with closing(self._open()) as cx:
            have = {k: np.frombuffer(v, dtype=np.float32) for k, v in
                    cx.execute("select key, vec from vectors where model=?", (embedder.model,))}
            missing = {k: t for k, t in zip(keys, texts) if k not in have}
            if missing:
                vecs = embedder.embed(list(missing.values()))
                if vecs is None:
                    return None
                with cx:
                    cx.executemany("insert or replace into vectors values(?,?,?)",
                                   [(embedder.model, k, v.tobytes()) for k, v in zip(missing, vecs)])
                have.update(zip(missing, vecs))
        return np.vstack([have[k] for k in keys]) if keys else None
