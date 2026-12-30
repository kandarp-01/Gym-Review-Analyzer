# Gym Review Sentiment Analyzer

Turns an Outscraper export of a gym's Google reviews into dimension-wise sentiment, summaries
and an overall report, shown in a React dashboard.

## Setup

Requires Python 3.11+, Node 20.19+ (or 22.12+), and [Ollama](https://ollama.com/download) running locally.

```bash
# 1. Install and start Ollama, then fetch the model
ollama pull qwen3:8b
ollama serve                         # keep this running (Ollama may already run as a service)

# 2. Backend
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # defaults to local Ollama at localhost:11434

# 3. Build the dashboard (FastAPI serves it)
cd ../frontend
npm ci
npm run build

# 4. Start
cd ../backend
uvicorn app.main:app
```

Put your export at `backend/data/raw/reviews.csv` (for Excel, set `INPUT_FILENAME=reviews.xlsx` in `.env`).

## Use

In a second terminal:

```bash
# Look at the raw data quality (free, no LLM)
curl localhost:8000/api/preprocessing/inspect

# Clean it (free, no LLM)
curl -X POST localhost:8000/api/preprocessing/run
curl localhost:8000/api/preprocessing/status     # wait for "completed"
curl localhost:8000/api/preprocessing/report

# Verify local Ollama connectivity and model availability
curl http://localhost:11434/api/tags

# Classify, score sentiment, summarize (calls local Ollama)
curl -X POST localhost:8000/api/analysis/run
curl localhost:8000/api/analysis/status          # shows stage and progress
```

Then open **http://localhost:8000** for the dashboard. API docs are at `/docs`.

If a run stops (rate limit, network), run it again: finished LLM work is cached and not repeated.

For frontend development, `npm run dev` in `frontend/` serves on :5173 and proxies `/api` to :8000.
Tests: `python -m pytest` in `backend/`. They use temp directories and a fake LLM; no key needed.

## Architecture

```
data/raw/reviews.csv
        |
  preprocessing/     Phase 1  load, inspect, normalize, clean, validate, deduplicate
        v
data/processed/cleaned_reviews.json
        |
  classification/    Phase 2  multi-label dimensions + verbatim evidence
  sentiment/         Phase 3  positive / negative / neutral / mixed per (review, dimension)
  summarization/     Phase 4  hierarchical per-dimension summaries with review citations
                     Phase 5  overall report with cited recommendations
        v
data/processed/analysis.json     written atomically when a run finishes
        |
  analytics/         Phase 6  read models: overview, dimensions, review search
        v
  api/routes/  -->  frontend/    React + Tailwind + Recharts, read-only
```

`services/` orchestrates the runs, `llm/` is the only code that talks to Ollama (plus batching and
the cache), and prompts live in `prompts.py` next to the phase that uses them.

## API

| Endpoint | Result |
|---|---|
| `GET /api/preprocessing/inspect` | Quality report for the raw file |
| `POST /api/preprocessing/run` / `GET .../status` | Start preprocessing / its status |
| `GET /api/preprocessing/report` / `GET .../reviews` | Last report / paginated cleaned reviews |
| `POST /api/analysis/run` / `GET .../status` | Start Phases 2-5 / stage and progress |
| `GET /api/analytics/overview` | Dashboard numbers |
| `GET /api/analytics/dimensions` | Summaries, distributions, examples per dimension |
| `GET /api/analytics/report` | Overall report |
| `GET /api/analytics/reviews` | Search and filter: `search`, `rating`, `sentiment`, `dimension`, `review_id`, `page` |
| `POST /api/chat/message` | Analysis-first answer with source metadata and validated review evidence |
| `GET /api/chat/suggestions` | Suggested questions based on available dimensions |
| `DELETE /api/chat/session/{session_id}` | Clear one in-memory conversation session |

Chat requests accept `message` and an optional `session_id`. Session context is kept in process
memory for follow-up resolution and expires after one hour. The chatbot reuses existing analysis,
calculates supported statistics in Python, then searches original reviews when needed. Review-based
answers include expandable evidence cards linked to the review explorer. Local answer generation
uses the configured Ollama model (`qwen3:8b` by default).

## Engineering decisions

**Data**
- Stars come from `review_rating`; the `rating` column is the gym's overall average.
- `review_id` is the primary dedupe key. `reviews_id` is shared across a gym's reviews and is never
  a key by itself. Rows without an ID are matched on link, then author + text + time + rating.
- Rating-only reviews are kept for averages and skipped by the LLM.
- `valid + duplicates + rejected = input` is checked on every run. Excluded rows are saved with a
  reason in `data/reports/excluded_records.json`.
- Original text is never modified, and every source column is retained.

**LLM**
- Structured output via Ollama JSON Schema format, re-validated with Pydantic.
- Evidence must appear in the review text or the label is dropped.
- Summary points and recommendations must cite reviews the model was given; uncited points are dropped.
- Counts and percentages are computed in Python. The model never produces a number on the dashboard.
- A batch that fails is split and retried. Reviews that still fail are listed under `failures` in
  `analysis.json` and flagged on the dashboard.
- Positive/negative percentages are shares of *dimension mentions*, since one review can be positive
  about trainers and negative about pricing.

## Before deploying beyond your machine

- There is no authentication, and `POST /api/analysis/run` uses local Ollama. Uvicorn binds to
  localhost by default; put auth in front before exposing it.
- Run a single Uvicorn worker: run status is held in process memory.
