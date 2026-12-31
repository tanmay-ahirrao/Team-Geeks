"""Add deadline_overridden and deadline_override_flagged to grievance_tasks (Track T6)

Revision ID: f4e2b6c9d104
Revises: f4d1a5e8c203
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4e2b6c9d104'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4d1a5e8c203'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievance_tasks")}
    if "deadline_overridden" not in cols:
        op.add_column("grievance_tasks", sa.Column("deadline_overridden", sa.Boolean(), nullable=False, server_default="0"))
    if "deadline_override_flagged" not in cols:
        op.add_column("grievance_tasks", sa.Column("deadline_override_flagged", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievance_tasks")}
    if "deadline_override_flagged" in cols:
        op.drop_column("grievance_tasks", "deadline_override_flagged")
    if "deadline_overridden" in cols:
        op.drop_column("grievance_tasks", "deadline_overridden")
