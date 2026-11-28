"""Turn Rotten Tomatoes pages into the models in :mod:`models`.

Title pages carry most of their data as JSON in ``<script data-json="...">``
blocks (scores, title, where to watch) plus JSON-LD. The rest (Movie Info,
consensus, cast, seasons, episodes) and every list (browse tiles, search rows,
review cards) is plain markup built from Rotten Tomatoes' own web components,
such as ``<review-card-critic>`` or ``<tile-season>``. Those tags and their
``slot`` / ``data-qa`` attributes are stable hooks, so no CSS class is relied on.
"""

from __future__ import annotations

import html as htmllib
import json
import re
from typing import Any

from .errors import ParseError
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
from .urls import BASE_URL, media_kind

_SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
_ATTR = re.compile(r"""([^\s=/>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'))?""")
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}
_DATE = re.compile(r"\b([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2}),\s*(\d{4})\b")
_MONTH_YEAR = re.compile(r"^([A-Z][a-z]{2})[a-z]*\.?\s+(\d{4})$")
_MEDIA_TYPES = {
    "Movie": "movie",
    "TvSeries": "tv_series",
    "TvSeason": "tv_season",
    "TvEpisode": "tv_episode",
}
_LOAD_MORE = re.compile(
    r"<rt-button\b([^>]*data-pagemediareviewsmanager=\"loadMoreBtn:click\"[^>]*)>", re.I
)


# -- small helpers ----------------------------------------------------------


def attrs(fragment: str) -> dict[str, str]:
    """The attributes of an opening tag (``fragment`` may include the tag name)."""
    out: dict[str, str] = {}
    for match in _ATTR.finditer(fragment):
        name = match.group(1).lower()
        if name.startswith("<"):
            continue
        value = match.group(2) if match.group(2) is not None else match.group(3)
        out.setdefault(name, htmllib.unescape(value) if value is not None else "")
    return out


def text(fragment: str | None) -> str:
    """Visible text of an HTML fragment, whitespace collapsed."""
    if not fragment:
        return ""
    value = htmllib.unescape(_WS.sub(" ", _TAG.sub(" ", fragment))).strip()
    value = re.sub(r"\s+([,.;:!?)])", r"\1", value)
    return re.sub(r"([(])\s+", r"\1", value).replace("\xa0", " ").strip()


def elements(fragment: str, tag: str) -> list[tuple[dict[str, str], str]]:
    """Every ``<tag ...>body</tag>`` in ``fragment`` as ``(attributes, body)``."""
    pattern = re.compile(rf"<{tag}\b([^>]*)>(.*?)</{tag}>", re.S | re.I)
    return [(attrs(m.group(1)), m.group(2)) for m in pattern.finditer(fragment)]


def by_attr(fragment: str, name: str, value: str) -> tuple[dict[str, str], str] | None:
    """The first element whose attribute ``name`` equals ``value``."""
    pattern = re.compile(
        rf"<([a-z][\w-]*)\b([^>]*\b{re.escape(name)}=\"{re.escape(value)}\"[^>]*)>(.*?)</\1>",
        re.S | re.I,
    )
    match = pattern.search(fragment)
    return (attrs(match.group(2)), match.group(3)) if match else None


def by_attr_all(fragment: str, name: str, value: str) -> list[tuple[dict[str, str], str]]:
    pattern = re.compile(
        rf"<([a-z][\w-]*)\b([^>]*\b{re.escape(name)}=\"{re.escape(value)}\"[^>]*)>(.*?)</\1>",
        re.S | re.I,
    )
    return [(attrs(m.group(2)), m.group(3)) for m in pattern.finditer(fragment)]


def slot_text(fragment: str, slot: str) -> str:
    found = by_attr(fragment, "slot", slot)
    return text(found[1]) if found else ""


def qa_text(fragment: str, qa: str) -> str:
    found = by_attr(fragment, "data-qa", qa)
    return text(found[1]) if found else ""


