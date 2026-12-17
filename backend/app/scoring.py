"""Pure genre scoring and deterministic deck ranking (SPEC section 6).

No database, no TMDB, no I/O of any kind. You hand it candidate films plus the
user's selected genres; it hands back those films ranked and truncated to the
deck size. Keeping this module pure is deliberate: it lets the SPEC 6 worked
example be tested as plain input -> output assertions, with nothing mocked.

The impure parts -- fetching candidates from TMDB, upserting them, writing the
frozen deck -- live in the deck builder that calls this.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

# Upper bound on a deck's size (positions 0..DECK_SIZE-1). SPEC 6 set this at 60;
# we raise it so a session can hold several pages of results, which the UI then
# reveals in chunks ("Load more") instead of dead-ending at 60. In practice the
# real limiter is how many films discover returns (see PAGES_PER_LANG in
# deck.py), not this cap -- it just stops a wildly popular filter set from
# storing thousands.
DECK_SIZE = 150


@dataclass(frozen=True)
class Candidate:
    """The only fields ranking needs from a pooled discover result.

    Frozen because a candidate is a value, not something ranking should mutate.
    tmdb_id identifies the film (and is the final tiebreak), genre_ids drives the
    match score, and vote_average breaks ties between equally-matched films.
    """

    tmdb_id: int
    genre_ids: tuple[int, ...]
    vote_average: float


def matched_genre_count(
    genre_ids: Iterable[int], selected_genre_ids: Iterable[int]
) -> int:
    """How many of the user's selected genres this film has (SPEC 6 step 4).

    This plain count of the overlap IS the whole of the "scoring" in M3 -- there
    is deliberately no weighting (SPEC 1 puts personalized scoring out of scope).
    A film with none of the selected genres scores 0 and sorts last.
    """
    selected = set(selected_genre_ids)
    return sum(1 for g in genre_ids if g in selected)


def rank_candidates(
    candidates: Iterable[Candidate],
    selected_genre_ids: Iterable[int],
    *,
    limit: int | None = DECK_SIZE,
) -> list[Candidate]:
    """Order candidates by quality, truncated to `limit` (SPEC 6 steps 5-6).

    The ordering is FULLY deterministic: matched count DESC, then vote_average
    DESC, then tmdb_id ASC. The tmdb_id tiebreak is non-negotiable -- SPEC 6
    calls it out because without it two films with equal match and equal rating
    order unpredictably and the tests go flaky.

    `limit=None` returns the whole ordered pool. The deck builder uses that to
    rank every candidate it fetched and then sample the final deck from the full
    ordering (per-session variety lives there, not here -- this stays pure).
    """
    selected = set(selected_genre_ids)

    def sort_key(c: Candidate) -> tuple[int, float, int]:
        # Python's sorted() is ascending and compares tuples left-to-right, so a
        # field we want in DESCENDING order has to be negated, while a field we
        # want ascending is used as-is. Sorting ascending by this key yields:
        # highest match first, then highest rating, then lowest tmdb_id.
        matched = matched_genre_count(c.genre_ids, selected)
        return (-matched, -c.vote_average, c.tmdb_id)

    ordered = sorted(candidates, key=sort_key)
    return ordered if limit is None else ordered[:limit]
