"""Deterministic fallbacks used when no LLM is available or every LLM call failed.

They keep the agent useful offline and make the graph testable without network access.
Each function mirrors one LLM responsibility and returns the SAME Pydantic schema, so the
nodes do not care which path produced the result.
"""

from __future__ import annotations

import re

from app.geo import country_for_location, is_broad_location, state_for_city
from app.models import BriefNarrative, ClarifyingQuestion, ClarityCheck, InsightText, SearchPlan

# Single-word roles that span several very different jobs.
AMBIGUOUS_ROLES: dict[str, list[str]] = {
    "engineer": ["Software", "Civil", "Mechanical", "Electrical"],
    "developer": ["Backend", "Frontend", "Full Stack", "Mobile"],
    "analyst": ["Data", "Business", "Financial"],
    "manager": ["Product", "Project", "Marketing", "Sales"],
    "designer": ["Product (UX/UI)", "Graphic", "Interior"],
    "consultant": ["Management", "IT", "Sales"],
    "technician": ["IT Support", "Maintenance", "Lab"],
    "specialist": ["Marketing", "HR", "IT"],
    "associate": ["Sales", "Warehouse", "Research"],
}

VAGUE_ANSWERS = re.compile(
    r"^\s*(|any|anything|whatever|not sure|unsure|idk|i don'?t know|dunno|no idea|doesn'?t matter|"
    r"no preference|all|either|both|you decide|up to you|\?+|n/?a|none|skip)\s*[.!]*\s*$",
    re.I,
)
WHOLE_AREA = re.compile(r"\b(whole|entire|all( of)?|statewide|state[- ]wide|anywhere|across)\b", re.I)

# Common synonyms used by employers for the same job (plan + broaden fallbacks).
TITLE_SYNONYMS: dict[str, list[str]] = {
    "data analyst": ["Business Data Analyst", "BI Analyst"],
    "software engineer": ["Software Developer", "Backend Engineer"],
    "product manager": ["Technical Product Manager", "Product Owner"],
    "marketing manager": ["Digital Marketing Manager", "Growth Marketing Manager"],
    "warehouse associate": ["Warehouse Worker", "Warehouse Operative"],
    "civil engineer": ["Civil Design Engineer", "Site Engineer"],
    "mechanical engineer": ["Mechanical Design Engineer", "Design Engineer"],
    "data scientist": ["Machine Learning Engineer", "Applied Scientist"],
}


REJECT_WORDS = {"no", "n", "reject", "rejected", "cancel", "cancelled", "stop", "abort"}


def is_cancel(decision: object) -> bool:
    """Resume value that means "stop this run": {"cancel": true}, {"approved": false}, False or "no"/"reject"/"cancel"."""
    if decision is False:
        return True
    if isinstance(decision, dict):
        return decision.get("cancel") is True or decision.get("approved") is False
    if isinstance(decision, str):
        return decision.strip().lower() in REJECT_WORDS
    return False


def is_vague(answer: str) -> bool:
    """True for empty / non-committal answers to a clarifying question."""
    return bool(VAGUE_ANSWERS.match(answer or ""))


def _role_is_ambiguous(role: str) -> str | None:
    words = role.lower().split()
    if len(words) == 1 and words[0].rstrip("s") in AMBIGUOUS_ROLES:
        return words[0].rstrip("s")
    return None


def resolve_role_answer(family: str, answer: str) -> str | None:
    """Turn an answer to 'which kind of <family>?' into a job title, or None if unusable.

    'Software' / 'software engineer' / 'Software engineer in Austin' -> 'Software Engineer'.
    Vague answers and location-like answers ('all of Texas') return None."""
    ans = answer.strip()
    if is_vague(ans) or WHOLE_AREA.search(ans):
        return None
    low = ans.lower()
    for option in AMBIGUOUS_ROLES[family]:
        if option.split()[0].lower() in low:
            return f"{option} {family.title()}"
    head = re.split(r"\s+(?:in|at|near)\s+|,", ans, maxsplit=1, flags=re.I)[0].strip()
    if not head or len(head.split()) > 4:
        return None
    return head.title() if family in head.lower() else f"{head.title()} {family.title()}"


