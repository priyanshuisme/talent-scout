"""Node: write_brief (Step 5). Facts come from stats; the LLM only writes the prose."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.confidence import confidence_for, salary_is_consistent
from app.heuristics import heuristic_narrative
from app.llm import structured_call
from app.models import (
    QA,
    BriefNarrative,
    HiringOutlook,
    Insight,
    MarketBrief,
    Recommendations,
    RunNotes,
)
from app.prompts import BRIEF_SYSTEM, BRIEF_USER
from app.render import to_markdown
from app.salary import format_money
from app.state import ScoutState
from app.stats import NO_EVIDENCE_REASON, MarketStats, pct

TOP_SKILLS_IN_BRIEF = 5
# A skill is only RECOMMENDED for the job description with enough evidence behind it: at least this
# many postings AND this share of all analysed postings (thin snippets make rarer mentions noise).
MIN_SKILL_POSTINGS = 5
MIN_SKILL_SHARE = 0.05


def recommended_skills(st: MarketStats) -> list[str]:
    """Top skills that clear the evidence bar (may be empty: then the brief says there is no clear signal)."""
    n = st.n_relevant or 1
    return [s for s, c in st.top_skills if c >= MIN_SKILL_POSTINGS and c / n >= MIN_SKILL_SHARE][:TOP_SKILLS_IN_BRIEF]


def build_facts(st: MarketStats, role: str, location: str) -> list[dict[str, Any]]:
    """Turn computed stats into numbered fact statements, each with n and confidence.

    These are the ONLY numbers the brief may contain. Confidence is assigned here, by code,
    using the thresholds in confidence.py.
    """
    n = st.n_relevant
    facts: list[dict[str, Any]] = []

    def add(topic: str, statement: str, n_postings: int, confidence: str) -> None:
        facts.append({"id": f"F{len(facts) + 1}", "topic": topic, "statement": statement, "n": n_postings, "confidence": confidence})

    if n == 0:
        add("demand", f"No relevant {role} postings were found in {location}.", 0, "Low")
        return facts

    r = st.recency
    fresh = f"; {r.last_30_days} of {r.n_with_date} dated postings were posted or refreshed in the last 30 days" if r.n_with_date else ""
    market = (f"; the job board reports about {st.est_market_openings} matching openings in total"
              if st.est_market_openings and st.est_market_openings > n else "")
    add("demand", f"{n} relevant {role} postings were found in {location} "
        f"({st.n_duplicates_removed} duplicates removed){fresh}{market}.", n, confidence_for(n))

    sal = st.salary
    if sal.n_disclosed:
        inferred_share = sal.n_period_inferred / sal.n_disclosed
        consistent = salary_is_consistent(sal.median, sal.p25, sal.p75, inferred_share)
        add("compensation",
            f"Median advertised pay is {format_money(sal.median, sal.currency)} per year "
            f"(middle 50%: {sal.band()}), based on {sal.n_disclosed} postings that state pay.",
            sal.n_disclosed, confidence_for(sal.n_disclosed, consistent=consistent))
    else:
        add("compensation", f"None of the {sal.n_postings} postings state usable pay, so no salary band can be given.",
            sal.n_postings, "Low")
    # Denominator = postings considered for pay (interns/trainees excluded), the same one the dashboard uses.
    add("compensation", f"{pct(sal.n_disclosed, sal.n_postings)} of postings ({sal.n_disclosed} of {sal.n_postings}) "
        "disclose usable pay.", sal.n_postings, confidence_for(sal.n_postings))

    if st.top_skills:
        top = ", ".join(f"{s} ({c} postings, {pct(c, n)})" for s, c in st.top_skills[:TOP_SKILLS_IN_BRIEF])
        with_any = st.n_postings_with_skills
        # Evidence = postings that actually name the skill, not all postings: confidence follows the
        # TOP skill's count, and snippets are short, so skills are capped at Medium (see confidence.py).
        add("skills", f"Most requested skills: {top}; {with_any} of {n} postings mention any skill.",
            with_any, confidence_for(st.top_skills[0][1], cap="Medium"))

    if st.top_employers:
        emps = ", ".join(f"{e} ({c})" for e, c in st.top_employers[:3])
        share = (f"; the top 5 employers account for {pct(st.top5_employer_count, st.n_with_company)} of postings"
                 if st.n_with_company else "")
        add("employers", f"Top hiring employers: {emps} across {st.distinct_employers} employers{share}.", n, confidence_for(n))

    if r.n_with_date and r.median_age_days is not None:
        add("recency", f"The median posting was posted or refreshed {r.median_age_days:g} days ago; "
            f"{r.last_7_days} were posted or refreshed in the last 7 days.",
            r.n_with_date, confidence_for(r.n_with_date))

    caveats = []
    if st.n_interns_excluded_from_pay:
        k = st.n_interns_excluded_from_pay
        caveats.append(f"{k} intern or trainee posting{'' if k == 1 else 's'} {'was' if k == 1 else 'were'} "
                       "left out of the pay figures (stipends, not salaries)")
    if sal.n_period_inferred:
        caveats.append(f"the pay period was inferred from the amount for {sal.n_period_inferred} salar{'y' if sal.n_period_inferred == 1 else 'ies'}")
    if sal.n_hourly_or_monthly:
        caveats.append(f"{sal.n_hourly_or_monthly} hourly or monthly rate{'' if sal.n_hourly_or_monthly == 1 else 's'} "
                       f"{'was' if sal.n_hourly_or_monthly == 1 else 'were'} annualised")
    if sal.n_converted:
        caveats.append(f"{sal.n_converted} salar{'y was' if sal.n_converted == 1 else 'ies were'} converted to "
                       f"{sal.currency} at static {sal.fx_date} FX rates")
    if caveats:
        add("data", "Pay data caveat: " + "; ".join(caveats) + ".", sal.n_disclosed or n, confidence_for(sal.n_disclosed or n))
    return facts


_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NUM.findall(text or "")}


def numbers_traceable(text: str, allowed_sources: list[str]) -> bool:
    """True if every number in `text` appears in one of the allowed source strings.

    This is the guard that keeps the LLM from inventing or recomputing figures."""
    allowed: set[str] = set()
    for src in allowed_sources:
        allowed |= _numbers(src)
    return _numbers(text) <= allowed


def write_brief(state: ScoutState) -> dict[str, Any]:
    """Assemble the final MarketBrief (JSON) and its Markdown rendering.

    - Facts (numbers + confidence + n) are built from stats in code.
    - The LLM writes summary / insight sentences / outlook reason via structured output
      (BriefNarrative). Any sentence containing a number not present in its facts is
      replaced by the plain fact statement, so every number traces back to postings.
    - Outlook LABEL comes from the rule in stats.hiring_outlook; the LLM only explains it.
    - Run notes collect questions, answers, assumptions, warnings and data provenance.
    """
    req = state["request"]
    plan = state.get("plan", {})
    st = MarketStats.model_validate(state["stats"])
    outlook = state["outlook"]
    variants = plan.get("title_variants") or [req["role"]]
    # If broadening widened the area, say so: the numbers describe where we actually searched.
    searched = plan.get("location") or req["location"]
    scope = searched if searched.lower() == req["location"].lower() else f"{searched} (widened from {req['location']})"
    facts = build_facts(st, req["role"], scope)
    fact_lines = "\n".join(f"{f['id']} [{f['topic']}, n={f['n']}, confidence={f['confidence']}]: {f['statement']}" for f in facts)

    messages = [
        SystemMessage(BRIEF_SYSTEM),
        HumanMessage(BRIEF_USER.format(role=req["role"], location=scope, outlook=outlook["label"],
                                       signals="; ".join(outlook["signals"]), variants=", ".join(variants), facts=fact_lines)),
    ]
    fallback = heuristic_narrative(req["role"], scope, facts, outlook["label"], outlook["signals"], variants)
    if st.n_relevant == 0:
        # Nothing to analyse: no LLM call, and the brief says plainly that there is no evidence.
        narrative, notes = fallback.model_copy(update={
            "summary": (f"No relevant {req['role']} postings were found in {scope}, so this brief has no market evidence. "
                        "Try a more common job title or a wider area."),
            "outlook_reason": f"Default label only: {NO_EVIDENCE_REASON}.",
        }), []
    else:
        narrative, notes = structured_call(BriefNarrative, messages, task="write_brief")
        if narrative is None:
            narrative = fallback

    all_sources = [f["statement"] for f in facts] + outlook["signals"] + [req["role"], req["location"], scope]
    by_id = {i.fact_id: i.text for i in narrative.insights}
    insights = []
    for f in facts:
        text = by_id.get(f["id"]) or f["statement"]
        if not numbers_traceable(text, [f["statement"]]):
            notes.append(f"write_brief: insight {f['id']} had untraceable numbers; used the computed fact text")
            text = f["statement"]
        insights.append(Insight(text=text, confidence=f["confidence"], n_postings=f["n"], topic=f["topic"]))
    summary = narrative.summary
    if not numbers_traceable(summary, all_sources):
        notes.append("write_brief: summary had untraceable numbers; used the template summary")
        summary = fallback.summary
    reason = narrative.outlook_reason
    if not numbers_traceable(reason, all_sources):
        reason = fallback.outlook_reason
    title = narrative.recommended_title
    if title.lower() not in {v.lower() for v in variants}:
        title = variants[0]

    sal = st.salary
    recs = Recommendations(
        job_title=title,
        salary_band=f"{sal.band()} per year" if sal.band() else None,
        salary_band_basis=(
            f"Middle 50% (25th-75th percentile) of {sal.n_disclosed} disclosed salaries, annualised, in {sal.currency}"
            if sal.n_disclosed else "No usable pay data in the postings"
        ),
        top_skills=recommended_skills(st),
        top_skills_basis=(
            f"Skills named in at least {MIN_SKILL_POSTINGS} postings and {MIN_SKILL_SHARE:.0%} of the {st.n_relevant} analysed "
            f"({st.n_postings_with_skills} mention any skill)"
        ),
    )

    qa = state.get("qa_history", [])
    notes_all = list(dict.fromkeys(state.get("llm_notes", []) + notes))
    run_notes = RunNotes(
        questions_asked=[q["question"] for q in qa],
        answers_given=[QA(round=q["round"], question=q["question"], answer=q["answer"] or "(no answer)", vague=q["vague"]) for q in qa],
        postings_analysed=st.n_relevant,
        postings_fetched=st.n_fetched,
        duplicates_removed=st.n_duplicates_removed,
        assumptions=list(dict.fromkeys(state.get("assumptions", []))),
        warnings=list(dict.fromkeys(state.get("warnings", []))),
        data_sources=st.sources,
        demo_data=bool(st.sources.get("fixture")),
        live_api_calls=state.get("live_calls_used", 0),
        broaden_retries=state.get("broaden_retries", 0),
        retries_exhausted=state.get("retries_exhausted", False),
        plan_edited_by_user=state.get("plan_edited", False),
        analysis_batches=outlook.get("n_batches", 0),
        llm_fallbacks=notes_all,  # every LLM note is a retry, failure, fallback or correction
    )
    brief = MarketBrief(
        role=req["role"],
        location=req["location"],
        generated_at=datetime.now(timezone.utc),
        summary=summary,
        insights=insights,
        recommendations=recs,
        hiring_outlook=HiringOutlook(label=outlook["label"], reason=reason, confidence=confidence_for(st.n_relevant)),
        run_notes=run_notes,
        evidence={"stats": st.model_dump(mode="json"), "outlook_signals": outlook["signals"], "plan": plan, "facts": facts},
    )
    return {"brief": brief.model_dump(mode="json"), "brief_markdown": to_markdown(brief), "llm_notes": notes}
