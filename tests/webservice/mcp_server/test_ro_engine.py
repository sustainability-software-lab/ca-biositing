"""The MCP engine connects read-only with a statement timeout (spec §4 Database access)."""

from __future__ import annotations

import os
from typing import NoReturn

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
    # Poll with a timeout so the thread exits on `stop`; closing a socket does not
    # reliably interrupt a blocked accept() on Linux.
    srv.settimeout(0.1)
    held, stop = [], threading.Event()

    def accept():
        while not stop.is_set():
            try:
                held.append(srv.accept()[0])
            except socket.timeout:
                continue
            except OSError:
                return

    listener = threading.Thread(target=accept, daemon=True)
    listener.start()
    eng = make_ro_engine(f"postgresql://u:p@127.0.0.1:{srv.getsockname()[1]}/db")
    started = time.monotonic()
    try:
        with pytest.raises(sa.exc.OperationalError):
            with eng.connect():
                pass
        assert time.monotonic() - started < RO_CONNECT_ARGS["connect_timeout"] + 3
    finally:
        eng.dispose()
        stop.set()
        listener.join(timeout=2)
        srv.close()
        for conn in held:
            conn.close()
        assert not listener.is_alive()


def test_mcp_rw_engine_bounds_connection_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rate limiter and verifier use their own engine with a connect timeout (#653 review)."""
    from ca_biositing.datamodels.config import settings
    from ca_biositing.webservice.mcp import app as mcp_app
    from ca_biositing.webservice.mcp.db import RW_CONNECT_ARGS

    import psycopg2

    seen: dict[str, object] = {}

    def fake_connect(*args: object, **kwargs: object) -> NoReturn:
        seen.update(kwargs)
        raise psycopg2.OperationalError("stop before connecting")

    monkeypatch.setattr(mcp_app, "_rw_engine", None)
    monkeypatch.setattr(type(settings), "database_url", property(lambda self: "postgresql://u:p@127.0.0.1:1/db"))
    monkeypatch.setattr(psycopg2, "connect", fake_connect)
    assert RW_CONNECT_ARGS["connect_timeout"] == 5
    with mcp_app.rw_session_factory() as session:
        with pytest.raises(sa.exc.OperationalError):
            session.connection()
        session.get_bind().dispose()
    assert seen["connect_timeout"] == 5
