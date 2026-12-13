# Requirements checklist

Each requirement from the assessment brief, mapped to where it is implemented (paths are relative to the repo
root) and how it is verified. ✅ = done · 🟡 = prepared, needs an action by the author.

## Functional steps
| # | Requirement | Implemented in | Verified by |
|---|---|---|---|
| 1 | Intake: role, location, optional seniority / remote / currency in typed state | `backend/app/nodes/intake.py`, `backend/app/models.py` (`HiringRequest`), `backend/app/state.py` | `backend/tests/test_graph.py` |
| 2 | Clarify: pause with 1-3 targeted questions and resume from the same point | `backend/app/nodes/clarity.py` (`check_clarity`, `clarify` → `interrupt()`), `backend/app/heuristics.py` | `test_graph.py::test_ambiguous_request_pauses_and_resumes_on_same_thread` |
| 2 | Skip the pause when the request is clear | `backend/app/graph.py` (`route_clarity`) | `test_routing.py`, `test_graph.py::test_clear_request_skips_clarify_and_batches_over_200` |
| 2 | Vague answers handled | `backend/app/nodes/clarity.py` (2-round cap + assumptions) | `test_graph.py::test_vague_answers_capped_at_two_rounds` |
| 3 | Search plan: title variants, location, date range, target count | `backend/app/nodes/planning.py` (`plan_search`), `models.py` (`SearchPlan`) | `test_graph.py` |
| 3 | Tool calling to fetch real postings | `backend/app/tools/jobs_tool.py` (`@tool search_jobs`), `backend/app/nodes/fetch.py` (LLM bound to the tool) | `test_graph.py::test_llm_path_with_fallback_model_and_number_guard` |
| 3 | Remove duplicates | `backend/app/stats.py` (`dedupe`, `norm_company`, `norm_location`) | `test_stats.py`, `test_graph.py::test_duplicates_removed` |
| 3 | Too few postings → broaden, max 2 retries, then continue and say so | `backend/app/graph.py` (`route_after_fetch`), `nodes/planning.py` (`broaden_search`), `nodes/fetch.py` | `test_graph.py::test_niche_role_broadens_twice_then_continues` |
| 4 | Demand: count, recency, top employers | `backend/app/stats.py` (`market_stats`, `recency_stats`, `top_employers`) | `test_stats.py` |
| 4 | Compensation: median + middle 50%, share disclosing pay, one currency and period | `backend/app/salary.py`, `stats.py` (`salary_stats`, `quartiles`, `pct`) | `test_salary.py`, `test_stats.py` |
| 4 | Skills counted once per posting, variants merged; no over-claiming (LLM skills must appear in the posting text, ambiguous words need a list context, recommendations need 5+ postings and 5%) | `backend/app/skills.py` (`skill_in_text`, `keyword_skills`), `nodes/analyse.py`, `nodes/brief.py` (`recommended_skills`) | `test_stats.py::test_skill_variants_merge_and_count_once_per_posting`, `test_llm_skills_must_appear_in_the_posting_text`, `test_ambiguous_words_in_prose_are_not_skills`, `test_skill_recommendations_need_evidence_and_confidence_follows_the_top_skill` |
| 4 | > 200 postings → batches, then merge | `nodes/analyse.py` (`dispatch_batches` → `Send`, `merge_analysis`) | `test_routing.py`, `test_graph.py` (3 batches) |
| 5 | Brief as JSON and Markdown | `backend/app/nodes/brief.py`, `backend/app/render.py` | `test_render_and_persistence.py`, `samples/` |
| 5 | Summary, insights (confidence + n), recommendations, one hiring outlook + reason, run notes | `backend/app/models.py` (`MarketBrief` …), `nodes/brief.py` | `test_graph.py`, `samples/*/brief.md` |
| 5 | Confidence thresholds set and justified | `backend/app/confidence.py` (docstring) | `test_stats.py::test_confidence_thresholds` |
| 6 | Edge cases: > 200 postings, niche role, vague request/answer, missing or hourly salary, API errors and rate limits | `stats.py`, `salary.py`, `nodes/*`, `tools/gateway.py` | `test_graph.py` (niche, no postings, hourly, vague), `test_gateway.py` (429, 5xx, timeouts, caps) |

