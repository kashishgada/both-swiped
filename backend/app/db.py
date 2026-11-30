"""Database engine, session factory, and the declarative Base.

Importing this module is cheap: create_engine does NOT open a connection until
the first query runs, so the app and the tests can import the models without a
database being up. Actual connections happen only when a Session is used.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

# One engine per process. It owns a pool of connections to Postgres and is the
# single place the database URL (from config / .env) is used.
engine = create_engine(settings.database_url, future=True)

# Factory for Sessions. We open one Session per unit of work (e.g. per request)
# and close it after -- never a single shared global session. autoflush is off so
# nothing is written until we explicitly flush or commit, which keeps the timing
# of inserts predictable.
SessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, future=True
)


class Base(DeclarativeBase):
    """Base class for every ORM model. SQLAlchemy collects all table definitions
    onto Base.metadata, which Alembic reads to generate and apply migrations."""
