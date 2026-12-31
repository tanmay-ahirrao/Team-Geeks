"""
Shared CPU-light Embedding Layer (Feature B & C).
- Supports hosted OpenAI-compatible /v1/embeddings API when configured.
- Automatically falls back to scikit-learn TF-IDF (word + char_wb n-grams) on API failure or offline mode.
- Caches corpus vectors on disk for instant startup.
"""
import hashlib
import logging
import math
import threading
import os
import pickle
from collections import Counter, OrderedDict
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

import numpy as np
import requests
from scipy.sparse import hstack, vstack, csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from app.core.config import settings

logger = logging.getLogger(__name__)

_VECTOR_CACHE = 5000      # texts; a job that scans twice (triage, then grouping) reuses them
_char_analyzer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).build_analyzer()


@lru_cache(maxsize=_VECTOR_CACHE)
def _char_counts(text: str):
    counts = Counter(_char_analyzer(text))
    return counts, sum(n * n for n in counts.values())


def _pair_fit_similarity(a: str, b: str) -> float:
    """Same value as fitting TfidfVectorizer on just these two texts, from counts made once per text.
    With two documents a shared n-gram has idf 1 and an unshared one 1 + ln(1.5)."""
    (ca, sa), (cb, sb) = _char_counts(a), _char_counts(b)
    shared = ca.keys() & cb.keys()
    if not shared:
        return 0.0
    k = (1.0 + math.log(1.5)) ** 2
    dot = sum(ca[t] * cb[t] for t in shared)
    na = k * sa - (k - 1) * sum(ca[t] * ca[t] for t in shared)
    nb = k * sb - (k - 1) * sum(cb[t] * cb[t] for t in shared)
    return min(1.0, dot / math.sqrt(na * nb))


