"""policy versions

Revision ID: f5a1c9d3e7b2
Revises: d91b4e7c2a35
"""
from typing import Sequence, Union

from alembic import op

from app.db.models import PolicyVersion

revision: str = 'f5a1c9d3e7b2'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'd91b4e7c2a35'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    PolicyVersion.__table__.create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    op.drop_table("policy_versions")
