"""Tests for current-decision resolution and match derivation (SPEC section 8).

The centrepiece replays the exact nine-swipe worked example from the spec and
asserts the derived matches at each meaningful point, including the removal case
where a later pass drops a film back out of the match list.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session as OrmSession

from app import matching, models
from app.db import Base

_START = datetime(2026, 1, 1, 12, 0, 0)


@pytest.fixture
def db():
    """Fresh in-memory database with the schema and FK enforcement on."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    engine.connect().exec_driver_sql("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    with OrmSession(engine) as session:
        yield session


@pytest.fixture
def session_with_two_users(db):
    """Session 1 with users 1 and 2 and the three films the example swipes on."""
    # Flush the parents (users, session, movies) BEFORE the rows that FK to
    # them, so SQLite's foreign-key check sees the parents already present.
    db.add(models.User(id=1, name="Ada", created_at=_START))
    db.add(models.User(id=2, name="Bo", created_at=_START))
    db.add(models.Session(id=1, created_at=_START, filters_json={}))
    for tmdb_id in (101, 102, 103):
        db.add(models.Movie(
            tmdb_id=tmdb_id, title=f"Film {tmdb_id}", original_language="en",
            overview="", vote_average=7.0, vote_count=100, fetched_at=_START,
        ))
    db.flush()

    db.add(models.SessionUser(session_id=1, user_id=1))
    db.add(models.SessionUser(session_id=1, user_id=2))
    db.flush()
    return db


def _swipe(db, n, user_id, tmdb_id, decision):
    """Add one swipe, timestamped so the Nth swipe is strictly later than the
    (N-1)th -- this is what makes 'current = latest' well-defined in the test."""
    db.add(models.Swipe(
        session_id=1, user_id=user_id, tmdb_id=tmdb_id, decision=decision,
        swiped_at=_START + timedelta(seconds=n),
    ))
    db.flush()


def test_worked_example_nine_swipes(session_with_two_users):
    """SPEC 8 worked example. Swipes applied in order; matches checked as they
    complete, then the removal case."""
    db = session_with_two_users

    _swipe(db, 1, 1, 101, "like")
    _swipe(db, 2, 1, 102, "pass")
    _swipe(db, 3, 2, 101, "pass")
    _swipe(db, 4, 2, 102, "like")
    assert matching.derive_matches(db, 1) == []  # nobody agrees yet

    _swipe(db, 5, 1, 103, "like")
    _swipe(db, 6, 2, 103, "like")  # 103 becomes a match
    assert matching.derive_matches(db, 1) == [103]

    _swipe(db, 7, 1, 101, "like")  # duplicate of u1's current decision, no change
    _swipe(db, 8, 2, 101, "like")  # 101 becomes a match, superseding swipe 3
    # Newest match first: 101 completed at swipe 8, 103 at swipe 6.
    assert matching.derive_matches(db, 1) == [101, 103]

    _swipe(db, 9, 1, 103, "pass")  # removal case: 103 is no longer a match
    assert matching.derive_matches(db, 1) == [101]


def test_reswipe_inserts_rather_than_updates(session_with_two_users):
    """Re-swiping the same film inserts a new row (append-only); the current
    decision is the latest, and the earlier row is still physically present."""
    db = session_with_two_users

    _swipe(db, 1, 1, 101, "pass")
    _swipe(db, 2, 1, 101, "like")  # changed their mind

    total = db.scalar(
        select(func.count()).select_from(models.Swipe).where(
            models.Swipe.user_id == 1, models.Swipe.tmdb_id == 101
        )
    )
    assert total == 2  # two rows, not one updated row

    # u2 likes it too; the match must use u1's CURRENT (latest) decision = like.
    _swipe(db, 3, 2, 101, "like")
    assert matching.film_is_match(db, 1, 101) is True


def test_no_match_until_both_like(session_with_two_users):
    """film_is_match is False while only one user likes the film."""
    db = session_with_two_users
    _swipe(db, 1, 1, 101, "like")
    assert matching.film_is_match(db, 1, 101) is False
    _swipe(db, 2, 2, 101, "like")
    assert matching.film_is_match(db, 1, 101) is True


def test_latest_pass_breaks_an_existing_match(session_with_two_users):
    """A match formed, then one partner flips to pass -> no longer a match."""
    db = session_with_two_users
    _swipe(db, 1, 1, 101, "like")
    _swipe(db, 2, 2, 101, "like")
    assert matching.film_is_match(db, 1, 101) is True
    _swipe(db, 3, 2, 101, "pass")
    assert matching.film_is_match(db, 1, 101) is False
