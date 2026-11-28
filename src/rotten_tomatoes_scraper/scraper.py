"""Scrape Rotten Tomatoes through the ScrapeUnblocker ``getPageSource`` API.

:class:`RottenTomatoesScraper` builds Rotten Tomatoes URLs, fetches the pages
through ScrapeUnblocker and parses them into the dataclasses in :mod:`models`.

* Title pages, browse lists and search are server-rendered: one plain
  ``getPageSource`` request each.
* Review lists are filled in by JavaScript 20 at a time behind a "Load More"
  button. :meth:`RottenTomatoesScraper.reviews` renders the page in a real browser
  with ScrapeUnblocker **browser steps** (wait for the first cards, then click
  "Load More" and wait for the next batch, up to 80 reviews per request).
* Browse lists show 28 titles and grow by 28 per ``?page=N`` up to 140, so the
  scraper asks for the one page that covers what you want. Past 140 (or when a
  list refuses ``?page=N``) it clicks the list's "Load more" button in a browser
  instead, 30 titles per click, up to 178.
* A filter or sort value Rotten Tomatoes does not know makes the browse page
  answer 404. The scraper reports that as :class:`InvalidFilterError`, and also
  checks your values against the filter menus each browse page lists.
* Timeouts, transient API errors and pages that come back without their data are
  retried with doubling backoff.
"""

from __future__ import annotations

import difflib
import logging
import math
import time
from collections.abc import Callable
from typing import Any

from .errors import InvalidFilterError, NotFoundError, ParseError
from .models import BrowseItem, BrowsePage, FilterOptions, MediaDetails, ReviewsPage, SearchResult
from .parsing import (
    has_browse_data,
    has_media_data,
    has_reviews,
    has_search_data,
    parse_browse,
    parse_media,
    parse_reviews,
    parse_search,
)
from .urls import (
    LOAD_MORE_SIZE,
    MAX_LOADS,
    MAX_PAGES,
    MAX_RESULTS,
    MAX_REVIEWS,
    PAGE_SIZE,
    REVIEWS_PER_LOAD,
    BrowseQuery,
    browse_url,
    media_url,
    reviews_url,
    search_url,
    season_path,
)

_TRANSIENT_NAMES = (
    "UpstreamOutageError",
    "RateLimitError",
    "ScrapeTimeoutError",
    "BrowserTimeoutError",
    "BlockedError",
    "ServerError",
    "ConnectionError",
)
_NOT_FOUND_NAMES = ("TargetNotFoundError", "NotFoundError")

log = logging.getLogger(__name__)

#: The "Load More" button under a review list.
LOAD_MORE = 'rt-button[data-pagemediareviewsmanager="loadMoreBtn:click"]'
#: Shown instead of cards when a list has no reviews.
NO_REVIEWS = '[data-qa="no-reviews-text"]'
#: Pause before each "Load More" click; clicking the instant a batch renders can be lost.
CLICK_PAUSE_MS = 750
#: The "Load more" button under a browse list, and one title tile of the list.
BROWSE_LOAD_MORE = '[data-qa="dlp-load-more-button"]'
TILE = ".discovery-tiles__wrap > div.flex-container"


def _is_named(error: BaseException, *names: str) -> bool:
    return any(cls.__name__ in names for cls in type(error).__mro__)


def review_steps(card_tag: str, max_reviews: int) -> list[dict[str, Any]]:
    """Browser steps that load ``max_reviews`` reviews, 20 per "Load More" click.

    Wait for the first cards (or the "no reviews" note), then per extra batch:
    pause briefly so the list settles, click "Load More", and wait until the
    first card of the new batch is on the page. A request takes at most 10 steps,
    which is the first batch plus three clicks: 80 reviews.
    """
    if not 1 <= max_reviews <= MAX_REVIEWS:
        raise ValueError(f"max_reviews must be between 1 and {MAX_REVIEWS}")
    loads = math.ceil(max_reviews / REVIEWS_PER_LOAD)
    steps: list[dict[str, Any]] = [
        {"action": "wait_for", "selector": f"{card_tag}, {NO_REVIEWS}", "timeout_ms": 25000}
    ]
    for done in range(1, loads):
        steps.append({"action": "wait", "value": CLICK_PAUSE_MS})
        steps.append({"action": "click", "selector": LOAD_MORE})
        steps.append(
            {
                "action": "wait_for",
                "selector": f"{card_tag}:nth-of-type({done * REVIEWS_PER_LOAD + 1})",
                "timeout_ms": 15000,
            }
        )
    return steps


