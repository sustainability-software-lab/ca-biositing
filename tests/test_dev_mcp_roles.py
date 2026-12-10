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
        dev_mcp_roles.main([])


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


class _FakeServer:
    """Fake engine/connection that records every statement main() executes."""

    def __init__(self):
        self.statements: list[str] = []

    def begin(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        result = _FakeResult()
        if "current_database(), EXISTS" in sql:
            result.row = ("biocirv_db", False)
        elif "inet_server_addr" in sql:
            result.row = ("127.0.0.1", 5432, "biocirv_db", "PostgreSQL 17.0")
        elif "FROM pg_roles WHERE rolname = ANY" in sql:
            result.values = list(params["roles"])
        return result

    @property
    def altered(self) -> bool:
        return any(s.startswith("ALTER ROLE") for s in self.statements)


class _FakeResult:
    row: tuple = ()
    values: list = []

    def one(self):
        return self.row

    def scalars(self):
        return self.values


@pytest.fixture
def fake_server(monkeypatch):
    for var in dev_mcp_roles.TARGET_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost:5432/biocirv_db")
    server = _FakeServer()
    monkeypatch.setattr(dev_mcp_roles.sa, "create_engine", lambda url: server)
    return server


def _stdin_tty(monkeypatch, is_tty: bool):
    monkeypatch.setattr(dev_mcp_roles.sys.stdin, "isatty", lambda: is_tty)


def test_main_prints_server_identity_before_prompt(monkeypatch, capsys, fake_server):
    _stdin_tty(monkeypatch, True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "no")
    dev_mcp_roles.main([])
    out = capsys.readouterr().out
    assert "127.0.0.1" in out and "5432" in out and "PostgreSQL 17.0" in out


@pytest.mark.parametrize("answer", ["no", "", "y", "YES "])
def test_main_declined_makes_no_change(monkeypatch, fake_server, answer):
    _stdin_tty(monkeypatch, True)
    monkeypatch.setattr("builtins.input", lambda prompt="": answer)
    assert dev_mcp_roles.main([]) == 1
    assert not fake_server.altered


def test_main_yes_proceeds(monkeypatch, fake_server):
    _stdin_tty(monkeypatch, True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "yes")
    assert dev_mcp_roles.main([]) == 0
    assert fake_server.altered


def test_main_refuses_non_tty_without_yes_flag(monkeypatch, capsys, fake_server):
    _stdin_tty(monkeypatch, False)

    def _no_input(prompt=""):
        raise AssertionError("input() must not be called without a TTY")

    monkeypatch.setattr("builtins.input", _no_input)
    assert dev_mcp_roles.main([]) == 1
    assert not fake_server.altered
    assert "--yes" in capsys.readouterr().err


def test_main_yes_flag_skips_prompt(monkeypatch, fake_server):
    _stdin_tty(monkeypatch, False)

    def _no_input(prompt=""):
        raise AssertionError("--yes must skip the prompt")

    monkeypatch.setattr("builtins.input", _no_input)
    assert dev_mcp_roles.main(["--yes"]) == 0
    assert fake_server.altered
