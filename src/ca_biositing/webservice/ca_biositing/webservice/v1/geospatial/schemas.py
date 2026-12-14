"""Pydantic v2 response schemas for BioCirV Geospatial API (`/v1/geospatial`).

Designed to be shared directly between FastAPI REST endpoints and future MCP
tools (`mcp/tools/geospatial.py`, per `docs/superpowers/specs/2026-11-19-mcp-server-design.md`)
so REST and MCP output contracts cannot drift.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class FacilityTypeSummary(BaseModel):
    """Coverage summary for a single infrastructure facility type in California."""

    facility_type: str
    category: str
    geometry_type: str
    record_count: int = Field(..., ge=0)
    with_capacity_count: int = Field(..., ge=0)
    counties_covered: int = Field(..., ge=0)


class InfrastructureDiscoveryResponse(BaseModel):
    """Discovery catalog of available infrastructure types and categories."""

    total_records: int = Field(..., ge=0)
    categories: list[str]
    facility_types: list[FacilityTypeSummary]


class InfrastructureItem(BaseModel):
    """Flattened California infrastructure record (`biocirv_public.mv_infrastructure`)."""

    infrastructure_uid: str
    source_table: str
    source_id: str
    facility_type: str
    category: str
    sub_type: Optional[str] = None
    name: Optional[str] = None
    commodity_or_feedstock: Optional[str] = None
    status: Optional[str] = None
    county_name: Optional[str] = None
    region_name: Optional[str] = None
    geoid: Optional[str] = None
    city: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    geometry_type: str
    primary_capacity_value: Optional[float] = None
    primary_capacity_unit: Optional[str] = None
    primary_capacity_metric: Optional[str] = None
    distance_miles: Optional[float] = Field(
        default=None,
        description="Distance in miles from (center_lat, center_lon) when a point-radius filter is provided",
    )
    properties: dict[str, Any] = Field(default_factory=dict)
    geometry_geojson: Optional[dict[str, Any]] = Field(
        default=None,
        description="GeoJSON geometry in EPSG:4326 (populated only when include_geometry=true)",
    )


class InfrastructureListResponse(BaseModel):
    """Bounded paginated list of California infrastructure facilities/segments."""

    total: int = Field(..., ge=0, description="Total matching records before pagination")
    skip: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    truncated: bool = Field(
        ..., description="True when more matching records exist beyond skip + len(data)"
    )
    data: list[InfrastructureItem]


class ProximityPairItem(BaseModel):
    """Nearest-neighbor pairing between an origin facility and its closest target."""

    origin_uid: str
    origin_name: Optional[str] = None
    origin_facility_type: str
    origin_county: Optional[str] = None
    target_uid: str
    target_name: Optional[str] = None
    target_facility_type: str
    target_county: Optional[str] = None
    distance_miles: float = Field(..., ge=0.0)


class ProximityStatsResponse(BaseModel):
    """Nearest-neighbor distance statistics between two infrastructure subsets."""

    origin_count: int = Field(..., ge=0)
    matched_count: int = Field(..., ge=0)
    mean_distance_miles: Optional[float] = None
    median_distance_miles: Optional[float] = None
    p90_distance_miles: Optional[float] = None
    min_distance_miles: Optional[float] = None
    max_distance_miles: Optional[float] = None
    radius_miles: Optional[float] = None
    within_radius_count: Optional[int] = Field(
        default=None,
        description="Number of origin records whose nearest target is within radius_miles",
    )
    sample_pairs: list[ProximityPairItem] = Field(default_factory=list)
    truncated: bool = False


class BiomassHexItem(BaseModel):
    """2 km EPSG:3310 hexagonal biomass rollup cell (`biocirv_public.mv_landiq_biomass_hex`)."""

    hex_id: str
    resource_name: str
    county_name: str
    primary_ag_product: Optional[str] = None
    hex_acres: float = Field(..., ge=0.0)
    parcel_count: int = Field(..., ge=0)
    biomass_estimation_method: str
    volume_reference_year: Optional[int] = None
    gross_dry_tons: Optional[float] = None
    collectible_dry_tons: Optional[float] = None
    wet_tons: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    geometry_geojson: Optional[dict[str, Any]] = None


class BiomassWithinDistanceResponse(BaseModel):
    """Aggregated biomass availability within a specified distance of a point or infrastructure set."""

    resource_name: str
    radius_miles: float = Field(..., gt=0.0)
    anchor_description: str
    matching_hex_count: int = Field(..., ge=0)
    total_acres: float = Field(default=0.0, ge=0.0)
    total_gross_dry_tons: Optional[float] = None
    total_collectible_dry_tons: Optional[float] = None
    total_wet_tons: Optional[float] = None
    counties: list[str] = Field(default_factory=list)
    hexes: list[BiomassHexItem] = Field(default_factory=list)
    truncated: bool = False
