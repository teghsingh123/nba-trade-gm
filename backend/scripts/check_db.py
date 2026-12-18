"""Smoke test: can Python reach Postgres?

Run from the backend folder:  uv run python -m scripts.check_db
"""

from sqlalchemy import text

from app.db import engine


def main() -> None:
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version()")).scalar_one()
        tables = conn.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' ORDER BY table_name"
            )
        ).scalars().all()
    print("Connected!", version.split(",")[0])
    print("Tables:", tables or "(none yet)")


if __name__ == "__main__":
    main()
