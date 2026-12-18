"""FastAPI application for CA Biositing project.

This module provides the main FastAPI application with REST API endpoints.
"""

from __future__ import annotations

import logging
import re
import uuid
from contextlib import asynccontextmanager

from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError


from ca_biositing.datamodels.database import get_engine

from ca_biositing.webservice.config import DEFAULT_JWT_SECRET, check_boot_config, config
from ca_biositing.webservice.mcp.app import McpDispatcher, McpMount, RedactLoginQuery
from ca_biositing.webservice.mcp.auth.routes import router as mcp_login_router
from ca_biositing.webservice.services.dashboard_loader import (
    load_dashboard_asset,
    sanitize_dashboard_subpath,
)
from ca_biositing.webservice.services.portal_auth import get_optional_portal_user
from ca_biositing.webservice.v1 import router as v1_router

logger = logging.getLogger(__name__)

# Warn if the JWT secret key is the insecure default
if config.jwt_secret_key == DEFAULT_JWT_SECRET:
    logger.warning(
        "API_JWT_SECRET_KEY is set to the insecure default. "
        "Set a strong random secret in production via GCP Secret Manager."
    )

check_boot_config(config)

mcp_mount = McpMount(lambda: config)
logging.getLogger("uvicorn.access").addFilter(RedactLoginQuery())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp_mount.lifespan():
        yield


# Create FastAPI application with metadata
app = FastAPI(
    title=config.api_title,
    description=config.api_description,
    version=config.api_version,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Configure CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins,
    allow_credentials=config.cors_allow_credentials,
    allow_methods=config.cors_allow_methods,
    allow_headers=config.cors_allow_headers,
)
# Added last so it is outermost: exact MCP paths bypass FastAPI's CORS and exception handlers.
app.add_middleware(McpDispatcher, mount=mcp_mount)


# Exception handlers
def _internal_error(request: Request, message: str) -> JSONResponse:
    ref = uuid.uuid4().hex
    logger.exception("%s on %s (ref=%s)", message, request.url.path, ref)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error", "ref": ref},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle validation errors with detailed messages.

    Args:
        request: The incoming request
        exc: The validation error

    Returns:
        JSONResponse with error details
    """
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Validation error",
            "errors": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(OperationalError)
async def db_operational_error_handler(
    request: Request, exc: OperationalError
) -> JSONResponse:
    """Classify PostgreSQL statement/lock timeouts (SQLSTATE 57014 / 55P03) as 504."""
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    orig_name = type(getattr(exc, "orig", None)).__name__
    if sqlstate == "57014" or "QueryCanceled" in orig_name:
        logger.warning("Database query timed out on %s", request.url.path)
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={"detail": "Query timed out. Please narrow your filters and retry."},
            headers={"Retry-After": "5"},
        )
    if sqlstate == "55P03":
        logger.warning("Database lock timeout on %s", request.url.path)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database is temporarily busy. Please retry."},
            headers={"Retry-After": "2"},
        )
    path = request.url.path
    if path == "/v1/geospatial" or path.startswith("/v1/geospatial/"):
        logger.exception("Database operational error on %s", path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )
    return _internal_error(request, "Database operational error")


@app.exception_handler(SQLAlchemyTimeoutError)
async def db_pool_timeout_handler(
    request: Request, exc: SQLAlchemyTimeoutError
) -> JSONResponse:
    """Return 503 with Retry-After when the DB connection pool is exhausted."""
    logger.warning("Database connection pool exhausted on %s", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database connection pool busy. Please retry."},
        headers={"Retry-After": "2"},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle general exceptions.

    Args:
        request: The incoming request
        exc: The exception

    Returns:
        JSONResponse with error message
    """
    path = request.url.path
    if path == "/v1/geospatial" or path.startswith("/v1/geospatial/"):
        logger.exception("Unhandled exception on %s", path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )
    return _internal_error(request, "Unhandled exception")


# Root endpoint
@app.get("/", tags=["root"], include_in_schema=False)
def read_root() -> RedirectResponse:
    """Redirect root to Swagger UI."""
    return RedirectResponse(url="/docs")