def open_tag(fragment: str, tag: str) -> dict[str, str] | None:
    match = re.search(rf"<{tag}\b([^>]*)>", fragment, re.I)
    return attrs(match.group(1)) if match else None


def absolute(url: str | None) -> str | None:
    if not url or url == "#":
        return None
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE_URL + url
    return url


def to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    digits = re.sub(r"[^\d-]", "", str(value))
    return int(digits) if re.fullmatch(r"-?\d+", digits) else None


def to_float(value: Any) -> float | None:
    try:
        return float(str(value).strip()) if value not in (None, "") else None
    except ValueError:
        return None


def parse_date(value: str | None) -> str | None:
    """``"Jul 21, 2023"`` -> ``"2023-07-21"``; ``"Jun 2026"`` -> ``"2026-06"``."""
    if not value:
        return None
    match = _DATE.search(value)
    if match and match.group(1).lower() in _MONTHS:
        month = _MONTHS[match.group(1).lower()]
        return f"{int(match.group(3)):04d}-{month:02d}-{int(match.group(2)):02d}"
    match = _MONTH_YEAR.match(value.strip())
    if match and match.group(1).lower() in _MONTHS:
        return f"{match.group(2)}-{_MONTHS[match.group(1).lower()]:02d}"
    return None


def runtime_minutes(value: str | None) -> int | None:
    """``"3h 0m"`` -> 180, ``"45m"`` -> 45."""
    if not value:
        return None
    match = re.fullmatch(r"\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?\s*", value)
    if not match or not any(match.groups()):
        return None
    return int(match.group(1) or 0) * 60 + int(match.group(2) or 0)


def money(value: str | None) -> int | None:
    """``"$330.0M"`` -> 330000000, ``"$950.3K"`` -> 950300."""
    if not value:
        return None
    match = re.search(r"\$\s*([\d,]+(?:\.\d+)?)\s*([KMB])?", value, re.I)
    if not match:
        return None
    factor = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[(match.group(2) or "").upper()]
    return int(round(float(match.group(1).replace(",", "")) * factor))


def critics_state(score: int | None, sentiment: str | None, certified: Any) -> str | None:
    """Tomatometer state: ``certified_fresh``, ``fresh`` or ``rotten``."""
    if score is None:
        return None
    if str(certified).lower() == "true" and (sentiment or "").upper() != "NEGATIVE":
        return "certified_fresh"
    return "rotten" if (sentiment or "").upper() == "NEGATIVE" else "fresh"


def audience_state(score: int | None, sentiment: str | None, certified: Any) -> str | None:
    """Popcornmeter state: ``verified_hot``, ``upright`` or ``spilled``."""
    if score is None:
        return None
    if str(certified).lower() == "true" and (sentiment or "").upper() != "NEGATIVE":
        return "verified_hot"
    return "spilled" if (sentiment or "").upper() == "NEGATIVE" else "upright"


def percent(value: str | None) -> int | None:
    match = re.search(r"(\d{1,3})\s*%", value or "")
    return int(match.group(1)) if match else None


# -- JSON blocks -------------------------------------------------------------


def json_blocks(html: str) -> dict[str, Any]:
    """The page's JSON scripts by ``data-json`` name or ``id`` (first one wins).

    The title's JSON-LD (Movie, TVSeries, TVSeason, TVEpisode) is under ``"ld"``.
    """
    blocks: dict[str, Any] = {}
    for match in _SCRIPT.finditer(html):
        tag = attrs(match.group(1))
        if "json" not in tag.get("type", "").lower():
            continue
        try:
            data = json.loads(match.group(2).strip())
        except ValueError:
            continue
        if "ld+json" in tag.get("type", "").lower():
            kind = data.get("@type") if isinstance(data, dict) else None
            if kind in ("Movie", "TVSeries", "TVSeason", "TVEpisode"):
                blocks.setdefault("ld", data)
            continue
        key = tag.get("data-json") or tag.get("id")
        if key:
            blocks.setdefault(key, data)
    return blocks


