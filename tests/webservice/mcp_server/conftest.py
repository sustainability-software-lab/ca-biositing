from __future__ import annotations

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from ca_biositing.datamodels.models import ApiKey, ApiUser, ApiUserAudit, McpRateWindow
from ca_biositing.webservice.services.auth_service import get_password_hash


@pytest.fixture
def rw_engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        execution_options={"schema_translate_map": {"auth": None}},
    )
    with eng.begin() as conn:
        for model in (ApiUser, ApiKey, ApiUserAudit, McpRateWindow):
            model.__table__.create(conn)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(rw_engine):
    return lambda: Session(rw_engine)


@pytest.fixture
def make_user(rw_engine):
    def _make(username="alice", email=None, google_sub=None, disabled=False, is_admin=False):
        with Session(rw_engine) as s:
            u = ApiUser(username=username, hashed_password=get_password_hash("pw-" * 4),
                        email=email, google_sub=google_sub, disabled=disabled, is_admin=is_admin)
            s.add(u)
            s.commit()
            s.refresh(u)
            return u
    return _make
