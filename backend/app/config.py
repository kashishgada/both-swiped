from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from backend/.env (and the environment)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # PostgreSQL connection string. The default matches docker-compose.yml so that
    # the test suite runs from a clean clone without a .env file present.
    database_url: str = (
        "postgresql+psycopg://both_swiped:both_swiped@localhost:5432/both_swiped"
    )


settings = Settings()
