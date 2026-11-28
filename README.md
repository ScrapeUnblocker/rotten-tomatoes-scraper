# Rotten Tomatoes Scraper

[![CI](https://github.com/ScrapeUnblocker/rotten-tomatoes-scraper/actions/workflows/ci.yml/badge.svg)](https://github.com/ScrapeUnblocker/rotten-tomatoes-scraper/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Powered by ScrapeUnblocker](https://img.shields.io/badge/powered%20by-ScrapeUnblocker-orange.svg)](https://scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos)

Scrape **Rotten Tomatoes** into clean JSON or CSV: Tomatometer and Popcornmeter scores for any movie or TV show, critic and audience reviews, the browse lists (in theaters, at home on Netflix, Max, Prime Video and more, coming soon, TV) with every filter, and search. Rotten Tomatoes has no public API; this ships as a CLI and a Python library that read the site itself.

**Powered by [ScrapeUnblocker](https://scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos).** Pages are fetched through the ScrapeUnblocker `getPageSource` API. Review lists, which Rotten Tomatoes only fills in with JavaScript, are rendered in a real browser with ScrapeUnblocker **browser steps** that click "Load More" for you. You don't run a browser or manage blocks yourself.

```bash
rotten-tomatoes-scraper movie oppenheimer_2023 -f table
rotten-tomatoes-scraper reviews oppenheimer_2023 --type top-critics --max 60 -f csv -o top.csv
rotten-tomatoes-scraper tv the_bear --season 1
rotten-tomatoes-scraper browse movies_at_home --service netflix --critics certified_fresh --sort critic_highest -f table
rotten-tomatoes-scraper search "the batman" -f table
```

## Features

- **Movie and TV pages** (`movie`, `tv`): Tomatometer with its state (`certified_fresh`, `fresh`, `rotten`), critic review count and average rating, Top Critics score, Popcornmeter with its state (`verified_hot`, `upright`, `spilled`), audience rating band and average, the verified-audience Popcornmeter, liked / not-liked counts for each score, critics consensus and "Audience Says", synopsis, MPAA / TV rating with its reasons, genres, original language, runtime (text and minutes), theatrical release date and type (Wide / Limited), streaming release date, US box office (text and dollars), directors, cast with character names, every other credit (producers, screenwriters, distributor, production companies, network, creators, ...), where to watch (streaming, rent, buy), poster and release status.
- **TV series and seasons**: a series comes with each season's Tomatometer and air date; a season (`--season 1` or `the_bear/s01`) comes with its episodes (number, title, air date, description) and its own scores, consensus and credits.
- **Reviews** (`reviews`) of a movie, TV season or episode: all critics, Top Critics only, all audience, or verified audience. Critic reviews have the critic, publication, fresh/rotten verdict, the critic's original score (`4/5`, `A-`, ...), the pull quote, the link to the full review, the date, and Top Critic / Tomatometer-approved flags. Audience reviews have the star rating, text, date and verified-ticket-buyer flag. Newest first, up to 80 per request.
- **Browse lists** (`browse`): movies in theaters, movies at home, coming soon and TV shows, with **every filter Rotten Tomatoes offers**: genre, rating, critic score (Certified Fresh / Fresh / Rotten), audience score (Verified Hot / Upright / Spilled) and **streaming service** (Netflix, Max, Prime Video, Disney+, Hulu, Peacock, Paramount+, Apple TV+, ...), plus 8 sort orders (popular, newest, top box office, A-Z, Tomatometer, Popcornmeter). Up to 178 titles per list, deduplicated, each with both scores and its release or streaming date. Paste a browse URL from your browser with `--url`.
- **Filter checking**: an unknown filter or sort value is reported (with "did you mean" suggestions), never silently dropped. `filters` lists every value a list offers.
- **Search** (`search`): movies (with year, Tomatometer and top cast), TV series (with start and end years) and people.
- **Robust**: retries with backoff on timeouts and transient errors, handles Rotten Tomatoes' paging quirks (see below), and returns what it loaded if a "Load More" click comes back empty.
- Output as **JSON, JSON Lines, CSV or a terminal table**; typed dataclasses in Python.

## How it works

Rotten Tomatoes pages are server-rendered, and most of a title page's data is embedded as JSON (`<script data-json="mediaScorecard">`, `vanity`, `whereToWatch`, JSON-LD). The rest, like Movie Info, the consensus, cast, seasons, episodes, browse tiles, search rows and review cards, is built from Rotten Tomatoes' own web components (`<review-card-critic>`, `<tile-season>`, `<search-page-media-row>`, ...). The scraper reads those tags and their `slot` / `data-qa` attributes, not CSS classes. Every page goes through ScrapeUnblocker's [`getPageSource`](https://docs.scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos) endpoint, one API request per page.

A few Rotten Tomatoes behaviors the scraper handles for you:

- **Reviews are loaded by JavaScript**, 20 at a time behind a "Load More" button. `reviews()` sends browser steps with the request: wait for the first cards, then for each extra batch pause briefly, click "Load More" and wait for the next card. One request takes up to 10 steps, so it loads up to 80 reviews. Rotten Tomatoes now and then ignores a click; the scraper then returns what loaded, asks once more, and keeps the longer list.
- **Browse paging is uneven.** A list shows 28 titles, and `?page=N` shows the first `28 × N`, up to 140. Some filtered lists (Netflix, for one) answer 404 or ignore `?page=N`. The scraper detects both, and then (or when you ask for more than 140) renders the list in a browser and clicks its "Load more" button, which adds 30 titles per click.
- **Unknown filter values** make the browse page answer a bare 404. The scraper reports `InvalidFilterError` instead, and also checks each value against the filter menus every browse page carries.
- **TV reviews belong to seasons.** A series page has averaged scores but no reviews of its own, so `reviews` asks for a season (`tv/the_bear/s02` or `--tv --season 2`).
- **US routing by default.** Rotten Tomatoes is a US site, and visitors from the EU get a cookie banner that covers the "Load More" button. Requests are routed through the US unless you set another `proxy_country`.

## Install

```bash
git clone https://github.com/ScrapeUnblocker/rotten-tomatoes-scraper.git
cd rotten-tomatoes-scraper
python -m pip install .
```

Get an API key at [scrapeunblocker.com](https://scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos) and expose it as `SCRAPEUNBLOCKER_KEY` (see `.env.example`):

```bash
export SCRAPEUNBLOCKER_KEY=your_key_here
```

Requires Python 3.11+. The only runtime dependency is the official [`scrapeunblocker`](https://docs.scrapeunblocker.com/sdks/python?utm_source=github&utm_medium=integration&utm_campaign=example-repos) SDK.

## CLI usage

```text
rotten-tomatoes-scraper movie   SLUG_OR_URL [SLUG_OR_URL ...]
rotten-tomatoes-scraper tv      SLUG_OR_URL [--season N]
rotten-tomatoes-scraper reviews SLUG_OR_URL [--type TYPE] [--max N] [--tv --season N]
rotten-tomatoes-scraper browse  [LIST] [--sort S] [--genre G] [--rating R] [--critics C]
                                [--audience A] [--service S] [--max N] [--url BROWSE_URL]
rotten-tomatoes-scraper search  TERM [--type movie,tv,celebrity]
rotten-tomatoes-scraper filters [LIST]
```

Every command takes `-f json|jsonl|csv|table` and `-o FILE`. Global options go before the command: `--proxy-country` (default `us`), `--retries` (default 3) and `-v` to log retries.

A title is a slug (`oppenheimer_2023`, `the_bear`), a path (`m/dune_part_two`, `tv/the_bear/s02`) or a full Rotten Tomatoes URL. A bare slug is a movie, except for `tv` (and `reviews --tv`).

### Movies and TV

```bash
# Scores, consensus, Movie Info, cast, where to watch
rotten-tomatoes-scraper movie oppenheimer_2023

# Several movies side by side
rotten-tomatoes-scraper movie oppenheimer_2023 barbie dune_part_two -f table

# A series with its seasons, or one season with its episodes
rotten-tomatoes-scraper tv the_bear
rotten-tomatoes-scraper tv the_bear --season 2
```

### Reviews

```bash
# The 60 newest Top Critic reviews as CSV
rotten-tomatoes-scraper reviews oppenheimer_2023 --type top-critics --max 60 -f csv -o top.csv

# Verified-audience reviews (movies only)
rotten-tomatoes-scraper reviews dune_part_two --type verified-audience -f table

# A TV season's audience reviews
rotten-tomatoes-scraper reviews tv/the_bear/s02 --type all-audience
```

`--type` is `all-critics` (default), `top-critics`, `all-audience` or `verified-audience`. `--max` is 1-80 (default 20). The summary on stderr says when more reviews exist.

### Browse lists

```bash
# Most popular movies in theaters
rotten-tomatoes-scraper browse movies_in_theaters --sort popular -f table

# Certified Fresh movies on Netflix, best first, up to 140
rotten-tomatoes-scraper browse movies_at_home --service netflix --critics certified_fresh \
  --sort critic_highest --max 140 -f csv -o netflix.csv

# Horror or thrillers on Max or Hulu that audiences liked
rotten-tomatoes-scraper browse movies_at_home --service max,hulu --genre horror,mystery_and_thriller \
  --audience verified_hot,upright

# Popular TV shows, from a URL copied from the browser
rotten-tomatoes-scraper browse --url "https://www.rottentomatoes.com/browse/tv_series_browse/sort:popular"

# Every sort order and filter value of a list
rotten-tomatoes-scraper filters movies_at_home -f table
```

Lists: `movies_in_theaters` (default), `movies_at_home`, `movies_coming_soon`, `tv_series_browse`. Values in one option are comma-separated and match any of them. `--filter GROUP:VALUES` passes any other filter group through, and `--no-check` skips the filter check.

### Search

```bash
rotten-tomatoes-scraper search "the batman" -f table
rotten-tomatoes-scraper search "nolan" --type celebrity
```

Search returns up to 10 movies, 10 TV series and 10 people.

## Library usage

```python
from rotten_tomatoes_scraper import BrowseQuery, RottenTomatoesScraper

rt = RottenTomatoesScraper()  # reads SCRAPEUNBLOCKER_KEY; routes through the US

movie = rt.movie("oppenheimer_2023")  # or a URL / "m/oppenheimer_2023"
print(movie.tomatometer, movie.tomatometer_state, movie.critic_reviews)
print(movie.popcornmeter, movie.popcornmeter_state, movie.audience_ratings)
print(movie.critics_consensus, movie.box_office_usd, [p.name for p in movie.cast[:5]])

season = rt.tv("the_bear", season=1)
print(season.title, season.tomatometer, [e.title for e in season.episodes])

top = rt.reviews("oppenheimer_2023", "top-critics", max_reviews=40)
for review in top.reviews[:3]:
    print(review.sentiment, review.original_score, review.critic, review.publication, review.quote)

netflix = rt.browse(
    BrowseQuery(
        "movies_at_home",
        affiliates=["netflix"],
        critics=["certified_fresh"],
        sort="critic_highest",
    ),
    max_results=100,
)
for title in netflix[:5]:
    print(title.position, title.tomatometer, title.popcornmeter, title.title, title.date)

options = rt.filter_options("tv_series_browse")  # sort orders and filter values with labels
results = rt.search("dune", types=["movie"])
print(rt.requests, "API requests so far")
```

Every result is a dataclass with `to_dict()`. `RottenTomatoesScraper(proxy_country=None)` lets the API choose the route; `max_retries` and `backoff` tune retries. Errors are importable from the package: `NotFoundError` (the page does not exist), `InvalidFilterError`, `ParseError`, all subclasses of `RottenTomatoesError`.

## Example output

`rotten-tomatoes-scraper movie dune_part_two` (abridged):

```json
{
  "type": "movie",
  "title": "Dune: Part Two",
  "url": "https://www.rottentomatoes.com/m/dune_part_two",
  "year": 2024,
  "tomatometer": 92,
  "tomatometer_state": "certified_fresh",
  "critic_reviews": 466,
  "critic_average_rating": 8.4,
  "top_critics_tomatometer": 87,
  "top_critic_reviews": 78,
  "popcornmeter": 92,
  "popcornmeter_state": "verified_hot",
  "audience_ratings": "25,000+ Ratings",
  "audience_average_rating": 4.6,
  "verified_popcornmeter": 95,
  "verified_audience_ratings": "5,000+ Verified Ratings",
  "critics_consensus": "Visually thrilling and narratively epic, Dune: Part Two continues Denis Villeneuve's adaptation of the beloved sci-fi series in spectacular form.",
  "content_rating": "PG-13",
  "content_rating_reasons": ["Sequences of Strong Violence", "Brief Strong Language", "Some Suggestive Material"],
  "genres": ["Sci-Fi", "Adventure", "Action", "Fantasy", "Drama"],
  "original_language": "English",
  "runtime": "2h 46m",
  "runtime_minutes": 166,
  "release_date": "2024-03-01",
  "release_type": "Wide",
  "streaming_release_date": "2024-04-16",
  "box_office": "$282.0M",
  "box_office_usd": 282000000,
  "directors": ["Denis Villeneuve"],
  "cast": [
    {"name": "Denis Villeneuve", "role": "Director", "url": "https://www.rottentomatoes.com/celebrity/denis-villeneuve"},
    {"name": "Timothée Chalamet", "role": "Paul Atreides", "url": "https://www.rottentomatoes.com/celebrity/timothee_chalamet"}
  ],
  "where_to_watch": [
    {"service": "fandango", "label": "Stream", "url": "https://athome.fandango.com/...", "seasons": null, "sponsored": false}
  ]
}
```

`rotten-tomatoes-scraper browse movies_at_home --service netflix --critics certified_fresh --sort critic_highest -f table`:

```text
#  TOMATOMETER     POPCORNMETER  TITLE                      DATE
1  100% certified  88% upright   A Secret Love              Streaming Apr 29, 2020
2  100% certified  67% upright   Ali Wong: Hard Knock Wife  Streaming May 13, 2018
3  100% certified  92% upright   Athlete A                  Streaming Jun 25, 2020
4  100% certified  41% spilled   Chris Rock: Tamborine      Streaming Feb 14, 2018
5  100% certified  91% upright   Daughters                  Streaming Aug 14, 2024
6  100% certified  64% upright   Descendant                 Streaming Oct 21, 2022
```

`rotten-tomatoes-scraper reviews oppenheimer_2023 -f table` (first rows; Top Critics are marked `*`):

```text
VERDICT  SCORE  CRITIC               PUBLICATION         DATE
fresh    -      Billie Melissa       Men's Journal       2026-10-07
rotten   -      Christos Tsiolkas    The Saturday Paper  2026-09-03
fresh    -      Anna Smith *         Rolling Stone UK    2025-10-30
fresh    4.5/5  Marta Medina Pérez   mundoCine           2025-07-22
fresh    4/5    Christina Newland *  iNews.co.uk         2024-09-17
```

`rotten-tomatoes-scraper search "the batman" -f table`:

```text
TYPE   TOMATOMETER    TITLE                                     YEAR       URL
movie  85% certified  The Batman                                2022       https://www.rottentomatoes.com/m/the_batman
movie  28% rotten     Batman v Superman: Dawn of Justice        2016       https://www.rottentomatoes.com/m/batman_v_superman_dawn_of_justice
tv     93% fresh      Batman: Caped Crusader                    2024-      https://www.rottentomatoes.com/tv/batman_caped_crusader
tv     -              Batman: The Animated Series               1992-1995  https://www.rottentomatoes.com/tv/batman_the_animated_series
```

Scores and lists change daily; your numbers will differ.

## Examples

```bash
python examples/now_in_theaters.py          # popular movies in theaters -> table + in_theaters.csv
python examples/movie_report.py dune_part_two   # every score + newest Top Critic reviews -> JSON
python examples/best_on_streaming.py netflix horror   # Certified Fresh on a service -> CSV
```

## Notes and limits

- **Requests:** each title page, browse list or search is one API request. A review list is one request (rendered in a browser, so it takes 10-30 seconds); a list that comes back short is asked for once more. A browse list that refuses `?page=N` costs one extra request.
- **Reviews:** up to 80 per request, newest first. Rotten Tomatoes adds 20 per "Load More" click, and the API runs at most 10 browser steps per request.
- **Browse:** up to 178 titles per list (one sort and set of filters). For more, split the list, e.g. by genre or service.
- **TV scores:** a series' Tomatometer and Popcornmeter are averages of its seasons, so a series is never "Certified Fresh"; its seasons can be.
- **Dates:** `date` fields are ISO (`2024-03-01`, or `2026-06` when only a month is shown). Rotten Tomatoes shows recent reviews as "2h" or "34 min ago" and some TV tiles without a year; `date` is then empty and `date_text` keeps what the page shows.
- **Audience reviews** carry the reviewer's display name as shown publicly on Rotten Tomatoes; no account IDs are collected.
- Scrape responsibly: collect public data at a reasonable rate and follow Rotten Tomatoes' terms and the laws that apply to you.

## Project layout

```text
rotten-tomatoes-scraper/
├── src/rotten_tomatoes_scraper/
│   ├── __init__.py      # public API + __version__
│   ├── scraper.py       # RottenTomatoesScraper: fetch + retry, browser steps, paging, filter checks
│   ├── parsing.py       # JSON blocks + web components -> MediaDetails / BrowseItem / reviews
│   ├── urls.py          # slugs, review lists, BrowseQuery -> URL
│   ├── models.py        # dataclasses
│   ├── errors.py        # exceptions
│   ├── export.py        # JSON / JSONL / CSV / table writers
│   └── cli.py           # `rotten-tomatoes-scraper` command
├── examples/            # runnable scripts
├── tests/               # offline tests (mocked client + trimmed real pages)
├── pyproject.toml
├── requirements.txt
├── Makefile
└── .env.example
```

## Development

```bash
make install   # pip install -e ".[dev]"
make lint      # ruff check . && ruff format --check .
make format    # ruff format .
make test      # pytest -q
```

The tests run fully offline. They use a fake client and trimmed snapshots of real Rotten Tomatoes pages (audience reviewers' names and IDs replaced), so they cost no API credits. CI runs lint and tests on Python 3.11 and 3.13.

## Links

- [ScrapeUnblocker](https://scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos): web scraping API that handles blocks, CAPTCHAs and rendering
- [Documentation](https://docs.scrapeunblocker.com/?utm_source=github&utm_medium=integration&utm_campaign=example-repos)
- [Python SDK](https://docs.scrapeunblocker.com/sdks/python?utm_source=github&utm_medium=integration&utm_campaign=example-repos)

## License

[MIT](LICENSE). Copyright (c) 2026 ScrapeUnblocker.
