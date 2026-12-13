# Talent Market Scout: write-up

A human-in-the-loop LangGraph agent that turns a hiring request ("Data Analyst, Bangalore") into an evidence-backed
talent-market brief: demand, pay band, top skills and a hiring outlook, each insight with a confidence tag and the
number of postings behind it.
**Live:** [talent-scout-sigma-flax.vercel.app](https://talent-scout-sigma-flax.vercel.app) ·
**Code:** [README](README.md) · **Samples:** [samples/](samples/)

## Architecture
A LangGraph `StateGraph` over one typed state (`ScoutState`, every field documented in `backend/ARCHITECTURE.md`):
**intake → check_clarity → (clarify ⇄ check_clarity) → plan_search → approve_plan → fetch_postings →
(broaden_search → fetch_postings, max 2) → analyse_batch × N → merge_analysis → write_brief**.
The two required decisions are conditional edges whose routers only *read* state: *is the request clear?* and
*are there enough relevant postings?* The second router also fans out: above 200 postings it returns one
`Send("analyse_batch")` per batch of 100, the batches run in parallel, and an `operator.add` reducer merges them.

**The core design choice is a strict split.** The LLM does only what needs judgement:
- spotting ambiguity
- proposing title variants
- choosing the `search_jobs` tool arguments, which code validates
- extracting skills, kept only if they appear in the posting's text
- wording the brief

Every number is computed in plain Python: counts, recency, employers, the salary median and middle 50%, disclosure share, the outlook label and the confidence tags. The LLM gets numbered facts, and any sentence containing a number absent from its fact is replaced by the fact text. Free-text pay ("Rs 3 - 6 lakhs p.a.", "$40 an hour") is parsed, annualised and converted to one currency.

**Data and resilience.**
- Jobs data sits behind a provider interface. **Jooble** is primary and **Adzuna** is the real-data fallback.
- Synthetic fixtures are a last resort. They are labelled "Demo data, live API unavailable" and never mixed with real postings.
- A gateway adds a disk cache, a daily call budget, retries with backoff and the fallback chain.
- LLM calls fall back from Gemini Flash-Lite to Groq, then to deterministic heuristics. A run never crashes, and every fallback appears in the run notes.

The agent is served by FastAPI, which streams progress to a React UI over server-sent events. It is deployed on Render and Vercel.

## Human-in-the-loop
The agent pauses twice with `interrupt()`:
- **Clarify** fires when the role or location is ambiguous ("Engineer", "Karnataka"). An LLM check, backed by rule-based guardrails, asks 1-3 questions with suggested options.
- **Approve plan** fires before any API budget is spent. The user can edit titles, location, date range or pages (edits are validated and clamped), or reject the plan.

Rejecting, or cancelling at either pause, routes the graph to END, so nothing is fetched.

The checkpointer saves state after every node, so resuming is `Command(resume=answers)` on the same `thread_id`: the paused node re-enters and `interrupt()` returns the answer. Vague answers trigger a second round. After two rounds the agent proceeds with the most common interpretation and records it as an assumption.

With `SqliteSaver`, a run paused in one server process resumes in another (tested by restarting the server mid-pause). A LangGraph Store remembers preferences such as currency across runs, per browser.

## Failure modes (honest)
- **Thin skill evidence.** Jooble returns ~270-character snippets. In the Bangalore Data Analyst sample only 72 of 211
  postings mention any skill, so shares like "SQL 13%" are lower bounds. Skill insights are capped at Medium.
  A skill is recommended only with 5+ postings and 5%+ support. Ambiguous words (Go, Excel, R) count only in a list
  of skills, so a real "experience with Go" written in prose can be missed.
- **Sparse, messy pay.** Only 8% of Bangalore Data Analyst postings (17 of 209, interns excluded) disclose pay, and
  4% of software-engineer postings. Unstated pay periods are inferred from the amount and flagged.
- **Sample, not census.** At most 3 titles × 2 pages per run (budget rules), ranked by Jooble, so recency and employer
  shares inherit its ranking bias.
- **Crude relevance and dedupe.** A posting is relevant only if its title contains every word of a variant (this
  misses creative titles). Two genuine openings with the same title, company and city collapse into one. Seniority
  is read from titles only.
- **Proxy outlook.** Demand-side rules with hand-set thresholds: we see openings, not candidates. The market size
  scales Jooble's own total (loose keyword matches), so it is approximate, and its "posted or refreshed" date
  flatters freshness.
- **Exact-match cache.** "Bangalore" and "Bengaluru" are different requests, so a re-phrased plan costs live calls.
- **Deployment gaps.** The public app has no login and no rate limit, so anyone with the link can spend the free
  LLM and job-API quotas. On Render's free plan, runs live in memory: a restart loses a paused run ("Session
  expired") and resets the cache.

## What's next
1. Fetch full job descriptions (a provider that returns them) to make skill counts trustworthy.
2. Add supply-side signals (candidate counts, time-to-fill) so the outlook measures scarcity instead of guessing it.
3. Build an eval set: hand-labelled postings for relevance, dedupe, salary parsing and skills, run on every prompt or
   model change.
4. Normalise locations (geocoding) for relevance, dedupe and cache keys.
5. Add SSO and per-user rate limits, then move to a Postgres checkpointer and a shared event store for many users.
