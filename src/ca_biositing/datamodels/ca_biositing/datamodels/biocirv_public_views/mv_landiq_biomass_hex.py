"""mv_landiq_biomass_hex.py

2 km hexagonal spatial rollup of LandIQ crop polygons joined to BioCirV biomass
resources and volume estimates (`biocirv_public.mv_landiq_biomass_hex`).

Grain:
    One row per `(hex_id, resource_name, county_name)` on a deterministic 2 km
    PostGIS `ST_HexagonGrid` in California Albers (`EPSG:3310`, meters; ~10.39 km^2
    per hex).

Methodology:
    1. Unpivot `public.landiq_record` across `main_crop`..`quaternary_crop` using
       LandIQ's native 0–100 percentage scale (`pct1`..`pct4`):
       - Only `main_crop` (`pct1`) defaults to `100.0` when `pct1 IS NULL`.
       - Secondary/tertiary/quaternary slots (`pct2`..`pct4`) are skipped when
         `pct IS NULL` or `pct <= 0`.
       - If a parcel's positive slot percentages sum above 100%, each slot is
         normalized by `GREATEST(parcel_total_pct, 100.0)` so allocated crop
         acres never exceed `landiq_record.acres`.
    2. Normalize `public.polygon.geom` to `EPSG:3310` and assign each parcel's
       `ST_PointOnSurface` to a single deterministic 2 km hex `(i, j)` via
       `ST_HexagonGrid(2000.0, pt) ... ORDER BY i, j LIMIT 1`.
       Note: full parcel acreage is assigned to the parcel's interior point hex
       (not area-clipped across hex boundaries), so `hex_acres` can occasionally
       exceed a single hex's footprint (~2,568 acres) where large parcels straddle
       an edge. Hex polygon geometry is reconstructed once per grouped `(hex_i, hex_j)`
       via `ST_SetSRID(ST_Hexagon(2000.0, hex_i, hex_j), 3310)`.
    3. Map LandIQ crops (`primary_ag_product.id`) to BioCirV biomass resources via
       `SELECT DISTINCT landiq_crop_name, resource_id FROM public.landiq_resource_mapping`
       -> `public.resource` -> `public.residue_factor` (excluding substreams).
    4. Compute spatially disaggregated biomass tonnage with two reconciled paths:
       - `county_volume_disaggregated` (preferred when available): disaggregate
         the latest year's published county-level tonnage from
         `data_portal.mv_biomass_volume_estimate` proportionally by
         `hex_acres / county_total_landiq_acres`, ensuring hex sums reconcile
         exactly to published county totals.
       - `area_yield` (statewide fallback): when a county/resource is not present
         in `mv_biomass_volume_estimate` but `residue_factor.prune_trim_yield` is
         available, compute `hex_acres * prune_trim_yield` scaled by
         `processing_share * collectible_fraction`.
       - `acreage_only`: when neither source is available, exposes `hex_acres`
         and `parcel_count` with `NULL` tonnage.

Dependency warning (IMPORTANT for Alembic migrations):
    This view reads from `data_portal.mv_biomass_volume_estimate`. Any future
    migration that runs `DROP MATERIALIZED VIEW data_portal.mv_biomass_volume_estimate CASCADE`
    WILL also drop `biocirv_public.mv_landiq_biomass_hex` and must recreate it.

Required indexes:
    CREATE UNIQUE INDEX idx_mv_biocirv_landiq_hex_key
        ON biocirv_public.mv_landiq_biomass_hex (hex_id, resource_name, county_name)
    CREATE INDEX idx_mv_biocirv_landiq_hex_geom_3310
        ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_geom_3310)
    CREATE INDEX idx_mv_biocirv_landiq_hex_centroid_3310
        ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_centroid_3310)
    CREATE INDEX idx_mv_biocirv_landiq_hex_res_county
        ON biocirv_public.mv_landiq_biomass_hex (resource_name, county_name)
"""

from __future__ import annotations

from sqlalchemy import text

HEX_EDGE_METERS = 2000.0

