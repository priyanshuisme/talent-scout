"""End-to-end graph runs with zero network: fixtures + heuristic or scripted fake LLMs.

Covers: both interrupts and Command(resume=...) on the same thread, the clarification cap,
plan edits, broaden retries, >200 postings in parallel Send batches, long-term memory,
LLM tool calling, and the LLM retry/fallback-model path.
"""

from __future__ import annotations

import uuid

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app import llm
from app.graph import build_graph
from app.models import (
    BriefNarrative,
    ClarifyingQuestion,
    ClarityCheck,
    InsightText,
    MarketBrief,
    SearchPlan,
    SkillExtraction,
)


@pytest.fixture
def graph():
    return build_graph(InMemorySaver(), InMemoryStore())


def cfg():
    return {"configurable": {"thread_id": str(uuid.uuid4())}}


def pause(out):
    return out["__interrupt__"][0].value if "__interrupt__" in out else None


def run_to_end(g, request, config, clarify_answers=(), plan_decision=True):
    """Drive a run through every pause; returns (final_state, list of pause payloads)."""
    answers = list(clarify_answers)
    pauses = []
    out = g.invoke(request, config)
    while (p := pause(out)) is not None:
        pauses.append(p)
        resume = (answers.pop(0) if answers else "") if p["type"] == "clarify" else plan_decision
        out = g.invoke(Command(resume=resume), config)
    return out, pauses


# --------------------------------------------------------------------- heuristic mode
def test_clear_request_skips_clarify_and_batches_over_200(graph):
    out, pauses = run_to_end(graph, {"raw_request": "Data Analyst, Bangalore"}, cfg())
    assert [p["type"] for p in pauses] == ["approve_plan"]  # no clarify pause
    brief = MarketBrief.model_validate(out["brief"])
    assert brief.run_notes.postings_analysed > 200
    assert brief.run_notes.analysis_batches == 3  # parallel Send branches
    assert brief.hiring_outlook.label in ("Favourable", "Competitive", "Hard to fill")
    assert brief.recommendations.salary_band and "₹" in brief.recommendations.salary_band
    assert all(i.confidence in ("High", "Medium", "Low") and i.n_postings >= 0 for i in brief.insights)
    assert brief.run_notes.live_api_calls == 0
    assert "# Talent market brief" in out["brief_markdown"]


def test_ambiguous_request_pauses_and_resumes_on_same_thread(graph):
    config = cfg()
    first = graph.invoke({"raw_request": "Engineer, Texas"}, config)
    p = pause(first)
    assert p["type"] == "clarify" and 1 <= len(p["questions"]) <= 3
    # The paused state is checkpointed on this thread
    snap = graph.get_state(config)
    assert snap.next == ("clarify",)

    second = graph.invoke(Command(resume={"role_discipline": "Civil", "location_scope": "Houston"}), config)
    p2 = pause(second)
    assert p2["type"] == "approve_plan" and p2["plan"]["title_variants"][0] == "Civil Engineer"
    assert p2["plan"]["location"] == "Houston, Texas"

    final = graph.invoke(Command(resume=True), config)
    brief = MarketBrief.model_validate(final["brief"])
    assert brief.role == "Civil Engineer" and len(brief.run_notes.answers_given) == 2
    assert brief.run_notes.questions_asked
    assert graph.get_state(config).next == ()


def test_vague_answers_capped_at_two_rounds(graph):
    out, pauses = run_to_end(graph, {"raw_request": "Engineer, Texas"}, cfg(), clarify_answers=["idk", "whatever"])
    assert [p["type"] for p in pauses] == ["clarify", "clarify", "approve_plan"]
    notes = out["brief"]["run_notes"]
    assert any("Stopped asking after 2" in a for a in notes["assumptions"])
    assert out["brief"]["role"] == "Software Engineer"
    assert all(qa["vague"] for qa in notes["answers_given"])


def test_plan_edit_is_validated_and_clamped(graph):
    edit = {"plan": {"title_variants": ["Data Analyst", "BI Analyst", "Analytics Analyst", "Extra 4th"], "pages_per_search": 1}}
    out, _ = run_to_end(graph, {"raw_request": "Data Analyst, Bangalore"}, cfg(), plan_decision=edit)
    assert out["plan"]["title_variants"] == ["Data Analyst", "BI Analyst", "Analytics Analyst"]  # max 3
    assert out["plan_edited"] is True and out["brief"]["run_notes"]["plan_edited_by_user"] is True


