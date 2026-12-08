"""
Materialized view definitions using SQLAlchemy Core select() expressions.

This module defines all 7 materialized views for the ca_biositing schema:
- landiq_record_view: LandIQ spatial records with crop mapping
- landiq_tileset_view: LandIQ geospatial tile aggregation
- analysis_data_view: Aim1 analytical records union with spatial joins
- usda_census_view: USDA Census records with commodity and place joins
- usda_survey_view: USDA Survey records with commodity and place joins
- billion_ton_tileset_view: Billion Ton 2023 records with spatial joins
- analysis_average_view: Aggregated analysis statistics (raw SQL)

Views are created via Alembic migrations and can be refreshed via refresh_all_views().
"""

from sqlalchemy import cast, func, literal, literal_column, select, text, String, Float, and_, or_, case
from sqlalchemy.orm import aliased

from .data_portal_views.common import (
    get_sum_constraints_subquery,
    get_ultimate_filter,
    get_icp_filter,
    get_qc_status_filter,
    get_resource_filter,
    get_provider_filter,
    get_experiment_filter,
    get_replicate_rsd_stats_subquery,
    get_linked_parameter_rsd_cascade_subquery,
    get_linked_parameter_rsd_pass_clause,
    normalize_parameter_name_expr,
    log_filter_summary,
    PROXIMATE_SUM_MIN,
    PROXIMATE_SUM_MAX,
    COMPOSITIONAL_SUM_MIN,
    COMPOSITIONAL_SUM_MAX,
)

# Import all models needed for view definitions
from .models import (
    # External data models
    LandiqRecord,
    Polygon,
    PrimaryAgProduct,
    UsdaCensusRecord,
    UsdaSurveyRecord,
    UsdaCommodity,
    ResourceUsdaCommodityMap,
    BillionTon2023Record,
    # General analysis models
    Observation,
    Parameter,
    Unit,
    DimensionType,
    Experiment,
    # Aim1 record models
    ProximateRecord,
    UltimateRecord,
    CompositionalRecord,
    IcpRecord,
    XrfRecord,
    CalorimetryRecord,
    XrdRecord,
    # Aim2 record models
    FermentationRecord,
    PretreatmentRecord,
    # Sample models
    PreparedSample,
    FieldSample,
    LocationAddress,
    # Resource and place models
    Resource,
    Place,
    Provider,
)

# Schema for all materialized views
VIEW_SCHEMA = "ca_biositing"

# Raw column reference for geometry — bypasses GeoAlchemy2's ST_AsEWKB wrapping
_geom_col = literal_column("polygon.geom").label("geom")

# --- 1. landiq_record_view ---
LANDIQ_RECORD_VIEW = (
    select(
        LandiqRecord.record_id,
        _geom_col,
        Polygon.geoid,
        PrimaryAgProduct.name.label("crop_name"),
        LandiqRecord.acres,
        LandiqRecord.irrigated,
        LandiqRecord.confidence,
        LandiqRecord.dataset_id,
    )
    .join(Polygon, LandiqRecord.polygon_id == Polygon.id)
    .join(PrimaryAgProduct, LandiqRecord.main_crop == PrimaryAgProduct.id)
)

# --- 2. landiq_tileset_view ---
LANDIQ_TILESET_VIEW = (
    select(
        LandiqRecord.id,
        _geom_col,
        PrimaryAgProduct.name.label("main_crop"),
        LandiqRecord.acres,
        LandiqRecord.county,
        Polygon.geoid,
        LandiqRecord.dataset_id.label("tileset_id"),
    )
    .join(Polygon, LandiqRecord.polygon_id == Polygon.id)
    .join(PrimaryAgProduct, LandiqRecord.main_crop == PrimaryAgProduct.id)
)

# --- 3. analysis_data_view ---
AnalysisDimensionUnit = aliased(Unit, name="analysis_du")

