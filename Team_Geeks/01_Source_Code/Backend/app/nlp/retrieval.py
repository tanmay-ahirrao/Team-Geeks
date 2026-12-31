"""
Case Memory & RAG Retrieval Engine (Module 03, Feature B).
Hybrid search over the 800-case Official Mock Grievance History:
- BM25 token-based ranking + Shared Semantic Embeddings combined via Reciprocal Rank Fusion (RRF)
- Locality-aware boosting (taluka + locality) with automatic global fallback (fixes B3)
- Calibrated similarity mapping & quality thresholds (fixes B4)
- "What worked" intelligence: days_to_resolve, citizen_feedback quality, suggested_resolution_note
- Detects sensitive neighbors to feed the Policy Gate's conservative escalation rule.
"""
import re
import logging
import threading
from datetime import datetime
from typing import List, Dict, Any, Optional

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from app.db.models import HistoryGrievance
from app.services.normalizer import normalize_to_english
from app.nlp.embeddings import embedding_engine

logger = logging.getLogger(__name__)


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


def _feedback_quality(feedback: Optional[str]) -> str:
    fb = (feedback or "").strip().lower()
    if "not satisfied" in fb or "dissatisfied" in fb:
        return "LOW"
    if "partially" in fb:
        return "LOW"
    if "satisfied" in fb:
        return "HIGH"
    return "NEUTRAL"


def normalize_token(t: str) -> str:
    """Lightweight suffix normalization for English tokens."""
    if len(t) > 4:
        if t.endswith("ing"):
            return t[:-3]
        if t.endswith("ies"):
            return t[:-3] + "y"
        if t.endswith("es"):
            return t[:-2]
        if t.endswith("s") and not t.endswith("ss"):
            return t[:-1]
    return t


def tokenize(text: str) -> List[str]:
    """Unicode-aware tokenization supporting English, Hindi, and Marathi with light stemming."""
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    tokens = [normalize_token(tok.strip()) for tok in cleaned.split() if len(tok.strip()) > 1]
    return tokens


