"""App settings, read from environment variables or the .env file at the repo root.

pydantic-settings matches each field to an env var with the same name
(case-insensitive), so `database_url` reads DATABASE_URL. If it's missing,
the app fails at startup with a clear error instead of halfway through a request.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str


settings = Settings()
