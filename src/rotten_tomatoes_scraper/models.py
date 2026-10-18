"""Typed results. Every model has ``to_dict()`` for JSON/CSV output."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar

_SHORT_STATE = {
    "certified_fresh": "certified",
    "fresh": "fresh",
    "rotten": "rotten",
    "verified_hot": "hot",
    "upright": "upright",
    "spilled": "spilled",
}


def score_label(score: int | None, state: str | None) -> str:
    """``"93% certified"``, ``"41% rotten"``, ``"88% upright"`` or ``"-"``."""
    if score is None:
        return "-"
    return f"{score}% {_SHORT_STATE.get(state or '', '')}".strip()


def _fit(values: list[str], width: int) -> str:
    """As many whole values as fit in ``width`` characters, comma-separated."""
    out = ""
    for value in values:
        joined = f"{out}, {value}" if out else value
        if len(joined) > width:
            break
        out = joined
    return out or (values[0][:width] if values else "")


class _Model:
    TABLE_HEADER: ClassVar[tuple[str, ...]] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)  # type: ignore[call-overload]

    def table_row(self) -> tuple[str, ...]:
        raise NotImplementedError


@dataclass
class Score(_Model):
    """One of the four scores of a title.

    ``state`` is ``certified_fresh`` / ``fresh`` / ``rotten`` for the Tomatometer
    (critics) and ``verified_hot`` / ``upright`` / ``spilled`` for the Popcornmeter
    (audience). For a TV series both scores are the average of its seasons.
    """

    kind: str
    score: int | None = None
    state: str | None = None
    average_rating: float | None = None
    review_count: int | None = None
    rating_count: int | None = None
    liked_count: int | None = None
    not_liked_count: int | None = None
    banded_rating_count: str | None = None


@dataclass
class Person(_Model):
    name: str
    role: str | None = None
    url: str | None = None


@dataclass
class WatchOption(_Model):
    """Where to watch a title: a streaming, rental or ticketing service."""

    service: str
    label: str | None = None
    url: str | None = None
    seasons: str | None = None
    sponsored: bool = False


@dataclass
class Season(_Model):
    number: int | None
    title: str
    url: str
    tomatometer: int | None = None
    tomatometer_state: str | None = None
    air_date: str | None = None
    image: str | None = None


@dataclass
class Episode(_Model):
    number: int | None
    title: str
    url: str
    air_date: str | None = None
    description: str | None = None
    image: str | None = None


@dataclass
class MediaDetails(_Model):
    """Everything on a movie, TV series, TV season or TV episode page."""

    TABLE_HEADER: ClassVar[tuple[str, ...]] = (
        "TOMATOMETER",
        "POPCORNMETER",
        "TITLE",
        "YEAR",
        "RATED",
        "RUNTIME",
        "GENRES",
    )

    type: str
    title: str
    url: str
    year: int | None = None
    ems_id: str | None = None
    tomatometer: int | None = None
    tomatometer_state: str | None = None
    critic_reviews: int | None = None
    critic_average_rating: float | None = None
    top_critics_tomatometer: int | None = None
    top_critic_reviews: int | None = None
    popcornmeter: int | None = None
    popcornmeter_state: str | None = None
    audience_ratings: str | None = None
    audience_average_rating: float | None = None
    verified_popcornmeter: int | None = None
    verified_audience_ratings: str | None = None
    critics_consensus: str | None = None
    audience_says: str | None = None
    synopsis: str | None = None
    content_rating: str | None = None
    content_rating_reasons: list[str] = field(default_factory=list)
    genres: list[str] = field(default_factory=list)
    original_language: str | None = None
    runtime: str | None = None
    runtime_minutes: int | None = None
    release_date: str | None = None
    release_type: str | None = None
    streaming_release_date: str | None = None
    box_office: str | None = None
    box_office_usd: int | None = None
    directors: list[str] = field(default_factory=list)
    cast: list[Person] = field(default_factory=list)
    credits: dict[str, list[str]] = field(default_factory=dict)
    where_to_watch: list[WatchOption] = field(default_factory=list)
    poster: str | None = None
    status: str | None = None
    status_date: str | None = None
    series_title: str | None = None
    series_url: str | None = None
    season_number: int | None = None
    seasons: list[Season] = field(default_factory=list)
    episodes: list[Episode] = field(default_factory=list)
    info: dict[str, str] = field(default_factory=dict)
    scores: dict[str, Score] = field(default_factory=dict)

    def table_row(self) -> tuple[str, ...]:
        return (
            score_label(self.tomatometer, self.tomatometer_state),
            score_label(self.popcornmeter, self.popcornmeter_state),
            self.title[:48],
            str(self.year or "-"),
            self.content_rating or "-",
            self.runtime or "-",
            _fit(self.genres, 36) or "-",
        )


@dataclass
class BrowseItem(_Model):
    """One title of a browse list (in theaters, at home, coming soon, TV)."""

    TABLE_HEADER: ClassVar[tuple[str, ...]] = ("#", "TOMATOMETER", "POPCORNMETER", "TITLE", "DATE")

    position: int
    ems_id: str
    type: str
    title: str
    url: str
    tomatometer: int | None = None
    tomatometer_state: str | None = None
    popcornmeter: int | None = None
    popcornmeter_state: str | None = None
    date_label: str | None = None
    date: str | None = None
    date_text: str | None = None
    poster: str | None = None
    trailer_id: str | None = None

    def table_row(self) -> tuple[str, ...]:
        return (
            str(self.position),
            score_label(self.tomatometer, self.tomatometer_state),
            score_label(self.popcornmeter, self.popcornmeter_state),
            self.title[:52],
            self.date_text or "-",
        )


@dataclass
class Option(_Model):
    value: str
    label: str


@dataclass
class FilterOptions(_Model):
    """The sort orders and filter values a browse list offers."""

    category: str
    groups: dict[str, list[Option]] = field(default_factory=dict)

    def values(self, group: str) -> list[str]:
        return [option.value for option in self.groups.get(group, [])]


@dataclass
class BrowsePage(_Model):
    url: str
    title: str | None
    items: list[BrowseItem]
    has_next_page: bool = False
    options: FilterOptions | None = None


@dataclass
class SearchResult(_Model):
    TABLE_HEADER: ClassVar[tuple[str, ...]] = ("TYPE", "TOMATOMETER", "TITLE", "YEAR", "URL")

    type: str
    title: str
    url: str
    year: int | None = None
    start_year: int | None = None
    end_year: int | None = None
    tomatometer: int | None = None
    tomatometer_state: str | None = None
    cast: list[str] = field(default_factory=list)
    image: str | None = None

    def table_row(self) -> tuple[str, ...]:
        if self.start_year:
            years = f"{self.start_year}-{self.end_year or ''}"
        else:
            years = str(self.year or "-")
        return (
            self.type,
            score_label(self.tomatometer, self.tomatometer_state),
            self.title[:48],
            years,
            self.url,
        )


@dataclass
class CriticReview(_Model):
    """A critic review: the pull quote, the critic's verdict and a link to the full review."""

    TABLE_HEADER: ClassVar[tuple[str, ...]] = ("VERDICT", "SCORE", "CRITIC", "PUBLICATION", "DATE")

    position: int
    critic: str
    publication: str | None = None
    sentiment: str | None = None
    original_score: str | None = None
    quote: str | None = None
    date: str | None = None
    date_text: str | None = None
    top_critic: bool = False
    tomatometer_approved: bool = False
    top_publication: bool = False
    critic_url: str | None = None
    publication_url: str | None = None
    review_url: str | None = None

    def table_row(self) -> tuple[str, ...]:
        critic = self.critic + (" *" if self.top_critic else "")
        return (
            self.sentiment or "-",
            self.original_score or "-",
            critic[:30],
            (self.publication or "-")[:30],
            self.date or self.date_text or "-",
        )


@dataclass
class AudienceReview(_Model):
    """An audience review: star rating (0.5-5) and text."""

    TABLE_HEADER: ClassVar[tuple[str, ...]] = ("STARS", "VERIFIED", "USER", "DATE", "REVIEW")

    position: int
    user: str
    rating: float | None = None
    review: str | None = None
    verified: bool = False
    date: str | None = None
    date_text: str | None = None
    rating_id: str | None = None

    def table_row(self) -> tuple[str, ...]:
        stars = "-" if self.rating is None else f"{self.rating:g}"
        return (
            stars,
            "yes" if self.verified else "no",
            self.user[:24],
            self.date or self.date_text or "-",
            (self.review or "")[:60].replace("\n", " "),
        )


@dataclass
class ReviewsPage(_Model):
    url: str
    review_type: str
    reviews: list[Any]
    has_more: bool = False
