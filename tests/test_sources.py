import json
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests
from conftest import SAMPLES
from requests.adapters import HTTPAdapter

import sources
from sources import (
    SOURCES,
    arbeitnow_pages,
    get,
    jobicy_pages,
    make_job,
    parse_arbeitnow,
    parse_jobicy,
    parse_python_org,
    parse_remoteok,
    parse_weworkremotely,
    python_org_pages,
    remoteok_pages,
    robots,
    weworkremotely_pages,
)


class Page:
    """A fake answer of a site."""
    def __init__(self, content):
        self.content = content

    def json(self):
        return json.loads(self.content)


@pytest.fixture
def site_gives(monkeypatch):
    def give(sample):
        monkeypatch.setattr(sources, "get", lambda url, **params: Page((SAMPLES / sample).read_bytes()))
    return give


def test_remoteok(site_gives):
    site_gives("remoteok.json")
    [page] = remoteok_pages()
    rows = [parse_remoteok(job) for job in page]
    assert len(rows) == len(json.loads((SAMPLES / "remoteok.json").read_text(encoding="utf-8"))) - 1  # legal notice
    salaries = [(row["salary_min"], row["salary_max"], row["currency"]) for row in rows]
    assert (58100, 74100, "USD") in salaries
    assert (None, None, None) in salaries
    assert all(low is None or low >= 10_000 for low, _, _ in salaries)  # one sample has 26-32 an hour


def test_arbeitnow(site_gives):
    site_gives("arbeitnow.json")
    [first, second, *_] = [parse_arbeitnow(job) for page in arbeitnow_pages(max_pages=1) for job in page]
    assert first == {
        "source": "Arbeitnow",
        "id": "praktikum-go-to-market-strategy-product-strategy-berlin-54355",
        "title": "Praktikum Go-To-Market-Strategy & Product Strategy (x/f/m)",
        "company": "Doctolib",
        "location": "Berlin",
        "remote": False,
        "salary_min": None, "salary_max": None, "currency": None,
        "skills": "",
        "tags": "Business Functions, Intern",
        "posted_at": "2026-12-24T18:40:10+00:00",
        "url": first["url"],
    }
    assert second["remote"] is True


def test_jobicy(site_gives):
    site_gives("jobicy.json")
    hourly, paid, unpaid = [parse_jobicy(job) for page in jobicy_pages() for job in page]
    assert hourly["salary_min"] is None  # 51 an hour is not a yearly salary
    assert (paid["salary_min"], paid["salary_max"], paid["currency"]) == (100000, 200000, "USD")
    assert paid["skills"] == "Python, Docker"
    assert paid["location"] == "LATAM, Canada, USA"
    assert unpaid["currency"] is None


def test_jobicy_monthly_salary_is_not_yearly():
    [job, *_] = json.loads((SAMPLES / "jobicy.json").read_text(encoding="utf-8"))["jobs"]
    job = {**job, "salaryPeriod": "monthly", "salaryMin": 20000, "salaryMax": 25000}
    assert parse_jobicy(job)["salary_min"] is None


def test_weworkremotely(site_gives):
    site_gives("weworkremotely.rss")
    pages = list(weworkremotely_pages())
    assert len(pages) == 4  # one feed for each category
    job, without_company = map(parse_weworkremotely, pages[0])
    assert (job["company"], job["title"]) == (
        "NVIDIA", "Senior Distributed Software Engineer, Golang - DGX Cloud")
    assert job["tags"] == "DevOps and Sysadmin, Go, Kubernetes, Linux, Full-Time"
    assert job["skills"].startswith("Go, Kubernetes, Linux")
    assert (job["salary_min"], job["salary_max"], job["currency"]) == (224000, 356500, "USD")
    assert job["posted_at"] == "2026-12-24T17:20:21+00:00"
    assert not job["url"].endswith("?")
    assert (without_company["company"], without_company["title"]) == ("", "A title without a company")


def test_python_org(site_gives):
    site_gives("python_org.html")
    [page] = python_org_pages()
    rows = [parse_python_org(item) for item in page]
    assert len(rows) == 3
    assert (rows[0]["id"], rows[0]["title"], rows[0]["company"], rows[0]["location"]) == (
        "8239", "Backend Engineer, Data Pipelines", "Adanos Software GmbH", "Berlin, Berlin, Germany")
    assert rows[0]["url"] == "https://www.python.org/jobs/8239/"
    assert "Python" in rows[0]["skills"]
    assert rows[1]["tags"].endswith("Web, Internship")  # a tag without a link
    assert rows[2]["remote"] is True


