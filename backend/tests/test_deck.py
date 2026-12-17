"""Tests for the deck builder (SPEC section 6).

These use an in-memory SQLite database and a fake TMDB client, so no Postgres,
no Docker, and no network. The fake records every discover call it receives so
we can assert what the builder sent, and returns canned results so we can assert
the deck it produced.
"""

from __future__ import annotations

import random
from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session as OrmSession

from app import deck, models, tmdb
from app.db import Base
from app.scoring import Candidate

_NOW = datetime(2026, 1, 1, 12, 0, 0)

# SPEC 6 worked example genres: 53 Thriller, 35 Comedy, 10749 Romance.
_SELECTED = [53, 35, 10749]


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #
@pytest.fixture
def db():
    """A fresh in-memory database with the full schema and FK enforcement on."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    engine.connect().exec_driver_sql("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    with OrmSession(engine) as session:
        yield session


def _make_session(db, session_id: int = 1) -> None:
    """Insert the sessions row the deck's FK points at."""
    db.add(
        models.Session(
            id=session_id,
            created_at=_NOW,
            filters_json={"languages": ["en"], "genres": _SELECTED},
        )
    )
    db.flush()


def _result(tmdb_id, genre_ids, vote_average, *, lang="en"):
    """Shape a single discover result the way TMDB returns it."""
    return {
        "id": tmdb_id,
        "title": f"Film {tmdb_id}",
        "original_language": lang,
        "release_date": "2020-01-01",
        "overview": "",
        "poster_path": None,
        "vote_average": vote_average,
        "vote_count": 500,
        "genre_ids": list(genre_ids),
    }


class _FakeTMDB:
    """Stand-in for TMDBClient.discover. Keyed by (language, page) so a test can
    place different results on different pages; records each call for assertions.
    """

    def __init__(self, pages: dict[tuple[str, int], list[dict]], total_pages: int = 1):
        self._pages = pages
        self._total_pages = total_pages
        self.calls: list[dict] = []

    def discover(self, *, language, genre_ids, vote_count_gte, page, release_date_lte=None, keyword_ids=None):
        self.calls.append(
            {"language": language, "genre_ids": list(genre_ids),
             "keyword_ids": list(keyword_ids or []),
             "vote_count_gte": vote_count_gte, "page": page}
        )
        return {
            "results": self._pages.get((language, page), []),
            "total_pages": self._total_pages,
        }


def _deck_ids(db, session_id: int = 1) -> list[int]:
    """Read session_deck back in position order -- the order both users see."""
    rows = db.scalars(
        select(models.SessionDeck)
        .where(models.SessionDeck.session_id == session_id)
        .order_by(models.SessionDeck.position)
    ).all()
    return [row.tmdb_id for row in rows]


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_deck_is_ordered_by_scoring(db):
    """The worked-example films, placed on page 1, come out of session_deck in
    scoring order: matched DESC, vote_average DESC, tmdb_id ASC."""
    _make_session(db)
    client = _FakeTMDB({("en", 1): [
        _result(100, (18, 36), 8.1),        # matched 0 -> last
        _result(300, (53, 28), 7.9),        # matched 1
        _result(150, (53, 35), 6.8),        # matched 2
        _result(250, (10749,), 6.2),        # matched 1
        _result(200, (35, 10749, 18), 7.4), # matched 2, best rating of the 2s
    ]})

    deck.build_deck(db, session_id=1, languages=["en"], genre_ids=_SELECTED, client=client, now=_NOW)

    assert _deck_ids(db) == [200, 150, 300, 250, 100]


def test_deck_is_identical_across_two_builds(db):
    """Two sessions built from the same inputs get a byte-identical deck order.
    This is the determinism the frozen deck depends on (SPEC 4): without it the
    two partners could be served different orders and never match."""
    _make_session(db, session_id=1)
    _make_session(db, session_id=2)
    pages = {("en", 1): [
        _result(300, (53, 28), 7.9),
        _result(150, (53, 35), 6.8),
        _result(200, (35, 10749), 6.8),  # ties 150 on matched+rating -> id breaks it
    ]}

    first = deck.build_deck(db, session_id=1, languages=["en"], genre_ids=_SELECTED, client=_FakeTMDB(pages), now=_NOW)
    second = deck.build_deck(db, session_id=2, languages=["en"], genre_ids=_SELECTED, client=_FakeTMDB(pages), now=_NOW)

    assert first == second == _deck_ids(db, 1) == _deck_ids(db, 2)


def test_fetches_page_one_plus_a_random_spread(db):
    """Per language we always fetch page 1 first, then a random spread of deeper
    pages: PAGES_PER_LANG distinct pages in all, every one within 1..PAGE_CAP.
    Fixed-page fetching was what made every deck identical; this proves the pull
    now varies while still anchoring on page 1."""
    _make_session(db)
    client = _FakeTMDB({}, total_pages=100)  # plenty of pages to choose from

    deck.build_deck(
        db, session_id=1, languages=["en", "ko"], genre_ids=_SELECTED,
        client=client, now=_NOW, rng=random.Random(0),
    )

    pages_per_lang: dict[str, list[int]] = {}
    for call in client.calls:
        pages_per_lang.setdefault(call["language"], []).append(call["page"])

    for lang in ("en", "ko"):
        pages = pages_per_lang[lang]
        assert pages[0] == 1                           # page 1 fetched first
        assert len(pages) == deck.PAGES_PER_LANG       # 1 + (PAGES_PER_LANG-1)
        assert len(set(pages)) == len(pages)           # no page fetched twice
        assert all(1 <= p <= deck.PAGE_CAP for p in pages)


