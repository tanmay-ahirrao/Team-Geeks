"""field_tasks becomes one per grievance_task (Track T2)

Revision ID: f4b8d1e2a901
Revises: f4a7c2e19b63
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4b8d1e2a901'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4a7c2e19b63'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("field_tasks")}
    if "task_id" in cols:
        op.execute(sa.text("""
            UPDATE field_tasks
            SET task_id = (
                SELECT t.id FROM grievance_tasks t
                WHERE t.reference_no = field_tasks.reference_no
                ORDER BY t.id LIMIT 1
            )
            WHERE task_id IS NULL
        """))
        return

    if bind.dialect.name == "sqlite":
        op.execute(sa.text("""
            CREATE TABLE field_tasks_new (
                id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                reference_no VARCHAR(50) NOT NULL,
                task_id INTEGER REFERENCES grievance_tasks(id) ON DELETE CASCADE,
                worker_id INTEGER NOT NULL,
                status VARCHAR(20) NOT NULL,
                due_at DATETIME NOT NULL,
                note VARCHAR(500),
                updated_at DATETIME NOT NULL,
                UNIQUE (task_id)
            )
        """))
        op.execute(sa.text("""
            INSERT INTO field_tasks_new (id, reference_no, task_id, worker_id, status, due_at, note, updated_at)
            SELECT f.id,
                   f.reference_no,
                   (SELECT t.id FROM grievance_tasks t WHERE t.reference_no = f.reference_no ORDER BY t.id LIMIT 1),
                   f.worker_id,
                   f.status,
                   f.due_at,
                   f.note,
                   f.updated_at
            FROM field_tasks f
        """))
        op.execute(sa.text("DROP TABLE field_tasks"))
        op.execute(sa.text("ALTER TABLE field_tasks_new RENAME TO field_tasks"))
        op.create_index("ix_field_tasks_reference_no", "field_tasks", ["reference_no"])
        op.create_index("ix_field_tasks_worker_id", "field_tasks", ["worker_id"])
    else:
        for uc in insp.get_unique_constraints("field_tasks"):
            if uc.get("column_names") == ["reference_no"] and uc.get("name"):
                op.drop_constraint(uc["name"], "field_tasks", type_="unique")
        for ix in insp.get_indexes("field_tasks"):
            if ix.get("unique") and ix.get("column_names") == ["reference_no"] and ix.get("name"):
                op.drop_index(ix["name"], table_name="field_tasks")

        op.add_column("field_tasks", sa.Column("task_id", sa.Integer(), nullable=True))
        op.execute(sa.text("""
            UPDATE field_tasks f
            SET task_id = (
                SELECT t.id FROM grievance_tasks t
                WHERE t.reference_no = f.reference_no
                ORDER BY t.id LIMIT 1
            )
        """))
        op.create_foreign_key(
            "fk_field_tasks_task_id", "field_tasks", "grievance_tasks", ["task_id"], ["id"], ondelete="CASCADE"
        )
        op.create_unique_constraint("uq_field_tasks_task_id", "field_tasks", ["task_id"])
        op.create_index("ix_field_tasks_reference_no", "field_tasks", ["reference_no"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("field_tasks")}
    if "task_id" not in cols:
        return

    if bind.dialect.name == "sqlite":
        op.execute(sa.text("""
            CREATE TABLE field_tasks_old (
                id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                reference_no VARCHAR(50) NOT NULL UNIQUE,
                worker_id INTEGER NOT NULL,
                status VARCHAR(20) NOT NULL,
                due_at DATETIME NOT NULL,
                note VARCHAR(500),
                updated_at DATETIME NOT NULL
            )
        """))
        # Keep at most one row per reference_no (the earliest) when reverting to one-per-complaint.
        op.execute(sa.text("""
            INSERT INTO field_tasks_old (id, reference_no, worker_id, status, due_at, note, updated_at)
            SELECT f.id, f.reference_no, f.worker_id, f.status, f.due_at, f.note, f.updated_at
            FROM field_tasks f
            WHERE f.id = (SELECT MIN(f2.id) FROM field_tasks f2 WHERE f2.reference_no = f.reference_no)
        """))
        op.execute(sa.text("DROP TABLE field_tasks"))
        op.execute(sa.text("ALTER TABLE field_tasks_old RENAME TO field_tasks"))
        op.create_index("ix_field_tasks_worker_id", "field_tasks", ["worker_id"])
    else:
        op.drop_constraint("uq_field_tasks_task_id", "field_tasks", type_="unique")
        op.drop_constraint("fk_field_tasks_task_id", "field_tasks", type_="foreignkey")
        op.drop_index("ix_field_tasks_reference_no", table_name="field_tasks")
        op.drop_column("field_tasks", "task_id")
        op.create_unique_constraint("uq_field_tasks_reference_no", "field_tasks", ["reference_no"])
