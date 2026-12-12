"""The jobs search exposed to the LLM as a LangChain @tool.

`fetch_postings` binds `search_jobs` to the chat model, so the MODEL chooses the arguments
(keywords, location, country, page) for each call. Executing the call always goes through
`JobsGateway` (cache, budget, retries, fallback), never a provider directly.

The tool is created per fetch by `make_search_jobs_tool(gateway)` so that it shares the
run's gateway (and therefore the run's live-call counter) without any global state.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from app.tools.gateway import JobsGateway
from app.tools.providers.base import SearchQuery


class SearchJobsArgs(BaseModel):
    """Arguments the model fills in for one search call."""

    keywords: str = Field(description="One job title variant from the approved plan, e.g. 'Data Analyst'")
    location: str = Field(description="Location exactly as in the approved plan, e.g. 'Bangalore'")
    country: str | None = Field(default=None, description="ISO-2 country code, e.g. 'IN' or 'US'")
    page: int = Field(default=1, ge=1, le=2, description="Results page, 1 or 2 (max 2 pages per search)")


def make_search_jobs_tool(gateway: JobsGateway) -> BaseTool:
    """Build the `search_jobs` tool bound to one run's gateway."""

    @tool("search_jobs", args_schema=SearchJobsArgs)
    def search_jobs(keywords: str, location: str, country: str | None = None, page: int = 1) -> dict[str, Any]:
        """Search job postings for one title variant and location. Returns normalised
        postings, the provider-reported total and a log of cache/fallback events."""
        query = SearchQuery(keywords=keywords, location=location, country=country, page=page)
        out = gateway.search(query)
        return {
            "postings": [p.model_dump(mode="json") for p in out.result.postings],
            "total_count": out.result.total_count,
            "provider": out.result.provider,
            "from_cache": out.result.from_cache,
            "events": out.events,
            "degraded": out.degraded,
            "live_calls": out.live_calls,
        }

    return search_jobs
