"""ONE live Jooble request to verify the real response shape (costs exactly 1 call).

    python scripts/verify_jooble_shape.py --i-have-permission

- Counts the call in the persistent daily budget (refuses if the cap is reached).
- Saves the RAW response to .cache/raw/recorded/live_jooble_<slug>.json (gitignored: raw job-board
  responses are never committed, see Jooble's terms). Replay it offline with
  FixtureProvider(".cache/raw/recorded").
- Seeds the gateway cache for the same query, so the next live CLI run for this query does
  not spend a second call.
- Prints a shape report: top-level keys, field types, sample salary strings, page size.
Never loops, never retries.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.tools.gateway import BudgetTracker, DiskCache  # noqa: E402
from app.tools.providers.base import SearchQuery  # noqa: E402
from app.tools.providers.jooble import JOOBLE_HOSTS, jooble_keys_from_env, parse_jooble_response  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keywords", default="Data Analyst")
    ap.add_argument("--location", default="Bangalore")
    ap.add_argument("--country", default="IN")
    ap.add_argument("--i-have-permission", action="store_true", help="Required: this spends 1 live call")
    args = ap.parse_args()
    if not args.i_have_permission:
        print("Refusing: pass --i-have-permission (this spends 1 Jooble call).")
        return 2

    s = get_settings()
    country = args.country.upper()
    key = jooble_keys_from_env().get(country)
    if not key:
        print(f"No JOOBLE_KEY_{country} configured.")
        return 2
    query = SearchQuery(keywords=args.keywords, location=args.location, country=country, page=1)
    budget = BudgetTracker(s.cache_dir / "api_budget.json", s.daily_api_cap)
    budget.reserve(f"jooble:{country}")  # count BEFORE calling; raises if over the cap

    host = JOOBLE_HOSTS.get(country, f"{country.lower()}.jooble.org")
    body = {"keywords": query.keywords, "location": query.location, "page": 1, "ResultOnPage": query.results_per_page}
    resp = httpx.post(f"https://{host}/api/{key}", json=body, timeout=s.http_timeout_s)
    print(f"HTTP {resp.status_code} from https://{host}/api/***  (1 live call used)")
    if resp.status_code != 200:
        print(resp.text[:500].replace(key, "***"))
        return 1
    data = resp.json()

    jobs = data.get("jobs") or []
    print(f"top-level keys: {sorted(data)}")
    print(f"totalCount={data.get('totalCount')}  jobs on page 1={len(jobs)} (requested ResultOnPage={query.results_per_page})")
    types: dict[str, Counter] = {}
    for j in jobs:
        for k, v in j.items():
            types.setdefault(k, Counter())[type(v).__name__] += 1
    for k, c in sorted(types.items()):
        print(f"  {k:10} {dict(c)}")
    salaries = [j.get("salary") for j in jobs]
    print(f"salary non-empty: {sum(1 for x in salaries if x)}/{len(jobs)}; samples: {[x for x in salaries if x][:12]}")
    print(f"updated samples: {[j.get('updated') for j in jobs[:3]]}")

    slug = f"{query.keywords}_{query.location}".lower().replace(" ", "_")
    out = s.cache_dir / "raw" / "recorded" / f"live_jooble_{slug}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "name": f"live_jooble_{slug}",
        "synthetic": False,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "request": body,
        "keywords": [query.keywords.lower()],
        "location": query.location.lower(),
        "country": country,
    }
    out.write_text(json.dumps({"meta": meta, **data}, indent=1, ensure_ascii=False))
    print(f"saved raw response -> {out}")

    result = parse_jooble_response(data, country, page=1)
    DiskCache(s.cache_dir / "responses").put("jooble", query, result)
    print(f"seeded gateway cache for jooble '{query.keywords}' / '{query.location}' p1 ({len(result.postings)} postings)")
    snap = budget.snapshot()
    print(f"budget today: {snap['calls']}/{snap['cap']} ({snap['by_scope']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
