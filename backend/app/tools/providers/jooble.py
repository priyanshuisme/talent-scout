"""Jooble REST provider (https://jooble.org/api/about).

API facts (see JOOBLE_API.md):
- POST https://{country-host}/api/{KEY} with a JSON body; each country domain needs its own key.
- 100 requests/day PER KEY; 429 = daily limit reached (do NOT retry until midnight UTC).
- `salary` is one free-text string, often empty; `updated` has 7 fractional digits.

This class only translates Jooble <-> SearchQuery/SearchResult/Posting. Caching, budget,
retries and fallback live in tools/gateway.py.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
from datetime import datetime
from typing import Any

import httpx

from app.config import get_settings
from app.geo import country_for_location, currency_for_country
from app.salary import parse_salary
from app.tools.providers.base import (
    AuthError,
    JobProvider,
    NotFoundError,
    Posting,
    ProviderError,
    RateLimitedError,
    SearchQuery,
    SearchResult,
    TransientProviderError,
    UnsupportedCountryError,
)

# Country code -> Jooble host. Other countries follow the "<cc>.jooble.org" pattern.
JOOBLE_HOSTS: dict[str, str] = {"US": "jooble.org", "IN": "in.jooble.org", "UK": "uk.jooble.org"}


def jooble_keys_from_env() -> dict[str, str]:
    """Collect per-country keys: JOOBLE_KEY_US, JOOBLE_KEY_IN, ... (+ JOOBLE_API_KEY alias for US)."""
    # pydantic-settings loads .env into Settings, not os.environ, so read the file too.
    from dotenv import dotenv_values

    env: dict[str, Any] = {**dotenv_values(get_settings().model_config["env_file"]), **os.environ}
    keys = {
        k.removeprefix("JOOBLE_KEY_").upper(): str(v)
        for k, v in env.items()
        if k.startswith("JOOBLE_KEY_") and v
    }
    if env.get("JOOBLE_API_KEY") and "US" not in keys:
        keys["US"] = str(env["JOOBLE_API_KEY"])
    return keys


def parse_jooble_datetime(value: str | None) -> datetime | None:
    """Parse '2023-09-15T12:55:35.3870000' (7 fractional digits) tolerantly."""
    if not value:
        return None
    v = value.strip().replace("Z", "+00:00")
    v = re.sub(r"(\.\d{6})\d+", r"\1", v)  # Python accepts at most 6 fractional digits
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        try:
            return datetime.fromisoformat(v[:10])
        except ValueError:
            return None


def clean_text(value: str | None) -> str:
    """Real Jooble text contains HTML tags, entities (sometimes without the ';', e.g.
    'Data Engineer&nbsp'), CR/LF runs and a leading '...'. Normalise to plain text."""
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = re.sub(r"&nbsp(?!;)", " ", text)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"^(\.\.\.|…)\s*", "", text)


def _stable_id(job: dict[str, Any]) -> str:
    """Deterministic fallback id when Jooble omits `id` (built-in hash() is salted per process)."""
    basis = "|".join(str(job.get(k) or "") for k in ("title", "company", "location", "link"))
    return hashlib.sha1(basis.encode()).hexdigest()[:16]


def jooble_job_to_posting(job: dict[str, Any], country: str | None, source: str = "jooble") -> Posting:
    """Translate one Jooble `jobs[]` item into a Posting. Every field may be missing/null."""
    raw_salary = (job.get("salary") or "").strip() or None
    parsed = parse_salary(raw_salary, default_currency=currency_for_country(country))
    return Posting(
        id=f"{source}:{job.get('id') or _stable_id(job)}",
        title=clean_text(job.get("title")) or "Untitled",
        company=clean_text(job.get("company")) or None,
        location=clean_text(job.get("location")) or None,
        snippet=clean_text(job.get("snippet")),
        raw_salary_text=raw_salary,
        salary_min=parsed.min if parsed else None,
        salary_max=parsed.max if parsed else None,
        currency=parsed.currency if parsed else None,
        period=parsed.period if parsed else None,
        period_inferred=parsed.period_inferred if parsed else False,
        currency_inferred=parsed.currency_inferred if parsed else False,
        posted_at=parse_jooble_datetime(job.get("updated")),
        url=job.get("link"),
        source=source,
        origin_site=(job.get("source") or None),
        employment_type=(job.get("type") or None),
    )


def parse_jooble_response(
    data: dict[str, Any], country: str | None, page: int, source: str = "jooble"
) -> SearchResult:
    """Translate a full Jooble response body into a SearchResult."""
    jobs = data.get("jobs") or []
    return SearchResult(
        postings=[jooble_job_to_posting(j, country, source) for j in jobs if isinstance(j, dict)],
        total_count=int(data.get("totalCount") or 0),
        provider=source,
        page=page,
    )


class JoobleProvider(JobProvider):
    """Live Jooble provider. One quota (and key) per country."""

    name = "jooble"
    is_live = True

    def __init__(self, keys: dict[str, str] | None = None, client: httpx.Client | None = None):
        self._keys = keys if keys is not None else jooble_keys_from_env()
        self._client = client  # injectable for tests (httpx.MockTransport)

    def _country(self, query: SearchQuery) -> str:
        """Country whose host/key to use. Unknown -> UnsupportedCountryError (never guess "US":
        a US key would return US jobs for e.g. "Reykjavik"), so the fallback chain takes over."""
        country = query.country or country_for_location(query.location)
        if not country:
            raise UnsupportedCountryError(f"Could not tell which country '{query.location}' is in; no Jooble key used")
        return country.upper()

    def budget_scope(self, query: SearchQuery) -> str:
        country = query.country or country_for_location(query.location) or "unknown"
        return f"jooble:{country.upper()}"

    def _endpoint(self, country: str) -> tuple[str, str]:
        key = self._keys.get(country)
        if not key:
            raise UnsupportedCountryError(
                f"No Jooble key configured for country {country} (set JOOBLE_KEY_{country})"
            )
        host = JOOBLE_HOSTS.get(country, f"{country.lower()}.jooble.org")
        return host, key

    def search(self, query: SearchQuery) -> SearchResult:
        country = self._country(query)
        host, key = self._endpoint(country)
        body = {
            "keywords": query.keywords,
            "location": query.location,
            "page": query.page,
            "ResultOnPage": query.results_per_page,  # PascalCase per Jooble docs
        }
        url = f"https://{host}/api/{key}"
        safe = f"https://{host}/api/***"  # never log the key
        client = self._client or httpx.Client(timeout=get_settings().http_timeout_s)
        try:
            resp = client.post(url, json=body, headers={"Content-Type": "application/json"})
        except httpx.TimeoutException as exc:
            raise TransientProviderError(f"Timeout calling {safe}") from exc
        except httpx.TransportError as exc:
            raise TransientProviderError(f"Network error calling {safe}: {type(exc).__name__}") from exc
        finally:
            if self._client is None:
                client.close()

        status = resp.status_code
        if status == 429:
            raise RateLimitedError(
                f"Jooble daily limit reached for {country} ({safe})", retryable=False, scope=f"jooble:{country}"
            )
        if status in (401, 403):
            raise AuthError(f"Jooble rejected the {country} key (HTTP {status}, {safe})")
        if status == 404:
            raise NotFoundError(f"Jooble endpoint not found (HTTP 404, {safe})")
        if status >= 500:
            raise TransientProviderError(f"Jooble server error HTTP {status} ({safe})")
        if status != 200:
            raise ProviderError(f"Unexpected HTTP {status} from {safe}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise TransientProviderError(f"Malformed JSON from {safe}") from exc
        if not isinstance(data, dict):
            raise ProviderError(f"Unexpected response shape from {safe}")
        self._record_raw(query, country, data)
        return parse_jooble_response(data, country, query.page)

    @staticmethod
    def _record_raw(query: SearchQuery, country: str, data: dict[str, Any]) -> None:
        """Keep the raw body (.cache/raw/jooble/<cache key>.json) so parser fixes can be
        re-applied to already-paid-for responses with scripts/rebuild_cache.py (0 calls)."""
        try:
            path = get_settings().cache_dir / "raw" / "jooble" / f"{query.cache_key('jooble')}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"query": query.model_dump(), "country": country, "body": data}, ensure_ascii=False))
        except OSError:
            pass  # recording is best-effort; never fail a paid call because of it
