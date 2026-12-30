# IT job listings scraper

[![Tests](https://github.com/vladlox-creator/job-scraper/actions/workflows/tests.yml/badge.svg)](https://github.com/vladlox-creator/job-scraper/actions/workflows/tests.yml)

One command collects job listings from five sites, keeps the IT ones, finds the skills and yearly salaries in the texts, and saves a clean Excel file, a CSV and a web page with search.

**[Open the example report](https://vladlox-creator.github.io/job-scraper/)** · [Excel sample](docs/example/jobs_sample.xlsx) · [CSV sample](docs/example/jobs_sample.csv)

The examples show four of the five sites, because Arbeitnow has [its own rules](#sources).

[![The report: 15 most requested skills, median salaries by currency, and a searchable list of jobs](docs/report.jpg)](https://vladlox-creator.github.io/job-scraper/)

Built by Vladislav with AI assistance.

## What it does

- **One list from five sites.** Every job has the same 16 columns and a link to the original
- **Skills and salaries as columns.** It finds 42 skills and yearly salaries in the texts. If something is unclear, the cell stays empty
- **No repeats and fewer closed jobs.** A job that two sites list appears once. The column `still_listed` shows if a job was still on the site in the last run
- **It keeps working when a site has problems.** If one site is down, the others are still saved. If a site suddenly gives far fewer jobs, you get a warning
- **It respects the sites.** It obeys robots.txt, waits between visits and says who it is

## Example run

29 December 2026, the first run, 24 seconds:

```
Remote OK: 100 found, 100 new
Arbeitnow: 600 found, 600 new
Jobicy: 272 found, 272 new
We Work Remotely: 447 found, 447 new
python.org: 16 found, 16 new
Database: 1435 jobs
Skipped: 682 not IT, 0 closed, 22 repeated, 0 by your filters
Saved 731 jobs to jobs.xlsx, jobs.csv and report.html
Top skills, in 634 jobs that name one:
  Python: 335
  AWS: 234
  Kubernetes: 174
  ...
Yearly salary is given in 315 of 731 jobs
  Median in USD: 210,000 (240 jobs)
  Median in CAD: 162,125 (32 jobs)
  Median in EUR: 80,750 (23 jobs)
  Median in GBP: 145,000 (11 jobs)
```

## How accurate is it?

Checked on real listings on 24 December 2026, [here is how](docs/research.md#how-the-results-were-checked):

| | Result |
|---|---|
| Kept jobs that are really IT | 92% |
| IT jobs that it finds | 92% |
| Salaries that are a real pay range | 156 of 156 |

For the first two rows, an AI assistant decided which jobs are IT. I also sorted 100 titles myself. On the 85 clear ones, all 27 jobs that the filter kept were IT, and it found 27 of the 32 IT jobs (84%). After that, I added the kinds of titles it had missed.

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

- The IT filter reads the title and the category that a site gives the job, so it misses some IT jobs: about one in twelve in the big check, one in six in my own. You can add words: the lists are at the top of `facts.py`
- If a job has different salaries for several levels or places, only the first range is used. A single amount is read only if the text clearly calls it the pay, like "Salary: €48,000". "Up to €130,000" or "from €60,000" stays empty
- Arbeitnow is read two pages deep, which is only its newest jobs
- We Work Remotely and python.org show all their open jobs, so a job that is gone from there is closed and left out. Remote OK, Arbeitnow and Jobicy show only their newest jobs: there, a job with `still_listed` = FALSE can be open or closed. The program does not open every link to find out

## Sources

[Remote OK](https://remoteok.com), [Arbeitnow](https://www.arbeitnow.com), [Jobicy](https://jobicy.com), [We Work Remotely](https://weworkremotely.com) and the [Python Job Board](https://www.python.org/jobs/). Descriptions are only read, never saved. Arbeitnow asks for an agreement before commercial use of its API, so the published examples are made without it.

[MIT license](LICENSE) for the code. The listings belong to their sites.