class SharedEmbeddingEngine:
    def __init__(self):
        self.backend = os.getenv("EMBEDDING_BACKEND", getattr(settings, "EMBEDDING_BACKEND", "auto"))
        self.api_url = os.getenv("EMBEDDING_API_URL", getattr(settings, "EMBEDDING_API_URL", ""))
        self.api_key = os.getenv("EMBEDDING_API_KEY", getattr(settings, "EMBEDDING_API_KEY", ""))
        self.api_model = os.getenv("EMBEDDING_MODEL", getattr(settings, "EMBEDDING_MODEL", "text-embedding-3-small"))

        self._word_vec: Optional[TfidfVectorizer] = None
        self._char_vec: Optional[TfidfVectorizer] = None
        self._corpus_matrix: Optional[np.ndarray] = None
        self._corpus_hash: Optional[str] = None
        self._active_mode: str = "tfidf"
        self._vectors: "OrderedDict[str, csr_matrix]" = OrderedDict()
        self._vectors_of = None       # the vectorizer the cached rows came from
        self._used = threading.local()

    @property
    def last_model(self) -> str:
        """Model behind this thread's latest comparison, for the audit log. "rules" when none was used."""
        return getattr(self._used, "model", "rules")

    @property
    def active_mode(self) -> str:
        return self._active_mode

    def _use_hosted_api(self) -> bool:
        if self.backend == "tfidf":
            return False
        return bool(self.api_url and self.api_key)

    def _call_hosted_embeddings(self, texts: List[str]) -> Optional[np.ndarray]:
        if not self._use_hosted_api() or not texts:
            return None
        try:
            resp = requests.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.api_model, "input": texts},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            vecs = [item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])]
            arr = np.asarray(vecs, dtype=np.float32)
            return normalize(arr)
        except Exception as e:
            logger.warning(f"Hosted embedding API failed ({e}); falling back to TF-IDF.")
            return None

    def _fit_tfidf(self, texts: List[str]) -> csr_matrix:
        self._word_vec = TfidfVectorizer(
            ngram_range=(1, 2), min_df=1, max_features=4096, sublinear_tf=True
        )
        self._char_vec = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=2, max_features=6144, sublinear_tf=True
        )
        w = self._word_vec.fit_transform(texts)
        c = self._char_vec.fit_transform(texts)
        mat = normalize(hstack([w * 0.65, c * 0.35]).tocsr())
        self._active_mode = "tfidf"
        return mat

    def _transform_tfidf(self, texts: List[str]) -> csr_matrix:
        if self._word_vec is None or self._char_vec is None:
            # Emergency standalone fit on the texts themselves if corpus wasn't built
            return self._fit_tfidf(texts)
        w = self._word_vec.transform(texts)
        c = self._char_vec.transform(texts)
        return normalize(hstack([w * 0.65, c * 0.35]).tocsr())

    def fit_corpus(self, texts: List[str], cache_dir: Optional[Path] = None) -> None:
        if not texts:
            return
        h = hashlib.sha256(f"{len(texts)}:{texts[0][:40]}:{texts[-1][:40]}".encode("utf-8", errors="ignore")).hexdigest()[:16]
        cache_file = (cache_dir or (settings.DATA_DIR / ".cache")) / f"emb_{h}.pkl"

        if cache_file.exists() and not self._use_hosted_api():
            try:
                with open(cache_file, "rb") as f:
                    cached = pickle.load(f)
                self._word_vec = cached["word_vec"]
                self._char_vec = cached["char_vec"]
                self._corpus_matrix = cached["matrix"]
                self._corpus_hash = h
                self._active_mode = "tfidf"
                return
            except Exception:
                pass

        if self._use_hosted_api():
            hosted = self._call_hosted_embeddings(texts)
            if hosted is not None:
                self._corpus_matrix = hosted
                self._corpus_hash = h
                self._active_mode = "hosted"
                return

        mat = self._fit_tfidf(texts)
        self._corpus_matrix = mat
        self._corpus_hash = h
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_file, "wb") as f:
                pickle.dump(
                    {"word_vec": self._word_vec, "char_vec": self._char_vec, "matrix": mat},
                    f,
                )
        except Exception as e:
            logger.debug(f"Could not write embedding cache: {e}")

    def query_similarities(self, query_text: str) -> np.ndarray:
        """Returns cosine similarities between query_text and all fitted corpus documents."""
        if self._corpus_matrix is None:
            return np.array([], dtype=np.float32)

        if self._active_mode == "hosted":
            q_vec = self._call_hosted_embeddings([query_text])
            if q_vec is not None:
                sims = (self._corpus_matrix @ q_vec.T).ravel()
                return np.clip(sims, 0.0, 1.0)
            # Hosted failed at query time: fall back to TF-IDF if vectorizers weren't fitted
            logger.warning("Hosted query embedding failed; using zero semantic vector fallback.")
            return np.zeros(self._corpus_matrix.shape[0], dtype=np.float32)

        q_mat = self._transform_tfidf([query_text])
        sims = (self._corpus_matrix @ q_mat.T).toarray().ravel()
        return np.clip(sims, 0.0, 1.0)

    def _rows(self, texts: List[str]):
        """One TF-IDF row per text from the fitted vectorizers, each computed once and cached."""
        if self._vectors_of is not self._word_vec:         # refitted: old rows are in another vector space
            self._vectors.clear()
            self._vectors_of = self._word_vec
        new = [t for t in dict.fromkeys(texts) if t not in self._vectors]
        fresh = {}
        if new:
            mat = self._transform_tfidf(new)
            fresh = {t: mat[i] for i, t in enumerate(new)}
        rows = [fresh[t] if t in fresh else self._vectors[t] for t in texts]
        self._vectors.update(fresh)
        while len(self._vectors) > _VECTOR_CACHE:
            self._vectors.popitem(last=False)
        return vstack(rows).tocsr()

    def similarities(self, text: str, others: List[str]) -> List[float]:
        """pair_similarity(text, o) for every o, vectorising each distinct text once."""
        out = [0.0] * len(others)
        self._used.model = "rules"
        live = [i for i, o in enumerate(others) if o.strip()]
        if not text.strip() or not live:
            return out
        unique = list(dict.fromkeys(others[i] for i in live))
        sims = None
        if self._use_hosted_api():
            batch = [text] + unique
            parts = [self._call_hosted_embeddings(batch[i:i + 256]) for i in range(0, len(batch), 256)]
            if all(p is not None for p in parts):
                vecs = np.vstack(parts)
                sims = vecs[1:] @ vecs[0]
                self._used.model = self.api_model
        if sims is None and self._word_vec is not None and self._char_vec is not None:
            mat = self._rows([text] + unique)
            sims = (mat[1:] @ mat[0].T).toarray().ravel()
        if sims is None:
            sims = [_pair_fit_similarity(text, o) for o in unique]
        by_text = {o: float(min(1.0, max(0.0, s))) for o, s in zip(unique, sims)}
        for i in live:
            out[i] = by_text[others[i]]
        return out

    def pair_similarity(self, text_a: str, text_b: str) -> float:
        """Computes semantic cosine similarity between two texts (reused by Duplicate Detection)."""
        return self.similarities(text_a, [text_b])[0]


embedding_engine = SharedEmbeddingEngine()
