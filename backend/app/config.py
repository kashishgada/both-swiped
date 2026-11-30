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
