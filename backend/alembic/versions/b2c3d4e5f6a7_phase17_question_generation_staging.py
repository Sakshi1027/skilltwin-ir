"""phase17_question_generation_staging

Revision ID: b2c3d4e5f6a7
Revises: 09ed1bae1503
Create Date: 2026-11-30 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = '09ed1bae1503'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add staging table and question provenance/hash columns."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    q_cols = {c['name'] for c in inspector.get_columns('questions')}
    if 'source' not in q_cols:
        op.add_column('questions', sa.Column('source', sa.String(), nullable=True, server_default='manual_seed'))
    if 'content_hash' not in q_cols:
        op.add_column('questions', sa.Column('content_hash', sa.String(), nullable=True))
        op.create_index('ix_questions_content_hash', 'questions', ['content_hash'])
    if 'generation_metadata' not in q_cols:
        op.add_column('questions', sa.Column('generation_metadata', sa.JSON(), nullable=True))

    cq_cols = {c['name'] for c in inspector.get_columns('coding_questions')}
    if 'source' not in cq_cols:
        op.add_column('coding_questions', sa.Column('source', sa.String(length=64), nullable=True, server_default='manual_seed'))
    if 'content_hash' not in cq_cols:
        op.add_column('coding_questions', sa.Column('content_hash', sa.String(length=64), nullable=True))
        op.create_index('ix_coding_questions_content_hash', 'coding_questions', ['content_hash'])
    if 'generation_metadata' not in cq_cols:
        op.add_column('coding_questions', sa.Column('generation_metadata', sa.JSON(), nullable=True))

    if not inspector.has_table('generated_question_drafts'):
        op.create_table(
            'generated_question_drafts',
            sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
            sa.Column('target_table', sa.String(length=32), nullable=False),
            sa.Column('skill_ids', sa.JSON(), nullable=False),
            sa.Column('question_type', sa.String(length=64), nullable=False),
            sa.Column('question_subtype', sa.String(length=64), nullable=False),
            sa.Column('difficulty', sa.String(length=32), nullable=False),
            sa.Column('payload', sa.JSON(), nullable=False),
            sa.Column('content_hash', sa.String(length=64), nullable=False),
            sa.Column('source', sa.String(length=64), nullable=False),
            sa.Column('provider', sa.String(length=64), nullable=True),
            sa.Column('model', sa.String(length=128), nullable=True),
            sa.Column('validation_status', sa.String(length=32), nullable=False),
            sa.Column('validation_errors', sa.JSON(), nullable=False),
            sa.Column('sandbox_verified', sa.Boolean(), nullable=False, server_default=sa.text('false')),
            sa.Column('promoted_question_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column('promoted_at', sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index('ix_generated_question_drafts_id', 'generated_question_drafts', ['id'])
        op.create_index('ix_generated_question_drafts_content_hash', 'generated_question_drafts', ['content_hash'])
        op.create_index('ix_generated_question_drafts_validation_status', 'generated_question_drafts', ['validation_status'])


def downgrade() -> None:
    """Revert staging table and provenance columns."""
    op.drop_index('ix_generated_question_drafts_validation_status', table_name='generated_question_drafts')
    op.drop_index('ix_generated_question_drafts_content_hash', table_name='generated_question_drafts')
    op.drop_index('ix_generated_question_drafts_id', table_name='generated_question_drafts')
    op.drop_table('generated_question_drafts')

    op.drop_column('coding_questions', 'generation_metadata')
    op.drop_index('ix_coding_questions_content_hash', table_name='coding_questions')
    op.drop_column('coding_questions', 'content_hash')
    op.drop_column('coding_questions', 'source')

    op.drop_column('questions', 'generation_metadata')
    op.drop_index('ix_questions_content_hash', table_name='questions')
    op.drop_column('questions', 'content_hash')
    op.drop_column('questions', 'source')
