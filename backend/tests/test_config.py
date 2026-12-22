import pytest

from app.config import Settings


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://me:pw@host/db?sslmode=require",  # what Neon gives you
        "postgresql+psycopg://me:pw@host/db?sslmode=require",  # already right
        "postgresql://me:pw@host/db?sslmode=require\n",  # copied with a line break
    ],
)
def test_database_url_uses_psycopg(url):
    settings = Settings(_env_file=None, database_url=url)
    assert settings.database_url == "postgresql+psycopg://me:pw@host/db?sslmode=require"
