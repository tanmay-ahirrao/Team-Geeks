"""Junior/senior roles and users.reports_to (PRD v6 Track 1)

OFFICER -> JUNIOR, SUPERVISOR and SENIOR_OFFICER -> SENIOR. Each converted account's old role is kept in
user_role_history so that a downgrade can put back exactly what was there.

Revision ID: a6d1c3e8b502
Revises: f4f8d2a3c106
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a6d1c3e8b502'  # pragma: allowlist secret
down_revision: Union[str, Sequence[str], None] = 'f4f8d2a3c106'  # pragma: allowlist secret
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Written out here on purpose: a migration must keep meaning the same if app/core/roles.py changes later.
NEW_ROLE = {"OFFICER": "JUNIOR", "SUPERVISOR": "SENIOR", "SENIOR_OFFICER": "SENIOR"}
HISTORY = "user_role_history"


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "reports_to" not in {c["name"] for c in insp.get_columns("users")}:
        with op.batch_alter_table("users") as batch:
            batch.add_column(sa.Column("reports_to", sa.Integer(), nullable=True))
            batch.create_foreign_key("fk_users_reports_to", "users", ["reports_to"], ["id"])
            batch.create_index("ix_users_reports_to", ["reports_to"])
    if HISTORY not in insp.get_table_names():
        op.create_table(HISTORY, sa.Column("user_id", sa.Integer(), primary_key=True),
                        sa.Column("old_role", sa.String(20), nullable=False))
    for old, new in NEW_ROLE.items():
        op.execute(f"INSERT INTO {HISTORY} (user_id, old_role) SELECT id, role FROM users WHERE role = '{old}' "
                   f"AND id NOT IN (SELECT user_id FROM {HISTORY})")
        op.execute(f"UPDATE users SET role = '{new}' WHERE role = '{old}'")


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if HISTORY in insp.get_table_names():
        for old, new in NEW_ROLE.items():
            op.execute(f"UPDATE users SET role = '{old}' WHERE role = '{new}' "
                       f"AND id IN (SELECT user_id FROM {HISTORY} WHERE old_role = '{old}')")
        op.drop_table(HISTORY)
    # accounts created after the upgrade have no history row
    op.execute("UPDATE users SET role = 'OFFICER' WHERE role = 'JUNIOR'")
    op.execute("UPDATE users SET role = 'SUPERVISOR' WHERE role = 'SENIOR'")
    if "reports_to" in {c["name"] for c in insp.get_columns("users")}:
        named_fk = any(f.get("name") == "fk_users_reports_to" for f in insp.get_foreign_keys("users"))
        indexed = any(i["name"] == "ix_users_reports_to" for i in insp.get_indexes("users"))
        with op.batch_alter_table("users") as batch:
            if indexed:
                batch.drop_index("ix_users_reports_to")
            if named_fk:
                batch.drop_constraint("fk_users_reports_to", type_="foreignkey")
            batch.drop_column("reports_to")
