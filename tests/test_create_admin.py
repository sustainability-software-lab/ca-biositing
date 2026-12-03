"""create_admin normalizes email and fills it in on an existing admin (#602)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, select

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import create_admin  # noqa: E402
from ca_biositing.datamodels.models import ApiUser  # noqa: E402

HASH = "existing-hash"


@pytest.fixture
def engine(monkeypatch):
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(eng, "connect")
    def _attach_auth(dbapi_conn, _record):
        dbapi_conn.execute("ATTACH DATABASE ':memory:' AS auth")

    ApiUser.__table__.create(eng)
    monkeypatch.setattr(create_admin, "get_engine", lambda: eng)
    monkeypatch.setenv("ADMIN_PASSWORD", "correct-horse-battery")
    return eng


def _seed(engine, **fields):
    with Session(engine) as session:
        session.add(ApiUser(username="admin", hashed_password=HASH, **fields))
        session.commit()


def _run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["create_admin.py", "--username", "admin", *args])
    with pytest.raises(SystemExit) as exc:
        create_admin.main()
        raise SystemExit(0)
    assert exc.value.code in (0, None)


def _user(engine) -> ApiUser:
    with Session(engine) as session:
        return session.exec(select(ApiUser).where(ApiUser.username == "admin")).one()


def test_new_admin_email_is_normalized(engine, monkeypatch):
    _run(monkeypatch, "--email", "  Admin@Example.ORG ")
    user = _user(engine)
    assert user.email == "admin@example.org"
    assert user.is_admin is True


def test_fills_missing_email_on_existing_admin(engine, monkeypatch, capsys):
    _seed(engine, email=None, full_name="Original Name", is_admin=True)
    _run(monkeypatch, "--email", " New@Example.org")
    user = _user(engine)
    assert user.email == "new@example.org"
    assert user.hashed_password == HASH
    assert user.full_name == "Original Name"
    assert user.is_admin is True
    assert user.disabled is False
    out = capsys.readouterr().out
    assert "Set email for existing admin 'admin'." in out
    assert "new@example.org" not in out


def test_keeps_existing_email(engine, monkeypatch, capsys):
    _seed(engine, email="old@example.org", is_admin=True)
    _run(monkeypatch, "--email", "new@example.org")
    assert _user(engine).email == "old@example.org"
    out = capsys.readouterr().out
    assert "old@example.org" not in out
    assert "new@example.org" not in out


def test_does_not_touch_non_admin(engine, monkeypatch, capsys):
    _seed(engine, email=None, is_admin=False)
    _run(monkeypatch, "--email", "x@example.org")
    user = _user(engine)
    assert user.email is None
    assert user.is_admin is False
    assert "x@example.org" not in capsys.readouterr().out


def test_no_email_flag_leaves_existing_admin_unchanged(engine, monkeypatch, capsys):
    _seed(engine, email=None, is_admin=True)
    _run(monkeypatch)
    user = _user(engine)
    assert user.email is None
    assert user.hashed_password == HASH
    assert "already exists — skipping creation." in capsys.readouterr().out


def test_blank_email_treated_as_absent(engine, monkeypatch):
    _seed(engine, email=None, is_admin=True)
    _run(monkeypatch, "--email", "   ")
    assert _user(engine).email is None
