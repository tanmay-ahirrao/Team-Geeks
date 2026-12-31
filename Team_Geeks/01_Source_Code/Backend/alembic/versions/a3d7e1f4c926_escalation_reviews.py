"""v6 Track 11: escalation reviews."""
from alembic import op
import sqlalchemy as sa

revision = "a3d7e1f4c926"
down_revision = "f2a9c5d8b317"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "escalation_reviews",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reference_no", sa.String(50), nullable=False),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("photo_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("due_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=True),
        sa.Column("closed_by", sa.String(80), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.UniqueConstraint("reference_no", "level", name="uq_escalation_level"),
    )
    op.create_index("ix_escalation_reviews_reference_no", "escalation_reviews", ["reference_no"])


def downgrade() -> None:
    op.drop_table("escalation_reviews")
