# Jooble REST API reference (verified against help.jooble.org REST API docs, Nov 2026)

Read this before writing or changing `backend/app/tools/providers/jooble.py`.

## Quota and regional keys (IMPORTANT)
- Limit: 100 requests/day PER KEY, i.e. per country (a US key and an India key each get 100). Resets at midnight UTC.
  Higher limits can be requested from Jooble support. Every live call counts. Follow the budget rules in PLAN.md.
- The key arrives by email after signing up on the country's /api/about page (check spam).
- **Each country domain needs its OWN key.** A key issued on jooble.org works for US jobs only.
  Other countries need a key registered on that country's domain, e.g. https://in.jooble.org/api/about (India),
  https://uk.jooble.org/api/about, https://de.jooble.org/api/about.
- The base URL host follows the key's domain: `https://jooble.org/api/{key}` (US), `https://in.jooble.org/api/{key}` (India).
- So the provider takes a mapping country -> (host, key) from env, e.g. JOOBLE_KEY_US, JOOBLE_KEY_IN.
  If no key exists for the requested country, the provider must raise a clear "unsupported country" error so the
  fallback chain (cache / fixtures / next provider) takes over. Never send a US key to another country's host.

## Request
`POST https://{country-host}/api/{API_KEY}`   header `Content-Type: application/json`   (use HTTPS)

| Field | Type | Required | Notes |
|---|---|---|---|
| keywords | string | yes | job title / keywords (comma-separated variants appear to be accepted) |
| location | string | yes | city, region or country |
| radius | string | no | km; allowed: 0, 4, 8, 16, 26, 40, 80 |
| salary | integer | no | minimum salary threshold |
| page | integer | no | default 1 |
| ResultOnPage | integer | no | jobs per page (PascalCase!). No documented default or max, verify with one real call |
| SearchMode | integer | no | default 0 (PascalCase!) |
| companysearch | boolean | no | true = search company names only |

Example body: `{ "keywords": "Data Analyst", "location": "Bangalore", "page": 1 }`

## Response (200 OK)
```json
{
  "totalCount": 412,
  "jobs": [
    {
      "id": 1234567890,
      "title": "Sales Manager",
      "location": "Kyiv",
      "snippet": "This is a great opportunity to join our team...",
      "salary": "17,600 UAH",
      "source": "jooble",
      "type": "Full-time",
      "link": "https://ua.jooble.org/jdp/12345",
      "company": "ABC Corp",
      "updated": "2023-09-15T12:55:35.3870000"
    }
  ]
}
```
- `totalCount`: total matches (use it to decide whether more pages exist; do NOT blindly page through).
- `id`: integer. `snippet`: SHORT excerpt only, not the full description (so skill extraction is limited).
- `salary`: ONE free-text string, documented as `{min} - {max} {currency}`, but often EMPTY, and may be a single number
  ("17,600 UAH"), may use thousands separators (`,` or `.`), and may not state the period (hourly/monthly/annual).
  Period must be inferred (magnitude heuristics) and flagged as an assumption.
- `updated`: ISO timestamp with 7 fractional digits (parse tolerantly, e.g. truncate to 6 digits).
- `source`: originating site. `type`: Full-time / Part-time / etc, may be empty. Treat every field as possibly missing/null.

## Errors
- 200 OK success. 403 Access Denied = invalid or missing key (a wrong-country key may look like this). Do not retry.
- 404 = endpoint/resource not found (check host and path). Do not retry.
- 429 = DAILY LIMIT EXCEEDED. Do NOT retry (it will not recover until midnight UTC): mark that country's provider as
  exhausted for the day and fall back to cache/fixtures/next provider.
- 5xx / timeouts: retry at most 2 times with backoff, then fall back.
- Never log the full URL (the key is inside the path): redact the key in all errors and logs.

## Unverified, confirm with ONE real call (ask the author first)
- Max useful ResultOnPage, how deep pagination goes, how `location` strings like "Bangalore" vs "Bengaluru" behave,
  what India salary strings look like (e.g. "₹", "INR", lakh/LPA). Save that first real response as a fixture.
