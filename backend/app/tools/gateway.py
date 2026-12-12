"""The wrapper around every jobs provider: cache, budget, retries, fallback.

The LangChain @tool calls `JobsGateway.search`, never a provider directly. For each
provider in the ordered chain (JOBS_SOURCES) the gateway does:

    1. disk cache hit?            -> return it (costs nothing; identical requests are never re-sent)
    2. live provider?             -> require ALLOW_LIVE_API=1, quota not exhausted today,
                                     daily cap (DAILY_API_CAP) and per-run cap not reached
    3. call with timeout          -> on a retryable error (5xx/timeout) retry at most
                                     MAX_RETRIES times with exponential backoff (1s, 2s)
    4. success                    -> write cache, return
    5. any failure                -> record an event and move to the NEXT provider

If every provider fails it returns an empty, `degraded` result instead of raising: the graph
continues with what it has and the events end up in the brief's run notes.

Every live ATTEMPT (including retries) is counted in the persistent daily budget file,
because Jooble counts every request it receives.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from app.config import get_settings
from app.tools.providers.base import (
    BudgetExceededError,
    JobProvider,
    LiveCallsDisabledError,
    ProviderError,
    RateLimitedError,
    SearchQuery,
    SearchResult,
)
from app.tools.providers.registry import get_provider_chain

_lock = threading.Lock()  # guards the budget file across parallel tool calls / API threads


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()  # Jooble resets at midnight UTC


class BudgetTracker:
    """Persistent daily live-call counter: `.cache/api_budget.json`.

    Format: {"date": "2026-12-12", "calls": 5, "by_scope": {"jooble:IN": 3, ...},
             "exhausted": ["jooble:US"]}. A new UTC day resets everything.
    """

    def __init__(self, path: Path, daily_cap: int):
        self.path = path
        self.daily_cap = daily_cap

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
        except (OSError, json.JSONDecodeError):
            data = {}
        if data.get("date") != _today():
            data = {"date": _today(), "calls": 0, "by_scope": {}, "exhausted": []}
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(self.path)  # atomic on POSIX

    def snapshot(self) -> dict:
        """Current day's counters (for the CLI/API budget report)."""
        with _lock:
            data = self._read()
        return {**data, "cap": self.daily_cap, "remaining": max(0, self.daily_cap - data["calls"])}

    def reserve(self, scope: str) -> None:
        """Count one live call BEFORE making it; raise if the cap or quota is used up."""
        with _lock:
            data = self._read()
            if scope in data["exhausted"]:
                raise BudgetExceededError(f"{scope} quota already exhausted today (HTTP 429 earlier)")
            if data["calls"] >= self.daily_cap:
                raise BudgetExceededError(f"Daily live-call cap reached ({data['calls']}/{self.daily_cap})")
            data["calls"] += 1
            data["by_scope"][scope] = data["by_scope"].get(scope, 0) + 1
            self._write(data)

    def mark_exhausted(self, scope: str) -> None:
        """Remember a 429 so no further calls are wasted on that key today."""
        with _lock:
            data = self._read()
            if scope not in data["exhausted"]:
                data["exhausted"].append(scope)
            self._write(data)


class DiskCache:
    """JSON-file cache of SearchResults keyed by provider + normalised query + page."""

    def __init__(self, directory: Path):
        self.directory = directory

    def _path(self, provider: str, query: SearchQuery) -> Path:
        return self.directory / provider / f"{query.cache_key(provider)}.json"

    def get(self, provider: str, query: SearchQuery) -> SearchResult | None:
        path = self._path(provider, query)
        try:
            payload = json.loads(path.read_text())
            result = SearchResult.model_validate(payload["result"])
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            return None
        return result.model_copy(update={"from_cache": True})

    def put(self, provider: str, query: SearchQuery, result: SearchResult) -> None:
        path = self._path(provider, query)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cached_at": datetime.now(timezone.utc).isoformat(),
            "query": query.model_dump(),
            "result": result.model_dump(mode="json"),
        }
        path.write_text(json.dumps(payload, indent=1))


