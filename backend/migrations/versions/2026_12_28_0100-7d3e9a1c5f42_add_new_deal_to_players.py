"""add new deal to players

Revision ID: 7d3e9a1c5f42
Revises: 5b8c2f7d1e34
Create Date: 2026-12-28 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7d3e9a1c5f42'
down_revision: Union[str, Sequence[str], None] = '5b8c2f7d1e34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('players', sa.Column('new_deal', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('players', 'new_deal')
