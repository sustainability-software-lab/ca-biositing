"""Read-only engine for tool sessions (role biocirv_mcp_ro; spec §4)."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url

# Role defaults can be overridden by the role itself, so set both per connection.
RO_CONNECT_OPTIONS = "-c default_transaction_read_only=on -c statement_timeout=10000"


def make_ro_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.drivername == "postgresql":
        parsed = parsed.set(drivername="postgresql+psycopg2")
    return create_engine(
        parsed,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"options": RO_CONNECT_OPTIONS},
    )
