"""
fuse.py — Stage 3: signal fusion (the differentiator).

Redrob's brief repeats "behavioral / activity signals" three times. That's the
tell: the winning engine does not rank on text relevance alone. We blend four
interpretable sub-scores into the final score:

  semantic   — cross-encoder relevance (Stage 2)
  skills     — must-have coverage (weighted 2x) + nice-to-have coverage
  seniority  — how close the candidate's experience is to the role's band
  behavioral — recency, engagement, profile completeness, assessment, intent

Two fusion modes:
  - fixed weights (default, from config) — transparent and needs no labels
  - LightGBM LambdaMART — if the dataset has ground-truth relevance labels,
    learning-to-rank over these features beats fixed weights. Toggle in config.

Every sub-score is kept on the candidate dict so `explain.py` can cite it.
"""
from __future__ import annotations
import math


def skill_score(cand: dict, req: dict) -> float:
    cand_skills = {s.lower() for s in cand.get("skills", [])}
    must = set(req.get("must_have_skills", []))
    nice = set(req.get("nice_to_have_skills", []))
    if not must and not nice:
        return 0.5
    must_cov = len(cand_skills & must) / len(must) if must else 0.0
    nice_cov = len(cand_skills & nice) / len(nice) if nice else 0.0
    # must-haves matter twice as much as nice-to-haves
    return round(min(1.0, 0.67 * must_cov + 0.33 * nice_cov), 4)


def seniority_score(cand: dict, req: dict) -> float:
    years = cand.get("years_experience", 0)
    lo, hi = req.get("min_years", 0), req.get("max_years", 99)
    if lo <= years <= hi:
        return 1.0
    # decay smoothly outside the band
    gap = (lo - years) if years < lo else (years - hi)
    return round(math.exp(-0.5 * gap), 4)


def behavioral_score(cand: dict) -> float:
    b = cand.get("behavioral", {}) or {}
    completeness = b.get("profile_completeness", 0.5)
    # recency: fresh activity -> ~1, stale -> ~0  (half-life ~30 days)
    recency = math.exp(-(b.get("days_since_active", 90)) / 30.0)
    # engagement: some applications good, spam-applying penalised
    apps = b.get("applications_last_30d", 0)
    engagement = min(apps, 10) / 10.0 * (0.6 if apps > 20 else 1.0)
    response = b.get("response_rate", 0.3)
    assessment = b.get("assessment_score")
    parts = [completeness, recency, engagement, response]
    weights = [0.30, 0.30, 0.15, 0.25]
    if assessment is not None:
        parts.append(assessment)
        weights.append(0.35)
    total = sum(p * w for p, w in zip(parts, weights)) / sum(weights)
    return round(min(1.0, total), 4)


def fuse(cand: dict, req: dict, semantic: float, weights: dict) -> dict:
    sub = {
        "semantic": round(float(semantic), 4),
        "skills": skill_score(cand, req),
        "seniority": seniority_score(cand, req),
        "behavioral": behavioral_score(cand),
    }
    final = sum(sub[k] * weights.get(k, 0.0) for k in sub)
    return {"final_score": round(final, 4), "subscores": sub}


# ── optional learning-to-rank head ─────────────────────────────────────────
def train_lambdamart(features, labels, groups):
    """Train a LightGBM LambdaMART ranker. Called only when the dataset has
    ground-truth relevance labels. Returns the fitted model (or None)."""
    try:
        import lightgbm as lgb
    except Exception:
        print("[fuse] lightgbm not installed — staying on fixed weights.")
        return None
    train = lgb.Dataset(features, label=labels, group=groups)
    params = {"objective": "lambdarank", "metric": "ndcg",
              "ndcg_eval_at": [5, 10], "learning_rate": 0.05,
              "num_leaves": 31, "min_data_in_leaf": 20, "verbosity": -1}
    return lgb.train(params, train, num_boost_round=200)