# Legacy hello endpoint for backward compatibility
@app.get("/hello", tags=["root"])
def read_hello() -> dict[str, str]:
    """Hello endpoint for testing.

    Returns:
        Dictionary with hello message
    """
    return {"message": "Hello, world"}


@app.get("/health", tags=["health"])
def health_check() -> JSONResponse:
    """Health check verifying database connectivity.

    Used by Cloud Run readiness probe to gate traffic routing.
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return JSONResponse(content={"status": "healthy", "database": "connected"})
    except Exception:
        logger.exception("Health check database probe failed")
        return JSONResponse(
            content={"status": "unhealthy", "database": "unavailable"},
            status_code=503,
        )


# Mount v1 router
app.include_router(v1_router.router)
app.include_router(mcp_login_router)

_IMMUTABLE_HASHED_ASSET_RE = re.compile(r"\.[0-9a-f]{8}\.(?:js|css|json)$")


def _serve_authenticated_dashboard(request: Request, subpath: str) -> Response:
    """Serve BioCirV dashboard assets with isolated portal OIDC auth and 2-role RBAC."""
    clean_subpath = sanitize_dashboard_subpath(subpath)
    if clean_subpath == "login":
        clean_subpath = "login.html"

    if clean_subpath != "login.html":
        user = get_optional_portal_user(request)
        if user is None:
            next_path = request.url.path
            if request.url.query:
                next_path = f"{next_path}?{request.url.query}"
            encoded_next = quote(next_path, safe="/?:=&")
            return RedirectResponse(
                url=f"/v1/dashboards/login.html?next={encoded_next}",
                status_code=status.HTTP_302_FOUND,
            )

        is_admin_only = clean_subpath.startswith("audit/") or (
            clean_subpath == "db_environment_drift_dashboard.html"
        )
        if is_admin_only and user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Portal administrator privileges required for schema and drift audit dashboards.",
            )

    content, media_type, source = load_dashboard_asset(clean_subpath)
    headers: dict[str, str] = {"X-Dashboard-Source": source}
    if _IMMUTABLE_HASHED_ASSET_RE.search(clean_subpath):
        headers["Cache-Control"] = "private, max-age=31536000, immutable"
    elif clean_subpath.endswith(".html") or clean_subpath.endswith("manifest.json"):
        headers["Cache-Control"] = "private, no-cache"
    return Response(
        content=content,
        media_type=media_type,
        headers=headers,
    )


@app.get("/v1/dashboards", tags=["dashboards"], include_in_schema=False)
def get_dashboards_root(request: Request) -> RedirectResponse:
    """Redirect `/v1/dashboards` to `/v1/dashboards/index.html` (`307`) so relative `./assets/*` URLs resolve under `/v1/dashboards/`."""
    target = "/v1/dashboards/index.html"
    if request.url.query:
        target = f"{target}?{request.url.query}"
    return RedirectResponse(
        url=target,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )


@app.get("/v1/dashboards/{subpath:path}", tags=["dashboards"])
def get_dashboard_asset(subpath: str, request: Request) -> Response:
    """Serve an authenticated BioCirV dashboard asset from local disk or GCS."""
    return _serve_authenticated_dashboard(request, subpath)


@app.get("/dashboards", tags=["dashboards"], include_in_schema=False)
def redirect_legacy_dashboards_root(request: Request) -> RedirectResponse:
    """Redirect legacy `/dashboards` root to `/v1/dashboards/index.html` (`307`)."""
    target = "/v1/dashboards/index.html"
    if request.url.query:
        target = f"{target}?{request.url.query}"
    return RedirectResponse(
        url=target,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )


@app.get("/dashboards/{subpath:path}", tags=["dashboards"], include_in_schema=False)
def redirect_legacy_dashboards_subpath(
    subpath: str, request: Request
) -> RedirectResponse:
    """Redirect legacy `/dashboards/{subpath:path}` to `/v1/dashboards/{subpath:path}` (`307`)."""
    clean = subpath.lstrip("/") or "index.html"
    target = f"/v1/dashboards/{clean}"
    if request.url.query:
        target = f"{target}?{request.url.query}"
    return RedirectResponse(
        url=target,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )
