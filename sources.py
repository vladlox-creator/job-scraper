"""The five job sites: how to read each one, and how to turn a listing into the common fields.

To add a site, write a function that yields its pages, a function that parses one listing,
and add both to SOURCES at the end.
"""
import functools
import time
import xml.etree.ElementTree as ElementTree
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from protego import Protego
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from facts import clean, find_salary, find_skills, plain_text, yearly

BOT_NAME = "job-scraper"
# Try again up to 3 times, after 0, 2 and 4 seconds, if there is no connection, the site is
# busy (429) or broken (5xx). If the site says how long to wait, do that, but 60 seconds at most.
RETRY = Retry(total=3, backoff_factor=1, status_forcelist=[408, 429, 500, 502, 503, 504, 522, 524],
              retry_after_max=60)
session = requests.Session()
session.headers["User-Agent"] = f"{BOT_NAME}/1.0 (portfolio project)"
session.mount("https://", HTTPAdapter(max_retries=RETRY))
last_visit: dict[str, float] = {}  # site -> when we last asked it for something


@functools.cache
def robots(site):
    """Read the rules a site has for programs. No robots.txt means everything is allowed."""
    response = session.get(f"{site}/robots.txt", timeout=30)
    if 400 <= response.status_code < 500:
        return Protego.parse("")
    response.raise_for_status()
    return Protego.parse(response.text)


def get(url, **params):
    """Download a page politely: obey robots.txt and wait between two visits to one site."""
    url = requests.Request("GET", url, params=params).prepare().url
    parts = urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"
    rules = robots(site)
    if not rules.can_fetch(url, BOT_NAME):
        raise PermissionError(f"robots.txt of {site} does not allow this page")
    pause = max(1, rules.crawl_delay(BOT_NAME) or 0)
    time.sleep(max(0, last_visit.get(site, 0) + pause - time.monotonic()))
    try:
        response = session.get(url, timeout=30)
    finally:
        last_visit[site] = time.monotonic()
    response.raise_for_status()
    return response


def make_job(source, id, title, company, location, remote, url, posted_at,
             tags=(), description="", salary=(None, None, None)):
    """Build one row. Raise ValueError if something important is missing."""
    title, company, id = clean(title)[:300], clean(company), clean(str(id or ""))
    tags = ", ".join(filter(None, map(clean, tags or [])))
    if not id or not title:
        raise ValueError("a listing without an id or a title")
    if not url.startswith("https://"):
        raise ValueError(f"not a safe link: {url!r}")
    text = plain_text(description)
    low, high, currency = salary
    if not (low or high):
        low, high, currency = find_salary(text)
    return {
        "source": source,
        "id": id,
        "title": title,
        "company": company,
        "location": clean(location),
        "remote": bool(remote),
        "salary_min": low,
        "salary_max": high,
        "currency": clean(currency) or None,
        "skills": ", ".join(find_skills(title, tags, text, company)),
        "tags": tags,
        "posted_at": posted_at.astimezone(UTC).isoformat(timespec="seconds"),
        "url": url,
    }


def remoteok_pages():
    listings = get("https://remoteok.com/api").json()
    yield [listing for listing in listings if "id" in listing]  # the first item is a legal notice


def parse_remoteok(job):
    low, high = yearly(job["salary_min"]), yearly(job["salary_max"])
    return make_job(
        "Remote OK", job["id"], job["position"], job["company"], job["location"],
        remote=True,  # the site lists only remote jobs
        url=job["url"], posted_at=datetime.fromisoformat(job["date"]), tags=job["tags"],
        description=job.get("description", ""),
        salary=(low, high, "USD" if low or high else None))


def arbeitnow_pages(max_pages=2):
    """300 jobs a page, newest first. The API goes back about a week."""
    for number in range(1, max_pages + 1):
        page = get("https://www.arbeitnow.com/api/job-board-api", page=number).json()
        yield page["data"]
        if not page["links"]["next"]:
            break


def parse_arbeitnow(job):
    return make_job(
        "Arbeitnow", job["slug"], job["title"], job["company_name"], job["location"],
        remote=job["remote"], url=job["url"],
        posted_at=datetime.fromtimestamp(job["created_at"], UTC),
        tags=(job["tags"] or []) + (job["job_types"] or []), description=job.get("description", ""))


def jobicy_pages(max_pages=3):
    """100 jobs a page, newest first. The API goes back 7 days."""
    cursor = {}
    for _ in range(max_pages):
        page = get("https://jobicy.com/api/jobs", count=100, industry="dev", **cursor).json()
        yield page["jobs"]
        if not page.get("nextCursor"):
            break
        cursor = {"cursor": page["nextCursor"]}


def parse_jobicy(job):
    salary = (None, None, None)
    if job.get("salaryPeriod") == "yearly":
        low, high = yearly(job.get("salaryMin")), yearly(job.get("salaryMax"))
        salary = (low, high, job.get("salaryCurrency") if low or high else None)
    return make_job(
        "Jobicy", job["id"], job["jobTitle"], job["companyName"], job["jobGeo"],
        remote=True, url=job["url"], posted_at=datetime.fromisoformat(job["pubDate"]),
        tags=(job["jobIndustry"] or []) + (job["jobType"] or []), description=job.get("jobDescription", ""),
        salary=salary)


def weworkremotely_pages():
    for category in ("back-end-programming", "front-end-programming",
                     "full-stack-programming", "devops-sysadmin"):
        feed = get(f"https://weworkremotely.com/categories/remote-{category}-jobs.rss").content
        yield [{field.tag: field.text or "" for field in item}
               for item in ElementTree.fromstring(feed).findall("./channel/item")]


def parse_weworkremotely(job):
    company, separator, title = job["title"].partition(": ")  # "NVIDIA: Senior Systems Engineer"
    if not separator:
        company, title = "", job["title"]
    return make_job(
        "We Work Remotely", job["guid"].rsplit("/", 1)[-1], title, company, job["region"],
        remote=True, url=job["link"].rstrip("?"), posted_at=parsedate_to_datetime(job["pubDate"]),
        tags=[job["category"], *job.get("skills", "").replace(", and ", ", ").split(","), job["type"]],
        description=job["description"])


def python_org_pages():
    page = BeautifulSoup(get("https://www.python.org/jobs/").content, "html.parser")
    yield page.select("ol.list-recent-jobs > li")


def parse_python_org(item):
    link = item.select_one(".listing-company-name a")
    location = clean(item.select_one(".listing-location").get_text())
    # every job on this board is about Python, but the tags do not say it
    tags = ["Python"] + item.select_one(".listing-job-type").get_text().split(",")
    return make_job(
        "python.org", link["href"].strip("/").split("/")[-1],  # "/jobs/8239/" -> "8239"
        link.get_text(), link.find_next("br").next_sibling, location,  # the company is after <br>
        remote="remote" in location.lower(),  # "Remote / Hybrid" counts as remote too
        url="https://www.python.org" + link["href"],
        posted_at=datetime.fromisoformat(item.select_one("time")["datetime"]), tags=tags)


# name -> (function that yields pages of raw listings, function that parses one listing)
SOURCES = {
    "Remote OK": (remoteok_pages, parse_remoteok),
    "Arbeitnow": (arbeitnow_pages, parse_arbeitnow),
    "Jobicy": (jobicy_pages, parse_jobicy),
    "We Work Remotely": (weworkremotely_pages, parse_weworkremotely),
    "python.org": (python_org_pages, parse_python_org),
}
