"""Configuration for CA Biositing Web Service.

This module provides API-specific configuration using Pydantic Settings.
"""

from __future__ import annotations

from typing import List, Literal
from urllib.parse import urlsplit

from ca_biositing.webservice._version import __version__ as _pkg_version

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "changeme-only-for-local-dev-do-not-use-in-prod!!"
DEFAULT_PORTAL_JWT_SECRET = "changeme-portal-only-for-local-dev-do-not-use-in-prod!!"
LOOPBACK_BIND_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
LOCAL_MCP_HOSTS = ("localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*", "[::1]", "[::1]:*")
LOCAL_MCP_ORIGINS = ("http://localhost:*", "http://127.0.0.1:*", "http://[::1]:*")


def _env(name: str) -> AliasChoices:
    """Accept the field name, the API_-prefixed name, and the bare name Cloud Run sets."""
    return AliasChoices(name, f"API_{name.upper()}", name.upper())


class WebServiceConfig(BaseSettings):
    """Configuration for the web service.

    Attributes:
        api_title: Title for the API
        api_description: Description for the API
        api_version: Version of the API
        cors_origins: List of allowed CORS origins
        cors_allow_credentials: Whether to allow credentials in CORS
        cors_allow_methods: Allowed HTTP methods for CORS
        cors_allow_headers: Allowed headers for CORS
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_prefix="API_",
    )

    api_title: str = "CA Biositing API"
    api_description: str = "REST API for CA Biositing bioeconomy data"
    api_version: str = _pkg_version

    # CORS configuration
    cors_origins: List[str] = [
        "http://localhost:3000",  # React default
        "http://localhost:5173",  # Vite default
        "http://localhost:8000",  # Local FastAPI & dashboard host
        "http://127.0.0.1:8000",  # Local FastAPI loopback
        "http://localhost:8080",  # Alternative frontend port
        "null",  # Standalone file:// dashboard origin
    ]

    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = ["*"]
    cors_allow_headers: List[str] = ["*"]

    # JWT authentication configuration
    # Override API_JWT_SECRET_KEY in production via GCP Secret Manager.
    # The default is a clearly-labeled dev-only value that satisfies the min_length
    # constraint; a runtime warning is emitted in main.py when it is still in use.
    jwt_secret_key: str = Field(
        default=DEFAULT_JWT_SECRET,
        min_length=32,
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30
    # Defaults to False for local HTTP dev. Cloud Run must set API_JWT_COOKIE_SECURE=true.
    jwt_cookie_secure: bool = False

    # Isolated BioCirV Portal Auth, 2-Role RBAC & GCS Dashboard configuration
    google_client_id: str = Field(
        default="",
        validation_alias=AliasChoices(
            "google_client_id", "API_GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_ID"
        ),
    )
    dashboard_allowed_domains: list[str] = Field(
        default=["lbl.gov", "ucdavis.edu", "beamcircular.org"],
        validation_alias=AliasChoices(
            "dashboard_allowed_domains",
            "API_DASHBOARD_ALLOWED_DOMAINS",
            "DASHBOARD_ALLOWED_DOMAINS",
        ),
    )
    dashboard_allowed_emails: list[str] = Field(
        default=[],
        validation_alias=AliasChoices(
            "dashboard_allowed_emails",
            "API_DASHBOARD_ALLOWED_EMAILS",
            "DASHBOARD_ALLOWED_EMAILS",
        ),
    )
    dashboard_admin_emails: list[str] = Field(
        default=[
            "petersmith@lbl.gov",
            "rebecca@bexodim.com",
            "meiligong@lbl.gov",
        ],
        validation_alias=AliasChoices(
            "dashboard_admin_emails",
            "API_DASHBOARD_ADMIN_EMAILS",
            "DASHBOARD_ADMIN_EMAILS",
        ),
    )
    require_dashboard_auth: bool = Field(
        default=True,
        validation_alias=AliasChoices(
            "require_dashboard_auth",
            "API_REQUIRE_DASHBOARD_AUTH",
            "REQUIRE_DASHBOARD_AUTH",
        ),
    )
    dashboards_bucket_name: str = Field(
        default="",
        validation_alias=AliasChoices(
            "dashboards_bucket_name",
            "API_DASHBOARDS_BUCKET_NAME",
            "DASHBOARDS_BUCKET_NAME",
        ),
    )
    dashboards_gcs_prefix: str = Field(
        default="dashboards/staging/latest",
        validation_alias=AliasChoices(
            "dashboards_gcs_prefix",
            "API_DASHBOARDS_GCS_PREFIX",
            "DASHBOARDS_GCS_PREFIX",
        ),
    )

    # Open public API (/v1/public, /v1/geospatial) IP rate limit (requests per 60s window)
    public_rate_limit_per_minute: int = Field(
        default=120,
        ge=1,
        validation_alias=AliasChoices(
            "public_rate_limit_per_minute",
            "API_PUBLIC_RATE_LIMIT_PER_MINUTE",
            "PUBLIC_RATE_LIMIT_PER_MINUTE",
        ),
    )
    # Only trust X-Forwarded-For when deployed behind a trusted reverse proxy
    # (e.g. Cloud Run / GFE) that appends the real client IP as the rightmost hop.
    public_rate_limit_trust_x_forwarded_for: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "public_rate_limit_trust_x_forwarded_for",
            "API_PUBLIC_RATE_LIMIT_TRUST_X_FORWARDED_FOR",
            "PUBLIC_RATE_LIMIT_TRUST_X_FORWARDED_FOR",
        ),
    )
    public_rate_limit_trusted_proxy_hops: int = Field(
        default=1,
        ge=1,
        validation_alias=AliasChoices(
            "public_rate_limit_trusted_proxy_hops",
            "API_PUBLIC_RATE_LIMIT_TRUSTED_PROXY_HOPS",
            "PUBLIC_RATE_LIMIT_TRUSTED_PROXY_HOPS",
        ),
    )

    # Deployment and MCP (spec §3 Configuration; proposal §5)
    deployment_env: Literal["local", "staging", "production"] = Field(
        default="production", validation_alias=_env("deployment_env")
    )
    dev_mode: bool = Field(default=False, validation_alias=_env("dev_mode"))
    server_bind_host: str = Field(default="127.0.0.1", validation_alias=_env("server_bind_host"))
    portal_jwt_secret_key: str = Field(
        default=DEFAULT_PORTAL_JWT_SECRET, validation_alias=_env("portal_jwt_secret_key")
    )
    mcp_enabled: bool = Field(default=False, validation_alias=_env("mcp_enabled"))
    mcp_resource_url: str = Field(
        default="http://localhost:8000/mcp", validation_alias=_env("mcp_resource_url")
    )
    mcp_issuer_url: str = Field(default="", validation_alias=_env("mcp_issuer_url"))
    authkit_domain: str = Field(default="", validation_alias=_env("authkit_domain"))
    workos_api_key: str = Field(default="", validation_alias=_env("workos_api_key"))
    workos_client_id: str = Field(default="", validation_alias=_env("workos_client_id"))
    mcp_google_client_id: str = Field(default="", validation_alias=_env("mcp_google_client_id"))
    mcp_google_client_secret: str = Field(
        default="", validation_alias=_env("mcp_google_client_secret")
    )
    mcp_allowed_hosts: List[str] = Field(default=[], validation_alias=_env("mcp_allowed_hosts"))
    mcp_allowed_origins: List[str] = Field(
        default=[], validation_alias=_env("mcp_allowed_origins")
    )
    mcp_db_url: str = Field(default="", validation_alias=_env("mcp_db_url"))
    mcp_rate_limit_per_minute: int = Field(
        default=60, ge=1, validation_alias=_env("mcp_rate_limit_per_minute")
    )

    def mcp_hosts(self) -> list[str]:
        if self.mcp_allowed_hosts or self.deployment_env != "local":
            return list(self.mcp_allowed_hosts)
        return list(LOCAL_MCP_HOSTS)

    def mcp_origins(self) -> list[str]:
        if self.mcp_allowed_origins or self.deployment_env != "local":
            return list(self.mcp_allowed_origins)
        return list(LOCAL_MCP_ORIGINS)


class BootConfigError(RuntimeError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("Unsafe configuration:\n- " + "\n- ".join(problems))


def _https(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname)


def check_boot_config(cfg: WebServiceConfig) -> None:
    """Raise BootConfigError listing every unsafe setting (spec §3 Boot guard)."""
    problems: list[str] = []
    if cfg.dev_mode and cfg.server_bind_host not in LOOPBACK_BIND_HOSTS:
        problems.append("dev_mode requires a loopback server_bind_host")
    if cfg.deployment_env != "local":
        if cfg.dev_mode:
            problems.append("dev_mode is only allowed when deployment_env=local")
        known = {"", DEFAULT_JWT_SECRET, DEFAULT_PORTAL_JWT_SECRET}
        if cfg.jwt_secret_key in known:
            problems.append("jwt_secret_key is empty or a known default")
        if cfg.portal_jwt_secret_key in known:
            problems.append("portal_jwt_secret_key is empty or a known default")
        elif cfg.portal_jwt_secret_key == cfg.jwt_secret_key:
            problems.append("portal_jwt_secret_key must differ from jwt_secret_key")
        if not cfg.google_client_id:
            problems.append("google_client_id (portal) is empty")
        if cfg.mcp_enabled:
            if not _https(cfg.authkit_domain):
                problems.append("authkit_domain must be an https URL")
            if not cfg.workos_api_key:
                problems.append("workos_api_key is empty")
            if not cfg.workos_client_id:
                problems.append("workos_client_id is empty")
            if cfg.mcp_issuer_url != cfg.authkit_domain:
                problems.append("mcp_issuer_url must equal authkit_domain")
            if not cfg.mcp_google_client_id:
                problems.append("mcp_google_client_id is empty")
            if not cfg.mcp_google_client_secret:
                problems.append("mcp_google_client_secret is empty")
            if not _https(cfg.mcp_resource_url):
                problems.append("mcp_resource_url must be an https URL")
            if not cfg.mcp_db_url:
                problems.append("mcp_db_url is empty")
            host = urlsplit(cfg.mcp_resource_url).hostname
            if not cfg.mcp_allowed_hosts or host not in cfg.mcp_allowed_hosts:
                problems.append("mcp_allowed_hosts must contain the mcp_resource_url host")
    if problems:
        raise BootConfigError(problems)


# Global configuration instance
config = WebServiceConfig()
settings = config