_analysis_experiment_id_expr = func.coalesce(
    ProximateRecord.experiment_id,
    UltimateRecord.experiment_id,
    CompositionalRecord.experiment_id,
    IcpRecord.experiment_id,
    XrfRecord.experiment_id,
    CalorimetryRecord.experiment_id,
    XrdRecord.experiment_id,
    FermentationRecord.experiment_id,
    PretreatmentRecord.experiment_id,
)

_analysis_prepared_sample_id_expr = func.coalesce(
    ProximateRecord.prepared_sample_id,
    UltimateRecord.prepared_sample_id,
    CompositionalRecord.prepared_sample_id,
    IcpRecord.prepared_sample_id,
    XrfRecord.prepared_sample_id,
    CalorimetryRecord.prepared_sample_id,
    XrdRecord.prepared_sample_id,
    FermentationRecord.prepared_sample_id,
    PretreatmentRecord.prepared_sample_id,
)

_analysis_type_norm_expr = case(
    (func.lower(Observation.record_type).in_(["proximate analysis", "proximate_analysis"]), "proximate"),
    (func.lower(Observation.record_type).in_(["ultimate analysis", "ultimate_analysis"]), "ultimate"),
    (func.lower(Observation.record_type).in_(["compositional analysis", "compositional_analysis"]), "compositional"),
    (func.lower(Observation.record_type).in_(["icp analysis", "icp_analysis", "icp-oes", "icp-ms"]), "icp"),
    (func.lower(Observation.record_type).in_(["xrf analysis", "xrf_analysis"]), "xrf"),
    (func.lower(Observation.record_type).in_(["calorimetry analysis", "calorimetry_analysis"]), "calorimetry"),
    (func.lower(Observation.record_type).in_(["xrd analysis", "xrd_analysis"]), "xrd"),
    (func.lower(Observation.record_type) == "fermentation", "fermentation"),
    (func.lower(Observation.record_type) == "pretreatment", "pretreatment"),
    else_=func.lower(Observation.record_type),
)

_analysis_qc_pass_expr = func.coalesce(
    ProximateRecord.qc_pass,
    UltimateRecord.qc_pass,
    CompositionalRecord.qc_pass,
    IcpRecord.qc_pass,
    XrfRecord.qc_pass,
    CalorimetryRecord.qc_pass,
    XrdRecord.qc_pass,
    FermentationRecord.qc_pass,
    PretreatmentRecord.qc_pass,
    "pass",  # Default to pass if no record found
)

# Per-schema Aim 2 condition key so distinct treatments are never pooled in RSD calculations
_analysis_aim2_condition_key = case(
    (
        func.lower(Observation.record_type) == "fermentation",
        func.concat(
            func.coalesce(cast(FermentationRecord.strain_id, String), ""),
            literal("|"),
            func.coalesce(cast(FermentationRecord.pretreatment_method_id, String), ""),
            literal("|"),
            func.coalesce(cast(FermentationRecord.pretreatment_setup_id, String), ""),
            literal("|"),
            func.coalesce(cast(FermentationRecord.eh_method_id, String), ""),
            literal("|"),
            func.coalesce(cast(FermentationRecord.eh_method_id_new, String), ""),
            literal("|"),
            func.coalesce(cast(FermentationRecord.bioconversion_method_id, String), ""),
        ),
    ),
    (
        func.lower(Observation.record_type) == "pretreatment",
        func.concat(
            func.coalesce(cast(PretreatmentRecord.pretreatment_method_id, String), ""),
            literal("|"),
            func.coalesce(cast(PretreatmentRecord.eh_method_id, String), ""),
            literal("|"),
            func.coalesce(cast(PretreatmentRecord.temperature, String), ""),
        ),
    ),
    else_=literal(None),
)

