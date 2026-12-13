"""Pydantic schemas: the request, every LLM structured output, and the final brief.

LLM outputs are produced with `with_structured_output(<Model>)`, never parsed from text.
Field descriptions double as instructions to the model, so they are written carefully.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import get_settings

OutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]
ConfidenceLabel = Literal["High", "Medium", "Low"]

# Exact wording shown in the brief, its run notes and the UI whenever synthetic fixture data is used,
# so demo data can never pass as real postings.
DEMO_DATA_NOTICE = "Demo data, live API unavailable"


# ------------------------------------------------------------------ input
class HiringRequest(BaseModel):
    """What the user asked for (Step 1: intake)."""

    role: str = Field(description="Job title as given, e.g. 'Data Analyst'")
    location: str = Field(default="", description="City, state or country, e.g. 'Bangalore'")
    seniority: str | None = Field(default=None, description="e.g. junior, mid, senior")
    work_mode: Literal["remote", "onsite", "hybrid"] | None = None
    currency: str | None = Field(default=None, description="ISO code for reporting pay, e.g. INR")
    country: str | None = Field(default=None, description="ISO-2 country code, resolved in intake")
    currency_source: Literal["explicit", "remembered", "location"] | None = Field(
        default=None, description="Where the reporting currency came from (set in intake)"
    )


# ------------------------------------------------------------------ clarity (Step 2)
class ClarifyingQuestion(BaseModel):
    id: str = Field(description="Short slug, e.g. 'role_discipline' or 'location_scope'")
    question: str = Field(description="One targeted question for the user")
    why: str = Field(default="", description="Why the answer changes the search")
    options: list[str] = Field(default_factory=list, description="2-4 suggested answers, optional")


class ClarityCheck(BaseModel):
    """LLM verdict on whether the request is specific enough to search."""

    is_clear: bool = Field(description="True if role AND location are specific enough to search well")
    reason: str = Field(description="One sentence explaining the verdict")
    questions: list[ClarifyingQuestion] = Field(
        default_factory=list, description="1-3 targeted questions when not clear; empty when clear"
    )
    resolved_role: str = Field(description="Best specific job title given everything known so far")
    resolved_location: str = Field(description="Best location given everything known so far")
    resolved_seniority: str | None = Field(default=None, description="Seniority if stated or answered")
    assumptions: list[str] = Field(
        default_factory=list,
        description="Only interpretations you had to make (e.g. 'Engineer = software'); empty if the user was explicit",
    )

    @field_validator("questions")
    @classmethod
    def _max_three(cls, v: list[ClarifyingQuestion]) -> list[ClarifyingQuestion]:
        return v[:3]


# ------------------------------------------------------------------ plan (Step 3)
class SearchPlan(BaseModel):
    """The search the agent proposes; the user approves or edits it (second pause)."""

    title_variants: list[str] = Field(description="1-3 job titles to search, most common first")
    location: str = Field(description="Location string to send to the jobs API")
    country: str | None = Field(default=None, description="ISO-2 country code")
    date_range_days: int = Field(default=60, ge=7, le=365, description="Only analyse postings newer than this")
    target_postings: int = Field(default=150, ge=10, le=600, description="Roughly how many postings we aim for")
    pages_per_search: int = Field(default=2, ge=1, le=2, description="Result pages per title variant (max 2)")
    rationale: str = Field(default="", description="One sentence on why these variants")

    @field_validator("title_variants")
    @classmethod
    def _clean_variants(cls, v: list[str]) -> list[str]:
        seen, out = set(), []
        for t in v:
            t = " ".join(str(t).split())
            if t and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
        if not out:
            raise ValueError("at least one title variant is required")
        return out[: get_settings().max_title_variants]


# ------------------------------------------------------------------ analysis (Step 4)
class PostingSkills(BaseModel):
    posting_id: str
    skills: list[str] = Field(description="Skills/tools explicitly mentioned in THIS posting, canonical names")


class SkillExtraction(BaseModel):
    """Per-posting skills for one batch. Counting happens in Python (skills.py)."""

    items: list[PostingSkills] = Field(default_factory=list)


# ------------------------------------------------------------------ brief (Step 5)
class InsightText(BaseModel):
    fact_id: str = Field(description="The id of the fact this insight is based on")
    text: str = Field(description="One-sentence insight for a client; only numbers that appear in the fact")


class BriefNarrative(BaseModel):
    """The ONLY prose the LLM writes for the brief. Numbers are injected from stats."""

    summary: str = Field(description="2-3 sentences on the market for this role and location")
    insights: list[InsightText] = Field(description="One insight per provided fact, in the same order")
    outlook_reason: str = Field(description="One line explaining the given hiring outlook label")
    recommended_title: str = Field(description="Job title to advertise, chosen from the searched variants")


class Insight(BaseModel):
    text: str
    confidence: ConfidenceLabel
    n_postings: int = Field(description="Number of postings behind this insight")
    topic: str = Field(description="demand | compensation | skills | employers | recency | data")


class Recommendations(BaseModel):
    job_title: str
    salary_band: str | None = Field(description="Middle 50% of annual pay, or None if no pay data")
    salary_band_basis: str = Field(default="", description="How the band was computed")
    top_skills: list[str] = Field(default_factory=list, description="Skills to lead the job description with")
    top_skills_basis: str = Field(default="", description="Which skills qualified, and why (evidence threshold)")


class HiringOutlook(BaseModel):
    label: OutlookLabel
    reason: str
    confidence: ConfidenceLabel = Field(
        default="Medium", description="How much evidence is behind the label (Low with under 10 postings, or none)"
    )


class QA(BaseModel):
    round: int
    question: str
    answer: str
    vague: bool = False


class RunNotes(BaseModel):
    questions_asked: list[str] = Field(default_factory=list)
    answers_given: list[QA] = Field(default_factory=list)
    postings_analysed: int = 0
    postings_fetched: int = 0
    duplicates_removed: int = 0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data_sources: dict[str, int] = Field(default_factory=dict)
    demo_data: bool = Field(
        default=False, description="True if the analysed postings are synthetic fixtures (live API unavailable)"
    )
    live_api_calls: int = 0
    broaden_retries: int = 0
    retries_exhausted: bool = False
    plan_edited_by_user: bool = False
    analysis_batches: int = 0
    llm_fallbacks: list[str] = Field(default_factory=list)


class MarketBrief(BaseModel):
    """Final output (Step 5). Rendered to JSON and Markdown by render.py."""

    role: str
    location: str
    generated_at: datetime
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
    evidence: dict = Field(default_factory=dict, description="The computed stats behind every number")
