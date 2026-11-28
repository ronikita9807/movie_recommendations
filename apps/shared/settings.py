from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "movies/core/service/data"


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
    # Directory with movies_dataset.csv and GoogleNews-vectors-negative300.bin
    movies_data_dir: Path = _DEFAULT_DATA_DIR

    @property
    def movies_csv_path(self) -> Path:
        return self.movies_data_dir / "movies_dataset.csv"

    @property
    def word2vec_path(self) -> Path:
        return self.movies_data_dir / "GoogleNews-vectors-negative300.bin"


# Required fields are read from the environment / .env by BaseSettings;
# pyright does not model that and expects them as constructor arguments.


def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]


def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()  # pyright: ignore[reportCallIssue]