def test_invalid_plan_edit_keeps_proposed_plan(graph):
    out, _ = run_to_end(graph, {"raw_request": "Data Analyst, Bangalore"}, cfg(), plan_decision={"plan": {"title_variants": []}})
    assert out["plan"]["title_variants"][0] == "Data Analyst"
    assert any("Plan edit rejected" in w for w in out["brief"]["run_notes"]["warnings"])


def test_niche_role_broadens_twice_then_continues(graph):
    out, _ = run_to_end(graph, {"raw_request": "Quantum Error Correction Engineer, Pune"}, cfg())
    notes = out["brief"]["run_notes"]
    assert notes["broaden_retries"] == 2 and notes["retries_exhausted"] is True
    assert notes["postings_analysed"] == 3
    assert out["brief"]["recommendations"]["salary_band"] is None  # no salary data at all
    assert all(i["confidence"] == "Low" for i in out["brief"]["insights"])
    assert any("limited data" in w for w in notes["warnings"])


def test_no_postings_at_all_does_not_crash(graph):
    out, _ = run_to_end(graph, {"request": {"role": "Underwater Basket Weaver", "location": "Pune"}}, cfg())
    assert out["brief"]["run_notes"]["postings_analysed"] == 0
    assert "No relevant" in out["brief"]["insights"][0]["text"]


def test_hourly_pay_is_annualised(graph):
    out, _ = run_to_end(graph, {"raw_request": "Warehouse Associate, Dallas"}, cfg())
    sal = out["stats"]["salary"]
    assert sal["currency"] == "USD" and sal["period"] == "year" and sal["n_hourly_or_monthly"] > 0
    assert 30_000 < sal["median"] < 50_000  # ~$18-21/h * 2080


def test_duplicates_removed(graph):
    out, _ = run_to_end(graph, {"raw_request": "Product Manager, Hyderabad"}, cfg())
    assert out["brief"]["run_notes"]["duplicates_removed"] == 34


def test_long_term_memory_applies_currency_across_threads():
    store = InMemoryStore()
    g = build_graph(InMemorySaver(), store)
    run_to_end(g, {"request": {"role": "Data Analyst", "location": "Bangalore", "currency": "usd"}, "user_id": "u1"}, cfg())
    out, _ = run_to_end(g, {"request": {"role": "Marketing Manager", "location": "Mumbai"}, "user_id": "u1"}, cfg())
    assert out["request"]["currency"] == "USD" and out["request"]["currency_source"] == "remembered"
    assert any("remembered preference" in a for a in out["brief"]["run_notes"]["assumptions"])
    other, _ = run_to_end(g, {"request": {"role": "Marketing Manager", "location": "Mumbai"}, "user_id": "u2"}, cfg())
    assert other["request"]["currency"] == "INR"  # another user is unaffected


# --------------------------------------------------------------------- scripted LLMs
class FakeRunnable:
    def __init__(self, fn):
        self.fn = fn

    def invoke(self, messages):
        return self.fn(messages)


class FakeChat:
    """Minimal chat-model stand-in: scripted structured outputs and tool calls."""

    def __init__(self, name, structured=None, tool_rounds=None, fail=False):
        self.name = name
        self.structured = structured or {}  # schema -> callable(messages) -> object
        self.tool_rounds = list(tool_rounds or [])
        self.fail = fail
        self.calls = []

    def with_structured_output(self, schema):
        def run(messages):
            self.calls.append(schema.__name__)
            if self.fail:
                raise ValueError("malformed JSON from model")
            return self.structured[schema](messages)

        return FakeRunnable(run)

    def bind_tools(self, tools):
        def run(messages):
            self.calls.append("tools")
            if self.fail:
                raise RuntimeError("tool calling failed")
            return self.tool_rounds.pop(0) if self.tool_rounds else AIMessage(content="done")

        return FakeRunnable(run)


@pytest.fixture
def reset_llm():
    yield
    llm.set_models_for_testing(None)


