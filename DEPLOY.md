# Deploying Talent Market Scout

Backend (FastAPI + LangGraph) on **Render**, frontend (Vite + React) on **Vercel**.
Deploy the backend first, because the frontend needs its URL at build time.

## 1. Backend on Render (Blueprint: `render.yaml`)

1. Push the repo to GitHub (it must not contain `backend/.env`; it is gitignored).
2. Render dashboard → **New → Blueprint** → connect the repo. Render reads `render.yaml` and creates
   `talent-scout-api` (Python 3.12, root `backend/`, Starter plan, 1 GB disk at `/var/data`).
3. When prompted, fill in the secrets (`sync: false` values):
   - `GOOGLE_API_KEY` (required), `GROQ_API_KEY` (recommended fallback)
   - `JOOBLE_KEY_US`, `JOOBLE_KEY_IN` (one key per country)
   - `FRONTEND_ORIGIN`: leave as `http://localhost:5173` for now and update it in step 6.
4. **Apply**. Wait for the build, then open `https://<your-service>.onrender.com/health`. It should return
   `{"ok": true, "checkpointer": "sqlite", ...}`.

### Why SqliteSaver + a disk
`CHECKPOINTER=sqlite` stores every paused run in `/var/data/checkpoints.sqlite`, so a run waiting at the clarify or plan
pause can still be resumed after a restart or redeploy (tested: pause in one process, resume in a new one).
The same disk keeps the preference Store, the jobs-API response cache, and the daily API budget counter.
- Persistent disks need a **paid** instance (Starter). On the **free** plan, delete the `disk:` block and set
  `plan: free`. The app still works, but paused runs, preferences, the cache and the budget counter are lost
  whenever the instance restarts or sleeps (after about 15 min idle). The budget counter then restarts at 0,
  and only Jooble's own 100/day/key limit protects the quota.
- Keep **one worker** (`--workers 1`, already set): SSE event history and running graph legs live in that process.
  To scale out you would move the checkpointer to Postgres (`langgraph-checkpoint-postgres`) and the event
  history to Redis.

### Live job data
`ALLOW_LIVE_API=0` by default, so the public URL serves the offline fixtures. For a live demo, set
`ALLOW_LIVE_API=1` in **Environment** (the service redeploys). `DAILY_API_CAP=40` and `RUN_LIVE_CALL_CAP=8` still
apply, and cached searches cost nothing. Set it back to `0` afterwards.

## 2. Frontend on Vercel (`frontend/vercel.json`)

5. Vercel dashboard → **Add New → Project** → import the repo, then:
   - **Root Directory:** `frontend` (the framework is detected as Vite from `vercel.json`)
   - **Environment Variables:** `VITE_API_URL = https://<your-service>.onrender.com` (no trailing slash)
   - **Deploy.** You get `https://<project>.vercel.app`.
6. Back in Render → `talent-scout-api` → **Environment**:
   - `FRONTEND_ORIGIN = https://<project>.vercel.app` (comma-separate several origins if needed)
   - `FRONTEND_ORIGIN_REGEX` already allows preview deployments named `talent-scout*.vercel.app`.
     Adjust it if your Vercel project has another name.
   - Save; the service redeploys.
7. Open the Vercel URL. The header pill should say **Offline fixtures** (or **Live data**), not **API offline**.
   Run "Data Analyst, Bangalore", then "Engineer, Texas".

`VITE_API_URL` is baked in at build time. If the backend URL changes, update it and **redeploy** the frontend.

## Troubleshooting
| Symptom | Fix |
|---|---|
| Header says "API offline" | Check `VITE_API_URL`, and that `/health` works. Free Render instances take ~30-60 s to wake. |
| Browser console shows a CORS error | `FRONTEND_ORIGIN` must exactly match the Vercel origin (scheme, no trailing slash). |
| Stream stops mid-run | The UI re-syncs from `GET /runs/{id}` automatically. Make sure only one worker runs. |
| "Rate limited" screen | The jobs-API daily cap or an LLM quota was hit. Cached searches still work, and the cap resets at midnight UTC. |
