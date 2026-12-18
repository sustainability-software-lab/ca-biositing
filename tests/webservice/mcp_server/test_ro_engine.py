"""The MCP engine connects read-only with a statement timeout (spec §4 Database access)."""

from __future__ import annotations

import os

import pytest
import sqlalchemy as sa

from ca_biositing.webservice.mcp.db import RO_CONNECT_OPTIONS, make_ro_engine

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
