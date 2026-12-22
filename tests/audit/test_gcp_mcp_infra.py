"""Unit tests for MCP secrets and Cloud SQL users in the GCP Pulumi infrastructure."""

from __future__ import annotations

import importlib
import sys
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from tests.audit.test_gcp_dashboard_iam import (
    FakeOutput,
    ResourceRecorder,
    _install_pulumi_mocks,
)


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
    """The portal key gets a version; MCP Google OAuth secrets stay empty."""
    recorder, secrets = _create_secrets(monkeypatch, "staging")

    generated = ["biocirv-staging-portal-jwt-secret-key"]
    manual = [
        "biocirv-staging-mcp-google-client-id",
        "biocirv-staging-mcp-google-client-secret",
    ]
    assert set(generated + manual) <= _secret_ids(recorder)

    assert recorder.find("RandomPassword", "portal-jwt-secret-key")["length"] == 64

    versioned = _versioned_secret_ids(recorder)
    assert set(generated) <= versioned
    assert not set(manual) & versioned

    assert str(secrets.portal_jwt_secret_sm.secret_id) == generated[0]
    assert str(secrets.mcp_google_client_id_secret.secret_id) == manual[0]
    assert str(secrets.mcp_google_client_secret_secret.secret_id) == manual[1]


def test_mcp_ro_user_and_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """biocirv_mcp_ro gets a Cloud SQL login and a password secret."""
    recorder, secrets = _create_secrets(monkeypatch, "staging")

    user = recorder.find("SqlUser", "ro-user-biocirv_mcp_ro")
    assert user["name"] == "biocirv_mcp_ro"
    assert user["database_roles"] == ["pg_read_all_settings"]
    assert "database_roles" not in recorder.find(
        "SqlUser", "ro-user-biocirv_readonly"
    )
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
        tc_user = recorder.find("SqlUser", "test-cleanup-user-biocirv_test_cleanup")
        assert tc_user["database_roles"] == ["pg_read_all_settings"]
        assert secret_id in _secret_ids(recorder)
        assert secret_id in _versioned_secret_ids(recorder)
        assert set(secrets.test_cleanup_secrets) == {"biocirv_test_cleanup"}
    else:
        assert "biocirv_test_cleanup" not in user_names
        assert not any("test-cleanup" in sid for sid in _secret_ids(recorder))
        assert secrets.test_cleanup_secrets == {}


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_no_mcp_consent_signing_key(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """WorkOS AuthKit (#636) shows consent, so no consent signing key is provisioned."""
    recorder, _ = _create_secrets(monkeypatch, deploy_env)

    assert not any("consent" in sid for sid in _secret_ids(recorder))
    assert not any(
        "consent" in p["resource_name"] for p in recorder.by_kind("RandomPassword")
    )


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_dashboards_publisher_not_granted_mcp_ro_secret(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """No SecretIamMember targets the biocirv_mcp_ro password secret."""
    recorder, _ = _create_secrets(monkeypatch, deploy_env)

    targets = {str(m["secret_id"]) for m in recorder.by_kind("SecretIamMember")}
    assert targets == {f"biocirv-{deploy_env}-ro-biocirv_readonly"}


def _args(**kwargs: Any) -> SimpleNamespace:
    return SimpleNamespace(**kwargs)


class _RecordingModule(SimpleNamespace):
    """Mocked pulumi_gcp submodule: listed resources are recorded, *Args are namespaces."""

    def __init__(self, resources: dict[str, Any]) -> None:
        super().__init__(**resources)

    def __getattr__(self, name: str) -> Any:
        if name.endswith("Args"):
            return _args
        raise AttributeError(name)


def _install_cloud_run_mocks(recorder: ResourceRecorder) -> None:
    gcp_mod = sys.modules["pulumi_gcp"]

    def _make_service(resource_name: str, **kwargs: Any) -> SimpleNamespace:
        return recorder.record(
            "CloudRunService",
            resource_name,
            uri=FakeOutput(f"https://{kwargs['name']}-hash.a.run.app"),
            **kwargs,
        )

    def _rec(kind: str, builder: Any = None) -> type:
        def _new(cls: type, resource_name: str, **kwargs: Any) -> Any:
            if builder is not None:
                return builder(resource_name, **kwargs)
            return recorder.record(kind, resource_name, **kwargs)

        return type(kind, (), {"__new__": _new})

    gcp_mod.cloudrunv2 = _RecordingModule(  # type: ignore[attr-defined]
        {
            "Service": _rec("CloudRunService", _make_service),
            "Job": _rec("CloudRunJob"),
            "ServiceIamMember": _rec("CloudRunServiceIamMember"),
        }
    )


def _create_cloud_run(
    monkeypatch: pytest.MonkeyPatch,
    deploy_env: str,
    admin_email: str = "admin@example.org",
    google_oauth_configured: str | None = None,
    workos_configured: str | None = None,
    authkit_domain: str | None = None,
) -> tuple[ResourceRecorder, object, object]:
    monkeypatch.setenv("ADMIN_EMAIL", admin_email)
    for var, value in (
        ("MCP_GOOGLE_OAUTH_CONFIGURED", google_oauth_configured),
        ("WORKOS_CONFIGURED", workos_configured),
    ):
        if value is None:
            monkeypatch.delenv(var, raising=False)
        else:
            monkeypatch.setenv(var, value)
    recorder, secrets = _create_secrets(monkeypatch, deploy_env)
    # Pin the domain so tests don't depend on what AUTHKIT_DOMAINS records.
    monkeypatch.setattr(sys.modules["config"], "AUTHKIT_DOMAIN", authkit_domain)
    _install_cloud_run_mocks(recorder)
    monkeypatch.delitem(sys.modules, "cloud_run", raising=False)
    cloud_run = importlib.import_module("cloud_run")
    monkeypatch.setitem(sys.modules, "cloud_run", cloud_run)

    iam_res = sys.modules["iam"].create_service_accounts()
    fake_sql = SimpleNamespace(
        instance=SimpleNamespace(
            name=f"biocirv-{deploy_env}",
            connection_name=FakeOutput(f"biocirv-470318:us-west1:biocirv-{deploy_env}"),
        )
    )
    cr = cloud_run.create_cloud_run_resources(fake_sql, secrets, iam_res)
    return recorder, secrets, cr


def _webservice(recorder: ResourceRecorder) -> SimpleNamespace:
    return recorder.find("CloudRunService", "webservice")["template"]


def _webservice_envs(recorder: ResourceRecorder) -> dict[str, str]:
    container = _webservice(recorder).containers[0]
    return {e.name: str(e.value) for e in container.envs}


def _webservice_command(recorder: ResourceRecorder) -> str:
    return str(_webservice(recorder).containers[0].args[2])


def test_webservice_mcp_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Webservice carries MCP static envs and exports MCP secrets in its start command."""
    recorder, _, _ = _create_cloud_run(monkeypatch, "staging")

    envs = _webservice_envs(recorder)
    assert envs["DEPLOYMENT_ENV"] == "staging"
    assert envs["MCP_ENABLED"] == "false"
    assert envs["SERVER_BIND_HOST"] == "0.0.0.0"

    command = _webservice_command(recorder)
    assert "export PORTAL_JWT_SECRET_KEY=" in command
    assert "MCP_CONSENT_SIGNING_KEY" not in command
    assert "export MCP_DB_URL=" in command
    assert "biocirv_mcp_ro:" in command
    assert "?host=/cloudsql/" in command
    assert command.endswith(
        "exec uvicorn ca_biositing.webservice.main:app --host 0.0.0.0 --port 8080"
    )

    mounted = {str(v.secret.secret) for v in _webservice(recorder).volumes if getattr(v, "secret", None)}
    assert {
        "projects/biocirv-470318/secrets/biocirv-staging-portal-jwt-secret-key",
        "projects/biocirv-470318/secrets/biocirv-staging-ro-biocirv_mcp_ro",
    } <= mounted


def test_webservice_depends_on_mcp_secret_versions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Webservice waits for the MCP secret versions it mounts as `latest`."""
    recorder, _, _ = _create_cloud_run(monkeypatch, "staging")

    depends_on = recorder.find("CloudRunService", "webservice")["opts"].depends_on
    for name in (
        "portal-jwt-secret-version",
        "ro-password-version-biocirv_mcp_ro",
    ):
        version = recorder.find("SecretVersion", name)["instance"]
        assert any(dep is version for dep in depends_on), name


def _assert_mcp_urls(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str, host: str
) -> None:
    recorder, _, cr = _create_cloud_run(monkeypatch, deploy_env)

    envs = _webservice_envs(recorder)
    assert envs["MCP_RESOURCE_URL"] == f"https://{host}/mcp"
    assert envs["MCP_ISSUER_URL"] == f"https://{host}"
    assert envs["MCP_ALLOWED_HOSTS"] == f'["{host}"]'
    assert envs["DEPLOYMENT_ENV"] == deploy_env
    assert recorder.by_kind("DomainMapping") == []
    assert not hasattr(cr, "domain_mapping")


def test_staging_mcp_urls_use_mcp_staging_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Staging MCP URLs use the manually mapped mcp-staging.calbioscape.org host."""
    _assert_mcp_urls(monkeypatch, "staging", "mcp-staging.calbioscape.org")


def test_production_mcp_urls_use_mcp_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production MCP URLs use the manually mapped mcp.calbioscape.org host."""
    _assert_mcp_urls(monkeypatch, "production", "mcp.calbioscape.org")


@pytest.mark.parametrize("configured", [None, "true"])
def test_webservice_omits_mcp_google_mounts_until_configured(
    monkeypatch: pytest.MonkeyPatch, configured: str | None
) -> None:
    """Versionless MCP Google secrets are mounted only once MCP_GOOGLE_OAUTH_CONFIGURED=true."""
    recorder, _, _ = _create_cloud_run(
        monkeypatch, "staging", google_oauth_configured=configured
    )

    template = _webservice(recorder)
    mounted = {str(v.secret.secret) for v in template.volumes if getattr(v, "secret", None)}
    google = {
        "projects/biocirv-470318/secrets/biocirv-staging-mcp-google-client-id",
        "projects/biocirv-470318/secrets/biocirv-staging-mcp-google-client-secret",
    }
    command = _webservice_command(recorder)
    mount_paths = {m.mount_path for m in template.containers[0].volume_mounts}
    if configured == "true":
        assert google <= mounted
        assert "export MCP_GOOGLE_CLIENT_ID=" in command
        assert "export MCP_GOOGLE_CLIENT_SECRET=" in command
        assert {
            "/secrets/mcp-google-client-id",
            "/secrets/mcp-google-client-secret",
        } <= mount_paths
    else:
        assert not google & mounted
        assert "MCP_GOOGLE_CLIENT_ID" not in command
        assert not any("mcp-google" in p for p in mount_paths)


def test_seed_admin_passes_email(monkeypatch: pytest.MonkeyPatch) -> None:
    """Seed-admin job receives ADMIN_EMAIL as an env var and passes it via --email."""
    recorder, _, _ = _create_cloud_run(
        monkeypatch, "staging", admin_email="ops@example.org"
    )

    container = recorder.find("CloudRunJob", "seed-admin-job")["template"].template.containers[0]
    assert '--email "$ADMIN_EMAIL"' in str(container.args[2])
    envs = {e.name: str(e.value) for e in container.envs}
    assert envs["ADMIN_EMAIL"] == "ops@example.org"


@pytest.mark.parametrize("admin_email", [None, "", "   "])
def test_pulumi_program_requires_admin_email(
    monkeypatch: pytest.MonkeyPatch, admin_email: str | None
) -> None:
    """deploy.pulumi_program() fails fast when ADMIN_EMAIL is unset, empty, or blank."""
    if admin_email is None:
        monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    else:
        monkeypatch.setenv("ADMIN_EMAIL", admin_email)
    _install_pulumi_mocks(monkeypatch, deploy_env="staging")
    enabled: list[bool] = []
    stubs = {
        "apis": {"enable_apis": lambda: enabled.append(True)},
        "artifact_registry": {
            "create_artifact_registry": None,
            "create_quayio_registry": None,
        },
        "storage": {"create_storage_resources": None},
        "networking": {"create_cloud_nat": None},
        "cloud_run": {"create_cloud_run_resources": None},
    }
    for stub_name, attrs in stubs.items():
        stub = ModuleType(stub_name)
        for attr, value in attrs.items():
            setattr(stub, attr, value)
        monkeypatch.setitem(sys.modules, stub_name, stub)
    monkeypatch.delitem(sys.modules, "deploy", raising=False)
    deploy_mod = importlib.import_module("deploy")

    with pytest.raises(ValueError, match="ADMIN_EMAIL"):
        deploy_mod.pulumi_program()
    assert enabled == []


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_migration_job_runs_role_checks_after_upgrade(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """The migrate job fails if either role check fails after `alembic upgrade head`."""
    recorder, _, _ = _create_cloud_run(monkeypatch, deploy_env)

    container = recorder.find("CloudRunJob", "migration-job")["template"].template.containers[0]
    command = str(container.args[2])
    upgrade = command.index("alembic upgrade head")
    url = command.index(
        "export DATABASE_URL=postgresql+psycopg2://${DB_USER}:${DB_PASS}"
        "@/${POSTGRES_DB}?host=/cloudsql/${INSTANCE_CONNECTION_NAME}"
    )
    auth_check = command.index("&& python scripts/check_readonly_auth_grants.py")
    roles_check = command.index("&& python scripts/check_mcp_roles.py")
    assert upgrade < url < auth_check < roles_check
    assert ("--production" in command) == (deploy_env == "production")


WORKOS_SECRETS = {
    "biocirv-{env}-workos-api-key",
    "biocirv-{env}-workos-client-id",
}


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_workos_secrets_created_without_versions(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """WorkOS API key and client ID secrets exist and are filled in by hand."""
    recorder, secrets = _create_secrets(monkeypatch, deploy_env)

    expected = {s.format(env=deploy_env) for s in WORKOS_SECRETS}
    assert expected <= _secret_ids(recorder)
    assert not expected & _versioned_secret_ids(recorder)
    assert str(secrets.workos_api_key_secret.secret_id) == (
        f"biocirv-{deploy_env}-workos-api-key"
    )
    assert str(secrets.workos_client_id_secret.secret_id) == (
        f"biocirv-{deploy_env}-workos-client-id"
    )


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_dashboards_publisher_not_granted_workos_secrets(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """No per-secret IAM grant targets the WorkOS secrets."""
    recorder, _ = _create_secrets(monkeypatch, deploy_env)

    targets = {str(m["secret_id"]) for m in recorder.by_kind("SecretIamMember")}
    assert not any("workos" in t for t in targets)


@pytest.mark.parametrize("configured", [None, "", "false", "true", "TRUE"])
def test_webservice_mounts_workos_secrets_only_when_configured(
    monkeypatch: pytest.MonkeyPatch, configured: str | None
) -> None:
    """Versionless WorkOS secrets are mounted only once WORKOS_CONFIGURED=true."""
    recorder, _, _ = _create_cloud_run(
        monkeypatch, "staging", workos_configured=configured
    )

    template = _webservice(recorder)
    mounted = {
        str(v.secret.secret) for v in template.volumes if getattr(v, "secret", None)
    }
    workos = {
        f"projects/biocirv-470318/secrets/{s.format(env='staging')}"
        for s in WORKOS_SECRETS
    }
    command = _webservice_command(recorder)
    mount_paths = {m.mount_path for m in template.containers[0].volume_mounts}
    if configured is not None and configured.lower() == "true":
        assert workos <= mounted
        assert "export WORKOS_API_KEY=$(cat /secrets/workos-api-key/value)" in command
        assert (
            "export WORKOS_CLIENT_ID=$(cat /secrets/workos-client-id/value)" in command
        )
        assert {"/secrets/workos-api-key", "/secrets/workos-client-id"} <= mount_paths
    else:
        assert not workos & mounted
        assert "WORKOS_" not in command
        assert not any("workos" in p for p in mount_paths)


@pytest.mark.parametrize("deploy_env", ["staging", "production"])
def test_workos_secrets_mounted_only_on_webservice(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str
) -> None:
    """Only the webservice ever mounts the WorkOS secrets (proposal §3)."""
    recorder, _, _ = _create_cloud_run(
        monkeypatch, deploy_env, workos_configured="true"
    )

    def _workos_mounts(template: Any) -> set[str]:
        return {
            str(v.secret.secret)
            for v in (template.volumes or [])
            if getattr(v, "secret", None) and "workos" in str(v.secret.secret)
        }

    services = recorder.by_kind("CloudRunService")
    jobs = recorder.by_kind("CloudRunJob")
    assert len(services) > 1 and jobs
    for svc in services:
        mounts = _workos_mounts(svc["template"])
        if svc["resource_name"] == "webservice":
            assert len(mounts) == 2
        else:
            assert not mounts, svc["resource_name"]
    for job in jobs:
        assert not _workos_mounts(job["template"].template), job["resource_name"]


@pytest.mark.parametrize(
    ("deploy_env", "host"),
    [
        ("staging", "mcp-staging.calbioscape.org"),
        ("production", "mcp.calbioscape.org"),
    ],
)
def test_authkit_domain_unset_keeps_issuer_on_mcp_host(
    monkeypatch: pytest.MonkeyPatch, deploy_env: str, host: str
) -> None:
    """Until a stack's AuthKit domain is recorded, no AUTHKIT_DOMAIN env is set."""
    recorder, _, _ = _create_cloud_run(monkeypatch, deploy_env)

    envs = _webservice_envs(recorder)
    assert "AUTHKIT_DOMAIN" not in envs
    assert envs["MCP_ISSUER_URL"] == f"https://{host}"


def test_authkit_domain_sets_env_and_issuer(monkeypatch: pytest.MonkeyPatch) -> None:
    """A recorded AuthKit domain is exported and becomes MCP_ISSUER_URL."""
    recorder, _, _ = _create_cloud_run(
        monkeypatch, "staging", authkit_domain="https://biocirv-staging.authkit.app"
    )

    envs = _webservice_envs(recorder)
    assert envs["AUTHKIT_DOMAIN"] == "https://biocirv-staging.authkit.app"
    assert envs["MCP_ISSUER_URL"] == "https://biocirv-staging.authkit.app"
    assert envs["MCP_RESOURCE_URL"] == "https://mcp-staging.calbioscape.org/mcp"


@pytest.mark.parametrize(
    "domain",
    [
        "http://biocirv.authkit.app",
        "https://biocirv.authkit.app/",
        "https://biocirv.authkit.app/path",
        "biocirv.authkit.app",
        "https://biocirv.authkit.app?",
        "https://biocirv.authkit.app#",
        " https://biocirv.authkit.app",
    ],
)
def test_authkit_domain_must_be_bare_https_origin(
    monkeypatch: pytest.MonkeyPatch, domain: str
) -> None:
    """AuthKit domains must be exact https origins: they are compared as issuers."""
    _install_pulumi_mocks(monkeypatch, deploy_env="staging")
    with pytest.raises(ValueError, match="AUTHKIT_DOMAIN"):
        sys.modules["config"].validate_authkit_domain(domain)


def test_recorded_authkit_domains_are_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every AuthKit domain recorded in config.py passes validation."""
    _install_pulumi_mocks(monkeypatch, deploy_env="staging")
    config = sys.modules["config"]
    assert set(config.AUTHKIT_DOMAINS) == {"staging", "production"}
    for domain in config.AUTHKIT_DOMAINS.values():
        if domain is not None:
            config.validate_authkit_domain(domain)
