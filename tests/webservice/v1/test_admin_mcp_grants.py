from __future__ import annotations

import pytest

from ca_biositing.webservice.config import config
from ca_biositing.webservice.main import app
from ca_biositing.webservice.mcp.auth import routes
from ca_biositing.webservice.mcp.auth.workos import WorkOSUnavailable


class FakeWorkOS:
    def __init__(self):
        self.revoked = []
        self.fail = False

    def list_grants(self, api_user_id):
        return [{"granted_scopes": ["openid"], "oauth_resource": "https://mcp.example.org/mcp",
                 "application": {"id": "conn_app_A", "name": "Claude"}}]

    def revoke_all(self, api_user_id):
        if self.fail:
            raise WorkOSUnavailable("down")
        self.revoked.append(api_user_id)
        return 1


@pytest.fixture
def workos(monkeypatch):
    monkeypatch.setattr(config, "mcp_enabled", True)
    fake = FakeWorkOS()
    app.dependency_overrides[routes.get_workos] = lambda: fake
    yield fake
    app.dependency_overrides.pop(routes.get_workos, None)


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def test_list_and_revoke_grants(auth_client, admin_token, regular_user, workos):
    body = auth_client.get(f"/v1/auth/users/{regular_user.id}/mcp-grants", headers=_h(admin_token)).json()
    assert body == [{"application_id": "conn_app_A", "name": "Claude",
                     "oauth_resource": "https://mcp.example.org/mcp", "granted_scopes": ["openid"]}]
    r = auth_client.delete(f"/v1/auth/users/{regular_user.id}/mcp-grants", headers=_h(admin_token))
    assert r.json() == {"revoked": 1} and workos.revoked == [regular_user.id]


def test_grants_require_admin_and_flag(auth_client, user_token, admin_token, regular_user, workos, monkeypatch):
    assert auth_client.get(f"/v1/auth/users/{regular_user.id}/mcp-grants", headers=_h(user_token)).status_code == 403
    monkeypatch.setattr(config, "mcp_enabled", False)
    assert auth_client.get(f"/v1/auth/users/{regular_user.id}/mcp-grants", headers=_h(admin_token)).status_code == 404


def test_workos_outage_is_503_with_ref(auth_client, admin_token, regular_user, workos):
    workos.fail = True
    r = auth_client.delete(f"/v1/auth/users/{regular_user.id}/mcp-grants", headers=_h(admin_token))
    assert r.status_code == 503 and r.json()["ref"]


@pytest.mark.parametrize("change", [{"disabled": True}, {"email": "moved@example.org"}])
def test_disable_or_email_change_revokes(auth_client, admin_token, regular_user, workos, change):
    r = auth_client.patch(f"/v1/auth/users/{regular_user.id}", json=change, headers=_h(admin_token))
    assert r.status_code == 200 and r.json()["mcp_grants_revoked"] is True
    assert workos.revoked == [regular_user.id]


def test_revocation_failure_is_reported_not_rolled_back(auth_client, admin_token, regular_user, workos):
    workos.fail = True
    r = auth_client.patch(f"/v1/auth/users/{regular_user.id}", json={"disabled": True}, headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["disabled"] is True and r.json()["mcp_grants_revoked"] is False


def test_other_changes_do_not_revoke(auth_client, admin_token, regular_user, workos):
    r = auth_client.patch(f"/v1/auth/users/{regular_user.id}", json={"full_name": "X"}, headers=_h(admin_token))
    assert r.json()["mcp_grants_revoked"] is None and workos.revoked == []


def test_revoke_response_schema_is_documented():
    from fastapi.openapi.utils import get_openapi

    spec = get_openapi(title="t", version="1", routes=app.routes)
    content = spec["paths"]["/v1/auth/users/{user_id}/mcp-grants"]["delete"]["responses"]["200"]["content"]
    ref = content["application/json"]["schema"]["$ref"].rsplit("/", 1)[1]
    assert spec["components"]["schemas"][ref]["properties"]["revoked"]["type"] == "integer"
