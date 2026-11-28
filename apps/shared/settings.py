from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "movies/core/service/data"


class Settings(BaseSettings):
    """Application settings, read from environment variables and `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required, e.g. postgresql+psycopg2://user:password@localhost:5432/db
    database_url: str
    # Directory with movies_dataset.csv and GoogleNews-vectors-negative300.bin
    movies_data_dir: Path = _DEFAULT_DATA_DIR

    @property
    def movies_csv_path(self) -> Path:
        return self.movies_data_dir / "movies_dataset.csv"

    @property
    def word2vec_path(self) -> Path:
        return self.movies_data_dir / "GoogleNews-vectors-negative300.bin"


def get_settings() -> Settings:
    # Required fields are read from the environment / .env by BaseSettings;
    # pyright does not model that and expects them as constructor arguments.
    return Settings()  # pyright: ignore[reportCallIssue]
