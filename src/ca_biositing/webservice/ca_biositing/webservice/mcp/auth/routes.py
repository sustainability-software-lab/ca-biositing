"""Login bridge AuthKit redirects to (Standalone Connect Login URI)."""

from __future__ import annotations

import hmac
import html
import logging
import re
import secrets
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from ca_biositing.datamodels.database import get_session
from ca_biositing.webservice.config import config
from ca_biositing.webservice.mcp.auth import state as login_state
from ca_biositing.webservice.mcp.auth.binding import BindRefused, bind_google_identity
from ca_biositing.webservice.mcp.auth.google import GoogleLoginError, GoogleOidc, GoogleUnavailable, pkce_challenge
from ca_biositing.webservice.mcp.auth.workos import WorkOSClient, WorkOSRejected, WorkOSUnavailable
from ca_biositing.webservice.mcp.hosts import host_allowed

logger = logging.getLogger(__name__)
_EXT_ID = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
}
RESTART = "Your sign-in session expired or was started in another browser. Start again from your MCP client."


def require_mcp_login(request: Request) -> None:
    """404 when MCP is disabled; 421 when the Host header is not an allowed MCP host."""
    if not config.mcp_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    if not host_allowed(request.headers.get("host"), config.mcp_hosts()):
        raise HTTPException(status_code=421, detail="Misdirected Request")


router = APIRouter(prefix="/mcp/login", include_in_schema=False, dependencies=[Depends(require_mcp_login)])


@lru_cache(maxsize=1)
def _google(client_id: str, client_secret: str) -> GoogleOidc:
    return GoogleOidc(client_id, client_secret)


def get_google() -> GoogleOidc:
    """Dependency: the MCP Google OIDC client (cached per client ID and secret)."""
    return _google(config.mcp_google_client_id, config.mcp_google_client_secret)


@lru_cache(maxsize=1)
def _workos(api_key: str) -> WorkOSClient:
    return WorkOSClient(api_key)


def get_workos() -> WorkOSClient:
    """Dependency: the WorkOS client (cached per API key)."""
    return _workos(config.workos_api_key)


def _callback_url() -> str:
    parts = urlsplit(config.mcp_resource_url)
    return f"{parts.scheme}://{parts.netloc}/mcp/login/google/callback"


def _page(status: int, message: str) -> HTMLResponse:
    body = (f"<!doctype html><title>CalBioScape MCP sign-in</title>"
            f"<p>{html.escape(message)}</p>")
    return HTMLResponse(body, status_code=status, headers=SECURITY_HEADERS)


def _clear(resp: Response) -> Response:
    resp.delete_cookie(login_state.COOKIE, path=login_state.COOKIE_PATH, secure=True, httponly=True, samesite="lax")
    return resp


@router.get("")
def mcp_login(request: Request, google: GoogleOidc = Depends(get_google)) -> Response:
    """Start Google sign-in. login_hint and target_flow are ignored: they never authenticate."""
    ext = request.query_params.get("external_auth_id", "")
    if not _EXT_ID.match(ext):
        return _page(400, "Invalid sign-in request. Start again from your MCP client.")
    state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    resp = RedirectResponse(
        google.authorization_url(_callback_url(), state, nonce, pkce_challenge(verifier)),
        status_code=302, headers=SECURITY_HEADERS,
    )
    resp.set_cookie(
        login_state.COOKIE,
        login_state.encode_state(config.jwt_secret_key, external_auth_id=ext, state=state,
                                 nonce=nonce, code_verifier=verifier),
        max_age=login_state.TTL_SECONDS, path=login_state.COOKIE_PATH,
        secure=True, httponly=True, samesite="lax",
    )
    return resp


@router.get("/google/callback")
def mcp_login_callback(
    request: Request,
    session=Depends(get_session),
    google: GoogleOidc = Depends(get_google),
    workos: WorkOSClient = Depends(get_workos),
) -> Response:
    """Finish Google sign-in, bind the identity to an ApiUser, and hand the login back to AuthKit."""
    claims = login_state.decode_state(config.jwt_secret_key, request.cookies.get(login_state.COOKIE))
    returned_state = request.query_params.get("state", "")
    # Compare bytes: compare_digest raises TypeError on non-ASCII str input.
    if claims is None or not hmac.compare_digest(claims["state"].encode(), returned_state.encode()):
        return _clear(_page(400, RESTART))
    if request.query_params.get("error"):
        return _clear(_page(400, "Google sign-in was cancelled. Start again from your MCP client."))
    try:
        id_token = google.exchange(request.query_params.get("code", ""), claims["cv"], _callback_url())
        sub, email = google.verify_id_token(id_token, claims["nonce"])
    except GoogleUnavailable:
        return _clear(_page(503, "Google is temporarily unavailable. Try again shortly."))
    except GoogleLoginError:
        return _clear(_page(400, "Google sign-in failed. Use a Google account with a verified email."))
    result = bind_google_identity(session, sub, email)
    if result is BindRefused.ALREADY_LINKED:
        return _clear(_page(403, "This CalBioScape account is linked to a different Google account. Ask an administrator."))
    if isinstance(result, BindRefused):
        return _clear(_page(403, "No CalBioScape account matches this Google account. Ask an administrator for access."))
    try:
        redirect = workos.complete(claims["ext"], result.id, result.email or email)
    except WorkOSRejected:
        return _clear(_page(400, RESTART))
    except WorkOSUnavailable:
        logger.warning("WorkOS completion unavailable for api_user_id=%s", result.id)
        return _clear(_page(503, "Sign-in is temporarily unavailable. Try again shortly."))
    if not redirect.startswith(config.authkit_domain.rstrip("/") + "/"):
        logger.error("WorkOS returned a redirect outside the AuthKit domain")
        return _clear(_page(502, "Sign-in failed. Try again shortly."))
    return _clear(RedirectResponse(redirect, status_code=302, headers=SECURITY_HEADERS))
