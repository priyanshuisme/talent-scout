"""Generate the synthetic, Jooble-shaped fixtures in backend/fixtures/ (seeded, reproducible).

    python scripts/generate_fixtures.py

All companies are fictional. Six sets, each targeting an edge case from SPEC.md:
  1. data_analyst_bangalore   416 postings -> >200 so analysis is split into parallel batches
  2. niche_quantum_pune         3 postings -> too few: broaden twice then continue with a warning
  3. messy_marketing_mumbai    messy / missing / inconsistent salary strings
  4. hourly_warehouse_dallas   mostly hourly pay -> annualisation
  5. duplicates_pm_hyderabad   ~40% duplicates with case/whitespace variants -> dedupe
  6. ambiguous_engineer_texas  "Engineer, Texas": software/civil/mechanical across several cities

Dates are generated relative to ANCHOR; the fixture provider shifts them so the newest
posting is "today", keeping recency stats meaningful whenever the demo is run.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "fixtures"
ANCHOR = datetime(2026, 12, 10, 9, 0, 0)
SITES = ["naukri.com", "linkedin.com", "indeed.com", "foundit.in", "glassdoor.com", "company site"]
US_SITES = ["indeed.com", "linkedin.com", "ziprecruiter.com", "glassdoor.com", "company site"]


def _job(rng, idx, prefix, title, company, location, snippet, salary, sites, jtype="Full-time", max_age=50):
    age = rng.triangular(0, max_age, 4)  # most postings are recent, a long tail is older
    updated = ANCHOR - timedelta(days=age, minutes=rng.randint(0, 1440))
    return {
        "id": int(f"{prefix}{idx:05d}"),
        "title": title,
        "location": location,
        "snippet": snippet,
        "salary": salary,
        "source": rng.choice(sites),
        "type": jtype,
        "link": f"https://example.org/jdp/{prefix}{idx:05d}",
        "company": company,
        # Jooble emits 7 fractional digits; reproduce that quirk.
        "updated": updated.strftime("%Y-%m-%dT%H:%M:%S.%f") + "0",
    }


def _snippet(rng, opener, skills, n=(3, 5)):
    chosen = rng.sample(skills, rng.randint(*n))
    return f"{opener} Must have experience with {', '.join(chosen[:-1])} and {chosen[-1]}. " + rng.choice(
        [
            "Hybrid role, 3 days in office.",
            "Immediate joiners preferred.",
            "Work with cross-functional stakeholders.",
            "Great benefits and learning budget.",
            "Fast-growing team.",
        ]
    )


def _write(name, meta, jobs):
    OUT.mkdir(parents=True, exist_ok=True)
    body = {"meta": {"name": name, "synthetic": True, "anchor_date": ANCHOR.isoformat(), **meta},
            "totalCount": len(jobs), "jobs": jobs}
    (OUT / f"{name}.json").write_text(json.dumps(body, indent=1, ensure_ascii=False))
    print(f"{name}: {len(jobs)} jobs")


# --------------------------------------------------------------------------------------- 1
def data_analyst_bangalore(rng):
    titles = [
        ("Data Analyst", 30), ("Senior Data Analyst", 14), ("Junior Data Analyst", 8),
        ("Business Data Analyst", 8), ("Data Analyst - SQL & Power BI", 6), ("Product Data Analyst", 6),
        ("Data Analyst II", 5), ("BI Analyst", 6), ("Marketing Data Analyst", 4), ("Lead Data Analyst", 3),
        ("Financial Data Analyst", 3), ("Data Analyst (Python)", 4), ("Analytics Analyst", 3),
    ]
    companies = [
        "Nimbus Analytics", "Kaveri Fintech", "Orbit Retail Labs", "Saffron Health Tech", "Lumen Data Co",
        "Tarang Logistics", "Banyan Insights", "Quillpay", "Cobalt Commerce", "Indus Mobility",
        "Peepal Software", "Monsoon Media", "Vistaar Bank Tech", "Granite Cloud", "Helix EdTech",
        "Sahyadri Systems", "BlueKite Travel", "Neem Foods Online", "Arka Energy Analytics", "Zenith Gaming",
        "Cascade HR Tech", "Mango Leaf Ads", "Northstar Insurance Tech", "Prism Telecom", "Riverbend Pharma IT",
        "Kestrel Capital Analytics", "Jasmine Hospitality Tech", "Deccan Freight", "Orchid Diagnostics",
        "Silverline Retail", "Tulsi Agritech", "Copperleaf Energy", "Vega Satellite Data", "Anchor Mutual",
        "Lotus Learning", "Marigold Commerce", "Ironwood Manufacturing IT", "Pinecone SaaS", "Coral Payments",
        "Basil Health", "Summit Consulting India",
    ]
    weights = [14, 12, 10, 9, 9, 8, 8, 7, 6, 6] + [3] * 31  # a few employers hire a lot
    locs = ["Bangalore", "Bengaluru", "Bangalore, Karnataka", "Bengaluru, Karnataka", "Whitefield, Bangalore"]
    skills = [
        "SQL", "Postgres", "PostgreSQL", "MySQL", "Python", "pandas", "Power BI", "PowerBI", "Tableau",
        "Excel", "MS Excel", "Advanced Excel", "Looker", "statistics", "A/B testing", "ETL", "Snowflake",
        "BigQuery", "R", "dashboarding", "data visualization", "Google Analytics", "JIRA",
    ]
    salaries = [
        lambda: "", lambda: "", lambda: "", lambda: "", lambda: "",  # ~50% do not disclose pay
        lambda: f"₹{(lo := rng.randint(4, 12))}-{lo + rng.randint(2, 6)} LPA",
        lambda: f"Rs {(lo := rng.randint(5, 14))},00,000 - {lo + rng.randint(2, 6)},00,000 per year",
        lambda: f"₹{(lo := rng.randint(35, 90))},000 - ₹{lo + rng.randint(10, 40)},000 per month",
        lambda: f"INR {rng.randint(6, 18)} Lakh",
        lambda: f"Rs. {rng.randint(5, 9)}.5 - {rng.randint(10, 16)} Lacs P.A.",
        lambda: "Competitive",
    ]
    title_list = [t for t, w in titles for _ in range(w)]
    jobs = []
    used: set[tuple[str, str, str]] = set()  # distinct ads only; duplicates are added explicitly below
    i = 0
    while i < 400:
        title = rng.choice(title_list)
        senior = "Senior" in title or "Lead" in title
        sal = rng.choice(salaries)()
        if senior and "LPA" in sal:
            sal = f"₹{(lo := rng.randint(14, 22))}-{lo + rng.randint(3, 8)} LPA"
        company = rng.choices(companies, weights=weights)[0]
        loc = rng.choice(locs)
        key = (title, company, "whitefield" if "Whitefield" in loc else "bangalore")
        if key in used:
            continue
        used.add(key)
        jobs.append(_job(rng, i, 91, title, company, loc,
                         _snippet(rng, f"{company} is hiring a {title} to turn data into decisions.", skills),
                         sal, SITES))
        i += 1
    # 12 exact/near duplicates (same job syndicated on two boards)
    for k, src in enumerate(rng.sample(jobs, 16)):
        dup = dict(src, id=int(f"91{400 + k:05d}"), source=rng.choice(SITES), title=src["title"].upper()
                   if k % 3 == 0 else src["title"] + " ")
        jobs.append(dup)
    rng.shuffle(jobs)
    _write("data_analyst_bangalore",
           {"keywords": ["data analyst", "business data analyst", "bi analyst", "analytics analyst"],
            "location": "bangalore bengaluru karnataka india", "country": "IN"}, jobs)


# --------------------------------------------------------------------------------------- 2
def niche_quantum_pune(rng):
    rows = [
        ("Quantum Error Correction Engineer", "Qubitra Labs", "Pune, Maharashtra"),
        ("Quantum Error Correction Research Engineer", "Shor Systems India", "Pune"),
        ("Senior Quantum Error Correction Engineer", "Qubitra Labs", "Pune (Hybrid)"),
    ]
    skills = ["Python", "C++", "stabilizer codes", "surface codes", "Qiskit", "linear algebra", "Cirq"]
    jobs = [_job(rng, i, 92, t, c, l, _snippet(rng, "Join our fault-tolerance team.", skills, (3, 4)), "",
                 SITES, max_age=90) for i, (t, c, l) in enumerate(rows)]
    _write("niche_quantum_pune",
           {"keywords": ["quantum error correction engineer", "quantum engineer"],
            "location": "pune maharashtra india", "country": "IN"}, jobs)


# --------------------------------------------------------------------------------------- 3
def messy_marketing_mumbai(rng):
    salaries = [
        "₹ 1,20,000 per month", "Rs 15 L", "18 LPA", "₹9.5 - 14 lakh p.a.", "50k-70k per month",
        "Competitive", "Not disclosed", "", "", "", "₹80000", "12,00,000", "Up to ₹25 LPA",
        "INR 1.2 Cr", "₹ 6,00,000 - 9,00,000", "Salary: 10-12 Lacs", "USD 40,000 per year",
        "₹ 65,000/month", "8.5 LPA", "As per industry standards", "Rs. 1.5 lakh - 2 lakh per month",
    ]
    titles = ["Marketing Manager", "Senior Marketing Manager", "Digital Marketing Manager",
              "Product Marketing Manager", "Brand Marketing Manager", "Growth Marketing Manager"]
    companies = ["Marine Drive Media", "Konkan Consumer Goods", "Sapphire Retail", "Dadar Digital",
                 "Gateway FMCG", "Juhu Studios", "Powai Tech Brands", "Bandra Beauty Co"]
    skills = ["SEO", "SEM", "Google Ads", "Meta Ads", "content strategy", "HubSpot", "CRM", "brand strategy",
              "Google Analytics", "GA4", "email marketing", "campaign management", "budgeting"]
    jobs = []
    for i in range(46):
        t = rng.choice(titles)
        c = rng.choice(companies)
        jobs.append(_job(rng, i, 93, t, c, rng.choice(["Mumbai", "Mumbai, Maharashtra", "Navi Mumbai"]),
                         _snippet(rng, f"{c} needs a {t} to own campaigns.", skills),
                         salaries[i % len(salaries)], SITES))
    _write("messy_marketing_mumbai",
           {"keywords": ["marketing manager", "digital marketing manager"],
            "location": "mumbai maharashtra india", "country": "IN"}, jobs)


# --------------------------------------------------------------------------------------- 4
def hourly_warehouse_dallas(rng):
    titles = ["Warehouse Associate", "Warehouse Associate - Night Shift", "Warehouse Worker",
              "Forklift Operator / Warehouse Associate", "Warehouse Associate (Picker/Packer)"]
    companies = ["Lone Star Fulfillment", "Trinity Logistics", "Bluebonnet Distribution", "DFW Freight Hub",
                 "Mesquite Supply Co", "Red River Warehousing", "Prairie Parcel"]
    skills = ["forklift", "forklift certification", "RF scanner", "pallet jack", "inventory", "OSHA",
              "picking and packing", "shipping and receiving", "lifting 50 lbs"]

    def sal():
        r = rng.random()
        if r < 0.45:
            return f"${rng.randint(16, 21)} an hour"
        if r < 0.65:
            lo = rng.randint(16, 19) + rng.choice([0, 0.5])
            return f"${lo:.2f} - ${lo + rng.randint(2, 4):.2f} per hour"
        if r < 0.72:
            return f"${rng.randint(17, 22)}/hr"
        if r < 0.78:
            return f"${rng.randint(34, 40)},000 - ${rng.randint(42, 48)},000 a year"
        if r < 0.82:
            return f"${rng.randint(2900, 3600):,} a month"
        if r < 0.86:
            return f"Up to ${rng.randint(20, 24)} per hour"
        return ""

    jobs = [_job(rng, i, 94, rng.choice(titles), (c := rng.choice(companies)),
                 rng.choice(["Dallas, TX", "Dallas, Texas", "Irving, TX", "Grand Prairie, TX", "Garland, TX"]),
                 _snippet(rng, f"{c} is hiring now, weekly pay.", skills), sal(), US_SITES,
                 jtype=rng.choice(["Full-time", "Full-time", "Part-time", ""]), max_age=30) for i in range(64)]
    _write("hourly_warehouse_dallas",
           {"keywords": ["warehouse associate", "warehouse worker"], "location": "dallas irving texas tx",
            "country": "US"}, jobs)


# --------------------------------------------------------------------------------------- 5
def duplicates_pm_hyderabad(rng):
    titles = ["Product Manager", "Senior Product Manager", "Associate Product Manager", "Product Manager - Payments",
              "Technical Product Manager"]
    companies = ["Charminar Tech", "Hitech City Labs", "Golconda Payments", "Deccan SaaS", "Banjara Health",
                 "Gachibowli Games", "Madhapur Mobility", "Kondapur Commerce", "Jubilee Insurtech", "Secunderabad Logistics",
                 "Necklace Road Media", "Hussain Sagar Analytics"]
    skills = ["roadmapping", "PRDs", "SQL", "A/B testing", "Jira", "stakeholder management", "user research",
              "agile", "Scrum", "analytics"]
    uniques = []
    combos = rng.sample([(t, c) for t in titles for c in companies], 50)  # 50 genuinely different jobs
    for i, (t, c) in enumerate(combos):
        sal = rng.choice(["", "", f"₹{(lo := rng.randint(18, 35))}-{lo + rng.randint(5, 12)} LPA"])
        uniques.append(_job(rng, i, 95, t, c, "Hyderabad",
                            _snippet(rng, f"{c} is looking for a {t}.", skills), sal, SITES))
    dups = []
    for k in range(34):
        src = rng.choice(uniques)
        variant = [src["title"].lower(), f"  {src['title']}  ", src["title"].upper(), src["title"]][k % 4]
        company = [src["company"], src["company"].upper(), f"{src['company']} ", src["company"].lower()][(k // 4) % 4]
        dups.append(dict(src, id=int(f"95{50 + k:05d}"), title=variant, company=company,
                         source=rng.choice(SITES), location=rng.choice(["Hyderabad", "Hyderabad, Telangana"])))
    jobs = uniques + dups
    rng.shuffle(jobs)
    _write("duplicates_pm_hyderabad",
           {"keywords": ["product manager", "technical product manager"],
            "location": "hyderabad telangana india", "country": "IN"}, jobs)


# --------------------------------------------------------------------------------------- 6
def ambiguous_engineer_texas(rng):
    families = {
        "software": (["Software Engineer", "Senior Software Engineer", "Software Engineer II", "Backend Software Engineer",
                      "Full Stack Software Engineer"],
                     ["Python", "Java", "AWS", "Kubernetes", "React", "TypeScript", "Postgres", "PostgreSQL",
                      "microservices", "CI/CD", "Go", "Docker"], (95, 165)),
        "civil": (["Civil Engineer", "Senior Civil Engineer", "Civil Engineer - Transportation", "Civil Engineer EIT"],
                  ["AutoCAD", "Civil 3D", "PE license", "EIT", "stormwater", "site development", "MicroStation",
                   "TxDOT standards"], (68, 115)),
        "mechanical": (["Mechanical Engineer", "Senior Mechanical Engineer", "Mechanical Design Engineer"],
                       ["SolidWorks", "AutoCAD", "GD&T", "HVAC", "FEA", "ANSYS", "PE license", "thermodynamics"],
                       (72, 125)),
        "other": (["Electrical Engineer", "Process Engineer", "Field Engineer", "Engineer I"],
                  ["PLC", "AutoCAD", "Six Sigma", "SCADA", "troubleshooting", "MATLAB"], (65, 110)),
    }
    mix = ["software"] * 5 + ["civil"] * 3 + ["mechanical"] * 3 + ["other"] * 2
    companies_by_family = {
        "software": ["Alamo Software", "Austin Cloudworks", "SixthStreet Apps", "Hill Country Robotics",
                     "Longhorn Aerospace", "Lone Star Payments", "Riverwalk Health Tech"],
        "civil": ["Brazos Infrastructure", "Trinity Civil Partners", "Bayou Engineering Group", "Gulf Coast Energy Tech"],
        "mechanical": ["Longhorn Aerospace", "Hill Country Robotics", "Galveston Marine Systems", "Permian Process Systems",
                       "Bayou Engineering Group"],
        "other": ["Pecos Power", "Permian Process Systems", "Gulf Coast Energy Tech", "Galveston Marine Systems"],
    }
    cities = ["Houston, TX", "Dallas, TX", "Austin, TX", "San Antonio, TX", "Fort Worth, TX", "Plano, TX",
              "Austin, Texas", "Houston, Texas"]
    jobs = []
    for i in range(130):
        fam = rng.choice(mix)
        titles, skills, (lo_k, hi_k) = families[fam]
        t, c = rng.choice(titles), rng.choice(companies_by_family[fam])
        r = rng.random()
        if r < 0.40:
            sal = ""
        elif r < 0.85:
            lo = rng.randint(lo_k, hi_k - 15)
            sal = f"${lo},000 - ${lo + rng.randint(10, 35)},000 a year"
        else:
            lo = rng.randint(lo_k // 2, hi_k // 2) // 1
            sal = f"${lo} - ${lo + rng.randint(5, 15)} an hour"
        jobs.append(_job(rng, i, 96, t, c, rng.choice(cities),
                         _snippet(rng, f"{c} is growing its {fam} engineering team.", skills), sal, US_SITES))
    _write("ambiguous_engineer_texas",
           {"keywords": ["engineer", "software engineer", "civil engineer", "mechanical engineer",
                         "electrical engineer", "backend engineer"],
            "location": "texas tx houston dallas austin san antonio fort worth plano", "country": "US"}, jobs)


if __name__ == "__main__":
    for i, fn in enumerate([data_analyst_bangalore, niche_quantum_pune, messy_marketing_mumbai,
                            hourly_warehouse_dallas, duplicates_pm_hyderabad, ambiguous_engineer_texas]):
        fn(random.Random(1000 + i))
