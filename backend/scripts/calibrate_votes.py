"""Vote-count floor calibration (SPEC M1 / section 3).

For every supported language and every candidate vote_count floor, run the
discover query and print how many films TMDB reports (total_results). A human
reads the table and replaces the provisional floors in SPEC section 3.

Why this exists: regional cinema never reaches the vote counts that make sense
for English, so each language needs its own floor. Guessing the floors produces
either an empty deck (floor too high) or a deck full of obscure films (too low).
This measures the real catalog size so the floors are chosen from data.

This hits the LIVE TMDB API, so it needs a real TMDB_API_TOKEN in backend/.env.
No genre filter is applied: we want each language's raw availability per floor.

Run from the backend/ directory:

    python -m scripts.calibrate_votes
"""

from __future__ import annotations

from app.tmdb import TMDBClient

# Section 2 languages, code -> display name, in the spec's order.
LANGUAGES: dict[str, str] = {
    "en": "English", "hi": "Hindi", "ko": "Korean", "de": "German",
    "gu": "Gujarati", "mr": "Marathi", "ta": "Tamil", "te": "Telugu",
    "ml": "Malayalam", "kn": "Kannada", "bn": "Bengali", "pa": "Punjabi",
    "ja": "Japanese", "es": "Spanish", "fr": "French",
}

# The candidate floors to measure, per SPEC M1.
FLOORS: list[int] = [0, 5, 10, 25, 50, 100]


def main() -> None:
    client = TMDBClient()

    # Header row: a label column plus one column per floor.
    header = f"{'language':<12}" + "".join(f"{floor:>8}" for floor in FLOORS)
    print(header)
    print("-" * len(header))

    for code, name in LANGUAGES.items():
        totals = [
            client.discover(
                language=code, genre_ids=[], vote_count_gte=floor, page=1
            )["total_results"]
            for floor in FLOORS
        ]
        label = f"{code} {name}"
        print(f"{label:<12}" + "".join(f"{total:>8}" for total in totals))


if __name__ == "__main__":
    main()
