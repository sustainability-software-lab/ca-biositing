"""mv_infrastructure.py

Unified California infrastructure materialized view (`biocirv_public.mv_infrastructure`).

Flattens all 18 `public.infrastructure_*` tables (15 point facility tables + 3 linear
transport network tables) into a single PostGIS-indexed view scoped to California,
preserving source provenance and dataset-specific throughput/capacity attributes in
`properties` (`JSONB`).

Design notes:
- All four food manufacturing/processing datasets (`food_manufacturers_carb`,
  `food_manufacturers_epa`, `food_processing_facilities`, `tomato_processors`) are
  retained as distinct `facility_type` / `source_table` values for transparent
  provenance.
- Point tables resolve coordinates via `COALESCE(src.lat/lon, location_address.lat/lon)`
  and join `place` via `location_address.geography_id = place.geoid` to populate
  `county_name`, `region_name`, and `geoid`.
- California scoping checks `ST_Contains(CA_BOUNDARY_4326, pt)` (an explicit
  California border polygon that excludes western Nevada / Carson City / Reno and
  Arizona / Oregon) in addition to `(p.state_fips = '06' OR p.state_fips IS NULL)`.
- Linear network tables (`railways`, `crude_oil_pipelines`, `petroleum_pipelines`)
  normalize SRID defensively (`ST_SetSRID(..., 4326)` only when `ST_SRID = 0`,
  otherwise `ST_Transform(..., 4326)`), skip empty/invalid geometries, and clip
  interstate pipelines to California via `ST_Intersection(..., CA_BOUNDARY_4326)`
  before projecting to California Albers (`EPSG:3310`, meters).
- Privacy: rows with `location_address.is_anonymous IS TRUE` are excluded, and
  personal contact fields (`biosolids_contact*`, `phone`, `owner_name`) are omitted
  from `properties`.

Required indexes:
    CREATE UNIQUE INDEX idx_mv_biocirv_infra_uid
        ON biocirv_public.mv_infrastructure (infrastructure_uid)
    CREATE INDEX idx_mv_biocirv_infra_geom_3310
        ON biocirv_public.mv_infrastructure USING GIST (geom_3310)
    CREATE INDEX idx_mv_biocirv_infra_geom_4326
        ON biocirv_public.mv_infrastructure USING GIST (geom_4326)
    CREATE INDEX idx_mv_biocirv_infra_type_cat_county
        ON biocirv_public.mv_infrastructure (facility_type, category, county_name)
    CREATE INDEX idx_mv_biocirv_infra_name_trgm
        ON biocirv_public.mv_infrastructure USING GIN (name gin_trgm_ops)
    CREATE INDEX idx_mv_biocirv_infra_commodity_trgm
        ON biocirv_public.mv_infrastructure USING GIN (commodity_or_feedstock gin_trgm_ops)
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text

# Simplified California state boundary polygon (WGS84, lon/lat) with a small offshore
# coastal buffer and accurate inland borders along OR (42.0 N), NV (-120.0 W down to
# Lake Tahoe at 39.0 N, then diagonal to 35.0 N / -114.63 W), AZ (Colorado River to
# 32.72 N / -114.72 W), and MX (32.53 N / -117.13 W). Excludes western Nevada (e.g.,
# Carson City / Reno) that would otherwise fall inside a rectangular bounding box.
CA_BOUNDARY_WKT = (
    "POLYGON(("
    "-124.50 42.01, "
    "-120.00 42.01, "
    "-120.00 39.00, "
    "-114.63 35.00, "
    "-114.13 34.25, "
    "-114.50 33.60, "
    "-114.48 33.03, "
    "-114.72 32.72, "
    "-117.13 32.53, "
    "-117.50 32.55, "
    "-118.60 33.20, "
    "-120.80 34.00, "
    "-121.95 36.20, "
    "-123.15 37.80, "
    "-124.55 40.40, "
    "-124.50 42.01"
    "))"
)
_CA_BOUNDARY_SQL = f"ST_SetSRID(ST_GeomFromText('{CA_BOUNDARY_WKT}'), 4326)"


@dataclass(frozen=True)
class _PointSourceSpec:
    table: str
    pk: str
    facility_type: str
    category: str
    sub_type_expr: str
    name_expr: str
    commodity_expr: str
    status_expr: str
    has_direct_ll: bool
    city_expr: str
    cap_val_expr: str
    cap_unit_expr: str
    cap_metric_expr: str
    props_pairs: tuple[tuple[str, str], ...]


def _jsonb_object_sql(pairs: tuple[tuple[str, str], ...]) -> str:
    args = ", ".join(f"'{key}', {expr}" for key, expr in pairs)
    return f"jsonb_strip_nulls(jsonb_build_object({args}))"


def _build_point_branch(spec: _PointSourceSpec) -> str:
    lat_expr = (
        "COALESCE(t.latitude::double precision, a.lat::double precision)"
        if spec.has_direct_ll
        else "a.lat::double precision"
    )
    lon_expr = (
        "COALESCE(t.longitude::double precision, a.lon::double precision)"
        if spec.has_direct_ll
        else "a.lon::double precision"
    )
    pt_4326 = f"ST_SetSRID(ST_MakePoint({lon_expr}, {lat_expr}), 4326)"
    geom_4326 = f"{pt_4326}::geometry(Geometry, 4326)"
    geom_3310 = f"ST_Transform({pt_4326}, 3310)::geometry(Geometry, 3310)"
    props_sql = _jsonb_object_sql(spec.props_pairs)

    return f"""
    SELECT
        ('{spec.facility_type}:' || t.{spec.pk}::text)::text AS infrastructure_uid,
        '{spec.table}'::text AS source_table,
        t.{spec.pk}::text AS source_id,
        '{spec.facility_type}'::text AS facility_type,
        '{spec.category}'::text AS category,
        ({spec.sub_type_expr})::text AS sub_type,
        ({spec.name_expr})::text AS name,
        ({spec.commodity_expr})::text AS commodity_or_feedstock,
        ({spec.status_expr})::text AS status,
        p.county_name::text AS county_name,
        p.region_name::text AS region_name,
        p.geoid::text AS geoid,
        ({spec.city_expr})::text AS city,
        {lat_expr} AS latitude,
        {lon_expr} AS longitude,
        'POINT'::text AS geometry_type,
        {geom_4326} AS geom_4326,
        {geom_3310} AS geom_3310,
        ({spec.cap_val_expr})::numeric AS primary_capacity_value,
        ({spec.cap_unit_expr})::text AS primary_capacity_unit,
        ({spec.cap_metric_expr})::text AS primary_capacity_metric,
        {props_sql} AS properties
    FROM public.{spec.table} t
    LEFT JOIN public.location_address a ON t.address_id = a.id
    LEFT JOIN public.place p ON a.geography_id = p.geoid
    WHERE COALESCE(a.is_anonymous, FALSE) IS FALSE
      AND {lat_expr} IS NOT NULL
      AND {lon_expr} IS NOT NULL
      AND (p.state_fips = '06' OR p.state_fips IS NULL)
      AND ST_Contains({_CA_BOUNDARY_SQL}, {pt_4326})
    """.strip()


_POINT_SPECS: tuple[_PointSourceSpec, ...] = (
    _PointSourceSpec(
        table="infrastructure_biodiesel_plants",
        pk="biodiesel_plant_id",
        facility_type="biodiesel_plant",
        category="conversion",
        sub_type_expr="NULL",
        name_expr="t.company",
        commodity_expr="t.feedstock",
        status_expr="t.status",
        has_direct_ll=True,
        city_expr="COALESCE(a.city, t.city)",
        cap_val_expr="t.capacity_mmg_per_y",
        cap_unit_expr="'mmg_per_y'",
        cap_metric_expr="'capacity_mmg_per_y'",
        props_pairs=(
            ("bbi_index", "t.bbi_index"),
            ("capacity_mmg_per_y", "t.capacity_mmg_per_y"),
            ("feedstock", "t.feedstock"),
            ("source", "t.source"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_ethanol_biorefineries",
        pk="ethanol_biorefinery_id",
        facility_type="ethanol_biorefinery",
        category="conversion",
        sub_type_expr="t.type",
        name_expr="t.name",
        commodity_expr="t.type",
        status_expr="NULL",
        has_direct_ll=False,
        city_expr="a.city",
        cap_val_expr="t.capacity_mgy",
        cap_unit_expr="'mgy'",
        cap_metric_expr="'capacity_mgy'",
        props_pairs=(
            ("type", "t.type"),
            ("capacity_mgy", "t.capacity_mgy"),
            ("production_mgy", "t.production_mgy"),
            ("constr_exp", "t.constr_exp"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_saf_and_renewable_diesel_plants",
        pk="ibcc_index",
        facility_type="saf_renewable_diesel_plant",
        category="conversion",
        sub_type_expr="t.products",
        name_expr="t.company",
        commodity_expr="t.feedstock",
        status_expr="t.status",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="NULL",
        cap_unit_expr="NULL",
        cap_metric_expr="NULL",
        props_pairs=(
            ("capacity", "t.capacity"),
            ("feedstock", "t.feedstock"),
            ("products", "t.products"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_livestock_anaerobic_digesters",
        pk="digester_id",
        facility_type="livestock_anaerobic_digester",
        category="conversion",
        sub_type_expr="t.digester_type",
        name_expr="t.project_name",
        commodity_expr="COALESCE(t.animal_types, t.animal_type_class)",
        status_expr="t.profile",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="t.biogas_generation_estimate",
        cap_unit_expr="'cu_ft_per_day'",
        cap_metric_expr="'biogas_generation_estimate'",
        props_pairs=(
            ("project_type", "t.project_type"),
            ("digester_type", "t.digester_type"),
            ("year_operational", "t.year_operational"),
            ("animal_type_class", "t.animal_type_class"),
            ("animal_types", "t.animal_types"),
            ("total_pop_feeding_digester", "t.total_pop_feeding_digester"),
            ("cattle", "t.cattle"),
            ("dairy", "t.dairy"),
            ("poultry", "t.poultry"),
            ("swine", "t.swine"),
            ("codigestion", "t.codigestion"),
            ("biogas_generation_estimate", "t.biogas_generation_estimate"),
            ("electricity_generated", "t.electricity_generated"),
            ("biogas_end_uses", "t.biogas_end_uses"),
            ("methane_emission_reductions", "t.methane_emission_reductions"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_msw_to_energy_anaerobic_digesters",
        pk="wte_id",
        facility_type="msw_anaerobic_digester",
        category="conversion",
        sub_type_expr="COALESCE(t.facility_type, t.type)",
        name_expr="COALESCE(t.notes, 'MSW Anaerobic Digester #' || t.wte_id::text)",
        commodity_expr="t.feedstock",
        status_expr="t.status",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="t.dayload_bdt",
        cap_unit_expr="'bdt_per_day'",
        cap_metric_expr="'dayload_bdt'",
        props_pairs=(
            ("equivalent_generation", "t.equivalent_generation"),
            ("feedstock", "t.feedstock"),
            ("dayload", "t.dayload"),
            ("dayload_bdt", "t.dayload_bdt"),
            ("facility_type", "t.facility_type"),
            ("type", "t.type"),
            ("source", "t.source"),
            ("notes", "t.notes"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_combustion_plants",
        pk="combustion_fid",
        facility_type="combustion_plant",
        category="energy",
        sub_type_expr="t.type",
        name_expr="t.name",
        commodity_expr="t.fuel",
        status_expr="t.status",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="t.np_mw",
        cap_unit_expr="'mw'",
        cap_metric_expr="'nameplate_mw'",
        props_pairs=(
            ("equivalent_generation", "t.equivalent_generation"),
            ("np_mw", "t.np_mw"),
            ("cf", "t.cf"),
            ("yearload", "t.yearload"),
            ("fuel", "t.fuel"),
            ("type", "t.type"),
            ("notes", "t.notes"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_district_energy_systems",
        pk="des_fid",
        facility_type="district_energy_system",
        category="energy",
        sub_type_expr="COALESCE(t.usetype, t.type)",
        name_expr="COALESCE(t.name, t.system)",
        commodity_expr="t.primary_fuel",
        status_expr="NULL",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="t.chpcg_cap",
        cap_unit_expr="'mw'",
        cap_metric_expr="'chpcg_cap'",
        props_pairs=(
            ("system", "t.system"),
            ("primary_fuel", "t.primary_fuel"),
            ("secondary_fuel", "t.secondary_fuel"),
            ("usetype", "t.usetype"),
            ("cap_st", "t.cap_st"),
            ("cap_hw", "t.cap_hw"),
            ("cap_cw", "t.cap_cw"),
            ("chpcg_cap", "t.chpcg_cap"),
            ("excess_c", "t.excess_c"),
            ("excess_h", "t.excess_h"),
            ("type", "t.type"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_landfills",
        pk="project_id",
        facility_type="landfill",
        category="waste",
        sub_type_expr="COALESCE(t.lfg_energy_project_type, t.project_type_category)",
        name_expr="COALESCE(t.landfill_name, t.project_name)",
        commodity_expr="'landfill gas / msw'",
        status_expr="COALESCE(t.project_status, t.landfill_status)",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="COALESCE(t.rated_mw_capacity, t.actual_mw_generation)",
        cap_unit_expr="'mw'",
        cap_metric_expr="'rated_mw_capacity'",
        props_pairs=(
            ("landfill_id", "t.landfill_id"),
            ("ghgrp_id", "t.ghgrp_id"),
            ("ownership_type", "t.ownership_type"),
            ("landfill_owner_orgs", "t.landfill_owner_orgs"),
            ("landfill_opened_year", "t.landfill_opened_year"),
            ("landfill_closure_year", "t.landfill_closure_year"),
            ("landfill_status", "t.landfill_status"),
            ("waste_in_place", "t.waste_in_place"),
            ("waste_in_place_year", "t.waste_in_place_year"),
            ("lfg_system_in_place", "t.lfg_system_in_place"),
            ("lfg_collected", "t.lfg_collected"),
            ("lfg_flared", "t.lfg_flared"),
            ("project_status", "t.project_status"),
            ("project_name", "t.project_name"),
            ("project_type_category", "t.project_type_category"),
            ("lfg_energy_project_type", "t.lfg_energy_project_type"),
            ("rng_delivery_method", "t.rng_delivery_method"),
            ("actual_mw_generation", "t.actual_mw_generation"),
            ("rated_mw_capacity", "t.rated_mw_capacity"),
            ("lfg_flow_to_project", "t.lfg_flow_to_project"),
            ("direct_emission_reductions", "t.direct_emission_reductions"),
            ("avoided_emission_reductions", "t.avoided_emission_reductions"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_wastewater_treatment_plants",
        pk="plant_id",
        facility_type="wastewater_treatment_plant",
        category="waste",
        sub_type_expr="COALESCE(t.facility_type, t.type)",
        name_expr="t.name",
        commodity_expr="COALESCE(t.feedstock, 'wastewater / biosolids')",
        status_expr="t.anaerobic_digestion_facility",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="COALESCE(t.flow_average, t.flow_design_adjusted)",
        cap_unit_expr="'mgd'",
        cap_metric_expr="'flow_average'",
        props_pairs=(
            ("codigestion", "t.codigestion"),
            ("flow_design_adjusted", "t.flow_design_adjusted"),
            ("flow_average", "t.flow_average"),
            ("biosolids", "t.biosolids"),
            ("excess_flow", "t.excess_flow"),
            ("biogas_utilized", "t.biogas_utilized"),
            ("flaring", "t.flaring"),
            ("excess_mass_loading_rate", "t.excess_mass_loading_rate"),
            ("excess_mass_loading_rate_wet", "t.excess_mass_loading_rate_wet"),
            ("methane_production", "t.methane_production"),
            ("energy_content", "t.energy_content"),
            ("electric_kw", "t.electric_kw"),
            ("thermal_mmbtu_d", "t.thermal_mmbtu_d"),
            ("electric_kwh", "t.electric_kwh"),
            ("thermal_annual_mmbtu_y", "t.thermal_annual_mmbtu_y"),
            ("anaerobic_digestion_facility", "t.anaerobic_digestion_facility"),
            ("dayload_bdt", "t.dayload_bdt"),
            ("dayload", "t.dayload"),
            ("equivalent_generation", "t.equivalent_generation"),
            ("feedstock", "t.feedstock"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_biosolids_facilities",
        pk="biosolid_facility_id",
        facility_type="biosolids_facility",
        category="waste",
        sub_type_expr="t.plant_type",
        name_expr="t.facility",
        commodity_expr="'biosolids'",
        status_expr="NULL",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="t.potw_biosolids_generated",
        cap_unit_expr="'dry_metric_tons_yr'",
        cap_metric_expr="'potw_biosolids_generated'",
        props_pairs=(
            ("authority", "t.authority"),
            ("plant_type", "t.plant_type"),
            ("aqmd", "t.aqmd"),
            ("biosolids_number", "t.biosolids_number"),
            ("report_submitted_date", "t.report_submitted_date"),
            ("adwf", "t.adwf"),
            ("potw_biosolids_generated", "t.potw_biosolids_generated"),
            ("twtds_biosolids_treated", "t.twtds_biosolids_treated"),
            ("class_b_land_app", "t.class_b_land_app"),
            ("class_a_compost", "t.class_a_compost"),
            ("class_a_heat_dried", "t.class_a_heat_dried"),
            ("class_a_other", "t.class_a_other"),
            ("adc_or_final_c", "t.adc_or_final_c"),
            ("landfill", "t.landfill"),
            ("surface_disposal", "t.surface_disposal"),
            ("stored", "t.stored"),
            ("longterm_treatment", "t.longterm_treatment"),
            ("incineration", "t.incineration"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_cafo_manure_locations",
        pk="cafo_manure_id",
        facility_type="cafo_manure_location",
        category="feedstock_source",
        sub_type_expr="t.animal_feed_operation_type",
        name_expr="COALESCE(t.facility_name, 'CAFO #' || t.cafo_manure_id::text)",
        commodity_expr="t.animal",
        status_expr="NULL",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="t.manure_total_solids",
        cap_unit_expr="'tons_yr'",
        cap_metric_expr="'manure_total_solids'",
        props_pairs=(
            ("animal", "t.animal"),
            ("animal_feed_operation_type", "t.animal_feed_operation_type"),
            ("animal_units", "t.animal_units"),
            ("animal_count", "t.animal_count"),
            ("manure_total_solids", "t.manure_total_solids"),
            ("source", "t.source"),
            ("date_accessed", "t.date_accessed"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_food_manufacturers_carb",
        pk="processing_facility_id",
        facility_type="food_manufacturer_carb",
        category="processing",
        sub_type_expr="t.process_type",
        name_expr="t.name",
        commodity_expr="t.primary_ag_product",
        status_expr="NULL",
        has_direct_ll=False,
        city_expr="a.city",
        cap_val_expr="NULL",
        cap_unit_expr="NULL",
        cap_metric_expr="NULL",
        props_pairs=(
            ("primary_ag_product", "t.primary_ag_product"),
            ("process_type", "t.process_type"),
            ("byproducts", "t.byproducts"),
            ("quantities", "t.quantities"),
            ("general_source_info", "t.general_source_info"),
            ("air_district", "t.air_district"),
            ("carb_facility_id", "t.carb_facility_id"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_food_manufacturers_epa",
        pk="processing_facility_id",
        facility_type="food_manufacturer_epa",
        category="processing",
        sub_type_expr="t.naics_code_description",
        name_expr="t.name",
        commodity_expr="t.naics_code_description",
        status_expr="NULL",
        has_direct_ll=False,
        city_expr="a.city",
        cap_val_expr="t.excess_food_estimate_high_tons_per_year",
        cap_unit_expr="'tons_yr'",
        cap_metric_expr="'excess_food_estimate_high_tons_per_year'",
        props_pairs=(
            ("unique_identifier", "t.unique_identifier"),
            ("naics_code", "t.naics_code"),
            ("naics_code_description", "t.naics_code_description"),
            ("website", "t.website"),
            ("excess_food_estimate_low_tons_per_year", "t.excess_food_estimate_low_tons_per_year"),
            ("excess_food_estimate_high_tons_per_year", "t.excess_food_estimate_high_tons_per_year"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_food_processing_facilities",
        pk="processing_facility_id",
        facility_type="food_processing_facility",
        category="processing",
        sub_type_expr="COALESCE(t.processing_type, t.subtype, t.master_type)",
        name_expr="t.company",
        commodity_expr="COALESCE(t.processing_type, t.subtype)",
        status_expr="NULL",
        has_direct_ll=True,
        city_expr="a.city",
        cap_val_expr="NULL",
        cap_unit_expr="NULL",
        cap_metric_expr="NULL",
        props_pairs=(
            ("master_type", "t.master_type"),
            ("subtype", "t.subtype"),
            ("processing_type", "t.processing_type"),
            ("type", "t.type"),
        ),
    ),
    _PointSourceSpec(
        table="infrastructure_tomato_processors",
        pk="processing_facility_id",
        facility_type="tomato_processor",
        category="processing",
        sub_type_expr="'tomato_processing'",
        name_expr="t.name",
        commodity_expr="'tomatoes'",
        status_expr="NULL",
        has_direct_ll=False,
        city_expr="a.city",
        cap_val_expr="t.pomace_metric_tons_yr",
        cap_unit_expr="'metric_tons_yr'",
        cap_metric_expr="'pomace_metric_tons_yr'",
        props_pairs=(
            ("processing_capacity_for_tomato_paste_tons_hr", "t.processing_capacity_for_tomato_paste_tons_hr"),
            ("processing_capacity_of_peeled_chopped_tons_hr", "t.processing_capacity_of_peeled_chopped_tons_hr"),
            ("mold_metric_tons_yr", "t.mold_metric_tons_yr"),
            ("green_metric_tons_yr", "t.green_metric_tons_yr"),
            ("vines_metric_tons_yr", "t.vines_metric_tons_yr"),
            ("pomace_metric_tons_yr", "t.pomace_metric_tons_yr"),
            ("pomace_peels_metric_tons_yr", "t.pomace_peels_metric_tons_yr"),
            ("pomace_seeds_metric_tons_yr", "t.pomace_seeds_metric_tons_yr"),
            ("peels_only_metric_tons_yr", "t.peels_only_metric_tons_yr"),
            ("seeds_metric_tons_yr", "t.seeds_metric_tons_yr"),
            ("paste_data_source", "t.paste_data_source"),
            ("chopped_data_source", "t.chopped_data_source"),
            ("reliability_of_chopped_data", "t.reliability_of_chopped_data"),
            ("link", "t.link"),
        ),
    ),
)

# Defensive SRID normalization for linear tables (defaults SRID 0 -> 4326, transforms non-4326).
_LINEAR_GEOM_4326 = (
    "CASE "
    "WHEN ST_SRID(t.geom) = 0 THEN ST_SetSRID(t.geom, 4326) "
    "WHEN ST_SRID(t.geom) = 4326 THEN t.geom "
    "ELSE ST_Transform(t.geom, 4326) "
    "END"
)


def _build_linear_branch(
    *,
    table: str,
    facility_type: str,
    sub_type_expr: str,
    name_expr: str,
    commodity_expr: str,
    props_pairs: tuple[tuple[str, str], ...],
    clip_to_ca: bool,
    extra_where: str = "",
) -> str:
    props_sql = _jsonb_object_sql(props_pairs)
    clipped_expr = (
        f"ST_Multi(ST_CollectionExtract(ST_Intersection(norm.g4326, {_CA_BOUNDARY_SQL}), 2))"
        if clip_to_ca
        else "norm.g4326"
    )
    intersect_filter = (
        f" AND ST_Intersects(norm.g4326, {_CA_BOUNDARY_SQL})" if clip_to_ca else ""
    )

    return f"""
    SELECT
        ('{facility_type}:' || norm.object_id::text)::text AS infrastructure_uid,
        '{table}'::text AS source_table,
        norm.object_id::text AS source_id,
        '{facility_type}'::text AS facility_type,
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
            {clipped_expr} AS ca_g4326
        FROM (
            SELECT
                t.object_id,
                ({sub_type_expr})::text AS sub_type,
                ({name_expr})::text AS name,
                ({commodity_expr})::text AS commodity_or_feedstock,
                t.capacity,
                {props_sql} AS properties,
                ({_LINEAR_GEOM_4326}) AS g4326
            FROM public.{table} t
            WHERE t.geom IS NOT NULL
              AND NOT ST_IsEmpty(t.geom)
              AND ST_IsValid(t.geom){(' ' + extra_where) if extra_where else ''}
        ) base
        CROSS JOIN LATERAL (SELECT base.g4326) AS norm(g4326)
        WHERE TRUE{intersect_filter}
    ) norm
    WHERE norm.ca_g4326 IS NOT NULL
      AND NOT ST_IsEmpty(norm.ca_g4326)
    """.strip()


_LINEAR_BRANCHES: tuple[str, ...] = (
    _build_linear_branch(
        table="infrastructure_railways",
        facility_type="railway",
        sub_type_expr="t.link_type",
        name_expr="t.name",
        commodity_expr="'rail'",
        props_pairs=(
            ("state", "t.state"),
            ("link_type", "t.link_type"),
            ("mode_type", "t.mode_type"),
            ("volume", "t.volume"),
            ("capacity", "t.capacity"),
            ("vcr", "t.vcr"),
            ("length", "t.length"),
            ("shape_length", "t.shape_length"),
        ),
        clip_to_ca=False,
        extra_where="AND LOWER(TRIM(t.state)) = 'ca'",
    ),
    _build_linear_branch(
        table="infrastructure_crude_oil_pipelines",
        facility_type="crude_oil_pipeline",
        sub_type_expr="t.pipeline_type",
        name_expr="COALESCE(t.pipeline_name, t.operator_name)",
        commodity_expr="COALESCE(t.commodity, 'crude oil')",
        props_pairs=(
            ("operator_name", "t.operator_name"),
            ("pipeline_name", "t.pipeline_name"),
            ("pipeline_type", "t.pipeline_type"),
            ("commodity", "t.commodity"),
            ("volume", "t.volume"),
            ("capacity", "t.capacity"),
            ("vcr", "t.vcr"),
            ("mode_type", "t.mode_type"),
            ("length", "t.length"),
            ("source", "t.source"),
            ("notes", "t.notes"),
        ),
        clip_to_ca=True,
    ),
    _build_linear_branch(
        table="infrastructure_petroleum_pipelines",
        facility_type="petroleum_pipeline",
        sub_type_expr="t.pipeline_type",
        name_expr="COALESCE(t.pipeline_name, t.operator_name)",
        commodity_expr="COALESCE(t.commodity, 'petroleum')",
        props_pairs=(
            ("operator_name", "t.operator_name"),
            ("pipeline_name", "t.pipeline_name"),
            ("pipeline_type", "t.pipeline_type"),
            ("commodity", "t.commodity"),
            ("volume", "t.volume"),
            ("capacity", "t.capacity"),
            ("vcr", "t.vcr"),
            ("mode_type", "t.mode_type"),
            ("length", "t.length"),
            ("source", "t.source"),
            ("notes", "t.notes"),
        ),
        clip_to_ca=True,
    ),
)


def build_mv_infrastructure_select_sql() -> str:
    """Return the complete PostgreSQL SELECT statement for `biocirv_public.mv_infrastructure`."""
    branches = [_build_point_branch(spec) for spec in _POINT_SPECS]
    branches.extend(_LINEAR_BRANCHES)
    return "\nUNION ALL\n".join(branches)


MV_INFRASTRUCTURE_SELECT_SQL: str = build_mv_infrastructure_select_sql()
MV_INFRASTRUCTURE_CREATE_SQL: str = (
    f"CREATE MATERIALIZED VIEW biocirv_public.mv_infrastructure AS\n{MV_INFRASTRUCTURE_SELECT_SQL}"
)
MV_INFRASTRUCTURE_INDEXES: tuple[str, ...] = (
    "CREATE UNIQUE INDEX idx_mv_biocirv_infra_uid "
    "ON biocirv_public.mv_infrastructure (infrastructure_uid)",
    "CREATE INDEX idx_mv_biocirv_infra_geom_3310 "
    "ON biocirv_public.mv_infrastructure USING GIST (geom_3310)",
    "CREATE INDEX idx_mv_biocirv_infra_geom_4326 "
    "ON biocirv_public.mv_infrastructure USING GIST (geom_4326)",
    "CREATE INDEX idx_mv_biocirv_infra_type_cat_county "
    "ON biocirv_public.mv_infrastructure (facility_type, category, county_name)",
    "CREATE INDEX idx_mv_biocirv_infra_name_trgm "
    "ON biocirv_public.mv_infrastructure USING GIN (name gin_trgm_ops)",
    "CREATE INDEX idx_mv_biocirv_infra_commodity_trgm "
    "ON biocirv_public.mv_infrastructure USING GIN (commodity_or_feedstock gin_trgm_ops)",
)

mv_infrastructure = text(MV_INFRASTRUCTURE_SELECT_SQL)
