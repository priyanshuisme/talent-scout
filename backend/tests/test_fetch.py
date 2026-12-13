"""fetch_postings: honest data provenance and budget rules enforced in code.

- All-fixture run: the brief is flagged `demo_data`, carries the exact notice and a Markdown banner.
- Live provider fails for SOME searches: fixture postings are dropped, never mixed with real ones.
- Page 2 is only fetched when page 1 showed more results exist (not just a prompt rule).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app.config import get_settings
from app.graph import build_graph
from app.models import DEMO_DATA_NOTICE, SearchPlan
from app.nodes.fetch import fetch_postings, live_unavailable_reasons
from app.tools.providers.base import JobProvider, Posting, RateLimitedError, SearchResult
from app.tools.providers.fixture import FixtureProvider


def test_all_fixture_run_is_labelled_demo_data():
    g = build_graph(InMemorySaver(), InMemoryStore())
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    out = g.invoke({"raw_request": "Data Analyst, Bangalore"}, config)
    out = g.invoke(Command(resume=True), config)  # approve the plan
    notes = out["brief"]["run_notes"]
    assert notes["demo_data"] is True
    assert any(w.startswith(DEMO_DATA_NOTICE) for w in notes["warnings"])
    assert f"**{DEMO_DATA_NOTICE}.**" in out["brief_markdown"]


class HalfWorkingLive(JobProvider):
    """'Live' provider that answers one title and hits the daily limit for every other one."""

    name = "jooble"
    is_live = True

    def search(self, query):
        if query.keywords != "Data Analyst":
            raise RateLimitedError("Jooble daily limit reached for IN", scope="jooble:IN")
        now = datetime.now(timezone.utc)
        jobs = [
            Posting(id=f"jooble:{i}", title="Data Analyst", company=f"Real Co {i}", location="Bangalore",
                    posted_at=now, source="jooble")
            for i in range(20)
        ]
        return SearchResult(postings=jobs, total_count=20, provider="jooble", page=query.page)


def test_partial_live_failure_drops_fixture_postings_instead_of_mixing(monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_API", "1")
    get_settings.cache_clear()
    monkeypatch.setattr("app.tools.gateway.get_provider_chain", lambda: [HalfWorkingLive(), FixtureProvider()])
    plan = SearchPlan(title_variants=["Data Analyst", "Business Data Analyst"], location="Bangalore",
                      country="IN", pages_per_search=1)

    out = fetch_postings({"plan": plan.model_dump()})

    assert out["postings"] and {p["source"] for p in out["postings"]} == {"jooble"}
    assert any("synthetic fixture postings were dropped" in w for w in out["warnings"])
    assert not any(w.startswith(DEMO_DATA_NOTICE) for w in out["warnings"])  # the data used IS real


def test_live_unavailable_reasons_come_from_gateway_events():
    events = [
        "jooble: Jooble daily limit reached for IN (https://in.jooble.org/api/***) -> trying next source",
        "fixture: served 10 postings",
    ]
    assert live_unavailable_reasons(events) == "Jooble daily limit reached for IN (https://in.jooble.org/api/***)"
    assert live_unavailable_reasons([]) == "no live jobs provider configured"


def test_page_two_is_enforced_in_code_not_just_the_prompt():
    """The model may ask for page 2 early or when page 1 already returned everything: rejected."""
    from app.nodes.fetch import _Executor

    niche = SearchPlan(title_variants=["Quantum Error Correction Engineer"], location="Pune", country="IN", pages_per_search=2)
    ex = _Executor(niche, 0)
    assert ex.run({"keywords": "Quantum Error Correction Engineer", "page": 2}).startswith("rejected: fetch page 1")
    first = ex.run({"keywords": "Quantum Error Correction Engineer", "page": 1})
    assert first["total_count"] == len(first["postings"]) == 3
    assert "already returned all 3" in ex.run({"keywords": "Quantum Error Correction Engineer", "page": 2})
    assert list(ex.done) == [("quantum error correction engineer", 1)]  # no wasted call

    big = SearchPlan(title_variants=["Data Analyst"], location="Bangalore", country="IN", pages_per_search=2)
    ex = _Executor(big, 0)
    ex.run({"keywords": "Data Analyst", "page": 1})
    assert isinstance(ex.run({"keywords": "Data Analyst", "page": 2}), dict)  # 416 > 100: page 2 allowed
