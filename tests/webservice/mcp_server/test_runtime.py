"""Registry contract and runtime wrapper (spec §4)."""

from __future__ import annotations

import importlib
import logging
import pkgutil
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import anyio
import pytest
from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from ca_biositing.webservice.mcp.principal import McpAccessToken
from ca_biositing.webservice.mcp.ratelimit import consume
from ca_biositing.webservice.mcp import tools as tools_pkg
from ca_biositing.webservice.mcp.registry import GUIDE, Registry, ToolSpec, default_registry
from ca_biositing.webservice.mcp.runtime import ToolRuntime, make_tool


class Out(BaseModel):
    value: int


def _spec(handler, scopes=("data:read",), output_model=Out, name="probe_tool"):
    return ToolSpec(name=name, description="Probe tool used only by the runtime unit tests.",
                    tier="authenticated", scopes=scopes, handler=handler, output_model=output_model)


def _token(api_user_id=7, scopes=("data:read",)):
    return McpAccessToken(token="t", client_id="apikey", scopes=list(scopes), expires_at=None,
                          resource="http://localhost:8000/mcp", subject=str(api_user_id),
                          kind="apikey", api_user_id=api_user_id, username="alice")


def _call(tool, token, **kwargs):
    async def go():
        reset = auth_context_var.set(AuthenticatedUser(token)) if token else None
        try:
            return await tool(**kwargs)
        finally:
            if reset is not None:
                auth_context_var.reset(reset)
    return anyio.run(go)


@pytest.fixture
def runtime(session_factory):
    return ToolRuntime(ro_session_factory=session_factory, rw_session_factory=session_factory,
                       rate_limit_per_minute=2, deadline_seconds=0.5)


def test_handler_gets_session_and_args(runtime):
    seen = {}

    def handler(session, n: int = 1) -> Out:
        seen["session"] = session
        return Out(value=n)

    assert _call(make_tool(_spec(handler), runtime), _token(), n=3) == Out(value=3)
    assert seen["session"] is not None


def test_signature_hides_session_and_sets_output(runtime):
    import inspect

    def handler(session, n: int = 1) -> Out:
        return Out(value=n)

    sig = inspect.signature(make_tool(_spec(handler), runtime))
    assert list(sig.parameters) == ["n"]
    assert sig.return_annotation is Out


def test_missing_scope_is_rejected(runtime):
    tool = make_tool(_spec(lambda session: Out(value=1), scopes=("kb:query",)), runtime)
    with pytest.raises(ToolError, match="insufficient scope"):
        _call(tool, _token())


def test_no_principal_is_rejected(runtime):
    with pytest.raises(ToolError, match="authentication required"):
        _call(make_tool(_spec(lambda session: Out(value=1)), runtime), None)


def test_rate_limit_per_principal(runtime):
    tool = make_tool(_spec(lambda session: Out(value=1)), runtime)
    _call(tool, _token())
    _call(tool, _token())
    with pytest.raises(ToolError, match=r"rate limit exceeded; retry after \d+ s"):
        _call(tool, _token())
    assert _call(tool, _token(api_user_id=8)) == Out(value=1)


def test_rate_window_resets_after_60s(session_factory):
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with session_factory() as s:
        assert consume(s, 1, 1, now=t0) is None
        assert consume(s, 1, 1, now=t0 + timedelta(seconds=10)) == 50
        assert consume(s, 1, 1, now=t0 + timedelta(seconds=61)) is None


def test_deadline_maps_to_timeout_message(runtime):
    def slow(session) -> Out:
        time.sleep(2)
        return Out(value=1)

    with pytest.raises(ToolError, match="timed out"):
        _call(make_tool(_spec(slow), runtime), _token())


def test_deadline_covers_rate_limit_check(runtime, monkeypatch):
    import ca_biositing.webservice.mcp.runtime as rt_mod

    def slow_consume(rt, api_user_id):
        time.sleep(2)

    monkeypatch.setattr(rt_mod, "_consume", slow_consume)
    started = time.monotonic()
    with pytest.raises(ToolError, match="timed out"):
        _call(make_tool(_spec(lambda session: Out(value=1)), runtime), _token())
    assert time.monotonic() - started < 1.5


def test_client_errors_pass_detail(runtime):
    def handler(session) -> Out:
        raise HTTPException(status_code=404, detail="unknown geoid; call list_geoids")

    with pytest.raises(ToolError, match="unknown geoid; call list_geoids"):
        _call(make_tool(_spec(handler), runtime), _token())


