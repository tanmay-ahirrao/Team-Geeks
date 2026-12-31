"""v6 Track 6: who decides an approval request, their note, and when."""
from alembic import op
import sqlalchemy as sa

revision = "c6a1f0d2e8b4"
down_revision = "b7e2d4f9c615"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approval_requests", sa.Column("approver_id", sa.Integer(), nullable=True))
    op.add_column("approval_requests", sa.Column("decision_note", sa.String(400), nullable=True))
    op.add_column("approval_requests", sa.Column("decided_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approval_requests") as batch:
        batch.drop_column("decided_at")
        batch.drop_column("decision_note")
        batch.drop_column("approver_id")
