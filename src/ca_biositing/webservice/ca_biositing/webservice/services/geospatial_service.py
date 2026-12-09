"""Service layer for BioCirV Geospatial API (`/v1/geospatial`).

All methods are plain synchronous functions taking a SQLAlchemy/SQLModel `Session`
and keyword arguments, returning Pydantic-compatible dicts so they can be called
directly from FastAPI endpoints and wrapped via `anyio.to_thread.run_sync` by
future MCP tools (`webservice/mcp/tools/geospatial.py`).

Queries target the PostGIS-backed materialized views in `biocirv_public`:
- `biocirv_public.mv_infrastructure`
- `biocirv_public.mv_landiq_biomass_hex`

Requires PostgreSQL 11+ with PostGIS 2.2+ for exact GiST KNN `<->` ordering
(and PostGIS 3.1+ for `mv_landiq_biomass_hex` `ST_HexagonGrid`).
"""

from __future__ import annotations

import copy
import json
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from ca_biositing.webservice.exceptions import GeospatialBusyException

METERS_PER_MILE = 1609.344
MAX_PAGE_LIMIT = 500
MAX_GEOMETRY_PAGE_LIMIT = 50
MAX_PAGE_SKIP = 10_000
MAX_SAMPLE_PAIRS = 100
MAX_RADIUS_MILES = 250.0
MAX_PROXIMITY_ORIGINS = 2_000
MAX_CSV_ITEMS = 20
STATEMENT_TIMEOUT_MS = 5_000
LOCK_TIMEOUT_MS = 2_000
IDLE_IN_TX_TIMEOUT_MS = 10_000
MAX_CONCURRENT_GEOSPATIAL_QUERIES = 8
GEOMETRY_SIMPLIFY_TOLERANCE_DEG = 0.0005

_DISCOVERY_CACHE_TTL_SECONDS = 300.0
_discovery_cache_lock = threading.Lock()
_discovery_cache: dict[str, tuple[float, dict[str, Any]]] = {}

_GEOSPATIAL_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_GEOSPATIAL_QUERIES)


def clear_geospatial_discovery_cache() -> None:
    """Clear the in-memory infrastructure discovery cache (used after refresh or in tests)."""
    with _discovery_cache_lock:
        _discovery_cache.clear()


@contextmanager
def _geospatial_slot() -> Iterator[None]:
    """Limit concurrent geospatial DB work; fail fast with 503 when saturated."""
    acquired = _GEOSPATIAL_SEMAPHORE.acquire(blocking=False)
    if not acquired:
        raise GeospatialBusyException()
    try:
        yield
    finally:
        _GEOSPATIAL_SEMAPHORE.release()


def _apply_statement_timeout(session: Session, timeout_ms: int = STATEMENT_TIMEOUT_MS) -> None:
    """Bound anonymous geospatial queries to `timeout_ms` on PostgreSQL."""
    bind = session.get_bind()
    if bind is not None and getattr(bind.dialect, "name", None) == "postgresql":
        session.execute(text(f"SET LOCAL statement_timeout = '{int(timeout_ms)}'"))
        session.execute(text(f"SET LOCAL lock_timeout = '{int(LOCK_TIMEOUT_MS)}'"))
        session.execute(
            text(f"SET LOCAL idle_in_transaction_session_timeout = '{int(IDLE_IN_TX_TIMEOUT_MS)}'")
        )


