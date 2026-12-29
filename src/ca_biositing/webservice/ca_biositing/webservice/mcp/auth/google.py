"""Strict Google OIDC for the MCP login (separate client from the portal)."""

from __future__ import annotations

import base64
import hashlib
from urllib.parse import urlencode

import httpx
import jwt

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]


class GoogleLoginError(Exception):
    """The user or the token is not acceptable (show the error page, 400)."""


class GoogleUnavailable(Exception):
    """Google could not be reached (503)."""


def pkce_challenge(verifier: str) -> str:
    """S256 PKCE code challenge for a code verifier (RFC 7636)."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class GoogleOidc:
    def __init__(self, client_id: str, client_secret: str, *, transport=None, jwks_client=None):
        self.client_id = client_id
        self._secret = client_secret
        self._http = httpx.Client(transport=transport, timeout=10.0)
        self._jwks = jwks_client or jwt.PyJWKClient(JWKS_URL, lifespan=3600, timeout=5)

    def authorization_url(self, redirect_uri: str, state: str, nonce: str, code_challenge: str) -> str:
        """Google authorization URL for the code flow with PKCE, state and nonce."""
        return AUTH_URL + "?" + urlencode({
            "client_id": self.client_id, "redirect_uri": redirect_uri, "response_type": "code",
            "scope": "openid email", "state": state, "nonce": nonce,
            "code_challenge": code_challenge, "code_challenge_method": "S256",
            "prompt": "select_account",
        })

    def exchange(self, code: str, code_verifier: str, redirect_uri: str) -> str:
        """Exchange an authorization code for an ID token (raises GoogleLoginError or GoogleUnavailable)."""
        try:
            resp = self._http.post(TOKEN_URL, data={
                "code": code, "client_id": self.client_id, "client_secret": self._secret,
                "redirect_uri": redirect_uri, "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            })
        except httpx.HTTPError:
            raise GoogleUnavailable("token endpoint unreachable") from None
        if resp.status_code >= 500:
            raise GoogleUnavailable(f"HTTP {resp.status_code}")
        if resp.status_code != 200 or "id_token" not in resp.json():
            raise GoogleLoginError("code exchange failed")
        return resp.json()["id_token"]

    def verify_id_token(self, id_token: str, nonce: str) -> tuple[str, str]:
        """Verify a Google ID token and return (sub, normalized email); requires a verified email."""
        try:
            key = self._jwks.get_signing_key_from_jwt(id_token).key
        except jwt.PyJWKClientConnectionError:
            raise GoogleUnavailable("JWKS unreachable") from None
        except jwt.PyJWKClientError:
            raise GoogleLoginError("unknown signing key") from None
        try:
            claims = jwt.decode(id_token, key, algorithms=["RS256"], audience=self.client_id,
                                issuer=ISSUERS, options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        except jwt.InvalidTokenError:
            raise GoogleLoginError("invalid ID token") from None
        if claims.get("nonce") != nonce:
            raise GoogleLoginError("nonce mismatch")
        if claims.get("email_verified") is not True:
            raise GoogleLoginError("email not verified")
        email = (claims.get("email") or "").strip().lower()
        if not email:
            raise GoogleLoginError("no email")
        return claims["sub"], email
