"""Boot guard (spec §3 Boot guard, proposal §5)."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from ca_biositing.webservice.config import (
    DEFAULT_JWT_SECRET,
    DEFAULT_PORTAL_JWT_SECRET,
    BootConfigError,
    WebServiceConfig,
    check_boot_config,
)

API_KEY = "a" * 40
PORTAL_KEY = "b" * 40


def _cfg(**overrides) -> WebServiceConfig:
    base = dict(
        deployment_env="production",
        jwt_secret_key=API_KEY,
        portal_jwt_secret_key=PORTAL_KEY,
        google_client_id="portal-client.apps.googleusercontent.com",
        server_bind_host="0.0.0.0",
    )
    base.update(overrides)
    return WebServiceConfig(_env_file=None, **base)


def _mcp_cfg(**overrides) -> WebServiceConfig:
    base = dict(
        mcp_enabled=True,
        authkit_domain="https://biocirv.authkit.app",
        mcp_issuer_url="https://biocirv.authkit.app",
        workos_api_key="sk_test_x",
        workos_client_id="client_x",
        mcp_google_client_id="mcp-client.apps.googleusercontent.com",
        mcp_google_client_secret="mcp-secret",
        mcp_resource_url="https://mcp.example.org/mcp",
        mcp_allowed_hosts=["mcp.example.org"],
        mcp_db_url="postgresql://biocirv_mcp_ro:pw@/db?host=/cloudsql/x",
    )
    base.update(overrides)
    return _cfg(**base)


def test_valid_production_config_boots():
    check_boot_config(_cfg())


def test_valid_production_mcp_config_boots():
    check_boot_config(_mcp_cfg())


def test_deployment_env_defaults_to_production(monkeypatch):
    monkeypatch.delenv("DEPLOYMENT_ENV", raising=False)
    assert WebServiceConfig(_env_file=None).deployment_env == "production"


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        ({"dev_mode": True, "server_bind_host": "127.0.0.1"}, "dev_mode"),
        ({"jwt_secret_key": DEFAULT_JWT_SECRET}, "jwt_secret_key"),
        ({"portal_jwt_secret_key": ""}, "portal_jwt_secret_key"),
        ({"portal_jwt_secret_key": DEFAULT_PORTAL_JWT_SECRET}, "portal_jwt_secret_key"),
        ({"portal_jwt_secret_key": DEFAULT_JWT_SECRET}, "portal_jwt_secret_key"),
        ({"portal_jwt_secret_key": API_KEY}, "must differ"),
        ({"google_client_id": ""}, "google_client_id"),
    ],
)
@pytest.mark.parametrize("env", ["staging", "production"])
def test_always_on_conditions_raise_when_deployed(env, overrides, fragment):
    with pytest.raises(BootConfigError, match=fragment):
        check_boot_config(_cfg(deployment_env=env, **overrides))


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        ({"authkit_domain": ""}, "authkit_domain"),
        ({"authkit_domain": "http://biocirv.authkit.app"}, "authkit_domain"),
        ({"workos_api_key": ""}, "workos_api_key"),
        ({"workos_client_id": ""}, "workos_client_id"),
        ({"mcp_issuer_url": "https://mcp.example.org"}, "mcp_issuer_url"),
        ({"mcp_google_client_id": ""}, "mcp_google_client_id"),
        ({"mcp_google_client_secret": ""}, "mcp_google_client_secret"),
        ({"mcp_resource_url": "http://mcp.example.org/mcp"}, "mcp_resource_url"),
        ({"mcp_db_url": ""}, "mcp_db_url"),
        ({"mcp_allowed_hosts": []}, "mcp_allowed_hosts"),
        ({"mcp_allowed_hosts": ["other.example.org"]}, "mcp_allowed_hosts"),
    ],
)
def test_mcp_conditions_raise_only_when_enabled(overrides, fragment):
    with pytest.raises(BootConfigError, match=fragment):
        check_boot_config(_mcp_cfg(**overrides))
    check_boot_config(_mcp_cfg(mcp_enabled=False, **overrides))


def test_errors_are_collected_not_first_only():
    with pytest.raises(BootConfigError) as info:
        check_boot_config(_cfg(google_client_id="", portal_jwt_secret_key=""))
    assert len(info.value.problems) == 2


def test_local_allows_defaults_and_loopback_dev_mode():
    check_boot_config(
        WebServiceConfig(
            _env_file=None,
            deployment_env="local",
            dev_mode=True,
            server_bind_host="127.0.0.1",
        )
    )


@pytest.mark.parametrize("env", ["local", "staging", "production"])
def test_dev_mode_with_public_bind_raises_everywhere(env):
    with pytest.raises(BootConfigError, match="loopback"):
        check_boot_config(_cfg(deployment_env=env, dev_mode=True, server_bind_host="0.0.0.0"))


def test_cloud_run_env_names_are_read(monkeypatch):
    monkeypatch.setenv("DEPLOYMENT_ENV", "staging")
    monkeypatch.setenv("MCP_ENABLED", "false")
    monkeypatch.setenv("SERVER_BIND_HOST", "0.0.0.0")
    monkeypatch.setenv("MCP_RESOURCE_URL", "https://mcp.example.org/mcp")
    monkeypatch.setenv("MCP_ISSUER_URL", "https://biocirv.authkit.app")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", '["mcp.example.org"]')
    monkeypatch.setenv("AUTHKIT_DOMAIN", "https://biocirv.authkit.app")
    monkeypatch.setenv("PORTAL_JWT_SECRET_KEY", PORTAL_KEY)
    monkeypatch.setenv("MCP_GOOGLE_CLIENT_ID", "gid")
    monkeypatch.setenv("MCP_GOOGLE_CLIENT_SECRET", "gsecret")
    monkeypatch.setenv("WORKOS_API_KEY", "sk_x")
    monkeypatch.setenv("WORKOS_CLIENT_ID", "client_x")
    monkeypatch.setenv("MCP_DB_URL", "postgresql://u:p@/db?host=/cloudsql/x")
    cfg = WebServiceConfig(_env_file=None)
    assert cfg.deployment_env == "staging"
    assert cfg.mcp_enabled is False
    assert cfg.server_bind_host == "0.0.0.0"
    assert cfg.mcp_resource_url == "https://mcp.example.org/mcp"
    assert cfg.mcp_issuer_url == "https://biocirv.authkit.app"
    assert cfg.mcp_allowed_hosts == ["mcp.example.org"]
    assert cfg.authkit_domain == "https://biocirv.authkit.app"
    assert cfg.portal_jwt_secret_key == PORTAL_KEY
    assert (cfg.mcp_google_client_id, cfg.mcp_google_client_secret) == ("gid", "gsecret")
    assert (cfg.workos_api_key, cfg.workos_client_id) == ("sk_x", "client_x")
    assert cfg.mcp_db_url.startswith("postgresql://")


def test_mcp_hosts_and_origins_default_to_loopback_only_in_local():
    local = WebServiceConfig(_env_file=None, deployment_env="local")
    assert "localhost:*" in local.mcp_hosts()
    assert "http://localhost:*" in local.mcp_origins()
    prod = _cfg()
    assert prod.mcp_hosts() == []
    assert prod.mcp_origins() == []


def test_importing_main_fails_closed_without_deployment_env():
    env = {k: v for k, v in os.environ.items() if k != "DEPLOYMENT_ENV"}
    env.update({"API_JWT_SECRET_KEY": API_KEY, "GOOGLE_CLIENT_ID": ""})
    proc = subprocess.run(
        [sys.executable, "-c", "import ca_biositing.webservice.main"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "BootConfigError" in proc.stderr
