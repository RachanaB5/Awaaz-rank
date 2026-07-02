"""
run.py — single entry point for the Awaaz-Rank engine.

    python run.py                 # rank all jobs, write results/
    python run.py --job job_3     # rank a single job, print to console

Outputs:
    results/rankings.json         # full structured output, all jobs
    results/rankings.csv          # flat ranked rows (Redrob-style submission)
"""
from __future__ import annotations
import argparse
import csv
import json
import os
import yaml

from src.data import load_jobs, load_candidates
from src.pipeline import RankingEngine


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def write_outputs(results: dict, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "rankings.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    rows = []
    for job_id, payload in results.items():
        for r in payload["shortlist"]:
            rows.append({
                "job_id": job_id,
                "job_title": payload["job_title"],
                "rank": r["rank"],
                "candidate_id": r["candidate_id"],
                "candidate_name": r["name"],
                "final_score": r["final_score"],
                "semantic": r["subscores"]["semantic"],
                "skills": r["subscores"]["skills"],
                "seniority": r["subscores"]["seniority"],
                "behavioral": r["subscores"]["behavioral"],
                "reason": r["reason"],
            })
    csv_path = os.path.join(out_dir, "rankings.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return csv_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--job", default=None, help="rank a single job id and print")
    ap.add_argument("--evaluate", action="store_true",
                    help="report NDCG@10 + MRR vs oracle, with baseline comparison")
    args = ap.parse_args()

    cfg = load_config(args.config)
    jobs = load_jobs(cfg)
    candidates = load_candidates(cfg)
    print(f"[data] {len(jobs)} jobs, {len(candidates)} candidates")

    if args.evaluate:
        from src.evaluate import evaluate
        r = evaluate(jobs, candidates, cfg)
        print("\n=== Ranking quality (vs oracle relevance) ===")
        print(f"  baseline (semantic only) : NDCG@10 {r['baseline']['ndcg@10']:.3f}  MRR {r['baseline']['mrr']:.3f}")
        print(f"  full     (fused signals) : NDCG@10 {r['full']['ndcg@10']:.3f}  MRR {r['full']['mrr']:.3f}")
        print(f"  -> NDCG@10 lift from signal fusion: +{r['ndcg_lift_%']}%")
        return

    engine = RankingEngine(candidates, cfg)

    if args.job:
        job = next(j for j in jobs if j["id"] == args.job)
        shortlist = engine.rank_for_job(job)
        print(f"\n=== {job['title']} ({job['id']}) ===")
        for r in shortlist:
            print(f"  #{r['rank']:>2}  {r['final_score']:.3f}  "
                  f"{r['name']:<22} — {r['reason']}")
        return

    results = engine.rank_all(jobs)
    csv_path = write_outputs(results, cfg["output"]["results_dir"])
    print(f"\n[done] wrote results/rankings.json and {csv_path}")
    # preview the first job
    first = next(iter(results.values()))
    print(f"\nPreview — {first['job_title']}:")
    for r in first["shortlist"][:5]:
        print(f"  #{r['rank']} {r['final_score']:.3f} {r['name']} — {r['reason']}")


if __name__ == "__main__":
    main()
