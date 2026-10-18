from __future__ import annotations

import pytest
from conftest import (
    EMPTY_REVIEWS,
    AuthenticationError,
    ScrapeTimeoutError,
    StepFailedError,
    TargetNotFoundError,
    fixture_html,
)

from rotten_tomatoes_scraper import (
    BrowseQuery,
    InvalidFilterError,
    NotFoundError,
    ParseError,
)
from rotten_tomatoes_scraper.scraper import (
    BROWSE_LOAD_MORE,
    LOAD_MORE,
    load_more_steps,
    review_steps,
)

RT = "https://www.rottentomatoes.com"
MOVIE = fixture_html("movie_oppenheimer_2023.html")
CRITICS = fixture_html("reviews_critics.html")


def test_retries_transient_errors_with_backoff(make_scraper):
    answers = [ScrapeTimeoutError("slow"), ScrapeTimeoutError("slow"), MOVIE]
    scraper, client = make_scraper(lambda url, kw: answers.pop(0), backoff=1.5)
    assert scraper.movie("oppenheimer_2023").tomatometer == 93
    assert len(client.calls) == 3
    assert scraper.sleeps == [1.5, 3.0]
    assert scraper.requests == 3


def test_retries_pages_without_data(make_scraper):
    answers = ["<html><title>Just a moment...</title></html>", MOVIE]
    scraper, client = make_scraper(lambda url, kw: answers.pop(0))
    assert scraper.movie("oppenheimer_2023").title == "Oppenheimer"
    assert len(client.calls) == 2


def test_gives_up_after_max_retries(make_scraper):
    scraper, client = make_scraper(lambda url, kw: ScrapeTimeoutError("slow"), max_retries=2)
    with pytest.raises(ScrapeTimeoutError):
        scraper.movie("oppenheimer_2023")
    assert len(client.calls) == 3
    scraper, client = make_scraper(lambda url, kw: "<html></html>", max_retries=1)
    with pytest.raises(ParseError):
        scraper.movie("oppenheimer_2023")
    assert len(client.calls) == 2


def test_does_not_retry_other_errors(make_scraper):
    scraper, client = make_scraper(lambda url, kw: AuthenticationError("bad key"))
    with pytest.raises(AuthenticationError):
        scraper.movie("oppenheimer_2023")
    assert len(client.calls) == 1


def test_missing_page_is_not_found(make_scraper):
    scraper, client = make_scraper(lambda url, kw: TargetNotFoundError("404"))
    with pytest.raises(NotFoundError):
        scraper.movie("no_such_movie_2099")
    assert len(client.calls) == 1


def test_proxy_country(make_scraper):
    scraper, client = make_scraper(lambda url, kw: MOVIE)
    scraper.movie("oppenheimer_2023")
    assert client.calls[0] == (f"{RT}/m/oppenheimer_2023", {"proxy_country": "us"})
    scraper, client = make_scraper(lambda url, kw: MOVIE, proxy_country=None)
    scraper.movie("oppenheimer_2023")
    assert client.calls[0][1] == {}


def test_tv_and_season_urls(make_scraper):
    scraper, client = make_scraper(lambda url, kw: fixture_html("tv_the_bear_s01.html"))
    season = scraper.tv("the_bear", season=1)
    assert client.calls[0][0] == f"{RT}/tv/the_bear/s01"
    assert season.title == "The Bear: Season 1"
    scraper.tv("https://www.rottentomatoes.com/tv/the_bear")
    assert client.calls[1][0] == f"{RT}/tv/the_bear"


def test_review_steps():
    assert review_steps("review-card-critic", 20) == [
        {
            "action": "wait_for",
            "selector": 'review-card-critic, [data-qa="no-reviews-text"]',
            "timeout_ms": 25000,
        }
    ]
    steps = review_steps("review-card-audience", 80)
    assert len(steps) == 10
    assert [s["action"] for s in steps[1:4]] == ["wait", "click", "wait_for"]
    assert steps[2]["selector"] == LOAD_MORE
    assert steps[-1]["selector"] == "review-card-audience:nth-of-type(61)"
    with pytest.raises(ValueError):
        review_steps("review-card-critic", 81)


def test_reviews_renders_with_browser_steps(make_scraper):
    scraper, client = make_scraper(lambda url, kw: CRITICS)
    page = scraper.reviews("oppenheimer_2023", "top-critics", max_reviews=3)
    url, kwargs = client.calls[0]
    assert url == f"{RT}/m/oppenheimer_2023/reviews/top-critics"
    assert kwargs["proxy_country"] == "us" and len(kwargs["steps"]) == 1
    assert [r.critic for r in page.reviews] == ["Billie Melissa", "Christos Tsiolkas", "Anna Smith"]
    assert page.has_more


def test_reviews_keeps_what_loaded_when_a_later_step_fails(make_scraper):
    answers = [StepFailedError(6, CRITICS), StepFailedError(3, CRITICS)]
    scraper, client = make_scraper(lambda url, kw: answers.pop(0))
    page = scraper.reviews("oppenheimer_2023", max_reviews=60)
    # The short list is asked for once more, then the longest one is kept.
    assert len(client.calls) == 2 and len(page.reviews) == 5 and page.has_more
    assert scraper.sleeps == []


def test_reviews_retry_when_nothing_rendered(make_scraper):
    answers = [StepFailedError(0, "<html></html>"), CRITICS]
    scraper, client = make_scraper(lambda url, kw: answers.pop(0))
    assert len(scraper.reviews("oppenheimer_2023", max_reviews=20).reviews) == 5
    assert len(client.calls) == 2 and len(scraper.sleeps) == 1


