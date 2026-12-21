"""add team records

Run scripts.load_standings after this to fill them in.

Revision ID: d71a5e2c9f48
Revises: c4d19e7b3f20
Create Date: 2026-12-21 23:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd71a5e2c9f48'
down_revision: Union[str, Sequence[str], None] = 'c4d19e7b3f20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('teams', sa.Column('wins', sa.Integer(), server_default='0', nullable=False))
    op.add_column('teams', sa.Column('losses', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('teams', 'losses')
    op.drop_column('teams', 'wins')