def _good_model():
    def clarity(messages):
        text = messages[-1].content
        if "(none)" in text:  # first round: ask
            return ClarityCheck(
                is_clear=False, reason="Engineer is broad", resolved_role="Engineer", resolved_location="Texas",
                questions=[ClarifyingQuestion(id="discipline", question="Which engineering discipline?")],
            )
        return ClarityCheck(is_clear=True, reason="clear", resolved_role="Mechanical Engineer",
                            resolved_location="Houston, Texas", assumptions=["LLM: Houston metro"])

    def plan(messages):
        return SearchPlan(title_variants=["Mechanical Engineer", "Mechanical Design Engineer"], location="Houston, Texas",
                          country="US", rationale="llm plan")

    def skills(messages):
        ids = [line.split(" | ")[0] for line in messages[-1].content.splitlines() if " | " in line]
        return SkillExtraction(items=[{"posting_id": i, "skills": ["SolidWorks", "Autocad", "AutoCAD"]} for i in ids])

    def narrative(messages):
        facts = [line.split(" ")[0] for line in messages[-1].content.split("FACTS:")[1].strip().splitlines()]
        return BriefNarrative(
            summary="Houston has steady demand for mechanical engineers.",
            insights=[InsightText(fact_id=f, text="LLM wording, no numbers." if f != "F1" else "There are 999999 openings!")
                      for f in facts],
            outlook_reason="Demand is moderate.",
            recommended_title="Mechanical Engineer",
        )

    tool_round_1 = AIMessage(content="", tool_calls=[
        {"name": "search_jobs", "args": {"keywords": "Mechanical Engineer", "location": "Houston, Texas", "page": 1}, "id": "c1"},
        {"name": "search_jobs", "args": {"keywords": "Made Up Title", "location": "Houston, Texas", "page": 1}, "id": "c2"},
    ])
    return FakeChat(
        "good",
        structured={ClarityCheck: clarity, SearchPlan: plan, SkillExtraction: skills, BriefNarrative: narrative},
        tool_rounds=[tool_round_1],
    )


def test_llm_path_with_fallback_model_and_number_guard(graph, reset_llm):
    broken, good = FakeChat("broken", fail=True), _good_model()
    llm.set_models_for_testing([("broken", broken), ("good", good)])
    out, pauses = run_to_end(graph, {"raw_request": "Engineer, Texas"}, cfg(), clarify_answers=[{"discipline": "mechanical"}])

    assert [p["type"] for p in pauses] == ["clarify", "approve_plan"]
    assert pauses[1]["plan"]["rationale"] == "llm plan"
    brief = out["brief"]
    assert brief["role"] == "Mechanical Engineer" and brief["location"] == "Houston, Texas"
    # Primary model failed twice per call, fallback model answered: recorded honestly
    assert broken.calls.count("ClarityCheck") == 4  # 2 attempts x 2 clarity checks
    assert any("malformed" in n for n in brief["run_notes"]["llm_fallbacks"])
    # The invented number in F1 was replaced by the computed fact
    assert "999999" not in brief["insights"][0]["text"] and brief["insights"][1]["text"].startswith("LLM wording")
    # Skill variants merged and counted once per posting
    top = dict(map(tuple, out["stats"]["top_skills"]))
    assert "Autocad" not in top  # spelling variants merged into one canonical skill
    # Grounding: the fake LLM claims AutoCAD for EVERY posting, but it only counts where the text says it
    rel = [p for p in out["postings"] if p["id"] in set(out["relevant_ids"])]
    mentions = sum(1 for p in rel if "autocad" in f"{p['title']} {p['snippet']}".lower())
    assert 0 < top["AutoCAD"] == mentions < out["stats"]["n_relevant"]
    assert any("not found in the posting text" in n for n in brief["run_notes"]["llm_fallbacks"])
    # The model's invented title was rejected; the skipped variant was fetched deterministically
    assert any("skipped" in n for n in out["llm_notes"])
    assert "LLM: Houston metro" in brief["run_notes"]["assumptions"]


def test_all_llms_failing_degrades_to_heuristics(graph, reset_llm):
    llm.set_models_for_testing([("broken", FakeChat("broken", fail=True))])
    out, _ = run_to_end(graph, {"raw_request": "Data Analyst, Bangalore"}, cfg())
    assert out["brief"]["run_notes"]["postings_analysed"] > 200
    assert any("all LLMs failed" in n for n in out["brief"]["run_notes"]["llm_fallbacks"])


def test_retired_model_is_disabled_after_first_fatal_error(graph, reset_llm):
    class Retired(FakeChat):
        def with_structured_output(self, schema):
            def run(messages):
                self.calls.append(schema.__name__)
                raise RuntimeError("404 NOT_FOUND: model is no longer available")
            return FakeRunnable(run)

        def bind_tools(self, tools):
            return self.with_structured_output(SearchPlan)

    retired = Retired("retired")
    llm.set_models_for_testing([("retired", retired)])
    out, _ = run_to_end(graph, {"raw_request": "Data Analyst, Bangalore"}, cfg())
    assert len(retired.calls) == 1  # tried once, then skipped for every later node
    assert any("disabled for this process" in n for n in out["brief"]["run_notes"]["llm_fallbacks"])


