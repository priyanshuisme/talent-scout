"""Every number in the brief is computed here, in plain Python, from real postings.

The LLM never produces a count, a salary or a percentage. This module provides:
- dedupe (title + company + location, normalised)
- relevance filtering against the approved title variants
- demand: counts, recency, top employers
- compensation: one currency, one period (annual), median and middle 50% (IQR),
  share of postings that disclose pay
- a rule-based hiring outlook label (see `hiring_outlook`)
"""

from __future__ import annotations

import re
import statistics
from fractions import Fraction
from collections import Counter
from datetime import datetime, timezone
from typing import Iterable

from pydantic import BaseModel, Field

from app.salary import FX_DATE, annualise, convert_currency, format_money
from app.tools.providers.base import Posting

# Sanity bounds on an ANNUAL salary in USD-equivalent. Outside this range a value is almost
# certainly a parsing problem (e.g. a phone number or "2 openings") and is excluded and counted.
MIN_ANNUAL_USD = 1_500
MAX_ANNUAL_USD = 1_500_000

_SENIORITY = {
    "senior", "sr", "junior", "jr", "lead", "principal", "staff", "associate", "head", "chief",
    "i", "ii", "iii", "iv", "1", "2", "3", "entry", "level", "mid", "intern", "trainee",
}


def pct(numerator: int, denominator: int) -> str:
    """Whole-number percentage from COUNTS, rounded half-to-even on the exact fraction.

    Every percentage in the brief goes through this, and the frontend uses the identical rule
    (frontend/src/lib/format.ts `pctOf`), so the dashboard and the brief can never disagree
    (e.g. 23/38 is 61% everywhere; rounding a pre-rounded 0.605 gave 60% in Python, 61% in JS)."""
    if not denominator:
        return "0%"
    return f"{round(Fraction(100 * numerator, denominator))}%"


# --------------------------------------------------------------------------- normalising
def norm_text(s: str | None) -> str:
    """Lower-case, strip punctuation, collapse whitespace: 'Data  Analyst ' == 'data analyst'."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w+#/ ]+", " ", (s or "").lower())).strip()


def title_tokens(title: str | None) -> set[str]:
    """Meaningful words of a title (seniority words removed). '/' separates words, so
    'Data Expert/Data Analyst' contains both 'data' and 'analyst'."""
    return {t for t in norm_text((title or "").replace("/", " ")).split() if t not in _SENIORITY}


CITY_ALIASES = {"bengaluru": "bangalore", "gurugram": "gurgaon", "bombay": "mumbai", "new delhi": "delhi", "nyc": "new york"}


def norm_location(loc: str | None) -> str:
    """City part only, with aliases: 'Bengaluru, Karnataka' == 'Bangalore' and 'Austin, TX' == 'Austin, Texas'."""
    city = norm_text((loc or "").split(",")[0])
    return CITY_ALIASES.get(city, city)


_LEGAL_SUFFIX = re.compile(r"\b(inc|llc|llp|ltd|limited|pvt|private|corp|corporation|co|plc|gmbh|pte|sa|ag)\b")
_COUNTRY_WORDS = {"india", "usa", "us", "uk"}


def norm_company(name: str | None) -> str:
    """Grouping key for employers: 'Synopsys Inc' == 'Synopsys', 'base-power' == 'Base Power',
    'Genpact India Pvt. Ltd.' == 'Genpact', 'JPMorgan Chase & Co.' == 'JPMorgan Chase'."""
    text = norm_text((name or "").replace("-", " ").replace("_", " ").replace("&", " "))
    words = _LEGAL_SUFFIX.sub(" ", text).split()
    while len(words) > 1 and words[-1] in _COUNTRY_WORDS:
        words.pop()
    return " ".join(words) or text


def dedupe_key(p: Posting) -> tuple[str, str, str]:
    """Postings syndicated across boards share title + company + location (case/space/alias-insensitive)."""
    return (norm_text(p.title), norm_company(p.company), norm_location(p.location))


def dedupe(postings: Iterable[Posting]) -> tuple[list[Posting], int]:
    """Remove duplicates, keeping the copy with the most information (salary, date).

    Returns (unique postings in first-seen order, number removed).
    """
    best: dict[tuple[str, str, str], Posting] = {}
    order: list[tuple[str, str, str]] = []
    total = 0
    for p in postings:
        total += 1
        key = dedupe_key(p)
        if key not in best:
            best[key] = p
            order.append(key)
            continue
        cur = best[key]
        score_new = (p.salary_min is not None) + (p.posted_at is not None)
        score_cur = (cur.salary_min is not None) + (cur.posted_at is not None)
        if score_new > score_cur:
            best[key] = p
    unique = [best[k] for k in order]
    return unique, total - len(unique)


# --------------------------------------------------------------------------- relevance
def is_relevant(p: Posting, title_variants: list[str]) -> bool:
    """A posting is relevant if its title contains ALL meaningful words of at least one
    approved title variant (seniority ignored). 'Senior Data Analyst' matches 'Data Analyst';
    'Civil Engineer' does not match 'Software Engineer'. Simple, explainable, no LLM."""
    words = title_tokens(p.title)
    for v in title_variants:
        need = title_tokens(v)
        if need and need <= words:
            return True
    return False


def filter_relevant(postings: list[Posting], title_variants: list[str]) -> list[Posting]:
    """Keep only postings relevant to the plan's title variants."""
    return [p for p in postings if is_relevant(p, title_variants)]