# Base query for analysis data including all potential record columns needed for filtering
_analysis_base = (
    select(
        Observation.id,
        Observation.record_id,
        Observation.record_type,
        Resource.id.label("resource_id"),
        func.lower(Resource.name).label("resource_name"),
        LocationAddress.geography_id.label("geoid"),
        normalize_parameter_name_expr(func.lower(Parameter.name), map_ash_to_ash_solids=True).label("parameter"),
        Observation.value,
        func.lower(Unit.name).label("unit"),
        func.lower(DimensionType.name).label("dimension"),
        Observation.dimension_value,
        func.lower(AnalysisDimensionUnit.name).label("dimension_unit"),
        _analysis_experiment_id_expr.label("experiment_id"),
        _analysis_prepared_sample_id_expr.label("prepared_sample_id"),
        _analysis_aim2_condition_key.label("aim2_condition_key"),
        _analysis_type_norm_expr.label("analysis_type_norm"),
        _analysis_qc_pass_expr.label("qc_pass"),
    )
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .join(Unit, Observation.unit_id == Unit.id)
    .outerjoin(DimensionType, Observation.dimension_type_id == DimensionType.id)
    .outerjoin(AnalysisDimensionUnit, Observation.dimension_unit_id == AnalysisDimensionUnit.id)
    .outerjoin(
        ProximateRecord,
        (func.lower(Observation.record_id) == func.lower(ProximateRecord.record_id))
        & (func.lower(Observation.record_type).in_(["proximate analysis", "proximate_analysis"])),
    )
    .outerjoin(
        UltimateRecord,
        (func.lower(Observation.record_id) == func.lower(UltimateRecord.record_id))
        & (func.lower(Observation.record_type).in_(["ultimate analysis", "ultimate_analysis"])),
    )
    .outerjoin(
        CompositionalRecord,
        (func.lower(Observation.record_id) == func.lower(CompositionalRecord.record_id))
        & (func.lower(Observation.record_type).in_(["compositional analysis", "compositional_analysis"])),
    )
    .outerjoin(
        IcpRecord,
        (func.lower(Observation.record_id) == func.lower(IcpRecord.record_id))
        & (
            (func.lower(Observation.record_type) == "icp analysis")
            | (func.lower(Observation.record_type) == "icp_analysis")
            | (func.lower(Observation.record_type) == "icp-oes")
            | (func.lower(Observation.record_type) == "icp-ms")
        ),
    )
    .outerjoin(
        XrfRecord,
        (func.lower(Observation.record_id) == func.lower(XrfRecord.record_id))
        & (func.lower(Observation.record_type).in_(["xrf analysis", "xrf_analysis"])),
    )
    .outerjoin(
        CalorimetryRecord,
        (func.lower(Observation.record_id) == func.lower(CalorimetryRecord.record_id))
        & (func.lower(Observation.record_type).in_(["calorimetry analysis", "calorimetry_analysis"])),
    )
    .outerjoin(
        XrdRecord,
        (func.lower(Observation.record_id) == func.lower(XrdRecord.record_id))
        & (func.lower(Observation.record_type).in_(["xrd analysis", "xrd_analysis"])),
    )
    .outerjoin(
        FermentationRecord,
        (func.lower(Observation.record_id) == func.lower(FermentationRecord.record_id))
        & (func.lower(Observation.record_type) == "fermentation"),
    )
    .outerjoin(
        PretreatmentRecord,
        (func.lower(Observation.record_id) == func.lower(PretreatmentRecord.record_id))
        & (func.lower(Observation.record_type) == "pretreatment"),
    )
    .outerjoin(Experiment, Experiment.id == _analysis_experiment_id_expr)
    .outerjoin(PreparedSample, PreparedSample.id == _analysis_prepared_sample_id_expr)
    .outerjoin(FieldSample, FieldSample.id == PreparedSample.field_sample_id)
    .outerjoin(
        Resource,
        Resource.id
        == func.coalesce(
            ProximateRecord.resource_id,
            UltimateRecord.resource_id,
            CompositionalRecord.resource_id,
            IcpRecord.resource_id,
            XrfRecord.resource_id,
            CalorimetryRecord.resource_id,
            XrdRecord.resource_id,
            FermentationRecord.resource_id,
            PretreatmentRecord.resource_id,
            FieldSample.resource_id,
        ),
    )
    .outerjoin(LocationAddress, LocationAddress.id == FieldSample.sampling_location_id)
    .outerjoin(Provider, Provider.id == FieldSample.provider_id)
    .where(
        and_(
            func.lower(Observation.record_type).notin_(
                ["usda_census_record", "usda_survey_record"]
            ),
            get_provider_filter(Provider),
            get_experiment_filter(Experiment),
            get_qc_status_filter(_analysis_qc_pass_expr),
            get_ultimate_filter(_analysis_type_norm_expr, Parameter.name, Observation.value),
            get_icp_filter(_analysis_type_norm_expr, Unit.name, Observation.value),
        )
    )
).cte("analysis_base")

