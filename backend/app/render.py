"""Renderers: MarketBrief -> JSON and -> Markdown (what a CSM hands to a client)."""

from __future__ import annotations

from app.models import DEMO_DATA_NOTICE, MarketBrief

OUTLOOK_ICON = {"Favourable": "🟢", "Competitive": "🟠", "Hard to fill": "🔴"}


def to_json(brief: MarketBrief, *, include_evidence: bool = True) -> str:
    """Pretty JSON. `evidence` holds every computed number, for traceability."""
    exclude = None if include_evidence else {"evidence"}
    return brief.model_dump_json(indent=2, exclude=exclude)


def to_markdown(brief: MarketBrief) -> str:
    """Readable Markdown brief."""
    r, o, n = brief.recommendations, brief.hiring_outlook, brief.run_notes
    lines = [
        f"# Talent market brief: {brief.role}, {brief.location}",
        f"_Generated {brief.generated_at:%Y-%m-%d %H:%M} UTC from {n.postings_analysed} relevant postings._",
        "",
    ]
    if n.demo_data:
        lines += [
            f"> ⚠️ **{DEMO_DATA_NOTICE}.** Every number in this brief comes from synthetic fixture postings, "
            "not real job ads. Use it only to see how the agent works.",
            "",
        ]
    lines += [
        "## Summary",
        brief.summary,
        "",
        "## Hiring outlook",
        f"**{OUTLOOK_ICON.get(o.label, '')} {o.label}** (confidence: {o.confidence}): {o.reason}",
        "",
        "## Insights",
        "| # | Insight | Confidence | Postings |",
        "|---|---|---|---|",
    ]
    for i, ins in enumerate(brief.insights, 1):
        lines.append(f"| {i} | {ins.text.replace('|', '/')} | {ins.confidence} | {ins.n_postings} |")
    lines += [
        "",
        "## Recommendations",
        f"- **Job title:** {r.job_title}",
        f"- **Salary band:** {r.salary_band or 'Not enough pay data to recommend a band'}"
        + (f" _({r.salary_band_basis})_" if r.salary_band else ""),
        f"- **Lead the job description with:** "
        + (f"{', '.join(r.top_skills)} _({r.top_skills_basis})_" if r.top_skills
           else f"no clear skill signal in postings{f' _({r.top_skills_basis})_' if r.top_skills_basis else ''}"),
        "",
        "## Run notes",
        f"- Postings fetched: {n.postings_fetched}; duplicates removed: {n.duplicates_removed}; analysed: {n.postings_analysed} "
        f"(in {n.analysis_batches} batch{'es' if n.analysis_batches != 1 else ''})",
        f"- Data sources: {', '.join(f'{k} ({v})' for k, v in n.data_sources.items()) or 'none'}; live API calls: {n.live_api_calls}",
        f"- Search broadened {n.broaden_retries} time(s)" + ("; retries exhausted" if n.retries_exhausted else ""),
    ]
    if n.data_sources.get("adzuna"):  # Adzuna's terms: acknowledge "The Adzuna API" as the source, with a link
        lines.append("- Includes job data from [The Adzuna API](https://www.adzuna.co.uk/)")
    if n.plan_edited_by_user:
        lines.append("- Search plan was edited by the user before fetching")
    if n.answers_given:
        lines.append("- Questions asked and answers given:")
        lines += [f"  - (round {qa.round}) {qa.question} → _{qa.answer}_" + (" (vague)" if qa.vague else "") for qa in n.answers_given]
    else:
        lines.append("- No clarifying questions were needed")
    if n.assumptions:
        lines.append("- Assumptions:")
        lines += [f"  - {a}" for a in n.assumptions]
    if n.warnings:
        lines.append("- Warnings:")
        lines += [f"  - ⚠️ {w}" for w in n.warnings]
    if n.llm_fallbacks:
        lines.append("- LLM retries/fallbacks:")
        lines += [f"  - {x}" for x in n.llm_fallbacks]
    lines += [
        "",
        "_Confidence: High = 30+ consistent postings; Medium = 10-29 or mixed evidence (skills capped at Medium because "
        "only posting snippets are available); Low = under 10 postings, directional only._",
    ]
    return "\n".join(lines) + "\n"
