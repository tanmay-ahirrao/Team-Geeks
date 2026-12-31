"""webhook delivery outbox

Revision ID: b52d9c1e7a40
Revises: a7c31f0b9d12
"""
from typing import Sequence, Union

from alembic import op

from app.db.models import WebhookDelivery

revision: str = 'b52d9c1e7a40'
down_revision: Union[str, Sequence[str], None] = 'a7c31f0b9d12'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    WebhookDelivery.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("webhook_deliveries")
