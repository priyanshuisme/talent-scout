"""Node: fetch_postings (Step 3: tool calling + dedupe + 'enough postings?' verdict)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage

from app.config import get_settings
from app.llm import tool_call_round
from app.models import DEMO_DATA_NOTICE, SearchPlan
from app.prompts import FETCH_SYSTEM, FETCH_USER
from app.state import ScoutState
from app.stats import dedupe, filter_relevant, seniority_conflict
from app.tools.gateway import JobsGateway
from app.tools.jobs_tool import make_search_jobs_tool
from app.tools.providers.base import Posting


FIXTURE_SOURCE = "fixture"  # Posting.source of synthetic fixture postings


def live_unavailable_reasons(events: list[str]) -> str:
    """Why the real provider was not used, from the gateway's event trail
    (e.g. 'jooble: Jooble daily limit reached for IN -> trying next source')."""
    reasons = []
    for e in events:
        name, _, rest = e.partition(": ")
        if name != FIXTURE_SOURCE and rest.endswith("-> trying next source"):
            reasons.append(rest.removesuffix("-> trying next source").strip())
    unique = list(dict.fromkeys(reasons))
    return "; ".join(unique[:2]) if unique else "no live jobs provider configured"


def market_total(done: dict[tuple[str, int], dict[str, Any]]) -> int | None:
    """The job board's own count of matching postings for this search: the largest page-1
    `total_count` among the plan's titles (titles overlap, so summing would double count).
    Real-provider totals win over fixture totals. None if no search reported a total."""
    firsts = [out for (_, page), out in done.items() if page == 1 and not out["degraded"]]
    real = [out for out in firsts if out["provider"] != FIXTURE_SOURCE]
    totals = [out["total_count"] for out in (real or firsts) if out["total_count"]]
    return max(totals) if totals else None


def _within_range(p: Posting, days: int, now: datetime) -> bool:
    if p.posted_at is None:
        return True  # undated postings are kept (and counted as undated in recency stats)
    dt = p.posted_at if p.posted_at.tzinfo else p.posted_at.replace(tzinfo=timezone.utc)
    return dt >= now - timedelta(days=days)


class _Executor:
    """Runs search_jobs calls with the plan's limits enforced, and records everything."""

    def __init__(self, plan: SearchPlan, live_calls_used: int):
        self.plan = plan
        self.gateway = JobsGateway(live_calls_used_this_run=live_calls_used)
        self.tool = make_search_jobs_tool(self.gateway)
        self.allowed = {v.lower(): v for v in plan.title_variants}
        self.done: dict[tuple[str, int], dict[str, Any]] = {}  # (variant, page) -> tool output
        self.events: list[str] = []
        self.notes: list[str] = []

    def run(self, args: dict[str, Any]) -> dict[str, Any] | str:
        """Validate model-chosen args against the plan; return tool output or a rejection."""
        kw = str(args.get("keywords", "")).strip()
        page = int(args.get("page") or 1)
        if kw.lower() not in self.allowed:
            return f"rejected: '{kw}' is not a title variant in the approved plan"
        if page > self.plan.pages_per_search:
            return f"rejected: page {page} exceeds the plan's {self.plan.pages_per_search} page(s)"
        key = (kw.lower(), page)
        if key in self.done:
            return "rejected: already fetched"
        if page >= 2:
            # Enforced in code, not just the prompt: page 2 only once page 1 showed more results exist.
            first = self.done.get((kw.lower(), page - 1))
            if first is None:
                return f"rejected: fetch page {page - 1} of '{kw}' first"
            if first["total_count"] <= len(first["postings"]):
                return f"rejected: page {page - 1} already returned all {first['total_count']} results for '{kw}'"
        loc = str(args.get("location") or "")
        if loc.strip().lower() != self.plan.location.lower():
            self.notes.append(f"fetch_postings: model used location '{loc}', replaced with plan location")
        out = self.tool.invoke(
            {"keywords": self.allowed[kw.lower()], "location": self.plan.location, "country": self.plan.country, "page": page}
        )
        self.done[key] = out
        self.events.extend(out["events"])
        return out

    def run_deterministic(self) -> None:
        """Page 1 of every variant; page 2 only where the total says more exist."""
        for v in self.plan.title_variants:
            first = self.done.get((v.lower(), 1)) or self.run({"keywords": v, "page": 1, "location": self.plan.location})
            if (
                isinstance(first, dict)
                and self.plan.pages_per_search >= 2
                and first["total_count"] > len(first["postings"])
                and (v.lower(), 2) not in self.done
            ):
                self.run({"keywords": v, "page": 2, "location": self.plan.location})


def _summary(out: dict[str, Any] | str) -> str:
    if isinstance(out, str):
        return out
    return json.dumps(
        {"returned": len(out["postings"]), "total_count": out["total_count"], "provider": out["provider"], "degraded": out["degraded"]}
    )