# Apply QC sum constraints on pre-RSD QC-passing rows
_qc_stats = get_sum_constraints_subquery(
    select(
        _analysis_base.c.resource_id,
        _analysis_base.c.experiment_id,
        _analysis_base.c.analysis_type_norm.label("analysis_type"),
        _analysis_base.c.parameter.label("parameter_name"),
        _analysis_base.c.value,
    ).subquery()
)

# Apply replicate-set RSD > 20% filter + linked-parameter proximate/compositional cascades
_analysis_rsd_stats = get_replicate_rsd_stats_subquery(
    _analysis_base,
    group_col_names=(
        "resource_id",
        "prepared_sample_id",
        "experiment_id",
        "analysis_type_norm",
        "parameter",
        "unit",
        "dimension",
        "dimension_value",
        "aim2_condition_key",
    ),
    analysis_type_col_name="analysis_type_norm",
    unit_col_name="unit",
    subquery_name="analysis_rsd_stats",
    use_cte=True,
)

_analysis_rsd_cascade = get_linked_parameter_rsd_cascade_subquery(
    _analysis_rsd_stats,
    panel_col_names=("resource_id", "prepared_sample_id", "experiment_id", "analysis_type_norm"),
    analysis_type_col_name="analysis_type_norm",
    parameter_col_name="parameter",
    subquery_name="analysis_rsd_cascade",
    use_cte=True,
)

