"""T11 photo evidence

Revision ID: f11a7c2e9d04
Revises: f5a1c9d3e7b2
"""
from typing import Sequence, Union

from alembic import op

from app.db.models import PhotoEvidence

revision: str = 'f11a7c2e9d04'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f5a1c9d3e7b2'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    PhotoEvidence.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("photo_evidence")
