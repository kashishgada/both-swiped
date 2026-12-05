"""FastAPI dependencies shared by the routers.

Keeping these in one module (rather than inline in each router) means the tests
can override them in a single place: a test swaps get_db for an in-memory SQLite
session and get_tmdb_client for a fake, and every endpoint picks up the swap.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy.orm import Session as OrmSession

from .db import SessionLocal
from .tmdb import TMDBClient


def get_db() -> Iterator[OrmSession]:
    """Yield one Session per request and always close it afterwards.

    The try/finally is what guarantees the connection returns to the pool even
    if the endpoint raises. One unit of work per request, never a shared global
    session (see db.py).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tmdb_client() -> TMDBClient:
    """Provide the TMDB client to endpoints that need live film data.

    A plain factory so tests can override it with a fake that never touches the
    network. Normal runs get a real client configured from settings.
    """
    return TMDBClient()
