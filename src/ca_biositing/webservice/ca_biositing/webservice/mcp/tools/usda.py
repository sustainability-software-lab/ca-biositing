"""USDA census and survey tools (tier `authenticated`).

Each handler calls one `services/` method; tool modules never issue SQL. The
tools mirror `/v1/feedstocks/usda/{census,survey}` one-to-one, including the
separate by-crop and by-resource lookups.
"""

# No `from __future__ import annotations`: the SDK resolves parameter annotations
# outside this module, so the Annotated aliases below must be real objects.

from typing import Annotated, Callable

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ca_biositing.webservice.mcp.principal import DATA_READ
from ca_biositing.webservice.mcp.registry import Registry, ToolSpec
from ca_biositing.webservice.mcp.tools.feedstocks import (
    Geoid,
    Limit,
    Resource,
    ValueList,
    _hint_on_not_found,
    _values,
)
from ca_biositing.webservice.services.usda_census_service import UsdaCensusService
from ca_biositing.webservice.services.usda_survey_service import UsdaSurveyService
from ca_biositing.webservice.v1.feedstocks.schemas import (
    CensusDataResponse,
    CensusListResponse,
    DataItemResponse,
    SurveyDataResponse,
    SurveyListResponse,
)

Crop = Annotated[str, Field(min_length=1, description="USDA crop name (case-insensitive), e.g. from a list_usda_*_crops tool")]
Parameter = Annotated[str, Field(min_length=1, description="Parameter name, e.g. from a list_usda_*_parameters tool")]


class CensusList(CensusListResponse):
    truncated: bool = Field(description="True when more measurements exist than `limit`")


class SurveyList(SurveyListResponse):
    truncated: bool = Field(description="True when more measurements exist than `limit`")


def _hint(dataset: str, key: str, *, parameter: bool = False) -> str:
    tools = f"list_usda_{dataset}_{key}s and list_usda_{dataset}_geoids"
    if parameter:
        tools = f"list_usda_{dataset}_{key}s, list_usda_{dataset}_geoids, and list_usda_{dataset}_parameters"
    return f"Call {tools} for valid values."


def _bounded(model: type[BaseModel], out: dict, limit: int):
    data = out["data"]
    return model(**{**out, "data": [DataItemResponse(**d) for d in data[:limit]]},
                 truncated=len(data) > limit)


def list_usda_census_crops(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaCensusService.list_crops, session, limit)


def list_usda_census_resources(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaCensusService.list_resources, session, limit)


def list_usda_census_geoids(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaCensusService.list_geoids, session, limit)


def list_usda_census_parameters(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaCensusService.list_parameters, session, limit)


def get_usda_census_by_crop(session: Session, usda_crop: Crop, geoid: Geoid, parameter: Parameter) -> CensusDataResponse:
    with _hint_on_not_found(_hint("census", "crop", parameter=True)):
        return CensusDataResponse(**UsdaCensusService.get_by_crop(session, usda_crop, geoid, parameter))


def get_usda_census_by_resource(session: Session, resource: Resource, geoid: Geoid, parameter: Parameter) -> CensusDataResponse:
    with _hint_on_not_found(_hint("census", "resource", parameter=True)):
        return CensusDataResponse(**UsdaCensusService.get_by_resource(session, resource, geoid, parameter))


def list_usda_census_by_crop(session: Session, usda_crop: Crop, geoid: Geoid, limit: Limit = 500) -> CensusList:
    with _hint_on_not_found(_hint("census", "crop")):
        out = UsdaCensusService.list_by_crop(session, usda_crop, geoid)
    return _bounded(CensusList, out, limit)


def list_usda_census_by_resource(session: Session, resource: Resource, geoid: Geoid, limit: Limit = 500) -> CensusList:
    with _hint_on_not_found(_hint("census", "resource")):
        out = UsdaCensusService.list_by_resource(session, resource, geoid)
    return _bounded(CensusList, out, limit)


def list_usda_survey_crops(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaSurveyService.list_crops, session, limit)


def list_usda_survey_resources(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaSurveyService.list_resources, session, limit)


def list_usda_survey_geoids(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaSurveyService.list_geoids, session, limit)


def list_usda_survey_parameters(session: Session, limit: Limit = 500) -> ValueList:
    return _values(UsdaSurveyService.list_parameters, session, limit)


def get_usda_survey_by_crop(session: Session, usda_crop: Crop, geoid: Geoid, parameter: Parameter) -> SurveyDataResponse:
    with _hint_on_not_found(_hint("survey", "crop", parameter=True)):
        return SurveyDataResponse(**UsdaSurveyService.get_by_crop(session, usda_crop, geoid, parameter))


def get_usda_survey_by_resource(session: Session, resource: Resource, geoid: Geoid, parameter: Parameter) -> SurveyDataResponse:
    with _hint_on_not_found(_hint("survey", "resource", parameter=True)):
        return SurveyDataResponse(**UsdaSurveyService.get_by_resource(session, resource, geoid, parameter))


