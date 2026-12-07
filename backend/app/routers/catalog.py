"""Reference-data endpoints the frontend's pickers need (SPEC 7).

GET /languages serves the fixed SPEC 2 list straight from config. GET /genres
(added next) serves TMDB's genre list, cached in the genres table.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from .. import models
from ..config import SUPPORTED_LANGUAGES
from ..deps import get_db, get_tmdb_client
from ..schemas import GenreOption, LanguageOption
from ..tmdb import TMDBClient, TMDBUnavailable

router = APIRouter(tags=["catalog"])


@router.get("/languages", response_model=list[LanguageOption])
def get_languages() -> list[LanguageOption]:
    """The supported languages, in SPEC 2 order, as {code, name} for a
    multi-select. Served from config -- no database or TMDB needed."""
    return [
        LanguageOption(code=code, name=name)
        for code, name in SUPPORTED_LANGUAGES.items()
    ]


@router.get("/genres", response_model=list[GenreOption])
def get_genres(
    db: OrmSession = Depends(get_db),
    client: TMDBClient = Depends(get_tmdb_client),
) -> list[GenreOption]:
    """TMDB's movie genres, cached in the genres table (SPEC 7).

    We fetch the list and upsert it: insert genres we have not seen and correct
    the name of any we have (the deck builder may have inserted a placeholder
    name to satisfy a foreign key -- this is what replaces it with the real one).
    Then we serve the cached rows, ordered by id for a stable response.
    """
    try:
        fetched = client.genres()
    except TMDBUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc

    for genre in fetched:
        existing = db.get(models.Genre, genre["id"])
        if existing is None:
            db.add(models.Genre(genre_id=genre["id"], name=genre["name"]))
        elif existing.name != genre["name"]:
            existing.name = genre["name"]  # replace a placeholder / renamed genre
    db.commit()

    rows = db.scalars(select(models.Genre).order_by(models.Genre.genre_id)).all()
    return [GenreOption(id=row.genre_id, name=row.name) for row in rows]
