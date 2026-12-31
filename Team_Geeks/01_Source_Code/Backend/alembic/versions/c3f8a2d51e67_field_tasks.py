"""field worker tasks

Revision ID: c3f8a2d51e67
Revises: b52d9c1e7a40
"""
from typing import Sequence, Union

from alembic import op

from app.db.models import FieldTask

revision: str = 'c3f8a2d51e67'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'b52d9c1e7a40'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    FieldTask.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("field_tasks")
