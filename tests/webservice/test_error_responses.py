"""Global error handlers must not return exception text (spec §7 Errors)."""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from ca_biositing.webservice.main import app

_probe = APIRouter(include_in_schema=False)


@_probe.get("/__test__/boom")
def _boom():
    raise RuntimeError("secret internal detail")


@_probe.get("/__test__/dbfail")
def _dbfail():
    raise OperationalError("SELECT secret", {}, Exception("password=hunter2"))


app.include_router(_probe)
client = TestClient(app, raise_server_exceptions=False)


def _assert_opaque(resp, caplog):
    assert resp.status_code == 500
    body = resp.json()
    assert set(body) == {"detail", "ref"}
    assert body["detail"] == "Internal server error"
    assert re.fullmatch(r"[0-9a-f]{32}", body["ref"])
    assert "secret" not in resp.text and "hunter2" not in resp.text
    assert any(body["ref"] in r.getMessage() for r in caplog.records)


def test_unhandled_exception_returns_ref_only(caplog):
    with caplog.at_level(logging.ERROR):
        _assert_opaque(client.get("/__test__/boom"), caplog)


def test_operational_error_returns_ref_only(caplog):
    with caplog.at_level(logging.ERROR):
        _assert_opaque(client.get("/__test__/dbfail"), caplog)