def resolve_location_answer(region: str, answer: str) -> tuple[str | None, bool]:
    """Answer to 'all of <region> or a city?' -> (location, is_whole_region); (None, False) if vague."""
    ans = answer.strip()
    if is_vague(ans):
        return None, False
    for city in _cities_for(region):
        if city.lower() in ans.lower():
            return f"{city}, {region}", False
    if WHOLE_AREA.search(ans) or ans.lower() == region.lower():
        return region, True
    m = re.search(r"\b(?:in|at|near)\s+(.+)$", ans, re.I)
    city = (m.group(1) if m else ans).strip(" .")
    if len(city.split()) > 4:
        return None, False
    return (city if "," in city else f"{city.title()}, {region}"), False


def heuristic_clarity(
    role: str,
    location: str,
    qa: list[dict],
    seniority: str | None = None,
    fallback_location: str = "United States",
    final: bool = False,
) -> ClarityCheck:
    """Rule-based clarity check that also folds in answers already given.

    Vague answers lead to the question being asked again, unless `final=True` (the
    clarification cap was reached): then the most common interpretation is assumed and
    recorded. `fallback_location` (from the remembered preferred country) is used when the
    location is missing and never supplied."""
    resolved_role, resolved_loc = role.strip(), location.strip()
    assumptions: list[str] = []
    answered: dict[str, str] = {}
    for item in qa:  # latest answer per question id wins
        answered[item.get("question_id", "")] = item.get("answer", "")

    role_family = _role_is_ambiguous(resolved_role)
    if role_family and "role_discipline" in answered:
        title = resolve_role_answer(role_family, answered["role_discipline"])
        if title:
            resolved_role, role_family = title, None
        elif final:
            resolved_role = f"{AMBIGUOUS_ROLES[role_family][0]} {role_family.title()}"
            assumptions.append(f"'{role}' stayed ambiguous after clarification; assumed {resolved_role} (most common).")
            role_family = None
    elif role_family and final:
        resolved_role = f"{AMBIGUOUS_ROLES[role_family][0]} {role_family.title()}"
        assumptions.append(f"'{role}' is ambiguous; assumed {resolved_role} (most common).")
        role_family = None

    loc_broad = bool(resolved_loc) and is_broad_location(resolved_loc)
    if loc_broad and "location_scope" in answered:
        loc, whole = resolve_location_answer(resolved_loc, answered["location_scope"])
        if loc:
            if whole:
                assumptions.append(f"Searching all of {resolved_loc} (not a single city), as requested.")
            resolved_loc, loc_broad = loc, False
        elif final:
            assumptions.append(f"Location scope stayed unclear; searched all of {resolved_loc}.")
            loc_broad = False
    elif loc_broad and final:
        assumptions.append(f"Searched all of {resolved_loc}.")
        loc_broad = False
    if not resolved_loc and ("location" in answered or final):
        ans = answered.get("location", "").strip()
        if ans and not is_vague(ans):
            resolved_loc = ans
        elif final:
            resolved_loc = fallback_location
            assumptions.append(f"No location given; searched nationwide in {fallback_location}.")

    questions: list[ClarifyingQuestion] = []
    if role_family:
        opts = AMBIGUOUS_ROLES[role_family]
        questions.append(
            ClarifyingQuestion(
                id="role_discipline",
                question=f"'{role}' covers several different jobs. Which kind of {role_family} do you mean?",
                why="Pay and skills differ a lot between disciplines.",
                options=[f"{o} {role_family.title()}" for o in opts],
            )
        )
    if loc_broad:
        questions.append(
            ClarifyingQuestion(
                id="location_scope",
                question=f"Do you want all of {resolved_loc}, or a specific city?",
                why="Large regions contain several distinct job markets.",
                options=[f"All of {resolved_loc}"] + _cities_for(resolved_loc),
            )
        )
    if not resolved_loc:
        questions.append(
            ClarifyingQuestion(id="location", question="Which city or country should I look at?", why="Location is required.")
        )
    is_clear = not questions
    return ClarityCheck(
        is_clear=is_clear,
        reason="Role and location are specific enough." if is_clear else "The role and/or location is too broad.",
        questions=questions,
        resolved_role=resolved_role,
        resolved_location=resolved_loc,
        resolved_seniority=seniority,
        assumptions=assumptions,
    )


def _cities_for(location: str) -> list[str]:
    loc = location.lower()
    if "texas" in loc or loc == "tx":
        return ["Houston", "Dallas", "Austin"]
    if "california" in loc:
        return ["San Francisco", "Los Angeles", "San Diego"]
    if "india" in loc:
        return ["Bangalore", "Mumbai", "Hyderabad"]
    if "karnataka" in loc:
        return ["Bangalore", "Mysore"]
    return []


