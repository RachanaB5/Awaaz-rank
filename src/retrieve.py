"""
retrieve.py — Stage 1: fast recall with a bi-encoder.

Embed the job query and all candidates once, pull the top-k pool by cosine
similarity. This is the cheap, high-recall first pass.

Graceful degradation: if sentence-transformers / torch aren't installed, we
fall back to a TF-IDF vectorizer (scikit-learn). Same interface, so the engine
always runs — it just trades a little quality for zero heavy dependencies.
"""
from __future__ import annotations
import numpy as np
from .data import candidate_text

try:
    from sentence_transformers import SentenceTransformer
    _ST_AVAILABLE = True
except Exception:  # noqa: BLE001
    _ST_AVAILABLE = False

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class Retriever:
    def __init__(self, candidates: list[dict], model_name: str):
        self.candidates = candidates
        self.texts = [candidate_text(c) for c in candidates]
        self.mode = "bi-encoder" if _ST_AVAILABLE else "tfidf"

        if _ST_AVAILABLE:
            self.model = SentenceTransformer(model_name)
            self.emb = self.model.encode(
                self.texts, normalize_embeddings=True, show_progress_bar=False
            )
        else:
            self.vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            self.emb = self.vec.fit_transform(self.texts)

    def retrieve(self, query_text: str, top_k: int) -> list[tuple[int, float]]:
        if self.mode == "bi-encoder":
            q = self.model.encode([query_text], normalize_embeddings=True)
            sims = (self.emb @ q[0])
        else:
            q = self.vec.transform([query_text])
            sims = cosine_similarity(q, self.emb)[0]
        idx = np.argsort(-sims)[:top_k]
        return [(int(i), float(sims[i])) for i in idx]
