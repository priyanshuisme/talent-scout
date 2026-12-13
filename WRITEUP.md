# Talent Market Scout: write-up

## Architecture
A LangGraph `StateGraph` over one typed state (`ScoutState`, every field documented in
`backend/ARCHITECTURE.md`): **intake → check_clarity → (clarify ⇄ check_clarity) → plan_search → approve_plan →
fetch_postings → (broaden_search → fetch_postings)ⁿ → analyse_batch × N → merge_analysis → write_brief**.
The two decisions are conditional edges whose routers only *read* state: *is the request clear?* and
*are there enough relevant postings?* The second router also fans out: it returns one `Send("analyse_batch")` per
batch of 100 when there are over 200 postings, so the batches run in parallel and an `operator.add` reducer
merges them before `merge_analysis`.

The central design choice is a **strict split of responsibilities**. The LLM does only what needs judgement:
spotting ambiguity, proposing title variants, choosing `search_jobs` tool arguments, extracting skills, and wording
the brief. Every number (counts, recency, employers, salary median and middle 50%, disclosure share, the outlook
label and the confidence tags) is computed in plain Python (`stats.py`, `salary.py`, `confidence.py`). The
brief writer hands the LLM numbered facts, and any sentence containing a number absent from its fact is replaced
by the fact text. Free-text pay ("Rs 3 - 6 lakhs p.a.", "$40 an hour") is parsed, annualised and converted to
one currency. Jobs data sits behind a provider interface (Jooble, fixtures, a template) wrapped by a gateway that
adds a disk cache, a persistent daily call budget, retries with backoff and a fallback chain. LLM calls fall back from
Gemini to Groq, then to deterministic heuristics, so a run never crashes and every fallback appears in the run notes.

## Human-in-the-loop
The agent pauses twice with `interrupt()`. **Clarify** fires when the role or location is ambiguous ("Engineer",
"Karnataka"). An LLM check is backed by rule-based guardrails, and it asks 1-3 questions with suggested options. **Approve
plan** fires before any API budget is spent, and the user can edit titles, location, date range or pages (edits are
validated and clamped) or reject the plan. Rejecting, or cancelling at either pause, routes the graph to END, so
nothing is fetched. The checkpointer saves state after every node, so resuming is
`invoke(Command(resume=answers), same thread_id)`: the paused node re-enters and `interrupt()` returns the answer.
Vague answers trigger a second round. After two rounds the agent proceeds with the most common interpretation and
records it as an assumption. With `SqliteSaver`, a run paused in one server process resumes in another; I tested
this by killing the server mid-pause. A LangGraph Store remembers preferences such as currency across runs.

## Failure modes (honest)
- **Thin skill evidence.** Jooble returns ~270-character snippets. In the Bangalore sample only 72 of 211 postings
  mention any skill, so shares like "SQL 13%" are lower bounds. Skill insights are capped at Medium, skills the LLM
  names must appear in the posting text, and only skills in 5+ postings and 5%+ of them are recommended (in
  the Bangalore software-engineer sample that leaves Python, Java, React, Go and Microservices, after 13 LLM skills
  not found in their postings were dropped). Ambiguous words (Go, Excel, R, PLC) count only in a skills list, so a real
  "experience with Go" in prose can be missed unless the LLM also finds it.
- **Sparse, messy pay.** Only 8% of Bangalore postings (17 of 209, interns excluded) disclose pay, so that band rests
  on 17 points.
  Unstated pay periods are inferred from magnitude, and a "$ 5000 p.a." on an Indian listing is probably a mislabelled
  currency that I convert anyway.
- **Sample, not census.** At most 3 titles × 2 pages per run (budget rules), ranked by Jooble. Recency and
  employer shares inherit Jooble's ranking bias.
- **Crude relevance and dedupe.** A posting is relevant only if its title contains every word of a variant (this misses
  creative titles), and two genuine openings with the same title, company and city collapse into one. Seniority is read from titles
  only: interns are kept out of pay and conflicting levels dropped only when the title says so.
- **Proxy outlook.** The label uses demand-side rules with hand-set thresholds. We see openings, not candidates.
  Market size is estimated from Jooble's own total (loose keyword matches) scaled by the relevant share, so it is
  approximate. Jooble's date is "posted or refreshed", which flatters freshness.
- **Exact-match cache.** "Bangalore" and "Bengaluru" are different requests, so a re-phrased plan misses the
  cache and needs live calls.
- **Free tiers.** Gemini and Groq rate-limit. Fallbacks keep runs alive, but heuristic prose is plainer.

## What's next
1. Fetch full job descriptions (or add a provider that returns them) to make skill counts trustworthy.
2. Add supply-side signals (candidate counts, time-to-fill) so the outlook measures scarcity instead of guessing it.
3. Build an evaluation set: hand-labelled postings for relevance, dedupe and salary parsing, plus regression tests on brief
   fidelity.
4. Normalise locations (geocoding) for relevance, dedupe and cache keys; use a semantic relevance check for edge titles.
5. Move to a Postgres checkpointer and a shared event store for multi-instance deployment, and add auth.
