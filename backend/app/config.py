"""App settings, read from environment variables or the .env file at the repo root.

pydantic-settings matches each field to an env var with the same name
(case-insensitive), so `database_url` reads DATABASE_URL. If it's missing,
the app fails at startup with a clear error instead of halfway through a request.
"""

import secrets
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, url: str) -> str:
        """Hosts like Neon give out postgresql://..., but SQLAlchemy needs to be told
        which driver to use: postgresql+psycopg://..."""
        return url.strip().replace("postgresql://", "postgresql+psycopg://", 1)

    # The AI GM (see app/ai_gm.py). Credentials: on your own machine, sign in
    # once with `ant auth login` and no key is needed; on a server, set
    # ANTHROPIC_API_KEY. With neither, or with ai_gm_enabled off, trades are
    # explained with a plain template instead of Claude.
    ai_gm_enabled: bool = True
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-haiku-5-5"
    ai_daily_limit: int = 50  # for the whole site
    ai_visitor_limit: int = 10  # for each visitor; people on the same wifi can share one

    # Scrambles visitors' IP addresses (see app/ai_limit.py). Left out, it's random and
    # changes on every restart, which also restarts the visitor counts. Set it on a server.
    visitor_secret: str = Field(default_factory=secrets.token_hex)

    # A host like Render passes requests on, so they all seem to come from the host. It
    # puts the visitor's IP in a header instead: name that header here. Leave it out
    # otherwise, because anyone could send a made-up one.
    client_ip_header: str | None = None

    # Web pages allowed to call this API from a browser (CORS). The default is
    # the Vite dev server; add the real site's address when you deploy.
    # In .env, write it as a JSON list: FRONTEND_ORIGINS=["https://example.com"]
    frontend_origins: list[str] = ["http://localhost:5173"]


settings = Settings() # type: ignore