def has_media_data(html: str) -> bool:
    return 'data-json="mediaScorecard"' in html or 'data-json="vanity"' in html


def has_browse_data(html: str) -> bool:
    return 'data-qa="discovery-media-list"' in html or 'id="pageInfo"' in html


def has_search_data(html: str) -> bool:
    return "<search-page-result" in html or "js-search-no-results" in html


def has_reviews(html: str) -> bool:
    return (
        "<review-card-critic" in html
        or "<review-card-audience" in html
        or 'data-qa="no-reviews-text"' in html
    )


# -- title pages -----------------------------------------------------------


def section(html: str, name: str) -> str:
    """The ``<section data-qa="section:<name>">`` of a title page ("" if missing)."""
    marker = html.find(f'data-qa="section:{name}"')
    if marker < 0:
        return ""
    start = html.rfind("<section", 0, marker)
    end = html.find("</section>", marker)
    return html[start : end + len("</section>")] if start >= 0 and end >= 0 else ""


def _score(data: Any, kind: str) -> Score | None:
    if not isinstance(data, dict) or not data:
        return None
    # Pages used to carry both "score": "93" and "scorePercent": "93%"; now only the latter.
    score = to_int(data.get("scorePercent", data.get("score")))
    sentiment = data.get("sentiment")
    certified = data.get("certified")
    state_of = critics_state if kind in ("tomatometer", "top_critics") else audience_state
    return Score(
        kind=kind,
        score=score,
        state=state_of(score, sentiment, certified),
        average_rating=to_float(data.get("averageRating")),
        review_count=to_int(data.get("reviewCount")),
        rating_count=to_int(data.get("ratingCount")),
        liked_count=to_int(data.get("likedCount")),
        not_liked_count=to_int(data.get("notLikedCount")),
        banded_rating_count=data.get("bandedRatingCount") or None,
    )


def parse_scores(card: dict[str, Any]) -> dict[str, Score]:
    overlay = card.get("overlay") or {}
    sources = {
        "tomatometer": overlay.get("criticsAll") or card.get("criticsScore"),
        "top_critics": overlay.get("criticsTop"),
        "popcornmeter": overlay.get("audienceAll") or card.get("audienceScore"),
        "verified_popcornmeter": overlay.get("audienceVerified"),
    }
    scores = {}
    for kind, data in sources.items():
        score = _score(data, kind)
        if score is not None and (score.score is not None or score.review_count):
            scores[kind] = score
    return scores


def media_info(html: str) -> tuple[str | None, list[tuple[str, list[tuple[str, str | None]]]]]:
    """The synopsis and the label/value rows of the "Movie Info" / "Series Info" box."""
    box = section(html, "media-info")
    synopsis = qa_text(box, "synopsis-value") or None
    rows = []
    for _, item in by_attr_all(box, "data-qa", "item"):
        label = qa_text(item, "item-label")
        values = []
        for tag in re.finditer(
            r"<(rt-link|rt-text|a)\b([^>]*\bdata-qa=\"item-value\"[^>]*)>(.*?)</\1>", item, re.S
        ):
            value = text(tag.group(3))
            if value:
                values.append((value, absolute(attrs(tag.group(2)).get("href"))))
        if label:
            rows.append((label, values))
    return synopsis, rows


def consensus(html: str, which: str) -> str | None:
    marker = html.find(f'id="{which}"')
    if marker < 0:
        return None
    end = html.find("</div>", marker)
    paragraph = re.search(r"<p\b[^>]*>(.*?)</p>", html[marker:end], re.S)
    return text(paragraph.group(1)) or None if paragraph else None


