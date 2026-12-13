"""Re-parse every recorded raw Jooble response into the gateway cache (ZERO live calls).

    python scripts/rebuild_cache.py

Use after changing the Jooble translator or salary parser: cached results were parsed by
the old code, and this re-applies the new code to responses we already paid for.
Also accepts recorded responses (.cache/raw/recorded/live_jooble_*.json) that carry a `meta.request`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.tools.gateway import DiskCache  # noqa: E402
from app.tools.providers.base import SearchQuery  # noqa: E402
from app.tools.providers.jooble import parse_jooble_response  # noqa: E402


def main() -> int:
    s = get_settings()
    cache = DiskCache(s.cache_dir / "responses")
    n = 0
    for path in sorted((s.cache_dir / "raw" / "jooble").glob("*.json")):
        rec = json.loads(path.read_text())
        query = SearchQuery.model_validate(rec["query"])
        cache.put("jooble", query, parse_jooble_response(rec["body"], rec["country"], query.page))
        n += 1
    for path in sorted((s.cache_dir / "raw" / "recorded").glob("live_jooble_*.json")):
        data = json.loads(path.read_text())
        meta, req = data["meta"], data["meta"].get("request", {})
        query = SearchQuery(keywords=req["keywords"], location=req["location"], country=meta["country"],
                            page=req.get("page", 1), results_per_page=req.get("ResultOnPage", 100))
        cache.put("jooble", query, parse_jooble_response(data, meta["country"], query.page))
        n += 1
    print(f"re-parsed {n} recorded response(s) into {s.cache_dir / 'responses'} (0 live calls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
