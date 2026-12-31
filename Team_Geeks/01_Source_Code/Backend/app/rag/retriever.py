"""Hybrid retrieval: dense + BM25 + character n-grams, fused by rank, gated for relevance, near-copies collapsed."""
from __future__ import annotations

import re
import statistics
import threading
from collections import Counter

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import HistoryGrievance
from app.nlp.retrieval import _parse_date
from app.rag import text as T
from app.rag.embedder import from_settings
from app.rag.store import VectorStore

RRF_K = 60.0
WEIGHTS = {"dense": 1.6, "keyword": 1.0, "fuzzy": 0.6}
MIN_FUZZY = 0.22          # character n-gram cosine that counts as a match without shared words (typos)
MIN_COVERAGE = 0.34       # share of the query's words a keyword-only match must contain


def _record(r: HistoryGrievance) -> dict:
    start, end = _parse_date(r.submission_date), _parse_date(r.resolution_date)
    return {"id": r.grievance_id, "text": r.complaint_text or "", "category_id": r.category_id,
            "category": r.category or "", "subcategory": r.subcategory or "", "department_id": r.department_id,
            "taluka": r.broad_location_taluka or "", "locality": r.broad_location_locality or "",
            "resolution": (r.resolution_text or "").strip(), "feedback": (r.citizen_feedback or "").strip(),
            "days": max(0, (end - start).days) if start and end else None,
            "sensitive": False, "identity_hiding": False}


def _signature(rec: dict) -> str:
    """Records that differ only in place names or numbers are the same precedent."""
    s = rec["text"].lower()
    for place in (rec["locality"], rec["taluka"]):
        if place:
            s = s.replace(place.lower(), " ")
    return re.sub(r"[\d\W_]+", " ", s).strip() + "|" + rec["resolution"]


class HybridRetriever:
    def __init__(self, embedder=None, store: VectorStore | None = None):
        self.embedder = embedder
        self.store = store or VectorStore(settings.DATA_DIR / ".cache" / "rag_vectors.db")
        self._lock = threading.Lock()
        self._count = -1
        self._index = None

    def build(self, db: Session) -> None:
        # Sensitive and identity-hiding history is never indexed, so it is never embedded or sent anywhere.
        rows = db.query(HistoryGrievance).filter(HistoryGrievance.sensitive.isnot(True),
                                                 HistoryGrievance.identity_hiding.isnot(True)).order_by(
            HistoryGrievance.grievance_id).all()
        records = [_record(r) for r in rows]
        docs = [f"{r['category']}. {r['subcategory']}. {r['text']}" for r in records]
        if not records:
            self._index = None
            return
        fuzzy = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, preprocessor=str.lower)
        tokens = [T.content_words(d) for d in docs]
        self._index = {"records": records, "docs": docs, "words": [set(t) for t in tokens], "bm25": BM25Okapi(tokens),
                       "fuzzy": fuzzy, "fuzzy_m": fuzzy.fit_transform(docs),
                       "dense_m": self.store.matrix(docs, self.embedder) if self.embedder else None}

    def _ready(self, db: Session):
        with self._lock:
            count = db.query(HistoryGrievance).count()
            if self._index is None or self._count != count:
                self.build(db)
                self._count = count
            elif self.embedder and self._index["dense_m"] is None:      # the provider was down at build time
                self._index["dense_m"] = self.store.matrix(self._index["docs"], self.embedder)
            return self._index

    def search(self, db: Session, query: str, *, top_k: int = 5, taluka: str | None = None,
               locality: str | None = None, allow=None) -> dict:
        ix = self._ready(db)
        query = T.clean(query)
        mode = "keyword_only"
        if ix is None or not query:
            return {"mode": mode, "hits": []}
        records = ix["records"]
        n = len(records)
        pieces = T.parts(query)
        expanded = [T.expand(p) for p in pieces]
        dense_q = None
        if ix["dense_m"] is not None:
            dense_q = self.embedder.embed(pieces)          # the citizen's own words: the model is multilingual
            if dense_q is not None and dense_q.shape[1] == ix["dense_m"].shape[1]:
                mode = "dense+keyword"
            else:
                dense_q = None
        fused = np.zeros(n)
        best = [dict(dense=0.0, fuzzy=0.0, coverage=0.0, matched=[]) for _ in range(n)]
        relevant = np.zeros(n, dtype=bool)
        for i, piece in enumerate(expanded):
            q_words = list(dict.fromkeys(T.content_words(piece)))
            latin = [w for w in q_words if w.isascii()]
            channels = {"keyword": np.asarray(ix["bm25"].get_scores(q_words), dtype=float),
                        "fuzzy": (ix["fuzzy_m"] @ ix["fuzzy"].transform([piece]).T).toarray().ravel()}
            if dense_q is not None:
                channels["dense"] = ix["dense_m"] @ dense_q[i]
            score = np.zeros(n)
            for name, values in channels.items():
                order = np.argsort(-values, kind="stable")
                ranks = np.empty(n)
                ranks[order] = np.arange(1, n + 1)
                score += np.where(values > 0, WEIGHTS[name] / (RRF_K + ranks), 0.0)
            fused = np.maximum(fused, score)
            for j in range(n):
                matched = [w for w in latin if w in ix["words"][j]]
                cover = len(matched) / len(latin) if latin else 0.0
                fz = float(channels["fuzzy"][j])
                ds = float(channels["dense"][j]) if "dense" in channels else 0.0
                best[j]["dense"] = max(best[j]["dense"], ds)
                best[j]["fuzzy"] = max(best[j]["fuzzy"], fz)
                if cover > best[j]["coverage"]:
                    best[j].update(coverage=cover, matched=matched[:6])
                lexical = (len(matched) >= 2 and cover >= MIN_COVERAGE) or fz >= MIN_FUZZY
                relevant[j] |= (ds >= settings.RAG_MIN_DENSE) if dense_q is not None else lexical
        tal, loc = (taluka or "").strip().lower(), (locality or "").strip().lower()
        for j, r in enumerate(records):
            fused[j] *= (1.10 if tal and r["taluka"].lower() == tal else 1.0) * (
                1.08 if loc and loc in r["locality"].lower() else 1.0)
        copies = Counter(_signature(records[j]) for j in range(n) if relevant[j])
        hits, seen, per_resolution = [], set(), Counter()
        for j in np.argsort(-fused, kind="stable"):
            r = records[j]
            sig = _signature(r)
            if not relevant[j] or sig in seen or (allow is not None and not allow(r)):
                continue
            if r["resolution"] and per_resolution[r["resolution"]] >= 2:
                continue
            seen.add(sig)
            per_resolution[r["resolution"]] += 1
            hits.append({**r, **best[j], "similar_cases": copies[sig],
                         "same_taluka": bool(tal) and r["taluka"].lower() == tal,
                         "same_locality": bool(loc) and loc in r["locality"].lower()})
            if len(hits) == top_k:
                break
        return {"mode": mode, "hits": hits}


def outcome_summary(hits: list) -> dict:
    days = [h["days"] for h in hits if h["days"] is not None]
    fb = [h["feedback"].lower() for h in hits if h["feedback"]]
    return {"cases": len(hits), "median_days": statistics.median(days) if days else None,
            "satisfied": sum(1 for f in fb if f.startswith("satisfied")), "with_feedback": len(fb),
            "categories": dict(Counter(h["subcategory"] for h in hits).most_common(3))}


_default = None


def default_retriever() -> HybridRetriever:
    global _default
    if _default is None:
        _default = HybridRetriever(from_settings())
    return _default
