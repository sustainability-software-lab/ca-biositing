"""add biocirv_public infrastructure/landiq views and update mv_parameters moisture description

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-08

This migration performs two `biocirv_public` updates in a single linear revision:
1. Creates two PostGIS-backed materialized views:
   - `biocirv_public.mv_infrastructure` — unified California infrastructure view
     flattening all 18 `public.infrastructure_*` tables (15 point facility tables +
     3 linear network tables) with EPSG:4326 and EPSG:3310 geometries, CA boundary
     filtering/clipping, normalized headline capacity columns, and lossless
     `properties` JSONB.
   - `biocirv_public.mv_landiq_biomass_hex` — 2 km EPSG:3310 PostGIS hexagonal
     spatial rollup of LandIQ crop polygons joined to BioCirV biomass resources,
     residue factors, and county volume estimates.
2. Recreates `biocirv_public.mv_parameters` with the updated moisture description
   (removing the dry-mass basis sentence, folded from PR #617).

Raw SQL snapshots are embedded verbatim so teardown-and-replay migrations remain
immutable across future model changes.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0038"
down_revision: Union[str, Sequence[str], None] = "0037"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DROP_INDEX_STATEMENTS = [
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_res_county",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_centroid_3310",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_geom_3310",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_landiq_hex_key",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_infra_commodity_trgm",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_infra_name_trgm",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_infra_type_cat_county",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_infra_geom_4326",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_infra_geom_3310",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_infra_uid",
]

DROP_VIEW_STATEMENTS = [
    "DROP MATERIALIZED VIEW IF EXISTS biocirv_public.mv_landiq_biomass_hex CASCADE",
    "DROP MATERIALIZED VIEW IF EXISTS biocirv_public.mv_infrastructure CASCADE",
]

DROP_PARAMETERS_INDEX_STATEMENTS = [
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_parameters_analysis_type",
    "DROP INDEX IF EXISTS biocirv_public.idx_mv_biocirv_parameters_key",
]

MV_INFRASTRUCTURE_SQL = """
CREATE MATERIALIZED VIEW biocirv_public.mv_infrastructure AS
SELECT
        ('biodiesel_plant:' || t.biodiesel_plant_id::text)::text AS infrastructure_uid,
        'infrastructure_biodiesel_plants'::text AS source_table,
        t.biodiesel_plant_id::text AS source_id,
        'biodiesel_plant'::text AS facility_type,
        'conversion'::text AS category,
        (NULL)::text AS sub_type,
        (t.company)::text AS name,
        (t.feedstock)::text AS commodity_or_feedstock,
        (t.status)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (COALESCE(a.city, t.city))::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.capacity_mmg_per_y)::numeric AS primary_capacity_value,
        ('mmg_per_y')::text AS primary_capacity_unit,
        ('capacity_mmg_per_y')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('bbi_index', t.bbi_index, 'capacity_mmg_per_y', t.capacity_mmg_per_y, 'feedstock', t.feedstock, 'source', t.source)) AS properties
    FROM public.infrastructure_biodiesel_plants t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('ethanol_biorefinery:' || t.ethanol_biorefinery_id::text)::text AS infrastructure_uid,
        'infrastructure_ethanol_biorefineries'::text AS source_table,
        t.ethanol_biorefinery_id::text AS source_id,
        'ethanol_biorefinery'::text AS facility_type,
        'conversion'::text AS category,
        (t.type)::text AS sub_type,
        (t.name)::text AS name,
        (t.type)::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        a.lat::double precision AS latitude,
        a.lon::double precision AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.capacity_mgy)::numeric AS primary_capacity_value,
        ('mgy')::text AS primary_capacity_unit,
        ('capacity_mgy')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('type', t.type, 'capacity_mgy', t.capacity_mgy, 'production_mgy', t.production_mgy, 'constr_exp', t.constr_exp)) AS properties
    FROM public.infrastructure_ethanol_biorefineries t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND a.lat::double precision IS NOT NULL
      AND a.lon::double precision IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326))
