"""Phase 10 — Add remediation_plans and remediation_activities tables

Revision ID: g1h2i3j4k5l6
Revises: e2f3a4b5c6d7
Create Date: 2026-11-28 13:00:00

Changes:
  remediation_plans table:
    + id                          INTEGER PRIMARY KEY
    + user_id                     INTEGER NOT NULL, FK users.id ON DELETE CASCADE
    + target_skill_id             INTEGER NOT NULL, FK skills.id ON DELETE CASCADE
    + status                      VARCHAR NOT NULL DEFAULT 'NOT_STARTED'
    + total_activities            INTEGER NOT NULL DEFAULT 0
    + completed_activities        INTEGER NOT NULL DEFAULT 0
    + estimated_duration_minutes  INTEGER NOT NULL DEFAULT 0
    + created_at                  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    + updated_at                  TIMESTAMP WITH TIME ZONE DEFAULT NOW()

  remediation_activities table:
    + id                          INTEGER PRIMARY KEY
    + plan_id                     INTEGER NOT NULL, FK remediation_plans.id ON DELETE CASCADE
    + skill_id                    INTEGER NOT NULL, FK skills.id ON DELETE CASCADE
    + activity_type               VARCHAR NOT NULL
    + title                       VARCHAR NOT NULL
    + topic                       VARCHAR NULL
    + description                 TEXT NULL
    + priority                    VARCHAR NOT NULL DEFAULT 'MEDIUM'
    + estimated_duration_minutes  INTEGER NOT NULL DEFAULT 15
    + status                      VARCHAR NOT NULL DEFAULT 'NOT_STARTED'
    + order_index                 INTEGER NOT NULL DEFAULT 0
    + question_id                 INTEGER NULL, FK questions.id ON DELETE SET NULL
    + started_at                  TIMESTAMP WITH TIME ZONE NULL
    + completed_at                TIMESTAMP WITH TIME ZONE NULL
    + created_at                  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = 'g1h2i3j4k5l6'
down_revision: Union[str, Sequence[str], None] = 'e2f3a4b5c6d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'remediation_plans',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('target_skill_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='NOT_STARTED'),
        sa.Column('total_activities', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('completed_activities', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('estimated_duration_minutes', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['target_skill_id'], ['skills.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_remediation_plans_id'), 'remediation_plans', ['id'], unique=False)
    op.create_index(op.f('ix_remediation_plans_user_id'), 'remediation_plans', ['user_id'], unique=False)
    op.create_index(op.f('ix_remediation_plans_target_skill_id'), 'remediation_plans', ['target_skill_id'], unique=False)

    op.create_table(
        'remediation_activities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('plan_id', sa.Integer(), nullable=False),
        sa.Column('skill_id', sa.Integer(), nullable=False),
        sa.Column('activity_type', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('topic', sa.String(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('priority', sa.String(), nullable=False, server_default='MEDIUM'),
        sa.Column('estimated_duration_minutes', sa.Integer(), nullable=False, server_default='15'),
        sa.Column('status', sa.String(), nullable=False, server_default='NOT_STARTED'),
        sa.Column('order_index', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('question_id', sa.Integer(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['plan_id'], ['remediation_plans.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['questions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_remediation_activities_id'), 'remediation_activities', ['id'], unique=False)
    op.create_index(op.f('ix_remediation_activities_plan_id'), 'remediation_activities', ['plan_id'], unique=False)
    op.create_index(op.f('ix_remediation_activities_skill_id'), 'remediation_activities', ['skill_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_remediation_activities_skill_id'), table_name='remediation_activities')
    op.drop_index(op.f('ix_remediation_activities_plan_id'), table_name='remediation_activities')
    op.drop_index(op.f('ix_remediation_activities_id'), table_name='remediation_activities')
    op.drop_table('remediation_activities')

    op.drop_index(op.f('ix_remediation_plans_target_skill_id'), table_name='remediation_plans')
    op.drop_index(op.f('ix_remediation_plans_user_id'), table_name='remediation_plans')
    op.drop_index(op.f('ix_remediation_plans_id'), table_name='remediation_plans')
    op.drop_table('remediation_plans')