def test_rate_limits_never_trip_the_circuit_breaker():
    from app.llm import _is_fatal

    assert not _is_fatal(RuntimeError("429 RESOURCE_EXHAUSTED. Please retry in 40.4s (quota 401 of 1000)"))
    assert not _is_fatal(RuntimeError("503 UNAVAILABLE: high demand"))
    assert _is_fatal(RuntimeError("404 NOT_FOUND: model is no longer available"))
    assert _is_fatal(RuntimeError("API key not valid. Please pass a valid API key."))


class _RateLimited(Exception):
    pass


def _flaky(name, failures, result):
    """Fake model whose structured output raises a 429 `failures` times, then returns `result`."""
    model = FakeChat(name)
    state = {"left": failures}

    def with_structured_output(schema):
        def run(messages):
            model.calls.append(schema.__name__)
            if state["left"]:
                state["left"] -= 1
                raise _RateLimited("Error code: 429 - Rate limit reached on tokens per minute. Please try again in 34.8s.")
            return result
        return FakeRunnable(run)

    model.with_structured_output = with_structured_output
    return model


def test_rate_limit_waits_only_on_last_model(reset_llm, monkeypatch):
    from langchain_core.messages import HumanMessage

    waits = []
    monkeypatch.setattr(llm, "_sleep", waits.append)
    plan = SearchPlan(title_variants=["X"], location="Y")

    # Last (only) model: honour "try again in 34.8s" and succeed without spending attempts
    llm.set_models_for_testing([("groq", _flaky("groq", 2, plan))])
    out, notes = llm.structured_call(SearchPlan, [HumanMessage("hi")], task="t")
    assert out == plan and waits == [pytest.approx(35.8), pytest.approx(35.8)]
    assert sum("rate-limited; waited 35s" in n for n in notes) == 2

    # A fallback exists: fail over immediately, no waiting
    waits.clear()
    first, second = _flaky("gemini", 5, plan), _flaky("groq", 0, plan)
    llm.set_models_for_testing([("gemini", first), ("groq", second)])
    out, _ = llm.structured_call(SearchPlan, [HumanMessage("hi")], task="t")
    assert out == plan and waits == [] and len(first.calls) == 2 and len(second.calls) == 1


def test_retry_after_parsing():
    assert llm._retry_after_s(RuntimeError("429 ... Please try again in 34.8s")) == pytest.approx(34.8)
    assert llm._retry_after_s(RuntimeError("429 RESOURCE_EXHAUSTED. Please retry in 1m2.5s")) == pytest.approx(62.5)
    assert llm._retry_after_s(RuntimeError("503 UNAVAILABLE")) is None
    assert llm._retry_after_s(RuntimeError("400 bad request, try again in 3s")) is None  # not a rate limit


def test_salvages_valid_json_from_a_rejected_reply(reset_llm):
    from langchain_core.messages import HumanMessage

    class GroqStyleError(Exception):
        def __init__(self):
            super().__init__("Error code: 400 - tool_use_failed")
            self.body = {"error": {"message": "Tool choice is required, but model did not call a tool",
                                   "failed_generation": 'Here you go:\n```json\n{"title_variants": ["Data Analyst"], '
                                                        '"location": "Texas", "country": "US"}\n```'}}

    model = FakeChat("groq")
    model.with_structured_output = lambda schema: FakeRunnable(lambda m: (_ for _ in ()).throw(GroqStyleError()))
    llm.set_models_for_testing([("groq", model)])
    out, notes = llm.structured_call(SearchPlan, [HumanMessage("hi")], task="t")
    assert out.location == "Texas" and any("recovered and validated" in n for n in notes)
    # Garbage in failed_generation is NOT accepted: schema validation still applies
    bad = GroqStyleError()
    bad.body["error"]["failed_generation"] = '{"location": "Texas"}'  # missing title_variants
    model.with_structured_output = lambda schema: FakeRunnable(lambda m: (_ for _ in ()).throw(bad))
    out, notes = llm.structured_call(SearchPlan, [HumanMessage("hi")], task="t")
    assert out is None and any("all LLMs failed" in n for n in notes)
    groq_text = RuntimeError("Error code: 400 - {'error': {'message': 'Tool choice is required, but model did not call a tool'}}")
    assert llm._short_error(groq_text) == "400 Tool choice is required, but model did not call a tool"