UNION ALL
SELECT
        ('saf_renewable_diesel_plant:' || t.ibcc_index::text)::text AS infrastructure_uid,
        'infrastructure_saf_and_renewable_diesel_plants'::text AS source_table,
        t.ibcc_index::text AS source_id,
        'saf_renewable_diesel_plant'::text AS facility_type,
        'conversion'::text AS category,
        (t.products)::text AS sub_type,
        (t.company)::text AS name,
        (t.feedstock)::text AS commodity_or_feedstock,
        (t.status)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (NULL)::numeric AS primary_capacity_value,
        (NULL)::text AS primary_capacity_unit,
        (NULL)::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('capacity', t.capacity, 'feedstock', t.feedstock, 'products', t.products)) AS properties
    FROM public.infrastructure_saf_and_renewable_diesel_plants t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('livestock_anaerobic_digester:' || t.digester_id::text)::text AS infrastructure_uid,
        'infrastructure_livestock_anaerobic_digesters'::text AS source_table,
        t.digester_id::text AS source_id,
        'livestock_anaerobic_digester'::text AS facility_type,
        'conversion'::text AS category,
        (t.digester_type)::text AS sub_type,
        (t.project_name)::text AS name,
        (COALESCE(t.animal_types, t.animal_type_class))::text AS commodity_or_feedstock,
        (t.profile)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.biogas_generation_estimate)::numeric AS primary_capacity_value,
        ('cu_ft_per_day')::text AS primary_capacity_unit,
        ('biogas_generation_estimate')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('project_type', t.project_type, 'digester_type', t.digester_type, 'year_operational', t.year_operational, 'animal_type_class', t.animal_type_class, 'animal_types', t.animal_types, 'total_pop_feeding_digester', t.total_pop_feeding_digester, 'cattle', t.cattle, 'dairy', t.dairy, 'poultry', t.poultry, 'swine', t.swine, 'codigestion', t.codigestion, 'biogas_generation_estimate', t.biogas_generation_estimate, 'electricity_generated', t.electricity_generated, 'biogas_end_uses', t.biogas_end_uses, 'methane_emission_reductions', t.methane_emission_reductions)) AS properties
    FROM public.infrastructure_livestock_anaerobic_digesters t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('msw_anaerobic_digester:' || t.wte_id::text)::text AS infrastructure_uid,
        'infrastructure_msw_to_energy_anaerobic_digesters'::text AS source_table,
        t.wte_id::text AS source_id,
        'msw_anaerobic_digester'::text AS facility_type,
        'conversion'::text AS category,
        (COALESCE(t.facility_type, t.type))::text AS sub_type,
        (COALESCE(t.notes, 'MSW Anaerobic Digester #' || t.wte_id::text))::text AS name,
        (t.feedstock)::text AS commodity_or_feedstock,
        (t.status)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.dayload_bdt)::numeric AS primary_capacity_value,
        ('bdt_per_day')::text AS primary_capacity_unit,
        ('dayload_bdt')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('equivalent_generation', t.equivalent_generation, 'feedstock', t.feedstock, 'dayload', t.dayload, 'dayload_bdt', t.dayload_bdt, 'facility_type', t.facility_type, 'type', t.type, 'source', t.source, 'notes', t.notes)) AS properties
    FROM public.infrastructure_msw_to_energy_anaerobic_digesters t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('combustion_plant:' || t.combustion_fid::text)::text AS infrastructure_uid,
        'infrastructure_combustion_plants'::text AS source_table,
        t.combustion_fid::text AS source_id,
        'combustion_plant'::text AS facility_type,
        'energy'::text AS category,
        (t.type)::text AS sub_type,
        (t.name)::text AS name,
        (t.fuel)::text AS commodity_or_feedstock,
        (t.status)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.np_mw)::numeric AS primary_capacity_value,
        ('mw')::text AS primary_capacity_unit,
        ('nameplate_mw')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('equivalent_generation', t.equivalent_generation, 'np_mw', t.np_mw, 'cf', t.cf, 'yearload', t.yearload, 'fuel', t.fuel, 'type', t.type, 'notes', t.notes)) AS properties
    FROM public.infrastructure_combustion_plants t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('district_energy_system:' || t.des_fid::text)::text AS infrastructure_uid,
        'infrastructure_district_energy_systems'::text AS source_table,
        t.des_fid::text AS source_id,
        'district_energy_system'::text AS facility_type,
        'energy'::text AS category,
        (COALESCE(t.usetype, t.type))::text AS sub_type,
        (COALESCE(t.name, t.system))::text AS name,
        (t.primary_fuel)::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.chpcg_cap)::numeric AS primary_capacity_value,
        ('mw')::text AS primary_capacity_unit,
        ('chpcg_cap')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('system', t.system, 'primary_fuel', t.primary_fuel, 'secondary_fuel', t.secondary_fuel, 'usetype', t.usetype, 'cap_st', t.cap_st, 'cap_hw', t.cap_hw, 'cap_cw', t.cap_cw, 'chpcg_cap', t.chpcg_cap, 'excess_c', t.excess_c, 'excess_h', t.excess_h, 'type', t.type)) AS properties
    FROM public.infrastructure_district_energy_systems t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('landfill:' || t.project_id::text)::text AS infrastructure_uid,
        'infrastructure_landfills'::text AS source_table,
        t.project_id::text AS source_id,
        'landfill'::text AS facility_type,
        'waste'::text AS category,
        (COALESCE(t.lfg_energy_project_type, t.project_type_category))::text AS sub_type,
        (COALESCE(t.landfill_name, t.project_name))::text AS name,
        ('landfill gas / msw')::text AS commodity_or_feedstock,
        (COALESCE(t.project_status, t.landfill_status))::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (COALESCE(t.rated_mw_capacity, t.actual_mw_generation))::numeric AS primary_capacity_value,
        ('mw')::text AS primary_capacity_unit,
        ('rated_mw_capacity')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('landfill_id', t.landfill_id, 'ghgrp_id', t.ghgrp_id, 'ownership_type', t.ownership_type, 'landfill_owner_orgs', t.landfill_owner_orgs, 'landfill_opened_year', t.landfill_opened_year, 'landfill_closure_year', t.landfill_closure_year, 'landfill_status', t.landfill_status, 'waste_in_place', t.waste_in_place, 'waste_in_place_year', t.waste_in_place_year, 'lfg_system_in_place', t.lfg_system_in_place, 'lfg_collected', t.lfg_collected, 'lfg_flared', t.lfg_flared, 'project_status', t.project_status, 'project_name', t.project_name, 'project_type_category', t.project_type_category, 'lfg_energy_project_type', t.lfg_energy_project_type, 'rng_delivery_method', t.rng_delivery_method, 'actual_mw_generation', t.actual_mw_generation, 'rated_mw_capacity', t.rated_mw_capacity, 'lfg_flow_to_project', t.lfg_flow_to_project, 'direct_emission_reductions', t.direct_emission_reductions, 'avoided_emission_reductions', t.avoided_emission_reductions)) AS properties
    FROM public.infrastructure_landfills t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('wastewater_treatment_plant:' || t.plant_id::text)::text AS infrastructure_uid,
        'infrastructure_wastewater_treatment_plants'::text AS source_table,
        t.plant_id::text AS source_id,
        'wastewater_treatment_plant'::text AS facility_type,
        'waste'::text AS category,
        (COALESCE(t.facility_type, t.type))::text AS sub_type,
        (t.name)::text AS name,
        (COALESCE(t.feedstock, 'wastewater / biosolids'))::text AS commodity_or_feedstock,
        (t.anaerobic_digestion_facility)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (COALESCE(t.flow_average, t.flow_design_adjusted))::numeric AS primary_capacity_value,
        ('mgd')::text AS primary_capacity_unit,
        ('flow_average')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('codigestion', t.codigestion, 'flow_design_adjusted', t.flow_design_adjusted, 'flow_average', t.flow_average, 'biosolids', t.biosolids, 'excess_flow', t.excess_flow, 'biogas_utilized', t.biogas_utilized, 'flaring', t.flaring, 'excess_mass_loading_rate', t.excess_mass_loading_rate, 'excess_mass_loading_rate_wet', t.excess_mass_loading_rate_wet, 'methane_production', t.methane_production, 'energy_content', t.energy_content, 'electric_kw', t.electric_kw, 'thermal_mmbtu_d', t.thermal_mmbtu_d, 'electric_kwh', t.electric_kwh, 'thermal_annual_mmbtu_y', t.thermal_annual_mmbtu_y, 'anaerobic_digestion_facility', t.anaerobic_digestion_facility, 'dayload_bdt', t.dayload_bdt, 'dayload', t.dayload, 'equivalent_generation', t.equivalent_generation, 'feedstock', t.feedstock)) AS properties
    FROM public.infrastructure_wastewater_treatment_plants t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('biosolids_facility:' || t.biosolid_facility_id::text)::text AS infrastructure_uid,
        'infrastructure_biosolids_facilities'::text AS source_table,
        t.biosolid_facility_id::text AS source_id,
        'biosolids_facility'::text AS facility_type,
        'waste'::text AS category,
        (t.plant_type)::text AS sub_type,
        (t.facility)::text AS name,
        ('biosolids')::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.potw_biosolids_generated)::numeric AS primary_capacity_value,
        ('dry_metric_tons_yr')::text AS primary_capacity_unit,
        ('potw_biosolids_generated')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('authority', t.authority, 'plant_type', t.plant_type, 'aqmd', t.aqmd, 'biosolids_number', t.biosolids_number, 'report_submitted_date', t.report_submitted_date, 'adwf', t.adwf, 'potw_biosolids_generated', t.potw_biosolids_generated, 'twtds_biosolids_treated', t.twtds_biosolids_treated, 'class_b_land_app', t.class_b_land_app, 'class_a_compost', t.class_a_compost, 'class_a_heat_dried', t.class_a_heat_dried, 'class_a_other', t.class_a_other, 'adc_or_final_c', t.adc_or_final_c, 'landfill', t.landfill, 'surface_disposal', t.surface_disposal, 'stored', t.stored, 'longterm_treatment', t.longterm_treatment, 'incineration', t.incineration)) AS properties
    FROM public.infrastructure_biosolids_facilities t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('cafo_manure_location:' || t.cafo_manure_id::text)::text AS infrastructure_uid,
        'infrastructure_cafo_manure_locations'::text AS source_table,
        t.cafo_manure_id::text AS source_id,
        'cafo_manure_location'::text AS facility_type,
        'feedstock_source'::text AS category,
        (t.animal_feed_operation_type)::text AS sub_type,
        (COALESCE(t.facility_name, 'CAFO #' || t.cafo_manure_id::text))::text AS name,
        (t.animal)::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.manure_total_solids)::numeric AS primary_capacity_value,
        ('tons_yr')::text AS primary_capacity_unit,
        ('manure_total_solids')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('animal', t.animal, 'animal_feed_operation_type', t.animal_feed_operation_type, 'animal_units', t.animal_units, 'animal_count', t.animal_count, 'manure_total_solids', t.manure_total_solids, 'source', t.source, 'date_accessed', t.date_accessed)) AS properties
    FROM public.infrastructure_cafo_manure_locations t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('food_manufacturer_carb:' || t.processing_facility_id::text)::text AS infrastructure_uid,
        'infrastructure_food_manufacturers_carb'::text AS source_table,
        t.processing_facility_id::text AS source_id,
        'food_manufacturer_carb'::text AS facility_type,
        'processing'::text AS category,
        (t.process_type)::text AS sub_type,
        (t.name)::text AS name,
        (t.primary_ag_product)::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        a.lat::double precision AS latitude,
        a.lon::double precision AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (NULL)::numeric AS primary_capacity_value,
        (NULL)::text AS primary_capacity_unit,
        (NULL)::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('primary_ag_product', t.primary_ag_product, 'process_type', t.process_type, 'byproducts', t.byproducts, 'quantities', t.quantities, 'general_source_info', t.general_source_info, 'air_district', t.air_district, 'carb_facility_id', t.carb_facility_id)) AS properties
    FROM public.infrastructure_food_manufacturers_carb t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND a.lat::double precision IS NOT NULL
      AND a.lon::double precision IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326))
