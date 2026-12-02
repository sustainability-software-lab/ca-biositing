"""dev_mcp_roles only ever sets dev passwords on a local database (#602)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from dev_mcp_roles import assert_local  # noqa: E402


@pytest.mark.parametrize("hostport", ["localhost:5432", "127.0.0.1:5432", "db:5432"])
def test_assert_local_accepts_loopback_and_compose_host(hostport):
    assert_local(make_url(f"postgresql+psycopg2://u:p@{hostport}/biocirv_db"))


@pytest.mark.parametrize(
    "hostport", ["10.0.0.5:5432", "127.0.0.1:5434", "127.0.0.1:5435"]
)
def test_assert_local_rejects_remote_or_proxied_host(hostport):
    with pytest.raises(SystemExit):
        assert_local(make_url(f"postgresql+psycopg2://u:p@{hostport}/biocirv_db"))
