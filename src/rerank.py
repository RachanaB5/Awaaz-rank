"""
rerank.py — Stage 2: precision with a cross-encoder.

The bi-encoder scores the job and candidate independently. The cross-encoder
reads the (job, candidate) PAIR together and scores nuanced fit — this is what
separates "shares keywords" from "actually a match", and it's where most
cosine-similarity-only submissions lose.

Fallback: if sentence-transformers is unavailable, reuse the retrieval
similarity as the semantic score (still ranked, just less nuanced).
"""
from __future__ import annotations
import numpy as np
from .data import candidate_text

try:
    from sentence_transformers import CrossEncoder
    _CE_AVAILABLE = True
except Exception:  # noqa: BLE001
    _CE_AVAILABLE = False


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


class Reranker:
    def __init__(self, model_name: str):
        self.mode = "cross-encoder" if _CE_AVAILABLE else "passthrough"
        self.model = CrossEncoder(model_name) if _CE_AVAILABLE else None

    def rerank(self, query_text: str, candidates: list[dict],
               retrieval_scores: list[float]) -> list[float]:
        if self.mode == "cross-encoder":
            pairs = [[query_text, candidate_text(c)] for c in candidates]
            raw = self.model.predict(pairs)
            return _sigmoid(np.asarray(raw)).tolist()
        # passthrough: min-max normalise retrieval scores to [0,1]
        s = np.asarray(retrieval_scores, dtype=float)
        if s.max() - s.min() < 1e-9:
            return [0.5] * len(s)
        return ((s - s.min()) / (s.max() - s.min())).tolist()
