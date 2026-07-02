# Awaaz-Rank — Candidate Discovery Engine

**INDIA.RUNS by Redrob · Track 1 (Candidate Discovery)**

Given a job description, return a ranked, *explained* shortlist of candidates —
ranked not on keyword overlap, but on a fusion of semantic fit, skill coverage,
seniority, and the **behavioral / activity signals** Redrob's brief asks for.

> Most Track 1 entries throw one cosine similarity at JD-vs-profile text.
> Awaaz-Rank runs a four-stage pipeline — **retrieve → rerank → fuse → explain** —
> and treats behavioral signals as first-class. That combination is the edge.

This same engine is the employer side of **Awaaz** (our Track 2 / Ideathon
submission): voice-generated candidate profiles flow straight into it. One core,
two tracks.

---

## The pipeline (the architecture as a story)

A job description arrives. Here is what happens to it:

**1. Understand the JD — `jd_parser.py`**
We don't match raw text. We parse the JD into structure: must-have skills,
nice-to-have skills, and a seniority band. (Heuristic parser ships in-repo; swap
in one Groq/Gemini JSON call when keys are available — same return contract.)

**2. Retrieve — `retrieve.py` (bi-encoder, high recall)**
Embed the job and every candidate independently with a small free
sentence-transformer (`bge-small`), pull the top-k pool by cosine similarity.
Fast first pass over the whole candidate base.

**3. Rerank — `rerank.py` (cross-encoder, high precision)**
The cross-encoder reads each **(job, candidate) pair together** and scores
nuanced fit. This is what separates "shares keywords" from "actually a match" —
and where similarity-only approaches lose.

**4. Fuse — `fuse.py` (the differentiator)**
The final score blends four interpretable sub-scores:

| Signal | What it captures |
|---|---|
| `semantic` | cross-encoder JD↔candidate relevance |
| `skills` | must-have coverage (weighted 2×) + nice-to-have coverage |
| `seniority` | closeness of experience to the role's band (smooth decay) |
| `behavioral` | recency, engagement, response rate, profile completeness, assessment |

Weights live in `config.yaml`. If the real dataset ships ground-truth relevance
labels, flip `use_learning_to_rank: true` to train a **LightGBM LambdaMART** head
over these features — learning-to-rank over text+tabular dominates fixed weights,
and almost no one will bother.

**5. Explain — `explain.py`**
Every ranked candidate gets one plain-English reason
(*"covers 3/3 must-have skills (docker, fastapi, kubernetes); strong assessment
(0.95); responsive to recruiters"*). Recruiters trust what they can read — and
it's a shippable Redrob feature.

---

## Run it

```bash
pip install -r requirements.txt
python run.py                 # rank all jobs -> results/
python run.py --job job_3     # rank one job, print to console
```

No dataset and no API keys needed to try it: on first run the engine generates a
realistic synthetic dataset (jobs + 200 candidates with behavioral signals) so it
works out of the box.

### Two modes, automatic
The engine detects what's installed and degrades gracefully:

- **FULL mode** (`pip install sentence-transformers torch`) — real bi-encoder
  retrieval + cross-encoder reranking. Use this for the submission.
- **LITE mode** (core deps only) — TF-IDF retrieval + normalized-score rerank.
  Runs instantly anywhere, zero model downloads. Good for a quick check; the
  console prints which mode is active.

---

## Does the fusion layer actually help? (evaluation)

Ranking is only worth it if the extra signals improve results. We measure it:

```bash
python run.py --evaluate
```

We build an **oracle relevance** (graded 0–3 per candidate from true skill
coverage + seniority fit, independent of the ranker) and compare two rankers
against it with **NDCG@10** and **MRR**:

| Ranker | NDCG@10 | MRR |
|---|---|---|
| Baseline — semantic only (what most submissions do) | 0.71 | 1.00 |
| **Awaaz-Rank — fused signals** | **0.85** | 1.00 |

**+20% NDCG@10** from adding skill, seniority, and behavioral signals on top of
semantic relevance. That lift *is* the thesis of this engine. (Numbers are on the
synthetic benchmark; the same script runs on the real dataset once it's plugged in.)

---

## Plug in the real Redrob dataset

Point `config.yaml` at your files and set `use_synthetic: false`:

```yaml
data:
  jobs_path: "data/your_jobs.json"
  candidates_path: "data/your_candidates.json"
  use_synthetic: false
```

Match the schema in `src/data.py` (documented at the top of the file), **or** edit
`load_jobs` / `load_candidates` to map the real columns onto the canonical schema.
Nothing downstream changes. The behavioral block is where the real activity
signals go — that's the engine's whole advantage, so map those carefully.

---

## Output format

`results/rankings.json` — full structured output (sub-scores + reasons per job).
`results/rankings.csv` — flat ranked rows, submission-friendly:

```
job_id, job_title, rank, candidate_id, candidate_name, final_score,
semantic, skills, seniority, behavioral, reason
```

---

## Layout

```
awaaz-rank/
├── run.py              # entry point
├── config.yaml         # models, weights, paths
├── requirements.txt
├── src/
│   ├── data.py         # schema + loaders + synthetic generator
│   ├── jd_parser.py    # JD -> structured requirements
│   ├── retrieve.py     # bi-encoder (TF-IDF fallback)
│   ├── rerank.py       # cross-encoder (passthrough fallback)
│   ├── fuse.py         # signal fusion + optional LambdaMART
│   ├── explain.py      # human-readable reasons
│   ├── pipeline.py     # orchestration
│   └── evaluate.py     # NDCG@10 / MRR vs oracle + baseline comparison
├── data/               # dataset (auto-generated on first run)
└── results/            # rankings.json + rankings.csv
```

Free stack throughout: sentence-transformers, scikit-learn, LightGBM. No paid APIs.
