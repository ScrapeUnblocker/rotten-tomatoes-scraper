from __future__ import annotations

import re

import pytest
from conftest import EMPTY_REVIEWS, fixture_html

from rotten_tomatoes_scraper import ParseError
from rotten_tomatoes_scraper.parsing import (
    attrs,
    money,
    parse_browse,
    parse_date,
    parse_media,
    parse_reviews,
    parse_search,
    runtime_minutes,
    text,
)

RT = "https://www.rottentomatoes.com"


@pytest.fixture(scope="module")
def movie():
    return parse_media(fixture_html("movie_oppenheimer_2023.html"), f"{RT}/m/oppenheimer_2023")


def test_movie_scores(movie):
    assert movie.type == "movie"
    assert movie.title == "Oppenheimer" and movie.year == 2023
    assert movie.url == f"{RT}/m/oppenheimer_2023"
    assert movie.ems_id == "07d7f9a2-3fa1-342a-b6ca-27fd594e04c6"
    assert (movie.tomatometer, movie.tomatometer_state) == (93, "certified_fresh")
    assert (movie.critic_reviews, movie.critic_average_rating) == (510, 8.6)
    assert (movie.top_critics_tomatometer, movie.top_critic_reviews) == (95, 87)
    assert (movie.popcornmeter, movie.popcornmeter_state) == (88, "verified_hot")
    assert movie.audience_ratings == "25,000+ Ratings"
    assert movie.audience_average_rating == 4.4
    assert movie.verified_popcornmeter == 91
    assert movie.verified_audience_ratings == "10,000+ Verified Ratings"
    assert set(movie.scores) == {
        "tomatometer",
        "top_critics",
        "popcornmeter",
        "verified_popcornmeter",
    }
    critics = movie.scores["tomatometer"]
    assert (critics.liked_count, critics.not_liked_count) == (474, 36)


def test_movie_scores_from_score_percent_only():
    # Current pages dropped "score" and keep only "scorePercent": "93%".
    html = re.sub(r'"score":"\d+",', "", fixture_html("movie_oppenheimer_2023.html"))
    assert '"score":' not in html
    movie = parse_media(html, f"{RT}/m/oppenheimer_2023")
    assert (movie.tomatometer, movie.tomatometer_state) == (93, "certified_fresh")
    assert movie.top_critics_tomatometer == 95
    assert (movie.popcornmeter, movie.popcornmeter_state) == (88, "verified_hot")
    assert movie.audience_ratings == "25,000+ Ratings"
    assert movie.verified_popcornmeter == 91


def test_movie_info(movie):
    assert movie.critics_consensus.startswith("Oppenheimer marks another engrossing achievement")
    assert movie.audience_says.startswith("Oppenheimer is an intelligent movie")
    assert movie.synopsis.startswith("During World War II")
    assert movie.content_rating == "R"
    assert movie.content_rating_reasons == ["Nudity", "Language", "Some Sexuality"]
    assert movie.genres == ["Biography", "History", "Drama"]
    assert movie.original_language == "English"
    assert (movie.runtime, movie.runtime_minutes) == ("3h 0m", 180)
    assert (movie.release_date, movie.release_type) == ("2023-07-21", "Wide")
    assert movie.streaming_release_date == "2023-11-21"
    assert (movie.box_office, movie.box_office_usd) == ("$330.0M", 330_000_000)
    assert movie.directors == ["Christopher Nolan"]
    assert movie.credits["Distributor"] == ["Universal Pictures"]
    assert movie.credits["Producer"] == ["Emma Thomas", "Charles Roven", "Christopher Nolan"]
    assert "Rating" not in movie.credits and movie.info["Rating"].startswith("R (")
    assert (movie.status, movie.status_date) == ("out_of_theaters", "2023-07-21")


def test_movie_cast_and_where_to_watch(movie):
    murphy = movie.cast[1]
    assert (murphy.name, murphy.role) == ("Cillian Murphy", "J. Robert Oppenheimer")
    assert murphy.url == f"{RT}/celebrity/cillian_murphy"
    assert [w.service for w in movie.where_to_watch] == ["fandango", "peacock"]
    assert movie.where_to_watch[1].sponsored is True
    assert movie.poster.startswith("https://resizing.flixster.com/")


def test_movie_without_scores():
    movie = parse_media(fixture_html("movie_no_scores.html"), f"{RT}/m/oppenheimer")
    assert movie.tomatometer is None and movie.tomatometer_state is None
    assert movie.popcornmeter is None and movie.scores == {}
    assert movie.genres == ["Documentary"]
    assert movie.runtime_minutes == 43
    assert movie.poster is None and movie.status is None


def test_tv_series():
    show = parse_media(fixture_html("tv_the_bear.html"), f"{RT}/tv/the_bear")
    assert show.type == "tv_series" and show.title == "The Bear"
    # A series shows the average of its seasons, never "certified".
    assert (show.tomatometer, show.tomatometer_state) == (93, "fresh")
    assert (show.popcornmeter, show.popcornmeter_state) == (79, "upright")
    assert show.verified_popcornmeter is None
    assert show.content_rating == "TV-MA"
    assert show.credits["Network"] == ["Hulu"]
    assert [s.number for s in show.seasons] == [5, 4, 3, 2, 1]
    first = show.seasons[-1]
    assert (first.title, first.url) == ("Season 1", f"{RT}/tv/the_bear/s01")
    assert (first.tomatometer, first.tomatometer_state, first.air_date) == (
        100,
        "certified_fresh",
        "2022-06",
    )
    assert show.where_to_watch[0].seasons == "Seasons 1-5"
    assert show.episodes == []


def test_tv_season():
    season = parse_media(fixture_html("tv_the_bear_s01.html"), f"{RT}/tv/the_bear/s01")
    assert season.type == "tv_season"
    assert season.title == "The Bear: Season 1"
    assert (season.series_title, season.series_url) == ("The Bear", f"{RT}/tv/the_bear")
    assert season.season_number == 1 and season.year == 2022
    assert (season.tomatometer, season.critic_reviews) == (100, 82)
    assert season.critics_consensus.startswith("Like an expertly confected sandwich")
    assert len(season.episodes) == 8
    first = season.episodes[0]
    assert (first.number, first.title, first.air_date) == (1, "System", "2022-06-22")
    assert first.url == f"{RT}/tv/the_bear/s01/e01"
    assert first.description.startswith("Carmy attempts")


def test_media_page_without_data():
    with pytest.raises(ParseError):
        parse_media("<html><title>Just a moment...</title></html>", "u")


def test_browse_page():
    page = parse_browse(fixture_html("browse_in_theaters.html"), "u", "movies_in_theaters")
    assert len(page.items) == 6 and page.has_next_page
    first, hadestown, obsession = page.items[0], page.items[2], page.items[4]
    assert (first.position, first.title, first.type) == (1, "Always Lalisa", "movie")
    assert first.url == f"{RT}/m/always_lalisa"
    assert (first.tomatometer, first.popcornmeter, first.popcornmeter_state) == (
        None,
        100,
        "upright",
    )
    assert (first.date_label, first.date, first.date_text) == (
        "Opened",
        "2026-10-12",
        "Opened Oct 12, 2026",
    )
    assert (hadestown.tomatometer, hadestown.tomatometer_state) == (97, "fresh")
    assert hadestown.popcornmeter_state == "verified_hot"
    assert hadestown.date_label == "Re-released"
    assert obsession.tomatometer_state == "certified_fresh"
    assert len(first.ems_id) == 36 and first.poster.startswith("https://")


def test_browse_filter_options():
    page = parse_browse(fixture_html("browse_in_theaters.html"), "u", "movies_in_theaters")
    options = page.options
    assert options.category == "movies_in_theaters"
    assert "top_box_office" in options.values("sort")
    assert "horror" in options.values("genres") and len(options.values("genres")) == 38
    assert options.values("critics") == ["certified_fresh", "fresh", "rotten"]
    assert options.values("affiliates") == []
    labels = {o.value: o.label for o in options.groups["genres"]}
    assert labels["faith_and_spirituality"] == "Faith & Spirituality"


def test_browse_tv_page():
    page = parse_browse(fixture_html("browse_tv.html"), "u", "tv_series_browse")
    war = page.items[0]
    assert (war.type, war.title, war.tomatometer, war.popcornmeter) == ("tv", "War", 88, 65)
    assert (war.date_label, war.date, war.date_text) == (
        "Latest Episode",
        None,
        "Latest Episode: Oct 15",
    )
    assert "tvma" in page.options.values("ratings")
    assert "netflix" in page.options.values("affiliates")


def test_browse_rendered_page_reads_the_load_more_button():
    html = fixture_html("browse_load_more.html")
    page = parse_browse(html, "u", rendered=True)
    assert len(page.items) == 6 and page.has_next_page
    hidden = html.replace('<button class=""', '<button class="hide"')
    assert parse_browse(hidden, "u", rendered=True).has_next_page is False


def test_search():
    results = parse_search(fixture_html("search_batman.html"))
    assert [r.type for r in results] == ["movie"] * 3 + ["tv"] * 3 + ["celebrity"] * 3
    batman = results[0]
    assert (batman.title, batman.year, batman.tomatometer) == ("The Batman", 2022, 85)
    assert batman.tomatometer_state == "certified_fresh"
    assert batman.url == f"{RT}/m/the_batman"
    assert "Zoë Kravitz" in batman.cast
    animated = next(r for r in results if r.title == "Batman: The Animated Series")
    assert (animated.start_year, animated.end_year, animated.tomatometer) == (1992, 1995, None)
    assert results[-1].url.startswith(f"{RT}/celebrity/")
    assert parse_search(fixture_html("search_empty.html")) == []


def test_critic_reviews():
    page = parse_reviews(fixture_html("reviews_critics.html"), "u", "all-critics")
    assert len(page.reviews) == 5 and page.has_more
    first = page.reviews[0]
    assert (first.position, first.critic, first.publication) == (
        1,
        "Billie Melissa",
        "Men's Journal",
    )
    assert (first.sentiment, first.original_score) == ("fresh", None)
    assert (first.date, first.date_text) == ("2026-10-07", "Oct 7, 2026")
    assert first.tomatometer_approved and not first.top_critic
    assert first.critic_url == f"{RT}/critic/billie-melissa"
    assert first.publication_url == f"{RT}/profiles/publication/100010118"
    assert first.quote == "Nolan is a master at delivering feeling through atmosphere."
    assert first.review_url.startswith("https://")
    assert page.reviews[1].sentiment == "rotten"
    assert any(r.original_score for r in page.reviews)
    assert any(r.top_critic for r in page.reviews)


def test_audience_reviews():
    page = parse_reviews(fixture_html("reviews_audience.html"), "u", "verified-audience")
    assert len(page.reviews) == 4 and page.has_more
    first = page.reviews[0]
    assert (first.user, first.rating, first.verified) == ("Viewer A", 5.0, True)
    assert (first.date, first.review) == ("2026-04-20", "One of my favorite movies")
    assert first.rating_id == "cbb7bf8b-3ea0-4fc4-b5c2-49c663e3dc46"


def test_empty_reviews_and_missing_data():
    page = parse_reviews(EMPTY_REVIEWS, "u", "top-critics")
    assert page.reviews == [] and page.has_more is False
    with pytest.raises(ParseError):
        parse_reviews("<html></html>", "u", "all-critics")


@pytest.mark.parametrize(
    "value, expected",
    [
        ("Jul 21, 2023", "2023-07-21"),
        ("Opened Oct 3, 2026", "2026-10-03"),
        ("Jul 21, 2023, Wide", "2023-07-21"),
        ("Aired Jun 22, 2022", "2022-06-22"),
        ("Jun 2026", "2026-06"),
        ("34 min ago", None),
        ("Latest Episode: Oct 15", None),
        ("", None),
    ],
)
def test_parse_date(value, expected):
    assert parse_date(value) == expected


def test_small_helpers():
    assert runtime_minutes("3h 0m") == 180
    assert runtime_minutes("45m") == 45
    assert runtime_minutes("2h") == 120
    assert runtime_minutes("TV-MA") is None
    assert money("$330.0M") == 330_000_000
    assert money("$950.3K") == 950_300
    assert money("$1.2B") == 1_200_000_000
    assert money("n/a") is None
    assert text("<p><em>Oppenheimer</em> , a  film &amp; more </p>") == "Oppenheimer, a film & more"
    assert attrs(' class="a" hidden data-x="1 &amp; 2"') == {
        "class": "a",
        "hidden": "",
        "data-x": "1 & 2",
    }