def test_brief_names_the_widened_search_area(graph):
    out, _ = run_to_end(graph, {"request": {"role": "Software Engineer", "location": "Austin"}}, cfg(),
                        plan_decision={"plan": {"title_variants": ["Software Engineer"], "date_range_days": 7}})
    assert out["brief"]["run_notes"]["broaden_retries"] >= 1  # 7-day window in one city is too thin
    assert "Texas (widened from Austin)" in out["brief"]["insights"][0]["text"]
    assert out["brief"]["location"] == "Austin"  # the request itself is unchanged


# --------------------------------------------------------------------- cancel / reject, broaden, currency
def test_rejecting_the_plan_ends_the_run_without_fetching(graph):
    config = cfg()
    out = graph.invoke({"raw_request": "Data Analyst, Bangalore"}, config)
    assert pause(out)["type"] == "approve_plan"
    for decision in ({"approved": False},):
        out = graph.invoke(Command(resume=decision), config)
    snap = graph.get_state(config)
    assert out.get("cancelled") is True and not snap.next  # reached END
    assert "postings" not in snap.values and "brief" not in snap.values  # nothing fetched, no brief
    assert any("rejected" in w for w in snap.values["warnings"])


@pytest.mark.parametrize("decision", [False, "no", "reject", {"cancel": True}])
def test_every_reject_form_stops_at_the_plan_pause(graph, decision):
    config = cfg()
    graph.invoke({"raw_request": "Data Analyst, Bangalore"}, config)
    out = graph.invoke(Command(resume=decision), config)
    assert out.get("cancelled") is True and "postings" not in out


def test_cancel_at_the_clarify_pause_ends_the_run(graph):
    config = cfg()
    out = graph.invoke({"raw_request": "Engineer, Texas"}, config)
    assert pause(out)["type"] == "clarify"
    out = graph.invoke(Command(resume={"cancel": True}), config)
    assert out.get("cancelled") is True and not graph.get_state(config).next and "plan" not in out


def test_broadening_an_unknown_city_does_not_waste_retries(graph):
    out, _ = run_to_end(graph, {"request": {"role": "Pilot", "location": "Reykjavik"}}, cfg())
    notes = out["brief"]["run_notes"]
    assert notes["postings_analysed"] == 0 and notes["retries_exhausted"]
    assert notes["broaden_retries"] == 2
    assert any("cannot be widened" in a or "no wider search" in a for a in notes["assumptions"])
    assert "no market evidence" in out["brief"]["summary"]  # zero postings: honest, deterministic summary
    assert out["brief"]["hiring_outlook"]["confidence"] == "Low"
    assert "default" in out["brief"]["hiring_outlook"]["reason"].lower()


def test_unknown_currency_is_ignored_with_an_assumption(graph):
    out, _ = run_to_end(graph, {"request": {"role": "Data Analyst", "location": "Bangalore", "currency": "XYZ"}}, cfg())
    assert out["stats"]["salary"]["currency"] == "INR" and out["stats"]["salary"]["n_disclosed"] > 0
    assert any("'XYZ' is not supported" in a for a in out["brief"]["run_notes"]["assumptions"])
    out, _ = run_to_end(graph, {"request": {"role": "Data Analyst", "location": "Bangalore", "currency": "rupees"}}, cfg())
    assert out["request"]["currency"] == "INR" and out["request"]["currency_source"] == "explicit"


def test_senior_request_drops_junior_and_intern_titles(graph):
    out, _ = run_to_end(graph, {"request": {"role": "Data Analyst", "location": "Bangalore", "seniority": "senior"}}, cfg())
    from app.stats import JUNIOR_WORDS, _title_words

    rel = {p["id"]: p for p in out["postings"] if p["id"] in set(out["relevant_ids"])}
    assert rel and not any(_title_words(p["title"]) & JUNIOR_WORDS for p in rel.values())


def test_market_total_reaches_the_outlook(graph):
    out, _ = run_to_end(graph, {"raw_request": "Data Analyst, Bangalore"}, cfg())
    assert out["market_total"] == 416  # the fixture's totalCount
    assert out["stats"]["est_market_openings"] >= out["stats"]["n_relevant"]
    assert any("matching openings" in s for s in out["outlook"]["signals"])
