"""
pipeline.py — orchestration: JD -> retrieve -> rerank -> fuse -> explain.

This is the whole engine in one readable function. For each job we:
  1. parse the JD into structured requirements
  2. retrieve a top-k candidate pool (bi-encoder, fast recall)
  3. rerank that pool with a cross-encoder (precision)
  4. fuse semantic + skills + seniority + behavioral signals
  5. attach a plain-English reason, return the ranked top-N
"""
from __future__ import annotations
from .jd_parser import parse_jd
from .retrieve import Retriever
from .rerank import Reranker
from .fuse import fuse
from .explain import explain


class RankingEngine:
    def __init__(self, candidates: list[dict], cfg: dict):
        self.candidates = candidates
        self.cfg = cfg
        self.retriever = Retriever(candidates, cfg["models"]["bi_encoder"])
        self.reranker = Reranker(cfg["models"]["cross_encoder"])
        self.weights = cfg["fusion"]["weights"]
        print(f"[engine] retrieval={self.retriever.mode}  "
              f"rerank={self.reranker.mode}")

    def rank_for_job(self, job: dict) -> list[dict]:
        req = parse_jd(job)
        top_k = self.cfg["retrieve"]["top_k"]
        top_n = self.cfg["output"]["top_n"]

        # 1+2 retrieve
        pool = self.retriever.retrieve(req["query_text"], top_k)
        pool_cands = [self.candidates[i] for i, _ in pool]
        pool_sims = [s for _, s in pool]

        # 3 rerank
        semantic = self.reranker.rerank(req["query_text"], pool_cands, pool_sims)

        # 4+5 fuse + explain
        ranked = []
        for cand, sem in zip(pool_cands, semantic):
            res = fuse(cand, req, sem, self.weights)
            ranked.append({
                "candidate_id": cand["id"],
                "name": cand.get("name", ""),
                "final_score": res["final_score"],
                "subscores": res["subscores"],
                "reason": explain(cand, req, res),
            })
        ranked.sort(key=lambda r: r["final_score"], reverse=True)
        for rank, r in enumerate(ranked[:top_n], 1):
            r["rank"] = rank
        return ranked[:top_n]

    def rank_all(self, jobs: list[dict]) -> dict:
        return {job["id"]: {
            "job_title": job.get("title", ""),
            "shortlist": self.rank_for_job(job),
        } for job in jobs}
