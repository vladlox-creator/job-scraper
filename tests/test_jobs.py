import csv
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from openpyxl import load_workbook

import jobs
from export import excel_safe, save_csv, save_excel, save_html
from jobs import choose, collect, drop_repeats, report, simplify, summarize
from storage import FIELDS, load_jobs, open_db, save_jobs

ROOT = Path(__file__).parents[1]


def raw(job, **changes):
    """A row as it comes from a source, before the database adds the dates."""
    return {key: value for key, value in job(**changes).items()
            if key not in ("first_seen", "last_seen", "still_listed")}


@pytest.fixture
def db():
    db = open_db(":memory:")
    yield db
    db.close()


def test_second_run_adds_no_duplicates(tmp_path, job):
    path = tmp_path / "jobs.db"
    for time, title in (("2026-12-24", "Dev"), ("2026-12-25", "Senior Dev")):
        db = open_db(path)  # open the file again, like a second run does
        save_jobs(db, [raw(job, title=title), raw(job, id="2")], time)
        db.close()
    db = open_db(path)
    saved = {row["id"]: row for row in load_jobs(db)}
    db.close()
    assert len(saved) == 2
    assert saved["1"]["title"] == "Senior Dev"  # a known job is updated
    assert (saved["1"]["first_seen"], saved["1"]["last_seen"]) == ("2026-12-24", "2026-12-25")


def test_database_of_an_older_version(tmp_path, job):
    path = tmp_path / "jobs.db"
    old = [field for field in FIELDS if field not in ("currency", "skills", "first_seen", "last_seen", "still_listed")]
    with sqlite3.connect(path) as db:
        db.execute(f"CREATE TABLE jobs ({', '.join(old)}, PRIMARY KEY (source, id))")
        db.execute(f"INSERT INTO jobs VALUES ({', '.join('?' * len(old))})", [job()[field] for field in old])
    db.close()
    db = open_db(path)
    save_jobs(db, [raw(job, id="2")])
    rows = load_jobs(db)
    db.close()
    assert len(rows) == 2
    assert all(isinstance(row["skills"], str) for row in rows)
    assert all(row["still_listed"] for row in rows)  # unknown until the next run


def test_jobs_that_are_gone(db, job, capsys):
    def listed(*ids):
        return {"Test": (lambda: [[raw(job, id=id) for id in ids]], dict)}

    def gone():
        return {row["id"] for row in load_jobs(db) if not row["still_listed"]}
    save_jobs(db, [raw(job, id="old"), raw(job, id="back", source="Other")], "2026-12-24")
    collect(db, listed("1", "2", "3", "4"))
    assert gone() == {"old"}  # one site says nothing about the jobs of another
    collect(db, listed("1"))  # suspiciously few: a problem, not three closed jobs
    assert gone() == {"old"}
    collect(db, {"Test": (lambda: 1 / 0, dict)})
    assert gone() == {"old"}
    collect(db, listed("1", "2", "3", "old"))
    assert "old" not in gone()  # a job can come back


def test_one_failed_source_does_not_stop_the_others(db, job):
    def breaks_on_page_two():
        yield [raw(job)]
        raise ConnectionError("site is down")

    sources = {
        "Test": (breaks_on_page_two, dict),
        "empty": (lambda: [[]], dict),
        "good": (lambda: [[raw(job, source="good")]], dict),
    }
    assert collect(db, sources) == ["Test", "empty"]
    assert {row["source"] for row in load_jobs(db)} == {"Test", "good"}  # page one is kept


def test_one_broken_listing_does_not_stop_the_source(db, job, capsys):
    def parse(listing):
        return raw(job, id=listing["id"])
    listings = [{"id": "1"}, {}, {"id": "2"}, {"id": "3"}]
    assert collect(db, {"Test": (lambda: [listings], parse)}) == []
    assert len(load_jobs(db)) == 3
    assert "skipped 1 broken" in capsys.readouterr().out


def test_job_on_two_pages_is_counted_once(db, job, capsys):
    collect(db, {"Test": (lambda: [[raw(job)], [raw(job), raw(job, id="2")]], dict)})
    assert "Test: 2 found, 2 new" in capsys.readouterr().out


