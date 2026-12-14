"""Open, per-IP rate-limited router for BioCirV Geospatial queries (`/v1/geospatial`).

Reads exclusively from the public PostGIS materialized views in `biocirv_public`
(`mv_infrastructure` and `mv_landiq_biomass_hex`). Protected by a thread-safe,
bounded per-IP fixed-window rate limiter matching the `/v1/public` contract.
"""

from __future__ import annotations

import ipaddress
import threading
import time
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from ca_biositing.webservice.config import config
from ca_biositing.webservice.dependencies import SessionDep
from ca_biositing.webservice.exceptions import ParameterErrorException
from ca_biositing.webservice.services.geospatial_service import (
    MAX_GEOMETRY_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    MAX_PAGE_SKIP,
    MAX_RADIUS_MILES,
    MAX_SAMPLE_PAIRS,
    GeospatialService,
)

from .schemas import (
    BiomassWithinDistanceResponse,
    InfrastructureDiscoveryResponse,
    InfrastructureListResponse,
    ProximityStatsResponse,
)

_RATE_LIMIT_WINDOW_SECONDS = 60.0
_MAX_RATE_LIMIT_BUCKETS = 10_000
_rate_limit_lock = threading.Lock()
_ip_rate_buckets: dict[str, tuple[float, int]] = {}


def get_geospatial_pagination_params(
    skip: int = Query(0, ge=0, le=MAX_PAGE_SKIP, description="Number of records to skip"),
    limit: int = Query(
        100,
        ge=1,
        le=MAX_PAGE_LIMIT,
        description="Maximum number of records to return (1-500; max 50 when include_geometry=true)",
    ),
) -> dict[str, int]:
    """Bounded pagination parameters (`0 <= skip <= 10000`, `1 <= limit <= 500`) for `/v1/geospatial`."""
    return {"skip": skip, "limit": limit}


GeospatialPaginationDep = Annotated[dict[str, int], Depends(get_geospatial_pagination_params)]


def reset_geospatial_rate_limiter() -> None:
    """Reset the in-memory IP rate limit buckets (used in tests)."""
    with _rate_limit_lock:
        _ip_rate_buckets.clear()


def _normalize_ip_bucket_key(raw_ip: str) -> str:
    """Group IPv6 clients by /64 prefix to prevent /128 rotation bucket-eviction attacks."""
    cleaned = raw_ip.strip()[:64]
    try:
        addr = ipaddress.ip_address(cleaned)
        if addr.version == 6:
            return str(ipaddress.ip_network(f"{addr}/64", strict=False))
        return str(addr)
    except ValueError:
        return cleaned or "unknown"


def _resolve_client_ip(request: Request) -> str:
    """Resolve client IP for rate limiting, ignoring spoofable leftmost X-Forwarded-For."""
    if config.public_rate_limit_trust_x_forwarded_for:
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            hops = [h.strip() for h in forwarded_for.split(",") if h.strip()]
            trusted_hops = max(1, int(getattr(config, "public_rate_limit_trusted_proxy_hops", 1)))
            if hops:
                idx = max(0, len(hops) - trusted_hops)
                return _normalize_ip_bucket_key(hops[idx])
    if request.client and request.client.host:
        return _normalize_ip_bucket_key(request.client.host)
    return "unknown"