def test_paging_stops(monkeypatch):
    numbers = iter(range(1, 100))

    def answer(url, **params):
        more = next(numbers) < 3
        return Page(json.dumps({"data": [], "links": {"next": more}, "jobs": [], "nextCursor": "x" * more}))
    monkeypatch.setattr(sources, "get", answer)
    assert len(list(arbeitnow_pages(max_pages=2))) == 2  # stops at the limit
    assert len(list(arbeitnow_pages(max_pages=9))) == 1  # stops at the last page
    numbers = iter(range(1, 100))
    assert len(list(jobicy_pages(max_pages=9))) == 3


JOB = {"source": "Test", "id": "1", "title": "Dev", "company": "Acme", "location": "", "remote": True,
       "url": "https://example.com", "posted_at": datetime.now(UTC)}


@pytest.mark.parametrize("broken", [{"title": " "}, {"id": ""}, {"url": "javascript:alert(1)"}, {"url": "http://a.b"}])
def test_broken_listing_is_refused(broken):
    with pytest.raises(ValueError):
        make_job(**{**JOB, **broken})


def test_strange_values_do_not_break_the_page():
    empty = dict.fromkeys(["company", "location", "tags", "description"])
    job = make_job(**{**JOB, "title": "Dev \ud83d", **empty})
    assert (job["title"], job["company"], job["location"], job["tags"]) == ("Dev", "", "", "")
    with pytest.raises(AttributeError):
        make_job(**JOB, salary=(50000, 60000, ["USD"]))  # one listing is refused, not the whole page


def test_description_is_never_saved():
    job = make_job(**JOB, description="Secret text 12345 about Python")
    assert "12345" not in str(job)
    assert job["skills"] == "Python"


@pytest.fixture
def site(monkeypatch):
    """A local web site. It answers with site.answers one by one and repeats the last one."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/robots.txt":
                status, body = server.robots_status, server.robots.encode()
            else:
                server.visits.append((self.path, self.headers["User-Agent"]))
                status = server.answers.pop(0) if len(server.answers) > 1 else server.answers[0]
                body = b""
            self.send_response(status)
            if status == 429:
                self.send_header("Retry-After", "3600")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass  # keep the test output clean

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.visits, server.pauses, server.answers = [], [], [200]
    server.robots, server.robots_status = "", 200
    server.url = f"http://127.0.0.1:{server.server_port}/"
    monkeypatch.setattr(sources.time, "sleep", server.pauses.append)  # do not really wait
    monkeypatch.setitem(sources.session.adapters, "http://", HTTPAdapter(max_retries=sources.RETRY))
    robots.cache_clear()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()
    robots.cache_clear()


def test_get_tries_again_when_the_site_is_busy(site):
    site.answers = [503, 429, 200]
    assert get(site.url).status_code == 200
    assert len(site.visits) == 3
    assert "job-scraper" in site.visits[0][1]
    assert max(site.pauses) == 60  # the site asked for an hour


def test_get_gives_up(site):
    site.answers = [500]
    with pytest.raises(requests.exceptions.RetryError):
        get(site.url)
    assert len(site.visits) == 4  # the first try and 3 more


def test_get_does_not_repeat_a_wrong_address(site):
    site.answers = [404]
    with pytest.raises(requests.HTTPError):
        get(site.url)
    assert len(site.visits) == 1


def test_get_obeys_robots(site):
    site.robots = "User-agent: *\nDisallow: /private\nDisallow: /*?page="
    with pytest.raises(PermissionError):
        get(site.url + "private/jobs")
    with pytest.raises(PermissionError):
        get(site.url + "jobs", page=2)  # the rule is about the parameter
    assert site.visits == []
    assert get(site.url + "jobs", tag="python").status_code == 200


def test_no_robots_file_means_allowed(site):
    site.robots_status = 404
    assert get(site.url).status_code == 200


def test_get_waits_between_visits(site):
    site.robots = "User-agent: *\nCrawl-delay: 5"
    get(site.url)
    site.pauses.clear()
    get(site.url)
    assert site.pauses[0] == pytest.approx(5, abs=1)  # a little time has already passed


def test_every_source_is_complete():
    for name, (pages, parse) in SOURCES.items():
        assert callable(pages) and callable(parse), name
