"""Add task dependencies, share link, and transfer loop lock (Track T4 / Ext 3)

Revision ID: f4d1a5e8c203
Revises: f4c9e3a1b702
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4d1a5e8c203'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4c9e3a1b702'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievance_tasks")}
    if "depends_on_task_id" in cols:
        return

    if bind.dialect.name == "sqlite":
        op.execute(sa.text("""
            CREATE TABLE grievance_tasks_new (
                id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                reference_no VARCHAR(50) NOT NULL REFERENCES grievances(reference_no) ON DELETE CASCADE,
                category_id VARCHAR(50) NOT NULL,
                department_id VARCHAR(50),
                assignee VARCHAR(150),
                status VARCHAR(50) NOT NULL,
                due_date DATETIME,
                depends_on_task_id INTEGER REFERENCES grievance_tasks(id) ON DELETE SET NULL,
                shared_from_task_id INTEGER REFERENCES grievance_tasks(id) ON DELETE SET NULL,
                transfer_locked BOOLEAN NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                UNIQUE (reference_no, category_id, department_id)
            )
        """))
        op.execute(sa.text("""
            INSERT INTO grievance_tasks_new (
                id, reference_no, category_id, department_id, assignee, status, due_date,
                depends_on_task_id, shared_from_task_id, transfer_locked, created_at, updated_at
            )
            SELECT id, reference_no, category_id, department_id, assignee, status, due_date,
                   NULL, NULL, 0, created_at, updated_at
            FROM grievance_tasks
        """))
        op.execute(sa.text("DROP TABLE grievance_tasks"))
        op.execute(sa.text("ALTER TABLE grievance_tasks_new RENAME TO grievance_tasks"))
        op.create_index("ix_grievance_tasks_department_id", "grievance_tasks", ["department_id"])
        op.create_index("ix_grievance_tasks_depends_on_task_id", "grievance_tasks", ["depends_on_task_id"])
    else:
        for uc in insp.get_unique_constraints("grievance_tasks"):
            if uc.get("column_names") == ["reference_no", "category_id"] and uc.get("name"):
                op.drop_constraint(uc["name"], "grievance_tasks", type_="unique")
        op.add_column("grievance_tasks", sa.Column("depends_on_task_id", sa.Integer(), nullable=True))
        op.add_column("grievance_tasks", sa.Column("shared_from_task_id", sa.Integer(), nullable=True))
        op.add_column("grievance_tasks", sa.Column("transfer_locked", sa.Boolean(), nullable=False, server_default="0"))
        op.create_foreign_key(
            "fk_grievance_tasks_depends_on", "grievance_tasks", "grievance_tasks",
            ["depends_on_task_id"], ["id"], ondelete="SET NULL",
        )
        op.create_foreign_key(
            "fk_grievance_tasks_shared_from", "grievance_tasks", "grievance_tasks",
            ["shared_from_task_id"], ["id"], ondelete="SET NULL",
        )
        op.create_unique_constraint(
            "uq_grievance_task_ref_cat_dept", "grievance_tasks", ["reference_no", "category_id", "department_id"]
        )
        op.create_index("ix_grievance_tasks_depends_on_task_id", "grievance_tasks", ["depends_on_task_id"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievance_tasks")}
    if "depends_on_task_id" not in cols:
        return

    if bind.dialect.name == "sqlite":
        op.execute(sa.text("""
            CREATE TABLE grievance_tasks_old (
                id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                reference_no VARCHAR(50) NOT NULL REFERENCES grievances(reference_no) ON DELETE CASCADE,
                category_id VARCHAR(50) NOT NULL,
                department_id VARCHAR(50),
                assignee VARCHAR(150),
                status VARCHAR(50) NOT NULL,
                due_date DATETIME,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                UNIQUE (reference_no, category_id)
            )
        """))
        op.execute(sa.text("""
            INSERT INTO grievance_tasks_old (
                id, reference_no, category_id, department_id, assignee, status, due_date, created_at, updated_at
            )
            SELECT t.id, t.reference_no, t.category_id, t.department_id, t.assignee, t.status, t.due_date,
                   t.created_at, t.updated_at
            FROM grievance_tasks t
            WHERE t.id = (
                SELECT MIN(t2.id) FROM grievance_tasks t2
                WHERE t2.reference_no = t.reference_no AND t2.category_id = t.category_id
            )
        """))
        op.execute(sa.text("DROP TABLE grievance_tasks"))
        op.execute(sa.text("ALTER TABLE grievance_tasks_old RENAME TO grievance_tasks"))
        op.create_index("ix_grievance_tasks_department_id", "grievance_tasks", ["department_id"])
    else:
        op.drop_index("ix_grievance_tasks_depends_on_task_id", table_name="grievance_tasks")
        op.drop_constraint("uq_grievance_task_ref_cat_dept", "grievance_tasks", type_="unique")
        op.drop_constraint("fk_grievance_tasks_shared_from", "grievance_tasks", type_="foreignkey")
        op.drop_constraint("fk_grievance_tasks_depends_on", "grievance_tasks", type_="foreignkey")
        op.drop_column("grievance_tasks", "transfer_locked")
        op.drop_column("grievance_tasks", "shared_from_task_id")
        op.drop_column("grievance_tasks", "depends_on_task_id")
        op.create_unique_constraint("uq_grievance_task_ref_category", "grievance_tasks", ["reference_no", "category_id"])
