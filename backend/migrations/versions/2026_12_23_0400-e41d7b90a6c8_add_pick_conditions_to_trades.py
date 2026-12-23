"""add pick conditions to trades

Revision ID: e41d7b90a6c8
Revises: c27a4e8f1b63
Create Date: 2026-12-23 04:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e41d7b90a6c8'
down_revision: Union[str, Sequence[str], None] = 'c27a4e8f1b63'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('trade_assets', sa.Column('protected_top', sa.Integer(), nullable=True))
    op.add_column('trade_assets', sa.Column('swap_pick_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f('fk_trade_assets_swap_pick_id_draft_picks'), 'trade_assets', 'draft_picks', ['swap_pick_id'], ['pick_id']
    )
    op.add_column('trade_assets', sa.Column('pair_pick_id', sa.Integer(), nullable=True))
    op.add_column('trade_assets', sa.Column('pair_better', sa.Boolean(), nullable=True))
    op.create_foreign_key(
        op.f('fk_trade_assets_pair_pick_id_draft_picks'), 'trade_assets', 'draft_picks', ['pair_pick_id'], ['pick_id']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('fk_trade_assets_pair_pick_id_draft_picks'), 'trade_assets', type_='foreignkey')
    op.drop_column('trade_assets', 'pair_better')
    op.drop_column('trade_assets', 'pair_pick_id')
    op.drop_constraint(op.f('fk_trade_assets_swap_pick_id_draft_picks'), 'trade_assets', type_='foreignkey')
    op.drop_column('trade_assets', 'swap_pick_id')
    op.drop_column('trade_assets', 'protected_top')
