"""API tests for POST /sessions and GET /sessions/{id}/deck (SPEC 7, 9).

The app's get_db and get_tmdb_client dependencies are overridden so the whole
stack runs against an in-memory SQLite database and a fake TMDB client -- no
Postgres, no Docker, no network. StaticPool keeps the one in-memory database
alive across the separate sessions that POST (commit) and GET (read) open.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import deps, models
from app.db import Base
from app.main import app

_NOW = datetime(2026, 1, 1, 12, 0, 0)
_SELECTED = [53, 35, 10749]  # Thriller, Comedy, Romance


def _result(tmdb_id, genre_ids, vote_average, lang="en"):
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
    """Returns canned discover results keyed by (language, page)."""

    def __init__(self, pages: dict[tuple[str, int], list[dict]]):
        self._pages = pages

    def discover(self, *, language, genre_ids, vote_count_gte, page, release_date_lte=None, keyword_ids=None):
        return {"results": self._pages.get((language, page), [])}


@pytest.fixture
def make_client():
    """Build a TestClient wired to a fresh in-memory DB (two users seeded) and a
    fake TMDB client supplying the given discover pages. Returns a factory so
    each test chooses its own film data."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):  # SQLite enforces FKs only if asked
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, future=True)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[deps.get_db] = override_get_db

    with TestingSession() as seed:
        seed.add_all([
            models.User(id=1, name="Ada", created_at=_NOW),
            models.User(id=2, name="Bo", created_at=_NOW),
        ])
        seed.commit()

    def factory(pages: dict[tuple[str, int], list[dict]] | None = None) -> TestClient:
        app.dependency_overrides[deps.get_tmdb_client] = lambda: _FakeTMDB(pages or {})
        return TestClient(app)

    yield factory
    app.dependency_overrides.clear()


def _valid_body(**overrides):
    body = {"user_ids": [1, 2], "languages": ["en"], "genre_ids": _SELECTED}
    body.update(overrides)
    return body


def test_create_then_get_deck_roundtrip(make_client):
    """POST builds the deck in scoring order; GET returns the identical order
    (SPEC 6/7). The two calls open different sessions, so this also proves the
    deck is READ back, not rebuilt."""
    client = make_client({("en", 1): [
        _result(100, (18, 36), 8.1),         # matched 0 -> last
        _result(300, (53, 28), 7.9),         # matched 1
        _result(150, (53, 35), 6.8),         # matched 2
        _result(200, (35, 10749, 18), 7.4),  # matched 2, higher rating
    ]})

    created = client.post("/sessions", json=_valid_body())
    assert created.status_code == 201
    body = created.json()
    assert body["warning"] is None
    post_order = [film["tmdb_id"] for film in body["deck"]]
    assert post_order == [200, 150, 300, 100]

    fetched = client.get(f"/sessions/{body['session_id']}/deck")
    assert fetched.status_code == 200
    get_order = [film["tmdb_id"] for film in fetched.json()["deck"]]
    assert get_order == post_order  # byte-identical order on read-back
    assert [film["position"] for film in fetched.json()["deck"]] == [0, 1, 2, 3]


@pytest.mark.parametrize("user_ids", [[1], [1, 2, 1], [1, 1]])
def test_rejects_wrong_user_count_or_duplicates(make_client, user_ids):
    """SPEC 9: a session needs exactly two distinct user_ids; anything else 422."""
    client = make_client()
    response = client.post("/sessions", json=_valid_body(user_ids=user_ids))
    assert response.status_code == 422


def test_rejects_empty_languages(make_client):
    client = make_client()
    assert client.post("/sessions", json=_valid_body(languages=[])).status_code == 422


def test_rejects_empty_genres(make_client):
    client = make_client()
    assert client.post("/sessions", json=_valid_body(genre_ids=[])).status_code == 422


def test_rejects_unknown_user(make_client):
    """A well-formed body whose user does not exist is a clean 422, not a 500."""
    client = make_client()
    response = client.post("/sessions", json=_valid_body(user_ids=[1, 999]))
    assert response.status_code == 422
    assert "999" in response.text


def test_zero_discover_results_returns_201_with_warning(make_client):
    """SPEC 9: discover matched nothing -> 201, empty deck, warning field set."""
    client = make_client({})  # fake returns no results on any page
    response = client.post("/sessions", json=_valid_body())
    assert response.status_code == 201
    body = response.json()
    assert body["deck"] == []
    assert body["warning"]  # a non-empty message


def test_deck_for_unknown_session_is_404(make_client):
    client = make_client()
    assert client.get("/sessions/9999/deck").status_code == 404
