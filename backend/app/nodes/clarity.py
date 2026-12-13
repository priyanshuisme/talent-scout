"""Nodes: check_clarity and clarify (Step 2, human-in-the-loop pause #1)."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt

from app.config import get_settings
from app.geo import country_for_location, currency_for_country
from app.heuristics import heuristic_clarity, is_cancel, is_vague
from app.llm import structured_call
from app.models import ClarityCheck
from app.prompts import CLARITY_SYSTEM, CLARITY_USER
from app.state import ScoutState

COUNTRY_NAME = {"IN": "India", "US": "United States", "UK": "United Kingdom"}


def _apply_resolution(req: dict[str, Any], cc: ClarityCheck) -> dict[str, Any]:
    """Update the request with the resolved role/location (re-deriving country/currency)."""
    new = {**req, "role": cc.resolved_role or req["role"], "location": cc.resolved_location or req.get("location", "")}
    if cc.resolved_seniority:
        new["seniority"] = cc.resolved_seniority
    country = country_for_location(new["location"]) or req.get("country")
    new["country"] = country
    if req.get("currency_source") == "location":
        new["currency"] = currency_for_country(country) or req.get("currency")
    return new


def check_clarity(state: ScoutState) -> dict[str, Any]:
    """Decide whether the request is specific enough to search (routing decision #1).

    - LLM (structured ClarityCheck) judges ambiguity and folds in any answers given so far.
    - Guardrail: on the first pass, rule-based checks (e.g. a one-word role like "Engineer",
      a whole-state location like "Texas") add their questions even if the LLM said "clear".
    - Cap: after MAX_CLARIFY_ROUNDS pauses we stop asking and proceed with the best
      interpretation, recording the assumptions in run notes.
    - If no LLM is available, the rule-based checker is used on its own.
    """
    s = get_settings()
    req = state["request"]
    rnd = state.get("clarification_round", 0)
    qa = state.get("qa_history", [])
    fallback_loc = COUNTRY_NAME.get(req.get("country") or "", "United States")
    rules = heuristic_clarity(req["role"], req.get("location", ""), qa, req.get("seniority"), fallback_loc)

    qa_text = "\n".join(f"- (round {q['round']}) Q: {q['question']} A: {q['answer']}" for q in qa) or "(none)"
    messages = [
        SystemMessage(CLARITY_SYSTEM),
        HumanMessage(
            CLARITY_USER.format(
                role=req["role"], location=req.get("location") or "(missing)", seniority=req.get("seniority") or "-",
                work_mode=req.get("work_mode") or "-", qa=qa_text, round=rnd + 1, max_rounds=s.max_clarify_rounds,
            )
        ),
    ]
    cc, notes = structured_call(ClarityCheck, messages, task="check_clarity")
    if cc is None:
        cc = rules
    elif rnd == 0 and cc.is_clear and not rules.is_clear:
        cc = cc.model_copy(update={"is_clear": False, "questions": rules.questions, "reason": rules.reason})
    if not cc.is_clear and not cc.questions:  # "unclear" with nothing to ask is useless
        cc = cc.model_copy(update={"is_clear": True, "assumptions": cc.assumptions + [f"Interpreted request as: {cc.reason}"]})

    assumptions: list[str] = []
    if not cc.is_clear and rnd >= s.max_clarify_rounds:
        # Stop asking. The LLM's best interpretation wins if it is specific; otherwise the
        # rules apply 'most common' defaults to whatever is still unanswered or vague.
        final = heuristic_clarity(req["role"], req.get("location", ""), qa, req.get("seniority"), fallback_loc, final=True)
        llm_specific = cc is not rules and heuristic_clarity(cc.resolved_role, cc.resolved_location, [], final=False).is_clear
        res_role = cc.resolved_role if llm_specific else final.resolved_role
        res_loc = cc.resolved_location if llm_specific else final.resolved_location
        cc = cc.model_copy(update={"is_clear": True, "questions": [], "resolved_role": res_role, "resolved_location": res_loc})
        assumptions.extend(final.assumptions if not llm_specific else [])
        assumptions.append(
            f"Stopped asking after {rnd} clarification round(s) with unclear answers; "
            f"proceeding with '{res_role}' in '{res_loc}'."
        )

    update: dict[str, Any] = {"clarity": cc.model_dump(), "llm_notes": notes}
    if cc.is_clear:
        update["request"] = _apply_resolution(req, cc)
        update["assumptions"] = list(dict.fromkeys(cc.assumptions + assumptions))
    return update


def _normalise_answers(raw: Any, questions: list[dict[str, Any]]) -> dict[str, str]:
    """Accept {id: answer}, {"answers": {...}}, [answers in order] or a single string."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {questions[0]["id"]: raw} if len(questions) == 1 else {q["id"]: raw for q in questions}
    if isinstance(raw, dict) and isinstance(raw.get("answers"), (dict, list)):
        raw = raw["answers"]
    if isinstance(raw, list):
        return {q["id"]: str(a) for q, a in zip(questions, raw)}
    if isinstance(raw, dict):
        by_text = {q["question"]: q["id"] for q in questions}
        return {by_text.get(k, k): str(v) for k, v in raw.items()}
    return {}


def clarify(state: ScoutState) -> dict[str, Any]:
    """PAUSE #1: show the user 1-3 questions and wait (interrupt).

    The graph stops here and the checkpointer saves the state. The caller resumes the SAME
    thread with `Command(resume=<answers>)`; `interrupt()` then returns those answers and the
    node finishes. Code before `interrupt()` re-runs on resume, so it has no side effects.
    Unanswered questions are recorded as vague answers. Resuming with {"cancel": true} ends the
    run instead (route_after_clarify -> END).
    """
    questions = state["clarity"]["questions"]
    rnd = state.get("clarification_round", 0) + 1
    raw = interrupt(
        {
            "type": "clarify",
            "round": rnd,
            "max_rounds": get_settings().max_clarify_rounds,
            "reason": state["clarity"].get("reason", ""),
            "questions": questions,
        }
    )
    if is_cancel(raw):
        return {"cancelled": True, "warnings": ["Run cancelled by the user at the clarifying questions."]}
    answers = _normalise_answers(raw, questions)
    qa = [
        {
            "round": rnd,
            "question_id": q["id"],
            "question": q["question"],
            "answer": (ans := answers.get(q["id"], "").strip()),
            "vague": is_vague(ans),
        }
        for q in questions
    ]
    return {"qa_history": qa, "clarification_round": rnd}
