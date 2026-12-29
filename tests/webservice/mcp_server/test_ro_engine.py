"""The MCP engine connects read-only with a statement timeout (spec §4 Database access)."""

from __future__ import annotations

import os

import pytest
import sqlalchemy as sa

from ca_biositing.webservice.mcp.db import RO_CONNECT_ARGS, RO_CONNECT_OPTIONS, make_ro_engine

LOCAL_RO_URL = "postgresql://biocirv_mcp_ro:biocirv_mcp_ro_dev@localhost:5432/biocirv_db"


def test_engine_uses_psycopg2_and_ro_options():
    eng = make_ro_engine("postgresql://u:p@/db?host=/cloudsql/x")
    assert eng.url.drivername == "postgresql+psycopg2"
    assert RO_CONNECT_OPTIONS == "-c default_transaction_read_only=on -c statement_timeout=10000"


def test_live_ro_session_settings():
    eng = make_ro_engine(os.environ.get("MCP_TEST_DB_URL", LOCAL_RO_URL))
    try:
        with eng.connect() as conn:
            assert conn.execute(sa.text("SHOW transaction_read_only")).scalar() == "on"
            assert conn.execute(sa.text("SHOW statement_timeout")).scalar() == "10s"
    except sa.exc.OperationalError:
        pytest.skip("local Postgres with biocirv_mcp_ro not available (pixi run db-mcp-roles-local)")
    finally:
        eng.dispose()


def test_connect_args_bound_connection_and_dead_peer_waits():
    """libpq bounds connection setup and detects a dead server, so abandoned workers end."""
    assert RO_CONNECT_ARGS["options"] == RO_CONNECT_OPTIONS
    assert RO_CONNECT_ARGS["connect_timeout"] == 5
    assert RO_CONNECT_ARGS["keepalives"] == 1
    assert RO_CONNECT_ARGS["keepalives_idle"] + RO_CONNECT_ARGS["keepalives_interval"] * RO_CONNECT_ARGS["keepalives_count"] <= 30


def test_stalled_server_connect_fails_fast():
    """A server that accepts TCP but never answers must not hang a tool worker."""
    import socket
    import threading
    import time

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    held = []

    def accept():
        while True:
            try:
                held.append(srv.accept()[0])
            except OSError:
                return

    threading.Thread(target=accept, daemon=True).start()
    eng = make_ro_engine(f"postgresql://u:p@127.0.0.1:{srv.getsockname()[1]}/db")
    started = time.monotonic()
    try:
        with pytest.raises(sa.exc.OperationalError):
            with eng.connect():
                pass
        assert time.monotonic() - started < RO_CONNECT_ARGS["connect_timeout"] + 3
    finally:
        eng.dispose()
        srv.close()
        for conn in held:
            conn.close()
