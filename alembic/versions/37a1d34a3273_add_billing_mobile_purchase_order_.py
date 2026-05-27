"""add_billing_mobile_purchase_order_required

Revision ID: 37a1d34a3273
Revises:
Create Date: 2026-05-27 12:19:41.719226

Adds two new columns to the institutions table:
  - billing_mobile          VARCHAR(15)  nullable
  - purchase_order_required BOOLEAN      default false

Legacy tables that exist in the DB but are no longer in the current model
(schools, teachers, students, classrooms, quizzes, …) are intentionally left
untouched — they will be handled in a separate clean-up migration.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '37a1d34a3273'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'institutions',
        sa.Column('billing_mobile', sa.String(length=15), nullable=True),
    )
    op.add_column(
        'institutions',
        sa.Column(
            'purchase_order_required',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('false'),   # safe default for existing rows
        ),
    )


def downgrade() -> None:
    op.drop_column('institutions', 'purchase_order_required')
    op.drop_column('institutions', 'billing_mobile')
