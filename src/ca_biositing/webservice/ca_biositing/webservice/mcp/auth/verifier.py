"""MCP bearer-token verifier: AuthKit JWT, API JWT, or ApiKey (proposal §2)."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from collections import OrderedDict
from typing import Callable, Optional

import anyio
import jwt
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select
from starlette.authentication import AuthenticationError

from ca_biositing.datamodels.models import ApiKey, ApiUser
from ca_biositing.webservice.config import WebServiceConfig
from ca_biositing.webservice.mcp.principal import DATA_READ, McpAccessToken
from ca_biositing.webservice.services.auth_service import decode_access_token, validate_api_key

logger = logging.getLogger(__name__)
APIKEY_CACHE_SECONDS = 60
APIKEY_CACHE_MAX = 1024
_AT_JWT_TYPES = {"at+jwt", "application/at+jwt"}


class McpAuthUnavailable(AuthenticationError):
    """Infrastructure failure while verifying; mapped to HTTP 503 (spec §4 Error mapping)."""

    def __init__(self) -> None:
        self.ref = uuid.uuid4().hex
        super().__init__("temporarily_unavailable")


class McpTokenVerifier:
    def __init__(self, cfg: WebServiceConfig, session_factory: Callable[[], Session], jwks_client=None):
        self.cfg = cfg
        self.session_factory = session_factory
        self._jwks = jwks_client or (
            jwt.PyJWKClient(f"{cfg.authkit_domain}/oauth2/jwks", lifespan=300, timeout=5)
            if cfg.authkit_domain else None
        )
        self._apikey_cache: OrderedDict[str, tuple[float, int]] = OrderedDict()

    async def verify_token(self, token: str) -> Optional[McpAccessToken]:
        """Verify a bearer token off the event loop; None means invalid, McpAuthUnavailable means try later."""
        return await anyio.to_thread.run_sync(self._verify, token)

    def _verify(self, token: str) -> Optional[McpAccessToken]:
        try:
            if token.count(".") == 2:
                try:
                    unverified = jwt.decode(token, options={"verify_signature": False})
                except jwt.InvalidTokenError:
                    return None
                iss = unverified.get("iss")
                if iss is None:
                    return self._api_jwt(token)
                if self.cfg.authkit_domain and iss == self.cfg.authkit_domain:
                    return self._authkit(token)
                return None
            if 8 <= len(token) <= 128 and "." not in token:
                return self._apikey(token)
            return None
        except SQLAlchemyError:
            err = McpAuthUnavailable()
            logger.exception("MCP verifier database error (ref=%s)", err.ref)
            raise err

    def _issue(self, token: str, user: ApiUser, kind: str, client_id: str,
               expires_at: Optional[int]) -> McpAccessToken:
        return McpAccessToken(token=token, client_id=client_id, scopes=[DATA_READ],
                              expires_at=expires_at, resource=self.cfg.mcp_resource_url,
                              subject=str(user.id), kind=kind, api_user_id=user.id,
                              username=user.username)

    def _active_user(self, session: Session, **where) -> Optional[ApiUser]:
        (column, value), = where.items()
        user = session.exec(select(ApiUser).where(getattr(ApiUser, column) == value)).first()
        return user if user is not None and not user.disabled else None

    def _authkit(self, token: str) -> Optional[McpAccessToken]:
        if self._jwks is None:
            return None
        try:
            signing_key = self._jwks.get_signing_key_from_jwt(token)
        except jwt.PyJWKClientConnectionError:
            err = McpAuthUnavailable()
            logger.exception("AuthKit JWKS unavailable (ref=%s)", err.ref)
            raise err
        except jwt.PyJWKClientError:
            return None
        typ = jwt.get_unverified_header(token).get("typ")
        if typ is not None and (not isinstance(typ, str) or typ.lower() not in _AT_JWT_TYPES):
            return None
        try:
            claims = jwt.decode(
                token, signing_key.key, algorithms=["RS256"],
                audience=self.cfg.mcp_resource_url, issuer=self.cfg.authkit_domain,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.InvalidTokenError:
            return None
        if claims.get("sub_profile") == "ai_agent":
            return None
        try:
            api_user_id = int(claims["sub"])
        except (TypeError, ValueError):
            return None
        with self.session_factory() as session:
            user = self._active_user(session, id=api_user_id)
        if user is None:
            return None
        return self._issue(token, user, "oauth", str(claims.get("client_id") or "authkit"), claims["exp"])

    def _api_jwt(self, token: str) -> Optional[McpAccessToken]:
        username = decode_access_token(token, self.cfg.jwt_secret_key, self.cfg.jwt_algorithm)
        if not username:
            return None
        exp = jwt.decode(token, options={"verify_signature": False}).get("exp")
        with self.session_factory() as session:
            user = self._active_user(session, username=username)
        return self._issue(token, user, "jwt", "api-jwt", exp) if user else None

    def _apikey(self, raw: str) -> Optional[McpAccessToken]:
        digest = hashlib.sha256(raw.encode()).hexdigest()
        now = time.monotonic()
        cached = self._apikey_cache.get(digest)
        with self.session_factory() as session:
            if cached and cached[0] > now:
                key = session.get(ApiKey, cached[1])
            else:
                self._apikey_cache.pop(digest, None)
                key = validate_api_key(session, raw)
                if key is not None:
                    self._apikey_cache[digest] = (now + APIKEY_CACHE_SECONDS, key.id)
                    while len(self._apikey_cache) > APIKEY_CACHE_MAX:
                        self._apikey_cache.popitem(last=False)
            if key is None or not key.is_active:
                self._apikey_cache.pop(digest, None)
                return None
            user = self._active_user(session, id=key.api_user_id)
        return self._issue(raw, user, "apikey", f"apikey:{key.id}", None) if user else None
