# IT job listings scraper

[![Tests](https://github.com/vladlox-creator/job-scraper/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/job-scraper/actions/workflows/tests.yml)

One command collects job listings from five sites, keeps the IT ones, finds the skills and yearly salaries in the texts, and saves a clean Excel file, a CSV and a web page with search.

**[Open the example report](https://vladlox-creator.github.io/job-scraper/)** · [Excel sample](docs/example/jobs_sample.xlsx) · [CSV sample](docs/example/jobs_sample.csv)

[![The report: 15 most requested skills, median salaries by currency, and a searchable list of jobs](docs/report.jpg)](https://vladlox-creator.github.io/job-scraper/)

Built by Vladislav with AI assistance.

## What it does

- **Reads five sites:** three JSON APIs, RSS feeds and one HTML page, all brought to the same 16 columns
- **Finds facts in the text:** 42 skills and yearly salaries with their currency. If something is unclear, the cell stays empty
- **Leaves out closed jobs:** We Work Remotely and python.org show all their open jobs, so a job that is gone from there is closed. The other sites show only their newest jobs, so there the column `still_listed` says if a job was in the last run
- **Keeps no duplicates:** neither between runs, nor when two sites list the same job
- **Survives problems:** it tries again when a site is busy, skips a broken listing, and still saves the other sites if one is down
- **Notices silent changes:** it warns when a site gives far fewer listings than usual, or listings without a company
- **Is polite:** it obeys robots.txt, waits between visits, says who it is, and links every job to the original
- **Is safe to open:** text from the sites can never run as a formula in Excel or as code in the web page

## Example run

24 December 2026, 24 seconds:

```
Remote OK: 100 found, 100 new
Arbeitnow: 561 found, 561 new
Jobicy: 299 found, 299 new
We Work Remotely: 534 found, 534 new
python.org: 17 found, 17 new
Database: 1511 jobs
Skipped: 683 not IT, 19 repeated, 0 by your filters
Saved 809 jobs to jobs.xlsx, jobs.csv and report.html
Top skills, in 722 jobs that name one:
  Python: 390
  AWS: 258
  Kubernetes: 190
  ...
Yearly salary is given in 360 of 809 jobs
  Median in USD: 208,750 (277 jobs)
  Median in CAD: 162,125 (34 jobs)
  Median in EUR: 100,000 (31 jobs)
  Median in GBP: 89,500 (13 jobs)
```

## How accurate is it?

Checked on real listings, [here is how](docs/research.md#how-the-results-were-checked):

| | Result |
|---|---|
| Kept jobs that are really IT | 92% |
| IT jobs that it finds | 92% |
| Salaries that are a real pay range | 156 of 156 |

## Run it

You need Python 3.11 or newer.

```
git clone https://github.com/vladlox-creator/job-scraper.git
cd job-scraper
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS and Linux
pip install -r requirements.txt

python jobs.py                          # all IT jobs
python jobs.py --remote --tag python    # only remote jobs that need Python
python jobs.py --source Jobicy          # only one site
python jobs.py --days 7                 # only jobs from the last 7 days
```

Tests need no internet: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## How it works

```
sites -> same columns, skills, salary -> SQLite -> IT filter, no repeats -> Excel, CSV, web page
```

| File | What it does |
|---|---|
| `jobs.py` | Starts everything, removes repeats, prints the report |
| `sources.py` | Reads the five sites. A new site needs two short functions |
| `facts.py` | Decides what is an IT job, finds skills and salaries |
| `storage.py` | Remembers jobs and runs in `jobs.db` |
| `export.py`, `report_template.html` | Write the files |

I read 19 open-source scrapers before this version. [What I learned from them, and what I left out](docs/research.md).

## Limits

- The IT filter reads the title and the category that a site gives the job, so it misses about one IT job in twelve. The word lists are at the top of `facts.py`
- If a job has different salaries for several levels or places, only the first range is used. A single amount is not read, because in a test 2 of 5 were not the pay for the job
- Arbeitnow is read two pages deep, which is only its newest jobs
- On Remote OK, Arbeitnow and Jobicy, a job with `still_listed` = FALSE can be open or closed. The program does not open every link to find out

## Sources

[Remote OK](https://remoteok.com), [Arbeitnow](https://www.arbeitnow.com), [Jobicy](https://jobicy.com), [We Work Remotely](https://weworkremotely.com) and the [Python Job Board](https://www.python.org/jobs/). Descriptions are only read, never saved. Arbeitnow asks for an agreement before commercial use of its API, so the published examples are made without it.

[MIT license](LICENSE) for the code. The listings belong to their sites.