def test_changed_site_is_noticed(db, job, capsys):
    assert collect(db, {"Test": (lambda: [[{}, {}, {}]], lambda listing: listing["id"])}) == ["Test"]
    assert "the site may have changed" in capsys.readouterr().out


def test_warnings_about_strange_results(db, job, capsys):
    def source(count, **changes):
        return {"Test": (lambda: [range(count)], lambda number: raw(job, id=str(number), **changes))}
    collect(db, source(100))
    assert "Warning" not in capsys.readouterr().out
    collect(db, source(20))
    assert "usually it gives about 100" in capsys.readouterr().out
    collect(db, source(100, company=""))
    assert "have no company" in capsys.readouterr().out


def test_simple():
    assert simplify("D\u00e9veloppeur (H/F)") == simplify("developpeur")
    assert simplify("Engineer (m/w/d)") == simplify("engineer (f/m/x)") == "engineer"
    assert simplify("C++ Dev") != simplify("C# Dev")


def test_drop_repeats(job):
    berlin, paris = job(), job(location="Paris")
    assert len(drop_repeats([berlin, job(title="JAVA Developer (m/w/d)", company="Acme GmbH"), paris])) == 2


def test_drop_repeats_between_sites(job):
    first = job(remote=True, source="A", location="USA Only")
    paid = job(remote=True, source="B", location="United States", salary_min=100000)
    assert drop_repeats([first, paid]) == [paid]  # the one with a salary is more useful
    same_site = job(remote=True, source="A", location="Canada")
    assert len(drop_repeats([first, same_site])) == 2  # one site, two places: two jobs
    unknown = [job(remote=True, source=source, company="") for source in "AB"]
    assert len(drop_repeats(unknown)) == 2  # without a company we cannot know


def test_choose(job):
    java = job()
    script = job(title="JavaScript Developer", skills="JavaScript", remote=True)
    cpp = job(title="Developer", skills="C++", source="B")
    rows = [java, script, cpp]
    assert choose(rows) == rows
    assert choose(rows, remote=True) == [script]
    assert choose(rows, tag="JAVA") == [java]  # not JavaScript
    assert choose(rows, tag="c++") == [cpp]
    assert choose(rows, sources=["B"]) == [cpp]

    now = datetime.now(UTC)
    old = job(posted_at=(now - timedelta(days=8)).isoformat())
    new = job(posted_at=(now - timedelta(days=6)).isoformat())
    assert choose([old, new], days=7) == [new]
    assert choose([old, new]) == [old, new]  # without --days the old one stays


def test_summary_and_report(job):
    paid = [job(salary_min=low, salary_max=low + 20000, currency="USD") for low in range(50000, 160000, 10000)]
    summary = summarize(paid + [job(salary_min=50000, salary_max=60000, currency="EUR"), job(skills="")])
    assert summary["jobs"] == 13
    assert summary["skills"] == [("Java", 12)]
    assert summary["salaries"] == [("USD", 110000, 11)]  # one salary in EUR is not enough
    text = report(summary)
    assert "Java: 12" in text
    assert "given in 12 of 13 jobs" in text
    assert "Median in USD: 110,000 (11 jobs)" in text
    assert report(summarize([])) == "No jobs match your filters"


def test_excel_safe():
    for text in ("=1+1", "+1", "-1", "@SUM(A1)"):
        assert excel_safe(text) == "'" + text
    assert excel_safe("Dev;=1+1") == "Dev;'=1+1"
    assert excel_safe("Front-end = fun") == "Front-end = fun"
    assert excel_safe(100) == 100


def test_save_csv(tmp_path, job):
    save_csv([job(company="-ASG-")], tmp_path / "jobs.csv")
    with open(tmp_path / "jobs.csv", newline="", encoding="utf-8-sig") as file:
        [row] = csv.DictReader(file)
    assert list(row) == FIELDS
    assert row["company"] == "'-ASG-"
    assert row["salary_min"] == ""  # empty, not 0


