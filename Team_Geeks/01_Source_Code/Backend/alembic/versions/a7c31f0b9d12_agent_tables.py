"""agent tables that until now were only made by create_all at startup

Revision ID: a7c31f0b9d12
Revises: e1987d5ecc5e
"""
from typing import Sequence, Union

from alembic import op

from app.db.models import Base
from app.db.session import register_agent_models

revision: str = 'a7c31f0b9d12'
down_revision: Union[str, Sequence[str], None] = 'e1987d5ecc5e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("ag_assessments", "ag_cm_state", "ag_duplicate_pairs", "ag_questions", "ag_reviews", "ag_verify_results")


def upgrade() -> None:
    register_agent_models()
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind, checkfirst=True)   # running apps may already have them


def downgrade() -> None:
    pass   # kept: the tables may predate this revision and hold data
