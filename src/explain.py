"""
explain.py — Stage 4: a human-readable reason for every ranking.

A product company (Redrob) does not want a black-box score; recruiters need to
trust the shortlist. We turn the sub-scores into one plain-English line per
candidate. This is also literally a shippable Redrob feature.
"""
from __future__ import annotations


def _matched_skills(cand, req):
    cs = {s.lower() for s in cand.get("skills", [])}
    must = [s for s in req.get("must_have_skills", []) if s in cs]
    return must


def explain(cand: dict, req: dict, result: dict) -> str:
    sub = result["subscores"]
    bits = []

    matched = _matched_skills(cand, req)
    must = req.get("must_have_skills", [])
    if must:
        bits.append(f"covers {len(matched)}/{len(must)} must-have skills"
                    + (f" ({', '.join(matched)})" if matched else ""))

    if sub["seniority"] >= 0.99:
        bits.append(f"{cand.get('years_experience')}y experience fits the role band")
    elif sub["seniority"] < 0.6:
        bits.append(f"experience ({cand.get('years_experience')}y) is outside the target band")

    b = cand.get("behavioral", {}) or {}
    if b.get("days_since_active", 99) <= 7:
        bits.append("active this week")
    if b.get("assessment_score") is not None and b["assessment_score"] >= 0.75:
        bits.append(f"strong assessment ({b['assessment_score']:.2f})")
    if b.get("response_rate", 0) >= 0.6:
        bits.append("responsive to recruiters")

    if sub["semantic"] >= 0.7:
        bits.append("high semantic fit to the JD")

    reason = "; ".join(bits) if bits else "moderate overall fit"
    return reason[0].upper() + reason[1:]