UNION ALL
SELECT
        ('food_manufacturer_epa:' || t.processing_facility_id::text)::text AS infrastructure_uid,
        'infrastructure_food_manufacturers_epa'::text AS source_table,
        t.processing_facility_id::text AS source_id,
        'food_manufacturer_epa'::text AS facility_type,
        'processing'::text AS category,
        (t.naics_code_description)::text AS sub_type,
        (t.name)::text AS name,
        (t.naics_code_description)::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        a.lat::double precision AS latitude,
        a.lon::double precision AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.excess_food_estimate_high_tons_per_year)::numeric AS primary_capacity_value,
        ('tons_yr')::text AS primary_capacity_unit,
        ('excess_food_estimate_high_tons_per_year')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('unique_identifier', t.unique_identifier, 'naics_code', t.naics_code, 'naics_code_description', t.naics_code_description, 'website', t.website, 'excess_food_estimate_low_tons_per_year', t.excess_food_estimate_low_tons_per_year, 'excess_food_estimate_high_tons_per_year', t.excess_food_estimate_high_tons_per_year)) AS properties
    FROM public.infrastructure_food_manufacturers_epa t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND a.lat::double precision IS NOT NULL
      AND a.lon::double precision IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326))
UNION ALL
SELECT
        ('food_processing_facility:' || t.processing_facility_id::text)::text AS infrastructure_uid,
        'infrastructure_food_processing_facilities'::text AS source_table,
        t.processing_facility_id::text AS source_id,
        'food_processing_facility'::text AS facility_type,
        'processing'::text AS category,
        (COALESCE(t.processing_type, t.subtype, t.master_type))::text AS sub_type,
        (t.company)::text AS name,
        (COALESCE(t.processing_type, t.subtype))::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        COALESCE(t.latitude::double precision, a.lat::double precision) AS latitude,
        COALESCE(t.longitude::double precision, a.lon::double precision) AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (NULL)::numeric AS primary_capacity_value,
        (NULL)::text AS primary_capacity_unit,
        (NULL)::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('master_type', t.master_type, 'subtype', t.subtype, 'processing_type', t.processing_type, 'type', t.type)) AS properties
    FROM public.infrastructure_food_processing_facilities t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND COALESCE(t.latitude::double precision, a.lat::double precision) IS NOT NULL
      AND COALESCE(t.longitude::double precision, a.lon::double precision) IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(COALESCE(t.longitude::double precision, a.lon::double precision), COALESCE(t.latitude::double precision, a.lat::double precision)), 4326))
UNION ALL
SELECT
        ('tomato_processor:' || t.processing_facility_id::text)::text AS infrastructure_uid,
        'infrastructure_tomato_processors'::text AS source_table,
        t.processing_facility_id::text AS source_id,
        'tomato_processor'::text AS facility_type,
        'processing'::text AS category,
        ('tomato_processing')::text AS sub_type,
        (t.name)::text AS name,
        ('tomatoes')::text AS commodity_or_feedstock,
        (NULL)::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        (a.city)::text AS city,
        a.lat::double precision AS latitude,
        a.lon::double precision AS longitude,
        'POINT'::text AS geometry_type,
        ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326)::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326), 3310)::geometry(Geometry, 3310) AS geom_3310,
        (t.pomace_metric_tons_yr)::numeric AS primary_capacity_value,
        ('metric_tons_yr')::text AS primary_capacity_unit,
        ('pomace_metric_tons_yr')::text AS primary_capacity_metric,
        jsonb_strip_nulls(jsonb_build_object('processing_capacity_for_tomato_paste_tons_hr', t.processing_capacity_for_tomato_paste_tons_hr, 'processing_capacity_of_peeled_chopped_tons_hr', t.processing_capacity_of_peeled_chopped_tons_hr, 'mold_metric_tons_yr', t.mold_metric_tons_yr, 'green_metric_tons_yr', t.green_metric_tons_yr, 'vines_metric_tons_yr', t.vines_metric_tons_yr, 'pomace_metric_tons_yr', t.pomace_metric_tons_yr, 'pomace_peels_metric_tons_yr', t.pomace_peels_metric_tons_yr, 'pomace_seeds_metric_tons_yr', t.pomace_seeds_metric_tons_yr, 'peels_only_metric_tons_yr', t.peels_only_metric_tons_yr, 'seeds_metric_tons_yr', t.seeds_metric_tons_yr, 'paste_data_source', t.paste_data_source, 'chopped_data_source', t.chopped_data_source, 'reliability_of_chopped_data', t.reliability_of_chopped_data, 'link', t.link)) AS properties
    FROM public.infrastructure_tomato_processors t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND a.lat::double precision IS NOT NULL
      AND a.lon::double precision IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains(ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326), ST_SetSRID(ST_MakePoint(a.lon::double precision, a.lat::double precision), 4326))
