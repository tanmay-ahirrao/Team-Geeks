"""v6 Track 4: who assigned a field task, when, and whether by hand."""
from alembic import op
import sqlalchemy as sa

revision = "b7e2d4f9c615"
down_revision = "a6d1c3e8b502"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("field_tasks")}
    if "assignment_mode" not in cols:
        op.add_column("field_tasks", sa.Column("assignment_mode", sa.String(10), nullable=False, server_default="AUTO"))
    if "assigned_by" not in cols:
        op.add_column("field_tasks", sa.Column("assigned_by", sa.String(100), nullable=True))
    if "assigned_at" not in cols:
        op.add_column("field_tasks", sa.Column("assigned_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("field_tasks")}
    with op.batch_alter_table("field_tasks") as batch:
        if "assigned_at" in cols:
            batch.drop_column("assigned_at")
        if "assigned_by" in cols:
            batch.drop_column("assigned_by")
        if "assignment_mode" in cols:
            batch.drop_column("assignment_mode")
