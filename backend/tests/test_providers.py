"""Provider layer: Jooble translation (mocked HTTP), fixtures, registry, template."""

from __future__ import annotations

import httpx
import pytest

from app.tools.providers.base import (
    AuthError,
    NotFoundError,
    RateLimitedError,
    SearchQuery,
    TransientProviderError,
    UnsupportedCountryError,
)
from app.tools.providers.fixture import FixtureProvider
from app.tools.providers.jooble import JoobleProvider, parse_jooble_datetime
from app.tools.providers.registry import PROVIDERS, get_provider, get_provider_chain

JOOBLE_BODY = {
    "totalCount": 2,
    "jobs": [
        {
            "id": 111,
            "title": "Data Analyst",
            "location": "Bengaluru, Karnataka",
            "snippet": "<b>SQL</b> and Power BI",
            "salary": "₹6-9 LPA",
            "source": "naukri.com",
            "type": "Full-time",
            "link": "https://in.jooble.org/jdp/111",
            "company": "Acme",
            "updated": "2026-12-01T10:00:00.1234567",
        },
        {"id": None, "title": None, "company": None, "salary": "", "updated": None},
    ],
}


def _provider(handler, keys=None):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return JoobleProvider(keys=keys if keys is not None else {"IN": "SECRETKEY", "US": "USKEY"}, client=client)


def test_jooble_request_shape_and_translation():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        return httpx.Response(200, json=JOOBLE_BODY)

    res = _provider(handler).search(SearchQuery(keywords="Data Analyst", location="Bangalore", page=2))
    assert seen["url"] == "https://in.jooble.org/api/SECRETKEY"  # India host + India key
    assert '"ResultOnPage"' in seen["body"] and '"page":2' in seen["body"].replace(" ", "")
    assert res.total_count == 2 and res.provider == "jooble"
    p = res.postings[0]
    assert p.id == "jooble:111" and p.snippet == "SQL and Power BI"  # HTML stripped
    assert (p.salary_min, p.salary_max, p.currency, p.period) == (600000, 900000, "INR", "year")
    assert p.posted_at.year == 2026 and p.origin_site == "naukri.com"
    # A job with every field null still yields a valid posting
    empty = res.postings[1]
    assert empty.title == "Untitled" and empty.salary_min is None and empty.id.startswith("jooble:")


def test_jooble_us_location_uses_us_host():
    seen = {}

    def handler(request):
        seen["host"] = request.url.host
        return httpx.Response(200, json={"totalCount": 0, "jobs": []})

    _provider(handler).search(SearchQuery(keywords="Engineer", location="Texas"))
    assert seen["host"] == "jooble.org"


@pytest.mark.parametrize(
    "status,exc",
    [(429, RateLimitedError), (403, AuthError), (404, NotFoundError), (503, TransientProviderError)],
)
def test_jooble_error_mapping_redacts_key(status, exc):
    prov = _provider(lambda r: httpx.Response(status))
    with pytest.raises(exc) as info:
        prov.search(SearchQuery(keywords="x", location="Bangalore"))
    assert "SECRETKEY" not in str(info.value)
    if status == 429:
        assert info.value.retryable is False and info.value.scope == "jooble:IN"


def test_jooble_timeout_is_transient():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(TransientProviderError):
        _provider(handler).search(SearchQuery(keywords="x", location="Bangalore"))


def test_jooble_unsupported_country():
    prov = _provider(lambda r: httpx.Response(200, json={}), keys={"US": "k"})
    with pytest.raises(UnsupportedCountryError):
        prov.search(SearchQuery(keywords="x", location="Bangalore"))


def test_parse_jooble_datetime_variants():
    assert parse_jooble_datetime("2023-09-15T12:55:35.3870000").microsecond == 387000
    assert parse_jooble_datetime("2023-09-15").day == 15
    assert parse_jooble_datetime("garbage") is None
    assert parse_jooble_datetime(None) is None


def test_fixture_provider_pagination_and_matching():
    f = FixtureProvider()
    p1 = f.search(SearchQuery(keywords="Data Analyst", location="Bengaluru"))
    p2 = f.search(SearchQuery(keywords="Data Analyst", location="Bengaluru", page=2))
    assert p1.total_count == 416 and len(p1.postings) == 100 and len(p2.postings) == 100
    assert not {p.id for p in p1.postings} & {p.id for p in p2.postings}
    assert all(p.source == "fixture" for p in p1.postings)
    assert f.search(SearchQuery(keywords="Underwater Basket Weaver", location="Pune")).total_count == 0
    assert f.search(SearchQuery(keywords="Quantum Error Correction Engineer", location="Pune")).total_count == 3


def test_fixture_city_filter_but_not_for_states():
    f = FixtureProvider()
    austin = f.search(SearchQuery(keywords="Software Engineer", location="Austin"))
    assert austin.postings and all("Austin" in (p.location or "") for p in austin.postings)
    texas = f.search(SearchQuery(keywords="Engineer", location="Texas"))
    assert texas.total_count == 130  # "Houston, TX" must not be dropped for a state query


def test_registry_and_template_plugin():
    assert {"jooble", "fixture", "template"} <= set(PROVIDERS)
    assert get_provider("template").search(SearchQuery(keywords="QA", location="X")).postings[0].source == "template"
    with pytest.raises(KeyError):
        get_provider("nope")
    names = [p.name for p in get_provider_chain(["jooble", "typo", "fixture"])]
    assert names == ["jooble", "fixture"]
    assert [p.name for p in get_provider_chain([])] == ["fixture"]


def test_recorded_live_jooble_response_parses(tmp_path):
    """The one real Jooble response we recorded: shape, cleaning, salaries, mixed timezones."""
    import json
    import shutil

    from app.config import get_settings
    from app.stats import dedupe, filter_relevant, recency_stats, salary_stats
    from app.tools.providers.jooble import clean_text, parse_jooble_response

    src = get_settings().fixtures_dir / "live_jooble_data_analyst_bangalore.json"
    data = json.loads(src.read_text())
    res = parse_jooble_response(data, "IN", 1)
    assert res.total_count > 1000 and len(res.postings) == 100
    assert not any("&nbsp" in p.title or "&nbsp" in p.snippet or "<b>" in p.snippet for p in res.postings)
    assert all(p.posted_at is not None for p in res.postings)
    disclosed = [p for p in res.postings if p.salary_min is not None]
    assert disclosed and all(p.period == "year" for p in disclosed)
    unique, removed = dedupe(res.postings)
    assert removed > 0  # the same ad syndicated by several boards
    rel = filter_relevant(unique, ["Data Analyst"])
    assert len(rel) > 50 and recency_stats(rel).n_with_date == len(rel)  # aware + naive dates mixed safely
    assert salary_stats(rel, "INR").median is not None
    # Replayable offline through the fixture provider (recorded file alone in a folder)
    shutil.copy(src, tmp_path / src.name)
    replay = FixtureProvider(tmp_path).search(SearchQuery(keywords="Data Analyst", location="Bangalore"))
    assert len(replay.postings) >= 95 and replay.postings[0].posted_at is not None  # replay keeps keyword matches only
    assert clean_text("&nbsp;...Data <b>Analyst/</b> Data Engineer&nbsp \r\n x") == "Data Analyst/ Data Engineer x"


def test_title_tokens_split_on_slash():
    from app.stats import title_tokens

    assert {"data", "analyst", "expert"} <= title_tokens("Data Expert/Data Analyst")
