"""dev_mcp_roles only ever sets dev passwords on a local database (#602)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import dev_mcp_roles  # noqa: E402
from dev_mcp_roles import assert_local, assert_local_server  # noqa: E402


@pytest.mark.parametrize("hostport", ["localhost:5432", "127.0.0.1:5432", "db:5432"])
def test_assert_local_accepts_loopback_and_compose_host(hostport):
    assert_local(make_url(f"postgresql+psycopg2://u:p@{hostport}/biocirv_db"))


@pytest.mark.parametrize(
    "hostport", ["10.0.0.5:5432", "127.0.0.1:5434", "127.0.0.1:5435"]
)
def test_assert_local_rejects_remote_or_proxied_host(hostport):
    with pytest.raises(SystemExit):
        assert_local(make_url(f"postgresql+psycopg2://u:p@{hostport}/biocirv_db"))


@pytest.mark.parametrize(
    "query",
    ["host=remote.example", "hostaddr=10.0.0.5", "service=prod", "port=5435", "HOST=remote.example"],
)
def test_assert_local_rejects_query_target_override(query):
    with pytest.raises(SystemExit):
        assert_local(make_url(f"postgresql+psycopg2://u:p@localhost:5432/biocirv_db?{query}"))


def test_assert_local_allows_unrelated_query():
    assert_local(make_url("postgresql+psycopg2://u:p@localhost:5432/biocirv_db?sslmode=disable"))


@pytest.mark.parametrize(("var", "value"), [("PGSERVICE", "prod"), ("PGPORT", "5435")])
def test_main_refuses_libpq_target_env(monkeypatch, var, value):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/biocirv_db")
    monkeypatch.setenv(var, value)
    with pytest.raises(SystemExit, match=var):
        dev_mcp_roles.main()


class _FakeConn:
    def __init__(self, database: str, is_cloud_sql: bool):
        self._row = (database, is_cloud_sql)

    def execute(self, *args, **kwargs):
        return self

    def one(self):
        return self._row


def test_assert_local_server_accepts_local_biocirv_db():
    assert_local_server(_FakeConn("biocirv_db", False))


def test_assert_local_server_rejects_cloud_sql():
    with pytest.raises(SystemExit, match="cloudsqlsuperuser"):
        assert_local_server(_FakeConn("biocirv_db", True))


def test_assert_local_server_rejects_other_database():
    with pytest.raises(SystemExit, match="postgres"):
        assert_local_server(_FakeConn("postgres", False))
