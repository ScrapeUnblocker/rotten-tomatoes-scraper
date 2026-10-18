"""``rotten-tomatoes-scraper`` command line interface."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from typing import Any

from . import __version__
from .export import FORMATS, write
from .models import FilterOptions
from .urls import (
    CATEGORIES,
    MAX_RESULTS,
    MAX_REVIEWS,
    REVIEW_TYPES,
    SORTS,
    BrowseQuery,
    parse_browse_url,
    season_path,
)

EXAMPLES = """\
examples:
  rotten-tomatoes-scraper movie oppenheimer_2023
  rotten-tomatoes-scraper movie https://www.rottentomatoes.com/m/dune_part_two -f table
  rotten-tomatoes-scraper tv the_bear --season 1
  rotten-tomatoes-scraper reviews oppenheimer_2023 --type top-critics --max 60 -f csv -o top.csv
  rotten-tomatoes-scraper reviews tv/the_bear/s02 --type all-audience -f table
  rotten-tomatoes-scraper browse movies_in_theaters --sort popular -f table
  rotten-tomatoes-scraper browse movies_at_home --service netflix --critics certified_fresh \\
      --sort critic_highest --max 140 -f csv -o netflix.csv
  rotten-tomatoes-scraper browse --url "https://www.rottentomatoes.com/browse/tv_series_browse/sort:popular"
  rotten-tomatoes-scraper search "the batman" --type movie -f table
  rotten-tomatoes-scraper filters movies_at_home -f table
