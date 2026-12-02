"""Tests for the pure genre scoring and ranking (SPEC section 6).

Because scoring.py has no I/O, these are plain input -> output assertions with
nothing mocked. The centrepiece is the SPEC 6 worked example, tested one row at a
time so a failure points straight at the film that landed in the wrong place.
"""

from __future__ import annotations

import pytest

from app.scoring import Candidate, matched_genre_count, rank_candidates

# SPEC 6 worked example. Selected genres: 53 Thriller, 35 Comedy, 10749 Romance.
_SELECTED = [53, 35, 10749]

# The five films from the worked example. tmdb_ids are chosen to be misleading on
# purpose: E has the LOWEST id but must still sort last, proving that match count
# dominates the id tiebreak rather than the other way round.
_B = Candidate(tmdb_id=200, genre_ids=(35, 10749, 18), vote_average=7.4)  # matched 2
_A = Candidate(tmdb_id=150, genre_ids=(53, 35), vote_average=6.8)         # matched 2
_C = Candidate(tmdb_id=300, genre_ids=(53, 28), vote_average=7.9)         # matched 1
_D = Candidate(tmdb_id=250, genre_ids=(10749,), vote_average=6.2)         # matched 1
_E = Candidate(tmdb_id=100, genre_ids=(18, 36), vote_average=8.1)         # matched 0

# The whole pool, deliberately handed in a scrambled order so the test proves the
# sort does the work (not the input order).
_POOL = [_E, _C, _A, _D, _B]


@pytest.mark.parametrize(
    "film, expected_position",
    [(_B, 0), (_A, 1), (_C, 2), (_D, 3), (_E, 4)],
)
def test_worked_example_row_positions(film, expected_position):
    """One assertion per row of the SPEC 6 table: each film lands at its stated
    position after ranking."""
    ranked = rank_candidates(_POOL, _SELECTED)
    assert ranked[expected_position] is film


def test_zero_match_film_sorts_last():
    """E matches none of the selected genres. An OR query should never return it,
    but if it slips in it must sort last regardless of its high rating (SPEC 6)."""
    ranked = rank_candidates(_POOL, _SELECTED)
    assert ranked[-1] is _E


def test_matched_genre_count_is_plain_overlap():
    """The score is just how many selected genres the film has -- no weighting."""
    assert matched_genre_count((35, 10749, 18), _SELECTED) == 2
    assert matched_genre_count((18, 36), _SELECTED) == 0


def test_tmdb_id_breaks_exact_ties():
    """When match count AND vote_average are identical, the lower tmdb_id wins.
    This is the final deterministic tiebreak the worked example never exercises
    (no two of its rows fully tie), so it gets its own test."""
    high_id = Candidate(tmdb_id=500, genre_ids=(53,), vote_average=7.0)
    low_id = Candidate(tmdb_id=400, genre_ids=(35,), vote_average=7.0)
    ranked = rank_candidates([high_id, low_id], _SELECTED)
    assert [c.tmdb_id for c in ranked] == [400, 500]


def test_ranking_is_stable_across_repeated_calls():
    """Ranking the same pool twice yields an identical order. The frozen deck
    depends on this: a non-deterministic sort would let two builds of one session
    diverge, and the two partners could never match (SPEC 4)."""
    first = rank_candidates(_POOL, _SELECTED)
    second = rank_candidates(_POOL, _SELECTED)
    assert first == second
