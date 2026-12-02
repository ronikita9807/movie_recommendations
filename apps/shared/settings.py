from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "movies/core/service/data"
_DEFAULT_MODELS_DIR = Path.home() / ".cache" / "movies-recommendations" / "models"


class DatabaseSettings(BaseSettings):
    """What Alembic needs: only the database connection."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required, e.g. postgresql+psycopg2://user:password@localhost:5432/db
    database_url: str


class Settings(DatabaseSettings):
    """Application settings, read from environment variables and `.env`."""

    # Required: clients must send it in the X-API-Key header. Short or empty keys
    # are rejected at startup.
    api_key: Annotated[SecretStr, Field(min_length=16)]
    # Directory with movies_dataset.csv
    movies_data_dir: Path = _DEFAULT_DATA_DIR
    # TMDB "API Read Access Token" for the catalog import (CLI import-tmdb).
    # Optional: the API itself works without it.
    tmdb_api_token: SecretStr | None = None
    # Claude API key for importing lists from text. Optional: without it the
    # text is parsed line by line.
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    # Claude imports per user per 24 hours (cost); then line by line.
    llm_imports_per_day: Annotated[int, Field(ge=0)] = 5
    # Where the embedding model (~1.2 GB) is downloaded on first use; must be
    # writable and persistent, otherwise the model is downloaded again.
    models_cache_dir: Path = _DEFAULT_MODELS_DIR

    @property
    def movies_csv_path(self) -> Path:
        return self.movies_data_dir / "movies_dataset.csv"


# Required fields are read from the environment / .env by BaseSettings;
# pyright does not model that and expects them as constructor arguments.


class BotSettings(BaseSettings):
    """Telegram bot settings; the bot talks to the API over HTTP and does not
    need the database."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # From @BotFather. Required.
    telegram_bot_token: SecretStr
    # Inside Docker Compose: http://api:8000
    api_base_url: str = "http://localhost:8000"
    # Same key the API checks in X-API-Key.
    api_key: Annotated[SecretStr, Field(min_length=16)]
    # Who to ask for access; shown to users without an invite.
    admin_contact: str = "@ronikita"
    # Telegram ids of the admins, comma-separated: `ADMIN_TELEGRAM_IDS=123,456`.
    # Admins manage access from the bot (/invite, /users, /revoke).
    admin_telegram_ids: Annotated[frozenset[int], NoDecode] = frozenset()

    @field_validator("admin_telegram_ids", mode="before")
    @classmethod
    def _split_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return frozenset(int(part) for part in value.split(",") if part.strip())
        return value


def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]


def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()  # pyright: ignore[reportCallIssue]


def get_bot_settings() -> BotSettings:
    return BotSettings()  # pyright: ignore[reportCallIssue]