def test_reviews_of_a_title_without_reviews(make_scraper):
    scraper, client = make_scraper(lambda url, kw: EMPTY_REVIEWS)
    page = scraper.reviews("tv/the_bear/s01", "all-audience", max_reviews=40)
    assert page.reviews == [] and not page.has_more and len(client.calls) == 1


def test_reviews_validate_before_any_request(make_scraper):
    scraper, client = make_scraper(lambda url, kw: CRITICS)
    with pytest.raises(ValueError):
        scraper.reviews("the_bear", kind="tv")
    with pytest.raises(ValueError):
        scraper.reviews("oppenheimer_2023", max_reviews=200)
    assert client.calls == []


def test_browse_asks_for_the_page_that_covers_max_results(make_scraper):
    scraper, client = make_scraper(lambda url, kw: fixture_html("browse_in_theaters.html"))
    items = scraper.browse(BrowseQuery(sort="popular"), max_results=3)
    assert client.calls[0][0] == f"{RT}/browse/movies_in_theaters/sort:popular"
    assert [i.position for i in items] == [1, 2, 3]
    scraper.browse(BrowseQuery(genres=["horror"]), max_results=60)
    assert client.calls[1][0] == f"{RT}/browse/movies_in_theaters/genres:horror?page=3"
    assert "steps" not in client.calls[1][1]


def test_browse_falls_back_to_load_more_when_paging_is_refused(make_scraper):
    def responder(url, kw):
        if "?page=" in url:
            return TargetNotFoundError("404")
        return fixture_html("browse_load_more.html")

    scraper, client = make_scraper(responder)
    query = BrowseQuery("movies_at_home", affiliates=["netflix"], sort="popular")
    items = scraper.browse(query, max_results=60, check=False)
    assert len(client.calls) == 2
    url, kwargs = client.calls[1]
    assert url == f"{RT}/browse/movies_at_home/affiliates:netflix~sort:popular"
    assert kwargs["steps"] == load_more_steps(2)
    assert len(items) == 6


def test_browse_falls_back_when_paging_is_ignored(make_scraper):
    def responder(url, kw):
        # A plain page that came back with page 1 only, although more exist.
        if "?page=" in url:
            return fixture_html("browse_in_theaters.html")
        return fixture_html("browse_load_more.html")

    scraper, client = make_scraper(responder)
    items = scraper.browse(BrowseQuery(sort="popular"), max_results=50)
    assert len(client.calls) == 2 and client.calls[0][0].endswith("?page=2")
    assert client.calls[1][1]["steps"] == load_more_steps(1)
    assert [i.position for i in items] == [1, 2, 3, 4, 5, 6]


def test_browse_past_140_clicks_load_more(make_scraper):
    scraper, client = make_scraper(lambda url, kw: fixture_html("browse_load_more.html"))
    scraper.browse(BrowseQuery("movies_at_home"), max_results=None, check=False)
    steps = client.calls[0][1]["steps"]
    assert len(steps) == 10 and steps[0]["selector"] == BROWSE_LOAD_MORE
    assert steps[-1]["selector"].endswith(":nth-of-type(149)")


def test_browse_load_more_keeps_page_when_button_is_gone(make_scraper):
    scraper, client = make_scraper(
        lambda url, kw: StepFailedError(0, fixture_html("browse_in_theaters.html"))
    )
    page = scraper.browse_more(BrowseQuery(), loads=2)
    assert len(page.items) == 6 and len(client.calls) == 1


def test_browse_unknown_filter_404(make_scraper):
    scraper, client = make_scraper(lambda url, kw: TargetNotFoundError("404"))
    with pytest.raises(InvalidFilterError) as info:
        scraper.browse(BrowseQuery(genres=["horrror"]))
    assert "genres:horrror" in str(info.value) and "movies_in_theaters" in str(info.value)
    assert len(client.calls) == 1


def test_browse_checks_filters_against_the_page(make_scraper):
    scraper, _ = make_scraper(lambda url, kw: fixture_html("browse_in_theaters.html"))
    with pytest.raises(InvalidFilterError) as info:
        scraper.browse(BrowseQuery(genres=["horrorr"]))
    assert info.value.choices == ["horror"]
    with pytest.raises(InvalidFilterError, match="filter group 'affiliates'"):
        scraper.browse(BrowseQuery(affiliates=["netflix"]))
    assert len(scraper.browse(BrowseQuery(affiliates=["netflix"]), check=False)) == 6
    scraper, _ = make_scraper(lambda url, kw: fixture_html("browse_tv.html"))
    with pytest.raises(InvalidFilterError, match="sort 'top_box_office'"):
        scraper.browse(BrowseQuery("tv_series_browse", sort="top_box_office"))


def test_browse_rejects_bad_limits(make_scraper):
    scraper, client = make_scraper(lambda url, kw: fixture_html("browse_in_theaters.html"))
    with pytest.raises(ValueError):
        scraper.browse(max_results=0)
    with pytest.raises(ValueError):
        scraper.browse_more(loads=6)
    assert client.calls == []


def test_filter_options(make_scraper):
    scraper, client = make_scraper(lambda url, kw: fixture_html("browse_tv.html"))
    options = scraper.filter_options("tv_series_browse")
    assert client.calls[0][0] == f"{RT}/browse/tv_series_browse/"
    assert "tv14" in options.values("ratings")


def test_search(make_scraper):
    scraper, client = make_scraper(lambda url, kw: fixture_html("search_batman.html"))
    results = scraper.search("the batman", types=["tv"])
    assert client.calls[0][0] == f"{RT}/search?search=the%20batman"
    assert len(results) == 3 and {r.type for r in results} == {"tv"}
    scraper, client = make_scraper(lambda url, kw: fixture_html("search_empty.html"))
    assert scraper.search("zqxwvplmk") == [] and len(client.calls) == 1
