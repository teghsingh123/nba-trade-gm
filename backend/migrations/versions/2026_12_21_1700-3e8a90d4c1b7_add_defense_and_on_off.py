"""add defense and on/off stats to player season stats

All four can be NULL (not measured). Run scripts.load_stats after this to fill them in.

Revision ID: 3e8a90d4c1b7
Revises: 7c1d5b0e9a42
Create Date: 2026-12-21 17:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3e8a90d4c1b7'
down_revision: Union[str, Sequence[str], None] = '7c1d5b0e9a42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = ('deflections', 'shot_defense', 'on_off_defense', 'on_off_offense')


def upgrade() -> None:
    """Upgrade schema."""
    for name in COLUMNS:
        op.add_column('player_season_stats', sa.Column(name, sa.Double(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for name in reversed(COLUMNS):
        op.drop_column('player_season_stats', name)
