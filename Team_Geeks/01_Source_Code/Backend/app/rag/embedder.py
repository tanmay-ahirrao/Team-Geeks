"""Dense embeddings from any OpenAI-compatible /embeddings endpoint. Separate from the duplicate detector's engine."""
from __future__ import annotations

import logging

import numpy as np
import requests

from app.core.config import settings

logger = logging.getLogger(__name__)


class HostedEmbedder:
    def __init__(self, url: str, key: str, model: str, timeout: float = 15.0, batch: int = 64):
        self.url, self.key, self.model, self.timeout, self.batch = url, key, model, timeout, batch

    def embed(self, texts: list):
        """Unit vectors, one row per text; None on any failure. Errors are logged without text or key."""
        rows = []
        try:
            for i in range(0, len(texts), self.batch):
                chunk = texts[i:i + self.batch]
                r = requests.post(self.url, headers={"Authorization": f"Bearer {self.key}"},
                                  json={"model": self.model, "input": chunk}, timeout=self.timeout)
                r.raise_for_status()
                data = sorted(r.json()["data"], key=lambda d: d["index"])
                if len(data) != len(chunk):
                    raise ValueError("short_response")
                rows += [d["embedding"] for d in data]
            vecs = np.asarray(rows, dtype=np.float32)
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            if vecs.ndim != 2 or not np.isfinite(vecs).all() or (norms == 0).any():
                raise ValueError("bad_vectors")
            return vecs / norms
        except Exception as e:
            logger.warning("Embedding call failed (%s); searching by keywords only", type(e).__name__)
            return None


def from_settings():
    if settings.RAG_EMBED_URL and settings.RAG_EMBED_KEY:
        return HostedEmbedder(settings.RAG_EMBED_URL, settings.RAG_EMBED_KEY, settings.RAG_EMBED_MODEL)
    return None
