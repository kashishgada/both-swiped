"""Deck builder: turn a session's filters into a frozen, ordered deck.

This is the IMPURE half of deck generation (SPEC section 6). The pure ranking
lives in scoring.py; the I/O around it lives here: call TMDB once per selected
language, pool and deduplicate the candidates, persist the films and their
genres, rank, truncate to 60, and write the session_deck rows that BOTH partners
are served.

The deck is built exactly once, when the session is created, and never
regenerated (SPEC section 4). Rebuilding it per request is the headline bug of
this whole project: the two users would be handed different films and could
never match. So this module only ever WRITES session_deck; nothing reads a deck
by rebuilding it.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from . import models
from .config import VOTE_COUNT_FLOORS
from .scoring import Candidate, rank_candidates
from .tmdb import TMDBClient

# Discover pages fetched per language. SPEC 6 used pages 1..3; we fetch deeper so
# the deck holds enough films to reveal in chunks ("Load more") rather than
# stopping at ~60. TMDB sorts by popularity, not genre match, so more pages also
# surface more films that match every selected genre. These are all fetched once,
# at session creation -- the "Load more" button only reveals already-stored
# films, so there is no per-click fetch and no extra endpoint.
_PAGES = (1, 2, 3, 4, 5, 6)


def _parse_release_date(value: str | None) -> date | None:
    """TMDB sends release_date as 'YYYY-MM-DD', or an empty string when unknown.
    Store a real date or NULL, never an empty string (movies.release_date is a
    nullable DATE, SPEC section 4)."""
    if not value:
        return None
    return date.fromisoformat(value)


def _fetch_candidates(
    client: TMDBClient,
    languages: list[str],
    genre_ids: list[int],
    keyword_ids: list[int],
) -> dict[int, dict]:
    """Pull pages 1..3 of discover for every selected language and pool the
    results, deduplicated by tmdb_id (SPEC 6 steps 1-2).

    One discover call takes a SINGLE language (TMDB only accepts one
    with_original_language), so a multi-language selection fans out here. The
    per-language vote_count floor comes from config, keeping tmdb.py unaware of
    the floor table.

    Returned as an id -> result dict: first occurrence of a film wins, which
    dedupes a film that shows up under more than one language or page.
    """
    pooled: dict[int, dict] = {}
    for language in languages:
        floor = VOTE_COUNT_FLOORS[language]
        for page in _PAGES:
            data = client.discover(
                language=language,
                genre_ids=genre_ids,
                keyword_ids=keyword_ids,
                vote_count_gte=floor,
                page=page,
            )
            for result in data.get("results", []):
                # setdefault keeps the first time we saw this id (highest page
                # rank), so re-appearances under other languages are ignored.
                pooled.setdefault(result["id"], result)
    return pooled


def _ensure_genres(db: OrmSession, genre_ids: set[int]) -> None:
    """Guarantee a genres row exists for every id, because movie_genres has a FK
    to genres but the discover response carries only genre IDs, not names.

    Done as ONE batch per build (a single SELECT for what already exists, then
    one INSERT per missing id) rather than a lookup per film. A per-film check
    would re-add a shared genre like "Comedy" for each film that has it: with
    autoflush off the pending duplicates are invisible to a later get() and
    collide at flush. GET /genres owns the real names and backfills them; this
    never overwrites a name already stored, so a warm genre cache keeps its
    proper names.
    """
    if not genre_ids:
        return
    already_stored = set(
        db.scalars(
            select(models.Genre.genre_id).where(models.Genre.genre_id.in_(genre_ids))
        ).all()
    )
    for genre_id in genre_ids - already_stored:
        db.add(models.Genre(genre_id=genre_id, name=f"TMDB genre {genre_id}"))
    db.flush()  # persist genres before the movie_genres rows that reference them


def _upsert_movie(db: OrmSession, result: dict, now: datetime) -> None:
    """Insert the film if new, or refresh its mutable fields if already stored,
    then record its genres in movie_genres (SPEC 6 step 3).

    We refresh rather than skip an existing film because vote_average and
    vote_count drift over time on TMDB, and a later session should see the newer
    numbers. runtime and detail_fetched_at are deliberately left untouched: they
    are filled by the lazy detail fetch (M4), never here.
    """
    tmdb_id = result["id"]
    fields = dict(
        title=result["title"],
        original_language=result["original_language"],
        release_date=_parse_release_date(result.get("release_date")),
        overview=result.get("overview", ""),
        poster_path=result.get("poster_path"),
        vote_average=result["vote_average"],
        vote_count=result["vote_count"],
        fetched_at=now,
    )

    movie = db.get(models.Movie, tmdb_id)
    if movie is None:
        db.add(models.Movie(tmdb_id=tmdb_id, **fields))
    else:
        for name, value in fields.items():
            setattr(movie, name, value)

    for genre_id in result.get("genre_ids", []):
        # genres rows are ensured in one batch by the caller before this runs.
        # (tmdb_id, genre_id) is the composite PK, so a get() dedupes the link
        # and makes a repeat build idempotent rather than a duplicate-key error.
        if db.get(models.MovieGenre, (tmdb_id, genre_id)) is None:
            db.add(models.MovieGenre(tmdb_id=tmdb_id, genre_id=genre_id))


def build_deck(
    db: OrmSession,
    *,
    session_id: int,
    languages: list[str],
    genre_ids: list[int],
    client: TMDBClient,
    keyword_ids: list[int] | None = None,
    now: datetime | None = None,
) -> list[int]:
    """Build and persist the frozen deck for an already-created session.

    Returns the ordered list of tmdb_ids written to session_deck (empty when
    discover yielded nothing, which the API turns into a 201 + warning, SPEC 9).
    The caller owns the transaction; this flushes but does not commit, so the
    session row, its users, and the deck all land together or not at all.
    """
    now = now or datetime.now()

    pooled = _fetch_candidates(client, languages, genre_ids, keyword_ids or [])

    # Ensure every genre referenced across the whole pool exists first (one
    # batch), so the movie_genres FK is satisfiable when the films are upserted.
    all_genre_ids: set[int] = set()
    for result in pooled.values():
        all_genre_ids.update(result.get("genre_ids", []))
    _ensure_genres(db, all_genre_ids)

    for result in pooled.values():
        _upsert_movie(db, result, now)

    # Score + order with the pure ranker. genre_ids come straight from the
    # discover response, so scoring never needs the persisted movie_genres rows.
    candidates = [
        Candidate(
            tmdb_id=result["id"],
            genre_ids=tuple(result.get("genre_ids", [])),
            vote_average=result["vote_average"],
        )
        for result in pooled.values()
    ]
    ranked = rank_candidates(candidates, genre_ids)

    # Freeze the order: position 0..n-1 (rank_candidates already capped at 60).
    for position, candidate in enumerate(ranked):
        db.add(
            models.SessionDeck(
                session_id=session_id,
                position=position,
                tmdb_id=candidate.tmdb_id,
            )
        )
    db.flush()

    return [candidate.tmdb_id for candidate in ranked]
