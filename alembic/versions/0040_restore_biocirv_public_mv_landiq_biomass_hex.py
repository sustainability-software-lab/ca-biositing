"""restore biocirv_public.mv_landiq_biomass_hex after 0039 CASCADE drop

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-09

Migration 0039 ran `DROP MATERIALIZED VIEW IF EXISTS data_portal.mv_biomass_volume_estimate CASCADE`,
which cascaded across schemas and dropped `biocirv_public.mv_landiq_biomass_hex`
(which reads from `data_portal.mv_biomass_volume_estimate`). Because 0039 was scoped
to `--schema data_portal`, it did not recreate `biocirv_public.mv_landiq_biomass_hex`.

This migration restores `biocirv_public.mv_landiq_biomass_hex`, its indexes, and
its `biocirv_readonly` grants. Raw SQL is embedded verbatim so teardown-and-replay
migrations remain immutable across future model changes.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0040"
down_revision: Union[str, Sequence[str], None] = "0039"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DROP_INDEX_STATEMENTS = [
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_res_county",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_centroid_3310",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_geom_3310",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_key",
]

DROP_VIEW_STATEMENTS = [
    "DROP MATERIALIZED VIEW IF EXISTS biocirv_public.mv_landiq_biomass_hex CASCADE",
]

MV_LANDIQ_BIOMASS_HEX_SQL = """
CREATE MATERIALIZED VIEW biocirv_public.mv_landiq_biomass_hex AS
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
        FROM ST_HexagonGrid(2000.0, pp.pt_3310)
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
        ST_SetSRID(ST_Hexagon(2000.0, ph.hex_i, ph.hex_j), 3310)::geometry(Polygon, 3310) AS hex_geom_3310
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
"""

CREATE_INDEX_STATEMENTS = [
    "CREATE UNIQUE INDEX idx_mv_biocirv_landiq_hex_key ON biocirv_public.mv_landiq_biomass_hex (hex_id, resource_name, county_name)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_geom_3310 ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_geom_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_centroid_3310 ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_centroid_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_res_county ON biocirv_public.mv_landiq_biomass_hex (resource_name, county_name)",
]


def upgrade() -> None:
    """Restore biocirv_public.mv_landiq_biomass_hex, its indexes, and readonly grants."""
    op.execute("CREATE SCHEMA IF NOT EXISTS biocirv_public")

    for statement in DROP_INDEX_STATEMENTS:
        op.execute(statement)

    for statement in DROP_VIEW_STATEMENTS:
        op.execute(statement)

    op.execute(MV_LANDIQ_BIOMASS_HEX_SQL)

    for statement in CREATE_INDEX_STATEMENTS:
        op.execute(statement)

    op.execute("""
        DO $$
        BEGIN
            GRANT USAGE ON SCHEMA biocirv_public TO biocirv_readonly;
            GRANT SELECT ON biocirv_public.mv_landiq_biomass_hex TO biocirv_readonly;
        EXCEPTION
            WHEN undefined_object THEN
                RAISE NOTICE 'Skipping GRANT to biocirv_readonly (role does not exist)';
        END
        $$;
    """)


def downgrade() -> None:
    """Drop biocirv_public.mv_landiq_biomass_hex and its indexes."""
    for statement in DROP_INDEX_STATEMENTS:
        op.execute(statement)

    for statement in DROP_VIEW_STATEMENTS:
        op.execute(statement)
