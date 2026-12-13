# Deploying Talent Market Scout (free tiers only)

The backend (FastAPI + LangGraph) runs on the **Render free plan** and the frontend (Vite + React) on **Vercel Hobby**.
There is no disk, database or paid add-on.
Deploy the backend first, because the frontend needs its URL at build time.

## 1. Backend on Render (Blueprint: `render.yaml`)

1. Push the repo to GitHub. `backend/.env` is gitignored, so it will not be pushed.
2. In the Render dashboard, choose **New → Blueprint** and connect the repo. Render reads `render.yaml` and creates
   `talent-scout-api` (Python 3.12, root `backend/`, **`plan: free`**, no disk).
3. When prompted, fill in the secrets (the `sync: false` values). They live only in Render's environment:
   - `GOOGLE_API_KEY` (required), `GROQ_API_KEY` (recommended fallback)
   - `JOOBLE_KEY_US`, `JOOBLE_KEY_IN` (one key per country)
   - `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` (fallback provider, from developer.adzuna.com)
   - `FRONTEND_ORIGIN`: leave it as `http://localhost:5173` for now; you update it in step 6.
4. Click **Apply** and wait for the build. Then open `https://<your-service>.onrender.com/health`. It should return
   `{"ok": true, "jobs_sources": ["jooble", "adzuna", "fixture"], "live_api": true, "checkpointer": "memory"}`.

### Live data in production
`JOBS_SOURCES=jooble,adzuna,fixture` and `ALLOW_LIVE_API=1`: every search hits Jooble first (cached searches cost
nothing); if Jooble has no key for the country, hits its daily 429 or fails, **Adzuna** answers with real postings.
- **Fixtures are only a last-resort fallback**, used when Jooble is unavailable (no key for that country, its
  daily 429, network errors). A brief built from them is labelled **"Demo data, live API unavailable"** in three places:
  - the dashboard banner
  - the Markdown brief
  - the run notes (`run_notes.demo_data = true`, plus the reason)
- **Synthetic and real postings are never mixed.** If Jooble answers some searches and fails others, the fixture
  postings are dropped and the brief says the live API was only partly available.
- **Jooble's 429 is the real limit** (100 calls/day per country key, reset at midnight UTC). On a 429 the
  provider marks that country exhausted and does not retry. `DAILY_API_CAP=60` and `RUN_LIVE_CALL_CAP=8` are
  best-effort guards only: on the free plan the counter file is lost on every restart.
- **The keys are shared with local development.** Every call from production and from your laptop uses the same
  daily quota. Keep at least 20 calls spare before the interview.

### What the free plan means (and how the app handles it)
| Free-plan behaviour | What the user sees |
|---|---|
| The instance **sleeps after ~15 min idle**; the first request takes ~30-60 s | Header pill **"Waking server…"**, a "Waking the server" banner, the search button waits, and the **example results** work meanwhile |
| **Ephemeral filesystem**: runs (in-memory checkpointer), the response cache and preferences are lost on restart | A run paused at that moment shows **"Session expired, start again"** with a one-click **Start again** (same request). Finished briefs stay in the browser's history |
| One small instance | `--workers 1` (already set): SSE history and running graph legs live in that process |

To keep paused runs across restarts you would need a persistent disk (paid) or a hosted Postgres checkpointer.
That is deliberately out of scope.

### Example results (no API call)
The home page offers the two sample runs from `samples/` as **pre-generated example results**. They open instantly,
even while the server sleeps, and are labelled "Example result (pre-generated)". Only the generated briefs are
shipped (copied to `frontend/src/examples/` by `npm run sync-examples`, which runs before `dev` and `build`). Raw
Jooble responses are not.

## 2. Frontend on Vercel (`frontend/vercel.json`)

5. In the Vercel dashboard, choose **Add New → Project** and import the repo. Then set:
   - **Root Directory:** `frontend` (the framework is detected as Vite from `vercel.json`)
   - **Environment Variables:** `VITE_API_URL = https://<your-service>.onrender.com` (no trailing slash)
   - **Deploy.** You get `https://<project>.vercel.app`.
6. Back in Render, open `talent-scout-api` → **Environment** and set:
   - `FRONTEND_ORIGIN = https://<project>.vercel.app` (comma-separate several origins if needed)
   - `FRONTEND_ORIGIN_REGEX` already allows preview deployments named `talent-scout*.vercel.app`.
     Adjust it if your Vercel project has another name.
   - Save; the service redeploys.
7. Open the Vercel URL. The header pill should say **Live data**; after an idle period it says **Waking server…** first.
   Run "Data Analyst, Bangalore", then "Engineer, Karnataka".

`VITE_API_URL` is baked in at build time. If the backend URL changes, update it and **redeploy** the frontend.

## Troubleshooting
| Symptom | Fix |
|---|---|
| "Waking server…" for more than ~90 s, then "API offline" | Check `VITE_API_URL`, and check that `https://<service>.onrender.com/health` works in a browser. |
| Browser console shows a CORS error | `FRONTEND_ORIGIN` must exactly match the Vercel origin (scheme, no trailing slash). |
| A brief says "Demo data, live API unavailable" | Read the reason in the banner: no key for that country, Jooble's daily 429, or `ALLOW_LIVE_API` not `1`. |
| "Session expired, start again" | The instance restarted or slept mid-run (free plan). Click **Start again**. |
| Stream stops mid-run | The UI re-syncs from `GET /runs/{id}` automatically. Make sure only one worker runs. |