## Technical requirements
| Requirement | Implemented in | Status |
|---|---|---|
| **MUST** `StateGraph` with a typed state, explainable field by field | `backend/app/state.py`, `backend/ARCHITECTURE.md` | ✅ |
| **MUST** pause with `interrupt()`, resume with `Command(resume=...)` | `nodes/clarity.py`, `nodes/planning.py`, `cli.py`, `api.py` | ✅ |
| **MUST** checkpointer, resume on the same thread | `backend/app/checkpoint.py` (MemorySaver / SqliteSaver) | ✅ also across a server restart (`test_api.py::test_resume_after_server_restart`) |
| **MUST** conditional edges for both decisions | `backend/app/graph.py` (`route_clarity`, `route_after_fetch`) | ✅ |
| **MUST** jobs API as a LangChain `@tool` bound to the model | `tools/jobs_tool.py`, `nodes/fetch.py`, `llm.py` (`bind_tools`) | ✅ |
| **MUST** structured output via Pydantic | `backend/app/models.py`, `llm.py` (`with_structured_output`) | ✅ |
| **REC** minimal web UI that handles the pause | `frontend/` (clarify modal, plan modal, dashboard) | ✅ |
| **REC** deployed app with a link | `render.yaml` (Render free plan, live data), `frontend/vercel.json`, `DEPLOY.md`; demo-data labelling `backend/app/nodes/fetch.py`, `render.py`, `BriefDashboard.tsx`; cold start `useBackendStatus.ts`; expired sessions `useRun.ts`, `ErrorState.tsx`; examples `frontend/src/examples/` | ✅ live: [talent-scout-sigma-flax.vercel.app](https://talent-scout-sigma-flax.vercel.app) (frontend), [talent-scout-backend-nxv0.onrender.com](https://talent-scout-backend-nxv0.onrender.com/health) (API) |
| **REC** second pause: approve, edit or reject the plan | `nodes/planning.py` (`approve_plan`), `graph.py` (`route_after_approval` → END on reject), `frontend/src/components/pauses/PlanApproval.tsx` | ✅ (`test_graph.py::test_rejecting_the_plan_ends_the_run_without_fetching`, `test_api.py::test_cancel_and_reject_end_the_run`) |
| **REC** parallel batch analysis with `Send` | `nodes/analyse.py`, `graph.py` | ✅ |
| **REC** retries / fallback model on malformed LLM output | `backend/app/llm.py` (retry, Gemini → Groq → heuristics, circuit breaker, JSON recovery) | ✅ |
| **BONUS** LangGraph Store for user preferences | `backend/app/memory.py`, `nodes/intake.py`; per-browser `user_id` from `frontend/src/lib/userId.ts` | ✅ (`test_graph.py::test_long_term_memory_applies_currency_across_threads`) |
| Python, LangGraph + LangChain | `backend/requirements.txt` | ✅ |
| Keys in `.env`, never committed | `.gitignore`, `backend/.env.example`, `frontend/.env.example` | ✅ (git history audited) |
| Public jobs API, no scraping | Jooble REST API (`tools/providers/jooble.py`), Adzuna REST API as fallback (`tools/providers/adzuna.py`) | ✅ (`test_adzuna.py`) |

## Deliverables
| Deliverable | Where | Status |
|---|---|---|
| Public GitHub repo, meaningful commits | [github.com/priyanshuisme/talent-scout](https://github.com/priyanshuisme/talent-scout) | ✅ public |
| README: what, setup, run, limitations | `README.md`, `backend/README.md`, `frontend/README.md` | ✅ |
| `.env.example`, no secrets | `backend/.env.example`, `frontend/.env.example` | ✅ |
| Sample run 1: clear request | `samples/clear_run/` | ✅ |
| Sample run 2: ambiguous request with the questions asked | `samples/ambiguous_run/` (`questions.json`) | ✅ |
| 1-page write-up | `WRITEUP.md` | ✅ |
| 2-3 min demo walkthrough | script prepared locally (`DEMO_SCRIPT.md`, gitignored) | 🟡 record the video |

## Project-specific decisions
| Decision | Implemented in |
|---|---|
| Jooble behind a provider interface; adding a provider = one file + one registry line | `tools/providers/base.py`, `registry.py`, `template.py`; proven by Adzuna (`adzuna.py` + one line) |
| Fixtures by default, disk cache, persistent daily cap, no live calls in tests | `tools/gateway.py`, `backend/tests/conftest.py` (sockets blocked) |
| Per-country Jooble keys | `tools/providers/jooble.py` |
| Gemini primary, Groq fallback | `backend/app/llm.py` |
| FastAPI with SSE + resume; React + TS + Tailwind frontend | `backend/app/api.py`, `frontend/` |
| All numbers computed in Python; the LLM only judges, plans, extracts and words | `stats.py`, `nodes/brief.py` (number-traceability guard) |
