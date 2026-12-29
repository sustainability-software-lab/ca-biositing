"""The authenticated caller of an MCP tool (spec §5 Verifier contract)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from mcp.server.auth.provider import AccessToken

Kind = Literal["oauth", "jwt", "apikey", "dev"]
DATA_READ = "data:read"


class McpAccessToken(AccessToken):
    kind: Kind
    api_user_id: int
    username: str


@dataclass(frozen=True)
class Principal:
    api_user_id: int
    username: str
    kind: Kind
    scopes: frozenset[str]


def principal_from_token(token: Optional[AccessToken]) -> Optional[Principal]:
    """The Principal for an MCP access token, or None if it is not one of ours."""
    if not isinstance(token, McpAccessToken):
        return None
    return Principal(token.api_user_id, token.username, token.kind, frozenset(token.scopes))
