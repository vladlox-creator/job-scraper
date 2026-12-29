import json

import pytest
from conftest import SAMPLES

from facts import clean, find_salary, find_skills, is_it, plain_text, yearly


def test_it_filter_on_1080_labelled_titles():
    """The titles were labelled by reading them. This stops a change from making the filter worse."""
    titles = json.loads((SAMPLES / "titles.json").read_text(encoding="utf-8"))
    found = sum(map(is_it, titles["it"]))
    wrong = sum(map(is_it, titles["not_it"]))
    assert found / len(titles["it"]) >= 0.92
    assert found / (found + wrong) >= 0.97


@pytest.mark.parametrize("title", [
    "Senior Software Engineer", "Data Analyst", "Salesforce Administrator", "Senior iOS Engineer",
    "Softwareentwickler (m/w/d)", "D\u00e9veloppeur Java", "Software Engineer, Marketing AI", "VP of Engineering",
    "Senior Technical Program Manager", "Abacus Consultant Finance", "Leiter:in Competence Center AI",
    "Perception Modeling Engineer", "System Performance Engineer", "Staff Native Apps Engineer", "Monitoring Engineer",
    "CrowdStrike SIEM Consultant", "Senior Embedded Systems Test Engineer", "Senior Engineer (Product)", "FDE Data",
])
def test_it_titles(title):
    assert is_it(title)


@pytest.mark.parametrize("title", [
    "Sales Advisor", "Account Executive | AI AppSec", "Senior Legal Counsel", "Senior Business Developer",
    "Mechanical Engineer, Data Centers", "Principal Product Manager, AI Software Factory",
    "Architecture Modeling Engineer",
])
def test_not_it_titles(title):
    assert not is_it(title)


def test_site_categories_help_with_unclear_titles():
    assert not is_it("Junior Specialist")
    assert is_it("Junior Specialist", "Remote, Cybersecurity")
    assert not is_it("Junior Specialist", "Engineering")  # can be machines
    assert not is_it("Sales Manager", "Software Development")


def test_clean():
    assert clean("II \u00e2\u0080\u0093 Legal") == "II \u2013 Legal"  # broken dash
    assert clean("Editor, \u00c2\u00a0Markets") == "Editor, Markets"  # broken space
    assert clean(" Pega  Developer\u00a0") == "Pega Developer"
    assert clean("\u200bSenior Manager") == "Senior Manager"  # invisible space
    assert clean("hims &#038; hers") == "hims & hers"
    for correct in ("Caf\u00e9", "M\u00fcnchen", "II \u2013 Legal", "\u041a\u0438\u0435\u0432"):
        assert clean(correct) == correct


def test_plain_text():
    assert plain_text("<p>We use <b>Go</b></p><p>and SQL</p>") == "We use Go and SQL"
    assert plain_text("&lt;p&gt;We use Go&lt;/p&gt;") == "We use Go"  # encoded twice
    # Remote OK hides the reader's internet address in this line
    line = "Good job.<br/>Please mention the word **PROMISING** and tag RMTIzLjQ1 when applying"
    assert plain_text(line) == "Good job. "


@pytest.mark.parametrize("text, skill", [
    ("strong in Python, Go or Java", "Go"), ("a Golang team", "Go"), ("Go developer", "Go"),
    ("TypeScript/React", "React"), ("ReactJS and NodeJS", "React"), ("C# and .NET", ".NET"),
    ("C++, Rust", "C++"), ("PySpark", "Spark"), ("Postgres", "PostgreSQL"), ("PHP 8", "PHP"),
])
def test_skill_is_found(text, skill):
    assert skill in find_skills("", "", text)


@pytest.mark.parametrize("text", [
    "We go to market fast", "React to customers quickly", "you react well", "Go above and beyond",
    "Spark your career", "javascripts", "PHP 45,000 a month", "rust and corrosion", "in spring",
    "We are an AI-driven, secure company that loves testing",
])
def test_ordinary_words_are_not_skills(text):
    assert find_skills("", "", text) == []


def test_topics_come_only_from_title_and_tags():
    assert find_skills("AI Engineer", "devops", "") == ["AI", "DevOps"]


def test_skill_with_the_name_of_the_employer():
    assert find_skills("Manager", "", "At Snowflake, we use Python", "Snowflake") == ["Python"]
    assert find_skills("Snowflake Developer", "", "", "Snowflake") == ["Snowflake"]


@pytest.mark.parametrize("text, salary", [
    ("range: $118,800 - $205,600 Base", (118800, 205600, "USD")),
    ("157,500 USD \u2013 299,000 USD for Level 3", (157500, 299000, "USD")),
    ("$123,130.00 - $203,100.00. Actual", (123130, 203100, "USD")),
    ("between 90.000 EUR and 105.000 EUR", (90000, 105000, "EUR")),
    ("Salary \u00a335-45k", (35000, 45000, "GBP")),
    ("range of 85k-110k EUR plus", (85000, 110000, "EUR")),
    ("\u20ac107K \u2013 \u20ac160K", (107000, 160000, "EUR")),
    ("van \u20ac60.128 tot \u20ac75.160 op jaarbasis", (60128, 75160, "EUR")),
    ("$165,000-189,000 401(k) with company match", (165000, 189000, "USD")),
    ("eligible for bonus and equity. Pay Range $232,000 \u2014 $290,000 USD", (232000, 290000, "USD")),
    ("Salary: $167,149/year \u2013 $190,000.00/year", (167149, 190000, "USD")),
    # a "$" can be Canadian
    ("$140,000 \u2014 $192,500 CAD", (140000, 192500, "CAD")),
    ("CAN base pay range per year: $145,000 - $205,000", (145000, 205000, "CAD")),
    ("US employees: $200,700 \u2014 $250,900 USD Canadian employees", (200700, 250900, "USD")),
])
def test_salary_is_found(text, salary):
    assert find_salary(text) == salary


@pytest.mark.parametrize("text", [
    "tussen \u20ac3.800 en \u20ac4.500 bruto per maand",  # monthly
    "\u20ac30,000 - \u20ac40,000 per month", "$26 \u2014 $32 USD",
    "is $12,500 - $20,800 USD based on location and experience level per month",
    "\u20ac20,000 per year to spend on tools", "some experts are making $250k+ per year",  # not the pay for this job
    "$95 - $120 an hour",
    "On-target earnings (OTE) $197,500 \u2014 $237,000",  # needs sales to reach it
    "we raised $20-30k", "a signing bonus of $10,000 - $20,000", "a $100M Series B at a $1.35B valuation",
    "20000 - 30000 users", "between 2024 and 2026", "$10,000 - $900,000", "",
])
def test_salary_is_not_guessed(text):
    assert find_salary(text) == (None, None, None)


def test_yearly():
    assert yearly(58100) == 58100
    assert yearly(26) is None  # an hourly rate
    assert yearly(0) is None and yearly(None) is None
