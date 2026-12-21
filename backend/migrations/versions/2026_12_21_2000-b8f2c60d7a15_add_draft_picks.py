"""add draft picks

Run scripts.load_picks after this to fill the table.

Revision ID: b8f2c60d7a15
Revises: 3e8a90d4c1b7
Create Date: 2026-12-21 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8f2c60d7a15'
down_revision: Union[str, Sequence[str], None] = '3e8a90d4c1b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'draft_picks',
        sa.Column('pick_id', sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column('draft_year', sa.Integer(), nullable=False),
        sa.Column('round', sa.Integer(), nullable=False),
        sa.Column('original_team_id', sa.Integer(), nullable=False),
        sa.Column('owner_team_id', sa.Integer(), nullable=False),
        sa.Column('terms', sa.Enum('clean', 'protected', 'swap', 'conditional', name='pick_terms'), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.CheckConstraint('round IN (1, 2)', name=op.f('ck_draft_picks_round_is_1_or_2')),
        sa.ForeignKeyConstraint(['original_team_id'], ['teams.nba_team_id'], name=op.f('fk_draft_picks_original_team_id_teams')),
        sa.ForeignKeyConstraint(['owner_team_id'], ['teams.nba_team_id'], name=op.f('fk_draft_picks_owner_team_id_teams')),
        sa.PrimaryKeyConstraint('pick_id', name=op.f('pk_draft_picks')),
        sa.UniqueConstraint('draft_year', 'round', 'original_team_id', name=op.f('uq_draft_picks_draft_year_round_original_team_id')),
    )
    op.create_index(op.f('ix_draft_picks_owner_team_id'), 'draft_picks', ['owner_team_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('draft_picks')
    sa.Enum(name='pick_terms').drop(op.get_bind())
