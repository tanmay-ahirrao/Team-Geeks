"""citizen's own words

Revision ID: d91b4e7c2a35
Revises: c3f8a2d51e67
"""
from typing import Sequence, Union

from alembic import op

from app.db.models import CitizenOriginal

revision: str = 'd91b4e7c2a35'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'c3f8a2d51e67'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    CitizenOriginal.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("citizen_originals")
