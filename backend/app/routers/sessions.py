"""Session endpoints: create a session (building its frozen deck) and read the
deck back (SPEC sections 6, 7, 9).

The deck is built exactly once here, inside POST /sessions, and GET only reads
it. Nothing on the GET path rebuilds a deck -- that separation is what keeps the
two partners on an identical ordering (SPEC 4).
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from .. import models
from ..deck import build_deck
from ..deps import get_db, get_tmdb_client
from ..schemas import DeckFilm, DeckResponse, SessionCreate, SessionResponse
from ..tmdb import TMDBClient, TMDBUnavailable

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _load_deck(db: OrmSession, session_id: int) -> list[DeckFilm]:
    """Read a session's deck in position order, each row joined to its film.

    An inner join is right here: a deck row only exists because the builder
    upserted the film in the same transaction, so there is always a matching
    movies row.
    """
    rows = db.execute(
        select(models.SessionDeck, models.Movie)
        .join(models.Movie, models.Movie.tmdb_id == models.SessionDeck.tmdb_id)
        .where(models.SessionDeck.session_id == session_id)
        .order_by(models.SessionDeck.position)
    ).all()
    return [
        DeckFilm(
            position=deck_row.position,
            tmdb_id=movie.tmdb_id,
            title=movie.title,
            original_language=movie.original_language,
            release_date=movie.release_date,
            overview=movie.overview,
            poster_path=movie.poster_path,
            vote_average=movie.vote_average,
            vote_count=movie.vote_count,
        )
        for deck_row, movie in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SessionResponse)
def create_session(
    payload: SessionCreate,
    db: OrmSession = Depends(get_db),
    client: TMDBClient = Depends(get_tmdb_client),
) -> SessionResponse:
    """Create a session, build and store its deck, return the deck.

    SessionCreate has already enforced the SPEC 9 shape rules (2 users, non-empty
    languages/genres) by the time we get here. We still check that the users
    exist, so a bad id is a clean 422 rather than a foreign-key 500.
    """
    known_user_ids = set(
        db.scalars(
            select(models.User.id).where(models.User.id.in_(payload.user_ids))
        ).all()
    )
    missing = [uid for uid in payload.user_ids if uid not in known_user_ids]
    if missing:
        # 422 as a literal: the named Starlette constant is being renamed across
        # versions, and the number is the stable, unambiguous contract.
        raise HTTPException(status_code=422, detail=f"unknown user_ids: {missing}")

    # Build everything in one transaction: the session row, its two users, and
    # the frozen deck all commit together or not at all.
    session = models.Session(
        created_at=datetime.now(),
        filters_json={"languages": payload.languages, "genres": payload.genre_ids},
    )
    db.add(session)
    db.flush()  # assigns session.id, needed as the FK for users and deck rows

    for user_id in payload.user_ids:
        db.add(models.SessionUser(session_id=session.id, user_id=user_id))

    try:
        deck_ids = build_deck(
            db,
            session_id=session.id,
            languages=payload.languages,
            genre_ids=payload.genre_ids,
            client=client,
        )
    except TMDBUnavailable as exc:
        # SPEC 9: a TMDB outage is a 502, never a 500 from our code. Roll the
        # half-built session back so nothing partial is left behind.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc

    db.commit()

    # SPEC 9: discover matched nothing -> still a 201, but with a warning so the
    # frontend can explain the empty deck rather than look broken.
    warning = None if deck_ids else "No films matched the selected filters."
    return SessionResponse(
        session_id=session.id, deck=_load_deck(db, session.id), warning=warning
    )


@router.get("/{session_id}/deck", response_model=DeckResponse)
def get_deck(
    session_id: int, db: OrmSession = Depends(get_db)
) -> DeckResponse:
    """Return a session's frozen deck in position order (SPEC 7).

    404 for an unknown session id (SPEC 9). A known session with an empty deck
    is a valid 200 with an empty list, not a 404.
    """
    if db.get(models.Session, session_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"session {session_id} not found",
        )
    return DeckResponse(session_id=session_id, deck=_load_deck(db, session_id))