"""


SEARCH_TYPES = ("movie", "tv", "celebrity")


def csv_list(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def group_values(text: str) -> tuple[str, list[str]]:
    """``GROUP:VALUE[,VALUE...]`` for any browse filter group."""
    if ":" not in text:
        raise argparse.ArgumentTypeError(f"expected GROUP:VALUE[,VALUE], got {text!r}")
    group, values = text.split(":", 1)
    if not group.strip() or not csv_list(values):
        raise argparse.ArgumentTypeError(f"expected GROUP:VALUE[,VALUE], got {text!r}")
    return group.strip(), csv_list(values)


def bounded(low: int, high: int):
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return value

    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rotten-tomatoes-scraper",
        description=(
            "Scrape Rotten Tomatoes scores, reviews, browse lists and search into JSON/CSV "
            "via the ScrapeUnblocker API."
        ),
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--proxy-country",
        default="us",
        help='route requests through this country (default: us; "" lets the API choose)',
    )
    parser.add_argument("--retries", type=int, default=3, help="retries per request (default 3)")
    parser.add_argument("-v", "--verbose", action="store_true", help="log retries to stderr")
    sub = parser.add_subparsers(dest="command", required=True)

    movie = sub.add_parser("movie", help="scores and details of one or more movies")
    movie.add_argument("titles", nargs="+", metavar="SLUG_OR_URL", help="e.g. oppenheimer_2023")
    _output_args(movie)

    tv = sub.add_parser("tv", help="a TV series (with seasons) or a season (with episodes)")
    tv.add_argument("titles", nargs="+", metavar="SLUG_OR_URL", help="e.g. the_bear, the_bear/s01")
    tv.add_argument("--season", type=bounded(1, 999), help="read this season of the series")
    _output_args(tv)

    reviews = sub.add_parser("reviews", help="critic or audience reviews of a movie or season")
    reviews.add_argument(
        "title", metavar="SLUG_OR_URL", help="a movie slug, tv/<slug>/s01 or a URL"
    )
    reviews.add_argument("--type", default="all-critics", choices=list(REVIEW_TYPES))
    reviews.add_argument(
        "--max",
        type=bounded(1, MAX_REVIEWS),
        default=20,
        dest="max_reviews",
        help=f"newest reviews to read, 1-{MAX_REVIEWS} (default 20)",
    )
    reviews.add_argument("--tv", action="store_true", help="a bare slug is a TV series")
    reviews.add_argument("--season", type=bounded(1, 999), help="with --tv: the season")
    _output_args(reviews)

    browse = sub.add_parser("browse", help="a browse list with filters and sorting")
    browse.add_argument(
        "category",
        nargs="?",
        default="movies_in_theaters",
        choices=list(CATEGORIES),
        help="which list (default: movies_in_theaters)",
    )
    browse.add_argument("--url", help="a browse URL copied from your browser (filters kept)")
    browse.add_argument("--sort", choices=list(SORTS))
    browse.add_argument("--genre", type=csv_list, default=[], help="e.g. horror,comedy")
    browse.add_argument("--rating", type=csv_list, default=[], help="e.g. pg_13,r")
    browse.add_argument(
        "--critics", type=csv_list, default=[], help="certified_fresh, fresh, rotten"
    )
    browse.add_argument(
        "--audience", type=csv_list, default=[], help="verified_hot, upright, spilled"
    )
    browse.add_argument(
        "--service", type=csv_list, default=[], help="streaming service, e.g. netflix,max"
    )
    browse.add_argument(
        "--filter",
        type=group_values,
        action="append",
        default=[],
        metavar="GROUP:VALUES",
        help="any other filter group (repeatable)",
    )
    browse.add_argument(
        "--max",
        type=bounded(1, MAX_RESULTS),
        default=28,
        dest="max_results",
        help=f"titles to return, 1-{MAX_RESULTS} (default 28)",
    )
    browse.add_argument(
        "--no-check", action="store_true", help="don't check filter values against the list"
    )
    _output_args(browse)

    search = sub.add_parser("search", help="search movies, TV series and people")
    search.add_argument("term")
    search.add_argument("--type", type=csv_list, default=[], help="keep only: movie, tv, celebrity")
    _output_args(search)

    filters = sub.add_parser("filters", help="sort orders and filter values of a browse list")
    filters.add_argument(
        "category", nargs="?", default="movies_in_theaters", choices=list(CATEGORIES)
    )
    _output_args(filters)
    return parser


def _output_args(parser: argparse.ArgumentParser, default: str = "json") -> None:
    parser.add_argument("-f", "--format", default=default, choices=FORMATS)
    parser.add_argument("-o", "--output", help="write to this file instead of stdout")


def query_from_args(args: argparse.Namespace) -> BrowseQuery:
    if args.url:
        query = parse_browse_url(args.url)
        if args.sort:
            query.sort = args.sort
        return query
    return BrowseQuery(
        category=args.category,
        sort=args.sort,
        genres=args.genre,
        ratings=args.rating,
        critics=args.critics,
        audience=args.audience,
        affiliates=args.service,
        extra=dict(args.filter),
    )


def _filters_text(options: FilterOptions) -> str:
    lines = []
    for group, values in options.groups.items():
        lines.append(f"[{group}]")
        for option in values:
            lines.append(f"  {option.value:<22} {option.label}")
    return "\n".join(lines) + "\n"


def make_scraper(args: argparse.Namespace):
    from .scraper import RottenTomatoesScraper

    return RottenTomatoesScraper(proxy_country=args.proxy_country, max_retries=args.retries)


def _emit(items: Any, args: argparse.Namespace) -> None:
    write(items, args.format, args.output)


def run(args: argparse.Namespace) -> int:
    scraper = make_scraper(args)
    if args.command == "movie":
        results = [scraper.movie(title) for title in args.titles]
        _emit(results[0] if len(results) == 1 and args.format == "json" else results, args)
    elif args.command == "tv":
        if args.season and len(args.titles) > 1:
            raise ValueError("--season works with one series at a time")
        results = [scraper.tv(title, season=args.season) for title in args.titles]
        _emit(results[0] if len(results) == 1 and args.format == "json" else results, args)
    elif args.command == "reviews":
        title = args.title
        if args.season:
            title = season_path(title, args.season)
        page = scraper.reviews(
            title, args.type, max_reviews=args.max_reviews, kind="tv" if args.tv else "movie"
        )
        _emit(page.reviews, args)
        more = " (more available)" if page.has_more else ""
        print(f"{len(page.reviews)} reviews{more}, {scraper.requests} requests", file=sys.stderr)
    elif args.command == "browse":
        items = scraper.browse(
            query_from_args(args), max_results=args.max_results, check=not args.no_check
        )
        _emit(items, args)
        print(f"{len(items)} titles, {scraper.requests} requests", file=sys.stderr)
    elif args.command == "search":
        unknown = [t for t in args.type if t not in SEARCH_TYPES]
        if unknown:
            raise ValueError(
                f"unknown --type {unknown[0]!r}; choose from: {', '.join(SEARCH_TYPES)}"
            )
        results = scraper.search(args.term, types=args.type or None)
        _emit(results, args)
        print(f"{len(results)} results, {scraper.requests} requests", file=sys.stderr)
    elif args.command == "filters":
        options = scraper.filter_options(args.category)
        if args.format == "table":
            text = _filters_text(options)
            if args.output:
                with open(args.output, "w", encoding="utf-8") as handle:
                    handle.write(text)
            else:
                sys.stdout.write(text)
        else:
            _emit(options, args)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    if args.verbose:
        logging.basicConfig(format="%(levelname)s %(message)s")
        logging.getLogger("rotten_tomatoes_scraper").setLevel(logging.INFO)
    try:
        return run(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - report any failure as one clean line
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