def heuristic_plan(role: str, location: str, country: str | None, seniority: str | None, max_variants: int) -> SearchPlan:
    """Role + known synonyms (max N variants)."""
    base = role.strip()
    variants = [base] + TITLE_SYNONYMS.get(base.lower(), [])
    if seniority and seniority.lower() not in base.lower() and seniority.lower() not in ("mid", "any"):
        variants = [f"{seniority.title()} {base}"] + variants
    return SearchPlan(
        title_variants=variants[:max_variants],
        location=location,
        country=country or country_for_location(location),
        date_range_days=60,
        target_postings=150,
        pages_per_search=2,
        rationale="Requested title plus common employer synonyms (rule-based plan).",
    )


COUNTRY_DISPLAY = {"IN": "India", "US": "United States", "UK": "United Kingdom"}


def is_generic_title(title: str) -> bool:
    """A one-word family title ('Engineer', 'Manager') would change the job being analysed."""
    return _role_is_ambiguous(title) is not None


def widen_location(location: str, country: str | None) -> str:
    """City -> its state ('Austin' / 'Austin, TX' -> 'Texas'); state -> country; country stays."""
    if not is_broad_location(location):
        state = state_for_city(location)
        if state:
            return state
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if len(parts) > 1:
        return parts[-1]
    if not is_broad_location(location):
        return COUNTRY_DISPLAY.get(country or country_for_location(location) or "", location)
    country = country or country_for_location(location)
    name = COUNTRY_DISPLAY.get(country or "", location)
    return location if location.lower() in (name.lower(), (country or "").lower()) else name


def heuristic_broaden(plan: SearchPlan, retry_no: int, max_variants: int) -> tuple[SearchPlan, str]:
    """Retry 1: widen the location and double the date range.
    Retry 2: drop niche qualifiers from long titles ('Quantum Error Correction Engineer' ->
    'Quantum Engineer') and widen the location once more. Never broadens to a one-word
    family title such as 'Engineer', because that would analyse a different job."""
    days = min(365, plan.date_range_days * 2)
    wider = widen_location(plan.location, plan.country)
    if retry_no == 1 and wider.lower() != plan.location.lower():
        new = plan.model_copy(update={"location": wider, "date_range_days": days})
        return new, f"widened location to '{wider}' and date range to {days} days"
    # Retry 2, or retry 1 when the location cannot be widened (unknown city): generalise titles.
    generic: list[str] = []
    for t in plan.title_variants:
        words = t.split()
        if len(words) > 2:
            generic.append(f"{words[0]} {words[-1]}")  # "Quantum Error Correction Engineer" -> "Quantum Engineer"
            generic.append(" ".join(words[-2:]))  # -> "Correction Engineer"
    known = {v.lower() for v in plan.title_variants}
    extra = [g for g in dict.fromkeys(generic) if g.lower() not in known and not is_generic_title(g)]
    variants = (plan.title_variants[:1] + extra + plan.title_variants[1:])[:max_variants]
    new = plan.model_copy(update={"title_variants": variants, "location": wider, "date_range_days": days})
    what = f"generalised titles to {variants}" if extra else "kept titles (no safe generalisation)"
    where = f"location '{wider}'" if wider.lower() != plan.location.lower() else f"location '{wider}' (cannot be widened)"
    return new, f"{what}, {where}, date range {days} days"


def heuristic_narrative(role: str, location: str, facts: list[dict], outlook: str, signals: list[str], variants: list[str]) -> BriefNarrative:
    """Template prose built only from the fact statements (so every number is traceable)."""
    lead = facts[0]["statement"] if facts else f"No relevant postings were found for {role} in {location}."
    pay = next((f["statement"] for f in facts if f["topic"] == "compensation"), "Pay data was not available.")
    summary = f"{lead} {pay} The hiring outlook is {outlook.lower()} based on {', '.join(signals[:3])}."
    return BriefNarrative(
        summary=summary,
        insights=[InsightText(fact_id=f["id"], text=f["statement"]) for f in facts],
        outlook_reason=f"{outlook}: {'; '.join(signals)}.",
        recommended_title=variants[0] if variants else role,
    )
