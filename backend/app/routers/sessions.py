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
from ..matching import derive_matches, film_is_match
from ..schemas import (
    DeckFilm,
    DeckResponse,
    FilmDetail,
    KeywordOption,
    MatchesResponse,
    MatchFilm,
    SessionCreate,
    SessionResponse,
    SwipeCreate,
    SwipeResult,
    WatchedResult,
)
from ..tmdb import TMDBClient, TMDBNotFound, TMDBUnavailable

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
        filters_json={
            "languages": payload.languages,
            "genres": payload.genre_ids,
            "keywords": payload.keyword_ids,
        },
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
            keyword_ids=payload.keyword_ids,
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


@router.post(
    "/{session_id}/swipes",
    status_code=status.HTTP_201_CREATED,
    response_model=SwipeResult,
)
def create_swipe(
    session_id: int,
    payload: SwipeCreate,
    db: OrmSession = Depends(get_db),
) -> SwipeResult:
    """Record one swipe (append-only) and report whether the film is now a match.

    The SPEC 9 guards run in order of specificity: unknown session -> 404, a user
    who is not in the session -> 403, a film that is not in this session's deck
    -> 422. (A bad decision value is already a 422 from SwipeCreate.) The swipe is
    always INSERTed -- never an update -- so re-swiping just adds another row and
    the latest one wins (SPEC 4).
    """
    if db.get(models.Session, session_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"session {session_id} not found",
        )

    if db.get(models.SessionUser, (session_id, payload.user_id)) is None:
        # SPEC 9: swipe for a user not in the session -> 403.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user is not part of this session",
        )

    in_deck = db.scalar(
        select(models.SessionDeck.position).where(
            models.SessionDeck.session_id == session_id,
            models.SessionDeck.tmdb_id == payload.tmdb_id,
        )
    )
    if in_deck is None:
        # SPEC 9: swipe for a tmdb_id not in the deck -> 422.
        raise HTTPException(
            status_code=422, detail="film is not in this session's deck"
        )

    db.add(
        models.Swipe(
            session_id=session_id,
            user_id=payload.user_id,
            tmdb_id=payload.tmdb_id,
            decision=payload.decision,
            swiped_at=datetime.now(),
        )
    )
    db.flush()  # so the new swipe is visible to the match query below

    matched = film_is_match(db, session_id, payload.tmdb_id)
    db.commit()
    return SwipeResult(matched=matched)


@router.get("/{session_id}/matches", response_model=MatchesResponse)
def get_matches(
    session_id: int, db: OrmSession = Depends(get_db)
) -> MatchesResponse:
    """Return the session's current matches, newest match first (SPEC 8).

    Matches are derived live from the swipes, never stored, so a film that has
    dropped out (a later pass) simply does not appear here. Each match carries a
    `watched` flag read from match_watched, which is independent of match state.
    """
    if db.get(models.Session, session_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"session {session_id} not found",
        )

    ordered_ids = derive_matches(db, session_id)
    if not ordered_ids:
        return MatchesResponse(session_id=session_id, matches=[])

    films = {
        movie.tmdb_id: movie
        for movie in db.scalars(
            select(models.Movie).where(models.Movie.tmdb_id.in_(ordered_ids))
        )
    }
    watched_ids = set(
        db.scalars(
            select(models.MatchWatched.tmdb_id).where(
                models.MatchWatched.session_id == session_id,
                models.MatchWatched.tmdb_id.in_(ordered_ids),
            )
        )
    )

    # Build the response in derive_matches' order (newest match first); a dict
    # lookup would lose that order, so we iterate ordered_ids, not films.
    matches = [
        MatchFilm(
            tmdb_id=movie.tmdb_id,
            title=movie.title,
            original_language=movie.original_language,
            release_date=movie.release_date,
            overview=movie.overview,
            poster_path=movie.poster_path,
            vote_average=movie.vote_average,
            vote_count=movie.vote_count,
            watched=movie.tmdb_id in watched_ids,
        )
        for movie in (films[tmdb_id] for tmdb_id in ordered_ids)
    ]
    return MatchesResponse(session_id=session_id, matches=matches)


