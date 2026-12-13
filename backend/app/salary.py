"""Free-text salary parsing and normalisation.

Jooble (and most job boards) return pay as ONE free-text string, e.g.
    "Rs 8,00,000 - 12,00,000 per year", "₹6-9 LPA", "$40 an hour", "17,600 UAH",
    "€45.000 - €55.000", "Competitive", "" (empty is the most common value).

`parse_salary` turns that into numbers + currency + period, and records which parts
were *inferred* (not stated) so the brief can flag them as assumptions.
`annualise` and `convert_currency` then bring every posting onto ONE currency and ONE
period (annual), which is what stats.py aggregates.

This module is deliberately pure Python with no LLM: every number in the brief must be
traceable and reproducible.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

Period = Literal["hour", "day", "week", "month", "year"]

# Hours/days per year used to annualise. 2080 = 40 h x 52 weeks (the standard US full-time
# convention); 260 = 5 days x 52 weeks.
PERIOD_TO_ANNUAL: dict[str, float] = {
    "hour": 2080,
    "day": 260,
    "week": 52,
    "month": 12,
    "year": 1,
}

# Static FX table: units of currency per 1 USD. A static table keeps runs reproducible and
# offline; the date is reported in run notes as an assumption. Approximate mid-2026 values.
FX_DATE = "2026-11"
USD_RATES: dict[str, float] = {
    "USD": 1.0,
    "INR": 85.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.37,
    "AUD": 1.52,
    "SGD": 1.34,
    "AED": 3.67,
    "UAH": 41.0,
    "PLN": 3.95,
}


class ParsedSalary(BaseModel):
    """Structured view of one free-text salary string (values in the ORIGINAL currency/period)."""

    raw: str
    min: float | None = None
    max: float | None = None
    currency: str | None = None
    period: Period | None = None
    period_inferred: bool = False  # True when the period was not stated AND the amount allows two readings
    currency_inferred: bool = False  # True when no currency symbol/code was found

    @property
    def midpoint(self) -> float | None:
        """Midpoint of the range (or the single value)."""
        if self.min is None and self.max is None:
            return None
        lo = self.min if self.min is not None else self.max
        hi = self.max if self.max is not None else self.min
        return (lo + hi) / 2  # type: ignore[operator]


# --- Currency detection -------------------------------------------------------------------
_CURRENCY_PATTERNS: list[tuple[str, str]] = [
    (r"₹|\brs\.?(?=\s|\d|$)|\binr\b|\blakhs?\b|\blacs?\b|\blpa\b|\bcrores?\b", "INR"),
    # Prefixed dollars must be checked before the bare "$" (USD).
    (r"\bc\$|\bcad\b", "CAD"),
    (r"\ba\$|\baud\b", "AUD"),
    (r"\bs\$|\bsgd\b", "SGD"),
    (r"us\$|\busd\b|\$", "USD"),
    (r"£|\bgbp\b", "GBP"),
    (r"€|\beur\b|\beuros?\b", "EUR"),
    (r"\baed\b|\bdirhams?\b", "AED"),
    (r"\buah\b|₴", "UAH"),
    (r"\bpln\b|\bzł\b", "PLN"),
]

# --- Period detection (order matters: "per annum" before generic "a") ---------------------
_PERIOD_PATTERNS: list[tuple[str, Period]] = [
    (r"\blpa\b|per\s*annum|\bp\.?\s?a\.?(?=\s|$|\))|annual(ly)?|\byear(ly)?\b|/\s*y(ea)?r\b|\byr\b|\bctc\b", "year"),
    (r"\bmonth(ly)?\b|/\s*mo(nth)?\b|\bp\.?\s?m\.?(?=\s|$|\))|\bmo\b", "month"),
    (r"\bweek(ly)?\b|/\s*wk\b|\bpw\b", "week"),
    (r"\bday\b|\bdaily\b|/\s*day\b|\bper\s*diem\b", "day"),
    (r"\bhour(ly)?\b|/\s*h(ou)?r\b|\bhr\b|\bph\b|/\s*h\b", "hour"),
]

# Magnitude words. Applied to the number they follow ("8-12 LPA" applies to both).
_MULTIPLIERS: list[tuple[str, float]] = [
    (r"crores?|\bcr\b", 1e7),
    (r"lakhs?|lacs?|\blpa\b|\bl\b", 1e5),
    (r"million|\bmn\b|\bm\b", 1e6),
    (r"\bk\b", 1e3),
]

# A number with optional thousands separators/decimals, optionally followed by a magnitude.
_NUM = r"\d[\d,.\s]*\d|\d"
_NUMBER_RE = re.compile(
    rf"(?P<num>{_NUM})\s*(?P<mult>crores?|cr|lakhs?|lacs?|lpa|million|mn|k|m|l)?(?![a-z])",
    re.IGNORECASE,
)

# Real pay ranges stay within ~10x (₹15,000 - ₹1.5 L). A bigger gap means the second number is
# something else (openings, years of experience) and is ignored.
MAX_RANGE_RATIO = 20

_NO_PAY_WORDS = re.compile(
    r"competitive|negotiable|not disclosed|undisclosed|doe\b|depending on experience|as per",
    re.I,
)


def _to_float(token: str) -> float | None:
    """Parse a number token that may use ',' or '.' as thousands separators.

    Rules (documented because pay strings are messy):
    - Spaces inside the token are thousands separators ("45 000").
    - If both ',' and '.' appear, the LAST one is the decimal mark ("1,234.50", "1.234,50").
    - Only ',': thousands separator (covers Indian "8,00,000"), unless it is followed by
      exactly 1-2 digits at the end ("12,5" -> 12.5).
    - Only '.': decimal, unless every group after a dot has exactly 3 digits
      ("17.600" / "1.200.000" are European thousands).
    """
    t = token.replace(" ", "").strip(",.")
    if not t:
        return None
    has_c, has_d = "," in t, "." in t
    if has_c and has_d:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif has_c:
        parts = t.split(",")
        if len(parts) == 2 and 1 <= len(parts[1]) <= 2:
            t = t.replace(",", ".")
        else:
            t = t.replace(",", "")
    elif has_d:
        parts = t.split(".")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _multiplier(word: str | None) -> float:
    if not word:
        return 1.0
    w = word.lower()
    for pattern, value in _MULTIPLIERS:
        if re.fullmatch(pattern.replace(r"\b", ""), w):
            return value
    return 1.0


def detect_currency(text: str) -> str | None:
    """Return an ISO currency code found in the text, or None."""
    low = text.lower()
    for pattern, code in _CURRENCY_PATTERNS:
        if re.search(pattern, low):
            return code
    return None


def detect_period(text: str) -> Period | None:
    """Return the pay period stated in the text, or None if not stated."""
    low = text.lower()
    for pattern, period in _PERIOD_PATTERNS:
        if re.search(pattern, low):
            return period
    return None


# A missing period is only *ambiguous* inside these bands (USD-equivalent per stated period).
# Outside them one reading is clearly implausible: "$150k" is not per month, "$18" is not per year.
AMBIGUOUS_USD_BAND = (200, 20_000)
AMBIGUOUS_INR_BAND = (1_000, 1_000_000)  # ₹1k-₹10L: could be monthly or annual in India


def infer_period(amount: float, currency: str) -> tuple[Period, bool]:
    """Guess the period from the magnitude when the text does not state it.

    Returns (period, ambiguous). Thresholds are in USD-equivalent so they work for any currency:
    - < $200      -> hourly  (no full-time job pays < $200/month or /year)
    - < $20,000   -> monthly (typical monthly salaries; a $20k+ month is very rare)
    - otherwise   -> annual
    INR is special-cased because Indian monthly pay (₹15k-₹3L) overlaps the USD-equivalent
    "annual" band for low salaries: below ₹3,00,000 we assume monthly.
    `ambiguous` is True when the amount sits in a band where two readings are plausible;
    only those salaries are flagged `period_inferred` and surfaced as an assumption.
    """
    if currency == "INR":
        lo, hi = AMBIGUOUS_INR_BAND
        ambiguous = lo <= amount < hi
        if amount < 1_000:
            return "hour", ambiguous
        return ("month" if amount < 300_000 else "year"), ambiguous
    usd = amount / USD_RATES.get(currency, 1.0)
    lo, hi = AMBIGUOUS_USD_BAND
    ambiguous = lo <= usd < hi
    if usd < 200:
        return "hour", ambiguous
    if usd < 20_000:
        return "month", ambiguous
    return "year", ambiguous


def parse_salary(text: str | None, default_currency: str | None = None) -> ParsedSalary | None:
    """Parse a free-text salary string. Returns None when no pay is disclosed.

    `default_currency` is used when the string has no currency marker (e.g. the
    posting's country currency); in that case `currency_inferred=True`.
    """
    if text is None:
        return None
    raw = str(text).strip()
    if not raw or not re.search(r"\d", raw):
        return None
    if _NO_PAY_WORDS.search(raw) and not re.search(r"\d{2,}", raw):
        return None

    values: list[float] = []
    mults: list[str | None] = []
    for m in _NUMBER_RE.finditer(raw):
        val = _to_float(m.group("num"))
        if val is None or val == 0:
            continue
        values.append(val)
        mults.append(m.group("mult"))
    if not values:
        return None
    values, mults = values[:2], mults[:2]

    # "8-12 LPA" / "$40-60k": a magnitude written only after the last number applies to the earlier
    # ones too, but ONLY when they are small bare numbers. "50,000 - 1 Lakh" must stay 50,000-100,000.
    if mults[-1] and not any(mults[:-1]) and all(v < 1_000 for v in values[:-1]):
        mults = [mults[-1]] * len(mults)
    amounts = [v * _multiplier(mw) for v, mw in zip(values, mults)]
    # A second number wildly out of scale is not part of the pay ("Up to 12 LPA, 2 openings"):
    # keep the first number, which is where pay strings put the amount.
    if len(amounts) == 2 and min(amounts) > 0 and max(amounts) / min(amounts) > MAX_RANGE_RATIO:
        amounts = amounts[:1]
        mults = mults[:1]

    currency = detect_currency(raw)
    currency_inferred = currency is None
    if currency is None:
        currency = default_currency
    period = detect_period(raw)
    # "8 LPA" states the period through the multiplier word.
    if period is None and any(mw and mw.lower() == "lpa" for mw in mults):
        period = "year"
    period_inferred = False
    if period is None:
        period, period_inferred = infer_period(max(amounts), currency or "USD")

    lo, hi = min(amounts), max(amounts)
    return ParsedSalary(
        raw=raw,
        min=lo,
        max=hi,
        currency=currency,
        period=period,
        period_inferred=period_inferred,
        currency_inferred=currency_inferred,
    )


def annualise(amount: float, period: str) -> float:
    """Convert an amount for `period` into an annual amount."""
    return amount * PERIOD_TO_ANNUAL[period]


def convert_currency(amount: float, from_ccy: str, to_ccy: str) -> float | None:
    """Convert via USD using the static table. None if either currency is unknown."""
    if from_ccy == to_ccy:
        return amount
    if from_ccy not in USD_RATES or to_ccy not in USD_RATES:
        return None
    return amount / USD_RATES[from_ccy] * USD_RATES[to_ccy]


def format_money(amount: float, currency: str) -> str:
    """Human-friendly money string; INR uses lakh notation which Indian readers expect."""
    if currency == "INR":
        if amount >= 1e7:
            return f"₹{amount / 1e7:.2f} Cr"
        return f"₹{amount / 1e5:.1f} L"
    symbol = {"USD": "$", "GBP": "£", "EUR": "€"}.get(currency, f"{currency} ")
    if amount >= 1000:
        return f"{symbol}{amount / 1000:,.0f}k"
    return f"{symbol}{amount:,.2f}"
