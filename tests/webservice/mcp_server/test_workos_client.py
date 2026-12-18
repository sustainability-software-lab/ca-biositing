from __future__ import annotations

import json

import httpx
import pytest

from ca_biositing.webservice.mcp.auth.workos import WorkOSClient, WorkOSRejected, WorkOSUnavailable


def _client(handler):
    seen = []

    def record(request):
        seen.append(request)
        return handler(request)

    return WorkOSClient("sk_test", transport=httpx.MockTransport(record)), seen


def test_complete_sends_only_id_and_email():
    c, seen = _client(lambda r: httpx.Response(200, json={"redirect_uri": "https://x.authkit.app/cb?c=1"}))
    assert c.complete("ext_1", 42, "a@example.org") == "https://x.authkit.app/cb?c=1"
    req = seen[0]
    assert (req.method, req.url.path) == ("POST", "/authkit/oauth2/complete")
    assert req.headers["authorization"] == "Bearer sk_test"
    assert json.loads(req.content) == {"external_auth_id": "ext_1", "user": {"id": "42", "email": "a@example.org"}}


def test_complete_4xx_is_rejected_5xx_and_network_unavailable():
    c, _ = _client(lambda r: httpx.Response(400, json={"error": "invalid"}))
    with pytest.raises(WorkOSRejected):
        c.complete("ext_1", 1, "a@example.org")
    c, _ = _client(lambda r: httpx.Response(502))
    with pytest.raises(WorkOSUnavailable):
        c.complete("ext_1", 1, "a@example.org")

    def boom(r):
        raise httpx.ConnectError("down")

    c, _ = _client(boom)
    with pytest.raises(WorkOSUnavailable):
        c.complete("ext_1", 1, "a@example.org")


def test_revoke_all_uses_application_id_and_paginates():
    pages = {
        None: {"data": [{"id": "authorized_connect_app_1", "application": {"id": "conn_app_A", "name": "A"}}],
               "list_metadata": {"after": "authorized_connect_app_1"}},
        "authorized_connect_app_1": {"data": [{"id": "authorized_connect_app_2",
                                               "application": {"id": "conn_app_B", "name": "B"}}],
                                     "list_metadata": {"after": None}},
    }

    def handler(r):
        if r.url.path == "/user_management/users/external_id/42":
            return httpx.Response(200, json={"id": "user_W"})
        if r.method == "GET" and r.url.path == "/user_management/users/user_W/authorized_applications":
            return httpx.Response(200, json=pages[r.url.params.get("after")])
        if r.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(500)

    c, seen = _client(handler)
    assert c.revoke_all(42) == 2
    deletes = [r.url.path for r in seen if r.method == "DELETE"]
    assert deletes == [
        "/user_management/users/user_W/authorized_applications/conn_app_A",
        "/user_management/users/user_W/authorized_applications/conn_app_B",
    ]


def test_unknown_external_id_means_no_grants():
    c, _ = _client(lambda r: httpx.Response(404))
    assert c.list_grants(42) == []
    assert c.revoke_all(42) == 0
