"""A one-movie report: every score, the consensus, and what the Top Critics said.

    python examples/movie_report.py [SLUG]      e.g. oppenheimer_2023

Two API requests: the movie page and its Top Critics reviews (rendered in a
browser). Writes <slug>.json. Needs SCRAPEUNBLOCKER_KEY in the environment.
"""

from __future__ import annotations

import json
import sys

from rotten_tomatoes_scraper import RottenTomatoesScraper


def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else "oppenheimer_2023"
    rt = RottenTomatoesScraper()
    movie = rt.movie(slug)
    top = rt.reviews(slug, "top-critics", max_reviews=40).reviews

    print(f"{movie.title} ({movie.year}) - {movie.content_rating}, {movie.runtime}")
    print(
        f"Tomatometer  {movie.tomatometer}% ({movie.tomatometer_state}), "
        f"{movie.critic_reviews} reviews, Top Critics {movie.top_critics_tomatometer}%"
    )
    print(
        f"Popcornmeter {movie.popcornmeter}% ({movie.popcornmeter_state}), {movie.audience_ratings}"
    )
    print(f"Consensus: {movie.critics_consensus}")
    fresh = sum(r.sentiment == "fresh" for r in top)
    print(f"Newest {len(top)} Top Critic reviews: {fresh} fresh, {len(top) - fresh} rotten")
    for review in top[:5]:
        print(f"  [{review.sentiment}] {review.critic} ({review.publication}): {review.quote}")

    report = {"movie": movie.to_dict(), "top_critic_reviews": [r.to_dict() for r in top]}
    with open(f"{slug}.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(f"saved {slug}.json")


if __name__ == "__main__":
    main()
