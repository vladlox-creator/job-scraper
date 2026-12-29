"""Collect job listings from five sites and save the IT ones to Excel, CSV and a web page.

Run: python jobs.py [--remote] [--tag python] [--source Jobicy] [--days 7]
"""
import argparse
import io
import re
import sys
import unicodedata
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from statistics import median

from export import save_csv, save_excel, save_html
from facts import is_it
from sources import SOURCES
from storage import count_jobs, load_jobs, mark_gone, now, open_db, save_jobs, save_run, usual_count

# These sites show all their open jobs, so a job that is gone from the list is closed.
# The other sites show only the newest jobs: an older one can still be open.
FULL_LISTS = {"We Work Remotely", "python.org"}
ENOUGH_SALARIES = 10  # a median of fewer salaries says nothing


def read_page(page, parse):
    """Return the jobs of one page, and what was wrong with the listings that cannot be read."""
    jobs, problems = [], []
    for listing in page:
        try:
            jobs.append(parse(listing))
        except (AttributeError, KeyError, OverflowError, TypeError, ValueError) as problem:
            problems.append(repr(problem))  # one bad listing must not stop the others
    return jobs, problems


def read_source(db, name, load_pages, parse):
    """Save the jobs of one site and print how it went. Return False if the site failed."""
    before, usual, started = count_jobs(db, name), usual_count(db, name), now()
    ids, problems, half_empty, error = set(), [], 0, None
    try:
        for page in load_pages():
            jobs, broken = read_page(page, parse)
            save_jobs(db, jobs, started)  # every page at once, so a later error does not lose it
            problems += broken
            ids.update(job["id"] for job in jobs)  # some sites repeat a job on the next page
            half_empty += sum(not (job["company"] and job["location"]) for job in jobs)
        if len(ids) <= len(problems):
            raise ValueError("most listings cannot be read, the site may have changed"
                             + (f": {problems[0]}" if problems else ""))
    except Exception as problem:  # whatever happens, the other sites still get their turn
        error = repr(problem)
    found = len(ids)
    save_run(db, name, found, len(problems), error)

    print(f"{name}: {found} found, {count_jobs(db, name) - before} new" + (f", FAILED: {error}" if error else ""))
    if error:
        return False
    if problems:
        print(f"  Warning: skipped {len(problems)} broken, the first: {problems[0]}")
    if usual and found < usual / 2:
        print(f"  Warning: usually it gives about {usual:.0f}")
    else:
        mark_gone(db, name, started)
    if half_empty > found / 4:
        print(f"  Warning: {half_empty} have no company or no location")
    return True


def collect(db, sources):
    """Read all sites. Return the names of the ones that failed."""
    return [name for name, (load_pages, parse) in sources.items() if not read_source(db, name, load_pages, parse)]


