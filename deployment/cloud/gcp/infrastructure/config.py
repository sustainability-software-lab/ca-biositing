"""Stack configuration and project constants."""

import os
from urllib.parse import urlsplit

from pulumi import automation as auto

# Project and stack settings
PROJECT_NAME = "ca-biositing-infrastructure"
STACK_NAME = os.environ.get("DEPLOY_ENV", "staging")
BACKEND_URL = "gs://biocirv-470318-pulumi-state"

# GCP settings
GCP_PROJECT = "biocirv-470318"
GCP_REGION = "us-west1"

# GitHub repository (org/repo) for Workload Identity Federation
GITHUB_REPO = "sustainability-software-lab/ca-biositing"

# Cloud SQL
DB_INSTANCE_NAME = f"biocirv-{STACK_NAME}"
DB_NAME = f"biocirv-{STACK_NAME}"
PREFECT_DB_NAME = "prefect"
PREFECT_WORK_POOL_NAME = f"biocirv-{STACK_NAME}-pool"
DB_USER = "biocirv_user"

# Storage
IMAGE_BUCKET_NAME = f"biocirv-{STACK_NAME}-bucket"
BACKUP_BUCKET_NAME = f"biocirv-{STACK_NAME}-backups"
GASIFICATION_BUCKET_NAME = f"biocirv-{STACK_NAME}-gasification-data"
DASHBOARDS_BUCKET_NAME = f"biocirv-{STACK_NAME}-dashboards"

# Read-only users
READONLY_USERS = ["biocirv_readonly", "biocirv_mcp_ro"]
MCP_RO_USER = "biocirv_mcp_ro"
# A non-empty list stops Cloud SQL from auto-granting cloudsqlsuperuser to new users.
RESTRICTED_DB_USER_ROLES = ["pg_read_all_settings"]

# Test-cleanup login (staging only; production gets a NOLOGIN role via migration)
TEST_CLEANUP_USERS = ["biocirv_test_cleanup"] if STACK_NAME == "staging" else []

# Cloud Run service/job names
CR_WEBSERVICE_NAME = f"biocirv-{STACK_NAME}-webservice"
CR_MIGRATION_JOB_NAME = f"biocirv-{STACK_NAME}-migrate"
CR_SEED_ADMIN_JOB_NAME = f"biocirv-{STACK_NAME}-seed-admin"
CR_PREFECT_SERVER_NAME = f"biocirv-{STACK_NAME}-prefect-server"
CR_PREFECT_WORKER_NAME = f"biocirv-{STACK_NAME}-prefect-worker"
CR_OAUTH2_PROXY_NAME = f"biocirv-{STACK_NAME}-prefect-auth"
OAUTH2_PROXY_EMAIL_DOMAIN = "lbl.gov"

# Secret Manager secret IDs
SECRET_DB_PASSWORD = f"biocirv-{STACK_NAME}-db-password"
SECRET_GSHEETS = f"biocirv-{STACK_NAME}-gsheets-credentials"
SECRET_USDA_API_KEY = f"biocirv-{STACK_NAME}-usda-nass-api-key"
SECRET_PREFECT_AUTH = f"biocirv-{STACK_NAME}-prefect-auth"
SECRET_POSTGRES_PASSWORD = f"biocirv-{STACK_NAME}-postgres-password"
SECRET_JWT_KEY = f"biocirv-{STACK_NAME}-jwt-secret-key"
SECRET_ADMIN_PASSWORD = f"biocirv-{STACK_NAME}-admin-password"
SECRET_RO_PREFIX = f"biocirv-{STACK_NAME}-ro"
SECRET_OAUTH2_CLIENT_ID = f"biocirv-{STACK_NAME}-oauth2-client-id"
SECRET_OAUTH2_CLIENT_SECRET = f"biocirv-{STACK_NAME}-oauth2-client-secret"
SECRET_OAUTH2_COOKIE_SECRET = f"biocirv-{STACK_NAME}-oauth2-cookie-secret"
SECRET_GOOGLE_MAPS_API_KEY = f"biocirv-{STACK_NAME}-google-maps-api-key"
SECRET_PORTAL_JWT_KEY = f"biocirv-{STACK_NAME}-portal-jwt-secret-key"
SECRET_MCP_GOOGLE_CLIENT_ID = f"biocirv-{STACK_NAME}-mcp-google-client-id"
SECRET_MCP_GOOGLE_CLIENT_SECRET = f"biocirv-{STACK_NAME}-mcp-google-client-secret"
SECRET_WORKOS_API_KEY = f"biocirv-{STACK_NAME}-workos-api-key"
SECRET_WORKOS_CLIENT_ID = f"biocirv-{STACK_NAME}-workos-client-id"

