from __future__ import annotations

import argparse
import csv
import io
import json

import pytest
from conftest import FakeClient, fixture_html

from rotten_tomatoes_scraper import RottenTomatoesScraper, cli


def parse(*argv: str) -> argparse.Namespace:
    return cli.build_parser().parse_args(list(argv))


def test_browse_arguments_build_a_query():
    args = parse(
        "browse", "movies_at_home", "--sort", "critic_highest",
        "--genre", "horror,comedy", "--rating", "r", "--critics", "certified_fresh",
        "--audience", "verified_hot", "--service", "netflix,max",
        "--filter", "studios:a24", "--max", "100", "--no-check",
    )  # fmt: skip
    query = cli.query_from_args(args)
    assert query.category == "movies_at_home" and query.sort == "critic_highest"
    assert query.genres == ["horror", "comedy"] and query.ratings == ["r"]
    assert query.critics == ["certified_fresh"] and query.audience == ["verified_hot"]
    assert query.affiliates == ["netflix", "max"]
    assert query.extra == {"studios": ["a24"]}
    assert args.max_results == 100 and args.no_check


def test_browse_url_argument_keeps_its_filters():
    url = "https://www.rottentomatoes.com/browse/tv_series_browse/affiliates:max~sort:popular"
    query = cli.query_from_args(parse("browse", "--url", url, "--sort", "newest"))
    assert query.category == "tv_series_browse"
    assert query.affiliates == ["max"] and query.sort == "newest"


def test_defaults():
    args = parse("browse")
    assert args.category == "movies_in_theaters" and args.max_results == 28
    assert args.format == "json" and args.proxy_country == "us" and args.retries == 3
    reviews = parse("reviews", "oppenheimer_2023")
    assert reviews.type == "all-critics" and reviews.max_reviews == 20 and not reviews.tv


@pytest.mark.parametrize(
    "argv",
    [
        ("browse", "movies_on_tv"),
        ("browse", "--max", "0"),
        ("browse", "--max", "500"),
        ("browse", "--sort", "cheapest"),
        ("browse", "--filter", "studios"),
        ("reviews", "x", "--type", "critics"),
        ("reviews", "x", "--max", "81"),
        ("tv", "the_bear", "--season", "0"),
        ("movie",),
    ],
)
def test_bad_arguments_exit(argv):
    with pytest.raises(SystemExit):
        parse(*argv)


@pytest.fixture
def fake_scraper(monkeypatch):
    """Route the CLI to a scraper whose client answers from fixtures."""

    def responder(url, kw):
        if "/reviews/" in url:
            return fixture_html("reviews_critics.html")
        if "/browse/" in url:
            return fixture_html("browse_in_theaters.html")
        if "/search" in url:
            return fixture_html("search_batman.html")
        if "/tv/" in url:
            return fixture_html("tv_the_bear_s01.html")
        return fixture_html("movie_oppenheimer_2023.html")

    client = FakeClient(responder)

    def make(args):
        return RottenTomatoesScraper(client=client, sleep=lambda s: None)

    monkeypatch.setattr(cli, "make_scraper", make)
    return client


def test_main_movie_writes_json(fake_scraper, capsys):
    assert cli.main(["movie", "oppenheimer_2023"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["tomatometer"] == 93 and data["cast"][1]["name"] == "Cillian Murphy"
    assert cli.main(["movie", "oppenheimer_2023", "oppenheimer_2023", "-f", "table"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split()[:2] == ["TOMATOMETER", "POPCORNMETER"] and len(lines) == 3


def test_main_tv_season(fake_scraper, capsys):
    assert cli.main(["tv", "the_bear", "--season", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["season_number"] == 1
    assert fake_scraper.calls[-1][0].endswith("/tv/the_bear/s01")


def test_main_reviews_to_csv_file(fake_scraper, tmp_path, capsys):
    out = tmp_path / "reviews.csv"
    argv = ["reviews", "oppenheimer_2023", "--type", "top-critics", "-f", "csv", "-o", str(out)]
    assert cli.main(argv) == 0
    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8"))))
    assert len(rows) == 5 and rows[0]["critic"] == "Billie Melissa"
    assert "5 reviews (more available), 1 requests" in capsys.readouterr().err


def test_main_reviews_of_a_season(fake_scraper, capsys):
    assert cli.main(["reviews", "the_bear", "--tv", "--season", "2", "--type", "all-audience"]) == 0
    assert fake_scraper.calls[-1][0].endswith("/tv/the_bear/s02/reviews/all-audience")


def test_main_browse_and_search_tables(fake_scraper, capsys):
    assert cli.main(["browse", "--genre", "horror", "--max", "3", "-f", "table"]) == 0
    out, err = capsys.readouterr()
    assert out.splitlines()[0].split() == ["#", "TOMATOMETER", "POPCORNMETER", "TITLE", "DATE"]
    assert "Always Lalisa" in out and "3 titles, 1 requests" in err
    assert cli.main(["search", "batman", "--type", "movie", "-f", "table"]) == 0
    out = capsys.readouterr().out
    assert "The Batman" in out and "celebrity" not in out


def test_main_filters_table(fake_scraper, capsys):
    assert cli.main(["filters", "-f", "table"]) == 0
    out = capsys.readouterr().out
    assert "[genres]" in out and "faith_and_spirituality" in out and "[sort]" in out


def test_main_reports_errors(fake_scraper, capsys):
    assert cli.main(["reviews", "tv/the_bear"]) == 1
    assert "per season" in capsys.readouterr().err
    assert cli.main(["browse", "--service", "netflix"]) == 1
    assert "filter group 'affiliates'" in capsys.readouterr().err
    assert cli.main(["-v", "tv", "a", "b", "--season", "1"]) == 1
    assert "one series at a time" in capsys.readouterr().err
    assert cli.main(["search", "batman", "--type", "movies"]) == 1
    assert "unknown --type 'movies'" in capsys.readouterr().err
