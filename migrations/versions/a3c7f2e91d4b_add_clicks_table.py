"""add clicks table

Revision ID: a3c7f2e91d4b
Revises: f1180357e72c
Create Date: 2026-11-29 17:50:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3c7f2e91d4b"
down_revision: Union[str, None] = "f1180357e72c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "clicks",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "url_id",
            sa.String(),
            sa.ForeignKey("urls.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("referrer", sa.String(2048), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("clicks")
