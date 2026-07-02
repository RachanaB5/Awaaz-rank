"""
data.py — loading + schema for jobs and candidates.

DESIGN NOTE
-----------
The real Redrob dataset is not in hand yet, so this module does two things:
  1. Defines the *canonical schema* the rest of the pipeline expects.
  2. Ships a synthetic generator so the engine runs end-to-end today.

To plug in the real data, either:
  - write JSON that matches the schema below, OR
  - edit `load_jobs` / `load_candidates` to map the real columns onto it.
Nothing downstream needs to change.

CANONICAL SCHEMA
----------------
Job:
  id, title, description, must_have_skills[], nice_to_have_skills[],
  min_years, max_years, domain, location

Candidate:
  id, name, headline, summary, skills[], years_experience, domain, location,
  behavioral: {                # the signals Redrob's brief repeats three times
     profile_completeness: 0..1,
     days_since_active: int,    # recency
     applications_last_30d: int,
     response_rate: 0..1,       # replies to recruiter outreach
     assessment_score: 0..1 | None
  }
"""
from __future__ import annotations
import json
import os
import random
from typing import Any

# --- skill / domain vocabulary used by the synthetic generator -------------
DOMAINS = {
    "backend": ["python", "django", "fastapi", "postgresql", "redis", "docker",
                "kubernetes", "aws", "system design", "rest apis"],
    "frontend": ["javascript", "react", "typescript", "css", "next.js",
                 "redux", "tailwind", "webpack", "accessibility", "figma"],
    "data": ["python", "sql", "pandas", "spark", "airflow", "dbt",
             "snowflake", "statistics", "etl", "data modeling"],
    "ml": ["python", "pytorch", "transformers", "nlp", "scikit-learn",
           "mlops", "feature engineering", "ranking", "llm", "vector search"],
    "mobile": ["kotlin", "swift", "flutter", "react native", "android",
               "ios", "ci/cd", "rest apis", "firebase", "ui"],
}
LOCATIONS = ["Indore", "Pune", "Bengaluru", "Hyderabad", "Remote", "Gurugram"]
FIRST = ["Aarav", "Vivaan", "Diya", "Ananya", "Ishaan", "Saanvi", "Kabir",
         "Riya", "Arjun", "Meera", "Ramesh", "Priya", "Rohan", "Neha"]
LAST = ["Sharma", "Verma", "Patel", "Reddy", "Iyer", "Khan", "Das", "Yadav",
        "Nair", "Gupta", "Mehta", "Singh"]


def _band(years: int) -> str:
    if years <= 2:
        return "junior"
    if years <= 5:
        return "mid"
    return "senior"


def generate_synthetic(n_candidates: int = 200, seed: int = 7) -> tuple[list, list]:
    """Create a believable jobs + candidates dataset, with behavioral signals."""
    rng = random.Random(seed)

    jobs = []
    for i, (domain, skills) in enumerate(DOMAINS.items()):
        must = rng.sample(skills, 3)
        nice = [s for s in skills if s not in must][:3]
        lo = rng.choice([0, 2, 3])
        jobs.append({
            "id": f"job_{i}",
            "title": f"{domain.capitalize()} Engineer",
            "description": (
                f"We are hiring a {domain} engineer to {('build and scale ' + domain + ' systems')}. "
                f"You will work with {', '.join(must)} and collaborate across teams. "
                f"Must-haves: {', '.join(must)}. Nice to have: {', '.join(nice)}. "
                f"Looking for {_band(lo+2)}-level candidates."
            ),
            "must_have_skills": must,
            "nice_to_have_skills": nice,
            "min_years": lo,
            "max_years": lo + 5,
            "domain": domain,
            "location": rng.choice(LOCATIONS),
        })

    candidates = []
    for c in range(n_candidates):
        domain = rng.choice(list(DOMAINS.keys()))
        pool = DOMAINS[domain]
        k = rng.randint(3, len(pool))
        skills = rng.sample(pool, k)
        # add a little cross-domain noise so matching isn't trivial
        if rng.random() < 0.3:
            other = rng.choice([d for d in DOMAINS if d != domain])
            skills += rng.sample(DOMAINS[other], 2)
        years = rng.randint(0, 9)
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        candidates.append({
            "id": f"cand_{c}",
            "name": name,
            "headline": f"{_band(years).capitalize()} {domain} engineer",
            "summary": (
                f"{name} is a {_band(years)} {domain} engineer with {years} years "
                f"of experience in {', '.join(skills[:4])}. Built production systems "
                f"using {', '.join(skills[:2])}."
            ),
            "skills": skills,
            "years_experience": years,
            "domain": domain,
            "location": rng.choice(LOCATIONS),
            "behavioral": {
                "profile_completeness": round(rng.uniform(0.4, 1.0), 2),
                "days_since_active": rng.choice([0, 1, 3, 7, 14, 30, 90, 180]),
                "applications_last_30d": rng.randint(0, 25),
                "response_rate": round(rng.uniform(0.0, 1.0), 2),
                "assessment_score": (round(rng.uniform(0.3, 1.0), 2)
                                     if rng.random() < 0.6 else None),
            },
        })
    return jobs, candidates


def _read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_jobs(cfg: dict) -> list[dict]:
    path = cfg["data"]["jobs_path"]
    if os.path.exists(path):
        return _read_json(path)
    if cfg["data"].get("use_synthetic"):
        return _ensure_synthetic(cfg)[0]
    raise FileNotFoundError(f"Jobs file not found: {path}")


def load_candidates(cfg: dict) -> list[dict]:
    path = cfg["data"]["candidates_path"]
    if os.path.exists(path):
        return _read_json(path)
    if cfg["data"].get("use_synthetic"):
        return _ensure_synthetic(cfg)[1]
    raise FileNotFoundError(f"Candidates file not found: {path}")


_SYNTH_CACHE: tuple | None = None


def _ensure_synthetic(cfg: dict) -> tuple[list, list]:
    """Generate once, persist to the configured paths, and cache for the run."""
    global _SYNTH_CACHE
    if _SYNTH_CACHE is not None:
        return _SYNTH_CACHE
    jobs, cands = generate_synthetic(cfg["data"].get("synthetic_n_candidates", 200))
    for path, obj in ((cfg["data"]["jobs_path"], jobs),
                      (cfg["data"]["candidates_path"], cands)):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
    _SYNTH_CACHE = (jobs, cands)
    return _SYNTH_CACHE


def candidate_text(cand: dict) -> str:
    """Flatten a candidate into the text the encoders see."""
    return (f"{cand.get('headline','')}. {cand.get('summary','')} "
            f"Skills: {', '.join(cand.get('skills', []))}. "
            f"Experience: {cand.get('years_experience','?')} years. "
            f"Domain: {cand.get('domain','')}.")
