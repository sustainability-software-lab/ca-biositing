"""Feedstock availability and analysis tools (#604)."""

from __future__ import annotations

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from ca_biositing.webservice.exceptions import ParameterNotFoundException, ResourceNotFoundException
from ca_biositing.webservice.mcp.registry import build_server, default_registry
from ca_biositing.webservice.mcp.runtime import ToolRuntime
from ca_biositing.webservice.mcp.tools import feedstocks
from ca_biositing.webservice.services.analysis_service import AnalysisService
from ca_biositing.webservice.services.availability_service import AvailabilityService

FEEDSTOCK_TOOLS = {
    "list_geoids",
    "list_availability_resources",
    "get_feedstock_availability",
    "list_analysis_resources",
    "list_analysis_geoids",
    "list_analysis_parameters",
    "get_feedstock_analysis",
    "list_feedstock_analysis",
}


def _server(tiers, ro_session_factory=None, dev_mode=False):
    rt = ToolRuntime(ro_session_factory=ro_session_factory, rw_session_factory=None,
                     rate_limit_per_minute=1, dev_mode=dev_mode)
    return build_server(default_registry(), tiers, rt, verifier=None,
                        issuer_url="https://localhost", resource_url="https://localhost/mcp")


def _tool_names(tiers):
    return {t.name for t in anyio.run(_server(tiers).list_tools)}


def test_registered_on_authenticated_mount_only():
    assert _tool_names({"authenticated"}) >= FEEDSTOCK_TOOLS
    assert _tool_names({"public"}) == set()


def test_descriptions_name_a_discovery_tool():
    for spec in default_registry().specs({"authenticated"}):
        if spec.name in FEEDSTOCK_TOOLS and spec.name.startswith("get_"):
            assert "list_" in spec.description, spec.name


@pytest.mark.parametrize("name,args,message", [
    ("get_feedstock_availability", {"resource": "r", "geoid": "6077"}, "string_pattern_mismatch"),
    ("get_feedstock_analysis", {"resource": "r", "geoid": "06O77", "parameter": "ash"},
     "string_pattern_mismatch"),
    ("list_availability_resources", {"limit": 0}, "greater_than_equal"),
    ("list_analysis_parameters", {"limit": 5001}, "less_than_equal"),
])
def test_sdk_rejects_invalid_arguments_before_the_service(monkeypatch, name, args, message):
    """The Annotated constraints are enforced by the SDK, not by calling the handler directly."""
    def must_not_run(*a, **k):
        raise AssertionError("service called despite invalid arguments")

    for service, method in [(AvailabilityService, "get_by_resource"), (AvailabilityService, "list_resources"),
                            (AnalysisService, "get_by_resource"), (AnalysisService, "list_parameters")]:
        monkeypatch.setattr(service, method, staticmethod(must_not_run))
    server = _server({"authenticated"}, ro_session_factory=lambda: None, dev_mode=True)
    with pytest.raises(ToolError, match=message):
        anyio.run(server.call_tool, name, args)


@pytest.mark.parametrize("tool,service,method", [
    (feedstocks.list_availability_resources, AvailabilityService, "list_resources"),
    (feedstocks.list_analysis_resources, AnalysisService, "list_resources"),
    (feedstocks.list_analysis_geoids, AnalysisService, "list_geoids"),
    (feedstocks.list_analysis_parameters, AnalysisService, "list_parameters"),
])
def test_value_lists_bound_and_flag_truncation(monkeypatch, tool, service, method):
    monkeypatch.setattr(service, method, staticmethod(lambda session: ["a", "b", "c"]))
    out = tool(None, limit=2)
    assert out.values == ["a", "b"] and out.truncated is True
    out = tool(None)
    assert out.values == ["a", "b", "c"] and out.truncated is False