def fetch_postings(state: ScoutState) -> dict[str, Any]:
    """Gather postings with the `search_jobs` tool, dedupe, filter, and judge 'enough?'.

    1. The LLM is bound to `search_jobs` and decides the calls (keywords/location/page) from
       the approved plan, in up to 2 rounds (page 1 first, then page 2 where totals justify it).
       Arguments are validated against the plan; the gateway enforces cache/budget/retries.
    2. Safety net: any plan variant the model skipped, or every variant if no LLM is
       available, is fetched deterministically.
    3. New postings are merged with earlier rounds and deduped (title+company+location).
    4. Relevance = title matches a plan variant AND posted within the plan's date range.
    5. Sets `needs_more` (too few relevant and retries left) for the conditional edge, or
       `retries_exhausted` with a warning when we must continue with thin data.
    """
    s = get_settings()
    plan = SearchPlan.model_validate(state["plan"])
    ex = _Executor(plan, state.get("live_calls_used", 0))

    messages: list[BaseMessage] = [
        SystemMessage(FETCH_SYSTEM.format(max_variants=s.max_title_variants, max_pages=plan.pages_per_search)),
        HumanMessage(FETCH_USER.format(plan=plan.model_dump_json(indent=1))),
    ]
    for _ in range(plan.pages_per_search):  # round 1 = page-1 calls, round 2 = page-2 calls
        ai, notes = tool_call_round([ex.tool], messages, task="fetch_postings")
        ex.notes.extend(notes)
        if ai is None or not ai.tool_calls:
            break
        messages.append(ai)
        for call in ai.tool_calls:
            out = ex.run(call.get("args", {})) if call.get("name") == "search_jobs" else f"rejected: unknown tool {call.get('name')}"
            messages.append(ToolMessage(content=_summary(out), tool_call_id=call.get("id") or "call"))
    skipped = [v for v in plan.title_variants if (v.lower(), 1) not in ex.done]
    if skipped and any(k for k in ex.done):
        ex.notes.append(f"fetch_postings: model skipped {skipped}; fetched them deterministically")
    ex.run_deterministic()

    # The same posting (same id) often comes back for several title variants: that is
    # query overlap, not a duplicate ad, so collapse it first and don't count it.
    existing = [Posting.model_validate(p) for p in state.get("postings", [])]
    seen_ids = {p.id for p in existing}
    new: list[Posting] = []
    for out in ex.done.values():
        for raw in out["postings"]:
            if raw["id"] not in seen_ids:
                seen_ids.add(raw["id"])
                new.append(Posting.model_validate(raw))
    # Never mix synthetic and real data: if the live provider failed for only SOME searches,
    # the fixture fallback filled the gaps with synthetic postings. Mixing them would make the
    # real numbers wrong too, so whenever any real posting exists the fixture ones are dropped.
    combined = existing + new
    n_synthetic = sum(1 for p in combined if p.source == FIXTURE_SOURCE)
    mixed = 0 < n_synthetic < len(combined)
    if mixed:
        combined = [p for p in combined if p.source != FIXTURE_SOURCE]
    # True duplicates: different ids, same title + company + location (syndicated ads).
    unique, removed = dedupe(combined)

    variants = list(dict.fromkeys((state.get("original_variants") or []) + plan.title_variants))
    now = datetime.now(timezone.utc)
    relevant = [p for p in filter_relevant(unique, variants) if _within_range(p, plan.date_range_days, now)]
    # A requested seniority drops titles at the opposite level ("Junior ... Intern" for Senior).
    seniority = (state.get("request") or {}).get("seniority")
    conflicting = [p for p in relevant if seniority_conflict(p, seniority)]
    if conflicting:
        relevant = [p for p in relevant if not seniority_conflict(p, seniority)]

    retries = state.get("broaden_retries", 0)
    too_few = len(relevant) < s.min_relevant_postings
    needs_more = too_few and retries < s.max_broaden_retries
    warnings: list[str] = []
    if too_few and not needs_more:
        warnings.append(
            f"Only {len(relevant)} relevant postings after {retries} broadened search(es) "
            f"(target {s.min_relevant_postings}); the brief is based on limited data."
        )
    degraded = [e for out in ex.done.values() if out["degraded"] for e in out["events"][-1:]]
    warnings.extend(f"Partial results: {e}" for e in degraded)
    why = live_unavailable_reasons(ex.events)
    if mixed:
        warnings.append(
            f"Live API partly unavailable ({why}): {n_synthetic} synthetic fixture postings were dropped "
            "so they are not mixed with real postings; the brief uses real postings only."
        )
    elif unique and all(p.source == FIXTURE_SOURCE for p in unique):
        warnings.append(f"{DEMO_DATA_NOTICE}: every posting is a synthetic fixture, not a real job ad ({why}).")

    assumptions: list[str] = []
    if conflicting:
        assumptions.append(
            f"Left out {len(conflicting)} posting(s) whose title conflicts with the requested seniority "
            f"'{seniority}' (e.g. '{conflicting[0].title}')."
        )

    return {
        "postings": [p.model_dump(mode="json") for p in unique],
        "market_total": market_total(ex.done),
        "assumptions": assumptions,
        "n_fetched": state.get("n_fetched", 0) + len(new),
        "n_duplicates_removed": state.get("n_duplicates_removed", 0) + removed,
        "relevant_ids": [p.id for p in relevant],
        "needs_more": needs_more,
        "retries_exhausted": too_few and not needs_more and retries > 0,
        "live_calls_used": ex.gateway.run_live_calls,
        "events": ex.events,
        "warnings": list(dict.fromkeys(warnings)),
        "llm_notes": ex.notes,
    }
