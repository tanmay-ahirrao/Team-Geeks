"""v6 Track 12: needs-attention flags."""
from alembic import op
import sqlalchemy as sa

revision = "e1c4a7b9d206"
down_revision = "d8b3e5a7c901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attention_flags",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reference_no", sa.String(50), nullable=False),
        sa.Column("flag_type", sa.String(20), nullable=False),
        sa.Column("departments", sa.String(400), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("renotified_at", sa.DateTime(), nullable=True),
        sa.Column("released_to", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("resolved_by", sa.String(80), nullable=True),
        sa.Column("note", sa.String(400), nullable=True),
        sa.UniqueConstraint("reference_no", "flag_type", name="uq_attention_ref_type"),
    )
    op.create_index("ix_attention_flags_reference_no", "attention_flags", ["reference_no"])


def downgrade() -> None:
    op.drop_table("attention_flags")
