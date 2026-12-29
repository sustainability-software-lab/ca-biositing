"""Migration 0042's email backfill matches the request-side normalize_email (#649 review)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from ca_biositing.datamodels.config import settings
from ca_biositing.webservice.v1.auth.schemas import normalize_email

MIGRATION = Path(__file__).resolve().parents[2] / "alembic/versions/0042_add_google_sub_and_api_user_audit.py"
SAMPLES = [
    " User@Example.ORG\n",
    "\u00a0a@b.org\u2003\r\n",
    "\x1fx@y.org\u3000",
    "already@normal.org",
    " \n\t ",
    "",
]


def _migration():
    spec = importlib.util.spec_from_file_location("m0042", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _python_norm(v: str):
    """normalize_email without the format check, which the backfill does not apply."""
    v = v.strip().lower()
    return v or None


def test_python_reference_matches_normalize_email():
    assert normalize_email(" User@Example.ORG\n") == _python_norm(" User@Example.ORG\n")


def test_backfill_sql_matches_python_strip():
    expr = _migration().NORMALIZED_EMAIL_SQL.format(col="v")
    try:
        engine = sa.create_engine(settings.database_url)
        with engine.connect() as conn:
            rows = conn.execute(
                sa.text(f"SELECT {expr} FROM unnest(CAST(:vals AS text[])) AS t(v)"), {"vals": SAMPLES}
            ).scalars().all()
    except sa.exc.OperationalError:
        pytest.skip("local Postgres not available")
    finally:
        engine.dispose()
    assert rows == [_python_norm(v) for v in SAMPLES]