def test_select_deck_keeps_a_small_pool_in_scoring_order():
    """When the pool is no bigger than the deck there is nothing to sample, so
    _select_deck returns it untouched -- which is why the small-pool API tests
    stay deterministic."""
    ranked = [Candidate(tmdb_id=i, genre_ids=(), vote_average=0.0) for i in range(5)]
    assert deck._select_deck(ranked, random.Random(0), size=10) == ranked


def test_select_deck_samples_a_varied_subset_when_pool_exceeds_size():
    """A pool larger than the deck is sampled: exactly `size` distinct films, and
    two different runs differ -- this is the fix for 'every deck is identical'."""
    ranked = [Candidate(tmdb_id=i, genre_ids=(), vote_average=0.0) for i in range(50)]

    a = deck._select_deck(ranked, random.Random(1), size=10)
    b = deck._select_deck(ranked, random.Random(2), size=10)

    assert len(a) == 10 and len({c.tmdb_id for c in a}) == 10
    assert [c.tmdb_id for c in a] != [c.tmdb_id for c in b]


def test_select_deck_is_reproducible_for_a_given_seed():
    """Same seed -> same deck. Production passes no seed (fresh each session);
    tests seed it so a built deck is assertable."""
    ranked = [Candidate(tmdb_id=i, genre_ids=(), vote_average=0.0) for i in range(50)]

    first = deck._select_deck(ranked, random.Random(7), size=10)
    second = deck._select_deck(ranked, random.Random(7), size=10)

    assert [c.tmdb_id for c in first] == [c.tmdb_id for c in second]


def test_select_deck_favours_better_ranked_films():
    """Over many seeds the top-ranked film is picked far more often than the
    worst-ranked: the sample is biased to quality, not uniform. Deterministic
    because each trial is seeded."""
    ranked = [Candidate(tmdb_id=i, genre_ids=(), vote_average=0.0) for i in range(50)]

    best = worst = 0
    for seed in range(200):
        picked = {c.tmdb_id for c in deck._select_deck(ranked, random.Random(seed), size=10)}
        best += 0 in picked    # tmdb_id 0 is rank 0 (best)
        worst += 49 in picked  # tmdb_id 49 is rank last (worst)

    assert best > worst


def test_keyword_ids_passed_to_discover(db):
    """Selected keyword ids are forwarded to every discover call so the deck is
    narrowed by keyword, not just genre."""
    _make_session(db)
    client = _FakeTMDB({})

    deck.build_deck(
        db, session_id=1, languages=["en"], genre_ids=_SELECTED,
        keyword_ids=[12377], client=client, now=_NOW,
    )

    assert client.calls  # discover was actually called
    assert all(call["keyword_ids"] == [12377] for call in client.calls)


def test_candidates_pooled_and_deduped_across_languages(db):
    """A film returned under two languages is scored and stored once (SPEC 6
    step 2), not duplicated in the deck or the movies table."""
    _make_session(db)
    shared = _result(500, (53,), 7.0)
    client = _FakeTMDB({("en", 1): [shared], ("ko", 1): [shared]})

    built = deck.build_deck(db, session_id=1, languages=["en", "ko"], genre_ids=_SELECTED, client=client, now=_NOW)

    assert built == [500]
    assert db.scalar(select(func.count()).select_from(models.Movie)) == 1


def test_movies_and_genres_persisted(db):
    """SPEC 6 step 3: each pooled film lands in movies, and its genres in
    movie_genres (with a genres row ensured for the FK)."""
    _make_session(db)
    client = _FakeTMDB({("en", 1): [_result(150, (53, 35), 6.8)]})

    deck.build_deck(db, session_id=1, languages=["en"], genre_ids=_SELECTED, client=client, now=_NOW)

    movie = db.get(models.Movie, 150)
    assert movie is not None and movie.runtime is None  # runtime stays lazy
    genre_links = db.scalars(
        select(models.MovieGenre.genre_id).where(models.MovieGenre.tmdb_id == 150)
    ).all()
    assert sorted(genre_links) == [35, 53]


def test_empty_discover_yields_empty_deck(db):
    """When discover returns nothing the deck is empty (the API layer adds the
    SPEC 9 warning); building must not error."""
    _make_session(db)
    built = deck.build_deck(db, session_id=1, languages=["en"], genre_ids=_SELECTED, client=_FakeTMDB({}), now=_NOW)

    assert built == []
    assert _deck_ids(db) == []


def test_three_genre_query_uses_pipe_not_comma(monkeypatch):
    """SPEC 6 / M3 DoD: a three-genre selection must send with_genres joined by
    '|' (OR), never ',' (AND). Asserted against the REAL client with the HTTP
    layer mocked, so it proves the actual outgoing query string."""
    captured: dict = {}

    class _Resp:
        status_code = 200

        def json(self):
            return {"results": []}

        def raise_for_status(self):
            return None

    def fake_get(url, headers=None, params=None, timeout=None):
        captured.update(params)
        return _Resp()

    monkeypatch.setattr(tmdb.httpx, "get", fake_get)
    monkeypatch.setattr(tmdb.time, "sleep", lambda _s: None)

    client = tmdb.TMDBClient(base_url="https://example.test", token="t")
    client.discover(language="en", genre_ids=_SELECTED, vote_count_gte=100, page=1)

    assert captured["with_genres"] == "53|35|10749"
    assert "," not in captured["with_genres"]