ANALYSIS_DATA_VIEW = (
    select(
        _analysis_base.c.id,
        _analysis_base.c.record_id,
        _analysis_base.c.record_type,
        _analysis_base.c.resource_id,
        _analysis_base.c.resource_name.label("resource"),
        _analysis_base.c.geoid,
        _analysis_base.c.parameter,
        _analysis_base.c.value,
        _analysis_base.c.unit,
        _analysis_base.c.dimension,
        _analysis_base.c.dimension_value,
        _analysis_base.c.dimension_unit,
    )
    .select_from(_analysis_base)
    .join(Resource, _analysis_base.c.resource_id == Resource.id)
    .outerjoin(
        _qc_stats,
        and_(
            _analysis_base.c.resource_id == _qc_stats.c.resource_id,
            _analysis_base.c.experiment_id.is_not_distinct_from(_qc_stats.c.experiment_id),
            _analysis_base.c.analysis_type_norm == _qc_stats.c.analysis_type,
        ),
    )
    .outerjoin(
        _analysis_rsd_stats,
        and_(
            _analysis_base.c.resource_id.is_not_distinct_from(_analysis_rsd_stats.c.resource_id),
            _analysis_base.c.prepared_sample_id.is_not_distinct_from(_analysis_rsd_stats.c.prepared_sample_id),
            _analysis_base.c.experiment_id.is_not_distinct_from(_analysis_rsd_stats.c.experiment_id),
            _analysis_base.c.analysis_type_norm.is_not_distinct_from(_analysis_rsd_stats.c.analysis_type_norm),
            _analysis_base.c.parameter.is_not_distinct_from(_analysis_rsd_stats.c.parameter),
            _analysis_base.c.unit.is_not_distinct_from(_analysis_rsd_stats.c.unit),
            _analysis_base.c.dimension.is_not_distinct_from(_analysis_rsd_stats.c.dimension),
            _analysis_base.c.dimension_value.is_not_distinct_from(_analysis_rsd_stats.c.dimension_value),
            _analysis_base.c.aim2_condition_key.is_not_distinct_from(_analysis_rsd_stats.c.aim2_condition_key),
        ),
    )
    .outerjoin(
        _analysis_rsd_cascade,
        and_(
            _analysis_base.c.resource_id.is_not_distinct_from(_analysis_rsd_cascade.c.resource_id),
            _analysis_base.c.prepared_sample_id.is_not_distinct_from(_analysis_rsd_cascade.c.prepared_sample_id),
            _analysis_base.c.experiment_id.is_not_distinct_from(_analysis_rsd_cascade.c.experiment_id),
            _analysis_base.c.analysis_type_norm.is_not_distinct_from(_analysis_rsd_cascade.c.analysis_type_norm),
        ),
    )
    .where(
        and_(
            get_resource_filter(Resource),
            func.coalesce(_analysis_rsd_stats.c.rsd_fail, 0) == 0,
            get_linked_parameter_rsd_pass_clause(
                _analysis_base.c.analysis_type_norm,
                _analysis_base.c.parameter,
                _analysis_rsd_cascade,
            ),
            or_(
                # For proximate: apply sum filter (PROXIMATE_SUM_MIN-MAX) or no data
                and_(
                    _analysis_base.c.analysis_type_norm == "proximate",
                    or_(
                        _qc_stats.c.proximate_sum == 0,
                        and_(
                            _qc_stats.c.proximate_sum >= PROXIMATE_SUM_MIN,
                            _qc_stats.c.proximate_sum <= PROXIMATE_SUM_MAX,
                        ),
                    ),
                ),
                # For compositional: apply sum filter (COMPOSITIONAL_SUM_MIN-MAX) or no data
                and_(
                    _analysis_base.c.analysis_type_norm == "compositional",
                    or_(
                        _qc_stats.c.compositional_sum == 0,
                        and_(
                            _qc_stats.c.compositional_sum >= COMPOSITIONAL_SUM_MIN,
                            _qc_stats.c.compositional_sum <= COMPOSITIONAL_SUM_MAX,
                        ),
                    ),
                ),
                # For all other analysis types: no filtering, include all
                _analysis_base.c.analysis_type_norm.notin_(["proximate", "compositional"]),
            ),
        )
    )
)

# --- 4. usda_census_view ---
# No resource/provider/QC filtering (EXCLUDED_RESOURCES, EXCLUDED_PROVIDERS,
# get_qc_status_filter, etc. from data_portal_views/common.py) is applied to
# usda_census_view or usda_survey_view below. This is deliberate: both
# surface raw USDA Census/Survey data joined to commodities and places, not
# BioCirV lab-analysis records, so the data-quality filters that gate
# analysis_data_view don't apply here.
# Create aliased Unit for dimension_unit
DimensionUnit = aliased(Unit, name="du")

# V1: original view using UsdaCommodity.name (api_name not yet added at this
# point in the migration chain; see migration 9c5c72c6d059). Updated to use
# api_name in migration b6aa2fc6cd42.
USDA_CENSUS_VIEW_V1 = (
    select(
        Observation.id,
        UsdaCommodity.name.label("usda_crop"),
        Place.geoid,
        func.lower(Parameter.name).label("parameter"),
        Observation.value,
        func.lower(Unit.name).label("unit"),
        func.lower(DimensionType.name).label("dimension"),
        Observation.dimension_value,
        func.lower(DimensionUnit.name).label("dimension_unit"),
    )
    .join(
        UsdaCensusRecord,
        (Observation.record_id == cast(UsdaCensusRecord.id, String))
        & (Observation.record_type == "usda_census_record"),
    )
    .join(UsdaCommodity, UsdaCensusRecord.commodity_code == UsdaCommodity.id)
    .join(Place, UsdaCensusRecord.geoid == Place.geoid)
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .join(Unit, Observation.unit_id == Unit.id)
    .outerjoin(DimensionType, Observation.dimension_type_id == DimensionType.id)
    .outerjoin(DimensionUnit, Observation.dimension_unit_id == DimensionUnit.id)
)

