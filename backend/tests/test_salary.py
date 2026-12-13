"""salary.py: free-text parsing, period inference, annualisation, currency conversion."""

from __future__ import annotations

import pytest

from app.salary import annualise, convert_currency, format_money, infer_period, parse_salary


@pytest.mark.parametrize(
    "text,default,expected",
    [
        # (min, max, currency, period, period_inferred)
        ("Rs 8,00,000 - 12,00,000 per year", None, (800000, 1200000, "INR", "year", False)),
        ("₹6-9 LPA", None, (600000, 900000, "INR", "year", False)),
        ("8.5 LPA", None, (850000, 850000, "INR", "year", False)),
        ("₹9.5 - 14 lakh p.a.", None, (950000, 1400000, "INR", "year", False)),
        ("Rs. 5.5 - 10 Lacs P.A.", None, (550000, 1000000, "INR", "year", False)),
        ("Rs. 1.5 lakh - 2 lakh per month", None, (150000, 200000, "INR", "month", False)),
        ("INR 1.2 Cr", None, (12000000, 12000000, "INR", "year", False)),  # unstated but unambiguous
        ("₹ 65,000/month", None, (65000, 65000, "INR", "month", False)),
        ("₹80000", None, (80000, 80000, "INR", "month", True)),  # magnitude => monthly
        ("12,00,000", "INR", (1200000, 1200000, "INR", "year", False)),  # currency from country
        ("50k-70k per month", "INR", (50000, 70000, "INR", "month", False)),
        ("$40 an hour", None, (40, 40, "USD", "hour", False)),
        ("$17.50 - $21.00 per hour", None, (17.5, 21, "USD", "hour", False)),
        ("$19/hr", None, (19, 19, "USD", "hour", False)),
        ("$37,000 - $46,000 a year", None, (37000, 46000, "USD", "year", False)),
        ("$3,200 a month", None, (3200, 3200, "USD", "month", False)),
        ("$40k-60k", None, (40000, 60000, "USD", "year", False)),  # $60k/month is implausible
        ("17,600 UAH", None, (17600, 17600, "UAH", "month", True)),
        ("€45.000 - €55.000", None, (45000, 55000, "EUR", "year", False)),  # European thousands
        ("₹5,00,000", None, (500000, 500000, "INR", "year", True)),  # ₹5L: monthly or annual? flagged
        ("$5,000", None, (5000, 5000, "USD", "month", True)),  # ambiguous band
        ("£32,500 per annum", None, (32500, 32500, "GBP", "year", False)),
        ("C$ 80,000 yearly", None, (80000, 80000, "CAD", "year", False)),
        ("Up to $23 per hour", None, (23, 23, "USD", "hour", False)),
        ("USD 40,000 per year", None, (40000, 40000, "USD", "year", False)),
        # The magnitude word only spreads to SMALL earlier numbers ("8-12 LPA"), never to "50,000"
        ("Rs 50,000 - 1 Lakh per month", None, (50000, 100000, "INR", "month", False)),
        ("₹15,000 - 1.5 L per month", None, (15000, 150000, "INR", "month", False)),
        # A second number out of scale is not pay ("2 openings"): keep the first amount only
        ("Up to 12 LPA 2 openings", None, (1200000, 1200000, "INR", "year", False)),
    ],
)
def test_parse_salary_formats(text, default, expected):
    p = parse_salary(text, default_currency=default)
    assert p is not None, text
    lo, hi, ccy, period, inferred = expected
    assert (p.min, p.max) == (pytest.approx(lo), pytest.approx(hi)), text
    assert (p.currency, p.period, p.period_inferred) == (ccy, period, inferred), text


@pytest.mark.parametrize("text", ["", None, "   ", "Competitive", "Not disclosed", "As per industry standards", "DOE"])
def test_no_salary(text):
    assert parse_salary(text) is None


def test_currency_inferred_flag():
    assert parse_salary("12,00,000", default_currency="INR").currency_inferred is True
    assert parse_salary("₹12,00,000").currency_inferred is False
    assert parse_salary("50000").currency is None  # no marker, no default -> unknown


def test_reversed_range_is_normalised():
    p = parse_salary("$60,000 - $40,000 a year")
    assert (p.min, p.max) == (40000, 60000)
    assert p.midpoint == 50000


def test_infer_period_thresholds():
    # (period, ambiguous): only the middle bands allow two plausible readings
    assert infer_period(25, "USD") == ("hour", False)
    assert infer_period(4000, "USD") == ("month", True)
    assert infer_period(85000, "USD") == ("year", False)
    assert infer_period(45000, "INR") == ("month", True)
    assert infer_period(900000, "INR") == ("year", True)
    assert infer_period(1_500_000, "INR") == ("year", False)


def test_annualise_and_convert():
    assert annualise(20, "hour") == 41600
    assert annualise(50000, "month") == 600000
    assert annualise(100000, "year") == 100000
    assert convert_currency(85, "INR", "USD") == pytest.approx(1)
    assert convert_currency(1, "USD", "USD") == 1
    assert convert_currency(1, "XYZ", "USD") is None


def test_format_money():
    assert format_money(1_200_000, "INR") == "₹12.0 L"
    assert format_money(25_000_000, "INR") == "₹2.50 Cr"
    assert format_money(95_000, "USD") == "$95k"
