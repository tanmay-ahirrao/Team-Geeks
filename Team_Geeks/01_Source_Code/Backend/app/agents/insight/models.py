"""Digest send ledger. Own MetaData, created on first use; move to the v21 Base when wiring."""
from sqlalchemy import Column, MetaData, String, Table

metadata = MetaData()
digests = Table("ag_insight_digests", metadata,
                Column("dedupe_key", String(200), primary_key=True),
                Column("sent_at", String(40), nullable=False))


def ensure_tables(db) -> None:
    metadata.create_all(db.connection())
