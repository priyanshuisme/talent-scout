# Talent Market Scout Agent — backend

A human-in-the-loop **LangGraph** agent that turns a hiring request ("Data Analyst, Bangalore") into an
evidence-backed market brief: how many relevant jobs are open, what they pay (median and middle 50%,
in one currency per year), which skills employers ask for, and how hard the role is to hire.
Every number is computed in plain Python from real postings. The LLM only judges ambiguity, plans
the search, extracts skills and writes the prose.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the graph, every state field, and the design decisions.

## Quick start

```bash
cd backend
uv venv --python 3.12 .venv            # or: python3.12 -m venv .venv
uv pip install -r requirements.txt     # or: .venv/bin/pip install -r requirements.txt
cp .env.example .env                   # then add GOOGLE_API_KEY (optional: GROQ_API_KEY, JOOBLE_KEY_*, ADZUNA_*)

.venv/bin/python -m pytest             # 100+ tests, network blocked, ~1 s
.venv/bin/python -m app.cli "Data Analyst, Bangalore"     # offline fixtures, pauses for plan approval
.venv/bin/python -m app.cli "Engineer, Karnataka"         # asks clarifying questions first
.venv/bin/uvicorn app.api:app --reload --port 8000         # API for the frontend
```

With no API keys at all, the agent still runs end to end: fixtures replace the jobs API, and
deterministic heuristics replace the LLM. The brief's run notes always say which path was used.

## CLI

```bash
python -m app.cli "Engineer, Karnataka"                     # interactive: answer questions, approve/edit plan
python -m app.cli --role "Data Analyst" --location Bangalore --currency USD --auto-approve
python -m app.cli "Engineer, Karnataka" --answer role_discipline=Software --answer location_scope=Bangalore --auto-approve
python -m app.cli "Data Analyst, Bangalore" --auto-approve --out ../samples/clear_run   # saves brief.json/.md + questions.json
python -m app.cli "Engineer, Karnataka" --answer "1=Software Engineer" --answer "2=Bangalore" --plan-titles "Software Engineer,Software Developer" --plan-location "Bangalore"
python -m app.cli --budget                                   # today's live Jooble usage
```

`--answer` takes a question id or its position (`1=...`). `--plan-titles`/`--plan-location` edit the
plan non-interactively, which is useful to replay a run exactly from the cache.

Every run ends with a budget report (`live calls used today / cap`).

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/runs` | Start a run. Body: `{"raw_request": "Engineer, Karnataka"}` or `{"role", "location", "seniority", "work_mode", "currency", "user_id"}`. Returns `thread_id`. |
| GET | `/runs/{id}/stream?after=<seq>` | SSE: `status`, `node` (progress), `pause`, `done`, `error`. Replays events after `seq`; **ends at each pause**, so reconnect after resuming. |
| POST | `/runs/{id}/resume` | Clarify pause: `{"answers": {"<question_id>": "..."}}`. Plan pause: `{"approved": true}` or `{"plan": {"title_variants": [...], ...}}`. |
| GET | `/runs/{id}` | Status, pause payload, plan, Q&A, counts, final brief (JSON + Markdown). |
| GET | `/budget`, `/graph`, `/health` | Live-API usage, Mermaid diagram of the graph, config check. |

CORS allows `http://localhost:5173`, plus `FRONTEND_ORIGIN` (comma-separated) and `FRONTEND_ORIGIN_REGEX` (e.g. Vercel previews).
Deployment (Render + Vercel): see [../DEPLOY.md](../DEPLOY.md).

## Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `GOOGLE_API_KEY`, `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | –, `gemini-3.5-flash-lite`, empty | Primary LLM, then an optional second Gemini model |
| `GROQ_API_KEY`, `GROQ_MODEL` | –, `openai/gpt-oss-120b` | Fallback LLM (used only if a key is set) |
| `LLM_MODE` | `auto` | `heuristic` = never call an LLM (offline demo/tests) |
| `JOBS_SOURCES` | `fixture` | Ordered provider fallback chain, e.g. `jooble,adzuna,fixture` |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | – | Adzuna fallback provider (one app id + key for every Adzuna country) |
| `ALLOW_LIVE_API` | `0` | Live jobs-API calls are blocked unless `1` |
| `JOOBLE_KEY_US`, `JOOBLE_KEY_IN`, `JOOBLE_KEY_<CC>` | – | One Jooble key **per country** (`JOOBLE_API_KEY` = US alias) |
| `DAILY_API_CAP` / `RUN_LIVE_CALL_CAP` | `60` / `8` | Hard caps on live calls per UTC day / per run |
| `MIN_RELEVANT_POSTINGS` | `15` | Fewer relevant postings than this triggers broadening (max 2 retries) |
| `CHECKPOINTER` / `STORE` | `memory` / `sqlite` | Swap in `SqliteSaver` / persistent preference store |
| `USER_ID` | `default` | Whose preferences the long-term memory loads |

