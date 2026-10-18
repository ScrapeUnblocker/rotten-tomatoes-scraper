"""The best-reviewed movies on a streaming service: Certified Fresh, highest Tomatometer first.

    python examples/best_on_streaming.py [SERVICE] [GENRE]   e.g. netflix horror

Services: netflix, max, prime-video, disney-plus, hulu, peacock, paramount-plus,
apple-tv-plus, ... (run `rotten-tomatoes-scraper filters movies_at_home`).
Usually one API request. Writes best_<service>.csv. Needs SCRAPEUNBLOCKER_KEY.
"""

from __future__ import annotations

import sys

from rotten_tomatoes_scraper import BrowseQuery, InvalidFilterError, RottenTomatoesScraper
from rotten_tomatoes_scraper.export import to_table, write


def main() -> None:
    service = sys.argv[1] if len(sys.argv) > 1 else "netflix"
    genres = sys.argv[2:3]
    query = BrowseQuery(
        "movies_at_home",
        affiliates=[service],
        genres=genres,
        critics=["certified_fresh"],
        sort="critic_highest",
    )
    rt = RottenTomatoesScraper()
    try:
        movies = rt.browse(query, max_results=50)
    except InvalidFilterError as exc:
        raise SystemExit(str(exc)) from None
    print(to_table(movies))
    write(movies, "csv", f"best_{service}.csv")
    print(f"{len(movies)} movies, {rt.requests} requests; saved best_{service}.csv")


if __name__ == "__main__":
    main()
