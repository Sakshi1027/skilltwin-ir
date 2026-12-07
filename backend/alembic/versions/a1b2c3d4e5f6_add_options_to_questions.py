"""add options to questions

Revision ID: a1b2c3d4e5f6
Revises: 328611a79ab0
Create Date: 2026-09-30 11:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '328611a79ab0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add `options` column as JSON (nullable) to questions table.
    # MCQ questions store a list of option strings; short_answer questions leave it NULL.
    op.add_column(
        'questions',
        sa.Column('options', sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('questions', 'options')