USDA_CENSUS_VIEW = (
    select(
        Observation.id,
        func.lower(UsdaCommodity.api_name).label("usda_crop"),
        Place.geoid,
        func.lower(Parameter.name).label("parameter"),
        Observation.value,
        func.lower(Unit.name).label("unit"),
        func.lower(DimensionType.name).label("dimension"),
        Observation.dimension_value,
        func.lower(DimensionUnit.name).label("dimension_unit"),
        UsdaCommodity.id.label("commodity_id"),
        UsdaCensusRecord.id.label("source_record_id"),
        UsdaCensusRecord.year.label("record_year"),
    )
    .join(
        UsdaCensusRecord,
        (Observation.record_id == cast(UsdaCensusRecord.id, String))
        & (Observation.record_type == "usda_census_record"),
    )
    .join(UsdaCommodity, UsdaCensusRecord.commodity_code == UsdaCommodity.id)
    .join(Place, UsdaCensusRecord.geoid == Place.geoid)
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .join(Unit, Observation.unit_id == Unit.id)
    .outerjoin(DimensionType, Observation.dimension_type_id == DimensionType.id)
    .outerjoin(DimensionUnit, Observation.dimension_unit_id == DimensionUnit.id)
)

# --- 5. usda_survey_view ---
# V1: original view using UsdaCommodity.name (see USDA_CENSUS_VIEW_V1 note above)
USDA_SURVEY_VIEW_V1 = (
    select(
        Observation.id,
        UsdaCommodity.name.label("usda_crop"),
        Place.geoid,
        func.lower(Parameter.name).label("parameter"),
        Observation.value,
        func.lower(Unit.name).label("unit"),
        func.lower(DimensionType.name).label("dimension"),
        Observation.dimension_value,
        func.lower(DimensionUnit.name).label("dimension_unit"),
    )
    .join(
        UsdaSurveyRecord,
        (Observation.record_id == cast(UsdaSurveyRecord.id, String))
        & (Observation.record_type == "usda_survey_record"),
    )
    .join(UsdaCommodity, UsdaSurveyRecord.commodity_code == UsdaCommodity.id)
    .join(Place, UsdaSurveyRecord.geoid == Place.geoid)
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .join(Unit, Observation.unit_id == Unit.id)
    .outerjoin(DimensionType, Observation.dimension_type_id == DimensionType.id)
    .outerjoin(DimensionUnit, Observation.dimension_unit_id == DimensionUnit.id)
)

# Mirrors usda_census_view with UsdaSurveyRecord
USDA_SURVEY_VIEW = (
    select(
        Observation.id,
        func.lower(UsdaCommodity.api_name).label("usda_crop"),
        Place.geoid,
        func.lower(Parameter.name).label("parameter"),
        Observation.value,
        func.lower(Unit.name).label("unit"),
        func.lower(DimensionType.name).label("dimension"),
        Observation.dimension_value,
        func.lower(DimensionUnit.name).label("dimension_unit"),
        UsdaCommodity.id.label("commodity_id"),
        UsdaSurveyRecord.id.label("source_record_id"),
        UsdaSurveyRecord.year.label("record_year"),
        UsdaSurveyRecord.survey_program_id,
        UsdaSurveyRecord.survey_period,
        UsdaSurveyRecord.reference_month,
        UsdaSurveyRecord.seasonal_flag,
    )
    .join(
        UsdaSurveyRecord,
        (Observation.record_id == cast(UsdaSurveyRecord.id, String))
        & (Observation.record_type == "usda_survey_record"),
    )
    .join(UsdaCommodity, UsdaSurveyRecord.commodity_code == UsdaCommodity.id)
    .join(Place, UsdaSurveyRecord.geoid == Place.geoid)
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .join(Unit, Observation.unit_id == Unit.id)
    .outerjoin(DimensionType, Observation.dimension_type_id == DimensionType.id)
    .outerjoin(DimensionUnit, Observation.dimension_unit_id == DimensionUnit.id)
)

