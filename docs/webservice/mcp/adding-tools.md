# Adding MCP tools

Use this guide when you add or change a REST API under `/v1/` and want agents to
reach the same data through the MCP server at `/mcp`. It is written for both
people and coding agents. For connecting a client, see
[Connecting MCP clients](connecting-clients.md).

An MCP tool is a thin wrapper over an existing `services/` method. Adding tools
for a new API means one new module under `mcp/tools/` and one line in
`registry.py`. The tests in `tests/webservice/mcp_server/` fail with a link to
this page when a step is missed.

Paths below are relative to
`src/ca_biositing/webservice/ca_biositing/webservice/` unless they start with
`tests/`, `docs/`, `alembic/`, or `scripts/`.

## Checklist

1. **A service method exists.** The tool calls a method in `services/`. Tool
   modules never issue SQL. If the REST endpoint builds its query inline, move
   the query into a service method first and have both REST and MCP call it.
2. **Choose the tier and scopes.**
   - `authenticated` is served on `/mcp` to any active `ApiUser`. Use it with
     `scopes=(DATA_READ,)`. This is the usual choice.
   - `public` is only for data that `/v1/public` already serves without auth.
     The `/mcp/public` mount that will serve it is not built yet (#606).
   - `kb` is reserved for knowledge-base tools.
3. **Check database grants.** Tools run as the read-only `biocirv_mcp_ro` role.
   It can read every table and view in `data_portal` and `biocirv_public`, plus
   an allowlist in `public` and `ca_biositing` (see
   `alembic/versions/0041_create_mcp_readonly_and_test_cleanup_roles.py`). If
   your service reads anything else, add the grant in a new Alembic migration
   and update the copy of the allowlist in `scripts/check_mcp_roles.py`. A
   missing grant shows up as `Internal error (ref=...)` from the tool.
4. **Reuse or define the output model.** Return a pydantic model. Reuse the REST
   response schema from `v1/**/schemas.py` when there is one. List tools take
   `limit: Limit = 500` and return `truncated: bool`.
5. **Write the description for an LLM.** Say what the tool returns and name the
   discovery tool to call first, for example "Call list_analysis_resources and
   list_geoids first to find valid arguments." It must be at least 40
   characters.
6. **Register the module.** Give the module a `register(registry)` function and
   call it from `default_registry()` in `mcp/registry.py`.
7. **Test it.** Add `tests/webservice/mcp_server/test_<domain>_tools.py`. Check
   that the tools are on the right mount, the output shape, and at least one
   error case (see [Tests](#tests)).
8. **Document it.** Add each tool to the [tool table](#tool-table) below and to
   the MCP section of the webservice README.

## Writing the module

Copy the template and rename it:

```bash
cp src/ca_biositing/webservice/ca_biositing/webservice/mcp/tools/_template.py \
   src/ca_biositing/webservice/ca_biositing/webservice/mcp/tools/<domain>.py
```

`tools/_template.py` is annotated and is never registered. `tools/feedstocks.py`
is the full worked example. A handler looks like this:

```python
def get_feedstock_availability(session: Session, resource: Resource, geoid: Geoid) -> AvailabilityResponse:
    with _hint_on_not_found("Call list_availability_resources and list_geoids for valid values."):
        out = AvailabilityService.get_by_resource(session, resource, geoid)
    # resource_availability months are nullable; say so instead of failing output validation.
    if out["from_month"] is None or out["to_month"] is None:
        raise ToolError(f"No seasonal window recorded for {resource} in geoid {geoid}.")
    return AvailabilityResponse(**out)
```

- **`session` comes first.** The runtime opens it on the read-only engine,
  passes it in, and closes it. Agents never see it.
- **Handlers are sync.** The runtime runs them in a worker thread with a
  12-second deadline. Postgres cancels queries after 10 seconds.
- **The tool name is the handler's name.** It must be snake_case and unique
  across all modules. Prefix it with the domain, as in `list_usda_census_crops`.
- **Constrain arguments with `Annotated`.** `Limit`, `Resource`, and `Geoid`
  live in `tools/feedstocks.py`. The SDK checks them before the handler runs. Do
  not add `from __future__ import annotations` to a tool module: the SDK
  resolves annotations outside the module, so the aliases must be real objects.
- **Map not-found errors to a hint.** A service `HTTPException` with status 404
  inside `_hint_on_not_found(...)` becomes an error whose message names the
  discovery tools. Other 4xx errors pass their `detail` through. Anything else
  becomes `Internal error (ref=<id>)`, with the traceback in the server log
  only.
- **Check values the output model rejects.** If the service can return values
  the output model does not allow (for example nullable months), raise a
  `ToolError` that says what is missing. Otherwise output validation fails and
  the agent sees only `Internal error`.

Do not write auth, scope checks, rate limiting, or logging in the module. The
runtime does all of these for every tool.

## Tests

Follow `tests/webservice/mcp_server/test_feedstock_tools.py`. Stub the service
with `monkeypatch` so the tests need no database:

```python
def test_registered_on_authenticated_mount_only():
    assert _tool_names({"authenticated"}) >= MY_TOOLS
    assert _tool_names({"public"}) == set()


def test_not_found_names_the_discovery_tool(monkeypatch):
    def missing(*args):
        raise ResourceNotFoundException("nope")

    monkeypatch.setattr(MyService, "get_by_resource", staticmethod(missing))
    with pytest.raises(ToolError, match="Call my_list_resources"):
        my_module.my_get_by_resource(None, resource="nope", geoid="06077")
```

These shared tests in `test_runtime.py` cover every module, and their failure
messages link to this page:

| Test                                    | Fails when                                                                         |
| --------------------------------------- | ---------------------------------------------------------------------------------- |
| `test_default_registry_guard`           | A tool has the wrong tier or scope, or a `get_*` description names no `list_` tool |
| `test_every_tool_module_is_registered`  | A `tools/<domain>.py` module is not called from `default_registry()`               |
| `test_every_tool_is_in_the_guide_table` | A registered tool is missing from the tool table below, or a listed tool is gone   |
| `test_template_satisfies_the_registry`  | `tools/_template.py` no longer passes `Registry.add`                               |

`Registry.add` itself rejects names that are not snake_case, descriptions under
40 characters, a non-public tool without scopes, an output model that is not a
pydantic model, a handler whose first parameter is not `session`, and duplicate
names.

Run them with:

```bash
pixi run python -m pytest tests/webservice/mcp_server -q
```

Then check the tool by hand with MCP Inspector, as described in
[Connecting MCP clients](connecting-clients.md#mcp-inspector).

## Tool table

Every tool registered in `default_registry()`. All are tier `authenticated` with
scope `data:read`, so they are served on `/mcp` only.

| Tool                           | Module          | Service method                        |
| ------------------------------ | --------------- | ------------------------------------- |
| `list_geoids`                  | `feedstocks.py` | `AvailabilityService.list_geoids`     |
| `list_availability_resources`  | `feedstocks.py` | `AvailabilityService.list_resources`  |
| `get_feedstock_availability`   | `feedstocks.py` | `AvailabilityService.get_by_resource` |
| `list_analysis_resources`      | `feedstocks.py` | `AnalysisService.list_resources`      |
| `list_analysis_geoids`         | `feedstocks.py` | `AnalysisService.list_geoids`         |
| `list_analysis_parameters`     | `feedstocks.py` | `AnalysisService.list_parameters`     |
| `get_feedstock_analysis`       | `feedstocks.py` | `AnalysisService.get_by_resource`     |
| `list_feedstock_analysis`      | `feedstocks.py` | `AnalysisService.list_by_resource`    |
| `list_usda_census_crops`       | `usda.py`       | `UsdaCensusService.list_crops`        |
| `list_usda_census_resources`   | `usda.py`       | `UsdaCensusService.list_resources`    |
| `list_usda_census_geoids`      | `usda.py`       | `UsdaCensusService.list_geoids`       |
| `list_usda_census_parameters`  | `usda.py`       | `UsdaCensusService.list_parameters`   |
| `get_usda_census_by_crop`      | `usda.py`       | `UsdaCensusService.get_by_crop`       |
| `get_usda_census_by_resource`  | `usda.py`       | `UsdaCensusService.get_by_resource`   |
| `list_usda_census_by_crop`     | `usda.py`       | `UsdaCensusService.list_by_crop`      |
| `list_usda_census_by_resource` | `usda.py`       | `UsdaCensusService.list_by_resource`  |
| `list_usda_survey_crops`       | `usda.py`       | `UsdaSurveyService.list_crops`        |
| `list_usda_survey_resources`   | `usda.py`       | `UsdaSurveyService.list_resources`    |
| `list_usda_survey_geoids`      | `usda.py`       | `UsdaSurveyService.list_geoids`       |
| `list_usda_survey_parameters`  | `usda.py`       | `UsdaSurveyService.list_parameters`   |
| `get_usda_survey_by_crop`      | `usda.py`       | `UsdaSurveyService.get_by_crop`       |
| `get_usda_survey_by_resource`  | `usda.py`       | `UsdaSurveyService.get_by_resource`   |
| `list_usda_survey_by_crop`     | `usda.py`       | `UsdaSurveyService.list_by_crop`      |
| `list_usda_survey_by_resource` | `usda.py`       | `UsdaSurveyService.list_by_resource`  |

## Further reading

- [MCP server design](../../superpowers/specs/2026-11-19-mcp-server-design.md):
  §3 (registry contract), §4 (tool contract and runtime), and §8.
- The MCP section of the [webservice README](../README.md).
