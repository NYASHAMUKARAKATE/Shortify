"""add expires_at to urls

Revision ID: b4d8e1f02a9c
Revises: a3c7f2e91d4b
Create Date: 2026-12-10 01:33:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4d8e1f02a9c"
down_revision: Union[str, None] = "a3c7f2e91d4b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "urls",
        sa.Column("expires_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("urls", "expires_at")
