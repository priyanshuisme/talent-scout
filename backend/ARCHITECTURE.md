# Architecture

## The graph

```mermaid
graph TD
  START --> intake --> check_clarity
  check_clarity -. "unclear (route_clarity)" .-> clarify
  clarify -- "answers (interrupt #1)" --> check_clarity
  check_clarity -. clear .-> plan_search --> approve_plan
  approve_plan -- "approved / edited (interrupt #2)" --> fetch_postings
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
| `raw_request` | caller | Free text like "Engineer, Texas" (optional alternative to `request`) |
| `request` | intake, check_clarity | `HiringRequest`: role, location, seniority, work_mode, currency (+ where it came from), country. Updated with the resolved role/location after clarification |
| `user_id` | intake | Key into long-term memory |
| `preferences` | intake | Remembered prefs loaded from the Store (currency, country) |
| `clarity` | check_clarity | Latest `ClarityCheck`: is_clear, reason, 1-3 questions, resolved role/location. `route_clarity` reads it |
| `clarification_round` | clarify | How many times we've paused to ask. Capped at 2 |
| `qa_history` (append) | clarify | Every question, answer, round and a `vague` flag. Goes into run notes |
| `plan` | plan_search, approve_plan, broaden_search | The `SearchPlan` in force: title variants (≤3), location, country, date range, target, pages (≤2) |
| `original_variants` | approve_plan | The approved titles. Relevance keeps honouring them after broadening |
| `plan_approved` / `plan_edited` | approve_plan | Did the user approve? Did they change anything? |
| `postings` | fetch_postings | Unique postings so far (deduped across broaden rounds) |
| `n_fetched` / `n_duplicates_removed` | fetch_postings | Distinct postings returned / syndicated duplicates dropped |
| `relevant_ids` | fetch_postings | Postings whose title matches a variant and that fall inside the date range |
| `needs_more` | fetch_postings | Too few relevant postings **and** retries left. `route_after_fetch` reads it |
| `retries_exhausted` | fetch_postings | Still too few after the last broaden. The brief warns about it |
| `broaden_retries` | broaden_search | 0-2 |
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
| **check_clarity** | LLM `ClarityCheck` (structured output). It folds in prior answers. A rule-based guardrail adds questions on the first pass (one-word roles like "Engineer", whole-state locations like "Texas"). Once 2 rounds are used it stops asking and proceeds with the most common interpretation, recorded as an assumption. Without an LLM, the rules work alone |
| **clarify** | **Pause #1.** `interrupt({"type": "clarify", "questions": [...]})`. The run is checkpointed and stops. `Command(resume=answers)` on the same `thread_id` makes `interrupt()` return the answers. Code before `interrupt()` re-runs on resume, so it has no side effects |
| **plan_search** | LLM proposes a `SearchPlan`. `clamp_plan` enforces ≤3 variants and ≤2 pages in code |
| **approve_plan** | **Pause #2.** Shows the plan before any budget is spent. Resume with `True` (approve) or edits. Edits are validated by Pydantic and clamped, and an invalid edit keeps the proposal with a warning |
| **fetch_postings** | The LLM is **bound to the `search_jobs` @tool** and chooses the calls: page 1 for each variant, then page 2 where `total_count` justifies it. Args are validated against the plan (no invented titles). Any skipped variant is fetched deterministically. Then it collapses overlap by id, dedupes by title+company+location, filters for relevance, and sets `needs_more` / `retries_exhausted` |
| **broaden_search** | Retry 1 widens the location (city → its state → country) and doubles the date range. Retry 2 drops niche qualifiers from long titles. It never broadens to a one-word family title ("Engineer"), because that would be a different job |
| **analyse_batch** | Runs once per batch, **in parallel**. LLM `SkillExtraction`: skills per posting_id, canonical names, unknown ids ignored. Each posting's skills = LLM skills ∪ exact keyword mentions (on live data the LLM alone missed explicit mentions) |
| **merge_analysis** | **Reduce.** Merges skills across batches and counts each skill **once per posting** (`skills.py` merges Postgres = PostgreSQL). `stats.py` computes demand, recency, employers, and salary (one currency, annual, median + IQR, disclosure share). Applies the outlook rule |
| **write_brief** | Names the area actually searched (e.g. "Texas (widened from Austin)"). Builds numbered **facts** from stats, each with n and a code-assigned confidence. The LLM writes only the prose (`BriefNarrative`). **Guard:** any sentence containing a number not present in its fact is replaced by the fact text. The outlook label comes from the rule, and the LLM only explains it. Renders JSON + Markdown |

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
  because we only see snippets. Rationale: medians and especially quartiles are unstable below ~30 points, and below
  10 a single posting can flip the conclusion.
- `stats.hiring_outlook`: fewer than 10 relevant postings → **Hard to fill** (specialised niche). At least 50 postings,
  15+ employers and ≥50% posted in the last 30 days → **Competitive**. Otherwise → **Favourable**. These are
  demand-side proxies, and the README says so.

## Memory
- **Short-term (per run):** the checkpointer (`InMemorySaver` by default, `SqliteSaver` via `CHECKPOINTER=sqlite`).
- **Long-term (across runs):** a LangGraph **Store** (`SqliteStore` by default, `InMemoryStore` in tests),
  namespace `("preferences", user_id)`, holding `{currency, country}`.
