"""Shared test helpers: real (trimmed) Rotten Tomatoes pages and a fake ScrapeUnblocker client.

The fixtures in ``tests/fixtures/`` are real Rotten Tomatoes responses cut down to the
parts the parsers read (the JSON blocks, the Movie Info box, a few tiles, rows or
review cards). Audience reviewers' names and IDs are replaced. No test calls the API.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_html(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


EMPTY_REVIEWS = """<!DOCTYPE html><html><body>
<div class="reviews-cards" data-pagemediareviewsmanager="cards">
  <div class="review_table" data-loadmoremanager="loadMoreDataContainer">
    <empty-state data-loadmoremanager="emptyState" image="question-mark">
      <div class="empty-state-content" slot="content">
        <rt-text context="label" data-qa="no-reviews-text">No Top Critics reviews found</rt-text>
      </div>
    </empty-state>
  </div>
</div>
<div class="button-wrap">
  <rt-button data-pagemediareviewsmanager="loadMoreBtn:click" hidden="" type="cta-large">
    Load More
  </rt-button>
</div>
</body></html>
"""


class ScrapeTimeoutError(Exception):
    """Same class name as the SDK's timeout error (matched by name)."""


class TargetNotFoundError(Exception):
    """Same class name as the SDK's error for a target that answers 404."""


class StepFailedError(Exception):
    """Same name and attributes as the SDK's error for a failed browser step."""

    def __init__(self, step_index: int, html: str | None):
        super().__init__(f"Browser step {step_index} failed")
        self.step_index = step_index
        self.html = html


class AuthenticationError(Exception):
    pass


class FakeClient:
    """Stands in for ``scrapeunblocker.Client``; ``responder(url, kwargs)`` returns HTML.

    A responder may also return an exception instance, which is raised instead.
    """

    def __init__(self, responder: Callable[[str, dict[str, Any]], Any]):
        self.responder = responder
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def get_page_source(self, url: str, **kwargs: Any) -> str:
        self.calls.append((url, kwargs))
        result = self.responder(url, kwargs)
        if isinstance(result, BaseException):
            raise result
        return result


@pytest.fixture
def make_scraper():
    """Build a :class:`RottenTomatoesScraper` around a :class:`FakeClient` (no sleeping)."""
    from rotten_tomatoes_scraper import RottenTomatoesScraper

    def build(responder, **kwargs):
        client = FakeClient(responder)
        sleeps: list[float] = []
        scraper = RottenTomatoesScraper(client=client, sleep=sleeps.append, **kwargs)
        scraper.sleeps = sleeps  # type: ignore[attr-defined]
        return scraper, client

    return build
