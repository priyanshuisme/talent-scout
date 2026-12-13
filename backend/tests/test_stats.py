"""stats.py / confidence.py / skills.py: dedupe, relevance, quartiles, normalisation, outlook."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.confidence import confidence_for, salary_is_consistent
from app.salary import parse_salary
from app.skills import canonical_skill, count_skills, keyword_skills
from app.stats import (
    MarketStats,
    batch,
    dedupe,
    filter_relevant,
    hiring_outlook,
    market_stats,
    pick_currency,
    quartiles,
    recency_stats,
    salary_stats,
    top_employers,
)
from app.tools.providers.base import Posting, SearchQuery
from app.tools.providers.fixture import FixtureProvider

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


def P(title="Data Analyst", company="Acme", location="Bangalore", salary=None, ccy="INR", days=None, i=[0]):
    i[0] += 1
    parsed = parse_salary(salary, ccy) if salary else None
    return Posting(
        id=f"t:{i[0]}",
        title=title,
        company=company,
        location=location,
        raw_salary_text=salary,
        salary_min=parsed.min if parsed else None,
        salary_max=parsed.max if parsed else None,
        currency=parsed.currency if parsed else None,
        period=parsed.period if parsed else None,
        period_inferred=parsed.period_inferred if parsed else False,
        posted_at=NOW - timedelta(days=days) if days is not None else None,
        source="test",
    )


# ------------------------------------------------------------------ dedupe
def test_dedupe_case_whitespace_and_keeps_richest():
    a = P("Data Analyst", "Acme", "Bangalore")
    b = P("  DATA   analyst ", "ACME ", "bangalore", salary="₹6-9 LPA")  # same job, has salary
    c = P("Data Analyst", "Other", "Bangalore")
    unique, removed = dedupe([a, b, c])
    assert removed == 1 and len(unique) == 2
    assert unique[0].salary_min == 600000  # the copy with salary was kept, in a's position


def test_dedupe_on_duplicates_fixture():
    f = FixtureProvider()
    postings = []
    for page in (1, 2):
        postings += f.search(SearchQuery(keywords="Product Manager", location="Hyderabad", page=page)).postings
    unique, removed = dedupe(postings)
    assert len(postings) == 84 and removed >= 30 and len(unique) <= 54


def test_dedupe_empty():
    assert dedupe([]) == ([], 0)


# ------------------------------------------------------------------ relevance
def test_relevance_requires_all_variant_words():
    ps = [P("Senior Data Analyst"), P("Data Analyst II"), P("Data Engineer"), P("BI Analyst"), P("Analyst")]
    rel = filter_relevant(ps, ["Data Analyst"])
    assert [p.title for p in rel] == ["Senior Data Analyst", "Data Analyst II"]
    assert len(filter_relevant(ps, ["Data Analyst", "BI Analyst"])) == 3
    eng = [P("Software Engineer"), P("Civil Engineer"), P("Senior Software Engineer")]
    assert len(filter_relevant(eng, ["Software Engineer"])) == 2
    assert len(filter_relevant(eng, ["Engineer"])) == 3


# ------------------------------------------------------------------ quartiles
def test_quartiles_known_values():
    assert quartiles([1, 2, 3, 4, 5]) == (2, 3, 4)
    assert quartiles([10, 20, 30, 40]) == (17.5, 25, 32.5)
    assert quartiles([7]) == (7, 7, 7)
    assert quartiles([5, 1, 3]) == (2, 3, 4)  # order does not matter
    with pytest.raises(ValueError):
        quartiles([])


# ------------------------------------------------------------------ salary normalisation
def test_salary_stats_mixed_periods_one_currency():
    ps = [
        P(salary="$20 an hour", ccy="USD"),  # 41,600/yr
        P(salary="$4,000 a month", ccy="USD"),  # 48,000/yr
        P(salary="$50,000 - $60,000 a year", ccy="USD"),  # 55,000/yr
        P(salary="", ccy="USD"),
        P(salary=None, ccy="USD"),
    ]
    st = salary_stats(ps, "USD")
    assert st.n_disclosed == 3 and st.disclosure_share == 0.6
    assert st.median == 48000 and st.p25 == 44800 and st.p75 == 51500
    assert st.n_hourly_or_monthly == 2 and st.period == "year"


def test_salary_stats_currency_conversion_and_outliers():
    ps = [P(salary="₹10 LPA"), P(salary="USD 40,000 per year"), P(salary="$1 a year", ccy="USD")]
    st = salary_stats(ps, "INR")
    assert st.n_converted == 1 and st.n_excluded == 1  # $1/yr is outside sanity bounds
    assert st.median == pytest.approx((1_000_000 + 3_400_000) / 2)


def test_salary_stats_no_salary_data():
    st = salary_stats([P(), P()], "INR")
    assert st.n_disclosed == 0 and st.median is None and st.band() is None and st.disclosure_share == 0
    assert salary_stats([], "USD").disclosure_share == 0


def test_salary_band_formatting():
    st = salary_stats([P(salary=f"₹{x} LPA") for x in (6, 8, 10, 12, 14)], "INR")
    assert st.band() == "₹8.0 L - ₹12.0 L"


def test_pick_currency_priority():
    ps = [P(salary="$50,000 a year", ccy="USD")]
    assert pick_currency("eur", "INR", ps) == "EUR"
    assert pick_currency(None, "INR", ps) == "INR"
    assert pick_currency(None, None, ps) == "USD"
    assert pick_currency(None, None, []) == "USD"


# ------------------------------------------------------------------ demand
def test_recency_and_employers():
    ps = [P(days=d, company=c) for d, c in [(1, "A"), (5, "a"), (20, "B"), (45, "C"), (None, None)]]
    r = recency_stats(ps, as_of=NOW)
    assert (r.n_with_date, r.last_7_days, r.last_30_days, r.older_than_30_days) == (4, 2, 3, 1)
    assert r.share_last_30_days == 0.75 and r.median_age_days == 12.5
    assert top_employers(ps)[0] == ("A", 2)
    assert recency_stats([]).n_with_date == 0


def test_outlook_rules():
    def ms(n, employers, fresh):
        m = market_stats([], "USD")
        return m.model_copy(
            update={"n_relevant": n, "distinct_employers": employers,
                    "recency": m.recency.model_copy(update={"share_last_30_days": fresh})}
        )

    assert hiring_outlook(ms(3, 2, 1.0))[0] == "Hard to fill"
    assert hiring_outlook(ms(250, 25, 0.8))[0] == "Competitive"
    assert hiring_outlook(ms(250, 25, 0.2))[0] == "Favourable"  # stale postings
    assert hiring_outlook(ms(60, 5, 0.9))[0] == "Favourable"  # concentrated demand


def test_batch():
    assert [len(b) for b in batch(list(range(250)), 100)] == [100, 100, 50]
    assert batch([], 100) == [[]]


# ------------------------------------------------------------------ confidence
def test_confidence_thresholds():
    assert confidence_for(30) == "High"
    assert confidence_for(29) == "Medium"
    assert confidence_for(10) == "Medium"
    assert confidence_for(9) == "Low"
    assert confidence_for(100, consistent=False) == "Medium"
    assert confidence_for(100, cap="Medium") == "Medium"
    assert confidence_for(3, cap="Medium") == "Low"
    assert salary_is_consistent(100, 80, 120, 0.1) is True
    assert salary_is_consistent(100, 50, 150, 0.1) is False  # IQR too wide
    assert salary_is_consistent(100, 90, 110, 0.5) is False  # too many guessed periods
    assert salary_is_consistent(None, None, None, 0) is False


# ------------------------------------------------------------------ skills
def test_skill_variants_merge_and_count_once_per_posting():
    assert canonical_skill("Postgres") == canonical_skill("PostgreSQL") == "PostgreSQL"
    assert canonical_skill("MS Excel") == canonical_skill("advanced excel") == "Excel"
    assert canonical_skill("PowerBI") == "Power BI"
    assert canonical_skill("Postgres DB") == "PostgreSQL"
    assert canonical_skill("  ") is None
    counts = dict(count_skills({"1": ["Postgres", "PostgreSQL", "SQL"], "2": ["postgresql"], "3": ["Tableau"]}))
    assert counts == {"PostgreSQL": 2, "SQL": 1, "Tableau": 1}


def test_keyword_skills_fallback():
    text = "Must have experience with SQL, Postgres, MS Excel and R. Power BI a plus. Remote & hybrid."
    assert keyword_skills(text) == ["Excel", "PostgreSQL", "Power BI", "R", "SQL"]
    assert keyword_skills("") == []
    assert "R" not in keyword_skills("Strong in R&D and reporting")


def test_employer_name_variants_grouped():
    from app.stats import norm_company

    assert norm_company("Synopsys Inc") == norm_company("Synopsys")
    assert norm_company("base-power") == norm_company("Base Power")
    assert norm_company("Genpact India Pvt. Ltd.") == norm_company("Genpact")
    assert norm_company("JPMorgan Chase & Co.") == norm_company("JPMorgan Chase")
    assert norm_company("India Infoline") == "india infoline"  # a leading country word is kept
    ps = [P(company=c) for c in ["base-power", "Base Power", "Base Power Inc", "Apple"]]
    assert top_employers(ps)[0] == ("Base Power", 3)
    assert market_stats(ps, "INR").distinct_employers == 2


def test_keyword_skills_case_sensitive_words():
    assert "Go" not in keyword_skills("We go to market fast and excel at teamwork")
    assert "Excel" not in keyword_skills("You will excel in this role")
    assert {"Go", "Excel"} <= set(keyword_skills("Stack: Go; reporting: SQL, Excel"))


@pytest.mark.parametrize(
    "text",
    [
        "We want a go-getter who can Go above and beyond",
        "Own our Go-to-market plan",
        "Join Barclays PLC as an analyst",
        "Excel in a fast-paced team",
        "Grade R role in Pune",
    ],
)
def test_ambiguous_words_in_prose_are_not_skills(text):
    assert not set(keyword_skills(text)) & {"Go", "Excel", "R", "PLC"}


def test_ambiguous_words_count_in_lists_or_when_the_llm_agrees():
    assert {"Excel", "R", "PLC"} <= set(keyword_skills("SQL, Excel and R; PLC, SCADA"))
    assert "Go" in keyword_skills("Golang services")  # unambiguous spelling
    assert "Excel" not in keyword_skills("Reporting in Excel")
    assert "Excel" in keyword_skills("Reporting in Excel", confirmed={"Excel"})


def test_llm_skills_must_appear_in_the_posting_text():
    from app.skills import skill_in_text

    assert skill_in_text("Kafka", "Experience with Apache Kafka")
    assert skill_in_text("PostgreSQL", "Postgres DB a plus") and skill_in_text("Excel", "advanced excel")
    assert not skill_in_text("SQL", "Senior Data Analyst, Bangalore")  # inferred from the title: dropped
    assert not skill_in_text("Go", "Own our Go-to-market plan") and skill_in_text("Go", "Backend in Go")


def test_salary_histogram_and_age_buckets():
    from app.stats import salary_histogram

    h = salary_histogram([410_000, 600_000, 820_000, 1_150_000, 1_900_000])
    assert sum(b["count"] for b in h) == 5 and h[0]["lo"] <= 410_000 and h[-1]["hi"] > 1_900_000
    widths = {round(b["hi"] - b["lo"]) for b in h}
    assert len(widths) == 1 and widths.pop() in (200_000, 250_000)  # one 'nice' width
    assert salary_histogram([]) == [] and salary_histogram([5, 5])[0]["count"] == 2
    st = salary_stats([P(salary=f"₹{x} LPA") for x in (6, 8, 10, 12, 14)], "INR")
    assert sum(b["count"] for b in st.histogram) == 5
    r = recency_stats([P(days=d) for d in (0, 3, 10, 20, 45, 90)], as_of=NOW)
    assert [b["count"] for b in r.age_buckets] == [2, 1, 1, 1, 1]


def test_pct_is_exact_half_even_from_counts():
    from app.stats import pct

    assert pct(23, 38) == "61%"  # 60.53%: the case that disagreed between Python and JS
    assert pct(1, 8) == "12%" and pct(3, 8) == "38%"  # exact ties -> even
    assert pct(0, 0) == "0%" and pct(5, 5) == "100%"
    ms = market_stats([P(company=c, days=1) for c in "AABCDEFG"], "INR")
    assert (ms.top5_employer_count, ms.n_with_company) == (6, 8)


def test_interns_count_as_demand_but_not_pay():
    from app.stats import is_intern

    rel = [P(salary="₹10 LPA"), P(salary="₹12 LPA"), P(title="Data Analyst Intern", salary="₹15,000 per month")]
    assert is_intern(rel[2]) and not is_intern(rel[0])
    st = market_stats(rel, "INR")
    assert st.n_relevant == 3 and st.n_interns_excluded_from_pay == 1
    assert st.salary.n_postings == 2 and st.salary.n_disclosed == 2 and st.salary.min == 1_000_000  # stipend left out
    assert market_stats(rel, "INR", include_interns_in_pay=True).salary.n_disclosed == 3


def test_seniority_conflicts():
    from app.stats import seniority_conflict, wants_interns

    junior_intern, senior = P(title="Junior Data Analyst Intern"), P(title="Sr. Data Analyst")
    assert seniority_conflict(junior_intern, "senior") and not seniority_conflict(senior, "senior")
    assert seniority_conflict(senior, "junior") and not seniority_conflict(junior_intern, "junior")
    assert not seniority_conflict(junior_intern, "mid") and not seniority_conflict(junior_intern, None)
    assert wants_interns("Data Analyst Intern", None) and not wants_interns("Data Analyst", "senior")


def test_market_estimate_uses_the_job_boards_total():
    from app.stats import estimate_openings

    assert estimate_openings(7767, 212, 323) == round(7767 * 212 / 323)
    assert estimate_openings(None, 40, 60) is None and estimate_openings(5, 40, 60) == 40  # never below what we saw


def test_outlook_volume_comes_from_market_estimate_and_zero_is_no_evidence():
    from app.stats import NO_EVIDENCE_REASON

    def ms(n, employers, fresh, est=None):
        m = market_stats([], "USD")
        return m.model_copy(update={"n_relevant": n, "distinct_employers": employers, "est_market_openings": est,
                                    "recency": m.recency.model_copy(update={"share_last_30_days": fresh})})

    # 20 analysed postings would be "Favourable" by our own fetch count, but the board shows a big market
    assert hiring_outlook(ms(20, 16, 0.9))[0] == "Favourable"
    label, signals = hiring_outlook(ms(20, 16, 0.9, est=2000))
    assert label == "Competitive" and any("2000 matching openings" in s for s in signals)
    label, signals = hiring_outlook(ms(0, 0, 0.0))
    assert label == "Hard to fill" and NO_EVIDENCE_REASON in signals


def test_skill_recommendations_need_evidence_and_confidence_follows_the_top_skill():
    from app.nodes.brief import build_facts, recommended_skills

    st = market_stats([P() for _ in range(258)], "USD").model_copy(
        update={"top_skills": [("Java", 13), ("Agile", 5), ("AWS", 5)], "n_postings_with_skills": 41}
    )
    assert recommended_skills(st) == ["Java"]  # 13/258 = 5%; Agile and AWS (5 postings, 2%) are too thin
    fact = next(f for f in build_facts(st, "Software Engineer", "Austin") if f["topic"] == "skills")
    assert "41 of 258 postings mention any skill" in fact["statement"] and "Java (13 postings, 5%)" in fact["statement"]
    assert fact["n"] == 41 and fact["confidence"] == "Medium"  # 13 postings behind the top skill
    thin = st.model_copy(update={"top_skills": [("Java", 6)]})
    assert next(f for f in build_facts(thin, "x", "y") if f["topic"] == "skills")["confidence"] == "Low"
