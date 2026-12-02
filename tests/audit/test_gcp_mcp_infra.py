"""Unit tests for MCP secrets and Cloud SQL users in the GCP Pulumi infrastructure."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from tests.audit.test_gcp_dashboard_iam import ResourceRecorder, _install_pulumi_mocks


def _create_secrets(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> tuple[ResourceRecorder, object]:
    recorder = _install_pulumi_mocks(monkeypatch, deploy_env=deploy_env)
    iam = sys.modules["iam"]
    secret_manager = sys.modules["secret_manager"]
    iam_res = iam.create_service_accounts()
    fake_sql = SimpleNamespace(instance=SimpleNamespace(name=f"biocirv-{deploy_env}"))
    secrets = secret_manager.create_secrets(
        fake_sql, service_accounts=iam_res.service_accounts
    )
    return recorder, secrets


def _secret_ids(recorder: ResourceRecorder) -> set[str]:
    return {str(s["secret_id"]) for s in recorder.by_kind("Secret")}


def _versioned_secret_ids(recorder: ResourceRecorder) -> set[str]:
    return {
        str(v["secret"]).rsplit("/", 1)[-1] for v in recorder.by_kind("SecretVersion")
    }


def test_mcp_secrets_created(monkeypatch: pytest.MonkeyPatch) -> None:
    """Generated MCP/portal keys get versions; MCP Google OAuth secrets stay empty."""
    recorder, secrets = _create_secrets(monkeypatch, "staging")

    generated = [
        "biocirv-staging-portal-jwt-secret-key",
        "biocirv-staging-mcp-consent-signing-key",
    ]
    manual = [
        "biocirv-staging-mcp-google-client-id",
        "biocirv-staging-mcp-google-client-secret",
    ]
    assert set(generated + manual) <= _secret_ids(recorder)

    for name in ("portal-jwt-secret-key", "mcp-consent-signing-key"):
        assert recorder.find("RandomPassword", name)["length"] == 64

    versioned = _versioned_secret_ids(recorder)
    assert set(generated) <= versioned
    assert not set(manual) & versioned

    assert str(secrets.portal_jwt_secret_sm.secret_id) == generated[0]
    assert str(secrets.mcp_consent_key_sm.secret_id) == generated[1]
    assert str(secrets.mcp_google_client_id_secret.secret_id) == manual[0]
    assert str(secrets.mcp_google_client_secret_secret.secret_id) == manual[1]


def test_mcp_ro_user_and_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """biocirv_mcp_ro gets a Cloud SQL login and a password secret."""
    recorder, secrets = _create_secrets(monkeypatch, "staging")

    user = recorder.find("SqlUser", "ro-user-biocirv_mcp_ro")
    assert user["name"] == "biocirv_mcp_ro"
    assert "biocirv-staging-ro-biocirv_mcp_ro" in _secret_ids(recorder)
    assert (
        str(secrets.readonly_secrets["biocirv_mcp_ro"].secret_id)
        == "biocirv-staging-ro-biocirv_mcp_ro"
    )


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_test_cleanup_user_only_in_staging(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """biocirv_test_cleanup login and secret exist only in staging."""
    recorder, secrets = _create_secrets(monkeypatch, deploy_env)

    user_names = {u["name"] for u in recorder.by_kind("SqlUser")}
    secret_id = f"biocirv-{deploy_env}-test-cleanup-biocirv_test_cleanup"

    if deploy_env == "staging":
        assert "biocirv_test_cleanup" in user_names
        assert secret_id in _secret_ids(recorder)
        assert secret_id in _versioned_secret_ids(recorder)
        assert set(secrets.test_cleanup_secrets) == {"biocirv_test_cleanup"}
    else:
        assert "biocirv_test_cleanup" not in user_names
        assert not any("test-cleanup" in sid for sid in _secret_ids(recorder))
        assert secrets.test_cleanup_secrets == {}


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_dashboards_publisher_not_granted_mcp_ro_secret(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """No SecretIamMember targets the biocirv_mcp_ro password secret."""
    recorder, _ = _create_secrets(monkeypatch, deploy_env)

    targets = {str(m["secret_id"]) for m in recorder.by_kind("SecretIamMember")}
    assert targets == {f"biocirv-{deploy_env}-ro-biocirv_readonly"}
