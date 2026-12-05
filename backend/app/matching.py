"""Current-decision resolution and match derivation (SPEC section 8).

swipes is append-only, so there is no "current decision" column to read -- it is
DERIVED. For each (user, film) in a session the current decision is the swipe
with the greatest swiped_at, ties broken by the greatest id. Matches are derived
on top of that and never stored (there is no matches table). match_watched
records only the separate act of marking a match watched, which is why a film
dropping out of the match list leaves any watched row untouched.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from . import models


def _current_decisions(session_id: int):
    """A subquery holding the CURRENT decision for every (user, film) in a
    session -- exactly one row per (user, film).

    row_number() over (partition by user, film order by swiped_at desc, id desc)
    numbers each user's swipes on a film newest-first, so rn == 1 is the current
    one (SPEC 4's definition: greatest swiped_at, ties broken by greatest id).
    Everything else in this module builds on this single definition, so the
    append-only history always resolves the same way.
    """
    ranked_number = (
        func.row_number()
        .over(
            partition_by=(models.Swipe.user_id, models.Swipe.tmdb_id),
            order_by=(models.Swipe.swiped_at.desc(), models.Swipe.id.desc()),
        )
        .label("rn")
    )
    ranked = (
        select(
            models.Swipe.user_id,
            models.Swipe.tmdb_id,
            models.Swipe.decision,
            models.Swipe.swiped_at,
            ranked_number,
        )
        .where(models.Swipe.session_id == session_id)
        .subquery()
    )
    return (
        select(
            ranked.c.user_id,
            ranked.c.tmdb_id,
            ranked.c.decision,
            ranked.c.swiped_at,
        )
        .where(ranked.c.rn == 1)
        .subquery()
    )


def _session_user_count(db: OrmSession, session_id: int) -> int:
    """How many users belong to the session (two in M0-M4, but computed, not
    assumed, so match logic stays correct if that ever changes)."""
    return (
        db.scalar(
            select(func.count())
            .select_from(models.SessionUser)
            .where(models.SessionUser.session_id == session_id)
        )
        or 0
    )


def film_is_match(db: OrmSession, session_id: int, tmdb_id: int) -> bool:
    """True when EVERY user in the session currently likes this one film (SPEC 8).

    Used by POST /swipes to answer {matched: bool} for the film just swiped.
    """
    n_users = _session_user_count(db, session_id)
    if n_users == 0:
        return False
    current = _current_decisions(session_id)
    current_likes = db.scalar(
        select(func.count())
        .select_from(current)
        .where(current.c.tmdb_id == tmdb_id, current.c.decision == "like")
    )
    # One current row per user, so counting current 'like' rows for the film is
    # counting the users who currently like it. All of them == a match.
    return current_likes == n_users


def derive_matches(db: OrmSession, session_id: int) -> list[int]:
    """Return matched tmdb_ids for the session, newest match first (SPEC 8).

    A film matches when its number of current 'like' decisions equals the number
    of users in the session. The match "completed" at the latest swiped_at among
    those deciding likes (the moment the last partner liked it), so we order by
    that timestamp descending; tmdb_id descending is a deterministic tiebreak for
    the rare case of identical timestamps.
    """
    n_users = _session_user_count(db, session_id)
    if n_users == 0:
        return []
    current = _current_decisions(session_id)
    completed_at = func.max(current.c.swiped_at).label("completed_at")
    rows = db.execute(
        select(current.c.tmdb_id, completed_at)
        .where(current.c.decision == "like")
        .group_by(current.c.tmdb_id)
        .having(func.count() == n_users)
        .order_by(completed_at.desc(), current.c.tmdb_id.desc())
    ).all()
    return [row.tmdb_id for row in rows]