# --------------------------------------------------------------------------- seniority
# Relevance ignores seniority words (so "Senior Data Analyst" counts for "Data Analyst"). Two
# corrections keep the numbers honest:
# 1. Intern/trainee pay is a stipend, not a salary: those postings count as demand but are left
#    out of the pay figures (unless the user asked about interns).
# 2. If the user asked for a seniority, postings whose title clearly says the opposite level are
#    dropped ("Junior ... Intern" for a Senior request).
INTERN_WORDS = {"intern", "interns", "internship", "trainee", "apprentice", "apprenticeship"}
JUNIOR_WORDS = {"junior", "jr", "entry", "graduate", "fresher"} | INTERN_WORDS
SENIOR_WORDS = {"senior", "sr", "lead", "principal", "staff", "head"}
SENIOR_REQUESTS = {"senior", "sr", "lead", "principal", "staff"}
JUNIOR_REQUESTS = {"junior", "jr", "entry", "entry-level", "graduate"}


def _title_words(title: str | None) -> set[str]:
    return set(norm_text((title or "").replace("/", " ").replace("-", " ")).split())


def is_intern(p: Posting) -> bool:
    """Internship / trainee / apprentice posting (stipend, not a salary)."""
    return bool(_title_words(p.title) & INTERN_WORDS)


def wants_interns(role: str | None, seniority: str | None) -> bool:
    """True if the user is asking about interns/trainees themselves."""
    return bool(_title_words(f"{role or ''} {seniority or ''}") & INTERN_WORDS)


def seniority_conflict(p: Posting, requested: str | None) -> bool:
    """True if the title's level clearly contradicts the requested seniority.
    Senior/lead request: junior, entry, graduate and intern titles conflict.
    Junior request: senior, lead, principal, staff and head titles conflict.
    Mid-level or no seniority: nothing is dropped."""
    req = (requested or "").strip().lower()
    words = _title_words(p.title)
    if req in SENIOR_REQUESTS:
        return bool(words & JUNIOR_WORDS)
    if req in JUNIOR_REQUESTS:
        return bool(words & SENIOR_WORDS)
    return False


# --------------------------------------------------------------------------- demand
class RecencyStats(BaseModel):
    n_with_date: int = 0
    last_7_days: int = 0
    last_30_days: int = 0
    older_than_30_days: int = 0
    share_last_30_days: float | None = None  # of postings with a date
    median_age_days: float | None = None
    newest: datetime | None = None
    oldest: datetime | None = None
    age_buckets: list[dict] = Field(default_factory=list)  # [{"label": "0-7 days", "count": n}, ...] for charts


