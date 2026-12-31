"""complaint tasks and task history; backfill one task per complaint

Revision ID: f4a7c2e19b63
Revises: f11a7c2e9d04
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4a7c2e19b63'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f11a7c2e9d04'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The app's startup create_all may already have made the tables; the backfill below still has to run.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "grievance_tasks" not in existing:
        op.create_table(
            "grievance_tasks",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("reference_no", sa.String(50),
                      sa.ForeignKey("grievances.reference_no", ondelete="CASCADE"), nullable=False),
            sa.Column("category_id", sa.String(50), nullable=False),
            sa.Column("department_id", sa.String(50), nullable=True),
            sa.Column("assignee", sa.String(150), nullable=True),
            sa.Column("status", sa.String(50), nullable=False),
            sa.Column("due_date", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("reference_no", "category_id", name="uq_grievance_task_ref_category"),
        )
        op.create_index("ix_grievance_tasks_department_id", "grievance_tasks", ["department_id"])
    if "grievance_task_history" not in existing:
        op.create_table(
            "grievance_task_history",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("task_id", sa.Integer(),
                      sa.ForeignKey("grievance_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("reference_no", sa.String(50), nullable=False),
            sa.Column("actor", sa.String(100), nullable=False),
            sa.Column("field", sa.String(30), nullable=False),
            sa.Column("from_value", sa.String(150), nullable=True),
            sa.Column("to_value", sa.String(150), nullable=True),
            sa.Column("reason", sa.String(200), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_grievance_task_history_task_id", "grievance_task_history", ["task_id"])
        op.create_index("ix_grievance_task_history_reference_no", "grievance_task_history", ["reference_no"])

    op.execute("""
        INSERT INTO grievance_tasks (reference_no, category_id, department_id, assignee, status,
                                     due_date, created_at, updated_at)
        SELECT g.reference_no, COALESCE(g.category_id, ''), g.department_id, g.assigned_to,
               COALESCE(g.status, 'RECEIVED'), g.due_date,
               COALESCE(g.created_at, CURRENT_TIMESTAMP), COALESCE(g.updated_at, g.created_at, CURRENT_TIMESTAMP)
        FROM grievances g
        WHERE NOT EXISTS (SELECT 1 FROM grievance_tasks t WHERE t.reference_no = g.reference_no)
    """)
    op.execute("""
        INSERT INTO grievance_task_history (task_id, reference_no, actor, field, to_value, reason, created_at)
        SELECT t.id, t.reference_no, 'SYSTEM', 'created', t.status, 'backfill', CURRENT_TIMESTAMP
        FROM grievance_tasks t
        WHERE NOT EXISTS (SELECT 1 FROM grievance_task_history h WHERE h.task_id = t.id)
    """)


def downgrade() -> None:
    op.drop_table("grievance_task_history")
    op.drop_table("grievance_tasks")
