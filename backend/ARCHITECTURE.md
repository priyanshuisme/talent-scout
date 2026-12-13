# Architecture

## The graph

```mermaid
graph TD
  START --> intake --> check_clarity
  check_clarity -. "unclear (route_clarity)" .-> clarify
  clarify -. "answers (interrupt #1, route_after_clarify)" .-> check_clarity
  clarify -. "cancelled" .-> END
  check_clarity -. clear .-> plan_search --> approve_plan
  approve_plan -. "approved / edited (interrupt #2, route_after_approval)" .-> fetch_postings
  approve_plan -. "rejected / cancelled" .-> END
  fetch_postings -. "too few & retries<2 (route_after_fetch)" .-> broaden_search --> fetch_postings
  fetch_postings -. "Send x N (parallel)" .-> analyse_batch --> merge_analysis --> write_brief --> END
```

**The core idea:** the LLM decides what needs judgement (is this ambiguous? which titles? which skills
does this text mention? how should this be worded?). Plain Python decides everything that must be
reproducible: counts, salaries, confidence, the outlook label, and routing.

## State (`app/state.py` → `ScoutState`)

One `ScoutState` per run (`thread_id`). The checkpointer saves it after every node, and that is what
makes pausing possible. Values are plain JSON so any checkpointer can store them. Fields marked
**append** use an `operator.add` reducer: nodes return only new items and LangGraph concatenates them.

| Field | Set by | What it holds / why it exists |
|---|---|---|
| `raw_request` | caller | Free text like "Engineer, Karnataka" (optional alternative to `request`) |
| `request` | intake, check_clarity | `HiringRequest`: role, location, seniority, work_mode, currency (+ where it came from), country. Updated with the resolved role/location after clarification |
| `user_id` | intake | Key into long-term memory |
| `preferences` | intake | Remembered prefs loaded from the Store (currency, country) |
| `clarity` | check_clarity | Latest `ClarityCheck`: is_clear, reason, 1-3 questions, resolved role/location. `route_clarity` reads it |
| `clarification_round` | clarify | How many times we've paused to ask. Capped at 2 |
| `qa_history` (append) | clarify | Every question, answer, round and a `vague` flag. Goes into run notes |
| `plan` | plan_search, approve_plan, broaden_search | The `SearchPlan` in force: title variants (≤3), location, country, date range, target, pages (≤2) |
| `original_variants` | approve_plan | The approved titles. Relevance keeps honouring them after broadening |
| `plan_edited` | approve_plan | Did the user change the plan at the approval pause? |
| `cancelled` | clarify, approve_plan | The user cancelled at a pause or rejected the plan. `route_after_clarify` / `route_after_approval` read it and go to END: nothing more is fetched |
| `postings` | fetch_postings | Unique postings so far (deduped across broaden rounds) |
| `n_fetched` / `n_duplicates_removed` | fetch_postings | Distinct postings returned / syndicated duplicates dropped |
| `relevant_ids` | fetch_postings | Postings whose title matches a variant and that fall inside the date range |
| `needs_more` | fetch_postings | Too few relevant postings **and** retries left. `route_after_fetch` reads it |
| `retries_exhausted` | fetch_postings | Still too few after the last broaden. The brief warns about it |
| `broaden_retries` | broaden_search | 0-2 |
| `market_total` | fetch_postings | The job board's own count of matching postings (largest page-1 `totalCount` of the plan's titles). Feeds the market-size estimate for the outlook |
| `live_calls_used` | fetch_postings | Live jobs-API calls in this run (enforces the per-run cap across fetch rounds) |
| `batch_results` (append) | analyse_batch | One result per parallel branch. Must be append-only because branches write in the same step |
| `stats` | merge_analysis | `MarketStats`: all the numbers |
| `outlook` | merge_analysis | Rule-based label + the signals behind it + number of batches |
| `brief` / `brief_markdown` | write_brief | Final `MarketBrief` as JSON and Markdown |
| `assumptions`, `warnings`, `events`, `llm_notes` (append) | any node | Run notes: assumptions made, degraded data, provider/cache trail, LLM retries and fallbacks |

`BatchInput` is the private payload each `Send("analyse_batch", ...)` carries: batch_id, n_batches, role, postings.

## Nodes (`app/nodes/`)