def geospatial_rate_limit(request: Request) -> None:
    """Enforce thread-safe, bounded per-IP fixed-window rate limiting on `/v1/geospatial`."""
    client_ip = _resolve_client_ip(request)
    now = time.monotonic()
    max_requests = config.public_rate_limit_per_minute

    with _rate_limit_lock:
        if (
            client_ip not in _ip_rate_buckets
            and len(_ip_rate_buckets) >= _MAX_RATE_LIMIT_BUCKETS
        ):
            expired_ips = [
                ip
                for ip, (w_start, _) in _ip_rate_buckets.items()
                if (now - w_start) >= _RATE_LIMIT_WINDOW_SECONDS
            ]
            for ip in expired_ips:
                del _ip_rate_buckets[ip]
            if len(_ip_rate_buckets) >= _MAX_RATE_LIMIT_BUCKETS:
                # Prefer evicting non-throttled entries so throttled callers cannot reset bans.
                victim = next(
                    (ip for ip, (_, c) in _ip_rate_buckets.items() if c <= max_requests),
                    next(iter(_ip_rate_buckets)),
                )
                del _ip_rate_buckets[victim]

        window_start, count = _ip_rate_buckets.get(client_ip, (now, 0))
        if (now - window_start) >= _RATE_LIMIT_WINDOW_SECONDS:
            window_start = now
            count = 0

        count += 1
        _ip_rate_buckets[client_ip] = (window_start, count)

    if count > max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Geospatial API rate limit exceeded. Please retry after 60 seconds.",
            headers={"Retry-After": "60"},
        )


router = APIRouter(
    prefix="/geospatial",
    tags=["geospatial"],
    dependencies=[Depends(geospatial_rate_limit)],
)


@router.get(
    "/discovery/infrastructure",
    response_model=InfrastructureDiscoveryResponse,
    summary="Discover available California infrastructure types, categories, and counts",
)
def discover_infrastructure(session: SessionDep) -> dict:
    """List valid `facility_type` and `category` values with record and county coverage counts.

    Call this discovery endpoint first to find valid `facility_type` and `category`
    filter values for `/v1/geospatial/infrastructure`, `/v1/geospatial/infrastructure/proximity`,
    and `/v1/geospatial/biomass/within-distance`.
    """
    return GeospatialService.discover_infrastructure(session)


@router.get(
    "/infrastructure",
    response_model=InfrastructureListResponse,
    summary="Search and list California infrastructure facilities and transport networks",
)
def list_infrastructure(
    session: SessionDep,
    pagination: GeospatialPaginationDep,
    facility_type: Optional[str] = Query(
        None,
        max_length=250,
        description=(
            "Comma-separated facility_type values (e.g. 'tomato_processor' or "
            "'livestock_anaerobic_digester,msw_anaerobic_digester'). "
            "Call /v1/geospatial/discovery/infrastructure for valid values."
        ),
    ),
    category: Optional[str] = Query(
        None,
        max_length=250,
        description="Comma-separated category values (conversion, energy, feedstock_source, processing, transport, waste)",
    ),
    county: Optional[str] = Query(
        None,
        max_length=250,
        description="Comma-separated California county names (case-insensitive, e.g. 'merced,stanislaus')",
    ),
    region: Optional[str] = Query(
        None,
        max_length=250,
        description="Comma-separated California region names (case-insensitive)",
    ),
    search: Optional[str] = Query(
        None,
        max_length=100,
        description="Case-insensitive substring search across facility name, commodity, and sub_type",
    ),
    commodity: Optional[str] = Query(
        None,
        max_length=100,
        description="Case-insensitive substring filter on commodity/feedstock or name (e.g. 'almond')",
    ),
    has_capacity: Optional[bool] = Query(
        None, description="Filter to facilities with (true) or without (false) a headline capacity/throughput metric"
    ),
    min_lat: Optional[float] = Query(None, ge=32.0, le=42.5, description="Bounding box min latitude (WGS84)"),
    max_lat: Optional[float] = Query(None, ge=32.0, le=42.5, description="Bounding box max latitude (WGS84)"),
    min_lon: Optional[float] = Query(None, ge=-125.0, le=-113.5, description="Bounding box min longitude (WGS84)"),
    max_lon: Optional[float] = Query(None, ge=-125.0, le=-113.5, description="Bounding box max longitude (WGS84)"),
    center_lat: Optional[float] = Query(
        None, ge=32.0, le=42.5, description="Point-radius center latitude (WGS84); requires center_lon and radius_miles"
    ),
    center_lon: Optional[float] = Query(
        None, ge=-125.0, le=-113.5, description="Point-radius center longitude (WGS84); requires center_lat and radius_miles"
    ),
    radius_miles: Optional[float] = Query(
        None, gt=0.0, le=MAX_RADIUS_MILES, description="Point-radius search distance in miles (0.1-250)"
    ),
    include_geometry: bool = Query(
        False,
        description="Include simplified EPSG:4326 GeoJSON geometry on each item (default false; caps limit at 50)",
    ),
) -> dict:
    """Return California infrastructure facilities/segments with coordinates, headline throughput, and JSONB properties."""
    bbox_vals = (min_lat, max_lat, min_lon, max_lon)
    if any(v is not None for v in bbox_vals) and not all(v is not None for v in bbox_vals):
        raise ParameterErrorException(
            "All four bounding-box parameters (min_lat, max_lat, min_lon, max_lon) must be provided together."
        )
    if (
        min_lat is not None
        and max_lat is not None
        and min_lon is not None
        and max_lon is not None
        and (min_lat > max_lat or min_lon > max_lon)
    ):
        raise ParameterErrorException(
            "Invalid bounding box: min_lat must be <= max_lat and min_lon must be <= max_lon."
        )

    radius_vals = (center_lat, center_lon, radius_miles)
    if any(v is not None for v in radius_vals) and not all(v is not None for v in radius_vals):
        raise ParameterErrorException(
            "All three point-radius parameters (center_lat, center_lon, radius_miles) must be provided together."
        )

    if include_geometry and pagination["limit"] > MAX_GEOMETRY_PAGE_LIMIT:
        raise ParameterErrorException(
            f"limit cannot exceed {MAX_GEOMETRY_PAGE_LIMIT} when include_geometry=true."
        )

    try:
        return GeospatialService.list_infrastructure(
            session,
            facility_type=facility_type,
            category=category,
            county=county,
            region=region,
            search=search,
            commodity=commodity,
            has_capacity=has_capacity,
            min_lat=min_lat,
            max_lat=max_lat,
            min_lon=min_lon,
            max_lon=max_lon,
            center_lat=center_lat,
            center_lon=center_lon,
            radius_miles=radius_miles,
            include_geometry=include_geometry,
            skip=pagination["skip"],
            limit=pagination["limit"],
        )
    except ValueError as exc:
        raise ParameterErrorException(str(exc)) from exc


