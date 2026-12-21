"""add ranked picks ("least favorable of BOS, MIL and POR")

Run scripts.load_picks after this to refill the table.

Revision ID: c4d19e7b3f20
Revises: b8f2c60d7a15
Create Date: 2026-12-21 22:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c4d19e7b3f20'
down_revision: Union[str, Sequence[str], None] = 'b8f2c60d7a15'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('draft_picks', sa.Column('pool_team_ids', postgresql.ARRAY(sa.Integer()), nullable=True))
    op.add_column('draft_picks', sa.Column('pool_rank', sa.Integer(), nullable=True))
    op.alter_column('draft_picks', 'original_team_id', existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        op.f('ck_draft_picks_one_team_or_a_ranked_pool'),
        'draft_picks',
        '(original_team_id IS NULL) = (pool_rank IS NOT NULL) AND (pool_rank IS NULL) = (pool_team_ids IS NULL)',
    )


def downgrade() -> None:
    """Downgrade schema. Ranked picks have no single original team, so they are removed."""
    op.execute('DELETE FROM draft_picks WHERE pool_rank IS NOT NULL')
    op.drop_constraint(op.f('ck_draft_picks_one_team_or_a_ranked_pool'), 'draft_picks', type_='check')
    op.alter_column('draft_picks', 'original_team_id', existing_type=sa.Integer(), nullable=False)
    op.drop_column('draft_picks', 'pool_rank')
    op.drop_column('draft_picks', 'pool_team_ids')