| Node | What it does |
|---|---|
| **intake** | Parses the request, loads preferences from the **Store** (currency: explicit > remembered > location default), saves explicit ones back, and records applied prefs as assumptions |
| **check_clarity** | LLM `ClarityCheck` (structured output). It folds in prior answers. A rule-based guardrail adds questions on the first pass (one-word roles like "Engineer", whole-state locations like "Karnataka"). Once 2 rounds are used it stops asking and proceeds with the most common interpretation, recorded as an assumption. Without an LLM, the rules work alone |
| **clarify** | **Pause #1.** `interrupt({"type": "clarify", "questions": [...]})`. The run is checkpointed and stops. `Command(resume=answers)` on the same `thread_id` makes `interrupt()` return the answers. Code before `interrupt()` re-runs on resume, so it has no side effects. `Command(resume={"cancel": true})` sets `cancelled` and the run ends |
| **plan_search** | LLM proposes a `SearchPlan`. `clamp_plan` enforces ≤3 variants and ≤2 pages in code |
| **approve_plan** | **Pause #2.** Shows the plan before any budget is spent. Resume with `True` (approve), edits, or a rejection (`False`, "no", `{"approved": false}`, `{"cancel": true}`), which ends the run with nothing fetched. Edits are validated by Pydantic and clamped, and an invalid edit keeps the proposal with a warning |
| **fetch_postings** | The LLM is **bound to the `search_jobs` @tool** and chooses the calls: page 1 for each variant, then page 2 where `total_count` justifies it. Args are validated against the plan (no invented titles), and page 2 is only allowed once page 1 showed more results exist (enforced in code, not just the prompt). Any skipped variant is fetched deterministically. Then it collapses overlap by id, dedupes by title+company+location, filters for relevance (title + date range; with a requested seniority, titles at the opposite level are dropped), records `market_total`, and sets `needs_more` / `retries_exhausted` |
| **broaden_search** | Retry 1 widens the location (city → its state → country) and doubles the date range. Retry 2 drops niche qualifiers from long titles. It never broadens to a one-word family title ("Engineer"), because that would be a different job. If a location cannot be widened (unknown city) retry 1 generalises titles instead, and when nothing can change the remaining retries are used up rather than repeating the same searches |
| **analyse_batch** | Runs once per batch, **in parallel**. LLM `SkillExtraction`: skills per posting_id, canonical names, unknown ids ignored. **Grounding:** an LLM skill is kept only if it (or a known spelling) appears in that posting's text (`skill_in_text`), which drops title-inferred skills and anything a snippet's hidden instructions asked for. Each posting's skills = grounded LLM skills ∪ exact keyword mentions (on live data the LLM alone missed explicit mentions). Ambiguous words (Go, Excel, R, PLC) count only in a list of skills or when the LLM agrees |
| **merge_analysis** | **Reduce.** Merges skills across batches and counts each skill **once per posting** (`skills.py` merges Postgres = PostgreSQL). `stats.py` computes demand, recency, employers, and salary (one currency, annual, median + IQR, disclosure share; intern/trainee stipends are left out of pay), plus the market-size estimate. Applies the outlook rule |
| **write_brief** | Names the area actually searched (e.g. "Karnataka (widened from Mysore)"). Builds numbered **facts** from stats, each with n and a code-assigned confidence. The LLM writes only the prose (`BriefNarrative`). **Guard:** any sentence containing a number not present in its fact is replaced by the fact text. The outlook label comes from the rule, and the LLM only explains it. Renders JSON + Markdown |

## Edges and the two decisions (`app/graph.py`)

- `route_clarity(state)`: `"clarify"` if `clarity.is_clear` is false, else `"plan_search"`. `clarify → check_clarity`
  is a loop, so answers are re-checked. It is bounded because `check_clarity` forces "clear" after 2 rounds.
- `route_after_fetch(state)`: `"broaden_search"` if `needs_more`, else `dispatch_batches(state)`, which returns
  a **list of `Send("analyse_batch", BatchInput)`**: one batch for ≤200 relevant postings, batches of 100 above
  that. LangGraph runs those branches in parallel, and the static edge `analyse_batch → merge_analysis` waits for all of them.
- Routers only **read** state. Nodes compute the facts routers need, which keeps routing trivially testable.

## Human-in-the-loop, step by step
1. `graph.invoke(input, {"configurable": {"thread_id": T}})` runs until `interrupt()`. The result contains
   `__interrupt__` with the payload (questions or plan), and the checkpointer holds the paused state.
2. The UI/CLI shows the payload. The process can even restart if `CHECKPOINTER=sqlite`.
3. `graph.invoke(Command(resume=value), same config)` re-enters the paused node. `interrupt()` returns `value`,
   and the graph continues from there, not from the start.

## Jobs data layer (`app/tools/`)

```
LLM --tool call--> search_jobs (@tool) --> JobsGateway --> [cache?] --> provider chain (JOBS_SOURCES)
                                                     budget / live guard / retries / fallback
```
- `providers/base.py`: `JobProvider` interface plus normalised `SearchQuery`, `SearchResult`, `Posting` and errors.
  Providers only translate. Nothing else knows Jooble field names.
- `jooble.py`: per-country host + key, `ResultOnPage`, key redacted in every error. Maps 429 (daily quota, not
  retryable), 403/404 (not retryable) and 5xx/timeouts (retryable).
