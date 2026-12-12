"""Routing functions are pure: they only read state, so they can be tested directly."""

from __future__ import annotations

from langgraph.types import Send

from app.graph import route_after_fetch, route_clarity
from app.heuristics import heuristic_clarity, is_vague, resolve_location_answer, resolve_role_answer


def _postings(n):
    return [{"id": f"p{i}", "title": "Data Analyst", "source": "fixture"} for i in range(n)]


def test_route_clarity():
    assert route_clarity({"clarity": {"is_clear": True}}) == "plan_search"
    assert route_clarity({"clarity": {"is_clear": False}}) == "clarify"


def test_route_after_fetch_broadens_when_needed():
    assert route_after_fetch({"needs_more": True}) == "broaden_search"


def test_route_after_fetch_single_batch_up_to_200():
    ps = _postings(200)
    sends = route_after_fetch({"needs_more": False, "postings": ps, "relevant_ids": [p["id"] for p in ps],
                               "request": {"role": "Data Analyst"}})
    assert len(sends) == 1 and isinstance(sends[0], Send) and sends[0].node == "analyse_batch"
    assert len(sends[0].arg["postings"]) == 200


def test_route_after_fetch_parallel_batches_above_200():
    ps = _postings(250)
    sends = route_after_fetch({"needs_more": False, "postings": ps, "relevant_ids": [p["id"] for p in ps],
                               "request": {"role": "Data Analyst"}})
    assert [len(s.arg["postings"]) for s in sends] == [100, 100, 50]
    assert [s.arg["batch_id"] for s in sends] == [0, 1, 2] and all(s.arg["n_batches"] == 3 for s in sends)


def test_route_after_fetch_only_relevant_and_empty():
    ps = _postings(5)
    sends = route_after_fetch({"needs_more": False, "postings": ps, "relevant_ids": ["p1", "p3"], "request": {"role": "x"}})
    assert [p["id"] for p in sends[0].arg["postings"]] == ["p1", "p3"]
    empty = route_after_fetch({"needs_more": False, "postings": [], "relevant_ids": [], "request": {"role": "x"}})
    assert len(empty) == 1 and empty[0].arg["postings"] == []


def test_heuristic_clarity_detects_ambiguity():
    assert heuristic_clarity("Data Analyst", "Bangalore", []).is_clear
    cc = heuristic_clarity("Engineer", "Texas", [])
    assert not cc.is_clear and [q.id for q in cc.questions] == ["role_discipline", "location_scope"]
    assert not heuristic_clarity("Data Analyst", "", []).is_clear


def test_heuristic_clarity_folds_answers_and_caps():
    qa = [{"question_id": "role_discipline", "answer": "civil"}, {"question_id": "location_scope", "answer": "Houston"}]
    cc = heuristic_clarity("Engineer", "Texas", qa)
    assert cc.is_clear and cc.resolved_role == "Civil Engineer" and cc.resolved_location == "Houston, Texas"
    vague = [{"question_id": "role_discipline", "answer": "not sure"}, {"question_id": "location_scope", "answer": ""}]
    assert not heuristic_clarity("Engineer", "Texas", vague).is_clear  # ask again
    final = heuristic_clarity("Engineer", "Texas", vague, final=True)  # cap reached
    assert final.is_clear and final.resolved_role == "Software Engineer" and len(final.assumptions) == 2


def test_answer_resolution():
    assert resolve_role_answer("engineer", "Software engineer in Austin") == "Software Engineer"
    assert resolve_role_answer("engineer", "chemical") == "Chemical Engineer"
    assert resolve_role_answer("engineer", "all of texas") is None
    assert resolve_location_answer("Texas", "Software engineer in Austin") == ("Austin, Texas", False)
    assert resolve_location_answer("Texas", "the whole state") == ("Texas", True)
    assert resolve_location_answer("Texas", "idk") == (None, False)
    assert is_vague("Not sure.") and is_vague("") and not is_vague("Houston")


def test_broaden_never_generalises_to_a_different_job():
    from app.heuristics import heuristic_broaden, widen_location
    from app.models import SearchPlan

    plan = SearchPlan(title_variants=["Civil Engineer", "Site Engineer"], location="Houston, Texas", country="US")
    r1, _ = heuristic_broaden(plan, 1, 3)
    assert r1.location == "Texas" and r1.date_range_days == 120 and r1.title_variants == plan.title_variants
    r2, desc = heuristic_broaden(r1, 2, 3)
    assert "Engineer" not in r2.title_variants and r2.title_variants == ["Civil Engineer", "Site Engineer"]
    assert r2.location == "United States" and "no safe generalisation" in desc
    niche = SearchPlan(title_variants=["Quantum Error Correction Engineer"], location="Pune", country="IN")
    assert heuristic_broaden(niche, 2, 3)[0].title_variants[:2] == ["Quantum Error Correction Engineer", "Quantum Engineer"]
    assert widen_location("Bangalore", "IN") == "Karnataka" and widen_location("Karnataka", "IN") == "India"
    assert widen_location("India", "IN") == "India"


def test_widen_city_goes_to_state_first():
    from app.geo import state_for_city
    from app.heuristics import widen_location

    assert state_for_city("Austin") == "Texas" and state_for_city("Austin, TX") == "Texas"
    assert state_for_city("Pune") == "Maharashtra" and state_for_city("Atlantis") is None
    assert widen_location("Austin", "US") == "Texas"
    assert widen_location("Texas", "US") == "United States"
    assert widen_location("Pune", "IN") == "Maharashtra"
