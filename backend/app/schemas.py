"""Pydantic request/response models for the API (SPEC sections 7 and 9).

These are the boundary between raw JSON and our code. Validation that SPEC 9
demands on the way in lives in the field validators here, so a bad request is
rejected with a 422 before any router code or database work runs. FastAPI also
reads these models to generate the /docs schema for free.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, field_validator, model_validator

from .config import SUPPORTED_LANGUAGES


class SessionCreate(BaseModel):
    """Body of POST /sessions."""

    user_ids: list[int]
    languages: list[str]
    # Both filters are optional on their own; the model validator below requires
    # at least one. genres come from the fixed TMDB list; keyword_ids come from
    # the keyword search (e.g. "zombie"), letting niche picks find real results.
    genre_ids: list[int] = []
    keyword_ids: list[int] = []

    @field_validator("user_ids")
    @classmethod
    def exactly_two_distinct_users(cls, value: list[int]) -> list[int]:
        # SPEC 7/9: exactly two users in M0-M4, and the message must name the
        # limit. More than two is explicitly out of scope, not a feature to add.
        if len(value) != 2:
            raise ValueError("a session requires exactly 2 user_ids")
        if len(set(value)) != 2:
            raise ValueError("the 2 user_ids must be different users")
        return value

    @field_validator("languages")
    @classmethod
    def non_empty_supported_languages(cls, value: list[str]) -> list[str]:
        # SPEC 9: empty languages -> 422. We also reject codes outside the
        # supported list, which otherwise would KeyError on the vote-floor
        # lookup deep in the deck builder (a 500) instead of a clean 422 here.
        if not value:
            raise ValueError("languages must not be empty")
        unknown = [code for code in value if code not in SUPPORTED_LANGUAGES]
        if unknown:
            raise ValueError(f"unsupported language codes: {unknown}")
        return value

    @model_validator(mode="after")
    def at_least_one_filter(self) -> "SessionCreate":
        # SPEC 9, broadened: a session once required a genre; now it may be built
        # from genres, keywords, or both -- but not neither, since discovery would
        # have nothing to narrow on. Checked here (not in a field validator)
        # because the rule spans two fields.
        if not self.genre_ids and not self.keyword_ids:
            raise ValueError("pick at least one genre or keyword")
        return self


class DeckFilm(BaseModel):
    """One film in a deck, served inline with its stored position (SPEC 7).

    from_attributes lets us build this straight from a (SessionDeck, Movie) pair
    read out of the ORM, without copying fields by hand everywhere.
    """

    model_config = {"from_attributes": True}

    position: int
    tmdb_id: int
    title: str
    original_language: str
    release_date: date | None
    overview: str
    poster_path: str | None
    vote_average: float
    vote_count: int


class SessionResponse(BaseModel):
    """Response of POST /sessions: the session id, its frozen deck, and an
    optional warning used when discover matched nothing (SPEC 9)."""

    session_id: int
    deck: list[DeckFilm]
    warning: str | None = None


class DeckResponse(BaseModel):
    """Response of GET /sessions/{id}/deck."""

    session_id: int
    deck: list[DeckFilm]


class UserCreate(BaseModel):
    """Body of POST /users. name is trimmed, lowercased, and must be non-empty."""

    name: str

    @field_validator("name")
    @classmethod
    def normalise_name(cls, value: str) -> str:
        # Normalise before it ever reaches the router: strip surrounding spaces,
        # then lowercase. The router looks a user up by name and inserts by the
        # same value, so normalising here (one place) makes "Kashish", "kashish"
        # and "  KASHISH " all resolve to the single stored user "kashish".
        # Without this, users.name is UNIQUE but case-sensitive, so each casing
        # would be a different row. Trade-off: the stored name is always
        # lowercase, so we don't preserve the exact capitalisation the user typed.
        normalised = value.strip().lower()
        if not normalised:
            raise ValueError("name must not be empty")
        return normalised


class UserResponse(BaseModel):
    """A user, as returned by POST /users."""

    model_config = {"from_attributes": True}

    id: int
    name: str


class LanguageOption(BaseModel):
    """One selectable language (SPEC 2), shaped for a multi-select UI."""

    code: str
    name: str


class GenreOption(BaseModel):
    """One TMDB movie genre (SPEC 7), shaped for a multi-select UI."""

    id: int
    name: str


class KeywordOption(BaseModel):
    """One TMDB keyword match for the setup keyword search, {id, name}."""

    id: int
    name: str


class KeywordFilm(BaseModel):
    """A film in the non-destructive "browse by keyword" list. A summary only --
    not a deck entry, so it has no position and no lazy detail fetch."""

    tmdb_id: int
    title: str
    original_language: str
    release_date: date | None
    overview: str
    poster_path: str | None
    vote_average: float
    vote_count: int


class FilmDetail(BaseModel):
    """Response of GET /sessions/{id}/films/{tmdb_id}: a deck film plus the lazily
    fetched runtime and keywords. runtime stays null if TMDB has no runtime for
    the film; keywords are {id, name} so the UI can browse related films by id."""

    tmdb_id: int
    title: str
    original_language: str
    release_date: date | None
    overview: str
    poster_path: str | None
    vote_average: float
    vote_count: int
    runtime: int | None
    keywords: list[KeywordOption]
    # YouTube video key for a trailer, or null if TMDB has none. The UI builds a
    # youtube.com/watch?v=<key> link only when this is present.
    trailer_key: str | None = None


class SwipeCreate(BaseModel):
    """Body of POST /sessions/{id}/swipes."""

    user_id: int
    tmdb_id: int
    decision: str

    @field_validator("decision")
    @classmethod
    def decision_is_like_or_pass(cls, value: str) -> str:
        # SPEC 9: a decision other than 'like' or 'pass' is a 422. Rejecting it
        # here (not just at the DB CHECK constraint) gives a clear message and
        # never reaches the database with a bad value.
        if value not in ("like", "pass"):
            raise ValueError("decision must be 'like' or 'pass'")
        return value


class SwipeResult(BaseModel):
    """Response of POST /sessions/{id}/swipes: whether that film is now a match
    (every user in the session currently likes it)."""

    matched: bool


class MatchFilm(BaseModel):
    """One matched film, served inline with a `watched` flag. Matches have no
    stored position -- their order is by recency of the match (SPEC 8) -- so
    unlike DeckFilm there is no position field."""

    tmdb_id: int
    title: str
    original_language: str
    release_date: date | None
    overview: str
    poster_path: str | None
    vote_average: float
    vote_count: int
    watched: bool


class MatchesResponse(BaseModel):
    """Response of GET /sessions/{id}/matches, newest match first."""

    session_id: int
    matches: list[MatchFilm]


class WatchedResult(BaseModel):
    """Response of POST /sessions/{id}/matches/{tmdb_id}/watched."""

    session_id: int
    tmdb_id: int
    watched_at: datetime
