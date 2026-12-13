"""Adzuna provider (mocked HTTP, never the network) and the Jooble -> Adzuna -> fixture fallback."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app.config import get_settings
from app.tools.gateway import JobsGateway
from app.tools.providers.adzuna import AdzunaProvider
from app.tools.providers.base import (
    AuthError,
    NotFoundError,
    ProviderNotConfiguredError,
    RateLimitedError,
    SearchQuery,
    TransientProviderError,
    UnsupportedCountryError,
)
from app.tools.providers.fixture import FixtureProvider
from app.tools.providers.jooble import JoobleProvider

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def body(n: int = 3, title: str = "Data Analyst") -> dict:
    """Shape from developer.adzuna.com/docs/search (results[] with nested company/location)."""
    jobs = [
        {
            "id": f"{4000 + i}",
            "title": f"<strong>{title}</strong>",
            "description": "SQL, Power BI and Excel &amp; stakeholder reporting",
            "created": NOW,
            "redirect_url": f"https://www.adzuna.in/land/ad/{4000 + i}",
            "company": {"__CLASS__": "Adzuna::API::Response::Company", "display_name": f"Real Co {i}"},
            "location": {"area": ["India", "Karnataka", "Bangalore"], "display_name": "Bangalore, Karnataka"},
            "salary_min": 600000 + i, "salary_max": 900000 + i, "salary_is_predicted": "0",
            "contract_time": "full_time",
        }
        for i in range(n)
    ]
    return {"count": n, "results": jobs}


def provider(handler, app_id="APPID123", app_key="SECRETKEY456"):
    return AdzunaProvider(app_id=app_id, app_key=app_key, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_request_shape_and_translation():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = request.url
        data = body(2)
        data["results"][1]["salary_is_predicted"] = "1"  # Adzuna's estimate, not advertised pay
        return httpx.Response(200, json=data)

    res = provider(handler).search(SearchQuery(keywords="Data Analyst", location="Bangalore", page=2))
    u = seen["url"]
    assert (u.host, u.path) == ("api.adzuna.com", "/v1/api/jobs/in/search/2")
    assert u.params["app_id"] == "APPID123" and u.params["what"] == "Data Analyst" and u.params["where"] == "Bangalore"
    assert int(u.params["results_per_page"]) == 50  # capped (we ask for 100 elsewhere)
    assert res.provider == "adzuna" and res.total_count == 2
    p, predicted = res.postings
    assert p.id == "adzuna:4000" and p.title == "Data Analyst" and p.company == "Real Co 0"
    assert p.location == "Bangalore, Karnataka" and "&amp;" not in p.snippet and p.posted_at is not None
    assert (p.salary_min, p.salary_max, p.currency, p.period) == (600000, 900000, "INR", "year")
    assert predicted.salary_min is None and "predicted by Adzuna" in predicted.raw_salary_text  # never counted as pay


def test_uk_uses_gb_and_unknown_countries_are_skipped():
    seen = []
    prov = provider(lambda r: seen.append(r.url.path) or httpx.Response(200, json=body(1)))
    prov.search(SearchQuery(keywords="Data Analyst", location="London"))
    assert seen == ["/v1/api/jobs/gb/search/1"]
    with pytest.raises(UnsupportedCountryError):
        prov.search(SearchQuery(keywords="Pilot", location="Reykjavik"))


def test_not_configured_sends_nothing():
    calls = []
    with pytest.raises(ProviderNotConfiguredError):
        provider(lambda r: calls.append(r), app_id="", app_key="").search(SearchQuery(keywords="x", location="Bangalore"))
    assert calls == []


@pytest.mark.parametrize(
    "status,exc", [(429, RateLimitedError), (401, AuthError), (403, AuthError), (404, NotFoundError), (503, TransientProviderError)]
)
def test_error_mapping_redacts_credentials(status, exc):
    with pytest.raises(exc) as info:
        provider(lambda r: httpx.Response(status)).search(SearchQuery(keywords="x", location="Bangalore"))
    assert "SECRETKEY456" not in str(info.value) and "APPID123" not in str(info.value)
    if status == 429:  # per-account limit, not documented as daily: do not mark the country exhausted
        assert info.value.retryable is False and info.value.scope is None


def _jooble_429():
    return JoobleProvider(keys={"IN": "JOOBLEKEY"}, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429))))


def test_gateway_falls_back_from_jooble_to_adzuna(monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_API", "1")
    get_settings.cache_clear()
    adzuna = provider(lambda r: httpx.Response(200, json=body(3)))
    out = JobsGateway([_jooble_429(), adzuna, FixtureProvider()]).search(SearchQuery(keywords="Data Analyst", location="Bangalore"))
    assert out.result.provider == "adzuna" and len(out.result.postings) == 3 and not out.degraded
    assert any("jooble" in e and "trying next source" in e for e in out.events)


def test_full_run_on_adzuna_is_real_data_with_attribution(monkeypatch):
    """Jooble's daily limit is hit, Adzuna answers: the brief is real data (not 'demo'), credits Adzuna."""
    from app.graph import build_graph
    from app.models import DEMO_DATA_NOTICE

    monkeypatch.setenv("ALLOW_LIVE_API", "1")
    get_settings.cache_clear()
    adzuna = provider(lambda r: httpx.Response(200, json=body(30, title=r.url.params["what"])))
    monkeypatch.setattr("app.tools.gateway.get_provider_chain", lambda: [_jooble_429(), adzuna, FixtureProvider()])
    g = build_graph(InMemorySaver(), InMemoryStore())
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    g.invoke({"raw_request": "Data Analyst, Bangalore"}, config)
    out = g.invoke(Command(resume=True), config)
    notes = out["brief"]["run_notes"]
    assert set(notes["data_sources"]) == {"adzuna"} and notes["demo_data"] is False
    assert not any(w.startswith(DEMO_DATA_NOTICE) for w in notes["warnings"])
    assert "The Adzuna API" in out["brief_markdown"]
    assert notes["live_api_calls"] <= get_settings().run_live_call_cap
