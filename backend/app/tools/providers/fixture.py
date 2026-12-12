"""Offline provider that replays JSON fixtures (zero network, zero budget).

Fixture files live in backend/fixtures/*.json and use the Jooble response shape plus a
`meta` block describing which queries they answer:

    {"meta": {"name": "...", "keywords": ["data analyst", ...], "location": "bangalore",
              "country": "IN", "synthetic": true},
     "totalCount": 416, "jobs": [ {Jooble-shaped job}, ... ]}

Matching: pick the fixture whose location matches the query and whose keywords share the
most words with the query; then rank its jobs by title overlap with the query keywords and
paginate. Unknown queries return an empty result (exactly what a real API does for a role
nobody is hiring for), which exercises the broaden/fallback paths.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.geo import country_for_location, is_broad_location
from app.tools.providers.base import JobProvider, SearchQuery, SearchResult
from app.tools.providers.jooble import jooble_job_to_posting

_STOP = {"and", "or", "the", "of", "in", "senior", "junior", "sr", "jr", "lead", "i", "ii", "iii", "-", "&"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9+#]+", text.lower()) if t and t not in _STOP}


@lru_cache(maxsize=8)
def _load_fixtures(directory: str) -> tuple[dict[str, Any], ...]:
    out = []
    for path in sorted(Path(directory).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and "meta" in data and "jobs" in data:
            data["meta"]["file"] = path.name
            out.append(data)
    return tuple(out)


def _location_matches(query_loc: str, fixture_loc: str) -> bool:
    q, f = _tokens(query_loc), _tokens(fixture_loc)
    aliases = {"bengaluru": "bangalore", "gurugram": "gurgaon", "bombay": "mumbai"}
    q = {aliases.get(t, t) for t in q}
    f = {aliases.get(t, t) for t in f}
    return bool(q & f)


def _date_shift(meta: dict[str, Any]):
    """Synthetic fixtures are dated relative to `anchor_date`; shift them so the anchor is
    today, keeping recency stats meaningful whenever the demo runs. Recorded live fixtures
    have no anchor and keep their real dates."""
    anchor = meta.get("anchor_date")
    if not anchor or not meta.get("synthetic"):
        return None
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    return today - datetime.fromisoformat(anchor)


class FixtureProvider(JobProvider):
    """Replays synthetic (or recorded) Jooble-shaped fixtures from disk."""

    name = "fixture"
    is_live = False

    def __init__(self, directory: Path | str | None = None):
        self.directory = str(directory or get_settings().fixtures_dir)

    def _best_fixture(self, query: SearchQuery) -> dict[str, Any] | None:
        q_words = _tokens(query.keywords)
        best, best_score = None, 0
        for fx in _load_fixtures(self.directory):
            meta = fx["meta"]
            if not _location_matches(query.location, meta.get("location", "")):
                continue
            score = max((len(q_words & _tokens(k)) for k in meta.get("keywords", [])), default=0)
            # Ties go to the alphabetically first file, so the synthetic sets take precedence
            # over recorded live responses (named live_jooble_*.json) for the same query.
            if score > best_score:
                best, best_score = fx, score
        return best

    def search(self, query: SearchQuery) -> SearchResult:
        fx = self._best_fixture(query)
        if fx is None:
            return SearchResult(postings=[], total_count=0, provider=self.name, page=query.page)
        q_words = _tokens(query.keywords)
        jobs = fx["jobs"]
        # A city query against a state-wide fixture ("Austin" vs Texas) keeps only that
        # city's jobs, if any match; otherwise the whole fixture region is returned.
        if not is_broad_location(query.location):
            in_city = [j for j in jobs if _location_matches(query.location, j.get("location") or "")]
            if in_city:
                jobs = in_city
        # Rank by title overlap with the query (stable, so pagination is deterministic) and
        # keep only jobs sharing at least one word with the query, like a keyword search.
        scored = [(len(q_words & _tokens(j.get("title", ""))), i, j) for i, j in enumerate(jobs)]
        matched = [j for s, i, j in sorted(scored, key=lambda x: (-x[0], x[1])) if s > 0]
        start = (query.page - 1) * query.results_per_page
        page_jobs = matched[start : start + query.results_per_page]
        country = fx["meta"].get("country") or country_for_location(query.location)
        postings = [jooble_job_to_posting(j, country, source=self.name) for j in page_jobs]
        shift = _date_shift(fx["meta"])
        if shift:
            for p in postings:
                if p.posted_at is not None:
                    p.posted_at = p.posted_at + shift
        return SearchResult(
            postings=postings,
            total_count=len(matched),
            provider=self.name,
            page=query.page,
        )