class GatewayResult(BaseModel):
    """What the @tool gets back: the result plus a human-readable trail of what happened."""

    result: SearchResult
    events: list[str] = Field(default_factory=list)  # e.g. "jooble: HTTP 503, retry 1/2"
    degraded: bool = False  # True if every provider failed and the result is empty
    live_calls: int = 0  # live attempts made by THIS search (for the per-run cap)


class JobsGateway:
    """Cache + budget + retry + fallback around an ordered provider chain."""

    def __init__(
        self,
        providers: list[JobProvider] | None = None,
        *,
        live_calls_used_this_run: int = 0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        s = get_settings()
        self.settings = s
        self.providers = providers if providers is not None else get_provider_chain()
        self.cache = DiskCache(s.cache_dir / "responses")
        self.budget = BudgetTracker(s.cache_dir / "api_budget.json", s.daily_api_cap)
        self.run_live_calls = live_calls_used_this_run  # carried in graph state between fetches
        self._sleep = sleep  # injectable so tests don't actually wait

    def _call_with_retries(self, provider: JobProvider, query: SearchQuery, events: list[str]) -> tuple[SearchResult, int]:
        """Call one provider; retry only retryable errors, with exponential backoff."""
        attempts = 0
        scope = provider.budget_scope(query)
        while True:
            if provider.is_live:
                if self.run_live_calls >= self.settings.run_live_call_cap:
                    raise BudgetExceededError(
                        f"Per-run live-call cap reached ({self.settings.run_live_call_cap})"
                    )
                self.budget.reserve(scope)
                self.run_live_calls += 1
            attempts += 1
            try:
                return provider.search(query), attempts
            except RateLimitedError as exc:
                if exc.scope:
                    self.budget.mark_exhausted(exc.scope)
                if not exc.retryable or attempts > self.settings.max_retries:
                    raise
                err: ProviderError = exc
            except ProviderError as exc:
                if not exc.retryable or attempts > self.settings.max_retries:
                    raise
                err = exc
            delay = self.settings.backoff_base_s * (2 ** (attempts - 1))
            events.append(f"{provider.name}: {err}; retry {attempts}/{self.settings.max_retries} in {delay:.0f}s")
            self._sleep(delay)

    def search(self, query: SearchQuery) -> GatewayResult:
        """Search through the chain. Never raises for provider problems."""
        events: list[str] = []
        live_before = self.run_live_calls
        for provider in self.providers:
            cached = self.cache.get(provider.name, query) if provider.is_live else None
            if cached is not None:
                events.append(f"{provider.name}: cache hit for '{query.keywords}' p{query.page} (no API call)")
                return GatewayResult(result=cached, events=events, live_calls=0)
            try:
                if provider.is_live and not self.settings.allow_live_api:
                    raise LiveCallsDisabledError("live calls disabled (ALLOW_LIVE_API!=1)")
                result, attempts = self._call_with_retries(provider, query, events)
            except ProviderError as exc:
                events.append(f"{provider.name}: {exc} -> trying next source")
                continue
            except Exception as exc:  # a provider bug must not crash the run
                events.append(f"{provider.name}: unexpected {type(exc).__name__}: {exc} -> trying next source")
                continue
            if provider.is_live:
                self.cache.put(provider.name, query, result)
                events.append(
                    f"{provider.name}: live call ok for '{query.keywords}' p{query.page} "
                    f"({len(result.postings)} postings, {attempts} attempt(s))"
                )
            return GatewayResult(result=result, events=events, live_calls=self.run_live_calls - live_before)

        events.append(f"all sources failed for '{query.keywords}' p{query.page}; continuing without it")
        return GatewayResult(
            result=SearchResult(postings=[], total_count=0, provider="none", page=query.page),
            events=events,
            degraded=True,
            live_calls=self.run_live_calls - live_before,
        )


def budget_report() -> dict:
    """Today's live-call usage (for `python -m app.cli --budget` and GET /budget)."""
    s = get_settings()
    return BudgetTracker(s.cache_dir / "api_budget.json", s.daily_api_cap).snapshot()