AGE_BANDS = [(0, 7, "0-7 days"), (7, 14, "8-14 days"), (14, 30, "15-30 days"), (30, 60, "31-60 days"),
             (60, float("inf"), "60+ days")]


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def recency_stats(postings: list[Posting], as_of: datetime | None = None) -> RecencyStats:
    """How fresh the demand is. `as_of` defaults to now (UTC).

    The date is Jooble's `updated` field: when the ad was posted OR last refreshed, not
    necessarily first published. The brief therefore says "posted or refreshed"."""
    now = _aware(as_of or datetime.now(timezone.utc))
    dates = [_aware(p.posted_at) for p in postings if p.posted_at]
    if not dates:
        return RecencyStats()
    ages = [max(0.0, (now - d).total_seconds() / 86400) for d in dates]
    last7 = sum(a <= 7 for a in ages)
    last30 = sum(a <= 30 for a in ages)
    return RecencyStats(
        n_with_date=len(dates),
        last_7_days=last7,
        last_30_days=last30,
        older_than_30_days=len(dates) - last30,
        share_last_30_days=last30 / len(dates),  # full precision; format with pct(counts)
        median_age_days=round(statistics.median(ages), 1),
        newest=max(dates),
        oldest=min(dates),
        age_buckets=[{"label": label, "count": sum(lo < a <= hi or (lo == 0 and a == 0) for a in ages)}
                     for lo, hi, label in AGE_BANDS],
    )


def top_employers(postings: list[Posting], k: int = 10) -> list[tuple[str, int]]:
    """Most frequent employers. Name variants are grouped (norm_company); the most common
    spelling is displayed, preferring one that is not all lower-case ('Base Power' over 'base-power')."""
    spellings: dict[str, Counter[str]] = {}
    counts: Counter[str] = Counter()
    for p in postings:
        if not p.company:
            continue
        key = norm_company(p.company)
        spellings.setdefault(key, Counter())[p.company.strip()] += 1
        counts[key] += 1

    def display(key: str) -> str:
        return max(spellings[key].items(), key=lambda kv: (not kv[0].islower(), kv[1], -len(kv[0])))[0]

    return [(display(key), n) for key, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:k]]


# --------------------------------------------------------------------------- compensation
def quartiles(values: list[float]) -> tuple[float, float, float]:
    """(p25, median, p75) using the inclusive method (matches Excel QUARTILE.INC).

    The 'middle 50%' reported in the brief is [p25, p75]. One value -> all three equal.
    """
    if not values:
        raise ValueError("quartiles() needs at least one value")
    if len(values) == 1:
        return values[0], values[0], values[0]
    q1, q2, q3 = statistics.quantiles(sorted(values), n=4, method="inclusive")
    return q1, q2, q3


def annual_salary(p: Posting, target_currency: str) -> float | None:
    """Midpoint of the posting's range, annualised and converted to `target_currency`.
    None if pay is not disclosed or the currency is unknown."""
    if p.salary_min is None and p.salary_max is None:
        return None
    if not p.currency or not p.period:
        return None
    lo = p.salary_min if p.salary_min is not None else p.salary_max
    hi = p.salary_max if p.salary_max is not None else p.salary_min
    mid = annualise((lo + hi) / 2, p.period)  # type: ignore[operator]
    return convert_currency(mid, p.currency, target_currency)


class SalaryStats(BaseModel):
    currency: str
    period: str = "year"
    n_postings: int = 0  # postings considered
    n_disclosed: int = 0  # postings with a usable salary
    disclosure_share: float = 0.0
    median: float | None = None
    p25: float | None = None
    p75: float | None = None
    min: float | None = None
    max: float | None = None
    n_period_inferred: int = 0  # salaries whose hour/month/year was guessed from magnitude
    n_converted: int = 0  # salaries converted from another currency (static FX table)
    n_hourly_or_monthly: int = 0  # annualised from hourly/daily/weekly/monthly pay
    n_excluded: int = 0  # unusable: unknown currency or outside sanity bounds
    fx_date: str = FX_DATE
    histogram: list[dict] = Field(default_factory=list)  # [{"lo", "hi", "count"}] annual pay buckets for charts

    def band(self) -> str | None:
        """'₹8.0 L - ₹14.0 L' style middle-50% band, or None when there is no pay data."""
        if self.p25 is None or self.p75 is None:
            return None
        return f"{format_money(self.p25, self.currency)} - {format_money(self.p75, self.currency)}"


