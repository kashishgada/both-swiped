from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from backend/.env (and the environment)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # PostgreSQL connection string. The default matches docker-compose.yml so that
    # the test suite runs from a clean clone without a .env file present.
    database_url: str = (
        "postgresql+psycopg://both_swiped:both_swiped@localhost:5432/both_swiped"
    )

    # TMDB API. The base URL is fixed and the same for everyone, so it gets a
    # default. The token is a per-developer secret read from backend/.env and has
    # NO default on purpose: a missing token must stop the app at startup rather
    # than blow up later on the first API call (SPEC section 9). Pydantic enforces
    # this by refusing to build Settings() when the field is absent.
    tmdb_base_url: str = "https://api.themoviedb.org/3"
    tmdb_api_token: str


settings = Settings()


# ---------------------------------------------------------------------------
# Static reference data (SPEC sections 2 and 3)
#
# These are NOT environment settings -- they are fixed domain facts that are the
# same for every deployment, so they live as module constants rather than on the
# env-loaded Settings object above.
# ---------------------------------------------------------------------------

# SPEC 2: the fixed list of languages the app supports, ISO 639-1 code -> English
# name. Exposed by the API (GET /languages) and used to validate session filters.
# TMDB accepts only ONE with_original_language per query, so a multi-language
# selection is issued as one discover call per code and pooled (see the deck
# builder). Order is the SPEC's own order, preserved for a stable UI.
SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "ko": "Korean",
    "de": "German",
    "gu": "Gujarati",
    "mr": "Marathi",
    "ta": "Tamil",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada",
    "bn": "Bengali",
    "pa": "Punjabi",
    "ja": "Japanese",
    "es": "Spanish",
    "fr": "French",
}

# SPEC 3: per-language minimum vote_count. Regional cinema never reaches the
# thresholds that make sense for English, so a flat floor would erase it. The M1
# calibration script (scripts/calibrate_votes.py) confirmed these provisional
# values are sound, so they stand as the real floors. Keyed by the same ISO
# 639-1 codes as SUPPORTED_LANGUAGES; every supported language has an entry.
VOTE_COUNT_FLOORS: dict[str, int] = {
    "en": 100,
    "ja": 50,
    "ko": 50,
    "es": 50,
    "fr": 50,
    "hi": 25,
    "de": 25,
    "ta": 10,
    "te": 10,
    "ml": 10,
    "kn": 5,
    "bn": 5,
    "mr": 5,
    "pa": 0,
    "gu": 0,
}
