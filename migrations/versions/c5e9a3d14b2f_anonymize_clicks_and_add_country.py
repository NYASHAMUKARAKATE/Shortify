"""anonymize clicks and add country

Revision ID: c5e9a3d14b2f
Revises: b4d8e1f02a9c
Create Date: 2026-12-10 01:41:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5e9a3d14b2f"
down_revision: Union[str, None] = "b4d8e1f02a9c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("clicks", "ip_address")
    op.add_column("clicks", sa.Column("ip_hash", sa.String(64), nullable=True))
    op.add_column("clicks", sa.Column("country", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("clicks", "country")
    op.drop_column("clicks", "ip_hash")
    op.add_column("clicks", sa.Column("ip_address", sa.String(45), nullable=True))