def simplify(text):
    """Make texts comparable: "Développeur (m/w/d)" and "developpeur" become the same."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(letter for letter in text if not unicodedata.combining(letter))
    text = re.sub(r"\b[mwfdhxi](?:\s?/\s?[mwfdhxi]\b)+", " ", text)  # m/w/d, f/m/x
    return " ".join(re.findall(r"[\w+#]+", text))


def simple_company(name):
    return re.sub(r" (inc|llc|ltd|limited|gmbh|ag|se|bv|corp|corporation|co)$", "", simplify(name))


def drop_repeats(jobs):
    """Keep one of the listings about the same job, a listing with a salary if there is one.

    The same job means the same title, company and location. Sites name places differently
    ("USA Only", "United States"), so for remote jobs from two sites the location is ignored.
    """
    kept, places, first_source = [], set(), {}
    for job in sorted(jobs, key=lambda job: not job["salary_min"]):
        name = (simplify(job["title"]), simple_company(job["company"]))
        place = (*name, simplify(job["location"]))
        if job["company"]:
            if place in places:
                continue
            if job["remote"] and first_source.setdefault(name, job["source"]) != job["source"]:
                continue
        places.add(place)
        kept.append(job)
    return sorted(kept, key=lambda job: job["posted_at"], reverse=True)


def has_tag(job, tag):
    """Look for a whole word in the title, skills and tags, so "java" does not find "javascript"."""
    text = f"{job['title']}, {job['skills']}, {job['tags']}"
    return re.search(rf"(?<![\w+#]){re.escape(tag)}(?![\w+#])", text, re.I)


def choose(jobs, remote=False, tag=None, sources=None, days=None):
    return [job for job in jobs
            if (job["remote"] or not remote)
            and (not tag or has_tag(job, tag))
            and (not sources or job["source"] in sources)
            and (days is None
                 or datetime.fromisoformat(job["posted_at"]) >= datetime.now(UTC) - timedelta(days=days))]


def summarize(jobs):
    """Count what the report shows."""
    middles = {}
    for job in jobs:
        if job["salary_min"] and job["salary_max"] and job["currency"]:
            middles.setdefault(job["currency"], []).append((job["salary_min"] + job["salary_max"]) / 2)
    return {
        "jobs": len(jobs),
        "remote": sum(job["remote"] for job in jobs),
        "with_skill": sum(bool(job["skills"]) for job in jobs),
        "with_salary": sum(bool(job["salary_min"] or job["salary_max"]) for job in jobs),
        "sources": Counter(job["source"] for job in jobs).most_common(),
        "skills": Counter(skill for job in jobs for skill in job["skills"].split(", ") if skill).most_common(15),
        "salaries": [(currency, round(median(values)), len(values))
                     for currency, values in sorted(middles.items(), key=lambda item: -len(item[1]))
                     if len(values) >= ENOUGH_SALARIES],
    }


def report(summary):
    """Return the summary as text."""
    if not summary["jobs"]:
        return "No jobs match your filters"
    lines = [f"Top skills, in {summary['with_skill']} jobs that name one:"]
    lines += [f"  {name}: {count}" for name, count in summary["skills"][:10]]
    lines.append(f"Yearly salary is given in {summary['with_salary']} of {summary['jobs']} jobs")
    lines += [f"  Median in {currency}: {middle:,} ({count} jobs)"
              for currency, middle, count in summary["salaries"]]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Collect IT job listings")
    parser.add_argument("--remote", action="store_true", help="only remote jobs")
    parser.add_argument("--tag", help="only jobs with this skill or word, for example python")
    parser.add_argument("--source", action="append", choices=SOURCES, metavar="NAME",
                        help=f"only this site, can be repeated: {', '.join(SOURCES)}")
    parser.add_argument("--days", type=int, help="only jobs posted in the last DAYS days, for example 7")
    args = parser.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # a rare letter must not stop the program on Windows

    wanted = {name: SOURCES[name] for name in args.source or SOURCES}
    with closing(open_db("jobs.db")) as db:
        failed = collect(db, wanted)
        saved = load_jobs(db)
    # python.org lists only Python jobs, so it needs no filter
    it_jobs = [job for job in saved if job["source"] == "python.org" or is_it(job["title"], job["tags"])]
    open_jobs = [job for job in it_jobs if job["still_listed"] or job["source"] not in FULL_LISTS]
    unique = drop_repeats(open_jobs)
    jobs = choose(unique, args.remote, args.tag, args.source, args.days)
    print(f"Database: {len(saved)} jobs")
    print(f"Skipped: {len(saved) - len(it_jobs)} not IT, {len(it_jobs) - len(open_jobs)} closed, "
          f"{len(open_jobs) - len(unique)} repeated, "
          f"{len(unique) - len(jobs)} by your filters")
    summary = summarize(jobs)
    try:
        save_excel(jobs, summary, "jobs.xlsx")
        save_csv(jobs, "jobs.csv")
        save_html(jobs, summary, "report.html")
    except PermissionError as error:
        sys.exit(f"Cannot write {error.filename}. Close it in Excel and run again.")
    print(f"Saved {len(jobs)} jobs to jobs.xlsx, jobs.csv and report.html")
    print(report(summary))
    if failed:
        sys.exit("Failed sources: " + ", ".join(failed))


if __name__ == "__main__":
    main()
