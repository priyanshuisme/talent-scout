"""Nodes: plan_search, approve_plan (pause #2) and broaden_search."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt
from pydantic import ValidationError

from app.config import get_settings
from app.geo import country_for_location
from app.heuristics import heuristic_broaden, heuristic_plan, is_cancel, is_generic_title
from app.llm import structured_call
from app.models import SearchPlan
from app.prompts import BROADEN_SYSTEM, BROADEN_USER, PLAN_SYSTEM, PLAN_USER
from app.state import ScoutState


def clamp_plan(plan: SearchPlan, fallback_location: str, fallback_country: str | None) -> SearchPlan:
    """Enforce the per-run budget limits in code, whatever the LLM or the user proposed."""
    s = get_settings()
    location = plan.location.strip() or fallback_location
    return plan.model_copy(
        update={
            "title_variants": plan.title_variants[: s.max_title_variants],
            "pages_per_search": min(plan.pages_per_search, s.max_pages_per_search),
            "location": location,
            "country": (plan.country or country_for_location(location) or fallback_country or "").upper() or None,
        }
    )


def plan_search(state: ScoutState) -> dict[str, Any]:
    """Draft the search plan: title variants, location, date range, target count.

    The LLM proposes variants employers actually use; limits (max 3 variants, max 2 pages)
    are enforced by `clamp_plan`. Falls back to a rule-based plan if no LLM is available.
    """
    s = get_settings()
    req = state["request"]
    messages = [
        SystemMessage(PLAN_SYSTEM.format(max_variants=s.max_title_variants)),
        HumanMessage(
            PLAN_USER.format(
                role=req["role"], location=req["location"], country=req.get("country") or "?",
                seniority=req.get("seniority") or "-", work_mode=req.get("work_mode") or "-",
                assumptions="; ".join(state.get("assumptions", [])) or "none",
            )
        ),
    ]
    plan, notes = structured_call(SearchPlan, messages, task="plan_search")
    if plan is None:
        plan = heuristic_plan(req["role"], req["location"], req.get("country"), req.get("seniority"), s.max_title_variants)
    plan = clamp_plan(plan, req["location"], req.get("country"))
    return {"plan": plan.model_dump(), "llm_notes": notes}


def approve_plan(state: ScoutState) -> dict[str, Any]:
    """PAUSE #2: the user approves the plan or edits it before any API budget is spent.

    Resume values accepted (via `Command(resume=...)`):
      True / "yes" / {"approved": true}            -> keep the plan
      {"plan": {...partial or full plan...}}       -> merge edits, validate, clamp to limits
      {...plan fields...} or a JSON string of them -> same as above
      False / "no" / "reject" / {"approved": false} / {"cancel": true} -> REJECT: the run ends here
    Invalid edits are rejected (the proposed plan is kept) and a warning is recorded.
    """
    plan = state["plan"]
    s = get_settings()
    decision = interrupt(
        {
            "type": "approve_plan",
            "plan": plan,
            "limits": {"max_title_variants": s.max_title_variants, "max_pages_per_search": s.max_pages_per_search},
        }
    )
    if isinstance(decision, str) and decision.strip().startswith("{"):
        try:
            decision = json.loads(decision)
        except ValueError:
            pass
    if is_cancel(decision):
        # Rejected: end the run before any API budget is spent (route_after_approval -> END).
        return {"cancelled": True, "warnings": ["Search plan rejected by the user; nothing was fetched."]}

    edits: dict[str, Any] = {}
    if isinstance(decision, dict):
        edits = decision.get("plan") if isinstance(decision.get("plan"), dict) else {
            k: v for k, v in decision.items() if k in SearchPlan.model_fields
        }

    warnings: list[str] = []
    final = SearchPlan.model_validate(plan)
    edited = False
    if edits:
        try:
            candidate = SearchPlan.model_validate({**plan, **edits})
            req = state["request"]
            candidate = clamp_plan(candidate, req["location"], req.get("country"))
            edited = candidate.model_dump() != final.model_dump()
            final = candidate
        except ValidationError as exc:
            warnings.append(f"Plan edit rejected (invalid: {exc.errors()[0]['msg']}); used the proposed plan.")
    return {
        "plan": final.model_dump(),
        "original_variants": final.title_variants,
        "plan_edited": edited,
        "warnings": warnings,
        "assumptions": [f"Search plan edited by user: {final.title_variants} in {final.location}."] if edited else [],
    }


def broaden_search(state: ScoutState) -> dict[str, Any]:
    """Too few relevant postings: propose a broader plan (retry n of MAX_BROADEN_RETRIES).

    Retry 1 widens location/date range; retry 2 generalises titles. The LLM proposes, the
    code clamps; a rule-based broadening is used if the LLM is unavailable or returns the
    same plan. The change is recorded in run notes.
    """
    s = get_settings()
    retry = state.get("broaden_retries", 0) + 1
    current = SearchPlan.model_validate(state["plan"])
    messages = [
        SystemMessage(BROADEN_SYSTEM.format(retry=retry, max_retries=s.max_broaden_retries, max_variants=s.max_title_variants)),
        HumanMessage(
            BROADEN_USER.format(
                plan=current.model_dump_json(indent=1), n_relevant=len(state.get("relevant_ids", [])),
                min_relevant=s.min_relevant_postings,
            )
        ),
    ]
    proposed, notes = structured_call(SearchPlan, messages, task="broaden_search")
    if proposed is not None:
        # Guard: never broaden to a one-word family title ("Engineer") - that is a different job.
        safe = [t for t in proposed.title_variants if not is_generic_title(t) or is_generic_title(state["request"]["role"])]
        proposed = proposed.model_copy(update={"title_variants": safe}) if safe else None
    if proposed is not None:
        proposed = clamp_plan(proposed, current.location, current.country)
        desc = f"LLM broadened plan to {proposed.title_variants} in {proposed.location}, {proposed.date_range_days} days"
    if proposed is None or proposed.model_dump() == current.model_dump():
        proposed, desc = heuristic_broaden(current, retry, s.max_title_variants)
    # Same titles and location = the same searches again (only the date filter changed): don't spend
    # more retries on it. Using up the retries makes fetch_postings continue with what it has.
    same_search = (proposed.location.lower() == current.location.lower()
                   and [t.lower() for t in proposed.title_variants] == [t.lower() for t in current.title_variants])
    if same_search:
        retry = s.max_broaden_retries
        desc += "; no wider search is possible, so no further retries"
    return {
        "plan": proposed.model_dump(),
        "broaden_retries": retry,
        "assumptions": [f"Broadened search (retry {state.get('broaden_retries', 0) + 1}/{s.max_broaden_retries}): {desc}."],
        "llm_notes": notes,
    }