@router.get(
    "/infrastructure/proximity",
    response_model=ProximityStatsResponse,
    summary="Compute nearest-neighbor distance statistics between two infrastructure subsets",
)
def get_infrastructure_proximity_stats(
    session: SessionDep,
    origin_facility_type: Optional[str] = Query(
        None, max_length=250, description="Comma-separated origin facility_type filter"
    ),
    origin_category: Optional[str] = Query(
        None, max_length=250, description="Comma-separated origin category filter"
    ),
    origin_search: Optional[str] = Query(
        None, max_length=100, description="Origin name/commodity/sub_type substring filter"
    ),
    origin_commodity: Optional[str] = Query(
        None, max_length=100, description="Origin commodity/feedstock filter (e.g. 'almond')"
    ),
    origin_county: Optional[str] = Query(
        None, max_length=250, description="Comma-separated origin county filter"
    ),
    target_facility_type: Optional[str] = Query(
        None,
        max_length=250,
        description="Comma-separated target facility_type filter (e.g. 'livestock_anaerobic_digester,msw_anaerobic_digester' or 'railway')",
    ),
    target_category: Optional[str] = Query(
        None, max_length=250, description="Comma-separated target category filter"
    ),
    target_search: Optional[str] = Query(
        None, max_length=100, description="Target name/commodity/sub_type substring filter"
    ),
    target_commodity: Optional[str] = Query(
        None, max_length=100, description="Target commodity/feedstock filter"
    ),
    radius_miles: Optional[float] = Query(
        None,
        gt=0.0,
        le=MAX_RADIUS_MILES,
        description="Optional threshold in miles to count how many origins fall within radius_miles of a target",
    ),
    sample_limit: int = Query(
        20,
        ge=0,
        le=MAX_SAMPLE_PAIRS,
        description="Number of closest origin->target pairs to return (0-100)",
    ),
) -> dict:
    """Compute PostGIS KNN nearest-neighbor distance statistics (mean, median, p90, min, max in miles)."""
    has_origin = any(
        v and v.strip()
        for v in (origin_facility_type, origin_category, origin_search, origin_commodity, origin_county)
    )
    has_target = any(
        v and v.strip()
        for v in (target_facility_type, target_category, target_search, target_commodity)
    )
    if not has_origin or not has_target:
        raise ParameterErrorException(
            "Provide at least one origin filter and at least one target filter."
        )

    try:
        return GeospatialService.get_infrastructure_proximity_stats(
            session,
            origin_facility_type=origin_facility_type,
            origin_category=origin_category,
            origin_search=origin_search,
            origin_commodity=origin_commodity,
            origin_county=origin_county,
            target_facility_type=target_facility_type,
            target_category=target_category,
            target_search=target_search,
            target_commodity=target_commodity,
            radius_miles=radius_miles,
            sample_limit=sample_limit,
        )
    except ValueError as exc:
        raise ParameterErrorException(str(exc)) from exc