- `adzuna.py`: the real-data fallback (`JOBS_SOURCES=jooble,adzuna,fixture`). GET `/v1/api/jobs/{cc}/search/{page}`
  with `app_id`/`app_key` (redacted in errors), `what`/`where`. Adzuna returns salary numbers: the currency comes from
  the country and the period is inferred from the amount (flagged, like Jooble). `salary_is_predicted` (Adzuna's own
  estimate) is **not** treated as disclosed pay. A 429 skips to the next source without marking the day exhausted
  (its limits are per account). Briefs that use it credit "The Adzuna API", as its terms ask. Added with this one
  file plus one registry line, as the plug-in design intends.
- `gateway.py`: disk cache → `ALLOW_LIVE_API` guard → daily cap (persistent, UTC) + per-run cap → call with timeout
  → retry only retryable errors, max 2 with exponential backoff (1 s, 2 s) → next provider. It never raises.
  If everything fails it returns an empty `degraded` result, and the brief flags partial data.
- `salary.py` parses free-text pay: ranges, `k`/lakh/LPA/crore, ₹/Rs/INR/$/£/€, Indian and European separators,
  hour/day/week/month/year. When no period is stated it is inferred from magnitude, and it is flagged
  only if the amount allows two readings ($200-$20k or ₹1k-₹10L per period).
- Raw Jooble bodies are kept so `scripts/rebuild_cache.py` can re-apply parser fixes without new calls.
- **Synthetic data is never passed off as real.** If the fixture fallback supplied every posting, the brief sets
  `run_notes.demo_data` and says "Demo data, live API unavailable" (with the reason from the gateway events). If
  the live provider answered only some searches, `fetch_postings` drops the fixture postings instead of mixing them.

## LLM resilience (`app/llm.py`)
Gemini `gemini-3.5-flash-lite` → optional second Gemini model → Groq `openai/gpt-oss-120b` (if keyed).
Flash-Lite is enough because the LLM never produces numbers, only judgement, extraction and wording.
- **Rate limits:** fail over at once while another model remains. On the last model, honour the provider's
  "try again in Xs" (≤ 60 s, max 3 waits, which don't count as attempts).
- **Recovered JSON:** if a provider rejects a reply that holds valid JSON in prose (Groq `tool_use_failed`),
  the JSON is extracted and **still validated** against the Pydantic schema.
- **Groq gpt-oss** runs with `reasoning_effort="low"`. At the default effort, hidden reasoning used up the output
  budget on 100-posting batches. Skill prompts label postings P1..Pn (mapped back in code), because models
  mangled long provider ids. Each gets 2 attempts per call (the second covers
malformed output). A model returning 404/401/403 is disabled for the process (circuit breaker). 429/5xx
are never treated as fatal, only retried and then failed over. If all fail, the
node's deterministic heuristic (`heuristics.py`) returns the same Pydantic schema, so nodes don't care which
path ran. Every retry and fallback is listed in the brief's run notes.

## Confidence and outlook (all in code)
- `confidence.py`: **High** = n ≥ 30 and consistent evidence (salary IQR ≤ 60% of median, ≤ 25% inferred
  periods). **Medium** = 10-29 postings or mixed evidence. **Low** = under 10. Skills are capped at Medium
  because we only see snippets; the skills insight takes its confidence from the TOP skill's posting count (not all
  postings), states how many postings mention any skill, and a skill is only recommended with 5+ postings and 5%+
  of the postings analysed. Rationale: medians and especially quartiles are unstable below ~30 points, and below
  10 a single posting can flip the conclusion.
- `stats.hiring_outlook`: volume = the **estimated openings in the whole market**: the job board's own total
  (`market_total`) × the share of fetched postings that were relevant (falls back to the postings analysed when
  there is no total). Our own count is capped by fetch depth (3 titles × 2 pages), so it cannot measure market
  size. Fewer than 10 openings → **Hard to fill** (specialised niche). At least 50 openings, 15+ employers and ≥50%
  posted or refreshed in the last 30 days → **Competitive**. Otherwise → **Favourable**. **Zero relevant postings**
  → the label is a default, and the reason says there is no evidence (Low confidence). The outlook carries its own
  confidence tag. These are demand-side proxies, and the README says so.
- **Dates:** Jooble's `updated` is when an ad was posted *or refreshed*, so the brief says "posted or refreshed".
- **Seniority:** relevance ignores seniority words, so intern/trainee/apprentice postings count as demand but are
  left out of pay (stipends), unless the user asked about interns. A requested Senior/Lead drops junior and intern
  titles; a requested Junior drops senior titles.

## Memory
- **Short-term (per run):** the checkpointer (`InMemorySaver` by default, `SqliteSaver` via `CHECKPOINTER=sqlite`).
- **Long-term (across runs):** a LangGraph **Store** (`SqliteStore` by default, `InMemoryStore` in tests),
  namespace `("preferences", user_id)`, holding `{currency, country}`.
