"""
server.py — Recruiter dashboard backend for Awaaz-Rank candidate discovery engine.
"""
from __future__ import annotations
import os
import yaml
import json
from flask import Flask, request, jsonify, send_from_directory

from src.data import load_jobs, load_candidates
from src.pipeline import RankingEngine
from src.evaluate import evaluate
from src.jd_parser import parse_jd

app = Flask(__name__, static_folder="static")

CONFIG_PATH = "config.yaml"

# Global state
cfg = {}
jobs = []
candidates = []
engine = None
eval_results = {}

def init_app():
    global cfg, jobs, candidates, engine, eval_results
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    
    # Load and ensure synthetic cache if config says use_synthetic
    jobs = load_jobs(cfg)
    candidates = load_candidates(cfg)
    
    # Initialize ranking engine
    engine = RankingEngine(candidates, cfg)
    
    # Pre-calculate evaluation
    try:
        eval_results = evaluate(jobs, candidates, cfg)
    except Exception as e:
        print(f"[server] Evaluation failed to pre-compute: {e}")
        eval_results = {"error": str(e)}

init_app()

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/<path:path>")
def static_proxy(path):
    return send_from_directory("static", path)

@app.route("/api/data", methods=["GET"])
def get_data():
    global cfg, jobs, candidates, engine, eval_results
    # Calculate all default rankings
    rankings = engine.rank_all(jobs)
    return jsonify({
        "jobs": jobs,
        "candidates": candidates,
        "rankings": rankings,
        "weights": cfg["fusion"]["weights"],
        "evaluate": eval_results,
        "retrieval_mode": engine.retriever.mode,
        "rerank_mode": engine.reranker.mode
    })

@app.route("/api/rerank", methods=["POST"])
def post_rerank():
    global cfg, candidates, engine
    data = request.json or {}
    job_id = data.get("job_id")
    custom_desc = data.get("description")
    custom_weights = data.get("weights") # dict of weights
    
    # Find the job
    job = next((j for j in jobs if j["id"] == job_id), None)
    if not job:
        return jsonify({"error": f"Job {job_id} not found"}), 404
        
    # If custom description is provided, clone and modify the job object
    target_job = job
    if custom_desc is not None:
        target_job = dict(job)
        target_job["description"] = custom_desc
        # Must-haves and Nice-to-haves will be parsed dynamically by parse_jd in the engine
        
    # If custom weights are provided, use them, otherwise use config weights
    active_weights = custom_weights if custom_weights else cfg["fusion"]["weights"]
    
    # Setup temporary or modified engine if weights are different
    temp_engine = RankingEngine(candidates, cfg)
    temp_engine.weights = active_weights
    
    shortlist = temp_engine.rank_for_job(target_job)
    
    return jsonify({
        "shortlist": shortlist,
        "weights": active_weights,
        "parsed_jd": parse_jd(target_job)
    })

@app.route("/api/config/weights", methods=["POST"])
def post_weights():
    global cfg, CONFIG_PATH
    data = request.json or {}
    new_weights = data.get("weights")
    if not new_weights:
        return jsonify({"error": "No weights provided"}), 400
        
    # Keep total weights normalized to 1.0 ideally, but we let user set them
    cfg["fusion"]["weights"] = new_weights
    
    # Save to config.yaml
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(cfg, f, default_flow_style=False)
        
    # Reinitialize engine weights
    engine.weights = new_weights
    
    return jsonify({"success": True, "weights": cfg["fusion"]["weights"]})

@app.route("/api/jobs", methods=["POST"])
def add_job():
    global cfg, jobs, engine, eval_results
    data = request.json or {}
    
    title = data.get("title", "New Position")
    description = data.get("description", "")
    must_have = [s.strip() for s in data.get("must_have_skills", "").split(",") if s.strip()]
    nice_have = [s.strip() for s in data.get("nice_to_have_skills", "").split(",") if s.strip()]
    
    try:
        min_years = int(data.get("min_years", 0))
        max_years = int(data.get("max_years", 10))
    except ValueError:
        min_years, max_years = 0, 10
        
    new_job_id = f"job_{len(jobs)}"
    new_job = {
        "id": new_job_id,
        "title": title,
        "description": description,
        "must_have_skills": must_have,
        "nice_to_have_skills": nice_have,
        "min_years": min_years,
        "max_years": max_years,
        "domain": data.get("domain", "backend"),
        "location": data.get("location", "Remote")
    }
    
    jobs.append(new_job)
    
    # Persist to JSON
    jobs_path = cfg["data"]["jobs_path"]
    os.makedirs(os.path.dirname(jobs_path) or ".", exist_ok=True)
    with open(jobs_path, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)
        
    # Re-evaluate
    try:
        eval_results = evaluate(jobs, candidates, cfg)
    except Exception as e:
        print(f"[server] Evaluation failed to re-compute: {e}")
        
    return jsonify({"success": True, "job": new_job, "jobs": jobs})

@app.route("/api/candidates", methods=["POST"])
def add_candidate():
    global cfg, candidates, engine, eval_results
    data = request.json or {}
    
    name = data.get("name", "John Doe")
    headline = data.get("headline", "")
    summary = data.get("summary", "")
    skills = [s.strip() for s in data.get("skills", "").split(",") if s.strip()]
    
    try:
        years = int(data.get("years_experience", 0))
    except ValueError:
        years = 0
        
    try:
        profile_completeness = float(data.get("profile_completeness", 0.8))
        days_active = int(data.get("days_since_active", 0))
        apps_30d = int(data.get("applications_last_30d", 0))
        response_rate = float(data.get("response_rate", 0.8))
        assessment = data.get("assessment_score")
        assessment_score = float(assessment) if assessment else None
    except ValueError:
        profile_completeness = 0.8
        days_active = 0
        apps_30d = 0
        response_rate = 0.8
        assessment_score = None
        
    new_cand_id = f"cand_{len(candidates)}"
    new_cand = {
        "id": new_cand_id,
        "name": name,
        "headline": headline or f"{title_case(data.get('domain', 'backend'))} Engineer",
        "summary": summary or f"{name} is a software engineer with experience in {', '.join(skills[:3])}.",
        "skills": skills,
        "years_experience": years,
        "domain": data.get("domain", "backend"),
        "location": data.get("location", "Remote"),
        "behavioral": {
            "profile_completeness": profile_completeness,
            "days_since_active": days_active,
            "applications_last_30d": apps_30d,
            "response_rate": response_rate,
            "assessment_score": assessment_score
        }
    }
    
    candidates.append(new_cand)
    
    # Persist to JSON
    cands_path = cfg["data"]["candidates_path"]
    os.makedirs(os.path.dirname(cands_path) or ".", exist_ok=True)
    with open(cands_path, "w", encoding="utf-8") as f:
        json.dump(candidates, f, ensure_ascii=False, indent=2)
        
    # Reinitialize engine to update Retriever embeddings
    engine = RankingEngine(candidates, cfg)
    
    # Re-evaluate
    try:
        eval_results = evaluate(jobs, candidates, cfg)
    except Exception as e:
        print(f"[server] Evaluation failed to re-compute: {e}")
        
    return jsonify({"success": True, "candidate": new_cand, "candidates": candidates})

def title_case(s):
    return s.capitalize() if s else ""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