UNION ALL
SELECT
        ('railway:' || norm.object_id::text)::text AS infrastructure_uid,
        'infrastructure_railways'::text AS source_table,
        norm.object_id::text AS source_id,
        'railway'::text AS facility_type,
        'transport'::text AS category,
        norm.sub_type,
        norm.name,
        norm.commodity_or_feedstock,
        NULL::text AS status,
        NULL::text AS county_name,
        NULL::text AS region_name,
        NULL::text AS geoid,
        NULL::text AS city,
        ST_Y(ST_Centroid(norm.ca_g4326)) AS latitude,
        ST_X(ST_Centroid(norm.ca_g4326)) AS longitude,
        'MULTILINESTRING'::text AS geometry_type,
        norm.ca_g4326::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(norm.ca_g4326, 3310)::geometry(Geometry, 3310) AS geom_3310,
        norm.capacity::numeric AS primary_capacity_value,
        NULL::text AS primary_capacity_unit,
        CASE WHEN norm.capacity IS NOT NULL THEN 'capacity' ELSE NULL END::text AS primary_capacity_metric,
        norm.properties
    FROM (
        SELECT
            base.*,
            norm.g4326 AS ca_g4326
        FROM (
            SELECT
                t.object_id,
                (t.link_type)::text AS sub_type,
                (t.name)::text AS name,
                ('rail')::text AS commodity_or_feedstock,
                t.capacity,
                jsonb_strip_nulls(jsonb_build_object('state', t.state, 'link_type', t.link_type, 'mode_type', t.mode_type, 'volume', t.volume, 'capacity', t.capacity, 'vcr', t.vcr, 'length', t.length, 'shape_length', t.shape_length)) AS properties,
                (CASE WHEN ST_SRID(t.geom) = 0 THEN ST_SetSRID(t.geom, 4326) WHEN ST_SRID(t.geom) = 4326 THEN t.geom ELSE ST_Transform(t.geom, 4326) END) AS g4326
            FROM public.infrastructure_railways t
            WHERE t.geom IS NOT NULL
              AND NOT ST_IsEmpty(t.geom)
              AND ST_IsValid(t.geom) AND LOWER(TRIM(t.state)) = 'ca'
        ) base
        CROSS JOIN LATERAL (SELECT base.g4326) AS norm(g4326)
        WHERE TRUE
    ) norm
    WHERE norm.ca_g4326 IS NOT NULL
      AND NOT ST_IsEmpty(norm.ca_g4326)
UNION ALL
SELECT
        ('crude_oil_pipeline:' || norm.object_id::text)::text AS infrastructure_uid,
        'infrastructure_crude_oil_pipelines'::text AS source_table,
        norm.object_id::text AS source_id,
        'crude_oil_pipeline'::text AS facility_type,
        'transport'::text AS category,
        norm.sub_type,
        norm.name,
        norm.commodity_or_feedstock,
        NULL::text AS status,
        NULL::text AS county_name,
        NULL::text AS region_name,
        NULL::text AS geoid,
        NULL::text AS city,
        ST_Y(ST_Centroid(norm.ca_g4326)) AS latitude,
        ST_X(ST_Centroid(norm.ca_g4326)) AS longitude,
        'MULTILINESTRING'::text AS geometry_type,
        norm.ca_g4326::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(norm.ca_g4326, 3310)::geometry(Geometry, 3310) AS geom_3310,
        norm.capacity::numeric AS primary_capacity_value,
        NULL::text AS primary_capacity_unit,
        CASE WHEN norm.capacity IS NOT NULL THEN 'capacity' ELSE NULL END::text AS primary_capacity_metric,
        norm.properties
    FROM (
        SELECT
            base.*,
            ST_Multi(ST_CollectionExtract(ST_Intersection(norm.g4326, ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326)), 2)) AS ca_g4326
        FROM (
            SELECT
                t.object_id,
                (t.pipeline_type)::text AS sub_type,
                (COALESCE(t.pipeline_name, t.operator_name))::text AS name,
                (COALESCE(t.commodity, 'crude oil'))::text AS commodity_or_feedstock,
                t.capacity,
                jsonb_strip_nulls(jsonb_build_object('operator_name', t.operator_name, 'pipeline_name', t.pipeline_name, 'pipeline_type', t.pipeline_type, 'commodity', t.commodity, 'volume', t.volume, 'capacity', t.capacity, 'vcr', t.vcr, 'mode_type', t.mode_type, 'length', t.length, 'source', t.source, 'notes', t.notes)) AS properties,
                (CASE WHEN ST_SRID(t.geom) = 0 THEN ST_SetSRID(t.geom, 4326) WHEN ST_SRID(t.geom) = 4326 THEN t.geom ELSE ST_Transform(t.geom, 4326) END) AS g4326
            FROM public.infrastructure_crude_oil_pipelines t
            WHERE t.geom IS NOT NULL
              AND NOT ST_IsEmpty(t.geom)
              AND ST_IsValid(t.geom)
        ) base
        CROSS JOIN LATERAL (SELECT base.g4326) AS norm(g4326)
        WHERE TRUE AND ST_Intersects(norm.g4326, ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326))
    ) norm
    WHERE norm.ca_g4326 IS NOT NULL
      AND NOT ST_IsEmpty(norm.ca_g4326)
UNION ALL
SELECT
        ('petroleum_pipeline:' || norm.object_id::text)::text AS infrastructure_uid,
        'infrastructure_petroleum_pipelines'::text AS source_table,
        norm.object_id::text AS source_id,
        'petroleum_pipeline'::text AS facility_type,
        'transport'::text AS category,
        norm.sub_type,
        norm.name,
        norm.commodity_or_feedstock,
        NULL::text AS status,
        NULL::text AS county_name,
        NULL::text AS region_name,
        NULL::text AS geoid,
        NULL::text AS city,
        ST_Y(ST_Centroid(norm.ca_g4326)) AS latitude,
        ST_X(ST_Centroid(norm.ca_g4326)) AS longitude,
        'MULTILINESTRING'::text AS geometry_type,
        norm.ca_g4326::geometry(Geometry, 4326) AS geom_4326,
        ST_Transform(norm.ca_g4326, 3310)::geometry(Geometry, 3310) AS geom_3310,
        norm.capacity::numeric AS primary_capacity_value,
        NULL::text AS primary_capacity_unit,
        CASE WHEN norm.capacity IS NOT NULL THEN 'capacity' ELSE NULL END::text AS primary_capacity_metric,
        norm.properties
    FROM (
        SELECT
            base.*,
            ST_Multi(ST_CollectionExtract(ST_Intersection(norm.g4326, ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326)), 2)) AS ca_g4326
        FROM (
            SELECT
                t.object_id,
                (t.pipeline_type)::text AS sub_type,
                (COALESCE(t.pipeline_name, t.operator_name))::text AS name,
                (COALESCE(t.commodity, 'petroleum'))::text AS commodity_or_feedstock,
                t.capacity,
                jsonb_strip_nulls(jsonb_build_object('operator_name', t.operator_name, 'pipeline_name', t.pipeline_name, 'pipeline_type', t.pipeline_type, 'commodity', t.commodity, 'volume', t.volume, 'capacity', t.capacity, 'vcr', t.vcr, 'mode_type', t.mode_type, 'length', t.length, 'source', t.source, 'notes', t.notes)) AS properties,
                (CASE WHEN ST_SRID(t.geom) = 0 THEN ST_SetSRID(t.geom, 4326) WHEN ST_SRID(t.geom) = 4326 THEN t.geom ELSE ST_Transform(t.geom, 4326) END) AS g4326
            FROM public.infrastructure_petroleum_pipelines t
            WHERE t.geom IS NOT NULL
              AND NOT ST_IsEmpty(t.geom)
              AND ST_IsValid(t.geom)
        ) base
        CROSS JOIN LATERAL (SELECT base.g4326) AS norm(g4326)
        WHERE TRUE AND ST_Intersects(norm.g4326, ST_SetSRID(ST_GeomFromText('POLYGON((-124.50 42.01, -120.00 42.01, -120.00 39.00, -114.63 35.00, -114.13 34.25, -114.50 33.60, -114.48 33.03, -114.72 32.72, -117.13 32.53, -117.50 32.55, -118.60 33.20, -120.80 34.00, -121.95 36.20, -123.15 37.80, -124.55 40.40, -124.50 42.01))'), 4326))
    ) norm
    WHERE norm.ca_g4326 IS NOT NULL
      AND NOT ST_IsEmpty(norm.ca_g4326)
