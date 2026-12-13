"""Provider-neutral contract for job data sources.

Every jobs API (Jooble, Adzuna, fixtures, a future JSearch...) implements `JobProvider` and
translates its own request/response format to and from the models below. NOTHING outside
`tools/providers/` knows any provider-specific field name: the rest of the app sees only
`SearchQuery`, `SearchResult` and `Posting`.

Errors are also normalised: providers raise the `ProviderError` subclasses below, and the
gateway (tools/gateway.py) decides from `retryable` whether to retry or fall back.
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, Field


class SearchQuery(BaseModel):
    """One search request, independent of any provider."""

    keywords: str = Field(description="Job title or keywords, e.g. 'Data Analyst'")
    location: str = Field(description="City, region or country, e.g. 'Bangalore'")
    country: str | None = Field(default=None, description="ISO-2 country code, e.g. 'IN'")
    page: int = Field(default=1, ge=1)
    results_per_page: int = Field(default=100, ge=1, le=200)

    def cache_key(self, provider: str) -> str:
        """Stable hash of provider + normalised query + page (used by the disk cache)."""
        payload = {
            "provider": provider,
            "keywords": self.keywords.strip().lower(),
            "location": self.location.strip().lower(),
            "country": (self.country or "").upper(),
            "page": self.page,
            "rpp": self.results_per_page,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:32]


class Posting(BaseModel):
    """A normalised job posting. Salary fields are parsed from `raw_salary_text` by salary.py."""

    id: str = Field(description="Provider-prefixed id, e.g. 'jooble:123'")
    title: str
    company: str | None = None
    location: str | None = None
    snippet: str = Field(default="", description="Short description/excerpt (Jooble gives a snippet only)")
    raw_salary_text: str | None = None
    salary_min: float | None = None  # in `currency` per `period`, as published
    salary_max: float | None = None
    currency: str | None = None
    period: str | None = None  # hour | day | week | month | year
    period_inferred: bool = False  # True when the period was guessed from magnitude
    currency_inferred: bool = False  # True when the currency came from the country default
    posted_at: datetime | None = None
    url: str | None = None
    source: str = Field(description="Provider name that produced this posting")
    origin_site: str | None = None  # the board the aggregator found it on, if known
    employment_type: str | None = None


class SearchResult(BaseModel):
    """One page of results from one provider."""

    postings: list[Posting] = Field(default_factory=list)
    total_count: int = 0  # provider-reported total matches (decides whether page 2 is worth it)
    provider: str
    page: int = 1
    from_cache: bool = False


# --- Normalised errors --------------------------------------------------------------------
class ProviderError(Exception):
    """Base class. `retryable` tells the gateway whether another attempt could succeed."""

    retryable: bool = False


class TransientProviderError(ProviderError):
    """5xx, timeouts, connection resets: worth a limited retry with backoff."""

    retryable = True


class RateLimitedError(ProviderError):
    """429. For Jooble this is the DAILY quota, so it is not retryable until midnight UTC."""

    def __init__(self, message: str, *, retryable: bool = False, scope: str | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.scope = scope  # e.g. "jooble:US", marked exhausted for the day


class AuthError(ProviderError):
    """403 / bad or wrong-country key. Not retryable."""


class NotFoundError(ProviderError):
    """404 / wrong host or path. Not retryable."""


class UnsupportedCountryError(ProviderError):
    """No key/config for the requested country: fall back to the next provider."""


class ProviderNotConfiguredError(ProviderError):
    """The provider has no credentials configured: skip it and use the next provider."""


class BudgetExceededError(ProviderError):
    """Daily or per-run live-call cap reached (raised by the gateway, not providers)."""


class LiveCallsDisabledError(ProviderError):
    """ALLOW_LIVE_API is not 1 (raised by the gateway, not providers)."""


class JobProvider(ABC):
    """Interface every jobs data source implements.

    Subclasses set `name`, `is_live` (True if `search` uses the network and the daily
    budget) and implement `search`. They must only translate between their API and the
    models above, and raise the normalised errors.
    """

    name: str = "base"
    is_live: bool = False

    @abstractmethod
    def search(self, query: SearchQuery) -> SearchResult:
        """Run one paged search and return normalised postings."""
        raise NotImplementedError

    def budget_scope(self, query: SearchQuery) -> str:
        """Which quota a call consumes. Jooble overrides this: one quota per country key."""
        return self.name
