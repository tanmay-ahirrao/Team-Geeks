"""Add escalation levels and timers to grievances (Track T8 / Ext 7)

Revision ID: f4f8d2a3c106
Revises: f4f3c7d1e205
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4f8d2a3c106'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4f3c7d1e205'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievances")}
    if "owner_level" not in cols:
        op.add_column("grievances", sa.Column("owner_level", sa.String(20), nullable=False, server_default="OFFICER"))
    if "escalation_due_at" not in cols:
        op.add_column("grievances", sa.Column("escalation_due_at", sa.DateTime(), nullable=True))
    if "human_intervention_required" not in cols:
        op.add_column("grievances", sa.Column("human_intervention_required", sa.Boolean(), nullable=False, server_default="0"))
    if "processed_escalation_triggers_json" not in cols:
        op.add_column("grievances", sa.Column("processed_escalation_triggers_json", sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievances")}
    for col in ("processed_escalation_triggers_json", "human_intervention_required", "escalation_due_at", "owner_level"):
        if col in cols:
            op.drop_column("grievances", col)
