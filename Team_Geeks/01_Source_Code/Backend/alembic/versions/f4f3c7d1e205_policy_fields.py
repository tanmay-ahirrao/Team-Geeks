"""Add answers_json and asked_fields_json to grievances (Track T7)

Revision ID: f4f3c7d1e205
Revises: f4e2b6c9d104
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f4f3c7d1e205'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4e2b6c9d104'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievances")}
    if "answers_json" not in cols:
        op.add_column("grievances", sa.Column("answers_json", sa.Text(), nullable=True))
    if "asked_fields_json" not in cols:
        op.add_column("grievances", sa.Column("asked_fields_json", sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("grievances")}
    if "asked_fields_json" in cols:
        op.drop_column("grievances", "asked_fields_json")
    if "answers_json" in cols:
        op.drop_column("grievances", "answers_json")