def cast_and_crew(html: str) -> list[Person]:
    box = section(html, "cast-and-crew")
    people = []
    for tag in re.finditer(r"<a\b([^>]*data-qa=\"person-item\"[^>]*)>(.*?)</a>", box, re.S):
        name = qa_text(tag.group(2), "person-name")
        if name:
            role = qa_text(tag.group(2), "person-role") or None
            people.append(
                Person(name=name, role=role, url=absolute(attrs(tag.group(1)).get("href")))
            )
    return people


def seasons(html: str) -> list[Season]:
    out = []
    for tag, body in elements(section(html, "seasons"), "tile-season"):
        url = absolute(tag.get("href")) or ""
        number = re.search(r"/s(\d+)$", url)
        icon = open_tag(body, "score-icon-critics") or {}
        score = percent(slot_text(body, "critics-score"))
        image = open_tag(body, "rt-img") or {}
        air = slot_text(body, "air-date") or None
        out.append(
            Season(
                number=int(number.group(1)) if number else None,
                title=slot_text(body, "title"),
                url=url,
                tomatometer=score,
                tomatometer_state=critics_state(
                    score, icon.get("sentiment"), icon.get("certified")
                ),
                air_date=parse_date(air) or air,
                image=image.get("src") or None,
            )
        )
    return out


def episodes(html: str) -> list[Episode]:
    out = []
    for tag, body in elements(section(html, "episodes"), "tile-episode"):
        url = absolute(tag.get("href")) or ""
        number = re.search(r"/e(\d+)$", url)
        aired = qa_text(body, "episode-air-date")
        image = open_tag(body, "rt-img") or {}
        out.append(
            Episode(
                number=int(number.group(1)) if number else None,
                title=qa_text(body, "episode-title"),
                url=url,
                air_date=parse_date(aired) or (aired or None),
                description=qa_text(body, "episode-description") or None,
                image=image.get("src") or None,
            )
        )
    return out


def _clean(value: Any) -> str | None:
    return htmllib.unescape(str(value)).strip() or None if value not in (None, "") else None