def load_more_steps(loads: int) -> list[dict[str, Any]]:
    """Browser steps that click a browse list's "Load more" button ``loads`` times.

    After each click, wait until the first tile of the new batch is on the page.
    """
    steps: list[dict[str, Any]] = []
    for done in range(loads):
        first_new = PAGE_SIZE + done * LOAD_MORE_SIZE + 1
        steps.append({"action": "click", "selector": BROWSE_LOAD_MORE})
        steps.append(
            {
                "action": "wait_for",
                "selector": f"{TILE}:nth-of-type({first_new})",
                "timeout_ms": 15000,
            }
        )
    return steps


def _bad_filters(query: BrowseQuery) -> Exception:
    """Rotten Tomatoes answers 404 for a filter or sort value it does not know."""
    tokens = query.path().split("/", 3)[-1]
    if not tokens:
        return NotFoundError(f"Rotten Tomatoes has no browse list {query.category!r}")
    return InvalidFilterError("these filters", tokens, category=query.category)


def suggest(value: str, choices: list[str]) -> list[str]:
    close = difflib.get_close_matches(value, choices, n=3, cutoff=0.6)
    return close or choices


def check_filters(query: BrowseQuery, options: FilterOptions | None) -> None:
    """Raise :class:`InvalidFilterError` for a value the browse page does not offer."""
    if options is None or not options.groups:
        return
    for group, values in query.filters().items():
        allowed = options.values(group)
        if not allowed:
            known = [g for g in options.groups if g != "sort"]
            raise InvalidFilterError("filter group", group, known, category=query.category)
        for value in values:
            if value not in allowed:
                choices = suggest(value, allowed)
                raise InvalidFilterError(group, value, choices, category=query.category)
    sorts = options.values("sort")
    if query.sort and sorts and query.sort not in sorts:
        raise InvalidFilterError("sort", query.sort, sorts, category=query.category)


