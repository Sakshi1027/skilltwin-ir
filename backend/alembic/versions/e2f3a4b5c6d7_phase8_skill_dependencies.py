"""Phase 8 — Add skill_dependencies table for Directed Skill Dependency Graph

Revision ID: e2f3a4b5c6d7
Revises: f1a2b3c4d5e6
Create Date: 2026-11-28 11:00:00

Changes:
  skill_dependencies table:
    + id                      INTEGER PRIMARY KEY
    + prerequisite_skill_id   INTEGER NOT NULL, FK skills.id ON DELETE CASCADE
    + dependent_skill_id      INTEGER NOT NULL, FK skills.id ON DELETE CASCADE
    + relationship_type       VARCHAR NOT NULL DEFAULT 'prerequisite'
    + importance              FLOAT NOT NULL DEFAULT 1.0
    + description             VARCHAR NULL
    + created_at              TIMESTAMP WITH TIME ZONE DEFAULT NOW()

  Constraints:
    + UniqueConstraint on (prerequisite_skill_id, dependent_skill_id)
    + CheckConstraint prerequisite_skill_id != dependent_skill_id
    + CheckConstraint importance >= 0.0 AND importance <= 5.0
    + Index on prerequisite_skill_id
    + Index on dependent_skill_id
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = 'e2f3a4b5c6d7'
down_revision: Union[str, Sequence[str], None] = 'f1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'skill_dependencies',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('prerequisite_skill_id', sa.Integer(), nullable=False),
        sa.Column('dependent_skill_id', sa.Integer(), nullable=False),
        sa.Column('relationship_type', sa.String(), nullable=False, server_default='prerequisite'),
        sa.Column('importance', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['dependent_skill_id'], ['skills.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['prerequisite_skill_id'], ['skills.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('prerequisite_skill_id', 'dependent_skill_id', name='uq_skill_dependency'),
        sa.CheckConstraint('prerequisite_skill_id != dependent_skill_id', name='ck_no_self_dependency'),
        sa.CheckConstraint('importance >= 0.0 AND importance <= 5.0', name='ck_importance_range'),
    )
    op.create_index(op.f('ix_skill_dependencies_id'), 'skill_dependencies', ['id'], unique=False)
    op.create_index(op.f('ix_skill_dependencies_prerequisite_skill_id'), 'skill_dependencies', ['prerequisite_skill_id'], unique=False)
    op.create_index(op.f('ix_skill_dependencies_dependent_skill_id'), 'skill_dependencies', ['dependent_skill_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_skill_dependencies_dependent_skill_id'), table_name='skill_dependencies')
    op.drop_index(op.f('ix_skill_dependencies_prerequisite_skill_id'), table_name='skill_dependencies')
    op.drop_index(op.f('ix_skill_dependencies_id'), table_name='skill_dependencies')
    op.drop_table('skill_dependencies')
