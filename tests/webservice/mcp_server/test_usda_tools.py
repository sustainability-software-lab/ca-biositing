"""USDA census and survey tools (#605)."""

from __future__ import annotations

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from ca_biositing.webservice.exceptions import (
    CropNotFoundException,
    ParameterNotFoundException,
    ResourceNotFoundException,
)
from ca_biositing.webservice.mcp.registry import build_server, default_registry
from ca_biositing.webservice.mcp.runtime import ToolRuntime
from ca_biositing.webservice.mcp.tools import usda
from ca_biositing.webservice.services.usda_census_service import UsdaCensusService
from ca_biositing.webservice.services.usda_survey_service import UsdaSurveyService

USDA_TOOLS = {
    f"{verb}_usda_{dataset}_{suffix}"
    for dataset in ("census", "survey")
    for verb, suffix in [("list", "crops"), ("list", "resources"), ("list", "geoids"),
                         ("list", "parameters"), ("get", "by_crop"), ("get", "by_resource"),
                         ("list", "by_crop"), ("list", "by_resource")]
}
ITEM = {"parameter": "production", "value": 12.5, "unit": "tons", "dimension": None,
        "dimension_value": None, "dimension_unit": None}
SURVEY_META = {"survey_program_id": 7, "survey_period": "YEAR", "reference_month": "DEC",
               "seasonal_flag": False}


def _server(tiers, ro_session_factory=None, dev_mode=False):
    rt = ToolRuntime(ro_session_factory=ro_session_factory, rw_session_factory=None,
                     rate_limit_per_minute=1, dev_mode=dev_mode)
    return build_server(default_registry(), tiers, rt, verifier=None,
                        issuer_url="https://localhost", resource_url="https://localhost/mcp")


def _tool_names(tiers):
    return {t.name for t in anyio.run(_server(tiers).list_tools)}


def test_registered_on_authenticated_mount_only():
    assert len(USDA_TOOLS) == 16
    assert _tool_names({"authenticated"}) >= USDA_TOOLS
    assert _tool_names({"public"}) == set()


def test_lookup_descriptions_name_a_discovery_tool():
    for spec in default_registry().specs({"authenticated"}):
        if spec.name in USDA_TOOLS and "_by_" in spec.name:
            assert "list_usda_" in spec.description and "_geoids" in spec.description, spec.name


def test_geoid_descriptions_explain_statewide_geoid():
    for spec in default_registry().specs({"authenticated"}):
        if spec.name in USDA_TOOLS and (spec.name.endswith("_geoids") or "_by_" in spec.name):
            assert "06000" in spec.description and "statewide" in spec.description, spec.name
            assert "county FIPS" not in spec.description, spec.name


def test_lookup_descriptions_state_latest_record_only():
    for spec in default_registry().specs({"authenticated"}):
        if spec.name in USDA_TOOLS and "_by_" in spec.name:
            assert "most recent record" in spec.description, spec.name
            assert "List all" not in spec.description, spec.name
            if spec.name.startswith("list_"):
                assert "`truncated` applies within that record" in spec.description, spec.name


@pytest.mark.parametrize("name,args,message", [
    ("get_usda_census_by_crop", {"usda_crop": "corn", "geoid": "6047", "parameter": "p"},
     "string_pattern_mismatch"),
    ("list_usda_survey_by_resource", {"resource": "r", "geoid": "06O47"}, "string_pattern_mismatch"),
    ("get_usda_survey_by_crop", {"usda_crop": "", "geoid": "06047", "parameter": "p"}, "string_too_short"),
    ("list_usda_census_crops", {"limit": 0}, "greater_than_equal"),
    ("list_usda_survey_parameters", {"limit": 5001}, "less_than_equal"),
])
def test_sdk_rejects_invalid_arguments_before_the_service(monkeypatch, name, args, message):
    def must_not_run(*a, **k):
        raise AssertionError("service called despite invalid arguments")

    for service in (UsdaCensusService, UsdaSurveyService):
        for method in ("get_by_crop", "list_by_resource", "list_crops", "list_parameters"):
            monkeypatch.setattr(service, method, staticmethod(must_not_run))
    server = _server({"authenticated"}, ro_session_factory=lambda: None, dev_mode=True)
    with pytest.raises(ToolError, match=message):
        anyio.run(server.call_tool, name, args)


