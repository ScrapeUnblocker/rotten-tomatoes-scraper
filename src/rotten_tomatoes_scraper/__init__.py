"""Scrape Rotten Tomatoes through the ScrapeUnblocker API.

>>> from rotten_tomatoes_scraper import RottenTomatoesScraper, BrowseQuery
>>> rt = RottenTomatoesScraper()  # reads SCRAPEUNBLOCKER_KEY
>>> movie = rt.movie("oppenheimer_2023")
>>> movie.tomatometer, movie.popcornmeter
>>> top = rt.reviews("oppenheimer_2023", "top-critics", max_reviews=40)
>>> netflix = rt.browse(BrowseQuery("movies_at_home", affiliates=["netflix"], sort="popular"))

See https://scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos
"""

from __future__ import annotations

__version__ = "0.1.0"

from .errors import InvalidFilterError, NotFoundError, ParseError, RottenTomatoesError
from .models import (
    AudienceReview,
    BrowseItem,
    BrowsePage,
    CriticReview,
    Episode,
    FilterOptions,
    MediaDetails,
    Option,
    Person,
    ReviewsPage,
    Score,
    SearchResult,
    Season,
    WatchOption,
)
from .scraper import RottenTomatoesScraper
from .urls import (
    CATEGORIES,
    MAX_RESULTS,
    MAX_REVIEWS,
    REVIEW_TYPES,
    SORTS,
    BrowseQuery,
    browse_url,
    media_url,
    reviews_url,
)

__all__ = [
    "AudienceReview",
    "BrowseItem",
    "BrowsePage",
    "BrowseQuery",
    "CATEGORIES",
    "CriticReview",
    "Episode",
    "FilterOptions",
    "InvalidFilterError",
    "MAX_RESULTS",
    "MAX_REVIEWS",
    "MediaDetails",
    "NotFoundError",
    "Option",
    "ParseError",
    "Person",
    "REVIEW_TYPES",
    "ReviewsPage",
    "RottenTomatoesError",
    "RottenTomatoesScraper",
    "SORTS",
    "Score",
    "SearchResult",
    "Season",
    "WatchOption",
    "__version__",
    "browse_url",
    "media_url",
    "reviews_url",
]
