from __future__ import annotations

import pytest

from rotten_tomatoes_scraper.urls import (
    MAX_RESULTS,
    BrowseQuery,
    browse_url,
    media_kind,
    media_path,
    media_url,
    parse_browse_url,
    reviews_url,
    search_url,
    season_path,
)

RT = "https://www.rottentomatoes.com"


@pytest.mark.parametrize(
    "ref, kind, path",
    [
        ("oppenheimer_2023", "movie", "/m/oppenheimer_2023"),
        ("m/oppenheimer_2023", "tv", "/m/oppenheimer_2023"),
        (f"{RT}/m/oppenheimer_2023/reviews/top-critics?x=1", "movie", "/m/oppenheimer_2023"),
        ("the_bear", "tv", "/tv/the_bear"),
        ("the_bear/s1", "tv", "/tv/the_bear/s01"),
        ("tv/the_bear/s02/", "movie", "/tv/the_bear/s02"),
        ("/tv/the_bear/s01/e3", "movie", "/tv/the_bear/s01/e03"),
        (f"{RT}/tv/the_bear/s01#episodes", "movie", "/tv/the_bear/s01"),
    ],
)
def test_media_path(ref, kind, path):
    assert media_path(ref, kind) == path


@pytest.mark.parametrize(
    "ref", ["", "   ", "https://example.com/m/x", f"{RT}/browse/movies_in_theaters"]
)
def test_media_path_rejects_other_addresses(ref):
    with pytest.raises(ValueError):
        media_path(ref)


def test_media_url_and_kind():
    assert media_url("dune_part_two") == f"{RT}/m/dune_part_two"
    assert media_kind("/m/x") == "movie"
    assert media_kind("/tv/x") == "tv_series"
    assert media_kind("/tv/x/s01") == "tv_season"
    assert media_kind("/tv/x/s01/e02") == "tv_episode"


def test_season_path():
    assert season_path("the_bear", 2) == "/tv/the_bear/s02"
    assert season_path("tv/the_bear/s01", 3) == "/tv/the_bear/s03"
    with pytest.raises(ValueError):
        season_path("the_bear", 0)
    with pytest.raises(ValueError):
        season_path("m/oppenheimer_2023", 1)


def test_reviews_url():
    assert reviews_url("oppenheimer_2023") == f"{RT}/m/oppenheimer_2023/reviews/all-critics"
    assert (
        reviews_url("tv/the_bear/s01", "all-audience")
        == f"{RT}/tv/the_bear/s01/reviews/all-audience"
    )


@pytest.mark.parametrize(
    "ref, review_type, message",
    [
        ("oppenheimer_2023", "critics", "unknown review type"),
        ("tv/the_bear", "all-critics", "per season"),
        ("tv/the_bear/s01", "verified-audience", "movies only"),
        ("tv/the_bear/s01/e01", "all-audience", "episodes only"),
    ],
)
def test_reviews_url_rejects_lists_that_do_not_exist(ref, review_type, message):
    with pytest.raises(ValueError, match=message):
        reviews_url(ref, review_type)


def test_browse_query_path_and_url():
    query = BrowseQuery(
        "movies_at_home",
        sort="Popular",
        genres=["Horror", " comedy", ""],
        affiliates=["netflix"],
        extra={"Studios": ["a24"]},
    )
    path = "/browse/movies_at_home/genres:horror,comedy~affiliates:netflix~studios:a24~sort:popular"
    assert query.path() == path
    assert browse_url(query) == RT + path
    assert browse_url(query, 3) == RT + path + "?page=3"
    assert browse_url(BrowseQuery()) == f"{RT}/browse/movies_in_theaters/"
    with pytest.raises(ValueError):
        browse_url(query, 6)


def test_browse_query_validates_list_and_sort():
    with pytest.raises(ValueError, match="unknown list"):
        BrowseQuery("movies_on_tv")
    with pytest.raises(ValueError, match="unknown sort"):
        BrowseQuery(sort="cheapest")


def test_parse_browse_url_round_trip():
    url = f"{RT}/browse/movies_at_home/critics:certified_fresh~affiliates:netflix,max~sort:newest"
    query = parse_browse_url(url)
    assert query.category == "movies_at_home"
    assert query.affiliates == ["netflix", "max"]
    assert query.critics == ["certified_fresh"]
    assert query.sort == "newest"
    assert browse_url(query) == url
    plain = parse_browse_url(f"{RT}/browse/tv_series_browse/")
    assert plain.category == "tv_series_browse" and plain.filters() == {} and plain.sort is None
    assert parse_browse_url(f"{RT}/browse/movies_in_theaters/studios:a24").extra == {
        "studios": ["a24"]
    }


@pytest.mark.parametrize(
    "url", ["https://example.com/browse/movies_at_home", f"{RT}/m/oppenheimer_2023", f"{RT}/"]
)
def test_parse_browse_url_rejects_other_urls(url):
    with pytest.raises(ValueError):
        parse_browse_url(url)


def test_search_url_and_limits():
    assert search_url(" the batman ") == f"{RT}/search?search=the%20batman"
    with pytest.raises(ValueError):
        search_url(" ")
    assert MAX_RESULTS == 178
