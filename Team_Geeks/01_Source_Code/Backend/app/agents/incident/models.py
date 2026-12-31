"""Track D tables (prefix ag_incident_).

They use their own MetaData because the v21 declarative Base was not supplied.
The tools create them on first use; at integration they can move to the v21 Base.
"""
from sqlalchemy import Column, MetaData, String, Table, Text

metadata = MetaData()

briefs = Table(
    "ag_incident_briefs", metadata,
    Column("incident_id", String(64), primary_key=True),
    Column("body", Text, nullable=False),        # JSON
    Column("updated_at", String(32), nullable=False),
)

sends = Table(
    "ag_incident_sends", metadata,
    Column("dedupe_key", String(200), primary_key=True),
    Column("reference_no", String(64), nullable=False),
    Column("sent_at", String(32), nullable=False),
)


def ensure_tables(db) -> None:
    metadata.create_all(db.connection(), checkfirst=True)