"""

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

MV_PARAMETERS_SQL = """
CREATE MATERIALIZED VIEW biocirv_public.mv_parameters AS
WITH biocirv_obs_base AS
(SELECT observation.record_id AS record_id, CASE WHEN (lower(observation.record_type) IN ('proximate analysis', 'proximate_record', 'proximate')) THEN 'proximate' WHEN (lower(observation.record_type) IN ('compositional analysis', 'compositional_record', 'compositional')) THEN 'compositional' WHEN (lower(observation.record_type) IN ('icp analysis', 'icp_record', 'icp')) THEN 'icp' ELSE lower(observation.record_type) END AS analysis_type, resource.id AS resource_id, lower(trim(resource.name)) AS resource_name, primary_ag_product.name AS primary_ag_product, coalesce(proximate_record.prepared_sample_id, compositional_record.prepared_sample_id, icp_record.prepared_sample_id) AS prepared_sample_id, prepared_sample.name AS prepared_sample_name, preparation_method.name AS prep_method_name, field_sample.name AS field_sample_name, provider.codename AS provider_codename, CASE WHEN (lower(trim(parameter.name)) IN ('lignin+', 'lignin +')) THEN 'lignin' ELSE parameter.name END AS parameter_name, parameter.description AS parameter_description, observation.value AS value, value_unit.name AS unit_name, coalesce(proximate_record.technical_replicate_no, compositional_record.technical_replicate_no, icp_record.technical_replicate_no) AS technical_replicate_no, method.name AS method_name, coalesce(proximate_record.experiment_id, compositional_record.experiment_id, icp_record.experiment_id) AS experiment_id
FROM observation LEFT OUTER JOIN parameter ON observation.parameter_id = parameter.id LEFT OUTER JOIN unit AS value_unit ON observation.unit_id = value_unit.id LEFT OUTER JOIN proximate_record ON lower(observation.record_id) = lower(proximate_record.record_id) AND lower(observation.record_type) IN ('proximate analysis', 'proximate_record', 'proximate') LEFT OUTER JOIN compositional_record ON lower(observation.record_id) = lower(compositional_record.record_id) AND lower(observation.record_type) IN ('compositional analysis', 'compositional_record', 'compositional') LEFT OUTER JOIN icp_record ON lower(observation.record_id) = lower(icp_record.record_id) AND lower(observation.record_type) IN ('icp analysis', 'icp_record', 'icp') LEFT OUTER JOIN experiment ON experiment.id = coalesce(proximate_record.experiment_id, compositional_record.experiment_id, icp_record.experiment_id) LEFT OUTER JOIN prepared_sample ON prepared_sample.id = coalesce(proximate_record.prepared_sample_id, compositional_record.prepared_sample_id, icp_record.prepared_sample_id) LEFT OUTER JOIN preparation_method ON preparation_method.id = prepared_sample.prep_method_id LEFT OUTER JOIN field_sample ON field_sample.id = prepared_sample.field_sample_id LEFT OUTER JOIN provider ON provider.id = field_sample.provider_id LEFT OUTER JOIN resource ON resource.id = coalesce(proximate_record.resource_id, compositional_record.resource_id, icp_record.resource_id, field_sample.resource_id) LEFT OUTER JOIN primary_ag_product ON primary_ag_product.id = resource.primary_ag_product_id LEFT OUTER JOIN method ON method.id = coalesce(proximate_record.method_id, compositional_record.method_id, icp_record.method_id)
WHERE lower(observation.record_type) IN ('proximate analysis', 'proximate_record', 'proximate', 'compositional analysis', 'compositional_record', 'compositional', 'icp analysis', 'icp_record', 'icp') AND CASE WHEN (lower(observation.record_type) IN ('proximate analysis', 'proximate_record', 'proximate')) THEN 'proximate' WHEN (lower(observation.record_type) IN ('compositional analysis', 'compositional_record', 'compositional')) THEN 'compositional' WHEN (lower(observation.record_type) IN ('icp analysis', 'icp_record', 'icp')) THEN 'icp' ELSE lower(observation.record_type) END IN ('proximate', 'compositional', 'icp') AND coalesce(proximate_record.id, compositional_record.id, icp_record.id) IS NOT NULL AND resource.name IS NOT NULL AND trim(resource.name) != '' AND (lower(trim(resource.name)) NOT IN ('sargassum', '#n/a', 'n/a', '', 'lab media', 'alfalfa', 'almond hulls and shells mix', 'almond shells and hulls mix', 'almond woodchips')) AND (provider.id IS NULL OR (lower(provider.codename) NOT IN ('jaguar'))) AND (experiment.id IS NULL OR (lower(trim(experiment.name)) NOT IN ('icp27kh'))) AND (coalesce(proximate_record.qc_pass, compositional_record.qc_pass, icp_record.qc_pass) NOT IN ('fail')) AND (coalesce(proximate_record.created_at, compositional_record.created_at, icp_record.created_at) IS NULL OR coalesce(proximate_record.created_at, compositional_record.created_at, icp_record.created_at) <= '2026-12-31 23:59:59.999999') AND ((CASE WHEN (lower(observation.record_type) IN ('proximate analysis', 'proximate_record', 'proximate')) THEN 'proximate' WHEN (lower(observation.record_type) IN ('compositional analysis', 'compositional_record', 'compositional')) THEN 'compositional' WHEN (lower(observation.record_type) IN ('icp analysis', 'icp_record', 'icp')) THEN 'icp' ELSE lower(observation.record_type) END NOT IN ('icp', 'icp analysis', 'icp_analysis', 'icp-oes', 'icp-ms')) OR lower(value_unit.name) = 'ppm') AND ((CASE WHEN (lower(observation.record_type) IN ('proximate analysis', 'proximate_record', 'proximate')) THEN 'proximate' WHEN (lower(observation.record_type) IN ('compositional analysis', 'compositional_record', 'compositional')) THEN 'compositional' WHEN (lower(observation.record_type) IN ('icp analysis', 'icp_record', 'icp')) THEN 'icp' ELSE lower(observation.record_type) END NOT IN ('icp', 'icp analysis', 'icp_analysis', 'icp-oes', 'icp-ms')) OR observation.value <= 500000) AND lower(trim(resource.name)) IN ('almond shells', 'almond hulls', 'almond branches', 'grape pomace', 'grape stem', 'walnut shells', 'walnut tree sticks')),
biocirv_rsd_stats AS
(SELECT biocirv_obs_base.resource_id AS resource_id, biocirv_obs_base.prepared_sample_id AS prepared_sample_id, biocirv_obs_base.experiment_id AS experiment_id, biocirv_obs_base.analysis_type AS analysis_type, biocirv_obs_base.parameter_name AS parameter_name, biocirv_obs_base.unit_name AS unit_name, CASE WHEN (count(biocirv_obs_base.value) < 2 OR stddev(biocirv_obs_base.value) IS NULL OR avg(biocirv_obs_base.value) IS NULL OR abs(avg(biocirv_obs_base.value)) <= 1e-12) THEN 0 WHEN (lower(trim(coalesce(biocirv_obs_base.analysis_type, ''))) IN ('icp', 'icp analysis', 'icp_analysis', 'icp-oes', 'icp-ms', 'xrf', 'xrf analysis', 'xrf_analysis') AND lower(trim(coalesce(biocirv_obs_base.unit_name, ''))) IN ('ppm', 'mg/kg', 'ug/g', 'µg/g') AND abs(avg(biocirv_obs_base.value)) < 100.0) THEN 0 WHEN ((CAST(stddev(biocirv_obs_base.value) AS FLOAT) / CAST(nullif(CAST(abs(avg(biocirv_obs_base.value)) AS FLOAT), 0.0) AS FLOAT)) * 100.0 > 20.0) THEN 1 ELSE 0 END AS rsd_fail
FROM biocirv_obs_base GROUP BY biocirv_obs_base.resource_id, biocirv_obs_base.prepared_sample_id, biocirv_obs_base.experiment_id, biocirv_obs_base.analysis_type, biocirv_obs_base.parameter_name, biocirv_obs_base.unit_name),
biocirv_rsd_cascade AS
(SELECT biocirv_rsd_stats.resource_id AS resource_id, biocirv_rsd_stats.prepared_sample_id AS prepared_sample_id, biocirv_rsd_stats.experiment_id AS experiment_id, biocirv_rsd_stats.analysis_type AS analysis_type, max(CASE WHEN (lower(trim(coalesce(biocirv_rsd_stats.analysis_type, ''))) IN ('proximate', 'proximate analysis', 'proximate_analysis', 'proximate_record') AND lower(trim(coalesce(biocirv_rsd_stats.parameter_name, ''))) IN ('moisture', 'total solids')) THEN biocirv_rsd_stats.rsd_fail ELSE 0 END) AS prox_root_fail, max(CASE WHEN (lower(trim(coalesce(biocirv_rsd_stats.analysis_type, ''))) IN ('proximate', 'proximate analysis', 'proximate_analysis', 'proximate_record') AND lower(trim(coalesce(biocirv_rsd_stats.parameter_name, ''))) IN ('ash', 'ash solids', 'volatile solids', 'fixed carbon')) THEN biocirv_rsd_stats.rsd_fail ELSE 0 END) AS prox_furnace_fail, max(CASE WHEN (lower(trim(coalesce(biocirv_rsd_stats.analysis_type, ''))) IN ('compositional', 'compositional analysis', 'compositional_analysis', 'compositional_record') AND lower(trim(coalesce(biocirv_rsd_stats.parameter_name, ''))) IN ('glucan', 'glucose')) THEN biocirv_rsd_stats.rsd_fail ELSE 0 END) AS comp_glucan_fail, max(CASE WHEN (lower(trim(coalesce(biocirv_rsd_stats.analysis_type, ''))) IN ('compositional', 'compositional analysis', 'compositional_analysis', 'compositional_record') AND lower(trim(coalesce(biocirv_rsd_stats.parameter_name, ''))) IN ('xylan', 'xylose')) THEN biocirv_rsd_stats.rsd_fail ELSE 0 END) AS comp_xylan_fail
FROM biocirv_rsd_stats GROUP BY biocirv_rsd_stats.resource_id, biocirv_rsd_stats.prepared_sample_id, biocirv_rsd_stats.experiment_id, biocirv_rsd_stats.analysis_type)
 SELECT obs_for_parameters.analysis_type, CASE WHEN (obs_for_parameters.analysis_type = 'proximate') THEN 'Proximate' WHEN (obs_for_parameters.analysis_type = 'compositional') THEN 'Compositional' WHEN (obs_for_parameters.analysis_type = 'icp') THEN 'ICP-OES' ELSE obs_for_parameters.analysis_type END AS analysis_label, obs_for_parameters.parameter_name, obs_for_parameters.unit_name, CASE WHEN (obs_for_parameters.analysis_type IN ('proximate', 'compositional') AND lower(trim(obs_for_parameters.parameter_name)) = 'moisture') THEN 'The proportion of the sample that is water, determined from the mass lost during oven drying.' WHEN (obs_for_parameters.analysis_type IN ('proximate', 'compositional') AND lower(trim(obs_for_parameters.parameter_name)) = 'total solids') THEN 'The portion of the original sample remaining after moisture is removed by drying, representing the sample''s dry matter. Total solids are the complement of moisture when both are reported as percentages of the original sample.' WHEN (obs_for_parameters.analysis_type IN ('proximate', 'compositional') AND lower(trim(obs_for_parameters.parameter_name)) IN ('ash', 'ash solids')) THEN 'The non-combustible inorganic residue remaining after the sample is heated in a muffle furnace. Ash represents mineral and other inorganic material rather than organic biomass.' WHEN (obs_for_parameters.analysis_type = 'proximate' AND lower(trim(obs_for_parameters.parameter_name)) IN ('volatile solids', 'volatile matter')) THEN 'The fraction of sample mass lost when heated at high temperature (950 °C in an inert or oxygen-limited environment), reflecting organic and inorganic components that volatilize or decompose under heating. Also referred to as volatile matter.' WHEN (obs_for_parameters.analysis_type = 'compositional' AND lower(trim(obs_for_parameters.parameter_name)) = 'glucose') THEN 'The concentration of free glucose monomer measured in the liquid hydrolysate by high-performance liquid chromatography (HPLC) after acid hydrolysis, indicating glucose released from carbohydrate polymers in the biomass.' WHEN (obs_for_parameters.analysis_type = 'compositional' AND lower(trim(obs_for_parameters.parameter_name)) = 'glucan') THEN 'The estimated amount of glucose-containing structural polysaccharide in the original biomass, principally cellulose, calculated from measured glucose after acid hydrolysis with standard conversion and recovery corrections.' WHEN (obs_for_parameters.analysis_type = 'compositional' AND lower(trim(obs_for_parameters.parameter_name)) = 'xylose') THEN 'The concentration of free xylose monomer measured in the liquid hydrolysate by high-performance liquid chromatography (HPLC) after acid hydrolysis, indicating xylose released from hemicellulose-derived carbohydrates.' WHEN (obs_for_parameters.analysis_type = 'compositional' AND lower(trim(obs_for_parameters.parameter_name)) = 'xylan') THEN 'The estimated amount of xylose-containing structural polysaccharide in the original biomass (a major component of hemicellulose), calculated from measured xylose after acid hydrolysis with standard conversion and recovery corrections.' WHEN (obs_for_parameters.analysis_type = 'compositional' AND lower(trim(obs_for_parameters.parameter_name)) = 'lignin') THEN 'The non-carbohydrate, aromatic structural polymer in plant biomass that provides rigidity and resistance to degradation. Reported values represent total lignin, combining acid-insoluble residue retained after acid hydrolysis (corrected for residual ash) and acid-soluble lignin measured in the hydrolysate.' WHEN (obs_for_parameters.analysis_type = 'icp') THEN 'Individual elemental concentrations (such as mineral nutrients and metals) measured by inductively coupled plasma optical emission spectroscopy (ICP-OES) after digesting the sample ash in nitric acid. Together, these values describe the inorganic elemental composition of the biomass.' ELSE max(nullif(trim(obs_for_parameters.parameter_description), '')) END AS parameter_description, count(distinct(obs_for_parameters.resource_name)) AS resource_count, count(*) AS observation_count