# --- 6. usda_resource_commodity_view ---
# Lightweight view: maps each resource name to its USDA commodity ID.
# Used by discovery endpoints to list queryable resources without service-layer joins.
# A commodity may map to multiple resources; this view preserves all mappings.
USDA_RESOURCE_COMMODITY_VIEW = (
    select(
        Resource.name.label("resource"),
        ResourceUsdaCommodityMap.usda_commodity_id.label("commodity_id"),
    )
    .join(ResourceUsdaCommodityMap, ResourceUsdaCommodityMap.resource_id == Resource.id)
    .where(
        ResourceUsdaCommodityMap.usda_commodity_id.is_not(None),
        Resource.name.is_not(None),
    )
)

# --- 7. billion_ton_tileset_view ---
BILLION_TON_TILESET_VIEW = (
    select(
        BillionTon2023Record.id,
        Resource.name.label("resource"),
        func.lower(Place.county_name).label("county"),
        literal("parameter").label("parameter"),
        cast(BillionTon2023Record.production, Float).label("value"),
        func.lower(Unit.name).label("unit"),
        BillionTon2023Record.etl_run_id.label("tileset_id"),
    )
    .join(Resource, BillionTon2023Record.resource_id == Resource.id)
    .join(Place, BillionTon2023Record.geoid == Place.geoid)
    .join(Unit, BillionTon2023Record.production_unit_id == Unit.id)
)

# --- 8. analysis_average_view --- (Refactored to SQLAlchemy select)
# Previously this was a raw SQL string because it aggregates analysis_data_view.
# Now we can define it using Core select() over the ANALYSIS_DATA_VIEW expression.
ANALYSIS_AVERAGE_VIEW = (
    select(
        ANALYSIS_DATA_VIEW.c.resource,
        ANALYSIS_DATA_VIEW.c.geoid,
        ANALYSIS_DATA_VIEW.c.parameter,
        func.avg(ANALYSIS_DATA_VIEW.c.value).label("average_value"),
        func.stddev(ANALYSIS_DATA_VIEW.c.value).label("standard_deviation"),
        ANALYSIS_DATA_VIEW.c.unit,
        func.count().label("observation_count"),
    )
    .group_by(
        ANALYSIS_DATA_VIEW.c.resource,
        ANALYSIS_DATA_VIEW.c.geoid,
        ANALYSIS_DATA_VIEW.c.parameter,
        ANALYSIS_DATA_VIEW.c.unit,
    )
)

# Ordered list for creation (respects inter-view dependencies).
# USDA views use the V1 definitions (UsdaCommodity.name) because this list is
# used by the initial migration (9c5c72c6d059), before api_name is added in
# a085cd4a462e. Migration b6aa2fc6cd42 updates them to use api_name directly
# via USDA_CENSUS_VIEW / USDA_SURVEY_VIEW.
VIEW_DEFINITIONS = [
    ("landiq_record_view", LANDIQ_RECORD_VIEW),
    ("landiq_tileset_view", LANDIQ_TILESET_VIEW),
    ("analysis_data_view", ANALYSIS_DATA_VIEW),
    ("usda_census_view", USDA_CENSUS_VIEW_V1),
    ("usda_survey_view", USDA_SURVEY_VIEW_V1),
    ("billion_ton_tileset_view", BILLION_TON_TILESET_VIEW),
    # analysis_average_view is last (depends on analysis_data_view)
    ("analysis_average_view", ANALYSIS_AVERAGE_VIEW),
]

