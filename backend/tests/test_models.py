"""Schema behaviour tests.

These run against a throwaway in-memory SQLite database built from the models,
so they need no Postgres and no Docker. Creating the schema with
Base.metadata.create_all is allowed here because this is a test fixture
(CLAUDE.md hard rule 7 forbids it only outside fixtures).
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app import models
from app.db import Base

_NOW = datetime(2026, 1, 1, 12, 0, 0)


@pytest.fixture
def db():
    """A fresh in-memory database with the full schema, torn down after the test."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    engine.connect().exec_driver_sql("PRAGMA foreign_keys=ON")  # SQLite: enforce FKs
    Base.metadata.create_all(engine)
    with OrmSession(engine) as session:
        yield session


def _seed_parents(db) -> None:
    """Insert the rows a swipe references: a user, a session, and a movie."""
    db.add(models.User(id=1, name="Ada", created_at=_NOW))
    db.add(models.Session(id=1, created_at=_NOW, filters_json={"languages": ["en"], "genres": [18]}))
    db.add(
        models.Movie(
            tmdb_id=101, title="A Film", original_language="en", overview="",
            vote_average=7.0, vote_count=100, fetched_at=_NOW,
        )
    )
    db.flush()


def test_swipes_are_append_only(db):
    """The core SPEC 4 guarantee: re-swiping the same film for the same user in
    the same session inserts a SECOND row rather than failing or overwriting.
    This works only because swipes has no unique on (session_id, user_id, tmdb_id)."""
    _seed_parents(db)

    db.add(models.Swipe(session_id=1, user_id=1, tmdb_id=101, decision="pass", swiped_at=_NOW))
    db.add(models.Swipe(session_id=1, user_id=1, tmdb_id=101, decision="like", swiped_at=_NOW))
    db.commit()

    count = db.scalar(
        select(func.count()).select_from(models.Swipe).where(
            models.Swipe.session_id == 1,
            models.Swipe.user_id == 1,
            models.Swipe.tmdb_id == 101,
        )
    )
    assert count == 2


def test_swipe_decision_must_be_like_or_pass(db):
    """The CHECK constraint rejects any decision other than 'like' or 'pass'."""
    _seed_parents(db)
    db.add(models.Swipe(session_id=1, user_id=1, tmdb_id=101, decision="maybe", swiped_at=_NOW))
    with pytest.raises(IntegrityError):
        db.commit()