def test_get_feedstock_availability_shape(monkeypatch):
    monkeypatch.setattr(AvailabilityService, "get_by_resource", staticmethod(
        lambda session, resource, geoid: {"resource": resource, "geoid": geoid,
                                          "from_month": 4, "to_month": 9}))
    out = feedstocks.get_feedstock_availability(None, resource="almond hulls", geoid="06077")
    assert out.model_dump() == {"resource": "almond hulls", "geoid": "06077",
                                "from_month": 4, "to_month": 9}


@pytest.mark.parametrize("from_month,to_month", [(None, 9), (4, None), (None, None)])
def test_get_feedstock_availability_missing_month_is_an_explicit_error(monkeypatch, from_month, to_month):
    monkeypatch.setattr(AvailabilityService, "get_by_resource", staticmethod(
        lambda session, resource, geoid: {"resource": resource, "geoid": geoid,
                                          "from_month": from_month, "to_month": to_month}))
    with pytest.raises(ToolError, match="No seasonal window recorded for almond hulls in geoid 06000"):
        feedstocks.get_feedstock_availability(None, resource="almond hulls", geoid="06000")


def test_availability_descriptions_explain_statewide_geoid():
    specs = {s.name: s for s in default_registry().specs({"authenticated"})}
    for name in ("list_geoids", "get_feedstock_availability"):
        assert "06000" in specs[name].description and "statewide" in specs[name].description, name


def test_parameter_examples_use_canonical_view_names():
    """analysis_data_view renames 'ash' to 'ash solids', and the lookup has no alias."""
    spec = next(s for s in default_registry().specs({"authenticated"}) if s.name == "list_analysis_parameters")
    assert "ash solids" in spec.description
    assert "ash," not in spec.description.replace("ash solids", "")


def test_get_feedstock_analysis_shape(monkeypatch):
    monkeypatch.setattr(AnalysisService, "get_by_resource", staticmethod(
        lambda session, resource, geoid, parameter: {"resource": resource, "geoid": geoid,
                                                     "parameter": parameter, "value": 41.5,
                                                     "unit": "%"}))
    out = feedstocks.get_feedstock_analysis(None, resource="r", geoid="06077", parameter="ash")
    assert out.model_dump() == {"resource": "r", "geoid": "06077", "parameter": "ash",
                                "value": 41.5, "unit": "%"}


def test_list_feedstock_analysis_bounds_and_flags_truncation(monkeypatch):
    item = {"parameter": "ash", "value": 1.0, "unit": "%", "dimension": None,
            "dimension_value": None, "dimension_unit": None}
    monkeypatch.setattr(AnalysisService, "list_by_resource", staticmethod(
        lambda session, resource, geoid: {"resource": resource, "geoid": geoid,
                                          "data": [item, item, item]}))
    out = feedstocks.list_feedstock_analysis(None, resource="r", geoid="06077", limit=2)
    assert (out.resource, out.geoid, len(out.data), out.truncated) == ("r", "06077", 2, True)
    assert out.data[0].parameter == "ash"
    out = feedstocks.list_feedstock_analysis(None, resource="r", geoid="06077")
    assert len(out.data) == 3 and out.truncated is False


def test_unknown_resource_points_to_discovery_tool(monkeypatch):
    def missing(session, resource, geoid):
        raise ResourceNotFoundException(resource)

    monkeypatch.setattr(AvailabilityService, "get_by_resource", staticmethod(missing))
    with pytest.raises(ToolError, match=r"Resource not found: nope.*list_availability_resources"):
        feedstocks.get_feedstock_availability(None, resource="nope", geoid="06077")


def test_unknown_parameter_points_to_discovery_tool(monkeypatch):
    def missing(session, resource, geoid, parameter):
        raise ParameterNotFoundException(parameter, "x")

    monkeypatch.setattr(AnalysisService, "get_by_resource", staticmethod(missing))
    with pytest.raises(ToolError, match="list_analysis_parameters"):
        feedstocks.get_feedstock_analysis(None, resource="r", geoid="06077", parameter="nope")
