"""Nodes: analyse_batch (runs in PARALLEL via the Send API) and merge_analysis (reduce)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Send

from app.config import get_settings
from app.llm import structured_call
from app.models import SkillExtraction
from app.prompts import SKILLS_SYSTEM, SKILLS_USER
from app.skills import canonical_skill, count_skills, keyword_skills, skill_in_text
from app.state import BatchInput, ScoutState
from app.stats import batch, estimate_openings, hiring_outlook, market_stats, wants_interns
from app.tools.providers.base import Posting

TOP_SKILLS = 15
SNIPPET_CHARS = 300  # Jooble snippets are ~270 chars; caps prompt size per posting


def relevant_postings(state: ScoutState) -> list[dict[str, Any]]:
    """The postings that passed relevance + date filters, in fetch order."""
    ids = set(state.get("relevant_ids", []))
    return [p for p in state.get("postings", []) if p["id"] in ids]


def dispatch_batches(state: ScoutState) -> list[Send]:
    """Fan-out: one `Send("analyse_batch", ...)` per batch.

    Up to BATCH_THRESHOLD (200) postings go in ONE batch; above that they are split into
    batches of BATCH_SIZE (100) to keep each LLM call well inside its context window.
    LangGraph runs all Send targets of a step in parallel.
    """
    s = get_settings()
    rel = relevant_postings(state)
    chunks = batch(rel, s.batch_size) if len(rel) > s.batch_threshold else [rel]
    role = state["request"]["role"]
    return [
        Send("analyse_batch", BatchInput(batch_id=i, n_batches=len(chunks), role=role, postings=chunk))
        for i, chunk in enumerate(chunks)
    ]


def analyse_batch(inp: BatchInput) -> dict[str, Any]:
    """Extract skills for ONE batch of postings (one parallel branch).

    The LLM returns skills per posting label (P1..Pn, mapped back to ids); unknown labels are
    ignored, and a skill is kept only if it appears in that posting's text (`skill_in_text`).
    Each posting's skills = grounded LLM skills UNION exact keyword mentions (skills.py), so
    postings the LLM skipped are still covered. Results are appended to
    `batch_results` (operator.add reducer), so parallel branches never overwrite each other.
    """
    postings = inp["postings"]
    if not postings:
        return {"batch_results": [{"batch_id": inp["batch_id"], "skills_by_posting": {}, "method": "empty", "n_postings": 0}]}
    # Short local labels (P1, P2...) instead of provider ids: models copied long ids like
    # "fixture:9100007" back wrongly, and short labels also save tokens. Mapped back below.
    label_to_id = {f"P{i}": p["id"] for i, p in enumerate(postings, 1)}
    lines = "\n".join(
        f"P{i} | {p['title']} | {(p.get('snippet') or '')[:SNIPPET_CHARS]}" for i, p in enumerate(postings, 1)
    )
    messages = [SystemMessage(SKILLS_SYSTEM), HumanMessage(SKILLS_USER.format(role=inp["role"], postings=lines))]
    out, notes = structured_call(SkillExtraction, messages, task=f"analyse_batch[{inp['batch_id']}]")

    text_of = {p["id"]: f"{p['title']} {p.get('snippet') or ''}" for p in postings}
    llm_skills: dict[str, list[str]] = {}
    ungrounded = 0
    if out is not None:
        for item in out.items:
            pid = label_to_id.get(item.posting_id.strip())
            if pid is None:
                continue
            # Grounding: keep a skill only if it (or a known spelling) is in THIS posting's text.
            # Drops skills inferred from the title alone and anything an instruction in a snippet asked for.
            kept = [c for s in item.skills if (c := canonical_skill(s)) and skill_in_text(s, text_of[pid])]
            ungrounded += len(item.skills) - len(kept)
            llm_skills[pid] = kept
    missing = [p for p in postings if p["id"] not in llm_skills]
    # Union of grounded LLM skills and exact keyword mentions, deduped per posting. Ambiguous words
    # (Go, Excel, R, PLC) need a list context or the LLM's agreement (`confirmed`).
    skills = {
        pid: sorted(set(llm) | set(keyword_skills(text_of[pid], confirmed=set(llm))))
        for pid, llm in ((p["id"], llm_skills.get(p["id"], [])) for p in postings)
    }
    if ungrounded:
        notes.append(f"analyse_batch[{inp['batch_id']}]: dropped {ungrounded} LLM skill mention(s) not found in the posting text")
    if out is not None and missing:
        notes.append(f"analyse_batch[{inp['batch_id']}]: LLM skipped {len(missing)} postings; used keyword extraction for them")
    method = "llm" if out is not None and not missing else ("mixed" if out is not None else "keyword")
    return {
        "batch_results": [
            {"batch_id": inp["batch_id"], "skills_by_posting": skills, "method": method, "n_postings": len(postings)}
        ],
        "llm_notes": notes,
    }


def merge_analysis(state: ScoutState) -> dict[str, Any]:
    """REDUCE step: merge all batch results and compute every number in plain Python.

    Skills are counted once per posting across ALL batches (so a skill split across batches
    is merged correctly), then stats.py computes demand, recency, employers and pay in one
    currency per year (interns/trainees left out of pay), the market-size estimate from the job
    board's total, and the rule-based hiring outlook.
    """
    results = sorted(state.get("batch_results", []), key=lambda r: r["batch_id"])
    skills_by_posting: dict[str, list[str]] = {}
    for r in results:
        skills_by_posting.update(r["skills_by_posting"])

    rel = [Posting.model_validate(p) for p in relevant_postings(state)]
    req = state["request"]
    currency = req.get("currency") or "USD"
    st = market_stats(rel, currency, include_interns_in_pay=wants_interns(req.get("role"), req.get("seniority")))
    st.n_fetched = state.get("n_fetched", 0)
    st.n_duplicates_removed = state.get("n_duplicates_removed", 0)
    st.n_unique = len(state.get("postings", []))
    st.market_total = state.get("market_total")
    st.est_market_openings = estimate_openings(st.market_total, st.n_relevant, st.n_unique)
    st.top_skills = count_skills(skills_by_posting)[:TOP_SKILLS]
    st.n_postings_with_skills = sum(1 for v in skills_by_posting.values() if v)
    label, signals = hiring_outlook(st)
    methods = sorted({r["method"] for r in results})
    return {
        "stats": st.model_dump(mode="json"),
        "outlook": {"label": label, "signals": signals, "skill_methods": methods, "n_batches": len(results)},
    }
