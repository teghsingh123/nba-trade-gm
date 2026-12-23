"""add player joined_on

Revision ID: 9b3f1c7e5d20
Revises: 50a25e5aea59
Create Date: 2026-12-23 02:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9b3f1c7e5d20'
down_revision: Union[str, Sequence[str], None] = '50a25e5aea59'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('players', sa.Column('joined_on', sa.Date(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('players', 'joined_on')
