"""Add task_id to incident_members for task-level duplicate linking (Track T3)

Revision ID: f4c9e3a1b702
Revises: f4b8d1e2a901
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4c9e3a1b702'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4b8d1e2a901'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("incident_members")}
    if "task_id" in cols:
        return

    if bind.dialect.name == "sqlite":
        op.add_column("incident_members", sa.Column("task_id", sa.Integer(), nullable=True))
        op.create_index("ix_incident_members_task_id", "incident_members", ["task_id"])
    else:
        op.add_column("incident_members", sa.Column("task_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_incident_members_task_id", "incident_members", "grievance_tasks", ["task_id"], ["id"], ondelete="SET NULL"
        )
        op.create_index("ix_incident_members_task_id", "incident_members", ["task_id"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("incident_members")}
    if "task_id" not in cols:
        return

    if bind.dialect.name == "sqlite":
        op.drop_index("ix_incident_members_task_id", table_name="incident_members")
        op.drop_column("incident_members", "task_id")
    else:
        op.drop_index("ix_incident_members_task_id", table_name="incident_members")
        op.drop_constraint("fk_incident_members_task_id", "incident_members", type_="foreignkey")
        op.drop_column("incident_members", "task_id")
