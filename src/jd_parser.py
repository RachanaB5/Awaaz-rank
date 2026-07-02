"""
jd_parser.py — turn a free-text job description into structured requirements.

Why this exists: matching raw JD text against raw profile text loses the
must-have / nice-to-have distinction and the seniority band. We parse first,
then match against structure. In production this is one cheap LLM call
(Groq Llama / Gemini free tier) with a JSON schema; here we ship a deterministic
heuristic parser so the engine runs offline with zero API keys.

Swap `parse_jd` for an LLM call when keys are available — the return contract
is identical.
"""
from __future__ import annotations
import re

_SENIORITY = {
    "junior": (0, 2), "entry": (0, 2), "associate": (0, 2),
    "mid": (2, 5), "intermediate": (2, 5),
    "senior": (5, 12), "lead": (6, 15), "staff": (7, 15), "principal": (8, 20),
}


def _extract_band(text: str, fallback=(0, 12)) -> tuple[int, int]:
    t = text.lower()
    for word, band in _SENIORITY.items():
        if word in t:
            return band
    m = re.search(r"(\d+)\+?\s*years", t)
    if m:
        lo = int(m.group(1))
        return (lo, lo + 5)
    return fallback


def parse_jd(job: dict) -> dict:
    """Return structured requirements. Uses explicit fields if present,
    otherwise infers from the description text."""
    must = [s.lower() for s in job.get("must_have_skills", [])]
    nice = [s.lower() for s in job.get("nice_to_have_skills", [])]

    desc = job.get("description", "")
    if not must:  # infer from text if the dataset has no explicit skill lists
        # pick capitalized / known tokens after "must-have"
        m = re.search(r"must[- ]?haves?:?\s*([^.]+)", desc, re.I)
        if m:
            must = [s.strip().lower() for s in re.split(r",|/|and", m.group(1)) if s.strip()]

    lo = job.get("min_years")
    hi = job.get("max_years")
    if lo is None or hi is None:
        lo, hi = _extract_band(job.get("title", "") + " " + desc)

    return {
        "id": job["id"],
        "title": job.get("title", ""),
        "description": desc,
        "must_have_skills": must,
        "nice_to_have_skills": nice,
        "min_years": lo,
        "max_years": hi,
        "target_years": (lo + hi) / 2.0,
        "domain": job.get("domain", ""),
        # the text the bi-encoder/cross-encoder will embed for this job
        "query_text": (f"{job.get('title','')}. {desc} "
                       f"Required: {', '.join(must)}."),
    }