class CaseRetrievalEngine:
    def __init__(self):
        self.bm25: Optional[BM25Okapi] = None
        self.corpus_records: List[Dict[str, Any]] = []
        self._is_indexed = False
        self._lock = threading.Lock()

    def build_index(self, db: Session):
        """Indexes the history records into BM25 + shared embedding corpus."""
        records = db.query(HistoryGrievance).all()
        new_records = []
        tokenized_corpus = []
        search_strings = []

        for r in records:
            sd = _parse_date(r.submission_date)
            rd = _parse_date(r.resolution_date)
            days_to_resolve = max(0, (rd - sd).days) if (sd and rd) else None
            fb_quality = _feedback_quality(r.citizen_feedback)

            item = {
                "grievance_id": r.grievance_id,
                "complaint_text": r.complaint_text,
                "category_id": r.category_id,
                "category": r.category,
                "subcategory": r.subcategory,
                "department_id": r.department_id,
                "taluka": r.broad_location_taluka,
                "locality": r.broad_location_locality,
                "status": r.status,
                "resolution_text": r.resolution_text or "No resolution text",
                "citizen_feedback": r.citizen_feedback or "No feedback recorded",
                "resolution_quality": fb_quality,
                "days_to_resolve": days_to_resolve,
                "sla_days": r.sla_days,
                "sensitive": r.sensitive,
                "identity_hiding": r.identity_hiding,
                "ai_auto_closed": r.ai_auto_closed,
            }
            search_str = f"{r.category} {r.subcategory} {r.broad_location_locality} {r.complaint_text}"
            tokenized_corpus.append(tokenize(search_str))
            search_strings.append(search_str)
            new_records.append(item)

        if tokenized_corpus:
            bm25 = BM25Okapi(tokenized_corpus)
            embedding_engine.fit_corpus(search_strings)
            self.corpus_records, self.bm25 = new_records, bm25
            self._is_indexed = True
            logger.info(
                f"Indexed {len(self.corpus_records)} history cases into Hybrid Case Memory "
                f"(BM25 + {embedding_engine.active_mode})."
            )

    def _build_suggested_note(self, neighbors: List[Dict[str, Any]]) -> Optional[str]:
        if not neighbors:
            return None
        good = [n for n in neighbors if not n.get("sensitive") and n.get("resolution_quality") != "LOW" and n.get("resolution_text") != "No resolution text"]
        candidates = good or [n for n in neighbors if not n.get("sensitive") and n.get("resolution_text") != "No resolution text"]
        if not candidates:
            return "Review similar confidential precedent(s) in restricted officer workspace before acting."
        top = candidates[0]
        days_str = f"resolved in {top['days_to_resolve']}d" if top.get("days_to_resolve") is not None else "resolved"
        fb_str = top.get("citizen_feedback") or "No feedback"
        cite_ids = ", ".join(c["grievance_id"] for c in candidates[:2])
        return (
            f"Suggested action based on precedent(s) {cite_ids} ({days_str}, {fb_str}): "
            f"{top['resolution_text']}"
        )

    def search(
        self,
        query: str,
        db: Session,
        top_k: int = 5,
        taluka_filter: Optional[str] = None,
        locality_filter: Optional[str] = None,
        allow=None,
    ) -> Dict[str, Any]:
        """
        Retrieves top-k similar historical cases using Hybrid RRF (BM25 + semantic embeddings)
        with locality-aware boosting and calibrated similarity.
        """
        if not self._is_indexed or not self.corpus_records:
            with self._lock:
                if not self._is_indexed or not self.corpus_records:
                    self.build_index(db)

        if not self.bm25 or not self.corpus_records:
            return {
                "neighbors": [],
                "sensitive_neighbor_count": 0,
                "retrieval_quality": "WEAK",
                "top_category_vote": None,
                "suggested_resolution_note": None,
            }

        normalized_query = normalize_to_english(query)
        query_tokens = tokenize(normalized_query)

        if not query_tokens:
            return {
                "neighbors": [],
                "sensitive_neighbor_count": 0,
                "retrieval_quality": "WEAK",
                "top_category_vote": None,
                "suggested_resolution_note": None,
            }

        n = len(self.corpus_records)
        bm25_scores = np.asarray(self.bm25.get_scores(query_tokens), dtype=float)
        sem_scores = np.asarray(embedding_engine.query_similarities(normalized_query), dtype=float)
        if sem_scores.shape[0] != n:
            sem_scores = np.zeros(n, dtype=float)

        b_order = np.argsort(-bm25_scores)
        s_order = np.argsort(-sem_scores)
        b_ranks = np.empty(n, dtype=float)
        b_ranks[b_order] = np.arange(1, n + 1)
        s_ranks = np.empty(n, dtype=float)
        s_ranks[s_order] = np.arange(1, n + 1)

        k_rrf = 60.0
        rrf_scores = (1.0 / (k_rrf + b_ranks)) + (1.0 / (k_rrf + s_ranks))

        tal_low = taluka_filter.strip().lower() if taluka_filter else ""
        loc_low = locality_filter.strip().lower() if locality_filter else ""

        final_scores = []
        for idx in range(n):
            rec = self.corpus_records[idx]
            score = float(rrf_scores[idx])
            if tal_low and (rec["taluka"] or "").strip().lower() == tal_low:
                score *= 1.25
            if loc_low and loc_low in (rec["locality"] or "").strip().lower():
                score *= 1.20
            if rec.get("resolution_quality") == "LOW":
                score *= 0.88
            final_scores.append((score, idx))

        final_scores.sort(key=lambda x: x[0], reverse=True)
        if allow is not None:       # limit what a viewer may see, before the top-k and everything derived from it
            final_scores = [x for x in final_scores if allow(self.corpus_records[x[1]])]

        results = []
        for _, idx in final_scores[:top_k]:
            rec = self.corpus_records[idx]
            b_raw = float(bm25_scores[idx])
            s_raw = float(sem_scores[idx])
            # Calibrated similarity combining semantic cosine and saturated BM25
            bm25_sat = b_raw / (b_raw + 6.0) if b_raw > 0 else 0.0
            cal_sim = round(min(max(0.60 * s_raw + 0.40 * bm25_sat, 0.0), 0.99), 3)

            results.append({
                **rec,
                "similarity": cal_sim,
                "semantic_similarity": round(s_raw, 3),
                "raw_score": round(b_raw, 2),
            })

        # Only sensitive precedents that are actually similar count. The taluka/locality boost pulls unrelated
        # sensitive cases from the same area into the top-k (similarity ~0.35); counting those used to identity-mask
        # and hold ~29% of ordinary complaints (measured on the 800-case history).
        from app.core.config import settings as _settings
        min_sim = float(getattr(_settings, "SENSITIVE_NEIGHBOR_MIN_SIMILARITY", 0.45))
        sensitive_count = sum(1 for r in results if r["sensitive"] and r["similarity"] >= min_sim)
        sensitive_nearby = sum(1 for r in results if r["sensitive"])
        top_sim = results[0]["similarity"] if results else 0.0
        top_bm25 = results[0]["raw_score"] if results else 0.0

        if not results or (top_sim < 0.40 and top_bm25 < 2.5):
            quality = "WEAK"
        elif top_sim >= 0.65 or (top_sim >= 0.55 and top_bm25 >= 6.0):
            quality = "STRONG"
        else:
            quality = "MEDIUM"

        cat_counts: Dict[str, int] = {}
        for r in results:
            if r["similarity"] >= 0.30 or r["raw_score"] > 1.0:
                cat_counts[r["category_id"]] = cat_counts.get(r["category_id"], 0) + 1

        top_vote = (
            max(cat_counts.items(), key=lambda x: x[1])[0]
            if cat_counts
            else (results[0]["category_id"] if results else None)
        )

        return {
            "neighbors": results,
            "sensitive_neighbor_count": sensitive_count,
            "sensitive_in_area_count": sensitive_nearby,       # informational only; never drives policy
            "retrieval_quality": quality,
            "top_category_vote": top_vote,
            "normalized_query": normalized_query,
            "embedding_mode": embedding_engine.active_mode,
            "suggested_resolution_note": self._build_suggested_note(results),
        }


retrieval_engine = CaseRetrievalEngine()