FROM (SELECT biocirv_obs_base.record_id AS record_id, biocirv_obs_base.analysis_type AS analysis_type, biocirv_obs_base.resource_name AS resource_name, biocirv_obs_base.primary_ag_product AS primary_ag_product, biocirv_obs_base.prepared_sample_name AS prepared_sample_name, biocirv_obs_base.prep_method_name AS prep_method_name, biocirv_obs_base.field_sample_name AS field_sample_name, biocirv_obs_base.provider_codename AS provider_codename, biocirv_obs_base.parameter_name AS parameter_name, biocirv_obs_base.parameter_description AS parameter_description, biocirv_obs_base.value AS value, biocirv_obs_base.unit_name AS unit_name, biocirv_obs_base.technical_replicate_no AS technical_replicate_no, biocirv_obs_base.method_name AS method_name
FROM biocirv_obs_base LEFT OUTER JOIN (SELECT biocirv_obs_measurements.resource_id AS resource_id, biocirv_obs_measurements.experiment_id AS experiment_id, biocirv_obs_measurements.analysis_type AS analysis_type, coalesce(avg(CASE WHEN (biocirv_obs_measurements.parameter_name = 'moisture') THEN biocirv_obs_measurements.value END), 0) + coalesce(avg(CASE WHEN (biocirv_obs_measurements.parameter_name = 'ash solids') THEN biocirv_obs_measurements.value END), 0) + coalesce(avg(CASE WHEN (biocirv_obs_measurements.parameter_name = 'volatile solids') THEN biocirv_obs_measurements.value END), 100 - coalesce(avg(CASE WHEN (biocirv_obs_measurements.parameter_name = 'fixed carbon') THEN biocirv_obs_measurements.value END), 0)) AS proximate_sum, coalesce(avg(CASE WHEN (biocirv_obs_measurements.parameter_name = 'glucan') THEN biocirv_obs_measurements.value END), 0) + coalesce(avg(CASE WHEN (biocirv_obs_measurements.parameter_name = 'xylan') THEN biocirv_obs_measurements.value END), 0) + coalesce(avg(CASE WHEN (lower(trim(biocirv_obs_measurements.parameter_name)) IN ('lignin', 'lignin+', 'lignin +')) THEN biocirv_obs_measurements.value END), 0) AS compositional_sum
FROM (SELECT biocirv_obs_base.resource_id AS resource_id, biocirv_obs_base.experiment_id AS experiment_id, biocirv_obs_base.analysis_type AS analysis_type, CASE WHEN (lower(biocirv_obs_base.parameter_name) = 'ash') THEN 'ash solids' ELSE lower(biocirv_obs_base.parameter_name) END AS parameter_name, biocirv_obs_base.value AS value
FROM biocirv_obs_base) AS biocirv_obs_measurements GROUP BY biocirv_obs_measurements.resource_id, biocirv_obs_measurements.experiment_id, biocirv_obs_measurements.analysis_type) AS anon_1 ON biocirv_obs_base.resource_id = anon_1.resource_id AND biocirv_obs_base.experiment_id IS NOT DISTINCT FROM anon_1.experiment_id AND biocirv_obs_base.analysis_type = anon_1.analysis_type LEFT OUTER JOIN biocirv_rsd_stats ON biocirv_obs_base.resource_id IS NOT DISTINCT FROM biocirv_rsd_stats.resource_id AND biocirv_obs_base.prepared_sample_id IS NOT DISTINCT FROM biocirv_rsd_stats.prepared_sample_id AND biocirv_obs_base.experiment_id IS NOT DISTINCT FROM biocirv_rsd_stats.experiment_id AND biocirv_obs_base.analysis_type IS NOT DISTINCT FROM biocirv_rsd_stats.analysis_type AND biocirv_obs_base.parameter_name IS NOT DISTINCT FROM biocirv_rsd_stats.parameter_name AND biocirv_obs_base.unit_name IS NOT DISTINCT FROM biocirv_rsd_stats.unit_name LEFT OUTER JOIN biocirv_rsd_cascade ON biocirv_obs_base.resource_id IS NOT DISTINCT FROM biocirv_rsd_cascade.resource_id AND biocirv_obs_base.prepared_sample_id IS NOT DISTINCT FROM biocirv_rsd_cascade.prepared_sample_id AND biocirv_obs_base.experiment_id IS NOT DISTINCT FROM biocirv_rsd_cascade.experiment_id AND biocirv_obs_base.analysis_type IS NOT DISTINCT FROM biocirv_rsd_cascade.analysis_type
WHERE coalesce(biocirv_rsd_stats.rsd_fail, 0) = 0 AND ((lower(trim(coalesce(biocirv_obs_base.analysis_type, ''))) NOT IN ('proximate', 'proximate analysis', 'proximate_analysis', 'proximate_record')) OR coalesce(biocirv_rsd_cascade.prox_root_fail, 0) = 0) AND ((lower(trim(coalesce(biocirv_obs_base.analysis_type, ''))) NOT IN ('proximate', 'proximate analysis', 'proximate_analysis', 'proximate_record')) OR (lower(trim(coalesce(biocirv_obs_base.parameter_name, ''))) NOT IN ('ash', 'ash solids', 'volatile solids', 'fixed carbon')) OR coalesce(biocirv_rsd_cascade.prox_furnace_fail, 0) = 0) AND ((lower(trim(coalesce(biocirv_obs_base.analysis_type, ''))) NOT IN ('compositional', 'compositional analysis', 'compositional_analysis', 'compositional_record')) OR (lower(trim(coalesce(biocirv_obs_base.parameter_name, ''))) NOT IN ('glucan', 'glucose')) OR coalesce(biocirv_rsd_cascade.comp_glucan_fail, 0) = 0) AND ((lower(trim(coalesce(biocirv_obs_base.analysis_type, ''))) NOT IN ('compositional', 'compositional analysis', 'compositional_analysis', 'compositional_record')) OR (lower(trim(coalesce(biocirv_obs_base.parameter_name, ''))) NOT IN ('xylan', 'xylose')) OR coalesce(biocirv_rsd_cascade.comp_xylan_fail, 0) = 0) AND (biocirv_obs_base.analysis_type = 'proximate' AND (anon_1.proximate_sum = 0 OR anon_1.proximate_sum >= 95 AND anon_1.proximate_sum <= 105) OR biocirv_obs_base.analysis_type = 'compositional' AND (anon_1.compositional_sum = 0 OR anon_1.compositional_sum >= 40 AND anon_1.compositional_sum <= 105) OR (biocirv_obs_base.analysis_type NOT IN ('proximate', 'compositional')))) AS obs_for_parameters GROUP BY obs_for_parameters.analysis_type, obs_for_parameters.parameter_name, obs_for_parameters.unit_name
"""

CREATE_INDEX_STATEMENTS = [
    "CREATE UNIQUE INDEX idx_mv_biocirv_infra_uid ON biocirv_public.mv_infrastructure (infrastructure_uid)",
    "CREATE INDEX idx_mv_biocirv_infra_geom_3310 ON biocirv_public.mv_infrastructure USING GIST (geom_3310)",
    "CREATE INDEX idx_mv_biocirv_infra_geom_4326 ON biocirv_public.mv_infrastructure USING GIST (geom_4326)",
    "CREATE INDEX idx_mv_biocirv_infra_type_cat_county ON biocirv_public.mv_infrastructure (facility_type, category, county_name)",
    "CREATE INDEX idx_mv_biocirv_infra_name_trgm ON biocirv_public.mv_infrastructure USING GIN (name gin_trgm_ops)",
    "CREATE INDEX idx_mv_biocirv_infra_commodity_trgm ON biocirv_public.mv_infrastructure USING GIN (commodity_or_feedstock gin_trgm_ops)",
    "CREATE UNIQUE INDEX idx_mv_biocirv_landiq_hex_key ON biocirv_public.mv_landiq_biomass_hex (hex_id, resource_name, county_name)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_geom_3310 ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_geom_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_centroid_3310 ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_centroid_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_res_county ON biocirv_public.mv_landiq_biomass_hex (resource_name, county_name)",
]

CREATE_CORE_INDEX_STATEMENTS = [
    "CREATE UNIQUE INDEX idx_mv_biocirv_infra_uid ON biocirv_public.mv_infrastructure (infrastructure_uid)",
    "CREATE INDEX idx_mv_biocirv_infra_geom_3310 ON biocirv_public.mv_infrastructure USING GIST (geom_3310)",
    "CREATE INDEX idx_mv_biocirv_infra_geom_4326 ON biocirv_public.mv_infrastructure USING GIST (geom_4326)",
    "CREATE INDEX idx_mv_biocirv_infra_type_cat_county ON biocirv_public.mv_infrastructure (facility_type, category, county_name)",
    "CREATE UNIQUE INDEX idx_mv_biocirv_landiq_hex_key ON biocirv_public.mv_landiq_biomass_hex (hex_id, resource_name, county_name)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_geom_3310 ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_geom_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_centroid_3310 ON biocirv_public.mv_landiq_biomass_hex USING GIST (hex_centroid_3310)",
    "CREATE INDEX idx_mv_biocirv_landiq_hex_res_county ON biocirv_public.mv_landiq_biomass_hex (resource_name, county_name)",
]

CREATE_TRGM_INDEX_STATEMENTS = [
    "CREATE INDEX idx_mv_biocirv_infra_name_trgm ON biocirv_public.mv_infrastructure USING GIN (name gin_trgm_ops)",
    "CREATE INDEX idx_mv_biocirv_infra_commodity_trgm ON biocirv_public.mv_infrastructure USING GIN (commodity_or_feedstock gin_trgm_ops)",
]

CREATE_PARAMETERS_INDEX_STATEMENTS = [
    "CREATE UNIQUE INDEX idx_mv_biocirv_parameters_key ON biocirv_public.mv_parameters (analysis_type, parameter_name, unit_name)",
    "CREATE INDEX idx_mv_biocirv_parameters_analysis_type ON biocirv_public.mv_parameters (analysis_type)",
]


def upgrade() -> None:
    """Create geospatial materialized views and update mv_parameters in biocirv_public."""
    op.execute("CREATE SCHEMA IF NOT EXISTS biocirv_public")

    # Ensure pg_trgm is enabled when privileges allow; trigram GIN indexes below
    # are guarded on pg_extension so non-superuser Cloud SQL replays never crash.
    op.execute("""
        DO $$
        BEGIN
            CREATE EXTENSION IF NOT EXISTS pg_trgm;
        EXCEPTION
            WHEN insufficient_privilege THEN
                RAISE NOTICE 'Skipping CREATE EXTENSION pg_trgm due to insufficient privileges';
        END
        $$;
    """)

    for statement in DROP_INDEX_STATEMENTS:
        op.execute(statement)

    for statement in DROP_VIEW_STATEMENTS:
        op.execute(statement)

    for statement in DROP_PARAMETERS_INDEX_STATEMENTS:
        op.execute(statement)
    op.execute("DROP MATERIALIZED VIEW IF EXISTS biocirv_public.mv_parameters CASCADE")

    op.execute(MV_INFRASTRUCTURE_SQL)
    op.execute(MV_LANDIQ_BIOMASS_HEX_SQL)
    op.execute(MV_PARAMETERS_SQL)

    for statement in CREATE_CORE_INDEX_STATEMENTS:
        op.execute(statement)

    for statement in CREATE_PARAMETERS_INDEX_STATEMENTS:
        op.execute(statement)

    for statement in CREATE_TRGM_INDEX_STATEMENTS:
        op.execute(f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') THEN
                    EXECUTE '{statement}';
                ELSE
                    RAISE NOTICE 'Skipping trigram index because pg_trgm extension is not installed';
                END IF;
            END
            $$;
        """)

    op.execute("""
        DO $$
        BEGIN
            GRANT USAGE ON SCHEMA biocirv_public TO biocirv_readonly;
            GRANT SELECT ON biocirv_public.mv_infrastructure TO biocirv_readonly;
            GRANT SELECT ON biocirv_public.mv_landiq_biomass_hex TO biocirv_readonly;
            GRANT SELECT ON biocirv_public.mv_parameters TO biocirv_readonly;
        EXCEPTION
            WHEN undefined_object THEN
                RAISE NOTICE 'Skipping GRANT to biocirv_readonly (role does not exist)';
        END
        $$;
    """)


def downgrade() -> None:
    """Drop geospatial materialized views and their indexes."""
    for statement in DROP_INDEX_STATEMENTS:
        op.execute(statement)

    for statement in DROP_VIEW_STATEMENTS:
        op.execute(statement)
