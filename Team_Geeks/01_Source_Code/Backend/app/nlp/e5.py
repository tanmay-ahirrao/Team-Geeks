"""Local multilingual-e5-small (int8 ONNX). Off unless E5_ENABLED; returns None when it cannot run,
so every caller keeps its current method as the fallback. No complaint text leaves the machine or is logged."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

MODEL_FILE, TOKENIZER_FILE = "model_quantized.onnx", "tokenizer.json"
_lock = threading.Lock()
_loaded = None          # (session, tokenizer) once loaded, False after a failed load


def model_dir() -> Path:
    return Path(settings.E5_MODEL_DIR)


def _load():
    global _loaded
    with _lock:
        if _loaded is None:
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer
                tok = Tokenizer.from_file(str(model_dir() / TOKENIZER_FILE))
                if hasattr(tok, "enable_truncation"):
                    tok.enable_truncation(max_length=512)
                    tok.enable_padding(pad_id=1, pad_token="<pad>")
                else:
                    from tokenizers import Padding, Truncation
                    tok.truncation = Truncation(max_length=512)
                    tok.padding = Padding(pad_id=1, pad_token="<pad>")
                    tok = tok.compile()
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2          # leave CPU for the web server
                session = ort.InferenceSession(str(model_dir() / MODEL_FILE), opts,
                                               providers=["CPUExecutionProvider"])
                _loaded = (session, tok)
            except Exception as e:
                logger.warning("e5 not available (%s); using the current matching", type(e).__name__)
                _loaded = False
    return _loaded


def encode(texts: list, prefix: str = "query", batch: int = 16):
    """Unit vectors, one row per text, or None. prefix: "query" or "passage" (the model was trained with them)."""
    if prefix not in ("query", "passage"):
        raise ValueError("prefix must be 'query' or 'passage'")
    loaded = _load() if texts else None
    if not loaded:
        return None
    session, tok = loaded
    try:
        wanted = {i.name for i in session.get_inputs()}
        rows = []
        for start in range(0, len(texts), batch):
            enc = tok.encode_batch([f"{prefix}: {t}" for t in texts[start:start + batch]])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            hidden = session.run(None, {k: v for k, v in feed.items() if k in wanted})[0]
            weight = mask[..., None].astype(np.float32)
            rows.append((hidden * weight).sum(axis=1) / weight.sum(axis=1))   # mean over real tokens
        vecs = np.vstack(rows).astype(np.float32)
        return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    except Exception as e:
        logger.warning("e5 failed (%s); using the current matching", type(e).__name__)
        return None


def similarity(a: str, b: str):
    """Cosine of two complaints (both as "query"), or None."""
    if not (a or "").strip() or not (b or "").strip():
        return None
    vecs = encode([a, b])
    return None if vecs is None else float(vecs[0] @ vecs[1])
