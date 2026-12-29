"""Exact-path dispatcher, child lifespan, and auth-error mapping (spec §3 Wiring)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Callable, Optional

from sqlmodel import Session
from starlette.middleware import Middleware
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from ca_biositing.webservice.config import WebServiceConfig

logger = logging.getLogger(__name__)
MCP_PATHS = frozenset({"/mcp", "/.well-known/oauth-protected-resource/mcp"})
LOGIN_PREFIX = "/mcp/login"

_ro_engine = None
_rw_engine = None


def rw_session_factory() -> Session:
    """Session on MCP's read-write engine (rate-limit window and verifier lookups), created on first use."""
    global _rw_engine
    if _rw_engine is None:
        from ca_biositing.datamodels.config import settings
        from ca_biositing.webservice.mcp.db import make_rw_engine

        _rw_engine = make_rw_engine(settings.database_url)
    return Session(_rw_engine)


def ro_session_factory() -> Session:
    """Session on the read-only biocirv_mcp_ro engine, created on first use from MCP_DB_URL."""
    global _ro_engine
    if _ro_engine is None:
        from ca_biositing.webservice.config import config
        from ca_biositing.webservice.mcp.db import make_ro_engine

        _ro_engine = make_ro_engine(config.mcp_db_url)
    return Session(_ro_engine)


def _on_auth_error(conn, exc) -> JSONResponse:
    from ca_biositing.webservice.mcp.auth.verifier import McpAuthUnavailable

    if isinstance(exc, McpAuthUnavailable):
        return JSONResponse({"error": "temporarily_unavailable", "ref": exc.ref}, status_code=503)
    return JSONResponse({"error": "invalid_token"}, status_code=401)


def build_mcp_child(cfg: WebServiceConfig) -> ASGIApp:
    """Build the SDK's streamable-HTTP app for /mcp, with host/origin checks and the 503 auth-error mapping."""
    from mcp.server.transport_security import TransportSecuritySettings

    import ca_biositing.webservice.mcp.app as this
    from ca_biositing.webservice.mcp.auth.verifier import McpTokenVerifier
    from ca_biositing.webservice.mcp.registry import build_server, default_registry
    from ca_biositing.webservice.mcp.runtime import ToolRuntime

    # Look up the factories through the module so tests can monkeypatch them.
    runtime = ToolRuntime(ro_session_factory=lambda: this.ro_session_factory(),
                          rw_session_factory=lambda: this.rw_session_factory(),
                          rate_limit_per_minute=cfg.mcp_rate_limit_per_minute,
                          dev_mode=cfg.dev_mode)
    verifier = None if cfg.dev_mode else McpTokenVerifier(cfg, lambda: this.rw_session_factory())
    server = build_server(default_registry(), {"authenticated"}, runtime, verifier=verifier,
                          issuer_url=cfg.mcp_issuer_url or cfg.authkit_domain or "https://localhost",
                          resource_url=cfg.mcp_resource_url)
    child = server.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=cfg.mcp_hosts(), allowed_origins=cfg.mcp_origins()),
    )
    if verifier is not None:
        for i, m in enumerate(child.user_middleware):
            if m.cls is AuthenticationMiddleware:
                child.user_middleware[i] = Middleware(
                    AuthenticationMiddleware, backend=m.kwargs["backend"], on_error=_on_auth_error)
                break
        else:
            raise RuntimeError("mcp SDK changed: AuthenticationMiddleware not found; 503 mapping would be lost")
    return child


class McpMount:
    """Holds the child app for the current lifespan; None when MCP is off."""

    def __init__(self, cfg_getter: Callable[[], WebServiceConfig]):
        self._cfg = cfg_getter
        self.child: Optional[ASGIApp] = None

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """Build and start the MCP child app for the app's lifetime when MCP is enabled; otherwise do nothing."""
        cfg = self._cfg()
        if not cfg.mcp_enabled:
            yield
            return
        child = build_mcp_child(cfg)
        async with child.router.lifespan_context(child):
            self.child = child
            try:
                yield
            finally:
                self.child = None


class McpDispatcher:
    """Send exactly MCP_PATHS to the child app; everything else to FastAPI."""

    def __init__(self, app: ASGIApp, mount: McpMount):
        self.app = app
        self.mount = mount

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] in MCP_PATHS:
            if self.mount.child is None:
                await JSONResponse({"detail": "Not Found"}, status_code=404)(scope, receive, send)
                return
            await self.mount.child(scope, receive, send)
            return
        await self.app(scope, receive, send)


class RedactLoginQuery(logging.Filter):
    """Drop query strings (external_auth_id, code, state) from uvicorn access lines for /mcp/login*."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            path = args[2]
            if path.startswith(LOGIN_PREFIX) and "?" in path:
                record.args = args[:2] + (path.split("?", 1)[0] + "?[redacted]",) + args[3:]
        return True