def parse_media(html: str, url: str) -> MediaDetails:
    """A movie, TV series, TV season or TV episode page."""
    blocks = json_blocks(html)
    vanity = blocks.get("vanity") or {}
    card = blocks.get("mediaScorecard") or {}
    if not vanity and not card:
        raise ParseError(f"no title data on {url}")
    ld = blocks.get("ld") or {}
    hero = (blocks.get("mediaHero") or {}).get("content") or {}
    watch = blocks.get("whereToWatch") or {}
    curation = blocks.get("curation-json") or {}

    path = vanity.get("href") or ""
    kind = _MEDIA_TYPES.get(vanity.get("mediaType", ""), "")
    if not kind and path:
        kind = media_kind(path)
    canonical = absolute(path) or url
    title = _clean(vanity.get("title")) or _clean(hero.get("title")) or ""
    parents = vanity.get("parents") or []
    series = parents[0] if parents and isinstance(parents[0], dict) else {}
    if series and title:
        title = f"{_clean(series.get('title'))}: {title}"

    synopsis, rows = media_info(html)
    values = {label: [v for v, _ in vals] for label, vals in rows}
    info = {label: ", ".join(vals) for label, vals in values.items()}

    details = MediaDetails(type=kind or "movie", title=title, url=canonical)
    details.ems_id = vanity.get("emsId") or curation.get("emsId")
    details.synopsis = synopsis or _clean(card.get("description"))
    details.critics_consensus = consensus(html, "critics-consensus")
    details.audience_says = consensus(html, "audience-consensus")

    scores = parse_scores(card)
    details.scores = scores
    if "tomatometer" in scores:
        s = scores["tomatometer"]
        details.tomatometer, details.tomatometer_state = s.score, s.state
        details.critic_reviews = s.review_count
        details.critic_average_rating = s.average_rating
    if "top_critics" in scores:
        details.top_critics_tomatometer = scores["top_critics"].score
        details.top_critic_reviews = scores["top_critics"].review_count
    if "popcornmeter" in scores:
        s = scores["popcornmeter"]
        details.popcornmeter, details.popcornmeter_state = s.score, s.state
        details.audience_ratings = s.banded_rating_count
        details.audience_average_rating = s.average_rating
    if "verified_popcornmeter" in scores:
        s = scores["verified_popcornmeter"]
        details.verified_popcornmeter = s.score
        details.verified_audience_ratings = s.banded_rating_count

    rating = info.get("Rating") or ld.get("contentRating")
    if rating:
        match = re.match(r"^\s*([^()]+?)\s*(?:\((.*)\))?\s*$", rating)
        if match:
            details.content_rating = match.group(1)
            if match.group(2):
                details.content_rating_reasons = [
                    r.strip() for r in match.group(2).split("|") if r.strip()
                ]
    details.genres = values.get("Genre") or list(
        ld.get("genre") or hero.get("metadataGenres") or []
    )
    details.original_language = info.get("Original Language")
    details.runtime = info.get("Runtime") or vanity_runtime(hero)
    details.runtime_minutes = runtime_minutes(details.runtime)

    released = info.get("Release Date (Theaters)") or info.get("Release Date")
    if released:
        details.release_date = parse_date(released) or released
        rest = released.split(",")[-1].strip() if released.count(",") >= 2 else ""
        details.release_type = rest or None
    streaming = info.get("Release Date (Streaming)")
    details.streaming_release_date = parse_date(streaming) or streaming
    box_office = next((v for k, v in info.items() if k.startswith("Box Office")), None)
    details.box_office = box_office
    details.box_office_usd = money(box_office)

    details.directors = values.get("Director") or [
        p.get("name") for p in ld.get("director") or [] if isinstance(p, dict) and p.get("name")
    ]
    handled = {
        "Rating",
        "Genre",
        "Original Language",
        "Runtime",
        "Release Date (Theaters)",
        "Release Date (Streaming)",
        "Release Date",
        "Director",
    }
    details.credits = {
        label: vals
        for label, vals in values.items()
        if label not in handled and not label.startswith("Box Office")
    }
    details.info = info
    details.cast = cast_and_crew(html)
    if not details.cast:
        details.cast = [
            Person(name=p["name"], role=None, url=p.get("sameAs"))
            for p in ld.get("actor") or []
            if isinstance(p, dict) and p.get("name")
        ]

    details.where_to_watch = [
        WatchOption(
            service=a.get("slug") or a.get("iconImage") or "",
            label=_clean(a.get("text")),
            url=a.get("url") or None,
            seasons=a.get("availableSeasons") or None,
            sponsored=bool(a.get("isSponsoredLink")),
        )
        for a in watch.get("affiliates") or []
        if isinstance(a, dict)
    ]
    poster = ld.get("image") or card.get("primaryImageUrl")
    details.poster = poster if poster and poster != "none" else None
    window = vanity.get("lifecycleWindow") or {}
    details.status = (window.get("lifecycle") or "").lower() or None
    details.status_date = window.get("date") or None

    details.year = _year(
        details.release_date,
        watch.get("releaseYear"),
        ld.get("dateCreated"),
        hero.get("metadataProps"),
    )
    if series:
        details.series_title = _clean(series.get("title"))
        details.series_url = absolute(series.get("href"))
        number = re.search(r"s(\d+)$", vanity.get("value") or path)
        details.season_number = int(number.group(1)) if number else None
    details.seasons = seasons(html)
    details.episodes = episodes(html)
    return details


def vanity_runtime(hero: dict[str, Any]) -> str | None:
    for prop in hero.get("metadataProps") or []:
        if runtime_minutes(str(prop)) is not None:
            return str(prop)
    return None


def _year(*candidates: Any) -> int | None:
    for candidate in candidates:
        values = candidate if isinstance(candidate, list) else [candidate]
        for value in values:
            match = re.search(r"\b(19\d{2}|20\d{2})\b", str(value or ""))
            if match:
                return int(match.group(1))
    return None


# -- browse lists ------------------------------------------------------------