def list_usda_survey_by_crop(session: Session, usda_crop: Crop, geoid: Geoid, limit: Limit = 500) -> SurveyList:
    with _hint_on_not_found(_hint("survey", "crop")):
        out = UsdaSurveyService.list_by_crop(session, usda_crop, geoid)
    return _bounded(SurveyList, out, limit)


def list_usda_survey_by_resource(session: Session, resource: Resource, geoid: Geoid, limit: Limit = 500) -> SurveyList:
    with _hint_on_not_found(_hint("survey", "resource")):
        out = UsdaSurveyService.list_by_resource(session, resource, geoid)
    return _bounded(SurveyList, out, limit)


_CENSUS = "USDA Census of Agriculture"
_SURVEY = "USDA NASS survey"
_LATEST = (" Returns only the most recent record (by year) for that commodity and geoid; "
           "older years are not included.")
_LATEST_LIST = _LATEST[:-1] + ", and `truncated` applies within that record."

_TOOLS: list[tuple[Callable, type[BaseModel], str]] = [
    (list_usda_census_crops, ValueList,
     f"List USDA crop names that have {_CENSUS} data. Call this first to find valid "
     "`usda_crop` values for get_usda_census_by_crop and list_usda_census_by_crop."),
    (list_usda_census_resources, ValueList,
     f"List resource names mapped to USDA commodities with {_CENSUS} data. Call this first "
     "to find valid `resource` values for get_usda_census_by_resource and list_usda_census_by_resource."),
    (list_usda_census_geoids, ValueList,
     f"List geoids (5-digit California FIPS codes: counties such as 06077, or 06000 for statewide) that have {_CENSUS} "
     "data. Call this first to find valid `geoid` values for the census tools."),
    (list_usda_census_parameters, ValueList,
     f"List {_CENSUS} parameter names (e.g. area harvested, production). Call this first "
     "to find valid `parameter` values for the get_usda_census_* tools."),
    (get_usda_census_by_crop, CensusDataResponse,
     f"Get one {_CENSUS} value (with unit) for a USDA crop in one county, or statewide for geoid 06000. Call "
     "list_usda_census_crops, list_usda_census_geoids, and list_usda_census_parameters first." + _LATEST),
    (get_usda_census_by_resource, CensusDataResponse,
     f"Get one {_CENSUS} value (with unit) for a feedstock resource, via its mapped USDA "
     "commodity, in one county, or statewide for geoid 06000. Call list_usda_census_resources, list_usda_census_geoids, "
     "and list_usda_census_parameters first." + _LATEST),
    (list_usda_census_by_crop, CensusList,
     f"List the {_CENSUS} measurements for a USDA crop in one county, or statewide for geoid 06000. Call "
     "list_usda_census_crops and list_usda_census_geoids first." + _LATEST_LIST),
    (list_usda_census_by_resource, CensusList,
     f"List the {_CENSUS} measurements for a feedstock resource, via its mapped USDA "
     "commodity, in one county, or statewide for geoid 06000. Call list_usda_census_resources and list_usda_census_geoids first." + _LATEST_LIST),
    (list_usda_survey_crops, ValueList,
     f"List USDA crop names that have {_SURVEY} data. Call this first to find valid "
     "`usda_crop` values for get_usda_survey_by_crop and list_usda_survey_by_crop."),
    (list_usda_survey_resources, ValueList,
     f"List resource names mapped to USDA commodities with {_SURVEY} data. Call this first "
     "to find valid `resource` values for get_usda_survey_by_resource and list_usda_survey_by_resource."),
    (list_usda_survey_geoids, ValueList,
     f"List geoids (5-digit California FIPS codes: counties such as 06077, or 06000 for statewide) that have {_SURVEY} "
     "data. Call this first to find valid `geoid` values for the survey tools."),
    (list_usda_survey_parameters, ValueList,
     f"List {_SURVEY} parameter names. Call this first to find valid `parameter` values "
     "for the get_usda_survey_* tools."),
    (get_usda_survey_by_crop, SurveyDataResponse,
     f"Get one {_SURVEY} value (with unit and survey metadata) for a USDA crop in one county, or statewide for geoid 06000. "
     "Call list_usda_survey_crops, list_usda_survey_geoids, and list_usda_survey_parameters first." + _LATEST),
    (get_usda_survey_by_resource, SurveyDataResponse,
     f"Get one {_SURVEY} value (with unit and survey metadata) for a feedstock resource, via "
     "its mapped USDA commodity, in one county, or statewide for geoid 06000. Call list_usda_survey_resources, "
     "list_usda_survey_geoids, and list_usda_survey_parameters first." + _LATEST),
    (list_usda_survey_by_crop, SurveyList,
     f"List the {_SURVEY} measurements for a USDA crop in one county, or statewide for geoid 06000. Call "
     "list_usda_survey_crops and list_usda_survey_geoids first." + _LATEST_LIST),
    (list_usda_survey_by_resource, SurveyList,
     f"List the {_SURVEY} measurements for a feedstock resource, via its mapped USDA "
     "commodity, in one county, or statewide for geoid 06000. Call list_usda_survey_resources and list_usda_survey_geoids first." + _LATEST_LIST),
]


def register(registry: Registry) -> None:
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