def test_save_excel(tmp_path, job):
    rows = [job(), job(title="=1+1", company="Bad\x00 name", salary_min=50000)]
    save_excel(rows, summarize(rows), tmp_path / "jobs.xlsx")
    book = load_workbook(tmp_path / "jobs.xlsx")
    header, first, second = book["Jobs"].iter_rows()
    assert [cell.value for cell in header] == FIELDS
    cells = dict(zip(FIELDS, second))
    assert (cells["title"].value, cells["title"].data_type) == ("=1+1", "s")  # text, not a formula
    assert cells["company"].value == "Bad name"
    assert cells["salary_min"].value == 50000
    assert cells["posted_at"].is_date
    assert cells["url"].hyperlink.target == job()["url"]
    assert dict(zip(FIELDS, first))["salary_min"].value is None
    assert ("Skill", "Java", 2) in list(book["Summary"].values)


def test_save_html_is_safe(tmp_path, job):
    rows = [job(title="</script><img src=x onerror=alert(1)>")]
    save_html(rows, summarize(rows), tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "<img" not in page
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert data["jobs"][0]["title"] == rows[0]["title"]  # nothing is lost


def run(monkeypatch, tmp_path, sources, *arguments):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(jobs, "SOURCES", sources)
    monkeypatch.setattr(sys, "argv", ["jobs.py", *arguments])
    jobs.main()


def test_whole_program(monkeypatch, tmp_path, job, capsys):
    listings = [raw(job), raw(job, id="2", title="Senior Legal Counsel"), raw(job, id="3", remote=True, location="EU")]
    run(monkeypatch, tmp_path, {"Test": (lambda: [listings], dict)}, "--remote", "--tag", "java")
    text = capsys.readouterr().out
    assert "Skipped: 1 not IT, 0 closed, 0 repeated, 1 by your filters" in text
    assert "Saved 1 jobs" in text
    assert {path.name for path in tmp_path.iterdir()} == {"jobs.db", "jobs.xlsx", "jobs.csv", "report.html"}


def test_closed_jobs_are_left_out(monkeypatch, tmp_path, job, capsys):
    """Only for a site with a full list. On the others, the job may still be open."""
    with closing(open_db(tmp_path / "jobs.db")) as db:
        save_jobs(db, [raw(job, id="old", title=f"{source} Developer", source=source)
                       for source in ("python.org", "Jobicy")], "2026-12-01")
    run(monkeypatch, tmp_path, {name: (lambda name=name: [[raw(job, source=name)]], dict)
                                for name in ("python.org", "Jobicy")})
    assert "1 closed" in capsys.readouterr().out
    with open(tmp_path / "jobs.csv", encoding="utf-8-sig") as file:
        saved = {(row["title"], row["still_listed"]) for row in csv.DictReader(file)}
    assert ("Jobicy Developer", "False") in saved
    assert "python.org Developer" not in {title for title, _ in saved}


def test_rare_letters_do_not_stop_the_program(tmp_path):
    """Windows often writes program output to files with an old set of letters."""
    code = ("import jobs; jobs.SOURCES = {'Test': (lambda: [[{}, {'id': 1}]], lambda item: item['\\u0436'])}; "
            "jobs.main()")
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True,
                          env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONPATH": str(ROOT)})
    assert "FAILED" in done.stdout
    assert "Failed sources: Test" in done.stderr
    assert (tmp_path / "jobs.xlsx").exists()


def test_program_ends_with_an_error_if_a_source_failed(monkeypatch, tmp_path, job):
    sources = {"Test": (lambda: [[raw(job)]], dict), "down": (lambda: 1 / 0, dict)}
    with pytest.raises(SystemExit, match="Failed sources: down"):
        run(monkeypatch, tmp_path, sources)
    assert (tmp_path / "jobs.xlsx").exists()  # the rest is still saved


def test_open_excel_file_gives_a_clear_message(monkeypatch, tmp_path, job):
    def locked(*args):
        raise PermissionError(13, "Permission denied", "jobs.xlsx")
    monkeypatch.setattr(jobs, "save_excel", locked)
    with pytest.raises(SystemExit, match="Close it in Excel"):
        run(monkeypatch, tmp_path, {"Test": (lambda: [[raw(job)]], dict)})
