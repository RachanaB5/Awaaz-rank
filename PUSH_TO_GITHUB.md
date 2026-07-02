# Publish this repo (public) for the INDIA.RUNS submission

The submission form needs a **public** GitHub URL like `https://github.com/<you>/awaaz-rank`.

## Option A — GitHub website (no terminal)
1. Go to https://github.com/new
2. Repository name: `awaaz-rank`  ·  Visibility: **Public**  ·  don't add a README (this repo has one)
3. Create repository, then on the next page click **"uploading an existing file"**
4. Drag in everything from this unzipped folder (keep the `src/` folder structure)
5. Commit. Your public URL is `https://github.com/<your-username>/awaaz-rank`

## Option B — terminal (git)
```bash
cd awaaz-rank
git init && git add . && git commit -m "Awaaz-Rank: candidate discovery engine"
git branch -M main
git remote add origin https://github.com/<your-username>/awaaz-rank.git
git push -u origin main
```

## Before you submit — confirm it runs
```bash
pip install -r requirements.txt
python run.py             # writes results/rankings.json + results/rankings.csv
python run.py --evaluate  # prints NDCG@10 + MRR with baseline comparison
```

Paste the repo URL into the form (must start with `https://`) and make sure the repo
visibility is **Public** (Settings → General → Danger Zone → Change visibility if needed).