@router.get(
    "/biomass/within-distance",
    response_model=BiomassWithinDistanceResponse,
    summary="Aggregate LandIQ hex biomass availability within a distance of a point or infrastructure set",
)
def get_biomass_within_distance(
    session: SessionDep,
    resource: str = Query(
        ..., min_length=1, max_length=100, description="Normalized BioCirV resource name (e.g. 'almond shells')"
    ),
    radius_miles: float = Query(
        10.0, gt=0.0, le=MAX_RADIUS_MILES, description="Search radius in miles (0.1-250)"
    ),
    latitude: Optional[float] = Query(None, ge=32.0, le=42.5, description="Anchor point latitude (WGS84)"),
    longitude: Optional[float] = Query(None, ge=-125.0, le=-113.5, description="Anchor point longitude (WGS84)"),
    near_facility_type: Optional[str] = Query(
        None, max_length=250, description="Comma-separated anchor infrastructure facility_type (e.g. 'railway')"
    ),
    near_category: Optional[str] = Query(
        None, max_length=250, description="Comma-separated anchor infrastructure category"
    ),
    near_commodity: Optional[str] = Query(
        None, max_length=100, description="Anchor infrastructure commodity filter"
    ),
    near_search: Optional[str] = Query(
        None, max_length=100, description="Anchor infrastructure name/commodity search"
    ),
    county: Optional[str] = Query(
        None, max_length=250, description="Optional comma-separated county filter on biomass hexes"
    ),
    include_hexes: bool = Query(True, description="Include matching 2 km hex cells in response"),
    include_geometry: bool = Query(
        False, description="Include simplified EPSG:4326 GeoJSON polygon on each hex (caps limit at 50)"
    ),
    limit: int = Query(100, ge=1, le=MAX_PAGE_LIMIT, description="Maximum hex rows to return (1-500)"),
) -> dict:
    """Aggregate LandIQ 2 km hex acreage and dry/collectible/wet biomass tons within `radius_miles`."""
    if (latitude is None) != (longitude is None):
        raise ParameterErrorException(
            "Both latitude and longitude must be provided together."
        )
    if include_geometry and limit > MAX_GEOMETRY_PAGE_LIMIT:
        raise ParameterErrorException(
            f"limit cannot exceed {MAX_GEOMETRY_PAGE_LIMIT} when include_geometry=true."
        )

    try:
        return GeospatialService.get_biomass_within_distance(
            session,
            resource=resource,
            radius_miles=radius_miles,
            latitude=latitude,
            longitude=longitude,
            near_facility_type=near_facility_type,
            near_category=near_category,
            near_commodity=near_commodity,
            near_search=near_search,
            county=county,
            include_hexes=include_hexes,
            include_geometry=include_geometry,
            limit=limit,
        )
    except ValueError as exc:
        raise ParameterErrorException(str(exc)) from exc