MV_LANDIQ_BIOMASS_HEX_SELECT_SQL: str = f"""
WITH raw_crop_slots AS (
    SELECT
        lr.id AS landiq_record_id,
        lr.polygon_id,
        COALESCE(LOWER(TRIM(lr.county)), 'unknown')::text AS county_name,
        lr.acres::double precision AS parcel_acres,
        crop_slot.crop_id,
        crop_slot.pct::double precision AS slot_pct
    FROM public.landiq_record lr
    CROSS JOIN LATERAL (
        VALUES
            (lr.main_crop, COALESCE(lr.pct1, 100.0)),
            (lr.secondary_crop, lr.pct2),
            (lr.tertiary_crop, lr.pct3),
            (lr.quaternary_crop, lr.pct4)
    ) AS crop_slot(crop_id, pct)
    WHERE crop_slot.crop_id IS NOT NULL
      AND COALESCE(lr.acres, 0.0) > 0
      AND crop_slot.pct IS NOT NULL
      AND crop_slot.pct > 0
),
unpivoted_crops AS (
    SELECT
        rcs.landiq_record_id,
        rcs.polygon_id,
        rcs.county_name,
        rcs.crop_id,
        (
            rcs.parcel_acres
            * (
                rcs.slot_pct
                / GREATEST(
                    SUM(rcs.slot_pct) OVER (PARTITION BY rcs.landiq_record_id),
                    100.0
                )
            )
        ) AS crop_acres
    FROM raw_crop_slots rcs
),
parcel_points AS (
    SELECT
        uc.landiq_record_id,
        uc.county_name,
        uc.crop_id,
        uc.crop_acres,
        ST_PointOnSurface(
            CASE
                WHEN ST_SRID(poly.geom) = 0 THEN ST_Transform(ST_SetSRID(poly.geom, 4326), 3310)
                WHEN ST_SRID(poly.geom) = 3310 THEN poly.geom
                ELSE ST_Transform(poly.geom, 3310)
            END
        ) AS pt_3310
    FROM unpivoted_crops uc
    JOIN public.polygon poly ON poly.id = uc.polygon_id
    WHERE poly.geom IS NOT NULL
      AND NOT ST_IsEmpty(poly.geom)
),
parcel_hex AS (
    SELECT
        h.i AS hex_i,
        h.j AS hex_j,
        ('h3310_2km_' || h.i::text || '_' || h.j::text)::text AS hex_id,
        pp.county_name,
        pp.crop_id,
        pp.crop_acres,
        pp.landiq_record_id
    FROM parcel_points pp
    CROSS JOIN LATERAL (
        SELECT i, j
        FROM ST_HexagonGrid({HEX_EDGE_METERS}, pp.pt_3310)
        WHERE ST_Intersects(geom, pp.pt_3310)
        ORDER BY i, j
        LIMIT 1
    ) h
),
distinct_landiq_mapping AS (
    SELECT DISTINCT
        landiq_crop_name,
        resource_id
    FROM public.landiq_resource_mapping
    WHERE landiq_crop_name IS NOT NULL
      AND resource_id IS NOT NULL
),
hex_resource_acres AS (
    SELECT
        ph.hex_i,
        ph.hex_j,
        ph.hex_id,
        LOWER(TRIM(r.name))::text AS resource_name,
        ph.county_name,
        MIN(pap.name)::text AS primary_ag_product,
        MIN(r.id) AS resource_id,
        SUM(ph.crop_acres)::double precision AS hex_acres,
        COUNT(DISTINCT ph.landiq_record_id)::bigint AS parcel_count,
        ST_SetSRID(ST_Hexagon({HEX_EDGE_METERS}, ph.hex_i, ph.hex_j), 3310)::geometry(Polygon, 3310) AS hex_geom_3310
    FROM parcel_hex ph
    JOIN distinct_landiq_mapping lrm ON lrm.landiq_crop_name = ph.crop_id
    JOIN public.resource r ON r.id = lrm.resource_id
    LEFT JOIN public.primary_ag_product pap ON pap.id = ph.crop_id
    WHERE r.name IS NOT NULL AND TRIM(r.name) != ''
    GROUP BY ph.hex_i, ph.hex_j, ph.hex_id, LOWER(TRIM(r.name)), ph.county_name
),
hex_with_county_totals AS (
    SELECT
        hra.*,
        SUM(hra.hex_acres) OVER (
            PARTITION BY hra.resource_name, hra.county_name
        )::double precision AS county_total_landiq_acres
    FROM hex_resource_acres hra
),
canonical_residue_factors AS (
    SELECT DISTINCT ON (LOWER(TRIM(r.name)))
        LOWER(TRIM(r.name))::text AS resource_name,
        rf.factor_type,
        rf.prune_trim_yield::double precision AS prune_trim_yield,
        COALESCE(rf.moisture_content, 0.0)::double precision AS moisture_content,
        COALESCE(rf.processing_share, 1.0)::double precision AS processing_share,
        COALESCE(rf.collectible_fraction, 1.0)::double precision AS collectible_fraction
    FROM public.residue_factor rf
    JOIN public.resource r ON r.id = rf.resource_id
    WHERE COALESCE(rf.is_substream, FALSE) IS FALSE
    ORDER BY LOWER(TRIM(r.name)), (rf.prune_trim_yield IS NULL), rf.id
),
latest_county_volumes AS (
    SELECT DISTINCT ON (LOWER(TRIM(v.resource_name)), LOWER(TRIM(v.county)))
        LOWER(TRIM(v.resource_name))::text AS resource_name,
        LOWER(TRIM(v.county))::text AS county_name,
        v.dataset_year,
        v.estimated_residue_volume_mid::double precision AS county_gross_dry_tons,
        v.estimated_collectible_volume_mid::double precision AS county_collectible_dry_tons,
        v.estimated_wet_volume_mid::double precision AS county_wet_tons
    FROM data_portal.mv_biomass_volume_estimate v
    WHERE v.resource_name IS NOT NULL AND v.county IS NOT NULL
    ORDER BY
        LOWER(TRIM(v.resource_name)),
        LOWER(TRIM(v.county)),
        v.dataset_year DESC NULLS LAST,
        CASE v.volume_source
            WHEN 'production_based' THEN 1
            WHEN 'commodity_direct' THEN 2
            WHEN 'prune_acres' THEN 3
            WHEN 'acreage_based' THEN 4
            ELSE 5
        END,
        v.id
)
SELECT
    h.hex_id,
    h.resource_name,
    h.county_name,
    h.primary_ag_product,
    h.hex_acres,
    h.parcel_count,
    CASE
        WHEN lcv.county_collectible_dry_tons IS NOT NULL THEN 'county_volume_disaggregated'
        WHEN crf.prune_trim_yield IS NOT NULL THEN 'area_yield'
        ELSE 'acreage_only'
    END::text AS biomass_estimation_method,
    lcv.dataset_year AS volume_reference_year,
    CASE
        WHEN lcv.county_gross_dry_tons IS NOT NULL AND h.county_total_landiq_acres > 0 THEN
            lcv.county_gross_dry_tons * (h.hex_acres / h.county_total_landiq_acres)
        WHEN crf.prune_trim_yield IS NOT NULL THEN
            h.hex_acres * crf.prune_trim_yield
        ELSE NULL
    END::double precision AS gross_dry_tons,
    CASE
        WHEN lcv.county_collectible_dry_tons IS NOT NULL AND h.county_total_landiq_acres > 0 THEN
            lcv.county_collectible_dry_tons * (h.hex_acres / h.county_total_landiq_acres)
        WHEN crf.prune_trim_yield IS NOT NULL THEN
            h.hex_acres * crf.prune_trim_yield * crf.processing_share * crf.collectible_fraction
        ELSE NULL
    END::double precision AS collectible_dry_tons,
    CASE
        WHEN lcv.county_wet_tons IS NOT NULL AND h.county_total_landiq_acres > 0 THEN
            lcv.county_wet_tons * (h.hex_acres / h.county_total_landiq_acres)
        WHEN crf.prune_trim_yield IS NOT NULL THEN
            (h.hex_acres * crf.prune_trim_yield) / NULLIF(1.0 - crf.moisture_content, 0.0)
        ELSE NULL
    END::double precision AS wet_tons,
    h.hex_geom_3310,
    ST_Centroid(h.hex_geom_3310)::geometry(Point, 3310) AS hex_centroid_3310,
    ST_Transform(ST_Centroid(h.hex_geom_3310), 4326)::geometry(Point, 4326) AS hex_centroid_4326,
    ST_Y(ST_Transform(ST_Centroid(h.hex_geom_3310), 4326)) AS latitude,
    ST_X(ST_Transform(ST_Centroid(h.hex_geom_3310), 4326)) AS longitude
FROM hex_with_county_totals h
LEFT JOIN canonical_residue_factors crf ON crf.resource_name = h.resource_name
LEFT JOIN latest_county_volumes lcv
  ON lcv.resource_name = h.resource_name
 AND lcv.county_name = h.county_name
""".strip()

MV_LANDIQ_BIOMASS_HEX_CREATE_SQL: str = (
    f"CREATE MATERIALIZED VIEW biocirv_public.mv_landiq_biomass_hex AS\n"
    f"{MV_LANDIQ_BIOMASS_HEX_SELECT_SQL}"
)
MV_LANDIQ_BIOMASS_HEX_INDEXES: tuple[str, ...] = (
    "CREATE UNIQUE INDEX idx_mv_biocirv_landiq_hex_key "
    "ON biocirv_public.mv_landiq_biomass_hex (hex_id, resource_name, county_name)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_geom_3310 "
    "ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_geom_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_centroid_3310 "
    "ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_centroid_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_res_county "
    "ON biocirv_public.mv_landiq_biomass_hex (resource_name, county_name)",
)

mv_landiq_biomass_hex = text(MV_LANDIQ_BIOMASS_HEX_SELECT_SQL)
