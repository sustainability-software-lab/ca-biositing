"""auth.api_user.google_sub and auth.api_user_audit (MCP PR 1a)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from ca_biositing.datamodels.models import ApiUser, ApiUserAudit


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        execution_options={"schema_translate_map": {"auth": None}},
    )
    with eng.begin() as conn:
        ApiUser.__table__.create(conn)
        ApiUserAudit.__table__.create(conn)
    yield eng
    eng.dispose()


def test_google_sub_is_unique(engine):
    with Session(engine) as s:
        s.add(ApiUser(username="a", hashed_password="x", google_sub="g-1"))
        s.add(ApiUser(username="b", hashed_password="x", google_sub="g-1"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_google_sub_allows_many_nulls(engine):
    with Session(engine) as s:
        s.add(ApiUser(username="a", hashed_password="x"))
        s.add(ApiUser(username="b", hashed_password="x"))
        s.commit()


def test_audit_row_round_trips(engine):
    with Session(engine) as s:
        s.add(
            ApiUserAudit(
                actor_id=1,
                target_id=2,
                field="email",
                old_value="old@example.org",
                new_value="new@example.org",
                at=datetime.now(timezone.utc),
            )
        )
        s.commit()
        row = s.query(ApiUserAudit).one()
        assert (row.field, row.new_value) == ("email", "new@example.org")


def test_audit_table_lives_in_auth_schema():
    assert ApiUserAudit.__table__.schema == "auth"
    assert ApiUser.__table__.c.google_sub.unique


def test_mcp_rate_window_keyed_by_user() -> None:
    """McpRateWindow lives in the auth schema with one row per api_user_id."""
    from ca_biositing.datamodels.models import McpRateWindow

    assert McpRateWindow.__table__.schema == "auth"
    assert [c.name for c in McpRateWindow.__table__.primary_key.columns] == ["api_user_id"]
