"""Phase 7 — Add Bayesian Skill Twin fields

Revision ID: f1a2b3c4d5e6
Revises: 328611a79ab0
Create Date: 2026-11-28 10:00:00

Changes:
  skill_states:
    + alpha                   NUMERIC(10,4) NOT NULL DEFAULT 2.0
    + beta                    NUMERIC(10,4) NOT NULL DEFAULT 2.0
    + knowledge_estimate      NUMERIC(10,6) NOT NULL DEFAULT 0.5
    + uncertainty             NUMERIC(10,6) NOT NULL DEFAULT 0.144338  (sqrt(4/(4^2*5)) = sqrt(1/20))
    + observed_response_count INTEGER NOT NULL DEFAULT 0

  responses:
    + is_answered             BOOLEAN NOT NULL DEFAULT TRUE
      (False for explicitly skipped questions; prevents skipped → incorrect confusion)
    + skill_twin_processed    BOOLEAN NOT NULL DEFAULT FALSE
      (Idempotency guard: True after Skill Twin has processed this response)

Migration is safe on existing data:
  - Existing skill_state rows get the neutral prior (alpha=2, beta=2, K=0.5).
  - Existing response rows get is_answered=TRUE (they are real answers, not skips).
  - Existing response rows get skill_twin_processed=FALSE
    (a one-time backfill can recompute from them if desired; not done automatically).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = 'f1a2b3c4d5e6'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---- skill_states: Bayesian fields ----------------------------------------
    op.add_column('skill_states',
        sa.Column('alpha', sa.Numeric(precision=10, scale=4), nullable=False,
                  server_default='2.0'))
    op.add_column('skill_states',
        sa.Column('beta', sa.Numeric(precision=10, scale=4), nullable=False,
                  server_default='2.0'))
    op.add_column('skill_states',
        sa.Column('knowledge_estimate', sa.Numeric(precision=10, scale=6), nullable=False,
                  server_default='0.5'))
    # Initial uncertainty = sqrt((2*2)/((2+2)^2*(2+2+1))) = sqrt(4/(16*5)) = sqrt(0.05) ≈ 0.223607
    op.add_column('skill_states',
        sa.Column('uncertainty', sa.Numeric(precision=10, scale=6), nullable=False,
                  server_default='0.223607'))
    op.add_column('skill_states',
        sa.Column('observed_response_count', sa.Integer(), nullable=False,
                  server_default='0'))

    # ---- responses: answered flag + idempotency guard -------------------------
    op.add_column('responses',
        sa.Column('is_answered', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('responses',
        sa.Column('skill_twin_processed', sa.Boolean(), nullable=False, server_default='false'))

    # Index for fast idempotency/batch queries
    op.create_index('ix_responses_skill_twin_processed', 'responses',
                    ['skill_twin_processed'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_responses_skill_twin_processed', table_name='responses')
    op.drop_column('responses', 'skill_twin_processed')
    op.drop_column('responses', 'is_answered')
    op.drop_column('skill_states', 'observed_response_count')
    op.drop_column('skill_states', 'uncertainty')
    op.drop_column('skill_states', 'knowledge_estimate')
    op.drop_column('skill_states', 'beta')
    op.drop_column('skill_states', 'alpha')
