"""v6 Track 10: SLA timers, worker flags, 14-day category limit."""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "f2a9c5d8b317"
down_revision = "e1c4a7b9d206"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sla_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reference_no", sa.String(50), nullable=False),
        sa.Column("stage", sa.String(20), nullable=False),
        sa.Column("due_at", sa.DateTime(), nullable=False),
        sa.Column("fired_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("reference_no", "stage", "due_at", name="uq_sla_event"),
    )
    op.create_index("ix_sla_events_reference_no", "sla_events", ["reference_no"])
    op.create_table(
        "worker_flags",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("reference_no", sa.String(50), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("due_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("cleared_by", sa.String(80), nullable=True),
        sa.Column("cleared_at", sa.DateTime(), nullable=True),
        sa.Column("clear_reason", sa.String(400), nullable=True),
    )
    op.create_index("ix_worker_flags_worker_id", "worker_flags", ["worker_id"])
    op.create_index("ix_worker_flags_reference_no", "worker_flags", ["reference_no"])
    op.execute("UPDATE categories SET sla_days = 14 WHERE sla_days > 14")
    # T14.3: complaints already overdue must not flag anyone, so their first stages count as fired.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for stage in ("HALF", "THREE_QUARTER", "MISSED"):
        op.execute(sa.text(
            "INSERT INTO sla_events (reference_no, stage, due_at, fired_at) "
            "SELECT reference_no, :stage, due_date, :now FROM grievances "
            "WHERE due_date IS NOT NULL AND due_date <= :now"
        ).bindparams(stage=stage, now=now))


def downgrade() -> None:
    op.drop_table("worker_flags")
    op.drop_table("sla_events")
