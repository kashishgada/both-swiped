"""Reference-data endpoints the frontend's pickers need (SPEC 7).

GET /languages serves the fixed SPEC 2 list straight from config. GET /genres
(added next) serves TMDB's genre list, cached in the genres table.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..config import SUPPORTED_LANGUAGES
from ..schemas import LanguageOption

router = APIRouter(tags=["catalog"])


@router.get("/languages", response_model=list[LanguageOption])
def get_languages() -> list[LanguageOption]:
    """The supported languages, in SPEC 2 order, as {code, name} for a
    multi-select. Served from config -- no database or TMDB needed."""
    return [
        LanguageOption(code=code, name=name)
        for code, name in SUPPORTED_LANGUAGES.items()
    ]
