"""add buying team direction

Revision ID: 9962f5e6b04b
Revises: 1f17ebf9ccd1
Create Date: 2026-12-18 15:02:56.372254

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9962f5e6b04b'
down_revision: Union[str, Sequence[str], None] = '1f17ebf9ccd1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE team_direction ADD VALUE 'buying'")


def downgrade() -> None:
    """Downgrade schema."""
    #Postgres can't remove a value from an enum type.
    # in place is harmless; no column requires it to exist.
    pass
