"""Read-only engine for tool sessions (role biocirv_mcp_ro; spec §4)."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url

# Role defaults can be overridden by the role itself, so set both per connection.
RO_CONNECT_OPTIONS = "-c default_transaction_read_only=on -c statement_timeout=10000"
# statement_timeout is server-side; these bound the client's own waits, since a
# tool worker abandoned at its deadline keeps running until its call returns.
# connect_timeout bounds connection setup on TCP and Unix sockets. TCP keepalives
# detect an unreachable server during a read within idle + interval * count =
# 25 s, but libpq ignores them on Unix sockets (Cloud Run's /cloudsql path), and
# they don't catch a server that is reachable but not answering. A read that
# stalls on an open connection is therefore not bounded; tracked in #658 before
# MCP is enabled.
RO_CONNECT_ARGS = {
    "options": RO_CONNECT_OPTIONS,
    "connect_timeout": 5,
    "keepalives": 1,
    "keepalives_idle": 10,
    "keepalives_interval": 5,
    "keepalives_count": 3,
}


def make_ro_engine(url: str) -> Engine:
    """Engine for MCP tool sessions on the read-only role.

    `url` is a Postgres URL for biocirv_mcp_ro (MCP_DB_URL); a plain
    `postgresql://` scheme is switched to psycopg2. Every connection sets
    default_transaction_read_only=on and statement_timeout=10s itself, since
    the role's own defaults can be overridden.
    """
    parsed = make_url(url)
    if parsed.drivername == "postgresql":
        parsed = parsed.set(drivername="postgresql+psycopg2")
    return create_engine(
        parsed,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args=RO_CONNECT_ARGS,
    )


# Connection setup bound for the MCP read-write engine (rate-limit window and
# verifier lookups); same read-side limits as above.
RW_CONNECT_ARGS = {"connect_timeout": 5}


def make_rw_engine(url: str) -> Engine:
    """Engine for MCP's read-write lookups, separate from the REST engine so its
    connect timeout does not change REST behavior."""
    return create_engine(url, pool_pre_ping=True, connect_args=RW_CONNECT_ARGS)
