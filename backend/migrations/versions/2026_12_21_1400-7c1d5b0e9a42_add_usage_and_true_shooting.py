"""add usage and true shooting to player season stats

Existing rows get 0 for both: run scripts.load_stats after this to fill them in.

Revision ID: 7c1d5b0e9a42
Revises: 24c547a55576
Create Date: 2026-12-21 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7c1d5b0e9a42'
down_revision: Union[str, Sequence[str], None] = '24c547a55576'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    for name in ('usage', 'true_shooting'):
        # A NOT NULL column needs a value for the rows already there: use a
        # default while adding it, then drop the default again.
        op.add_column('player_season_stats', sa.Column(name, sa.Double(), nullable=False, server_default='0'))
        op.alter_column('player_season_stats', name, server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('player_season_stats', 'true_shooting')
    op.drop_column('player_season_stats', 'usage')