def filter_options(html: str, category: str = "") -> FilterOptions:
    """The sort orders and filter values a browse page offers in its menus."""
    options = FilterOptions(category=category)
    for tag, body in elements(html, "bottom-sheet-menu"):
        group = tag.get("data-filter")
        if not group:
            continue
        found = []
        for _, row in elements(body, "select-label"):
            value = re.search(r"<select-(?:radio|checkbox)\b[^>]*\bvalue=\"([^\"]+)\"", row)
            if value:
                label = slot_text(row, "label") or value.group(1)
                found.append(Option(value=htmllib.unescape(value.group(1)), label=label))
        if found:
            options.groups[group] = found
    return options


def _date_parts(value: str) -> tuple[str | None, str | None]:
    """``"Opened Oct 3, 2026"`` -> (``"Opened"``, ``"2026-10-03"``)."""
    if not value:
        return None, None
    match = _DATE.search(value)
    if match:
        label = value[: match.start()].strip(" :") or None
        return label, parse_date(match.group(0))
    label = value.split(":", 1)[0].strip() if ":" in value else None
    return label, None


def parse_browse(html: str, url: str, category: str = "", *, rendered: bool = False) -> BrowsePage:
    """A browse list. ``rendered`` pages (after "Load more" clicks in a browser)
    tell whether more titles exist by showing the button; plain pages by
    their ``pageInfo`` JSON."""
    if not has_browse_data(html):
        raise ParseError(f"no browse list on {url}")
    items = []
    pattern = re.compile(
        r"<div\b([^>]*\bdata-ems-id=\"[^\"]+\"[^>]*)>\s*<media-info-tile\b[^>]*>(.*?)</media-info-tile>",
        re.S,
    )
    for match in pattern.finditer(html):
        tile, body = attrs(match.group(1)), match.group(2)
        poster = open_tag(body, "poster-tile") or {}
        link = absolute(poster.get("media-url")) or ""
        image = open_tag(body, "rt-img") or {}
        trailer = open_tag(body, "play-button") or {}
        critics_icon = open_tag(body, "score-icon-critics") or {}
        audience_icon = open_tag(body, "score-icon-audience") or {}
        critics = percent(slot_text(body, "criticsScore"))
        audience = percent(slot_text(body, "audienceScore"))
        date_text = qa_text(body, "discovery-media-list-item-start-date") or None
        label, date = _date_parts(date_text or "")
        items.append(
            BrowseItem(
                position=len(items) + 1,
                ems_id=tile.get("data-ems-id", ""),
                type="tv" if "/tv/" in link else "movie",
                title=qa_text(body, "discovery-media-list-item-title") or image.get("alt", ""),
                url=link,
                tomatometer=critics,
                tomatometer_state=critics_state(
                    critics, critics_icon.get("sentiment"), critics_icon.get("certified")
                ),
                popcornmeter=audience,
                popcornmeter_state=audience_state(
                    audience, audience_icon.get("sentiment"), audience_icon.get("certified")
                ),
                date_label=label,
                date=date,
                date_text=date_text,
                poster=image.get("src") or None,
                trailer_id=trailer.get("data-public-id") or None,
            )
        )
    if rendered:
        button = re.search(r"<button\b([^>]*\bdata-qa=\"dlp-load-more-button\"[^>]*)>", html)
        classes = attrs(button.group(1)).get("class", "").split() if button else ["hide"]
        has_next = "hide" not in classes
    else:
        has_next = bool((json_blocks(html).get("pageInfo") or {}).get("hasNextPage"))
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    return BrowsePage(
        url=url,
        title=text(title.group(1)) if title else None,
        items=items,
        has_next_page=has_next,
        options=filter_options(html, category),
    )


# -- search --------------------------------------------------------------------

_SEARCH_TYPES = {"movie": "movie", "tvSeries": "tv", "celebrity": "celebrity"}


