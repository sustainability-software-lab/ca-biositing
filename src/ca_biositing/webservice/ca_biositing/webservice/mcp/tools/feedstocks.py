"""Feedstock availability and analysis tools (tier `authenticated`).

Each handler calls one `services/` method; tool modules never issue SQL.
"""

# No `from __future__ import annotations`: the SDK resolves parameter annotations
# outside this module, so the Annotated aliases below must be real objects.

from contextlib import contextmanager
from typing import Annotated, Callable, Iterator

from fastapi import HTTPException
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ca_biositing.webservice.mcp.principal import DATA_READ
from ca_biositing.webservice.mcp.registry import Registry, ToolSpec
from ca_biositing.webservice.services.analysis_service import AnalysisService
from ca_biositing.webservice.services.availability_service import AvailabilityService
from ca_biositing.webservice.v1.feedstocks.schemas import (
    AnalysisDataResponse,
    AvailabilityResponse,
    DataItemResponse,
)

Limit = Annotated[int, Field(ge=1, le=5000, description="Maximum items to return")]
Resource = Annotated[str, Field(min_length=1, description="Resource name, e.g. from a list_*_resources tool")]
Geoid = Annotated[str, Field(pattern=r"^\d{5}$", description="5-digit California FIPS code: a county such as 06077, or 06000 for statewide")]


class GeoidList(BaseModel):
    geoids: list[str] = Field(description="5-digit California FIPS codes, sorted; 06000 means statewide")
    truncated: bool = Field(description="True when more geoids exist than `limit`")


class ValueList(BaseModel):
    values: list[str] = Field(description="Distinct queryable values, sorted")
    truncated: bool = Field(description="True when more values exist than `limit`")


class AnalysisList(BaseModel):
    resource: str = Field(description="Resource name")
    geoid: str = Field(description="5-digit county FIPS code")
    data: list[DataItemResponse] = Field(description="Analysis measurements, in observation order")
    truncated: bool = Field(description="True when more measurements exist than `limit`")


@contextmanager
def _hint_on_not_found(hint: str) -> Iterator[None]:
    """Turn a service 404 into an agent-actionable ToolError naming the discovery tool."""
    try:
        yield
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        raise ToolError(f"{exc.detail}. {hint}") from None


def _values(fetch: Callable[[Session], list[str]], session: Session, limit: int) -> ValueList:
    values = fetch(session)
    return ValueList(values=values[:limit], truncated=len(values) > limit)


def list_geoids(session: Session, limit: Limit = 500) -> GeoidList:
    geoids = AvailabilityService.list_geoids(session)
    return GeoidList(geoids=geoids[:limit], truncated=len(geoids) > limit)


def list_availability_resources(session: Session, limit: Limit = 500) -> ValueList:
    return _values(AvailabilityService.list_resources, session, limit)


def get_feedstock_availability(session: Session, resource: Resource, geoid: Geoid) -> AvailabilityResponse:
    with _hint_on_not_found("Call list_availability_resources and list_geoids for valid values."):
        out = AvailabilityService.get_by_resource(session, resource, geoid)
    # resource_availability months are nullable; say so instead of failing output validation.
    if out["from_month"] is None or out["to_month"] is None:
        raise ToolError(f"No seasonal window recorded for {resource} in geoid {geoid}.")
    return AvailabilityResponse(**out)


def list_analysis_resources(session: Session, limit: Limit = 500) -> ValueList:
    return _values(AnalysisService.list_resources, session, limit)


def list_analysis_geoids(session: Session, limit: Limit = 500) -> ValueList:
    return _values(AnalysisService.list_geoids, session, limit)


def list_analysis_parameters(session: Session, limit: Limit = 500) -> ValueList:
    return _values(AnalysisService.list_parameters, session, limit)


def get_feedstock_analysis(
    session: Session,
    resource: Resource,
    geoid: Geoid,
    parameter: Annotated[str, Field(min_length=1, description="Parameter name, e.g. from list_analysis_parameters")],
) -> AnalysisDataResponse:
    with _hint_on_not_found(
        "Call list_analysis_resources, list_analysis_geoids, and list_analysis_parameters for valid values."
    ):
        return AnalysisDataResponse(**AnalysisService.get_by_resource(session, resource, geoid, parameter))


def list_feedstock_analysis(session: Session, resource: Resource, geoid: Geoid, limit: Limit = 500) -> AnalysisList:
    with _hint_on_not_found("Call list_analysis_resources and list_analysis_geoids for valid values."):
        out = AnalysisService.list_by_resource(session, resource, geoid)
    data = out["data"]
    return AnalysisList(resource=out["resource"], geoid=out["geoid"],
                        data=[DataItemResponse(**d) for d in data[:limit]], truncated=len(data) > limit)


_ANALYSIS_GEOID_NOTE = (
    " Note: analysis geoids are currently unpopulated upstream, so this may return no data."
)

_TOOLS: list[tuple[Callable, type[BaseModel], str]] = [
    (list_geoids, GeoidList,
     "List the geoids (5-digit California FIPS codes) that have feedstock availability "
     "data. 06000 means statewide California, not a county. Call this first to find valid "
     "`geoid` values."),
    (list_availability_resources, ValueList,
     "List resource names that have seasonal availability data. Call this first to find "
     "valid `resource` values for get_feedstock_availability."),
    (get_feedstock_availability, AvailabilityResponse,
     "Get the seasonal availability window (from_month to to_month, 1-12) of a feedstock "
     "resource for one California geoid. Report results for geoid 06000 as statewide, not "
     "county-specific. Call list_availability_resources and list_geoids first to find valid "
     "`resource` and `geoid` values."),
    (list_analysis_resources, ValueList,
     "List resource names that have laboratory analysis data (proximate, ultimate, "
     "compositional). Call this first to find valid `resource` values for the analysis tools."),
    (list_analysis_geoids, ValueList,
     "List geoids (5-digit county FIPS codes) that have laboratory analysis data. Call this "
     "first to find valid `geoid` values for the analysis tools." + _ANALYSIS_GEOID_NOTE),
    (list_analysis_parameters, ValueList,
     "List analysis parameter names (e.g. ash solids, moisture, glucan). Call this first to find "
     "valid `parameter` values for get_feedstock_analysis."),
    (get_feedstock_analysis, AnalysisDataResponse,
     "Get one laboratory analysis value (with unit) for a feedstock resource in one county. "
     "Call list_analysis_resources, list_analysis_geoids, and list_analysis_parameters first "
     "to find valid arguments." + _ANALYSIS_GEOID_NOTE),
    (list_feedstock_analysis, AnalysisList,
     "List all laboratory analysis measurements (parameter, value, unit, dimension) for a "
     "feedstock resource in one county. Call list_analysis_resources and list_analysis_geoids "
     "first to find valid arguments." + _ANALYSIS_GEOID_NOTE),
]


def register(registry: Registry) -> None:
    """Add this module's tools to `registry`."""
    for handler, output_model, description in _TOOLS:
        registry.add(
            ToolSpec(
                name=handler.__name__,
                description=description,
                tier="authenticated",
                scopes=(DATA_READ,),
                handler=handler,
                output_model=output_model,
            )
        )
