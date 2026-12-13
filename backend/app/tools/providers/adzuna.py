"""Adzuna REST provider (https://developer.adzuna.com): the fallback after Jooble.

API facts (from developer.adzuna.com/overview and /docs/search, checked 2026-12-13):
- GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}
  with app_id + app_key as query parameters ("two obligatory parameters"), `what` = keywords,
  `where` = location, `results_per_page`, and `content-type=application/json`.
- Each result: id (string), title, description (a snippet only), created (ISO-8601 UTC),
  redirect_url, company.display_name, location.display_name, salary_min / salary_max (numbers),
  salary_is_predicted, contract_time, contract_type, category.
- Free key for evaluation; limits are shown in the account. Non-200 = error. The terms ask
  research users to acknowledge "The Adzuna API" as the source (the brief does).
NOT confirmed by the docs, so handled defensively (verify with one live call, with permission):
the full country list (India "in" included below), the `count` field (fallback: results
returned), the max page size (we ask for <= 50), the pay period (inferred from the amount and
flagged, like Jooble), and `salary_is_predicted` (treated as NOT disclosed: an estimate made by
Adzuna is not advertised pay, so it never enters the pay figures).

This class only translates Adzuna <-> SearchQuery/SearchResult/Posting. Caching, budget,
retries and fallback live in tools/gateway.py.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import get_settings
from app.geo import country_for_location, currency_for_country
from app.salary import infer_period
from app.tools.providers.base import (
    AuthError,
    JobProvider,
    NotFoundError,
    Posting,
    ProviderError,
    ProviderNotConfiguredError,
    RateLimitedError,
    SearchQuery,
    SearchResult,
    TransientProviderError,
    UnsupportedCountryError,
)
from app.tools.providers.jooble import clean_text, parse_jooble_datetime

API_ROOT = "https://api.adzuna.com/v1/api/jobs"
MAX_RESULTS_PER_PAGE = 50
# Our ISO-2 codes -> Adzuna's path codes (the UK is "gb"). Unlisted countries fall through.
ADZUNA_COUNTRIES: dict[str, str] = {
    cc.upper(): cc for cc in ("at", "au", "be", "br", "ca", "ch", "de", "es", "fr", "in", "it", "mx", "nl", "nz",
                              "pl", "sg", "us", "za")
} | {"UK": "gb", "GB": "gb"}


def _is_predicted(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true"}


def adzuna_job_to_posting(job: dict[str, Any], country: str | None) -> Posting:
    """Translate one Adzuna `results[]` item into a Posting. Every field may be missing/null."""
    currency = currency_for_country(country)
    lo, hi = job.get("salary_min"), job.get("salary_max")
    has_pay = lo is not None or hi is not None
    advertised = bool(has_pay and currency and not _is_predicted(job.get("salary_is_predicted")))
    sal_min = sal_max = period = None
    period_inferred = False
    if advertised:
        sal_min, sal_max = float(lo if lo is not None else hi), float(hi if hi is not None else lo)
        period, period_inferred = infer_period(max(sal_min, sal_max), currency)  # period is not stated
    raw = None
    if has_pay:
        raw = f"{lo}-{hi} {currency or ''}".strip() + (" (predicted by Adzuna, not advertised)" if not advertised else "")
    company = (job.get("company") or {}).get("display_name")
    location = (job.get("location") or {}).get("display_name")
    return Posting(
        id=f"adzuna:{job.get('id') or job.get('redirect_url') or clean_text(job.get('title'))}",
        title=clean_text(job.get("title")) or "Untitled",
        company=clean_text(company) or None,
        location=clean_text(location) or None,
        snippet=clean_text(job.get("description")),
        raw_salary_text=raw,
        salary_min=sal_min,
        salary_max=sal_max,
        currency=currency if advertised else None,
        period=period,
        period_inferred=period_inferred,
        currency_inferred=bool(advertised),  # Adzuna gives numbers, the currency comes from the country
        posted_at=parse_jooble_datetime(job.get("created")),
        url=job.get("redirect_url"),
        source="adzuna",
        origin_site="adzuna",
        employment_type=job.get("contract_time") or job.get("contract_type") or None,
    )


def parse_adzuna_response(data: dict[str, Any], country: str | None, page: int) -> SearchResult:
    """Translate a full Adzuna search response into a SearchResult."""
    results = [r for r in (data.get("results") or []) if isinstance(r, dict)]
    return SearchResult(
        postings=[adzuna_job_to_posting(r, country) for r in results],
        total_count=int(data.get("count") or len(results)),
        provider="adzuna",
        page=page,
    )


class AdzunaProvider(JobProvider):
    """Live Adzuna provider. One app_id/app_key for all countries; quota per account."""

    name = "adzuna"
    is_live = True

    def __init__(self, app_id: str | None = None, app_key: str | None = None, client: httpx.Client | None = None):
        s = get_settings()
        self._app_id = app_id if app_id is not None else s.adzuna_app_id
        self._app_key = app_key if app_key is not None else s.adzuna_app_key
        self._client = client  # injectable for tests (httpx.MockTransport)

    def _country(self, query: SearchQuery) -> tuple[str, str]:
        country = (query.country or country_for_location(query.location) or "").upper()
        if not country:
            raise UnsupportedCountryError(f"Could not tell which country '{query.location}' is in; Adzuna not used")
        code = ADZUNA_COUNTRIES.get(country)
        if not code:
            raise UnsupportedCountryError(f"Adzuna does not cover country {country}")
        return country, code

    def budget_scope(self, query: SearchQuery) -> str:
        return f"adzuna:{(query.country or country_for_location(query.location) or 'unknown').upper()}"

    def search(self, query: SearchQuery) -> SearchResult:
        if not (self._app_id and self._app_key):
            raise ProviderNotConfiguredError("Adzuna is not configured (set ADZUNA_APP_ID and ADZUNA_APP_KEY)")
        country, code = self._country(query)
        url = f"{API_ROOT}/{code}/search/{query.page}"
        safe = f"{url}?app_id=***&app_key=***"  # never log the credentials (they travel in the query string)
        params = {
            "app_id": self._app_id,
            "app_key": self._app_key,
            "what": query.keywords,
            "where": query.location,
            "results_per_page": min(query.results_per_page, MAX_RESULTS_PER_PAGE),
            "content-type": "application/json",
        }
        client = self._client or httpx.Client(timeout=get_settings().http_timeout_s)
        try:
            resp = client.get(url, params=params, headers={"Accept": "application/json"})
        except httpx.TimeoutException as exc:
            raise TransientProviderError(f"Timeout calling {safe}") from exc
        except httpx.TransportError as exc:
            raise TransientProviderError(f"Network error calling {safe}: {type(exc).__name__}") from exc
        finally:
            if self._client is None:
                client.close()

        status = resp.status_code
        if status == 429:
            # Adzuna's limits are per account and not documented as daily, so the country is NOT
            # marked exhausted for the day (no scope); the gateway just moves to the next source.
            raise RateLimitedError(f"Adzuna rate limit reached ({safe})", retryable=False)
        if status in (401, 403):
            raise AuthError(f"Adzuna rejected the credentials (HTTP {status}, {safe})")
        if status == 404:
            raise NotFoundError(f"Adzuna endpoint not found for country {code} (HTTP 404, {safe})")
        if status >= 500:
            raise TransientProviderError(f"Adzuna server error HTTP {status} ({safe})")
        if status != 200:
            raise ProviderError(f"Unexpected HTTP {status} from {safe}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise TransientProviderError(f"Malformed JSON from {safe}") from exc
        if not isinstance(data, dict):
            raise ProviderError(f"Unexpected response shape from {safe}")
        return parse_adzuna_response(data, country, query.page)
