"""Add last_run to miner_action_hooks

Revision ID: j0e1f2a3b4c5
Revises: i9d0e1f2a3b4
Create Date: 2026-12-16 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "j0e1f2a3b4c5"
down_revision: Union[str, None] = "i9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("miner_action_hooks") as batch_op:
        batch_op.add_column(sa.Column("last_run", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("miner_action_hooks") as batch_op:
        batch_op.drop_column("last_run")
