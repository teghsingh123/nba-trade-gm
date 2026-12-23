"""add dead money and guarantees

Revision ID: c27a4e8f1b63
Revises: 9b3f1c7e5d20
Create Date: 2026-12-23 03:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c27a4e8f1b63'
down_revision: Union[str, Sequence[str], None] = '9b3f1c7e5d20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('teams', sa.Column('dead_money', sa.BigInteger(), server_default='0', nullable=False))
    op.add_column('contracts', sa.Column('guaranteed', sa.BigInteger(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('contracts', 'guaranteed')
    op.drop_column('teams', 'dead_money')
