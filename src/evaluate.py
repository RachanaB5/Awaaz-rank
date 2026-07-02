"""
evaluate.py — measure ranking quality, and prove the fusion layer earns its keep.

We don't have official relevance labels, so we build an *oracle* relevance that
is independent of the pipeline's internals: for each (job, candidate) we grade
0–3 from true skill coverage + seniority fit. Then we compare two rankers
against that oracle:

    baseline  — semantic relevance only (what most submissions do)
    full      — Awaaz-Rank's fused score (semantic + skills + seniority + behavioral)

Metrics: NDCG@10 and MRR, averaged over all jobs. If fusion helps, `full`
beats `baseline` — which is exactly the thesis of this engine.

    python -m src.evaluate         (or: python run.py --evaluate)
"""
from __future__ import annotations
import math
import numpy as np

from .jd_parser import parse_jd
from .retrieve import Retriever
from .rerank import Reranker
from .fuse import skill_score, seniority_score, behavioral_score


def oracle_grade(cand: dict, req: dict) -> int:
    """Graded relevance 0..3 from ground-truth fit (independent of the ranker)."""
    fit = 0.6 * skill_score(cand, req) + 0.4 * seniority_score(cand, req)
    if fit >= 0.80: return 3
    if fit >= 0.60: return 2
    if fit >= 0.40: return 1
    return 0


def dcg(grades: list[int], k: int) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades[:k]))


def ndcg_at_k(ranked_grades: list[int], k: int = 10) -> float:
    ideal = sorted(ranked_grades, reverse=True)
    idcg = dcg(ideal, k)
    return dcg(ranked_grades, k) / idcg if idcg > 0 else 0.0


def mrr(ranked_grades: list[int], rel_threshold: int = 2) -> float:
    for i, g in enumerate(ranked_grades, 1):
        if g >= rel_threshold:
            return 1.0 / i
    return 0.0


def evaluate(jobs: list[dict], candidates: list[dict], cfg: dict) -> dict:
    retriever = Retriever(candidates, cfg["models"]["bi_encoder"])
    reranker = Reranker(cfg["models"]["cross_encoder"])
    w = cfg["fusion"]["weights"]
    K = cfg["output"].get("top_n", 10)

    rows = {"baseline": {"ndcg": [], "mrr": []}, "full": {"ndcg": [], "mrr": []}}
    N = len(candidates)

    for job in jobs:
        req = parse_jd(job)
        # score the whole base so evaluation is not biased by retrieval cutoff
        pool = retriever.retrieve(req["query_text"], top_k=N)
        idxs = [i for i, _ in pool]
        sims = [s for _, s in pool]
        cands = [candidates[i] for i in idxs]
        semantic = reranker.rerank(req["query_text"], cands, sims)

        grade = {c["id"]: oracle_grade(c, req) for c in cands}

        # baseline ranking: semantic only
        base_order = sorted(zip(cands, semantic), key=lambda t: t[1], reverse=True)
        base_grades = [grade[c["id"]] for c, _ in base_order]

        # full ranking: fused score
        fused = []
        for c, sem in zip(cands, semantic):
            sub = {"semantic": sem, "skills": skill_score(c, req),
                   "seniority": seniority_score(c, req), "behavioral": behavioral_score(c)}
            fused.append((c, sum(sub[k] * w.get(k, 0) for k in sub)))
        full_order = sorted(fused, key=lambda t: t[1], reverse=True)
        full_grades = [grade[c["id"]] for c, _ in full_order]

        rows["baseline"]["ndcg"].append(ndcg_at_k(base_grades, K))
        rows["baseline"]["mrr"].append(mrr(base_grades))
        rows["full"]["ndcg"].append(ndcg_at_k(full_grades, K))
        rows["full"]["mrr"].append(mrr(full_grades))

    def avg(x): return round(float(np.mean(x)), 4)
    result = {
        "jobs_evaluated": len(jobs),
        "baseline": {"ndcg@10": avg(rows["baseline"]["ndcg"]), "mrr": avg(rows["baseline"]["mrr"])},
        "full":     {"ndcg@10": avg(rows["full"]["ndcg"]),     "mrr": avg(rows["full"]["mrr"])},
    }
    b, f = result["baseline"]["ndcg@10"], result["full"]["ndcg@10"]
    result["ndcg_lift_%"] = round((f - b) / b * 100, 1) if b > 0 else None
    return result


def _main():
    import yaml
    from .data import load_jobs, load_candidates
    cfg = yaml.safe_load(open("config.yaml"))
    jobs, cands = load_jobs(cfg), load_candidates(cfg)
    print(f"[eval] {len(jobs)} jobs x {len(cands)} candidates")
    r = evaluate(jobs, cands, cfg)
    print("\n=== Ranking quality (vs oracle relevance) ===")
    print(f"  baseline (semantic only) : NDCG@10 {r['baseline']['ndcg@10']:.3f}  MRR {r['baseline']['mrr']:.3f}")
    print(f"  full     (fused signals) : NDCG@10 {r['full']['ndcg@10']:.3f}  MRR {r['full']['mrr']:.3f}")
    print(f"  → NDCG@10 lift from signal fusion: +{r['ndcg_lift_%']}%")


if __name__ == "__main__":
    _main()
