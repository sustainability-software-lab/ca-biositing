"""Feedstock tools. PR 1 ships only the list_geoids smoke tool; PR 2 adds the rest."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ca_biositing.webservice.mcp.principal import DATA_READ
from ca_biositing.webservice.mcp.registry import Registry, ToolSpec
from ca_biositing.webservice.services.availability_service import AvailabilityService


class GeoidList(BaseModel):
    geoids: list[str] = Field(description="5-digit county FIPS codes, sorted")
    truncated: bool = Field(description="True when more geoids exist than `limit`")


def list_geoids(
    session: Session,
    limit: Annotated[int, Field(ge=1, le=5000, description="Maximum geoids to return")] = 500,
) -> GeoidList:
    geoids = AvailabilityService.list_geoids(session)
    return GeoidList(geoids=geoids[:limit], truncated=len(geoids) > limit)


def register(registry: Registry) -> None:
    """Add this module's tools to `registry`."""
    registry.add(
        ToolSpec(
            name="list_geoids",
            description=(
                "List the geoids (5-digit California county FIPS codes, e.g. 06077) that have "
                "feedstock availability data. Call this first to find valid `geoid` values."
            ),
            tier="authenticated",
            scopes=(DATA_READ,),
            handler=list_geoids,
            output_model=GeoidList,
        )
    )