def _escape_like(value: str) -> str:
    """Escape SQL LIKE/ILIKE metacharacters (`\\`, `%`, `_`) using `\\` as escape char."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _split_csv(value: Optional[str]) -> list[str]:
    if not value:
        return []
    items = [part.strip().lower() for part in value.split(",") if part.strip()]
    if len(items) > MAX_CSV_ITEMS:
        raise ValueError(
            f"Too many comma-separated filter values ({len(items)}); maximum is {MAX_CSV_ITEMS}."
        )
    return items


def _clamp_pagination(skip: int, limit: int, *, include_geometry: bool = False) -> tuple[int, int]:
    max_lim = MAX_GEOMETRY_PAGE_LIMIT if include_geometry else MAX_PAGE_LIMIT
    return (
        min(max(0, int(skip)), MAX_PAGE_SKIP),
        max(1, min(int(limit), max_lim)),
    )


def _to_float(val: Any) -> Optional[float]:
    return None if val is None else float(val)


def _cache_key_for_session(session: Session) -> str:
    bind = session.get_bind()
    url = getattr(bind, "url", None)
    if url is not None and hasattr(url, "render_as_string"):
        return url.render_as_string(hide_password=True)
    return "default"


def _build_infra_where(
    *,
    alias: str,
    prefix: str,
    facility_type: Optional[str] = None,
    category: Optional[str] = None,
    county: Optional[str] = None,
    region: Optional[str] = None,
    search: Optional[str] = None,
    commodity: Optional[str] = None,
    has_capacity: Optional[bool] = None,
    min_lat: Optional[float] = None,
    max_lat: Optional[float] = None,
    min_lon: Optional[float] = None,
    max_lon: Optional[float] = None,
    center_lat: Optional[float] = None,
    center_lon: Optional[float] = None,
    radius_miles: Optional[float] = None,
) -> tuple[str, dict[str, Any]]:
    clauses: list[str] = []
    params: dict[str, Any] = {}

    ftypes = _split_csv(facility_type)
    if ftypes:
        # `facility_type` is lowercase in mv_infrastructure; direct equality uses B-tree index.
        clauses.append(f"{alias}.facility_type = ANY(:{prefix}ftypes)")
        params[f"{prefix}ftypes"] = ftypes

    cats = _split_csv(category)
    if cats:
        clauses.append(f"{alias}.category = ANY(:{prefix}cats)")
        params[f"{prefix}cats"] = cats

    counties = _split_csv(county)
    if counties:
        clauses.append(f"LOWER({alias}.county_name) = ANY(:{prefix}counties)")
        params[f"{prefix}counties"] = counties

    regions = _split_csv(region)
    if regions:
        clauses.append(f"LOWER({alias}.region_name) = ANY(:{prefix}regions)")
        params[f"{prefix}regions"] = regions

    if search and search.strip():
        # Avoid COALESCE wrappers so pg_trgm GIN indexes on name and commodity_or_feedstock apply.
        clauses.append(
            f"({alias}.name ILIKE :{prefix}search ESCAPE '\\' "
            f"OR {alias}.commodity_or_feedstock ILIKE :{prefix}search ESCAPE '\\' "
            f"OR {alias}.sub_type ILIKE :{prefix}search ESCAPE '\\')"
        )
        params[f"{prefix}search"] = f"%{_escape_like(search.strip())}%"

    if commodity and commodity.strip():
        clauses.append(
            f"({alias}.commodity_or_feedstock ILIKE :{prefix}commodity ESCAPE '\\' "
            f"OR {alias}.name ILIKE :{prefix}commodity ESCAPE '\\')"
        )
        params[f"{prefix}commodity"] = f"%{_escape_like(commodity.strip())}%"

    if has_capacity is True:
        clauses.append(f"{alias}.primary_capacity_value IS NOT NULL")
    elif has_capacity is False:
        clauses.append(f"{alias}.primary_capacity_value IS NULL")

    if (
        min_lat is not None
        and max_lat is not None
        and min_lon is not None
        and max_lon is not None
    ):
        clauses.append(
            f"ST_Intersects({alias}.geom_4326, "
            f"ST_MakeEnvelope(:{prefix}min_lon, :{prefix}min_lat, :{prefix}max_lon, :{prefix}max_lat, 4326))"
        )
        params[f"{prefix}min_lon"] = float(min_lon)
        params[f"{prefix}min_lat"] = float(min_lat)
        params[f"{prefix}max_lon"] = float(max_lon)
        params[f"{prefix}max_lat"] = float(max_lat)

    if center_lat is not None and center_lon is not None and radius_miles is not None:
        clamped_r = max(0.1, min(float(radius_miles), MAX_RADIUS_MILES))
        clauses.append(
            f"ST_DWithin({alias}.geom_3310, "
            f"ST_Transform(ST_SetSRID(ST_MakePoint(:{prefix}center_lon, :{prefix}center_lat), 4326), 3310), "
            f":{prefix}radius_meters)"
        )
        params[f"{prefix}center_lon"] = float(center_lon)
        params[f"{prefix}center_lat"] = float(center_lat)
        params[f"{prefix}radius_meters"] = clamped_r * METERS_PER_MILE

    where_sql = " AND ".join(clauses) if clauses else "TRUE"
    return where_sql, params


class GeospatialService:
    """Read-only PostGIS geospatial queries over `biocirv_public` materialized views."""

    @staticmethod
    def discover_infrastructure(session: Session) -> dict[str, Any]:
        """Return available facility types, categories, and coverage counts (5-min TTL cache)."""
        cache_key = _cache_key_for_session(session)
        now = time.monotonic()
        with _discovery_cache_lock:
            cached = _discovery_cache.get(cache_key)
            if cached is not None and (now - cached[0]) < _DISCOVERY_CACHE_TTL_SECONDS:
                return copy.deepcopy(cached[1])

            with _geospatial_slot():
                _apply_statement_timeout(session)
                rows = session.execute(
                    text(
                        """
                        SELECT
                            facility_type,
                            category,
                            geometry_type,
                            COUNT(*)::int AS record_count,
                            COUNT(primary_capacity_value)::int AS with_capacity_count,
                            COUNT(DISTINCT county_name)::int AS counties_covered
                        FROM biocirv_public.mv_infrastructure
                        GROUP BY facility_type, category, geometry_type
                        ORDER BY category, record_count DESC, facility_type
                        """
                    )
                ).all()

            facility_types = [dict(r._mapping) for r in rows]
            total_records = sum(item["record_count"] for item in facility_types)
            categories = sorted(
                {item["category"] for item in facility_types if item.get("category") is not None}
            )
            result = {
                "total_records": total_records,
                "categories": categories,
                "facility_types": facility_types,
            }
            _discovery_cache[cache_key] = (time.monotonic(), result)
            return copy.deepcopy(result)

    @staticmethod
    def list_infrastructure(
        session: Session,
        *,
        facility_type: Optional[str] = None,
        category: Optional[str] = None,
        county: Optional[str] = None,
        region: Optional[str] = None,
        search: Optional[str] = None,
        commodity: Optional[str] = None,
        has_capacity: Optional[bool] = None,
        min_lat: Optional[float] = None,
        max_lat: Optional[float] = None,
        min_lon: Optional[float] = None,
        max_lon: Optional[float] = None,
        center_lat: Optional[float] = None,
        center_lon: Optional[float] = None,
        radius_miles: Optional[float] = None,
        include_geometry: bool = False,
        skip: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        """List California infrastructure facilities/segments with optional GeoJSON and point-radius distance."""
        clamped_skip, clamped_limit = _clamp_pagination(
            skip, limit, include_geometry=include_geometry
        )
        has_radius = (
            center_lat is not None and center_lon is not None and radius_miles is not None
        )
        where_sql, params = _build_infra_where(
            alias="i",
            prefix="f_",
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
        )

        geom_select = (
            f"ST_AsGeoJSON(ST_SimplifyPreserveTopology(i.geom_4326, {GEOMETRY_SIMPLIFY_TOLERANCE_DEG}), 5) "
            "AS geometry_geojson_str"
            if include_geometry
            else "NULL::text AS geometry_geojson_str"
        )
        if has_radius:
            dist_select = (
                "ROUND((ST_Distance(i.geom_3310, "
                "ST_Transform(ST_SetSRID(ST_MakePoint(:f_center_lon, :f_center_lat), 4326), 3310)) "
                f"/ {METERS_PER_MILE})::numeric, 3)::double precision AS distance_miles"
            )
            order_sql = "distance_miles ASC, i.infrastructure_uid"
        else:
            dist_select = "NULL::double precision AS distance_miles"
            order_sql = "i.primary_capacity_value DESC NULLS LAST, i.infrastructure_uid"

        with _geospatial_slot():
            _apply_statement_timeout(session)
            total = (
                session.execute(
                    text(
                        f"SELECT COUNT(*)::int FROM biocirv_public.mv_infrastructure i WHERE {where_sql}"
                    ),
                    params,
                ).scalar()
                or 0
            )
            rows = session.execute(
                text(
                    f"""
                    SELECT
                        i.infrastructure_uid,
                        i.source_table,
                        i.source_id,
                        i.facility_type,
                        i.category,
                        i.sub_type,
                        i.name,
                        i.commodity_or_feedstock,
                        i.status,
                        i.county_name,
                        i.region_name,
                        i.geoid,
                        i.city,
                        i.latitude,
                        i.longitude,
                        i.geometry_type,
                        i.primary_capacity_value,
                        i.primary_capacity_unit,
                        i.primary_capacity_metric,
                        {dist_select},
                        i.properties,
                        {geom_select}
                    FROM biocirv_public.mv_infrastructure i
                    WHERE {where_sql}
                    ORDER BY {order_sql}
                    OFFSET :skip LIMIT :limit
                    """
                ),
                {**params, "skip": clamped_skip, "limit": clamped_limit},
            ).all()

        items: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r._mapping)
            geom_str = d.pop("geometry_geojson_str", None)
            d["latitude"] = _to_float(d.get("latitude"))
            d["longitude"] = _to_float(d.get("longitude"))
            d["primary_capacity_value"] = _to_float(d.get("primary_capacity_value"))
            d["distance_miles"] = _to_float(d.get("distance_miles"))
            d["properties"] = d.get("properties") or {}
            d["geometry_geojson"] = json.loads(geom_str) if geom_str else None
            items.append(d)

        return {
            "total": int(total),
            "skip": clamped_skip,
            "limit": clamped_limit,
            "truncated": (clamped_skip + len(items)) < int(total),
            "data": items,
        }

    @staticmethod
    def get_infrastructure_proximity_stats(
        session: Session,
        *,
        origin_facility_type: Optional[str] = None,
        origin_category: Optional[str] = None,
        origin_search: Optional[str] = None,
        origin_commodity: Optional[str] = None,
        origin_county: Optional[str] = None,
        target_facility_type: Optional[str] = None,
        target_category: Optional[str] = None,
        target_search: Optional[str] = None,
        target_commodity: Optional[str] = None,
        radius_miles: Optional[float] = None,
        sample_limit: int = 20,
    ) -> dict[str, Any]:
        """Compute nearest-neighbor distance stats (miles) from origin to target infrastructure."""
        clamped_sample = max(0, min(int(sample_limit), MAX_SAMPLE_PAIRS))
        if radius_miles is not None:
            radius_miles = max(0.0, min(float(radius_miles), MAX_RADIUS_MILES))

        orig_where, orig_params = _build_infra_where(
            alias="o",
            prefix="o_",
            facility_type=origin_facility_type,
            category=origin_category,
            county=origin_county,
            search=origin_search,
            commodity=origin_commodity,
        )
        targ_where, targ_params = _build_infra_where(
            alias="t",
            prefix="t_",
            facility_type=target_facility_type,
            category=target_category,
            search=target_search,
            commodity=target_commodity,
        )

        with _geospatial_slot():
            _apply_statement_timeout(session)

            # Fast pre-checks: bound origin fan-out and short-circuit on 0 targets
            # (prevents O(origins * targets) full-index KNN scans on empty target filters).
            origin_count_check = (
                session.execute(
                    text(
                        f"SELECT COUNT(*)::int FROM biocirv_public.mv_infrastructure o WHERE {orig_where}"
                    ),
                    orig_params,
                ).scalar()
                or 0
            )
            if origin_count_check > MAX_PROXIMITY_ORIGINS:
                raise ValueError(
                    f"Origin filter matched {origin_count_check:,} records, exceeding the maximum of "
                    f"{MAX_PROXIMITY_ORIGINS:,} for proximity queries. Please narrow your origin filter "
                    f"by facility_type, county, commodity, or search."
                )

            has_target = (
                session.execute(
                    text(
                        f"SELECT 1 FROM biocirv_public.mv_infrastructure t WHERE {targ_where} LIMIT 1"
                    ),
                    targ_params,
                ).scalar()
                is not None
            )
            if origin_count_check == 0 or not has_target:
                return {
                    "origin_count": int(origin_count_check),
                    "matched_count": 0,
                    "mean_distance_miles": None,
                    "median_distance_miles": None,
                    "p90_distance_miles": None,
                    "min_distance_miles": None,
                    "max_distance_miles": None,
                    "radius_miles": radius_miles,
                    "within_radius_count": 0 if radius_miles is not None else None,
                    "sample_pairs": [],
                    "truncated": False,
                }

            params: dict[str, Any] = {
                **orig_params,
                **targ_params,
                "meters_per_mile": METERS_PER_MILE,
                "radius_miles": radius_miles,
                "sample_limit": clamped_sample,
            }

            row = session.execute(
                text(
                    f"""
                    WITH origins AS (
                        SELECT
                            o.infrastructure_uid,
                            o.name,
                            o.facility_type,
                            o.county_name,
                            o.geom_3310
                        FROM biocirv_public.mv_infrastructure o
                        WHERE {orig_where}
                    ),
                    nearest AS MATERIALIZED (
                        SELECT
                            o.infrastructure_uid AS origin_uid,
                            o.name AS origin_name,
                            o.facility_type AS origin_facility_type,
                            o.county_name AS origin_county,
                            t.infrastructure_uid AS target_uid,
                            t.name AS target_name,
                            t.facility_type AS target_facility_type,
                            t.county_name AS target_county,
                            (ST_Distance(o.geom_3310, t.geom_3310) / :meters_per_mile)::double precision AS distance_miles
                        FROM origins o
                        CROSS JOIN LATERAL (
                            SELECT
                                t.infrastructure_uid,
                                t.name,
                                t.facility_type,
                                t.county_name,
                                t.geom_3310
                            FROM biocirv_public.mv_infrastructure t
                            WHERE {targ_where}
                              AND t.infrastructure_uid != o.infrastructure_uid
                            ORDER BY t.geom_3310 <-> o.geom_3310
                            LIMIT 1
                        ) t
                    )
                    SELECT
                        (SELECT COUNT(*)::int FROM origins) AS origin_count,
                        COUNT(*)::int AS matched_count,
                        ROUND(AVG(distance_miles)::numeric, 3)::double precision AS mean_distance_miles,
                        ROUND(
                            (PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY distance_miles))::numeric, 3
                        )::double precision AS median_distance_miles,
                        ROUND(
                            (PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY distance_miles))::numeric, 3
                        )::double precision AS p90_distance_miles,
                        ROUND(MIN(distance_miles)::numeric, 3)::double precision AS min_distance_miles,
                        ROUND(MAX(distance_miles)::numeric, 3)::double precision AS max_distance_miles,
                        CASE
                            WHEN CAST(:radius_miles AS double precision) IS NULL THEN NULL
                            ELSE COUNT(*) FILTER (
                                WHERE distance_miles <= CAST(:radius_miles AS double precision)
                            )::int
                        END AS within_radius_count,
                        (
                            SELECT COALESCE(jsonb_agg(row_to_json(s)), '[]'::jsonb)
                            FROM (
                                SELECT
                                    origin_uid,
                                    origin_name,
                                    origin_facility_type,
                                    origin_county,
                                    target_uid,
                                    target_name,
                                    target_facility_type,
                                    target_county,
                                    ROUND(distance_miles::numeric, 3)::double precision AS distance_miles
                                FROM nearest
                                ORDER BY distance_miles ASC, origin_uid ASC
                                LIMIT :sample_limit
                            ) s
                        ) AS sample_pairs
                    FROM nearest
                    """
                ),
                params,
            ).first()

        matched_count = int(row.matched_count) if row else 0
        sample_pairs = list(row.sample_pairs) if row and row.sample_pairs else []
        return {
            "origin_count": int(row.origin_count) if row else 0,
            "matched_count": matched_count,
            "mean_distance_miles": _to_float(row.mean_distance_miles) if row else None,
            "median_distance_miles": _to_float(row.median_distance_miles) if row else None,
            "p90_distance_miles": _to_float(row.p90_distance_miles) if row else None,
            "min_distance_miles": _to_float(row.min_distance_miles) if row else None,
            "max_distance_miles": _to_float(row.max_distance_miles) if row else None,
            "radius_miles": radius_miles,
            "within_radius_count": (
                int(row.within_radius_count)
                if row and row.within_radius_count is not None
                else None
            ),
            "sample_pairs": sample_pairs,
            "truncated": len(sample_pairs) < matched_count,
        }

    @staticmethod
    def get_biomass_within_distance(
        session: Session,
        *,
        resource: str,
        radius_miles: float = 10.0,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        near_facility_type: Optional[str] = None,
        near_category: Optional[str] = None,
        near_commodity: Optional[str] = None,
        near_search: Optional[str] = None,
        county: Optional[str] = None,
        include_hexes: bool = True,
        include_geometry: bool = False,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Aggregate LandIQ hex biomass within `radius_miles` of a point or infrastructure subset."""
        clamped_radius = max(0.1, min(float(radius_miles), MAX_RADIUS_MILES))
        radius_meters = clamped_radius * METERS_PER_MILE
        _, clamped_limit = _clamp_pagination(0, limit, include_geometry=include_geometry)
        norm_resource = resource.strip().lower()

        has_point = latitude is not None and longitude is not None
        has_infra_anchor = any(
            v is not None and str(v).strip() != ""
            for v in (near_facility_type, near_category, near_commodity, near_search)
        )
        if has_point and has_infra_anchor:
            raise ValueError(
                "Provide either (latitude, longitude) or an infrastructure filter, not both."
            )
        if not has_point and not has_infra_anchor:
            raise ValueError(
                "Provide either (latitude, longitude) or an infrastructure filter "
                "(near_facility_type, near_category, near_commodity, or near_search)."
            )

        params: dict[str, Any] = {
            "resource_name": norm_resource,
            "radius_meters": radius_meters,
            "limit": clamped_limit,
        }
        hex_extra_clauses = ["h.resource_name = :resource_name"]
        counties = _split_csv(county)
        if counties:
            hex_extra_clauses.append("LOWER(h.county_name) = ANY(:counties)")
            params["counties"] = counties

        if has_point:
            params["anchor_lat"] = float(latitude)
            params["anchor_lon"] = float(longitude)
            anchor_description = f"point ({latitude:.4f}, {longitude:.4f})"
            spatial_join_sql = """
                WHERE {hex_where}
                  AND ST_DWithin(
                      h.hex_centroid_3310,
                      ST_Transform(ST_SetSRID(ST_MakePoint(:anchor_lon, :anchor_lat), 4326), 3310),
                      :radius_meters
                  )
            """.format(hex_where=" AND ".join(hex_extra_clauses))
        else:
            infra_where, infra_params = _build_infra_where(
                alias="i",
                prefix="a_",
                facility_type=near_facility_type,
                category=near_category,
                commodity=near_commodity,
                search=near_search,
            )
            params.update(infra_params)
            desc_parts = [
                f"{k}={v}"
                for k, v in (
                    ("facility_type", near_facility_type),
                    ("category", near_category),
                    ("commodity", near_commodity),
                    ("search", near_search),
                )
                if v
            ]
            anchor_description = "infrastructure(" + ", ".join(desc_parts) + ")"
            spatial_join_sql = f"""
                WHERE {" AND ".join(hex_extra_clauses)}
                  AND EXISTS (
                      SELECT 1
                      FROM biocirv_public.mv_infrastructure i
                      WHERE {infra_where}
                        AND ST_DWithin(h.hex_centroid_3310, i.geom_3310, :radius_meters)
                  )
            """

        with _geospatial_slot():
            _apply_statement_timeout(session)
            agg_row = session.execute(
                text(
                    f"""
                    SELECT
                        COUNT(*)::int AS matching_hex_count,
                        COALESCE(SUM(h.hex_acres), 0.0)::double precision AS total_acres,
                        SUM(h.gross_dry_tons)::double precision AS total_gross_dry_tons,
                        SUM(h.collectible_dry_tons)::double precision AS total_collectible_dry_tons,
                        SUM(h.wet_tons)::double precision AS total_wet_tons,
                        ARRAY_REMOVE(ARRAY_AGG(DISTINCT h.county_name ORDER BY h.county_name), NULL) AS counties
                    FROM biocirv_public.mv_landiq_biomass_hex h
                    {spatial_join_sql}
                    """
                ),
                params,
            ).first()

            matching_hex_count = int(agg_row.matching_hex_count) if agg_row else 0
            hexes: list[dict[str, Any]] = []
            if include_hexes and matching_hex_count > 0:
                geom_select = (
                    f"ST_AsGeoJSON(ST_SimplifyPreserveTopology(ST_Transform(h.hex_geom_3310, 4326), "
                    f"{GEOMETRY_SIMPLIFY_TOLERANCE_DEG}), 5) AS geometry_geojson_str"
                    if include_geometry
                    else "NULL::text AS geometry_geojson_str"
                )
                hex_rows = session.execute(
                    text(
                        f"""
                        SELECT
                            h.hex_id,
                            h.resource_name,
                            h.county_name,
                            h.primary_ag_product,
                            h.hex_acres,
                            h.parcel_count,
                            h.biomass_estimation_method,
                            h.volume_reference_year,
                            h.gross_dry_tons,
                            h.collectible_dry_tons,
                            h.wet_tons,
                            h.latitude,
                            h.longitude,
                            {geom_select}
                        FROM biocirv_public.mv_landiq_biomass_hex h
                        {spatial_join_sql}
                        ORDER BY h.collectible_dry_tons DESC NULLS LAST, h.hex_acres DESC, h.hex_id
                        LIMIT :limit
                        """
                    ),
                    params,
                ).all()
                for r in hex_rows:
                    d = dict(r._mapping)
                    geom_str = d.pop("geometry_geojson_str", None)
                    d["geometry_geojson"] = json.loads(geom_str) if geom_str else None
                    hexes.append(d)

        return {
            "resource_name": norm_resource,
            "radius_miles": clamped_radius,
            "anchor_description": anchor_description,
            "matching_hex_count": matching_hex_count,
            "total_acres": _to_float(agg_row.total_acres) if agg_row else 0.0,
            "total_gross_dry_tons": _to_float(agg_row.total_gross_dry_tons) if agg_row else None,
            "total_collectible_dry_tons": (
                _to_float(agg_row.total_collectible_dry_tons) if agg_row else None
            ),
            "total_wet_tons": _to_float(agg_row.total_wet_tons) if agg_row else None,
            "counties": list(agg_row.counties) if agg_row and agg_row.counties else [],
            "hexes": hexes,
            "truncated": include_hexes and len(hexes) < matching_hex_count,
        }