# Service account IDs (GCP limit: 30 chars)
# "production" is abbreviated to "prod" to stay within the limit.
_sa_env = "prod" if STACK_NAME == "production" else STACK_NAME
SA_WEBSERVICE = f"biocirv-{_sa_env}-cr-websvc"
SA_PREFECT_SERVER = f"biocirv-{_sa_env}-cr-prefect"
SA_PREFECT_WORKER = f"biocirv-{_sa_env}-cr-worker"
SA_MIGRATE = f"biocirv-{_sa_env}-cr-migrate"
SA_DEPLOYER = f"biocirv-{_sa_env}-gh-deploy"
SA_OAUTH2_PROXY = f"biocirv-{_sa_env}-cr-pfct-auth"
SA_FRONTEND = f"biocirv-{_sa_env}-cr-frontend"
SA_DASHBOARDS_PUBLISHER = f"biocirv-{_sa_env}-dash-pub"
SA_DASHBOARDS_READER = f"biocirv-{_sa_env}-dash-read"

# Workload Identity Federation IDs
WIF_POOL_ID = f"github-actions-{STACK_NAME}"
WIF_PROVIDER_ID = f"github-oidc-{STACK_NAME}"

# CORS origins for webservice (JSON array string for Cloud Run env var)
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "")

# MCP: canonical host, mapped to the webservice manually (gcloud), not by Pulumi
MCP_HOST: str = {
    "production": "mcp.calbioscape.org",
    "staging": "mcp-staging.calbioscape.org",
}[STACK_NAME]
# Seed-admin email; required at `pulumi up` time (deploy.pulumi_program() raises if empty)
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip()
# MCP Google OAuth secrets are created without versions; mount them only once populated
MCP_GOOGLE_OAUTH_CONFIGURED = (
    os.environ.get("MCP_GOOGLE_OAUTH_CONFIGURED", "").lower() == "true"
)
# WorkOS secrets are created without versions; mount them only once populated
WORKOS_CONFIGURED = os.environ.get("WORKOS_CONFIGURED", "").lower() == "true"


def validate_authkit_domain(domain: str) -> str:
    """Return domain if it is a bare https origin; it is compared exactly as the OAuth issuer."""
    parsed = urlsplit(domain)
    # Exact round-trip so stray "?", "#", whitespace, ports or uppercase can't slip
    # through: urlsplit silently drops an empty query or fragment.
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or domain != f"https://{parsed.hostname}"
    ):
        raise ValueError(
            f"AUTHKIT_DOMAIN must be a bare https origin such as "
            f"https://<slug>.authkit.app, got {domain!r}"
        )
    return domain


# WorkOS AuthKit domain per stack (WorkOS dashboard → Domains). None until that
# stack's WorkOS environment exists; record it here as part of the runbook.
AUTHKIT_DOMAINS: dict[str, str | None] = {
    "production": None,
    "staging": None,
}
_authkit_domain = AUTHKIT_DOMAINS[STACK_NAME]
AUTHKIT_DOMAIN: str | None = (
    validate_authkit_domain(_authkit_domain) if _authkit_domain else None
)

# Container images — override with env vars to use digest/commit-based tags
# instead of :latest (which Pulumi cannot detect changes for).
# Images are pulled via an Artifact Registry remote repo that proxies GHCR.
AR_GHCR_BASE = f"us-west1-docker.pkg.dev/{GCP_PROJECT}/ghcr-proxy/sustainability-software-lab/ca-biositing"
AR_QUAYIO_BASE = f"us-west1-docker.pkg.dev/{GCP_PROJECT}/quayio-proxy"
OAUTH2_PROXY_IMAGE = f"{AR_QUAYIO_BASE}/oauth2-proxy/oauth2-proxy:v7.7.1-alpine"
IMAGE_TAG = os.environ.get("IMAGE_TAG", "latest")
WEBSERVICE_IMAGE = os.environ.get(
    "WEBSERVICE_IMAGE", f"{AR_GHCR_BASE}/webservice:{IMAGE_TAG}"
)
PIPELINE_IMAGE = os.environ.get(
    "PIPELINE_IMAGE", f"{AR_GHCR_BASE}/pipeline:{IMAGE_TAG}"
)
PREFECT_SERVER_IMAGE = os.environ.get(
    "PREFECT_SERVER_IMAGE", "prefecthq/prefect:3-python3.12"
)

# LandIQ shapefile URL for Cloud Run (2024 provisional crop mapping dataset)
LANDIQ_SHAPEFILE_URL = os.environ.get(
    "LANDIQ_SHAPEFILE_URL",
    "https://data.cnra.ca.gov/dataset/6c3d65e3-35bb-49e1-a51e-49d5a2cf09a9/resource/1a1c259c-4279-4868-a25f-b1f71665ca25/download/i15_crop_mapping_2024_provisional.zip",
)


def configure_stack(stack: auto.Stack) -> None:
    """Set all stack configuration programmatically."""
    stack.set_config("gcp:project", auto.ConfigValue(GCP_PROJECT))
    stack.set_config("gcp:region", auto.ConfigValue(GCP_REGION))
