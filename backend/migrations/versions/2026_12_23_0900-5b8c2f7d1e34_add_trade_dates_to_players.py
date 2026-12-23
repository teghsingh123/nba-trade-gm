"""add trade dates to players

Revision ID: 5b8c2f7d1e34
Revises: e41d7b90a6c8
Create Date: 2026-12-23 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5b8c2f7d1e34'
down_revision: Union[str, Sequence[str], None] = 'e41d7b90a6c8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('players', sa.Column('banned_until', sa.Date(), nullable=True))
    op.add_column('players', sa.Column('alone_until', sa.Date(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('players', 'alone_until')
    op.drop_column('players', 'banned_until')