class RottenTomatoesScraper:
    """Read Rotten Tomatoes title pages, reviews, browse lists and search.

    Args:
        api_key: Your ScrapeUnblocker API key. Defaults to the
            ``SCRAPEUNBLOCKER_KEY`` environment variable (read by the SDK).
        client: A ready ``scrapeunblocker.Client`` (or anything with a compatible
            ``get_page_source``); handy for tests.
        proxy_country: Country to route requests through. Rotten Tomatoes is a
            US site, and EU visitors get a cookie banner that covers the
            "Load More" button, so the default is ``"us"``. ``None`` lets the
            API choose.
        max_retries: Extra attempts for a request that fails transiently.
        backoff: Seconds before the first retry; doubles on each retry.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        client: Any = None,
        proxy_country: str | None = "us",
        max_retries: int = 3,
        backoff: float = 2.0,
        timeout: float = 180.0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if client is None:
            from scrapeunblocker import Client

            client = Client(api_key=api_key, timeout=timeout)
        self.client = client
        self.proxy_country = proxy_country or None
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        #: Number of API requests made so far (each page fetch is one request).
        self.requests = 0

    # -- fetching -------------------------------------------------------------

    def fetch(
        self,
        url: str,
        *,
        check: Callable[[str], bool] | None = None,
        steps: list[dict[str, Any]] | None = None,
    ) -> str:
        """The HTML of ``url``, retried on transient failures.

        ``check`` tells a complete page from an empty or challenge page (which is
        retried). With ``steps`` the page is rendered in a browser; if a later step
        fails (a "Load More" that loaded nothing) the page as it was at that moment
        is returned.
        """
        return self._fetch(url, check=check, steps=steps)[0]

    def _fetch(
        self,
        url: str,
        *,
        check: Callable[[str], bool] | None = None,
        steps: list[dict[str, Any]] | None = None,
        partial_from_step: int = 1,
    ) -> tuple[str, bool]:
        """Like :meth:`fetch`, plus whether a browser step stopped the render early.

        A failed step at ``partial_from_step`` or later returns the page as it was;
        an earlier one is retried like any transient error.
        """
        kwargs: dict[str, Any] = {}
        if self.proxy_country:
            kwargs["proxy_country"] = self.proxy_country
        if steps:
            kwargs["steps"] = steps
        attempt = 0
        while True:
            self.requests += 1
            try:
                html = self.client.get_page_source(url, **kwargs)
                if not isinstance(html, str) or (check is not None and not check(html)):
                    raise ParseError(f"the page came back without its data: {url}")
                return html, False
            except Exception as exc:
                if _is_named(exc, *_NOT_FOUND_NAMES):
                    raise NotFoundError(f"Rotten Tomatoes has no page at {url}") from exc
                retryable = isinstance(exc, ParseError) or _is_named(exc, *_TRANSIENT_NAMES)
                if steps and _is_named(exc, "StepFailedError"):
                    partial = getattr(exc, "html", None)
                    index = getattr(exc, "step_index", None)
                    usable = isinstance(partial, str) and (check is None or check(partial))
                    if isinstance(index, int) and index >= partial_from_step and usable:
                        log.info("step %s stopped the render early on %s", index, url)
                        return partial, True
                    retryable = True
                if not retryable or attempt >= self.max_retries:
                    raise
                log.info("retrying %s after %s", url, type(exc).__name__)
                self.sleep(self.backoff * (2**attempt))
                attempt += 1

    # -- title pages ----------------------------------------------------------

    def details(self, ref: str, kind: str = "movie") -> MediaDetails:
        """Everything on a title page.

        ``ref`` is a URL, a path (``m/oppenheimer_2023``, ``tv/the_bear/s01``) or a
        bare slug, which is read as a movie unless ``kind="tv"``.
        """
        url = media_url(ref, kind)
        return parse_media(self.fetch(url, check=has_media_data), url)

    def movie(self, ref: str) -> MediaDetails:
        """A movie page: scores, consensus, Movie Info, cast and where to watch."""
        return self.details(ref, "movie")

    def tv(self, ref: str, season: int | None = None) -> MediaDetails:
        """A TV series page (with its seasons) or, with ``season``, a season page
        (with its episodes)."""
        return self.details(season_path(ref, season) if season else ref, "tv")

    # -- reviews --------------------------------------------------------------

    def reviews(
        self,
        ref: str,
        review_type: str = "all-critics",
        *,
        max_reviews: int = REVIEWS_PER_LOAD,
        kind: str = "movie",
        short_retries: int = 1,
    ) -> ReviewsPage:
        """The newest reviews of a movie, TV season or episode.

        Args:
            review_type: ``all-critics``, ``top-critics``, ``all-audience`` or
                ``verified-audience`` (movies only).
            max_reviews: 1-80. Rotten Tomatoes loads 20 per "Load More" click and
                one request makes at most three clicks.
            short_retries: Rotten Tomatoes now and then drops a "Load More" click,
                so a list can come back short while more reviews exist. The request
                is repeated up to this many times and the longest list is kept.
        """
        url = reviews_url(ref, review_type, kind)
        card = "review-card-critic" if "critics" in review_type else "review-card-audience"
        steps = review_steps(card, max_reviews)
        best: ReviewsPage | None = None
        for _ in range(short_retries + 1):
            html, partial = self._fetch(url, check=has_reviews, steps=steps)
            page = parse_reviews(html, url, review_type)
            if best is None or len(page.reviews) > len(best.reviews):
                best = page
            if not partial or len(best.reviews) >= max_reviews or not page.has_more:
                break
            log.info("%s came back with %d reviews, asking again", url, len(page.reviews))
        assert best is not None
        if len(best.reviews) > max_reviews:
            best.reviews = best.reviews[:max_reviews]
            best.has_more = True
        return best

    # -- browse lists -----------------------------------------------------------

    def browse_page(
        self, query: BrowseQuery | None = None, page: int = 1, *, check: bool = True
    ) -> BrowsePage:
        """One plain browse page: the first ``28 * page`` titles of the list.

        Some filtered lists answer 404 past page 1 (Netflix titles, for one);
        :meth:`browse` falls back to :meth:`browse_more` for those.
        """
        query = query or BrowseQuery()
        url = browse_url(query, page)
        try:
            html = self.fetch(url, check=has_browse_data)
        except NotFoundError:
            if page > 1:
                raise
            raise _bad_filters(query) from None
        result = parse_browse(html, url, query.category)
        if check:
            check_filters(query, result.options)
        return result

    def browse_more(
        self, query: BrowseQuery | None = None, loads: int = 1, *, check: bool = True
    ) -> BrowsePage:
        """The first page of a list after ``loads`` clicks on its "Load more" button.

        Rendered in a browser with ScrapeUnblocker browser steps; each click adds
        30 titles (``28 + 30 * loads`` in all, up to 178). If a click loads
        nothing, the titles loaded so far are returned.
        """
        if not 1 <= loads <= MAX_LOADS:
            raise ValueError(f"loads must be between 1 and {MAX_LOADS}")
        query = query or BrowseQuery()
        url = browse_url(query, 1)
        try:
            html, _ = self._fetch(
                url, check=has_browse_data, steps=load_more_steps(loads), partial_from_step=0
            )
        except NotFoundError:
            raise _bad_filters(query) from None
        result = parse_browse(html, url, query.category, rendered=True)
        if check:
            check_filters(query, result.options)
        return result

    def browse(
        self,
        query: BrowseQuery | None = None,
        *,
        max_results: int | None = PAGE_SIZE,
        check: bool = True,
    ) -> list[BrowseItem]:
        """Titles of a browse list, each once, in the list's order (up to 178).

        Usually one request: up to 140 titles come from one plain page
        (``?page=N``). Some filtered lists answer 404 past page 1 or ignore
        ``?page=N``; for those, and past 140, the first page is rendered in a
        browser and its "Load more" button clicked (one more request).
        """
        query = query or BrowseQuery()
        want = MAX_RESULTS if max_results is None else min(max_results, MAX_RESULTS)
        if want < 1:
            raise ValueError("max_results must be at least 1")
        result: BrowsePage | None = None
        if want <= PAGE_SIZE * MAX_PAGES:
            pages = math.ceil(want / PAGE_SIZE)
            try:
                result = self.browse_page(query, pages, check=check)
            except NotFoundError:
                log.info("%s has no ?page=%d; clicking Load more instead", query.path(), pages)
            if (
                result is not None
                and pages > 1
                and result.has_next_page
                and len(result.items) <= PAGE_SIZE * (pages - 1)
            ):
                log.info("%s ignored ?page=%d; clicking Load more instead", query.path(), pages)
                result = None
        if result is None:
            loads = min(MAX_LOADS, math.ceil((want - PAGE_SIZE) / LOAD_MORE_SIZE))
            result = self.browse_more(query, loads, check=check)
        items: list[BrowseItem] = []
        seen: set[str] = set()
        for item in result.items:
            key = item.ems_id or item.url
            if key not in seen:
                seen.add(key)
                items.append(item)
        for position, item in enumerate(items, 1):
            item.position = position
        return items[:want]

    def filter_options(self, category: str = "movies_in_theaters") -> FilterOptions:
        """The sort orders and filter values (with labels) a browse list offers."""
        return self.browse_page(BrowseQuery(category=category), check=False).options or (
            FilterOptions(category=category)
        )

    # -- search -------------------------------------------------------------------

    def search(self, term: str, *, types: list[str] | None = None) -> list[SearchResult]:
        """Movies, TV series and people matching ``term`` (up to 10 of each).

        ``types`` keeps only ``movie``, ``tv`` and/or ``celebrity`` results.
        """
        results = parse_search(self.fetch(search_url(term), check=has_search_data))
        if types:
            results = [r for r in results if r.type in types]
        return results
