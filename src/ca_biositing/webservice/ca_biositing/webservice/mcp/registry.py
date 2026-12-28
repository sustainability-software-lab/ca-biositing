"""ToolSpec, Registry, and build_server (spec §3 Registry contract)."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass
from typing import Callable, Iterable, Literal

from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations
from pydantic import BaseModel

from ca_biositing.webservice.mcp.principal import DATA_READ

Tier = Literal["public", "authenticated", "kb"]
_TIERS = {"public", "authenticated", "kb"}
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
GUIDE = "docs/webservice/mcp/adding-tools.md"


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    tier: Tier
    scopes: tuple[str, ...]
    handler: Callable[..., BaseModel]
    output_model: type[BaseModel]


class Registry:
    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}

    def add(self, spec: ToolSpec) -> None:
        """Register a tool after checking it follows the registry contract; raises ValueError otherwise."""
        problem = self._problem(spec)
        if problem:
            raise ValueError(f"{problem}. See {GUIDE}")
        self._specs[spec.name] = spec

    def _problem(self, spec: ToolSpec) -> str | None:
        """The first contract violation in `spec`, or None."""
        if not _NAME.match(spec.name):
            return f"{spec.name!r}: tool names must be snake_case"
        if len(spec.description) < 40:
            return f"{spec.name}: description must be at least 40 characters"
        if spec.tier not in _TIERS:
            return f"{spec.name}: unknown tier {spec.tier!r}"
        if spec.tier != "public" and not spec.scopes:
            return f"{spec.name}: non-public tools need at least one scope"
        if not (isinstance(spec.output_model, type) and issubclass(spec.output_model, BaseModel)):
            return f"{spec.name}: output_model must be a pydantic BaseModel"
        params = list(inspect.signature(spec.handler).parameters)
        if not params or params[0] != "session":
            return f"{spec.name}: handler's first parameter must be 'session'"
        if spec.name in self._specs:
            return f"duplicate tool name {spec.name}"
        return None

    def specs(self, tiers: Iterable[str]) -> list[ToolSpec]:
        """Registered tools whose tier is in `tiers`."""
        wanted = set(tiers)
        return [s for s in self._specs.values() if s.tier in wanted]


def default_registry() -> Registry:
    """Registry with every tool module registered."""
    from ca_biositing.webservice.mcp.tools import feedstocks, usda

    registry = Registry()
    feedstocks.register(registry)
    usda.register(registry)
    return registry


def build_server(registry: Registry, tiers: Iterable[str], runtime, *,
                 verifier: TokenVerifier | None, issuer_url: str, resource_url: str) -> MCPServer:
    """Build an MCPServer exposing only `tiers`. verifier=None builds an unauthenticated server (dev_mode)."""
    from ca_biositing.webservice.mcp.runtime import make_tool

    auth = None
    if verifier is not None:
        auth = AuthSettings(issuer_url=issuer_url, resource_server_url=resource_url,
                            validate_token_resource=True, required_scopes=[DATA_READ])
    server = MCPServer(name="calbioscape", token_verifier=verifier, auth=auth)
    for spec in registry.specs(tiers):
        server.add_tool(make_tool(spec, runtime), name=spec.name, description=spec.description,
                        annotations=ToolAnnotations(read_only_hint=True), structured_output=True)
    return server
