"""The graph's typed state: one ScoutState per run (per thread_id), saved by the checkpointer
after every node, which is what makes pause/resume possible.

Values are plain JSON-friendly dicts/lists (Pydantic models are `.model_dump()`-ed before
being stored) so ANY checkpointer (MemorySaver, SqliteSaver, Postgres...) can persist them.

Fields annotated with `operator.add` are APPEND-ONLY: a node returns only its new items and
LangGraph concatenates them. That is required for `batch_results`, because several
`analyse_batch` branches (Send API) write to it in parallel in the same step.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class ScoutState(TypedDict, total=False):
    # ---- Step 1: intake --------------------------------------------------------------
    raw_request: str  # free text as typed by the user, e.g. "Engineer, Texas" (optional)
    request: dict[str, Any]  # HiringRequest: role, location, seniority, work_mode, currency, country
    user_id: str  # key for long-term memory (preferences Store namespace)
    preferences: dict[str, Any]  # remembered prefs loaded from the Store (currency, country)

    # ---- Step 2: clarify (human-in-the-loop pause #1) --------------------------------
    clarity: dict[str, Any]  # latest ClarityCheck: is_clear, reason, questions, resolved_*
    clarification_round: int  # how many times we have paused to ask (capped at MAX_CLARIFY_ROUNDS)
    qa_history: Annotated[list[dict[str, Any]], operator.add]  # QA items: round, question, answer, vague

    # ---- Step 3: plan + approval (human-in-the-loop pause #2) + fetch ----------------
    plan: dict[str, Any]  # SearchPlan currently in force (after user edits / broadening)
    original_variants: list[str]  # title variants of the approved plan (relevance keeps using them)
    plan_edited: bool  # True if the user changed the plan at the approval pause
    cancelled: bool  # True if the user cancelled at a pause (or rejected the plan): the run ends, nothing fetched
    postings: list[dict[str, Any]]  # unique Posting dicts fetched so far (deduped across retries)
    n_fetched: int  # distinct postings (by id) returned by the tool, before dedupe (all rounds)
    n_duplicates_removed: int  # syndicated duplicates dropped: same title+company+location, different id
    relevant_ids: list[str]  # ids of postings that pass the relevance + date filter
    broaden_retries: int  # how many times broaden_search ran (max MAX_BROADEN_RETRIES)
    needs_more: bool  # fetch_postings verdict: too few relevant postings AND retries left
    retries_exhausted: bool  # still too few postings after the last allowed broaden
    live_calls_used: int  # live jobs-API calls made in THIS run (per-run cap)
    market_total: int | None  # job board's own count of matching postings (latest search), for the outlook

    # ---- Step 4: analyse (parallel batches via Send, then reduce) --------------------
    batch_results: Annotated[list[dict[str, Any]], operator.add]  # one item per analyse_batch branch
    stats: dict[str, Any]  # MarketStats computed in Python by merge_analysis
    outlook: dict[str, Any]  # rule-based label + the signals that produced it

    # ---- Step 5: brief ----------------------------------------------------------------
    brief: dict[str, Any]  # MarketBrief (JSON)
    brief_markdown: str  # the same brief rendered as Markdown

    # ---- Run notes (accumulated by every node) -----------------------------------------
    assumptions: Annotated[list[str], operator.add]  # assumptions made instead of asking
    warnings: Annotated[list[str], operator.add]  # degraded data, retries exhausted, fallbacks
    events: Annotated[list[str], operator.add]  # provider/cache/budget trail from the jobs tool
    llm_notes: Annotated[list[str], operator.add]  # LLM retries / fallbacks used


class BatchInput(TypedDict):
    """Private input for one `analyse_batch` branch, sent with `Send("analyse_batch", ...)`."""

    batch_id: int  # 0-based index, used to merge results in a stable order
    n_batches: int  # total branches in this fan-out
    role: str  # resolved role, gives the LLM context for skill extraction
    postings: list[dict[str, Any]]  # the slice of relevant postings this branch analyses
