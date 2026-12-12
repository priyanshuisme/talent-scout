"""Gateway: cache, budget, live-call guard, retries/backoff, fallback chain, degradation."""

from __future__ import annotations

import json

import pytest

from app.config import get_settings
from app.tools.gateway import JobsGateway, budget_report
from app.tools.jobs_tool import make_search_jobs_tool
from app.tools.providers.base import (
    AuthError,
    JobProvider,
    Posting,
    RateLimitedError,
    SearchQuery,
    SearchResult,
    TransientProviderError,
)
from app.tools.providers.fixture import FixtureProvider

Q = SearchQuery(keywords="Data Analyst", location="Bangalore", country="IN")


class FakeLive(JobProvider):
    """A scripted 'live' provider: each call pops the next outcome (exception or result)."""

    name = "fakelive"
    is_live = True

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def search(self, query):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    def budget_scope(self, query):
        return f"fakelive:{query.country}"


def ok(n=2):
    return SearchResult(
        postings=[Posting(id=f"f:{i}", title="Data Analyst", source="fakelive") for i in range(n)],
        total_count=n,
        provider="fakelive",
    )


@pytest.fixture
def live_on(monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_API", "1")
    get_settings.cache_clear()


def test_live_blocked_without_flag_falls_back_to_fixture():
    live = FakeLive([ok()])
    out = JobsGateway([live, FixtureProvider()]).search(Q)
    assert live.calls == 0
    assert out.result.provider == "fixture" and out.result.postings
    assert any("ALLOW_LIVE_API" in e for e in out.events)


def test_success_is_cached_and_counted(live_on):
    live = FakeLive([ok(3)])
    gw = JobsGateway([live])
    first = gw.search(Q)
    second = JobsGateway([live]).search(Q)  # a new run: still served from disk
    assert live.calls == 1 and first.live_calls == 1
    assert second.result.from_cache and len(second.result.postings) == 3 and second.live_calls == 0
    assert budget_report()["calls"] == 1 and budget_report()["by_scope"] == {"fakelive:IN": 1}


def test_retry_with_backoff_then_success(live_on):
    sleeps = []
    live = FakeLive([TransientProviderError("503"), TransientProviderError("timeout"), ok()])
    out = JobsGateway([live], sleep=sleeps.append).search(Q)
    assert live.calls == 3 and out.result.postings
    assert sleeps == [0, 0]  # BACKOFF_BASE_S=0 in tests; the 2 waits still happen
    assert budget_report()["calls"] == 3  # every attempt counts against the quota


def test_retries_capped_then_fallback(live_on):
    live = FakeLive([TransientProviderError("503")] * 5)
    out = JobsGateway([live, FixtureProvider()], sleep=lambda s: None).search(Q)
    assert live.calls == 3  # 1 attempt + max 2 retries, never a loop
    assert out.result.provider == "fixture"


def test_exponential_backoff_delays(live_on, monkeypatch):
    monkeypatch.setenv("BACKOFF_BASE_S", "1")
    get_settings.cache_clear()
    sleeps = []
    JobsGateway([FakeLive([TransientProviderError("x")] * 3)], sleep=sleeps.append).search(Q)
    assert sleeps == [1, 2]


def test_429_not_retried_and_marks_exhausted(live_on):
    live = FakeLive([RateLimitedError("daily", scope="fakelive:IN"), ok()])
    out = JobsGateway([live, FixtureProvider()], sleep=lambda s: None).search(Q)
    assert live.calls == 1 and out.result.provider == "fixture"
    assert "fakelive:IN" in budget_report()["exhausted"]
    # Next query for the same scope is refused locally without spending a call
    live2 = FakeLive([ok()])
    JobsGateway([live2]).search(SearchQuery(keywords="Other", location="Pune", country="IN"))
    assert live2.calls == 0


def test_auth_error_not_retried(live_on):
    live = FakeLive([AuthError("bad key")])
    out = JobsGateway([live], sleep=lambda s: None).search(Q)
    assert live.calls == 1 and out.degraded and out.result.postings == []


def test_daily_cap(live_on, monkeypatch):
    monkeypatch.setenv("DAILY_API_CAP", "2")
    get_settings.cache_clear()
    live = FakeLive([ok(), ok(), ok()])
    gw = JobsGateway([live])
    for page in (1, 2):
        gw.search(Q.model_copy(update={"page": page}))
    out = JobsGateway([live]).search(Q.model_copy(update={"keywords": "New"}))
    assert live.calls == 2 and out.degraded
    assert any("cap" in e for e in out.events)


def test_per_run_cap(live_on, monkeypatch):
    monkeypatch.setenv("RUN_LIVE_CALL_CAP", "1")
    get_settings.cache_clear()
    live = FakeLive([ok(), ok()])
    gw = JobsGateway([live])
    gw.search(Q)
    out = gw.search(Q.model_copy(update={"page": 2}))
    assert live.calls == 1 and any("Per-run" in e for e in out.events)


def test_provider_bug_does_not_crash(live_on):
    class Buggy(FakeLive):
        def search(self, query):
            raise ZeroDivisionError("oops")

    out = JobsGateway([Buggy([]), FixtureProvider()]).search(Q)
    assert out.result.provider == "fixture"


def test_budget_file_resets_on_new_day(live_on):
    path = get_settings().cache_dir / "api_budget.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": "2000-01-01", "calls": 59, "by_scope": {}, "exhausted": ["x"]}))
    assert budget_report()["calls"] == 0 and budget_report()["exhausted"] == []


def test_tool_wraps_gateway():
    tool = make_search_jobs_tool(JobsGateway([FixtureProvider()]))
    out = tool.invoke({"keywords": "Data Analyst", "location": "Bangalore", "page": 1})
    assert out["provider"] == "fixture" and len(out["postings"]) == 100 and out["total_count"] == 260
    assert tool.name == "search_jobs" and "page" in tool.args
