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

Because the deck is persisted once and both partners read those stored rows, the
BUILD does not need to be deterministic -- only the stored result must be stable.
That is what lets us add per-session variety here (random pages, then a sampled
deck) without ever risking the two partners seeing different films.
"""

from __future__ import annotations

import random
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from . import models
from .config import VOTE_COUNT_FLOORS
from .scoring import DECK_SIZE, Candidate, rank_candidates
from .tmdb import TMDBClient

# How many discover pages to pull per language, and how deep to range over.
# TMDB sorts by popularity, so page 1 is always the same handful of blockbusters;
# fetching a fixed 1..6 every time was exactly why every deck came out identical
# (Avatar, LOTR, ...). Instead we always take page 1 (a quality floor) and then a
# RANDOM spread of PAGES_PER_LANG-1 more pages within 2..PAGE_CAP, biased toward
# the earlier, still-popular pages. That pool is comfortably larger than the deck
# so _select_deck can sample a different-but-good subset per session. All fetched
# once at creation; "Load more" only reveals already-stored films.
PAGES_PER_LANG = 12
PAGE_CAP = 25


def _parse_release_date(value: str | None) -> date | None:
    """TMDB sends release_date as 'YYYY-MM-DD', or an empty string when unknown.
    Store a real date or NULL, never an empty string (movies.release_date is a
    nullable DATE, SPEC section 4)."""
    if not value:
        return None
    return date.fromisoformat(value)


def _weighted_sample(
    items: list, weights: list[float], k: int, rng: random.Random
) -> list:
    """Weighted sampling without replacement (Efraimidis-Spirakis).

    Each item gets a key = u ** (1 / weight) for a fresh uniform u in [0, 1); the
    k items with the largest keys win. A larger weight pushes the key toward 1,
    so heavier items are likelier chosen -- and since the keys are random, the
    winning ORDER is randomized too, not just the membership. With k >= len the
    result is every item, in that random (weight-biased) order.
    """
    keyed = sorted(
        zip(items, weights),
        key=lambda iw: rng.random() ** (1.0 / iw[1]),
        reverse=True,
    )
    return [item for item, _ in keyed[:k]]


def _choose_extra_pages(total_pages: int, rng: random.Random) -> list[int]:
    """A random spread of pages 2..min(total_pages, PAGE_CAP), up to
    PAGES_PER_LANG-1 of them, biased toward the earlier (more popular) pages.

    Page 1 is fetched separately so it is never in here. Empty when the filter
    has only a single page of results.
    """
    rest = list(range(2, min(total_pages, PAGE_CAP) + 1))
    if not rest:
        return []
    weights = [1.0 / page for page in rest]
    return sorted(_weighted_sample(rest, weights, PAGES_PER_LANG - 1, rng))


def _fetch_candidates(
    client: TMDBClient,
    languages: list[str],
    genre_ids: list[int],
    keyword_ids: list[int],
    rng: random.Random,
) -> dict[int, dict]:
    """Pool discover results across every selected language, deduped by tmdb_id
    (SPEC 6 steps 1-2).

    One discover call takes a SINGLE language (TMDB only accepts one
    with_original_language), so a multi-language selection fans out here. The
    per-language vote_count floor comes from config, keeping tmdb.py unaware of
    the floor table.

    Page 1 is always fetched (a popular-film floor), then a random spread of
    deeper pages, so the pool is larger and more varied than the eventual deck.
    total_pages from the first response caps the range for a narrow filter that
    simply has fewer pages.

    Returned as an id -> result dict: first occurrence of a film wins, which
    dedupes a film that shows up under more than one language or page.
    """
    pooled: dict[int, dict] = {}
    for language in languages:
        floor = VOTE_COUNT_FLOORS[language]
        first = client.discover(
            language=language,
            genre_ids=genre_ids,
            keyword_ids=keyword_ids,
            vote_count_gte=floor,
            page=1,
        )
        for result in first.get("results", []):
            pooled.setdefault(result["id"], result)

        total_pages = int(first.get("total_pages", 1) or 1)
        for page in _choose_extra_pages(total_pages, rng):
            data = client.discover(
                language=language,
                genre_ids=genre_ids,
                keyword_ids=keyword_ids,
                vote_count_gte=floor,
                page=page,
            )
            for result in data.get("results", []):
                # setdefault keeps the first time we saw this id, so a film that
                # recurs under another language or page is ignored.
                pooled.setdefault(result["id"], result)
    return pooled


def _select_deck(
    ranked: list[Candidate], rng: random.Random, *, size: int = DECK_SIZE
) -> list[Candidate]:
    """Choose the frozen deck from the quality-ranked pool.

    When the pool is no larger than the deck there is nothing to vary -- the pool
    IS the deck, left in scoring order. When it is larger, sample `size` films
    weighted toward the better-ranked (weight = rank position), so each session
    gets a different but still-good subset, in a varied order. All the randomness
    lives here in the impure builder; scoring.py stays pure and deterministic.
    """
    ranked = list(ranked)
    if len(ranked) <= size:
        return ranked
    weights = [float(len(ranked) - index) for index in range(len(ranked))]
    return _weighted_sample(ranked, weights, size, rng)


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
    rng: random.Random | None = None,
) -> list[int]:
    """Build and persist the frozen deck for an already-created session.

    Returns the ordered list of tmdb_ids written to session_deck (empty when
    discover yielded nothing, which the API turns into a 201 + warning, SPEC 9).
    The caller owns the transaction; this flushes but does not commit, so the
    session row, its users, and the deck all land together or not at all.

    `rng` is injectable so tests can seed it for a reproducible deck; production
    passes nothing and gets a fresh source, i.e. a different deck per session.
    """
    now = now or datetime.now()
    rng = rng or random.Random()

    pooled = _fetch_candidates(client, languages, genre_ids, keyword_ids or [], rng)

    # Ensure every genre referenced across the whole pool exists first (one
    # batch), so the movie_genres FK is satisfiable when the films are upserted.
    all_genre_ids: set[int] = set()
    for result in pooled.values():
        all_genre_ids.update(result.get("genre_ids", []))
    _ensure_genres(db, all_genre_ids)

    for result in pooled.values():
        _upsert_movie(db, result, now)

    # Score + order the WHOLE pool with the pure ranker (limit=None, no
    # truncation). genre_ids come straight from the discover response, so scoring
    # never needs the persisted movie_genres rows.
    candidates = [
        Candidate(
            tmdb_id=result["id"],
            genre_ids=tuple(result.get("genre_ids", [])),
            vote_average=result["vote_average"],
        )
        for result in pooled.values()
    ]
    ranked = rank_candidates(candidates, genre_ids, limit=None)

    # Sample the frozen deck from the ranked pool: varied per session, still
    # quality-biased, capped at DECK_SIZE.
    deck = _select_deck(ranked, rng)

    # Freeze the order: position 0..n-1.
    for position, candidate in enumerate(deck):
        db.add(
            models.SessionDeck(
                session_id=session_id,
                position=position,
                tmdb_id=candidate.tmdb_id,
            )
        )
    db.flush()

    return [candidate.tmdb_id for candidate in deck]
