"""Phase 11 — Add reassessment_attempts table

Revision ID: h1i2j3k4l5m6
Revises: g1h2i3j4k5l6
Create Date: 2026-11-28 14:00:00

Changes:
  reassessment_attempts table:
    + id                          INTEGER PRIMARY KEY
    + user_id                     INTEGER NOT NULL, FK users.id ON DELETE CASCADE
    + remediation_plan_id         INTEGER NOT NULL, FK remediation_plans.id ON DELETE CASCADE
    + assessment_session_id       INTEGER NOT NULL, FK assessment_sessions.id ON DELETE CASCADE
    + target_skill_id             INTEGER NOT NULL, FK skills.id ON DELETE CASCADE
    + attempt_number              INTEGER NOT NULL DEFAULT 1
    + baseline_snapshot           JSON NOT NULL
    + status                      VARCHAR NOT NULL DEFAULT 'IN_PROGRESS'
    + overall_comparison_status   VARCHAR NOT NULL DEFAULT 'PENDING'
    + results_summary             JSON NULL
    + created_at                  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    + completed_at                TIMESTAMP WITH TIME ZONE NULL
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = 'h1i2j3k4l5m6'
down_revision: Union[str, Sequence[str], None] = 'g1h2i3j4k5l6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'reassessment_attempts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('remediation_plan_id', sa.Integer(), nullable=False),
        sa.Column('assessment_session_id', sa.Integer(), nullable=False),
        sa.Column('target_skill_id', sa.Integer(), nullable=False),
        sa.Column('attempt_number', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('baseline_snapshot', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='IN_PROGRESS'),
        sa.Column('overall_comparison_status', sa.String(), nullable=False, server_default='PENDING'),
        sa.Column('results_summary', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['assessment_session_id'], ['assessment_sessions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['remediation_plan_id'], ['remediation_plans.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['target_skill_id'], ['skills.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_reassessment_attempts_id'), 'reassessment_attempts', ['id'], unique=False)
    op.create_index(op.f('ix_reassessment_attempts_user_id'), 'reassessment_attempts', ['user_id'], unique=False)
    op.create_index(op.f('ix_reassessment_attempts_remediation_plan_id'), 'reassessment_attempts', ['remediation_plan_id'], unique=False)
    op.create_index(op.f('ix_reassessment_attempts_assessment_session_id'), 'reassessment_attempts', ['assessment_session_id'], unique=False)
    op.create_index(op.f('ix_reassessment_attempts_target_skill_id'), 'reassessment_attempts', ['target_skill_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_reassessment_attempts_target_skill_id'), table_name='reassessment_attempts')
    op.drop_index(op.f('ix_reassessment_attempts_assessment_session_id'), table_name='reassessment_attempts')
    op.drop_index(op.f('ix_reassessment_attempts_remediation_plan_id'), table_name='reassessment_attempts')
    op.drop_index(op.f('ix_reassessment_attempts_user_id'), table_name='reassessment_attempts')
    op.drop_index(op.f('ix_reassessment_attempts_id'), table_name='reassessment_attempts')
    op.drop_table('reassessment_attempts')
