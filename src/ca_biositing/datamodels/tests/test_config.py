"""Tests for Docker/local Postgres host resolution in datamodels config."""

import pytest
from sqlalchemy.engine import make_url

from ca_biositing.datamodels import config
from ca_biositing.datamodels.config import Settings

_ENV_VARS = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "DATABASE_URL",
    "INSTANCE_CONNECTION_NAME",
    "DB_USER",
    "DB_PASS",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Keep the developer's real environment out of the Settings under test."""
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def in_docker(monkeypatch):
    def _set(value: bool):
        monkeypatch.setattr(config, "_in_docker", lambda: value)

    return _set


def _settings() -> Settings:
    return Settings(_env_file=None)


def test_default_host_is_localhost_outside_docker(in_docker):
    in_docker(False)
    settings = _settings()
    assert settings.POSTGRES_HOST == "localhost"
    assert "@localhost:5432/" in settings.database_url


def test_default_host_is_db_inside_docker(in_docker):
    in_docker(True)
    assert _settings().POSTGRES_HOST == "db"


def test_explicit_postgres_host_wins_outside_docker(in_docker, monkeypatch):
    in_docker(False)
    monkeypatch.setenv("POSTGRES_HOST", "db")
    assert _settings().POSTGRES_HOST == "db"


def test_database_url_db_host_rewritten_outside_docker(in_docker, monkeypatch):
    in_docker(False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@db:5432/x")
    assert _settings().database_url == "postgresql+psycopg2://u:p@localhost:5432/x"


def test_database_url_db_rewrite_uses_host_mapped_port(in_docker, monkeypatch):
    in_docker(False)
    monkeypatch.setenv("POSTGRES_PORT", "5434")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db:5432/x")
    assert _settings().database_url == "postgresql://u:p@localhost:5434/x"


def test_database_url_db_host_kept_inside_docker(in_docker, monkeypatch):
    in_docker(True)
    url = "postgresql+psycopg2://u:p@db:5432/x"
    monkeypatch.setenv("DATABASE_URL", url)
    assert _settings().database_url == url


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@127.0.0.1:5434/x",
        "postgresql://u:p@mydb.internal:5432/x",
        "postgresql://u:p@db.example.com:5432/x",
    ],
)
def test_database_url_other_host_never_rewritten(in_docker, monkeypatch, url):
    in_docker(False)
    monkeypatch.setenv("DATABASE_URL", url)
    assert _settings().database_url == url


def test_database_url_password_special_chars_roundtrip(in_docker, monkeypatch):
    in_docker(False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p%40ss%3A%2Fw%25rd@db:5432/x")
    parsed = make_url(_settings().database_url)
    assert parsed.host == "localhost"
    assert parsed.password == "p@ss:/w%rd"


def test_database_url_cloudsql_socket_unchanged(in_docker, monkeypatch):
    in_docker(False)
    url = "postgresql://u:p@/x?host=/cloudsql/proj:reg:inst"
    monkeypatch.setenv("DATABASE_URL", url)
    assert _settings().database_url == url


def test_instance_connection_name_ignores_host_default(in_docker, monkeypatch):
    in_docker(False)
    monkeypatch.setenv("INSTANCE_CONNECTION_NAME", "proj:reg:inst")
    assert "?host=/cloudsql/proj:reg:inst" in _settings().database_url
