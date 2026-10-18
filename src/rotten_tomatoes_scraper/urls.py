"""Build and normalise Rotten Tomatoes URLs.

Rotten Tomatoes addresses titles by slug: movies live under ``/m/<slug>``, TV
series under ``/tv/<slug>``, seasons under ``/tv/<slug>/s01`` and episodes under
``/tv/<slug>/s01/e01``. Browse lists put their filters in the path, joined with
``~`` (``/browse/movies_at_home/genres:horror~sort:popular``) and show 28 titles,
with 28 more per ``?page=N`` or 30 more per click on "Load more".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote, unquote, urlsplit

BASE_URL = "https://www.rottentomatoes.com"

#: Browse lists (the ``/browse/<list>`` part of the URL).
CATEGORIES = {
    "movies_in_theaters": "Movies in theaters",
    "movies_at_home": "Movies at home (streaming, rent or buy)",
    "movies_coming_soon": "Movies coming soon to theaters",
    "tv_series_browse": "TV shows",
}

#: Sort orders. Not every list offers every order; the scraper checks the list's own menu.
SORTS = (
    "popular",
    "newest",
    "a_z",
    "critic_highest",
    "critic_lowest",
    "audience_highest",
    "audience_lowest",
    "top_box_office",
)

#: Filter groups of the browse pages, as they appear in the URL.
FILTER_GROUPS = ("genres", "ratings", "critics", "audience", "affiliates")

#: Titles on the first page of a browse list, and added by each ``?page=N``.
PAGE_SIZE = 28
#: ``?page=N`` stops growing a browse list after page 5 (140 titles).
MAX_PAGES = 5
#: Titles added by each click on a browse list's "Load more" button.
LOAD_MORE_SIZE = 30
#: "Load more" clicks one request can make.
MAX_LOADS = 5
#: The most titles :meth:`RottenTomatoesScraper.browse` returns for one list (28 + 5 x 30).
MAX_RESULTS = PAGE_SIZE + LOAD_MORE_SIZE * MAX_LOADS

#: Review lists of a movie, season or episode page.
REVIEW_TYPES = {
    "all-critics": "every critic review",
    "top-critics": "reviews by Top Critics only",
    "all-audience": "every audience review",
    "verified-audience": "audience reviews from verified ticket buyers (movies only)",
}
#: Reviews added by each "Load More" click.
REVIEWS_PER_LOAD = 20
#: Reviews one request can load (the first batch plus three "Load More" clicks).
MAX_REVIEWS = 80

_MEDIA_PATH = re.compile(r"^/(m/[^/?#]+|tv/[^/?#]+(?:/s\d+(?:/e\d+)?)?)(?:/|$)", re.I)
_SEASON = re.compile(r"/s(\d+)(?=/|$)")
_EPISODE = re.compile(r"/e(\d+)(?=/|$)")


def _split_values(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def media_path(ref: str, kind: str = "movie") -> str:
    """The canonical path of a title.

    ``ref`` may be a full URL, a path (``/m/oppenheimer_2023``, ``tv/the_bear/s01``)
    or a bare slug. A bare slug is a movie unless ``kind`` is ``"tv"``. Season and
    episode numbers are zero-padded the way Rotten Tomatoes writes them (``s1`` ->
    ``s01``). Anything after the title (``/reviews``, a query string) is dropped.
    """
    ref = ref.strip()
    if not ref:
        raise ValueError("empty title: pass a slug, path or Rotten Tomatoes URL")
    if "://" in ref:
        parts = urlsplit(ref)
        if not parts.netloc.lower().endswith("rottentomatoes.com"):
            raise ValueError(f"not a Rotten Tomatoes URL: {ref!r}")
        path = unquote(parts.path)
    else:
        path = "/" + ref.split("?", 1)[0].split("#", 1)[0].lstrip("/")
        if not re.match(r"^/(m|tv)/", path, re.I):
            path = ("/tv/" if kind == "tv" else "/m/") + path.lstrip("/")
    match = _MEDIA_PATH.match(path)
    if not match:
        raise ValueError(f"not a Rotten Tomatoes movie or TV address: {ref!r}")
    path = "/" + match.group(1)
    path = _SEASON.sub(lambda m: f"/s{int(m.group(1)):02d}", path)
    path = _EPISODE.sub(lambda m: f"/e{int(m.group(1)):02d}", path)
    return path


def media_url(ref: str, kind: str = "movie") -> str:
    """The full URL of a title (see :func:`media_path`)."""
    return BASE_URL + media_path(ref, kind)


def media_kind(path: str) -> str:
    """``movie``, ``tv_series``, ``tv_season`` or ``tv_episode`` for a :func:`media_path`."""
    if path.startswith("/m/"):
        return "movie"
    depth = path.count("/")
    return {2: "tv_series", 3: "tv_season"}.get(depth, "tv_episode")


def season_path(ref: str, season: int) -> str:
    """The path of season ``season`` of a TV series."""
    if season < 1:
        raise ValueError("season numbers start at 1")
    series = media_path(ref, "tv")
    if not series.startswith("/tv/"):
        raise ValueError(f"not a TV series: {ref!r}")
    return "/".join(series.split("/")[:3]) + f"/s{season:02d}"


def reviews_url(ref: str, review_type: str = "all-critics", kind: str = "movie") -> str:
    """The URL of a review list of a movie, TV season or TV episode."""
    if review_type not in REVIEW_TYPES:
        raise ValueError(
            f"unknown review type {review_type!r}; choose from: {', '.join(REVIEW_TYPES)}"
        )
    path = media_path(ref, kind)
    what = media_kind(path)
    if what == "tv_series":
        raise ValueError(
            "Rotten Tomatoes keeps TV reviews per season: pass a season, "
            f"e.g. {path[1:]}/s01 (or --season 1)"
        )
    if what != "movie" and review_type == "verified-audience":
        raise ValueError("verified audience reviews exist for movies only")
    if what == "tv_episode" and review_type != "all-critics":
        raise ValueError("TV episodes only have critic reviews (all-critics)")
    return f"{BASE_URL}{path}/reviews/{review_type}"


def search_url(term: str) -> str:
    term = term.strip()
    if not term:
        raise ValueError("search term is empty")
    return f"{BASE_URL}/search?search={quote(term)}"


@dataclass
class BrowseQuery:
    """A browse list with its filters and sort order.

    Filter values are Rotten Tomatoes' own slugs, e.g. ``genres=["horror"]``,
    ``critics=["certified_fresh"]``, ``audience=["verified_hot"]``,
    ``affiliates=["netflix"]`` (streaming services) or ``ratings=["pg_13"]``.
    Several values in one group match any of them. ``extra`` carries any other
    group straight into the URL.
    """

    category: str = "movies_in_theaters"
    sort: str | None = None
    genres: list[str] = field(default_factory=list)
    ratings: list[str] = field(default_factory=list)
    critics: list[str] = field(default_factory=list)
    audience: list[str] = field(default_factory=list)
    affiliates: list[str] = field(default_factory=list)
    extra: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.category not in CATEGORIES:
            raise ValueError(
                f"unknown list {self.category!r}; choose from: {', '.join(CATEGORIES)}"
            )
        if self.sort is not None:
            self.sort = self.sort.strip().lower()
            if self.sort not in SORTS:
                raise ValueError(f"unknown sort {self.sort!r}; choose from: {', '.join(SORTS)}")
        for name in FILTER_GROUPS:
            setattr(self, name, [v.strip().lower() for v in getattr(self, name) if v.strip()])
        self.extra = {
            k.strip().lower(): [v.strip().lower() for v in vals if v.strip()]
            for k, vals in self.extra.items()
        }

    def filters(self) -> dict[str, list[str]]:
        """The filter groups that have values, in URL order."""
        groups = {name: getattr(self, name) for name in FILTER_GROUPS}
        groups.update(self.extra)
        return {name: list(values) for name, values in groups.items() if values}

    def path(self) -> str:
        tokens = [f"{name}:{','.join(values)}" for name, values in self.filters().items()]
        if self.sort:
            tokens.append(f"sort:{self.sort}")
        return f"/browse/{self.category}/" + "~".join(tokens)


def browse_url(query: BrowseQuery, page: int = 1) -> str:
    """The URL of ``query``; page ``N`` lists the first ``28 * N`` titles."""
    if not 1 <= page <= MAX_PAGES:
        raise ValueError(f"page must be between 1 and {MAX_PAGES}")
    suffix = f"?page={page}" if page > 1 else ""
    return BASE_URL + query.path() + suffix


def parse_browse_url(url: str) -> BrowseQuery:
    """A :class:`BrowseQuery` from a browse URL copied from the browser."""
    parts = urlsplit(url.strip())
    if parts.netloc and not parts.netloc.lower().endswith("rottentomatoes.com"):
        raise ValueError(f"not a Rotten Tomatoes URL: {url!r}")
    segments = [s for s in unquote(parts.path).split("/") if s]
    if len(segments) < 2 or segments[0] != "browse":
        raise ValueError(f"not a Rotten Tomatoes browse URL: {url!r}")
    groups: dict[str, list[str]] = {}
    sort = None
    for token in "~".join(segments[2:]).split("~"):
        if ":" not in token:
            continue
        name, values = token.split(":", 1)
        if name == "sort":
            sort = values or None
        else:
            groups[name] = _split_values(values)
    known = {name: groups.pop(name) for name in FILTER_GROUPS if name in groups}
    return BrowseQuery(category=segments[1], sort=sort, extra=groups, **known)
