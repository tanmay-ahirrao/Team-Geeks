"""v6 Track 7: senior ownership and the number of approved department moves."""
from alembic import op
import sqlalchemy as sa

revision = "d8b3e5a7c901"
down_revision = "c6a1f0d2e8b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("grievances", sa.Column("owner_user_id", sa.Integer(), nullable=True))
    op.add_column("grievances", sa.Column("reroute_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("grievances") as batch:
        batch.drop_column("reroute_count")
        batch.drop_column("owner_user_id")
