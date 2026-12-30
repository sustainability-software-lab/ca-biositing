"""TEMPLATE: copy this file to `tools/<domain>.py` to add MCP tools for an API.

This module is never registered; `registry.default_registry()` does not import
it. Walk through docs/webservice/mcp/adding-tools.md while editing your copy.
The example tools below wrap `AvailabilityService` only so that this file
imports, and so the tests can check that the template still satisfies the
registry. Replace every `Example*` name and every `example_*` tool.

Rules every tool module follows:

- Each handler makes one `services/` call. Tool modules never issue SQL.
- Handlers are plain sync functions whose first parameter is `session`. The
  runtime opens it on the read-only `biocirv_mcp_ro` role and runs the handler
  in a worker thread.
- Each handler returns a pydantic model. Reuse the REST response schema when
  one exists, so REST and MCP cannot drift.
- List tools take `limit` and return `truncated`.
"""

# No `from __future__ import annotations`: the SDK resolves parameter annotations
# outside this module, so the Annotated aliases below must be real objects.

from typing import Callable

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ca_biositing.webservice.mcp.principal import DATA_READ
from ca_biositing.webservice.mcp.registry import Registry, ToolSpec

# Shared argument types and helpers. `Limit` bounds list sizes (1-5000),
# `Geoid` is validated as five digits before the handler runs, and
# `_hint_on_not_found` turns a service 404 into a ToolError naming the
# discovery tools. Define new Annotated aliases here for domain-specific args.
from ca_biositing.webservice.mcp.tools.feedstocks import (
    Geoid,
    Limit,
    Resource,
    ValueList,
    _hint_on_not_found,
    _values,
)

# REPLACE: your domain's service and REST response schema.
from ca_biositing.webservice.services.availability_service import (
    AvailabilityService as ExampleService,
)
from ca_biositing.webservice.v1.feedstocks.schemas import (
    AvailabilityResponse as ExampleResponse,
)


# Discovery tool: lists valid values for an argument of the lookup tools.
def example_list_resources(session: Session, limit: Limit = 500) -> ValueList:
    return _values(ExampleService.list_resources, session, limit)


# Lookup tool: one service call, with a 404 mapped to an actionable hint.
def example_get_by_resource(session: Session, resource: Resource, geoid: Geoid) -> ExampleResponse:
    with _hint_on_not_found("Call example_list_resources and list_geoids for valid values."):
        out = ExampleService.get_by_resource(session, resource, geoid)
    # If the service can return values the output model rejects (here, null
    # months), raise a ToolError that says so. Otherwise the runtime reports an
    # opaque "Internal error".
    if out["from_month"] is None or out["to_month"] is None:
        raise ToolError(f"No example data recorded for {resource} in geoid {geoid}.")
    return ExampleResponse(**out)


# (handler, output model, description). The tool name is the handler's name,
# so it must be snake_case and unique across all modules. Descriptions are read
# by an LLM: say what the tool returns, and name the discovery tool(s) to call
# first. The registry rejects descriptions shorter than 40 characters.
_TOOLS: list[tuple[Callable, type[BaseModel], str]] = [
    (example_list_resources, ValueList,
     "TEMPLATE. List resource names that have example data. Call this first to find valid "
     "`resource` values for example_get_by_resource."),
    (example_get_by_resource, ExampleResponse,
     "TEMPLATE. Get the example record for a resource in one California geoid (06000 means statewide). Call "
     "example_list_resources and list_geoids first to find valid `resource` and `geoid` values."),
]


def register(registry: Registry) -> None:
    for handler, output_model, description in _TOOLS:
        registry.add(
            ToolSpec(
                name=handler.__name__,
                description=description,
                # "authenticated" is served on /mcp. Use "public" only for data that
                # /v1/public already exposes without auth.
                tier="authenticated",
                scopes=(DATA_READ,),
                handler=handler,
                output_model=output_model,
            )
        )
