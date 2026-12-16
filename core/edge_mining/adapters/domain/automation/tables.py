"""SQLAlchemy table definitions for the Automation domain.

Hooks are stored with their trigger, steps and last run as JSON documents, read and written
by the repository: the aggregate is not mapped.
"""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String, Table, Text, func

from edge_mining.adapters.infrastructure.persistence.sqlalchemy.registry import metadata

miner_action_hooks_table = Table(
    "miner_action_hooks",
    metadata,
    Column("id", String, primary_key=True),
    Column("miner_id", String, ForeignKey("miners.id", ondelete="CASCADE"), nullable=False),
    Column("name", String, nullable=False),
    Column("enabled", Boolean, nullable=False, server_default="1"),
    Column("trigger", Text, nullable=False),
    Column("steps", Text, nullable=False),
    Column("last_run", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_miner_action_hooks_miner_id", "miner_id"),
)
