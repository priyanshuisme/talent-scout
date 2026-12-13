"""The LangGraph StateGraph: nodes, edges and the two routing decisions.

    START -> intake -> check_clarity --(route_clarity)--> clarify -> check_clarity   (pause #1, max 2 rounds)
                                     \\-> plan_search -> approve_plan (pause #2) -> fetch_postings
    clarify / approve_plan --(user cancelled or rejected the plan)--> END
    fetch_postings --(route_after_fetch)--> broaden_search -> fetch_postings          (max 2 retries)
                                        \\-> Send(analyse_batch) x N  (parallel) -> merge_analysis -> write_brief -> END

Routing functions are pure (they only READ state), so they are trivial to unit test.
Nodes compute the facts the routers read (e.g. fetch_postings sets `needs_more`).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.types import Send

from app.checkpoint import make_checkpointer
from app.memory import make_store
from app.nodes.analyse import analyse_batch, dispatch_batches, merge_analysis
from app.nodes.brief import write_brief
from app.nodes.clarity import check_clarity, clarify
from app.nodes.fetch import fetch_postings
from app.nodes.intake import intake
from app.nodes.planning import approve_plan, broaden_search, plan_search
from app.state import ScoutState

NODE_ORDER = [
    "intake", "check_clarity", "clarify", "plan_search", "approve_plan", "fetch_postings",
    "broaden_search", "analyse_batch", "merge_analysis", "write_brief",
]


def route_clarity(state: ScoutState) -> Literal["clarify", "plan_search"]:
    """Decision #1 - is the request clear? Unclear -> pause and ask; clear -> plan.
    (check_clarity already forces 'clear' once the clarification cap is reached.)"""
    return "plan_search" if state["clarity"]["is_clear"] else "clarify"


def route_after_clarify(state: ScoutState) -> Literal["check_clarity", "__end__"]:
    """After pause #1: the user answered -> re-check clarity; the user cancelled -> stop."""
    return END if state.get("cancelled") else "check_clarity"


def route_after_approval(state: ScoutState) -> Literal["fetch_postings", "__end__"]:
    """After pause #2: approved/edited -> fetch; rejected -> stop before any API budget is spent."""
    return END if state.get("cancelled") else "fetch_postings"


def route_after_fetch(state: ScoutState) -> str | list[Send]:
    """Decision #2 - enough relevant postings?
    Too few and retries left -> broaden_search; otherwise fan out to parallel analysis
    (if retries ran out, fetch_postings already recorded the warning)."""
    if state.get("needs_more"):
        return "broaden_search"
    return dispatch_batches(state)


def build_graph(checkpointer: BaseCheckpointSaver | None = None, store: BaseStore | None = None):
    """Wire and compile the graph. Pass checkpointer/store explicitly (tests) or use env config."""
    g = StateGraph(ScoutState)
    g.add_node("intake", intake)
    g.add_node("check_clarity", check_clarity)
    g.add_node("clarify", clarify)
    g.add_node("plan_search", plan_search)
    g.add_node("approve_plan", approve_plan)
    g.add_node("fetch_postings", fetch_postings)
    g.add_node("broaden_search", broaden_search)
    g.add_node("analyse_batch", analyse_batch)
    g.add_node("merge_analysis", merge_analysis)
    g.add_node("write_brief", write_brief)

    g.add_edge(START, "intake")
    g.add_edge("intake", "check_clarity")
    g.add_conditional_edges("check_clarity", route_clarity, ["clarify", "plan_search"])
    g.add_conditional_edges("clarify", route_after_clarify, ["check_clarity", END])  # re-check answers, or cancelled
    g.add_edge("plan_search", "approve_plan")
    g.add_conditional_edges("approve_plan", route_after_approval, ["fetch_postings", END])  # approved, or rejected
    g.add_conditional_edges("fetch_postings", route_after_fetch, ["broaden_search", "analyse_batch"])
    g.add_edge("broaden_search", "fetch_postings")
    g.add_edge("analyse_batch", "merge_analysis")  # waits for ALL parallel branches
    g.add_edge("merge_analysis", "write_brief")
    g.add_edge("write_brief", END)

    return g.compile(
        checkpointer=checkpointer if checkpointer is not None else make_checkpointer(),
        store=store if store is not None else make_store(),
    )


@lru_cache
def get_graph():
    """Process-wide compiled graph (API server / CLI)."""
    return build_graph()