def parse_search(html: str) -> list[SearchResult]:
    results = []
    for group, body in elements(html, "search-page-result"):
        kind = _SEARCH_TYPES.get(group.get("type", ""), group.get("type", ""))
        for tag in ("search-page-media-row", "search-page-item-row"):
            for row, inner in elements(body, tag):
                # Movie rows spell attributes release-year; TV rows releaseyear.
                row = {k.replace("-", ""): v for k, v in row.items()}
                link = by_attr(inner, "data-qa", "info-name")
                image = open_tag(inner, "img") or {}
                score = to_int(row.get("tomatometerscore"))
                results.append(
                    SearchResult(
                        type=kind,
                        title=text(link[1]) if link else image.get("alt", ""),
                        url=absolute(link[0].get("href")) or "" if link else "",
                        year=to_int(row.get("releaseyear")),
                        start_year=to_int(row.get("startyear")),
                        end_year=to_int(row.get("endyear")),
                        tomatometer=score,
                        tomatometer_state=critics_state(
                            score,
                            row.get("tomatometersentiment"),
                            row.get("tomatometeriscertified"),
                        ),
                        cast=[c.strip() for c in row.get("cast", "").split(",") if c.strip()],
                        image=image.get("src") or None,
                    )
                )
    return results


# -- reviews -------------------------------------------------------------------


def parse_critic_reviews(html: str) -> list[CriticReview]:
    reviews = []
    for card, body in elements(html, "review-card-critic"):
        name = by_attr(body, "slot", "name")
        publication = by_attr(body, "slot", "publication")
        icon = open_tag(body, "score-icon-critics") or {}
        sentiment = (icon.get("sentiment") or "").upper()
        when = slot_text(body, "timestamp") or None
        link = by_attr(body, "slot", "review-link")
        reviews.append(
            CriticReview(
                position=len(reviews) + 1,
                critic=text(name[1]) if name else "",
                publication=text(publication[1]) or None if publication else None,
                sentiment={"POSITIVE": "fresh", "NEGATIVE": "rotten"}.get(sentiment),
                original_score=slot_text(body, "rating") or None,
                quote=slot_text(body, "review") or None,
                date=parse_date(when),
                date_text=when,
                top_critic=card.get("top-critic") == "true",
                tomatometer_approved=card.get("approved-critic") == "true",
                top_publication=card.get("top-publication") == "true",
                critic_url=absolute(name[0].get("href")) if name else None,
                publication_url=absolute(publication[0].get("href")) if publication else None,
                review_url=absolute(link[0].get("href")) if link else None,
            )
        )
    return reviews


def parse_audience_reviews(html: str) -> list[AudienceReview]:
    reviews = []
    for card, body in elements(html, "review-card-audience"):
        stars = open_tag(body, "rating-stars-group") or {}
        content = by_attr(body, "slot", "content")
        menu = re.search(r"\bdata-rating-id=\"([^\"]+)\"", body)
        when = slot_text(body, "timestamp") or None
        reviews.append(
            AudienceReview(
                position=len(reviews) + 1,
                user=slot_text(body, "name"),
                rating=to_float(stars.get("score")),
                review=text(content[1]) or None if content else None,
                verified=card.get("verified-review") == "true",
                date=parse_date(when),
                date_text=when,
                rating_id=menu.group(1) if menu else None,
            )
        )
    return reviews


def parse_reviews(html: str, url: str, review_type: str) -> ReviewsPage:
    """A review list rendered in the browser (critic or audience cards)."""
    if not has_reviews(html):
        raise ParseError(f"no reviews on {url}")
    if "critics" in review_type:
        reviews: list[Any] = parse_critic_reviews(html)
    else:
        reviews = parse_audience_reviews(html)
    button = _LOAD_MORE.search(html)
    has_more = bool(button) and "hidden" not in attrs(button.group(1)) and bool(reviews)
    return ReviewsPage(url=url, review_type=review_type, reviews=reviews, has_more=has_more)