### Jobs API budget (Jooble = 100 requests/day per key)
- Default is offline fixtures. Live calls need `JOBS_SOURCES=jooble,...` **and** `ALLOW_LIVE_API=1`
  (the CLI flags are `--sources jooble,fixture --allow-live`).
- Every live response is cached on disk (`.cache/responses/`), so an identical request is never sent twice.
  The raw body is also kept (`.cache/raw/jooble/`). After changing the parser, `python scripts/rebuild_cache.py`
  re-parses responses you already paid for (0 calls). To replay a run with zero risk, use the same
  plan with `ALLOW_LIVE_API=0`: cache hits are served, and misses are blocked rather than spent.
- `python scripts/verify_jooble_shape.py --i-have-permission` makes ONE call and saves the raw response to the
  gitignored `.cache/raw/recorded/` (raw job-board responses are never committed).
- A persistent counter (`.cache/api_budget.json`, resets at midnight UTC) enforces `DAILY_API_CAP`. Every
  attempt counts, retries included. A 429 marks that country's key as exhausted for the day.
- Per run: max 3 title variants × 2 pages, max 2 broaden retries, max `RUN_LIVE_CALL_CAP` live calls.
- Tests never touch the network: a socket guard fails any test that tries.

## Adding a jobs provider
Copy `app/tools/providers/template.py`, implement `search()` (translate the API to `Posting`), then add one
line to `PROVIDERS` in `registry.py` and list it in `JOBS_SOURCES`. Caching, budget, retries and
fallback come from the gateway automatically.

## Fixtures
`python scripts/generate_fixtures.py` regenerates six seeded synthetic sets (all companies fictional):
416 Data Analyst postings in Bangalore (forces parallel batching), a 3-posting niche role, messy Indian
salary strings, hourly US pay, heavy duplicates, and the ambiguous "Engineer, Texas". Synthetic dates are
shifted so the newest posting is "today". Only synthetic data is committed; recorded live responses stay in the
gitignored `.cache/` (replay one with `FixtureProvider(".cache/raw/recorded")`).

## Known limitations
- **Snippets, not full descriptions:** Jooble returns a short excerpt, so skill counts undercount. Skill
  insights are capped at Medium confidence for this reason.
- **Demand-side outlook only:** we see openings, not candidate supply. "Hard to fill" for very few postings
  is a proxy (a specialised niche), not a measured talent shortage. Market size comes from the job board's own
  total (loose keyword matches), scaled by the share of fetched postings that were relevant.
- **Dates are "posted or refreshed":** Jooble's `updated` field changes when an ad is refreshed.
- **Salary periods are sometimes inferred** from magnitude when the text doesn't say. Only amounts that
  allow two readings (e.g. "$5,000", "₹5,00,000") are flagged, while "$150k" is taken as annual. Other currencies are
  converted at a static FX table. Both are counted and flagged in the brief.
- **Low skill shares on live data:** on real Jooble snippets only about half the postings mention any skill, so shares
  like "SQL 13%" are lower bounds. Skills are the LLM's extraction **unioned** with exact keyword
  mentions, because the LLM alone missed explicit mentions.
- **Model choice:** the default is `gemini-3.5-flash-lite`. The LLM only does short judgement, extraction
  and prose tasks, and every number is computed and guarded in code, so full Flash adds latency and free-tier
  429s without improving the numbers. Groq `openai/gpt-oss-120b` is the fallback; it was verified on the
  structured-output schemas and on tool calling. On Groq's free tier (8k tokens/minute) a Groq-only run waits
  for the rate-limit window between skill batches, so it takes about 1-3 minutes instead of seconds.
- **Relevance is title-based** (all words of a plan variant must appear in the title). It's transparent,
  but it can miss creative titles.
- **Fixture data is synthetic.** Every brief built on it carries a warning saying so.
- The API keeps SSE event history in memory. Run *state* survives restarts only with `CHECKPOINTER=sqlite`.