def test_unexpected_errors_are_opaque_and_logged(runtime, caplog):
    def handler(session) -> Out:
        raise RuntimeError("password=hunter2")

    with caplog.at_level(logging.INFO), pytest.raises(ToolError) as info:
        _call(make_tool(_spec(handler), runtime), _token())
    assert "hunter2" not in str(info.value)
    assert "Internal error (ref=" in str(info.value)
    ref = str(info.value).split("ref=")[1].rstrip(")")
    assert any(ref in r.getMessage() for r in caplog.records)


def test_wrong_output_type_is_internal_error(runtime):
    class Other(BaseModel):
        x: int = 1

    with pytest.raises(ToolError, match="Internal error"):
        _call(make_tool(_spec(lambda session: Other()), runtime), _token())


def test_log_line_has_no_args_or_email(runtime, caplog):
    def handler(session, query: str = "") -> Out:
        return Out(value=1)

    with caplog.at_level(logging.INFO, logger="ca_biositing.webservice.mcp.runtime"):
        _call(make_tool(_spec(handler), runtime), _token(), query="secret-arg@example.org")
    line = next(r.getMessage() for r in caplog.records if "mcp_tool_call" in r.getMessage())
    assert "tool=probe_tool" in line and "api_user_id=7" in line and "outcome=ok" in line
    assert "secret-arg" not in line


@pytest.mark.parametrize(
    "overrides, match",
    [
        ({"name": "Bad-Name"}, "snake_case"),
        ({"description": "too short"}, "40"),
        ({"scopes": ()}, "scope"),
        ({"output_model": dict}, "output_model"),
    ],
)
def test_registry_rejects_bad_specs(overrides, match):
    base = dict(name="ok_tool", description="A description that is long enough for agents.",
                tier="authenticated", scopes=("data:read",), handler=lambda session: Out(value=1),
                output_model=Out)
    base.update(overrides)
    with pytest.raises(ValueError, match=match):
        Registry().add(ToolSpec(**base))


def test_registry_rejects_duplicates_and_filters_tiers():
    r = Registry()
    spec = _spec(lambda session: Out(value=1))
    r.add(spec)
    with pytest.raises(ValueError, match="duplicate"):
        r.add(spec)
    assert r.specs({"public"}) == []
    assert r.specs({"authenticated"}) == [spec]


def test_registry_errors_link_the_guide():
    with pytest.raises(ValueError, match=re.escape(GUIDE)):
        Registry().add(_spec(lambda session: Out(value=1), name="Bad-Name"))


def test_default_registry_guard():
    """Every registered tool follows the contract (spec §4, §7 guard test)."""
    specs = default_registry().specs({"public", "authenticated", "kb"})
    assert {s.name for s in specs} >= {"list_geoids", "get_feedstock_availability", "get_feedstock_analysis"}
    for s in specs:
        assert s.tier == "authenticated" and "data:read" in s.scopes, f"{s.name}: wrong tier or scope. See {GUIDE}"
        if s.name.startswith("get_"):
            assert "list_" in s.description, f"{s.name}: description must name a discovery tool. See {GUIDE}"


def test_every_tool_module_is_registered():
    """Checklist step 5: a new tools/<domain>.py must be wired into default_registry()."""
    names = {s.name for s in default_registry().specs({"public", "authenticated", "kb"})}
    for info in pkgutil.iter_modules(tools_pkg.__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{tools_pkg.__name__}.{info.name}")
        local = Registry()
        module.register(local)
        assert local.specs({"public", "authenticated", "kb"}), f"tools/{info.name}.py registers no tools. See {GUIDE}"
        missing = {s.name for s in local.specs({"public", "authenticated", "kb"})} - names
        assert not missing, f"tools/{info.name}.py is not registered in default_registry(). See {GUIDE}"


def test_every_tool_is_in_the_guide_table():
    """Checklist step 7: the guide's tool table lists every registered tool."""
    guide = (Path(__file__).parents[3] / GUIDE).read_text()
    table = guide.split("\n## Tool table\n", 1)[1].split("\n## ", 1)[0]
    listed = set(re.findall(r"^\| `([a-z0-9_]+)`", table, flags=re.M))
    names = {s.name for s in default_registry().specs({"public", "authenticated", "kb"})}
    assert names - listed == set(), f"add these tools to the tool table in {GUIDE}"
    assert listed - names == set(), f"remove these tools from the tool table in {GUIDE}"


def test_template_satisfies_the_registry():
    """tools/_template.py is the copy-me module; it must keep passing Registry.add."""
    from ca_biositing.webservice.mcp.tools import _template

    local = Registry()
    _template.register(local)
    assert [s.name for s in local.specs({"authenticated"})] == ["example_list_resources", "example_get_by_resource"]
    assert not {s.name for s in local.specs({"authenticated"})} & {
        s.name for s in default_registry().specs({"public", "authenticated", "kb"})}