@pytest.mark.parametrize("tool,service,method", [
    (usda.list_usda_census_crops, UsdaCensusService, "list_crops"),
    (usda.list_usda_census_resources, UsdaCensusService, "list_resources"),
    (usda.list_usda_census_geoids, UsdaCensusService, "list_geoids"),
    (usda.list_usda_census_parameters, UsdaCensusService, "list_parameters"),
    (usda.list_usda_survey_crops, UsdaSurveyService, "list_crops"),
    (usda.list_usda_survey_resources, UsdaSurveyService, "list_resources"),
    (usda.list_usda_survey_geoids, UsdaSurveyService, "list_geoids"),
    (usda.list_usda_survey_parameters, UsdaSurveyService, "list_parameters"),
])
def test_value_lists_bound_and_flag_truncation(monkeypatch, tool, service, method):
    monkeypatch.setattr(service, method, staticmethod(lambda session: ["a", "b", "c"]))
    out = tool(None, limit=2)
    assert out.values == ["a", "b"] and out.truncated is True
    out = tool(None)
    assert out.values == ["a", "b", "c"] and out.truncated is False


def test_get_usda_census_by_crop_shape(monkeypatch):
    monkeypatch.setattr(UsdaCensusService, "get_by_crop", staticmethod(
        lambda session, crop, geoid, parameter: {"usda_crop": crop, "resource": None, "geoid": geoid,
                                                 **ITEM, "parameter": parameter}))
    out = usda.get_usda_census_by_crop(None, usda_crop="corn", geoid="06047", parameter="production")
    assert out.model_dump() == {"usda_crop": "corn", "resource": None, "geoid": "06047", **ITEM}


def test_get_usda_survey_by_resource_keeps_survey_metadata(monkeypatch):
    monkeypatch.setattr(UsdaSurveyService, "get_by_resource", staticmethod(
        lambda session, resource, geoid, parameter: {"usda_crop": None, "resource": resource,
                                                     "geoid": geoid, **ITEM, **SURVEY_META}))
    out = usda.get_usda_survey_by_resource(None, resource="almond hulls", geoid="06077",
                                           parameter="production")
    assert out.model_dump() == {"usda_crop": None, "resource": "almond hulls", "geoid": "06077",
                                **ITEM, **SURVEY_META}


def test_list_usda_census_by_resource_bounds_and_flags_truncation(monkeypatch):
    monkeypatch.setattr(UsdaCensusService, "list_by_resource", staticmethod(
        lambda session, resource, geoid: {"usda_crop": None, "resource": resource, "geoid": geoid,
                                          "data": [ITEM, ITEM, ITEM]}))
    out = usda.list_usda_census_by_resource(None, resource="r", geoid="06047", limit=2)
    assert (out.resource, out.geoid, len(out.data), out.truncated) == ("r", "06047", 2, True)
    out = usda.list_usda_census_by_resource(None, resource="r", geoid="06047")
    assert len(out.data) == 3 and out.truncated is False


def test_list_usda_survey_by_crop_keeps_survey_metadata(monkeypatch):
    monkeypatch.setattr(UsdaSurveyService, "list_by_crop", staticmethod(
        lambda session, crop, geoid: {"usda_crop": crop, "resource": None, "geoid": geoid,
                                      "data": [ITEM, ITEM], **SURVEY_META}))
    out = usda.list_usda_survey_by_crop(None, usda_crop="corn", geoid="06047", limit=1)
    assert (out.usda_crop, len(out.data), out.truncated) == ("corn", 1, True)
    assert (out.survey_program_id, out.survey_period, out.reference_month, out.seasonal_flag) == (
        7, "YEAR", "DEC", False)


@pytest.mark.parametrize("tool,service,method,exc,args,hint", [
    (usda.get_usda_census_by_crop, UsdaCensusService, "get_by_crop", CropNotFoundException("nope"),
     {"usda_crop": "nope", "geoid": "06047", "parameter": "p"},
     r"Crop not found: nope\. Call list_usda_census_crops, list_usda_census_geoids, and "
     r"list_usda_census_parameters"),
    (usda.list_usda_survey_by_resource, UsdaSurveyService, "list_by_resource",
     ResourceNotFoundException("nope"), {"resource": "nope", "geoid": "06047"},
     r"Resource not found: nope\. Call list_usda_survey_resources and list_usda_survey_geoids"),
    (usda.get_usda_survey_by_resource, UsdaSurveyService, "get_by_resource",
     ParameterNotFoundException("p", "x"), {"resource": "r", "geoid": "06047", "parameter": "p"},
     "list_usda_survey_parameters"),
])
def test_not_found_points_to_discovery_tools(monkeypatch, tool, service, method, exc, args, hint):
    def missing(*a, **k):
        raise exc

    monkeypatch.setattr(service, method, staticmethod(missing))
    with pytest.raises(ToolError, match=hint):
        tool(None, **args)
