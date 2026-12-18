"""add tanking retooling all_in directions

Revision ID: bc46086e6b9c
Revises: 9962f5e6b04b
Create Date: 2026-12-18 15:19:39.411526

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bc46086e6b9c'
down_revision: Union[str, Sequence[str], None] = '9962f5e6b04b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE team_direction ADD VALUE 'tanking'")
    op.execute("ALTER TYPE team_direction ADD VALUE 'retooling'")
    op.execute("ALTER TYPE team_direction ADD VALUE 'all_in'")


def downgrade() -> None:
    """Downgrade schema."""
    #Postgres can't remove a value from an enum type.
    # in place is harmless; no column requires it to exist.
    pass
