"""Signed, browser-bound login state cookie for /mcp/login (Resolved Decision 4)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

COOKIE = "mcp_login_state"
COOKIE_PATH = "/mcp/login"
TTL_SECONDS = 600
TOKEN_USE = "mcp_login_state"


def _key(secret: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"ca-biositing mcp login state v1").derive(secret.encode())


def encode_state(secret: str, *, external_auth_id: str, state: str, nonce: str, code_verifier: str) -> str:
    """Sign the login state cookie value (expires after TTL_SECONDS)."""
    exp = datetime.now(timezone.utc) + timedelta(seconds=TTL_SECONDS)
    return jwt.encode({"ext": external_auth_id, "state": state, "nonce": nonce, "cv": code_verifier,
                       "token_use": TOKEN_USE, "exp": exp}, _key(secret), algorithm="HS256")


def decode_state(secret: str, value: Optional[str]) -> Optional[dict]:
    """Return the login state claims, or None if missing, expired, tampered with, or not a login-state token."""
    if not value:
        return None
    try:
        claims = jwt.decode(value, _key(secret), algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.InvalidTokenError:
        return None
    return claims if claims.get("token_use") == TOKEN_USE else None