def salary_stats(postings: list[Posting], target_currency: str) -> SalaryStats:
    """Median / IQR / disclosure share, all in ONE currency per YEAR."""
    values: list[float] = []
    st = SalaryStats(currency=target_currency, n_postings=len(postings))
    for p in postings:
        if p.salary_min is None and p.salary_max is None:
            continue
        val = annual_salary(p, target_currency)
        usd = convert_currency(val, target_currency, "USD") if val is not None else None
        if val is None or usd is None or not (MIN_ANNUAL_USD <= usd <= MAX_ANNUAL_USD):
            st.n_excluded += 1
            continue
        values.append(val)
        st.n_period_inferred += int(p.period_inferred)
        st.n_converted += int(p.currency != target_currency)
        st.n_hourly_or_monthly += int(p.period != "year")
    st.n_disclosed = len(values)
    st.disclosure_share = len(values) / len(postings) if postings else 0.0
    if values:
        st.p25, st.median, st.p75 = (round(v, 2) for v in quartiles(values))
        st.min, st.max = round(min(values), 2), round(max(values), 2)
        st.histogram = salary_histogram(values)
    return st


def _nice_step(raw: float) -> float:
    """Round a bucket width up to 1, 2, 2.5 or 5 x 10^k so bucket edges are readable."""
    import math

    exp = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * exp:
            return m * exp
    return 10 * exp


