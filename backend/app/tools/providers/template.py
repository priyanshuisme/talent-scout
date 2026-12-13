"""TEMPLATE: how to add a new jobs provider (JSearch, Reed, ...). adzuna.py is a real example.

Adding a provider = THIS ONE FILE + ONE LINE in registry.py. Nothing else changes: the
gateway adds caching, budget, retries and fallback; the @tool and the graph only ever see
`SearchQuery` / `SearchResult` / `Posting`.

Steps:
1. Copy this file to `providers/<name>.py` and rename the class.
2. Set `name` (used in JOBS_SOURCES) and `is_live = True` if it calls the network.
3. In `search`: build the provider request from `SearchQuery`, call it, map HTTP failures to
   the normalised errors, and map each result item to a `Posting` (use
   `app.salary.parse_salary` if pay is free text, or fill salary_min/max directly if the API
   returns numbers).
4. Override `budget_scope` if the provider has per-region quotas (see jooble.py).
5. Register it: `PROVIDERS["<name>"] = <Class>` in registry.py.
6. Enable it: `JOBS_SOURCES=<name>,jooble,fixture` in .env.

This stub is registered as "template" so the registry tests can prove the plug-in path
works; it returns a single obviously-fake posting and never touches the network.
"""

from __future__ import annotations

from app.tools.providers.base import JobProvider, Posting, SearchQuery, SearchResult


class TemplateProvider(JobProvider):
    """Example provider. Replace the body of `search` with a real API call."""

    name = "template"
    is_live = False  # set True for a real network API so the gateway enforces the budget

    def search(self, query: SearchQuery) -> SearchResult:
        # Real provider sketch (Adzuna-style):
        #   resp = httpx.get(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/{query.page}",
        #                    params={"app_id": ..., "app_key": ..., "what": query.keywords,
        #                            "where": query.location, "results_per_page": query.results_per_page})
        #   if resp.status_code == 429: raise RateLimitedError("...", retryable=True)
        #   if resp.status_code >= 500: raise TransientProviderError("...")
        #   items = resp.json()["results"]
        #   postings = [Posting(id=f"adzuna:{it['id']}", title=it["title"],
        #                       company=it["company"]["display_name"], salary_min=it.get("salary_min"),
        #                       salary_max=it.get("salary_max"), currency="GBP", period="year",
        #                       source=self.name, ...) for it in items]
        posting = Posting(
            id=f"template:{query.keywords.lower()}:{query.page}",
            title=f"{query.keywords} (template provider)",
            company="Example Co",
            location=query.location,
            snippet="Placeholder posting from the template provider.",
            source=self.name,
        )
        return SearchResult(postings=[posting], total_count=1, provider=self.name, page=query.page)