@router.post(
    "/{session_id}/matches/{tmdb_id}/watched", response_model=WatchedResult
)
def mark_watched(
    session_id: int, tmdb_id: int, db: OrmSession = Depends(get_db)
) -> WatchedResult:
    """Mark a matched film watched (SPEC 7). Upsert: marking it again just moves
    the timestamp forward. We require the film to be in this session's deck so a
    stray id is a clean 422, not a foreign-key 500."""
    if db.get(models.Session, session_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"session {session_id} not found",
        )
    in_deck = db.scalar(
        select(models.SessionDeck.position).where(
            models.SessionDeck.session_id == session_id,
            models.SessionDeck.tmdb_id == tmdb_id,
        )
    )
    if in_deck is None:
        raise HTTPException(
            status_code=422, detail="film is not in this session's deck"
        )

    now = datetime.now()
    row = db.get(models.MatchWatched, (session_id, tmdb_id))
    if row is None:
        db.add(
            models.MatchWatched(session_id=session_id, tmdb_id=tmdb_id, watched_at=now)
        )
    else:
        row.watched_at = now  # re-marking refreshes the timestamp
    db.commit()
    return WatchedResult(session_id=session_id, tmdb_id=tmdb_id, watched_at=now)


def _keywords(db: OrmSession, tmdb_id: int) -> list[KeywordOption]:
    """The cached keywords for a film as {id, name}, ordered by keyword id for a
    stable response. The id is what lets the UI browse related films (#4)."""
    rows = db.execute(
        select(models.Keyword.keyword_id, models.Keyword.name)
        .join(
            models.MovieKeyword,
            models.MovieKeyword.keyword_id == models.Keyword.keyword_id,
        )
        .where(models.MovieKeyword.tmdb_id == tmdb_id)
        .order_by(models.Keyword.keyword_id)
    ).all()
    return [KeywordOption(id=kid, name=name) for kid, name in rows]


@router.get("/{session_id}/films/{tmdb_id}", response_model=FilmDetail)
def get_film(
    session_id: int,
    tmdb_id: int,
    db: OrmSession = Depends(get_db),
    client: TMDBClient = Depends(get_tmdb_client),
) -> FilmDetail:
    """Return one deck film with its runtime and keywords, fetching detail LAZILY
    (SPEC 5). The first request for a film calls TMDB and caches runtime +
    keywords; later requests read the cache and make no TMDB call. This is why
    creating a 60-film session makes zero detail calls.
    """
    if db.get(models.Session, session_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"session {session_id} not found",
        )

    in_deck = db.scalar(
        select(models.SessionDeck.position).where(
            models.SessionDeck.session_id == session_id,
            models.SessionDeck.tmdb_id == tmdb_id,
        )
    )
    if in_deck is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="film is not in this session's deck",
        )

    movie = db.get(models.Movie, tmdb_id)

    if movie.detail_fetched_at is None:
        # Not cached yet: fetch once and store it.
        try:
            detail = client.detail(tmdb_id)
        except TMDBNotFound as exc:
            # SPEC 9: TMDB has no such film -> 404, and do NOT cache the negative
            # (detail_fetched_at stays null, so a later retry is still allowed).
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="TMDB has no detail for this film",
            ) from exc
        except TMDBUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc

        movie.runtime = detail["runtime"]
        movie.trailer_key = detail["trailer_key"]
        movie.detail_fetched_at = datetime.now()

        # Upsert the keyword vocabulary, then the movie<->keyword links. Flush the
        # keywords first so the movie_keywords FK is satisfiable.
        for keyword in detail["keywords"]:
            if db.get(models.Keyword, keyword["id"]) is None:
                db.add(models.Keyword(keyword_id=keyword["id"], name=keyword["name"]))
        db.flush()
        for keyword in detail["keywords"]:
            if db.get(models.MovieKeyword, (tmdb_id, keyword["id"])) is None:
                db.add(models.MovieKeyword(tmdb_id=tmdb_id, keyword_id=keyword["id"]))
        db.commit()

    return FilmDetail(
        tmdb_id=movie.tmdb_id,
        title=movie.title,
        original_language=movie.original_language,
        release_date=movie.release_date,
        overview=movie.overview,
        poster_path=movie.poster_path,
        vote_average=movie.vote_average,
        vote_count=movie.vote_count,
        runtime=movie.runtime,
        keywords=_keywords(db, tmdb_id),
        trailer_key=movie.trailer_key,
    )