def salary_histogram(values: list[float], max_bins: int = 8) -> list[dict]:
    """Equal-width buckets with 'nice' edges covering all salaries (computed here, not in the UI)."""
    if not values:
        return []
    lo, hi = min(values), max(values)
    if lo == hi:
        return [{"lo": round(lo, 2), "hi": round(hi, 2), "count": len(values)}]
    step = _nice_step((hi - lo) / max_bins)
    start = (lo // step) * step
    edges = []
    edge = start
    while edge <= hi:
        edges.append(edge)
        edge += step
    buckets = [{"lo": e, "hi": e + step, "count": 0} for e in edges]
    for v in values:
        idx = min(int((v - start) // step), len(buckets) - 1)
        buckets[idx]["count"] += 1
    return buckets


def pick_currency(requested: str | None, country_default: str | None, postings: list[Posting]) -> str:
    """Report currency: what the user asked for > the location's currency > most common in data > USD."""
    if requested:
        return requested.upper()
    if country_default:
        return country_default
    seen = Counter(p.currency for p in postings if p.currency)
    return seen.most_common(1)[0][0] if seen else "USD"


# --------------------------------------------------------------------------- overall
class MarketStats(BaseModel):
    """All computed numbers for one run (the evidence behind the brief)."""

    n_fetched: int = 0  # postings returned by the jobs tool (before dedupe)
    n_duplicates_removed: int = 0
    n_unique: int = 0
    n_relevant: int = 0  # postings actually analysed
    distinct_employers: int = 0
    top_employers: list[tuple[str, int]] = Field(default_factory=list)
    top5_employer_share: float | None = None
    top5_employer_count: int = 0  # postings by the top 5 employers (numerator of the share)
    n_with_company: int = 0  # postings that name an employer (denominator of the share)
    recency: RecencyStats = Field(default_factory=RecencyStats)
    salary: SalaryStats
    top_skills: list[tuple[str, int]] = Field(default_factory=list)  # (skill, n postings mentioning it)
    n_postings_with_skills: int = 0
    sources: dict[str, int] = Field(default_factory=dict)  # provider -> postings (e.g. jooble vs fixture)
    n_interns_excluded_from_pay: int = 0  # intern/trainee postings left out of the pay figures (stipends)
    market_total: int | None = None  # job board's own match count (largest page-1 totalCount of the plan's titles)
    est_market_openings: int | None = None  # market_total x share of fetched postings that were relevant


def market_stats(
    relevant: list[Posting], currency: str, as_of: datetime | None = None, *, include_interns_in_pay: bool = False
) -> MarketStats:
    """Demand + compensation numbers for the relevant postings (skills are merged in later).
    Interns/trainees count as demand but are left out of the pay figures unless asked for."""
    pay_pool = relevant if include_interns_in_pay else [p for p in relevant if not is_intern(p)]
    employers = top_employers(relevant, k=10)
    distinct = len({norm_company(p.company) for p in relevant if p.company})
    top5 = sum(n for _, n in employers[:5])
    with_company = sum(1 for p in relevant if p.company)
    return MarketStats(
        n_relevant=len(relevant),
        distinct_employers=distinct,
        top_employers=employers,
        top5_employer_share=top5 / with_company if with_company else None,
        top5_employer_count=top5,
        n_with_company=with_company,
        recency=recency_stats(relevant, as_of),
        salary=salary_stats(pay_pool, currency),
        sources=dict(Counter(p.source for p in relevant)),
        n_interns_excluded_from_pay=len(relevant) - len(pay_pool),
    )


def estimate_openings(market_total: int | None, n_relevant: int, n_unique: int) -> int | None:
    """How many relevant openings the whole market has, not just the pages we read.

    The job board reports how many postings match the search (`market_total`), but we read at most
    3 titles x 2 pages, so `n_relevant` is capped by our own fetch depth. Scaling the board's total by
    the share of fetched postings that turned out relevant gives a rough market size. Never below
    what we actually saw. None when the board gave no total."""
    if not market_total or not n_unique:
        return None
    return max(n_relevant, round(market_total * n_relevant / n_unique))


# Outlook thresholds (demand-side proxies; we have no talent-supply data, see README limitations)
NICHE_MAX_OPENINGS = 10  # fewer openings than this in the whole market = specialised niche
COMPETITIVE_MIN_OPENINGS = 50  # this many openings = an active market
COMPETITIVE_MIN_EMPLOYERS = 15  # ...spread across many employers = they compete for the same people
COMPETITIVE_MIN_FRESH_SHARE = 0.5  # ...and at least half posted or refreshed in the last 30 days
NO_EVIDENCE_REASON = "no relevant postings were found, so there is no market evidence: this label is a default, not a finding"


def hiring_outlook(st: MarketStats) -> tuple[str, list[str]]:
    """Rule-based label: exactly one of Favourable / Competitive / Hard to fill.

    Volume = the estimated openings in the whole market (`est_market_openings`, from the job board's
    own total), falling back to the postings we analysed when the board gave no total.
    0. No relevant postings at all -> 'Hard to fill' as a DEFAULT, with a reason that says there is no
       evidence (the schema requires one label; the brief never presents it as a finding).
    1. Very few openings -> 'Hard to fill': the role is specialised, so the talent pool is likely
       small and hires take longer (low-volume niche).
    2. Many openings, many employers, mostly fresh -> 'Competitive': employers are chasing the same
       profile, so pay and ad quality decide who hires.
    3. Otherwise -> 'Favourable': demand is moderate or concentrated in a few employers, so standard
       pay should be competitive.
    Returns (label, the signals that drove it) so the brief can explain it.
    """
    if st.n_relevant == 0:
        return "Hard to fill", ["0 relevant postings", NO_EVIDENCE_REASON]
    fresh = st.recency.share_last_30_days or 0.0
    volume = st.est_market_openings or st.n_relevant
    signals = [f"{st.n_relevant} relevant postings analysed"]
    if st.est_market_openings:
        signals.append(f"about {st.est_market_openings} matching openings on the job board")
    signals += [
        f"{st.distinct_employers} distinct employers",
        f"{pct(st.recency.last_30_days, st.recency.n_with_date)} posted or refreshed in the last 30 days",
    ]
    if volume < NICHE_MAX_OPENINGS:
        return "Hard to fill", signals + [f"fewer than {NICHE_MAX_OPENINGS} openings: specialised niche"]
    if (
        volume >= COMPETITIVE_MIN_OPENINGS
        and st.distinct_employers >= COMPETITIVE_MIN_EMPLOYERS
        and fresh >= COMPETITIVE_MIN_FRESH_SHARE
    ):
        return "Competitive", signals + ["many employers hiring for the same profile right now"]
    return "Favourable", signals + ["moderate or concentrated demand"]


def batch(items: list, size: int) -> list[list]:
    """Split a list into chunks of `size` (last one may be smaller)."""
    return [items[i : i + size] for i in range(0, len(items), size)] or [[]]
