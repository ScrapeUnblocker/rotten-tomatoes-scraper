"""What's playing: the most popular movies in theaters with their scores, saved to CSV.

    python examples/now_in_theaters.py [MAX]

One API request. Needs SCRAPEUNBLOCKER_KEY in the environment.
"""

from __future__ import annotations

import sys

from rotten_tomatoes_scraper import BrowseQuery, RottenTomatoesScraper
from rotten_tomatoes_scraper.export import to_table, write


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 28
    rt = RottenTomatoesScraper()
    movies = rt.browse(BrowseQuery("movies_in_theaters", sort="popular"), max_results=limit)
    print(to_table(movies))
    write(movies, "csv", "in_theaters.csv")
    rated = [m for m in movies if m.tomatometer is not None]
    fresh = [m for m in rated if m.tomatometer >= 60]
    print(f"{len(fresh)} of {len(rated)} rated movies are fresh; saved in_theaters.csv")


if __name__ == "__main__":
    main()
