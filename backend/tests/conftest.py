import os
from datetime import datetime

# The app requires a TMDB token to start (SPEC section 9), so loading config with
# no token raises. Tests never reach the real TMDB API -- every response is mocked
# -- so a dummy token here lets config load without a real key, honouring the rule
# that no test may require an API key to pass.
#
# setdefault, not assignment: if a developer already has a real token in their
# environment we leave it alone. This runs at import time, before any test module
# (and therefore before app.config) is imported, so the token is set in time.
os.environ.setdefault("TMDB_API_TOKEN", "test-token-not-real")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_NOW = datetime(2026, 1, 1, 12, 0, 0)


def discover_result(tmdb_id, genre_ids, vote_average, *, lang="en"):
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


class FakeTMDB:
    """Stand-in for TMDBClient used across the API tests.

    `pages` maps (language, page) -> discover results. `details` maps tmdb_id ->
    the dict TMDBClient.detail returns; an id absent from it raises TMDBNotFound,
    so tests can exercise the 404 path. Every detail() call is recorded so a test
    can prove detail is fetched lazily (and NOT at session creation).
    """

    def __init__(self, pages=None, details=None, genres=None, keywords=None, keyword_films=None):
        self._pages = pages or {}
        self._details = details or {}
        self._genres = genres or []
        self._keywords = keywords or []           # results returned by search_keywords
        self._keyword_films = keyword_films or {}  # keyword_id -> discover results
        self.detail_calls: list[int] = []

    def discover(self, *, language, genre_ids, vote_count_gte, page, release_date_lte=None, keyword_ids=None):
        return {"results": self._pages.get((language, page), [])}

    def genres(self) -> list[dict]:
        return list(self._genres)

    def search_keywords(self, query: str) -> list[dict]:
        return list(self._keywords)

    def films_by_keyword(self, keyword_id: int, page: int = 1) -> list[dict]:
        return list(self._keyword_films.get(keyword_id, []))

    def detail(self, tmdb_id: int) -> dict:
        from app.tmdb import TMDBNotFound

        self.detail_calls.append(tmdb_id)
        if tmdb_id not in self._details:
            raise TMDBNotFound(f"TMDB has no film {tmdb_id}")
        return self._details[tmdb_id]


@pytest.fixture
def make_api():
    """Factory for a TestClient wired to a fresh in-memory DB (two users seeded)
    and a chosen FakeTMDB. StaticPool keeps the one in-memory database alive
    across the separate sessions that POST (commit) and GET (read) open.

    Usage:  fake = FakeTMDB(pages=...); client = make_api(fake)
    """
    from app import deps, models
    from app.db import Base
    from app.main import app

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):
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

    def factory(fake: FakeTMDB | None = None) -> TestClient:
        app.dependency_overrides[deps.get_tmdb_client] = lambda: fake or FakeTMDB()
        return TestClient(app)

    yield factory
    app.dependency_overrides.clear()
