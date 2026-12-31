"""notification read time (PRD v6 Track 13)

Revision ID: c7f1a9d3e615
Revises: b4e8f2a6d137
"""
from alembic import op
import sqlalchemy as sa

revision = "c7f1a9d3e615"
down_revision = "b4e8f2a6d137"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "read_at" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("notifications")}:
        op.add_column("notifications", sa.Column("read_at", sa.DateTime(), nullable=True))
    if "ix_notifications_recipient" not in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("notifications")}:
        op.create_index("ix_notifications_recipient", "notifications", ["recipient", "read_at"])


def downgrade() -> None:
    op.drop_index("ix_notifications_recipient", table_name="notifications")
    with op.batch_alter_table("notifications") as batch:
        batch.drop_column("read_at")
