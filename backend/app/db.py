"""Database connection setup.

- engine:       manages a pool of connections to Postgres.
- SessionLocal: makes "sessions", the unit you use to query and save rows.
- Base:         parent class for table models (see models.py).
"""

from sqlalchemy import MetaData, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# pool_pre_ping: test a connection before using it. The online database goes to sleep
# when nobody's using it, which drops connections we thought were still open.
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)

# Predictable names for indexes and constraints, e.g. "ix_players_nba_team_id".
# Alembic needs constraint names to later change or drop them, so we set the
# pattern once here instead of letting Postgres invent names.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    # Mapped[str] columns become Postgres TEXT instead of SQLAlchemy's
    # default, VARCHAR.
    type_annotation_map = {str: Text}