# Views requiring GIST spatial indexes
SPATIAL_VIEW_INDEXES = [
    ("idx_landiq_record_view_geom", "landiq_record_view", "geom"),
    ("idx_landiq_tileset_view_geom", "landiq_tileset_view", "geom"),
]


def refresh_all_views(engine, log_summary=False):
    """Refresh all materialized views in dependency order.

    Args:
        engine: SQLAlchemy engine instance connected to the database.
        log_summary: If True, print each view's row count before and after
            refresh via log_filter_summary() - visibility into how much a
            refresh (and the filters behind it) changed a view's size.
            Defaults to False to keep routine refreshes quiet.

    Example:
        from ca_biositing.datamodels.database import get_engine
        from ca_biositing.datamodels.views import refresh_all_views

        engine = get_engine()
        refresh_all_views(engine, log_summary=True)
    """
    with engine.connect() as conn:
        # 1. Refresh ca_biositing schema views
        for view_name, _ in VIEW_DEFINITIONS:
            before_count = None
            if log_summary:
                before_count = conn.execute(text(f"SELECT COUNT(*) FROM {VIEW_SCHEMA}.{view_name}")).scalar()
            conn.execute(text(f"REFRESH MATERIALIZED VIEW {VIEW_SCHEMA}.{view_name}"))
            if log_summary:
                after_count = conn.execute(text(f"SELECT COUNT(*) FROM {VIEW_SCHEMA}.{view_name}")).scalar()
                log_filter_summary(f"{VIEW_SCHEMA}.{view_name}", before_count, after_count)
        conn.execute(text(f"REFRESH MATERIALIZED VIEW {VIEW_SCHEMA}.usda_resource_commodity_view"))

        # 2. Refresh all data_portal schema views dynamically so new mat views
        # are automatically picked up without updating this list.
        data_portal_views = conn.execute(
            text(
                """
                SELECT matviewname
                FROM pg_matviews
                WHERE schemaname = 'data_portal'
                ORDER BY matviewname
                """
            )
        ).scalars().all()

        for view_name in data_portal_views:
            before_count = None
            if log_summary:
                before_count = conn.execute(text(f"SELECT COUNT(*) FROM data_portal.{view_name}")).scalar()
            conn.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY data_portal.{view_name}"))
            if log_summary:
                after_count = conn.execute(text(f"SELECT COUNT(*) FROM data_portal.{view_name}")).scalar()
                log_filter_summary(f"data_portal.{view_name}", before_count, after_count)

        # 3. Refresh biocirv_public schema views.
        from ca_biositing.datamodels.biocirv_public_views import (
            BIOCIRV_PUBLIC_GEOSPATIAL_VIEW_NAMES,
            BIOCIRV_PUBLIC_SCHEMA,
            BIOCIRV_PUBLIC_VIEW_NAMES,
        )

        for view_name in (*BIOCIRV_PUBLIC_VIEW_NAMES, *BIOCIRV_PUBLIC_GEOSPATIAL_VIEW_NAMES):
            before_count = conn.execute(
                text(f"SELECT COUNT(*) FROM {BIOCIRV_PUBLIC_SCHEMA}.{view_name}")
            ).scalar()
            conn.execute(
                text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {BIOCIRV_PUBLIC_SCHEMA}.{view_name}")
            )
            after_count = conn.execute(
                text(f"SELECT COUNT(*) FROM {BIOCIRV_PUBLIC_SCHEMA}.{view_name}")
            ).scalar()
            if before_count and before_count > 0 and after_count == 0:
                print(
                    f"[WARNING] {BIOCIRV_PUBLIC_SCHEMA}.{view_name} dropped from "
                    f"{before_count} to 0 rows — check MAX_ETL_LOAD_DATE and QC filters!"
                )
            if log_summary:
                log_filter_summary(f"{BIOCIRV_PUBLIC_SCHEMA}.{view_name}", before_count, after_count)

        conn.commit()
