import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))  # the modules live one folder up

SAMPLES = Path(__file__).parent / "samples"


@pytest.fixture
def job():
    """Make a row, change only what the test needs."""
    def make(**changes):
        return {"source": "Test", "id": "1", "title": "Java Developer", "company": "Acme",
                "location": "Berlin", "remote": False, "salary_min": None, "salary_max": None,
                "currency": None, "skills": "Java", "tags": "Back end",
                "posted_at": "2026-12-24T18:40:10+00:00", "first_seen": "2026-12-24T20:00:00+00:00",
                "last_seen": "2026-12-24T20:00:00+00:00", "still_listed": True,
                "url": "https://example.com/1", **changes}
    return make


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """A test that forgets to replace the network fails instead of visiting real sites."""
    import sources

    def refuse(request, **kwargs):
        raise AssertionError(f"a test tried to open {request.url}")
    monkeypatch.setattr(sources.session.get_adapter("https://"), "send", refuse)
