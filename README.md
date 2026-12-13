# Talent Market Scout Agent

A human-in-the-loop AI agent, built with **LangGraph + LangChain**, that turns a hiring request
("Data Analyst, Bangalore") into an evidence-backed talent market brief: how many relevant jobs are open,
what they pay, which skills employers ask for, and how hard the role is to hire. It asks you when the
request is ambiguous, lets you approve or edit the search plan before spending API budget, and traces every
number in the brief back to real job postings.

**Live demo:** [talent-scout-sigma-flax.vercel.app](https://talent-scout-sigma-flax.vercel.app) · **API:** [talent-scout-backend-nxv0.onrender.com](https://talent-scout-backend-nxv0.onrender.com/health) ·
**Write-up:** [WRITEUP.md](WRITEUP.md) · **Sample briefs:** [samples/](samples/)

![Brief dashboard](docs/dashboard.png)

## What it does

1. **Intake** a role and location, plus optional seniority, work mode and currency. Remembered preferences
   (e.g. "report in INR") are applied.
2. **Clarify (pause 1).** If the request is ambiguous ("Engineer" could be software, civil or mechanical;
   "Karnataka" is a whole state), the graph pauses and asks 1-3 questions, then resumes with your answers. It asks
   at most 2 rounds; after that it proceeds with stated assumptions.
3. **Plan + approve (pause 2).** It drafts a search plan (title variants, location, date range), which you
   approve or edit before any jobs-API call is made.
4. **Fetch.** The LLM calls a `search_jobs` tool (Jooble, falling back to Adzuna) for each variant and page. Postings are deduped
   and filtered for relevance. If there are too few, it broadens the search (max 2 retries), then continues
   and says so.
5. **Analyse.** Batches of postings are analysed **in parallel** (LangGraph `Send` API) for skills. Counts,
   recency, top employers, salary median/IQR and pay disclosure are computed **in Python, not by the LLM**.
6. **Brief.** Structured output (Pydantic): summary, insights each with a confidence tag and posting count,
   recommendations (title, salary band, top skills), a hiring outlook (Favourable / Competitive /
   Hard to fill), and run notes. Exported as JSON and Markdown.

## Architecture

```mermaid
flowchart LR
  START([start]) --> intake --> check_clarity
  check_clarity -- unclear --> clarify[/"clarify ⏸ interrupt"/]
  clarify -- "Command(resume=answers)" --> check_clarity
  check_clarity -- clear --> plan_search --> approve_plan[/"approve_plan ⏸ interrupt"/]
  approve_plan -- "Command(resume=plan)" --> fetch_postings
  clarify & approve_plan -. "cancel / reject plan" .-> STOP([end, nothing fetched])
  fetch_postings -- "too few & retries < 2" --> broaden_search --> fetch_postings
  fetch_postings -- "Send × N batches" --> analyse_batch
  analyse_batch --> merge_analysis --> write_brief --> END([end])

  subgraph tools [jobs data layer]
    search_jobs["@tool search_jobs"] --> gateway["gateway: cache · budget · retries · fallback"] --> providers["Jooble → Adzuna → fixtures"]
  end
  fetch_postings -.-> search_jobs
```

| Layer | Where | Notes |
|---|---|---|
| Graph, state, routing | `backend/app/graph.py`, `state.py`, `nodes/` | Typed `ScoutState`, two conditional edges, two `interrupt()` pauses, `Send` fan-out |
| Numbers | `backend/app/stats.py`, `salary.py`, `skills.py`, `confidence.py` | Pure Python: dedupe, salary parsing and normalisation, quartiles, confidence thresholds |
| LLM | `backend/app/llm.py`, `prompts.py`, `models.py` | Gemini Flash-Lite → Groq `gpt-oss-120b` → deterministic heuristics; Pydantic structured output |
| Jobs data | `backend/app/tools/` | Provider plug-ins (Jooble, Adzuna, fixtures, template), disk cache, daily budget, retries, fallback chain |
| API | `backend/app/api.py` | FastAPI: start, SSE progress stream, resume, status |
| UI | `frontend/` | React + TypeScript + Tailwind + Recharts: live graph view, both pauses, dashboard |

### How a request flows (one run, end to end)

```mermaid
sequenceDiagram
  autonumber
  actor U as User (browser)
  participant UI as React UI
  participant API as FastAPI (api.py)
  participant G as LangGraph (graph.py)
  participant CP as Checkpointer + Store
  participant LLM as Gemini → Groq → heuristics
  participant T as @tool search_jobs → gateway
  participant J as Jooble → Adzuna → fixtures

  U->>UI: "Analyst, Karnataka"
  UI->>API: POST /runs (+ per-browser user_id)
  API-->>UI: thread_id
  UI->>API: GET /runs/{id}/stream (SSE)
  API->>G: graph.stream(state) in a worker thread
  G->>CP: load preferences (Store), save state after every node
  G->>LLM: check_clarity (structured ClarityCheck)
  G-->>API: interrupt(questions) = pause 1
  API-->>UI: SSE "pause" (stream ends)
  U->>UI: answers "Data Analyst", "Bangalore"
  UI->>API: POST /runs/{id}/resume {answers}
  API->>G: Command(resume=answers) on the same thread_id
  G->>LLM: plan_search (structured SearchPlan)
  G-->>UI: interrupt(plan) = pause 2: approve / edit / reject
  UI->>API: resume {approved: true}
  G->>LLM: fetch_postings: model bound to search_jobs picks the calls
  LLM->>T: tool calls (title, location, page), validated against the plan
  T->>J: cache hit? else budget check, then Jooble, on 429 or no key → Adzuna, last resort fixtures
  J-->>T: postings (normalised Posting models)
  G->>G: dedupe, relevance, enough? (else broaden, max 2)
  G->>LLM: analyse_batch × N in parallel (Send): skills per posting, grounded in the text
  G->>G: merge_analysis: every number computed in Python (stats.py)
  G->>LLM: write_brief: prose only, numbers guarded against the computed facts
  G-->>API: brief (JSON + Markdown)
  API-->>UI: SSE "done" → GET /runs/{id} → dashboard
```

Every state field, node and edge is explained in [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md).

## Setup

**Requirements:** Python 3.11+ (3.12 tested), Node 20+ (24 tested). Optional: [uv](https://github.com/astral-sh/uv).

```bash
# Backend
cd backend
uv venv --python 3.12 .venv && uv pip install -r requirements.txt   # or: python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # add your keys (see below)
.venv/bin/python -m pytest      # 161 tests, network blocked, ~2 s

# Frontend
cd ../frontend
npm install
cp .env.example .env.local      # VITE_API_URL, default http://localhost:8000
```

## How to run

```bash
# 1. API (terminal 1)
cd backend && .venv/bin/uvicorn app.api:app --reload --port 8000

# 2. UI (terminal 2) -> http://localhost:5173
cd frontend && npm run dev

# Or the CLI, which handles both pauses in the terminal
cd backend
.venv/bin/python -m app.cli "Data Analyst, Bangalore"
.venv/bin/python -m app.cli "Engineer, Karnataka"
.venv/bin/python -m app.cli "Data Analyst, Bangalore" --sources jooble,fixture --allow-live   # live Jooble data
.venv/bin/python -m app.cli --budget                                                         # live calls used today
```

With no keys at all it still runs end to end: offline fixtures replace the jobs API, deterministic heuristics
replace the LLM, and the brief's run notes say so.

## Environment variables (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` / `GEMINI_MODEL` | – / `gemini-3.5-flash-lite` | Primary LLM |
| `GROQ_API_KEY` / `GROQ_MODEL` | – / `openai/gpt-oss-120b` | Fallback LLM (optional) |
| `JOOBLE_KEY_US`, `JOOBLE_KEY_IN`, `JOOBLE_KEY_<CC>` | – | One Jooble key **per country** (100 calls/day each) |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | – | Adzuna, the real-data fallback after Jooble ([developer.adzuna.com](https://developer.adzuna.com), free evaluation key) |
| `JOBS_SOURCES` | `fixture` | Ordered provider chain, e.g. `jooble,adzuna,fixture` |
| `ALLOW_LIVE_API` | `0` | Live jobs-API calls are blocked unless `1` |
| `DAILY_API_CAP` / `RUN_LIVE_CALL_CAP` | `60` / `8` | Hard caps on live calls per UTC day / per run |
| `CHECKPOINTER` / `STORE` | `memory` / `sqlite` | `sqlite` = paused runs and preferences survive restarts |
| `FRONTEND_ORIGIN` / `FRONTEND_ORIGIN_REGEX` | `http://localhost:5173` / – | CORS |

Frontend: `VITE_API_URL` (`frontend/.env.example`). The full list is in [backend/README.md](backend/README.md).

## Deployment

Free tiers only: the backend runs on the Render free plan (`render.yaml`, no disk) with **live Jooble data**, and the
frontend on Vercel (`frontend/vercel.json`). Fixtures are only a last-resort fallback, and a brief built from them
is labelled **"Demo data, live API unavailable"**; synthetic and real postings are never mixed. The UI shows
"Waking server…" during cold starts and "Session expired, start again" if a restart lost a paused run. The two
`samples/` briefs are served as pre-generated example results.
Step-by-step instructions: [DEPLOY.md](DEPLOY.md). **Deployed:** frontend [talent-scout-sigma-flax.vercel.app](https://talent-scout-sigma-flax.vercel.app), API [talent-scout-backend-nxv0.onrender.com](https://talent-scout-backend-nxv0.onrender.com/health).
The free API instance sleeps when idle, so the first request can take 30-60 seconds.

## Known limitations

- **Snippets, not full job descriptions.** Jooble returns short excerpts, so skill shares are lower bounds and
  skill insights are capped at Medium confidence.
- **Demand-side outlook.** The agent sees openings, not candidate supply. "Hard to fill" for a tiny niche is a
  proxy, not a measured talent shortage. Market size is estimated from the job board's own total, which counts
  loose keyword matches, so it is approximate.
- **"Posted or refreshed".** Jooble's date is when an ad was last updated, so recency can overstate freshness.
- **Seniority from titles only.** Interns/trainees are left out of pay and conflicting seniority levels are dropped,
  but only when the title says so.
- **Sparse pay data.** Only 8% of live Bangalore postings disclosed pay. When a pay period is missing it is
  inferred from the amount (flagged), and other currencies are converted at a static FX table.
- **Title-based relevance.** A posting counts if its title contains every word of a plan variant. This is
  transparent, but it misses creative titles.
- **Jooble limits.** 100 calls/day per country key, shared by local development and the deployed app. When Jooble is
  unavailable (no key, daily 429), the fixture fallback is used and the brief is labelled demo data.
- **Free hosting.** The Render free instance sleeps when idle (30-60 s cold start) and forgets in-memory runs on
  restart, so a run paused at that moment must be started again.
- **Single-process API.** SSE history and running graph legs live in one process; scaling out needs a
  Postgres checkpointer and a shared event store.
- **Free LLM tiers rate-limit.** Retries, model fallback and heuristics keep runs alive, and every fallback is
  listed in the run notes.

## Repository layout

```
backend/    FastAPI + LangGraph agent, tests, fixtures (README.md, ARCHITECTURE.md)
frontend/   React dashboard (README.md)
samples/    Two real sample runs: brief.json, brief.md, questions.json
WRITEUP.md  One-page write-up · DEPLOY.md deployment · CHECKLIST.md requirements → files
```
