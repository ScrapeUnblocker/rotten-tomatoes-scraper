from __future__ import annotations

import csv
import io
import json

import pytest
from conftest import fixture_html

from rotten_tomatoes_scraper.export import render, to_csv, to_table, write
from rotten_tomatoes_scraper.models import Option
from rotten_tomatoes_scraper.parsing import parse_browse, parse_media, parse_reviews


@pytest.fixture(scope="module")
def titles():
    return parse_browse(fixture_html("browse_in_theaters.html"), "u").items


@pytest.fixture(scope="module")
def movie():
    return parse_media(fixture_html("movie_oppenheimer_2023.html"), "u")


def test_json_and_jsonl(titles):
    data = json.loads(render(titles, "json"))
    assert data[0]["title"] == "Always Lalisa"
    lines = render(titles, "jsonl").splitlines()
    assert len(lines) == len(titles)
    assert json.loads(lines[2])["tomatometer"] == 97


def test_csv_flattens_lists_and_dicts(movie, titles):
    rows = list(csv.DictReader(io.StringIO(to_csv(titles))))
    assert len(rows) == len(titles) and rows[2]["tomatometer"] == "97"
    row = next(csv.DictReader(io.StringIO(to_csv([movie]))))
    assert row["genres"] == "Biography | History | Drama"
    assert json.loads(row["cast"])[1]["name"] == "Cillian Murphy"
    assert json.loads(row["scores"])["tomatometer"]["score"] == 93
    assert to_csv([]) == ""


def test_tables(movie, titles):
    lines = to_table(titles).splitlines()
    assert lines[0].split() == ["#", "TOMATOMETER", "POPCORNMETER", "TITLE", "DATE"]
    assert "97% fresh" in lines[3] and "98% hot" in lines[3] and "Hadestown" in lines[3]
    assert "-" in lines[1].split()[1]
    detail = to_table([movie]).splitlines()[1]
    assert detail.startswith("93% certified") and "88% hot" in detail and "3h 0m" in detail
    reviews = parse_reviews(fixture_html("reviews_critics.html"), "u", "all-critics").reviews
    first = to_table(reviews).splitlines()[1]
    assert first.split()[0] == "fresh" and "Billie Melissa" in first and "2026-10-07" in first
    assert to_table([]) == "(no results)\n"
    with pytest.raises(ValueError):
        to_table([Option("a", "A")])


def test_single_object_and_errors(movie, titles, tmp_path):
    assert json.loads(render(movie, "json"))["title"] == "Oppenheimer"
    with pytest.raises(ValueError):
        render(titles, "xml")
    path = tmp_path / "titles.csv"
    write(titles, "csv", str(path))
    text = path.read_text(encoding="utf-8")
    assert "Hadestown: The Musical" in text and "\r\n" not in text
    stream = io.StringIO()
    write(titles[:1], "jsonl", stream=stream)
    assert json.loads(stream.getvalue())["type"] == "movie"
