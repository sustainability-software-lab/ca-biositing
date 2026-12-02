"""
Shared subqueries and helper expressions for data portal materialized views.

This module contains reusable SQLAlchemy expressions that are imported by
multiple view definitions.

It is also the single, auditable gatekeeper for data-quality filtering
(issues #476, #480): every blacklist/whitelist dimension a record can be
excluded on - resource, primary product, experiment, replicate, provider,
production date, QC status, and physically-impossible-value checks - is
defined in a labeled section below, even where a dimension currently has no
active exclusions. To add a new exclusion, edit the relevant constant here
and run `pixi run compile-mv-fixes` (see the package README's
"Data-Quality Filters" section for the full workflow); do not reintroduce
inline filter literals in individual view modules.
"""

from datetime import date, datetime
from sqlalchemy import select, func, case, literal, and_, or_, cast, Float, String, Integer, ARRAY, text
from sqlalchemy.dialects.postgresql import array as pg_array
from sqlalchemy.sql import expression
from ca_biositing.datamodels.models.experiment_equipment.experiment import Experiment
from ca_biositing.datamodels.models.general_analysis.observation import Observation
from ca_biositing.datamodels.models.methods_parameters_units.parameter import Parameter
from ca_biositing.datamodels.models.methods_parameters_units.unit import Unit
from ca_biositing.datamodels.models.aim1_records.compositional_record import CompositionalRecord
from ca_biositing.datamodels.models.aim1_records.proximate_record import ProximateRecord
from ca_biositing.datamodels.models.aim1_records.ultimate_record import UltimateRecord
from ca_biositing.datamodels.models.aim1_records.xrf_record import XrfRecord
from ca_biositing.datamodels.models.aim1_records.icp_record import IcpRecord
from ca_biositing.datamodels.models.aim1_records.calorimetry_record import CalorimetryRecord
from ca_biositing.datamodels.models.aim1_records.xrd_record import XrdRecord
from ca_biositing.datamodels.models.aim1_records.ftnir_record import FtnirRecord
from ca_biositing.datamodels.models.aim2_records.fermentation_record import FermentationRecord
from ca_biositing.datamodels.models.aim2_records.gasification_record import GasificationRecord
from ca_biositing.datamodels.models.aim2_records.pretreatment_record import PretreatmentRecord

# =============================================================================
# RESOURCE-LEVEL FILTERS
# =============================================================================
# Resources excluded from all data portal / analysis views. Each entry is
# annotated with when and why it was added, pulled from git history where
# available (see issues #396, #409, #422, PR #431).
EXCLUDED_RESOURCES = [
    "sargassum",  # excluded 2026-05: original placeholder exclusion, rationale undocumented
    "#n/a",  # excluded 2026-05: original placeholder exclusion, rationale undocumented
    "n/a",  # excluded 2026-11: placeholder / missing resource variant
    "",  # excluded 2026-11: blank resource name
    "lab media",  # excluded 2026-05: original placeholder exclusion, rationale undocumented
    "alfalfa",  # excluded 2026-06: see issue #409, removed for testing purposes pending Y3 blends review
    "almond hulls and shells mix",  # excluded 2026-06: see issue #409
    "almond shells and hulls mix",  # excluded 2026-06: see issue #409 (added as a follow-up naming variant, PR #422)
    "almond woodchips",  # excluded 2026-06: see issue #409
]

# Anatomical/processing substreams excluded from additive regional volume
# totals in mv_biomass_volume_estimate to prevent double-counting against their
# parent whole stream (see issue #507). Kept out of EXCLUDED_RESOURCES so
# analytical/compositional data for these substreams remains visible in
# mv_biomass_composition and mv_biomass_search.
EXCLUDED_VOLUME_SUBSTREAMS = [
    "corn stover cobs",
    "corn stover husks",
    "corn stover stalks",
]

# =============================================================================
# PRIMARY PRODUCT / PRIMARY AG PRODUCT FILTERS
# =============================================================================
# No primary ag products are excluded today. Placeholder so a future
# exclusion at this dimension has an obvious, pre-established place to go.
EXCLUDED_PRIMARY_AG_PRODUCTS = []

# =============================================================================
# EXPERIMENT-LEVEL FILTERS
# =============================================================================
# Experiments excluded from all data portal / analysis / public views.
EXCLUDED_EXPERIMENTS = [
    "icp27kh",  # excluded 2026-12: ICP-OES batch produced after 2025-09-04 (ucd_anlab_26f046_20250905)
]


def get_experiment_filter(experiment_model):
    """Filter to exclude problematic experiments (case-insensitive, preserves NULLs)."""
    return or_(
        experiment_model.id.is_(None),
        func.lower(func.trim(experiment_model.name)).not_in(EXCLUDED_EXPERIMENTS),
    )


# =============================================================================
# REPLICATE-LEVEL & PRECISION (RSD) FILTERS
# =============================================================================
# technical_replicate_no / technical_replicate_total are not currently used
# for direct row blacklisting anywhere in the codebase (placeholder below).
# Note: replicate-set RSD counts `n = COUNT(value)` from loaded observations;
# reconciling `n` against `technical_replicate_total` metadata is tracked as a
# separate QC signal.
EXCLUDED_REPLICATES = []

# Global replicate-set precision threshold: exclude replicate sets with
# n >= 2, |mean| > RSD_ZERO_MEAN_EPSILON, and sample RSD > MAX_REPLICATE_RSD_PERCENT.
# Singletons (n = 1) and zero-mean groups are retained.
MAX_REPLICATE_RSD_PERCENT = 20.0
RSD_ZERO_MEAN_EPSILON = 1e-12

# Trace concentration floor exemption: applied ONLY to ICP and XRF observations
# in ppm-like units with |mean| < RSD_TRACE_FLOOR_PPM. Percent-unit branch is
# omitted because get_icp_filter enforces unit = 'ppm' and 100% of ICP/XRF
# observations are reported in ppm.
RSD_TRACE_FLOOR_ANALYSIS_TYPES = (
    "icp",
    "icp analysis",
    "icp_analysis",
    "icp-oes",
    "icp-ms",
    "xrf",
    "xrf analysis",
    "xrf_analysis",
)
RSD_TRACE_FLOOR_PPM = 100.0
RSD_PPM_UNITS = ("ppm", "mg/kg", "ug/g", "µg/g")

# Linked-parameter cascade groups for proximate and compositional panels:
# - Proximate: moisture / total solids failure drops all proximate parameters
#   for that (resource_id, prepared_sample_id, experiment_id) panel; ash /
#   ash solids / volatile solids / fixed carbon failure drops only the
#   furnace-derived subset while preserving moisture and total solids.
# - Compositional: glucan <-> glucose and xylan <-> xylose are linked pairs;
#   lignin is independent.
PROXIMATE_ANALYSIS_TYPES = (
    "proximate",
    "proximate analysis",
    "proximate_analysis",
    "proximate_record",
)
COMPOSITIONAL_ANALYSIS_TYPES = (
    "compositional",
    "compositional analysis",
    "compositional_analysis",
    "compositional_record",
)
PROXIMATE_ROOT_PARAMETERS = ("moisture", "total solids")
PROXIMATE_FURNACE_PARAMETERS = ("ash", "ash solids", "volatile solids", "fixed carbon")
COMPOSITIONAL_GLUCAN_PARAMETERS = ("glucan", "glucose")
COMPOSITIONAL_XYLAN_PARAMETERS = ("xylan", "xylose")


def normalize_parameter_name_expr(parameter_name_col, map_ash_to_ash_solids=False):
    """Normalize parameter names across analytical views.

    Coalesces 'lignin+' (and whitespace variants) into 'lignin' everywhere.
    Optionally maps 'ash' to 'ash solids' for views that use that convention.
    """
    norm_lower = func.lower(func.trim(parameter_name_col))
    branches = [
        (norm_lower.in_(["lignin+", "lignin +"]), literal("lignin")),
    ]
    if map_ash_to_ash_solids:
        branches.append((norm_lower == "ash", literal("ash solids")))
    return case(*branches, else_=parameter_name_col)

# =============================================================================
# PROVIDER-LEVEL FILTERS
# =============================================================================
# Providers excluded from all data portal / analysis views.
EXCLUDED_PROVIDERS = [
    "jaguar",  # excluded 2026-09: see issue #472/PR #472, unreliable provider data
]

# =============================================================================
# DATE-LEVEL FILTERS
# =============================================================================
# Centralizes the year cutoff duplicated as a magic number in
# mv_usda_county_production.py (year >= 2017) and mv_biomass_volume_estimate.py
# (data_year >= 2017). Not yet wired into those call sites (Phase 3).
MIN_PRODUCTION_DATA_YEAR = 2017


def get_min_year_filter(year_col):
    """Filter to exclude production records before MIN_PRODUCTION_DATA_YEAR."""
    return year_col >= MIN_PRODUCTION_DATA_YEAR


# Explicit ETL load-time cutoff stopgap (tracked in issue #566).
# NOTE: Analytical record `created_at` currently stores ETL load time (`now`)
# rather than the Google Sheet analysis date (pending ETL transform updates).
# Adjust this date forward before it arrives, or replace with an analysis-date
# / QC-batch filter once #566 populates the sheet date.
MAX_ETL_LOAD_DATE = date(2026, 12, 31)
_MAX_ETL_LOAD_DATETIME = datetime(
    MAX_ETL_LOAD_DATE.year,
    MAX_ETL_LOAD_DATE.month,
    MAX_ETL_LOAD_DATE.day,
    23,
    59,
    59,
    999999,
)


def get_etl_load_date_filter(created_at_col):
    """Filter to exclude analytical records with ETL load `created_at` after MAX_ETL_LOAD_DATE."""
    return or_(
        created_at_col.is_(None),
        created_at_col <= _MAX_ETL_LOAD_DATETIME,
    )


# =============================================================================
# QC STATUS GATEKEEPER
# =============================================================================
# Formal name for the existing qc_pass != "fail" check repeated across views.
# qc_pass remains a free-text string column (no enum migration) per the
# refactor's decisions, but every view can now go through one function
# instead of repeating the comparison. Not yet wired into call sites
# (Phase 2/3); resource_analysis_map below still inlines the check for now.
EXCLUDED_QC_STATUSES = ["fail"]


def get_qc_status_filter(qc_pass_col):
    """Filter to exclude records whose qc_pass status is in EXCLUDED_QC_STATUSES."""
    return qc_pass_col.notin_(EXCLUDED_QC_STATUSES)


# =============================================================================
# PHYSICALLY IMPOSSIBLE / CROSS-FIELD VALUE CHECKS  (issue #476)
# =============================================================================
# Named constants replacing magic numbers scattered across views.py and
# mv_biomass_composition.py. Not yet wired into those call sites (Phase 2/3).
PROXIMATE_SUM_MIN, PROXIMATE_SUM_MAX = 95, 105
COMPOSITIONAL_SUM_MIN, COMPOSITIONAL_SUM_MAX = 40, 105
ICP_MAX_PPM = 500_000
ULTIMATE_MAX_PERCENT = 100

# Allowed parameters for Ultimate Analysis
ULTIMATE_PARAMETERS = ["carbon", "nitrogen", "oxygen", "sulfur", "hydrogen"]

# Subquery for analytical averages (moisture, ash, lignin, sugar)
# Sugar = glucose + xylose
# QC: filtered to exclude "fail" - only include observations from analytical records that are not marked as failed
# NOTE: This subquery filters observation records based on their parent record's QC status
# via the resource_analysis_map which already filters by qc_pass != "fail"
analysis_metrics = select(
    Observation.record_id,
    Observation.record_type,
    normalize_parameter_name_expr(Parameter.name, map_ash_to_ash_solids=True).label("parameter"),
    Observation.value
).join(Parameter, Observation.parameter_id == Parameter.id)\
 .where(Observation.record_type.in_([
     "compositional analysis", "proximate analysis", "ultimate analysis",
     "xrf analysis", "icp analysis", "calorimetry analysis",
     "xrd analysis", "ftnir analysis", "pretreatment",
     "gasification", "fermentation"
 ])).subquery()

# Map record_id to resource_id across all analytical types
# QC: filtered via get_qc_status_filter(), get_etl_load_date_filter(), and get_experiment_filter()
def _resource_analysis_branch(model, type_label):
    return (
        select(model.resource_id, model.record_id, literal(type_label).label("type"))
        .outerjoin(Experiment, model.experiment_id == Experiment.id)
        .where(
            get_qc_status_filter(model.qc_pass),
            get_etl_load_date_filter(model.created_at),
            get_experiment_filter(Experiment),
        )
    )


resource_analysis_map = _resource_analysis_branch(CompositionalRecord, "compositional analysis").union_all(
    _resource_analysis_branch(ProximateRecord, "proximate analysis"),
    _resource_analysis_branch(UltimateRecord, "ultimate analysis"),
    _resource_analysis_branch(XrfRecord, "xrf analysis"),
    _resource_analysis_branch(IcpRecord, "icp analysis"),
    _resource_analysis_branch(CalorimetryRecord, "calorimetry analysis"),
    _resource_analysis_branch(XrdRecord, "xrd analysis"),
    _resource_analysis_branch(FtnirRecord, "ftnir analysis"),
    _resource_analysis_branch(FermentationRecord, "fermentation"),
    _resource_analysis_branch(GasificationRecord, "gasification"),
    _resource_analysis_branch(PretreatmentRecord, "pretreatment"),
).subquery()

# Direct expressions for carbon, hydrogen, nitrogen averages
carbon_avg_expr = func.avg(case((
    and_(
        resource_analysis_map.c.type == "ultimate analysis",
        func.lower(analysis_metrics.c.parameter) == "carbon"
    ),
    analysis_metrics.c.value
)))

hydrogen_avg_expr = func.avg(case((
    and_(
        resource_analysis_map.c.type == "ultimate analysis",
        func.lower(analysis_metrics.c.parameter) == "hydrogen"
    ),
    analysis_metrics.c.value
)))

nitrogen_avg_expr = func.avg(case((
    and_(
        resource_analysis_map.c.type == "ultimate analysis",
        func.lower(analysis_metrics.c.parameter) == "nitrogen"
    ),
    analysis_metrics.c.value
)))

cn_ratio_expr = case(
    (
        and_(
            carbon_avg_expr.is_not(None),
            nitrogen_avg_expr.is_not(None),
            nitrogen_avg_expr != 0
        ),
        carbon_avg_expr / nitrogen_avg_expr
    ),
    else_=None
)

# Helper functions for expressions that need to be created dynamically
def get_carbon_avg_expr():
    """Expression for average carbon percentage from ultimate analysis."""
    return carbon_avg_expr

def get_hydrogen_avg_expr():
    """Expression for average hydrogen percentage from ultimate analysis."""
    return hydrogen_avg_expr

def get_nitrogen_avg_expr():
    """Expression for average nitrogen percentage from ultimate analysis."""
    return nitrogen_avg_expr

def get_cn_ratio_expr():
    """Expression for carbon-to-nitrogen ratio."""
    return cn_ratio_expr


def get_resource_filter(resource_model):
    """Filter to exclude problematic, null, or blank resources."""
    return and_(
        resource_model.name.is_not(None),
        func.trim(resource_model.name) != "",
        func.lower(func.trim(resource_model.name)).not_in(EXCLUDED_RESOURCES),
    )


def get_volume_resource_filter(resource_model):
    """Filter out excluded resources and additive-double-counting substreams."""
    return and_(
        get_resource_filter(resource_model),
        func.lower(func.trim(resource_model.name)).not_in(EXCLUDED_VOLUME_SUBSTREAMS),
    )


# =============================================================================
# PORTAL STATUS CLASSIFICATION
# =============================================================================
# Controls `portal_status` in `data_portal.mv_biomass_search`.
FULL_PORTAL_RESOURCES = [
    "almond shells",
    "almond hulls",
    "almond branches",
    "grape pomace",
    "grape stem",
    "walnut shells",
    "walnut tree sticks",
]
DEFAULT_PORTAL_STATUS = "no profile"


def get_portal_status_expr(resource_name_col):
    """Return SQLAlchemy CASE expression mapping resource name to portal_status."""
    return case(
        (
            func.lower(func.trim(resource_name_col)).in_(FULL_PORTAL_RESOURCES),
            literal("full"),
        ),
        else_=literal(DEFAULT_PORTAL_STATUS),
    )


def get_provider_filter(provider_model):
    """Filter to exclude problematic providers."""
    return or_(
        provider_model.id.is_(None),
        func.lower(provider_model.codename).not_in(EXCLUDED_PROVIDERS)
    )


def get_ultimate_filter(analysis_type_col, parameter_name_col, value_col=None):
    """Filter for ultimate analysis parameters.

    Checks if parameter is in the whitelist and optionally if value <= 100.
    """
    filters = [
        or_(
            analysis_type_col.notin_(["ultimate", "ultimate analysis", "ultimate_analysis"]),
            func.lower(parameter_name_col).in_(ULTIMATE_PARAMETERS)
        )
    ]
    if value_col is not None:
        filters.append(
            or_(
                analysis_type_col.notin_(["ultimate", "ultimate analysis", "ultimate_analysis"]),
                value_col <= ULTIMATE_MAX_PERCENT
            )
        )
    return and_(*filters)


def get_icp_filter(analysis_type_col, unit_name_col, value_col=None):
    """Filter for ICP analysis units.

    Checks if the unit is ppm and optionally if value <= ICP_MAX_PPM (issue
    #476: the physically-impossible-value cap already applied in
    mv_biomass_composition.py but missing from views.py's ANALYSIS_DATA_VIEW).
    """
    filters = [
        or_(
            analysis_type_col.notin_(["icp", "icp analysis", "icp_analysis", "icp-oes", "icp-ms"]),
            func.lower(unit_name_col) == "ppm"
        )
    ]
    if value_col is not None:
        filters.append(
            or_(
                analysis_type_col.notin_(["icp", "icp analysis", "icp_analysis", "icp-oes", "icp-ms"]),
                value_col <= ICP_MAX_PPM
            )
        )
    return and_(*filters)


def get_sum_constraints_subquery(measurements_subquery):
    """Calculate proximate and compositional sums per experiment for QC filtering.

    Args:
        measurements_subquery: A subquery containing at least:
            - resource_id
            - experiment_id
            - analysis_type
            - parameter_name
            - value
    """
    return select(
        measurements_subquery.c.resource_id,
        measurements_subquery.c.experiment_id,
        measurements_subquery.c.analysis_type,
        (
            func.coalesce(
                func.avg(case((measurements_subquery.c.parameter_name == "moisture", measurements_subquery.c.value))), 0
            )
            + func.coalesce(
                func.avg(case((measurements_subquery.c.parameter_name == "ash solids", measurements_subquery.c.value))), 0
            )
            + func.coalesce(
                func.avg(
                    case((measurements_subquery.c.parameter_name == "volatile solids", measurements_subquery.c.value))
                ),
                100
                - func.coalesce(
                    func.avg(
                        case((measurements_subquery.c.parameter_name == "fixed carbon", measurements_subquery.c.value))
                    ),
                    0,
                ),
            )
        ).label("proximate_sum"),
        (
            func.coalesce(
                func.avg(case((measurements_subquery.c.parameter_name == "glucan", measurements_subquery.c.value))), 0
            )
            + func.coalesce(
                func.avg(case((measurements_subquery.c.parameter_name == "xylan", measurements_subquery.c.value))), 0
            )
            + func.coalesce(
                func.avg(
                    case(
                        (
                            func.lower(func.trim(measurements_subquery.c.parameter_name)).in_(
                                ["lignin", "lignin+", "lignin +"]
                            ),
                            measurements_subquery.c.value,
                        )
                    )
                ),
                0,
            )
        ).label("compositional_sum"),
    ).group_by(
        measurements_subquery.c.resource_id,
        measurements_subquery.c.experiment_id,
        measurements_subquery.c.analysis_type,
    ).subquery()


def get_replicate_rsd_fail_expr(n_col, mean_col, stddev_col, analysis_type_col, unit_col):
    """Return a SQLAlchemy CASE expression evaluating to 1 if a replicate group fails RSD, else 0.

    Structural guards prevent PostgreSQL NUMERIC division-by-zero (CASE + NULLIF
    before division) and SQL 3-valued NULL traps on singletons (n < 2) or NULL units.
    """
    norm_atype = func.lower(func.trim(func.coalesce(analysis_type_col, literal(""))))
    norm_unit = func.lower(func.trim(func.coalesce(unit_col, literal(""))))
    abs_mean = func.abs(mean_col)

    is_trace_exempt = and_(
        norm_atype.in_(RSD_TRACE_FLOOR_ANALYSIS_TYPES),
        norm_unit.in_(RSD_PPM_UNITS),
        abs_mean < RSD_TRACE_FLOOR_PPM,
    )

    rsd_pct = (cast(stddev_col, Float) / func.nullif(cast(abs_mean, Float), 0.0, type_=Float)) * 100.0

    return case(
        (
            or_(
                n_col < 2,
                stddev_col.is_(None),
                mean_col.is_(None),
                abs_mean <= RSD_ZERO_MEAN_EPSILON,
            ),
            literal(0),
        ),
        (is_trace_exempt, literal(0)),
        (rsd_pct > MAX_REPLICATE_RSD_PERCENT, literal(1)),
        else_=literal(0),
    )


def get_replicate_rsd_stats_subquery(
    measurements_subquery,
    group_col_names,
    analysis_type_col_name="analysis_type",
    unit_col_name="unit",
    value_col_name="value",
    subquery_name=None,
    use_cte=False,
):
    """Compute per-replicate-group sample RSD pass/fail flag (`rsd_fail` in {0, 1}).

    Uses `func.stddev(...)` (PostgreSQL `STDDEV_SAMP`, SQLite test UDF `stddev`).
    Set `use_cte=True` to emit a `WITH` CTE instead of an inline subquery, avoiding
    repeated scans and SQL bloat when referenced multiple times.

    Invariant: this query must remain an unfiltered `GROUP BY` over `measurements_subquery`
    (no `WHERE` clause) so every base row matches a stats group when joined with
    `outerjoin` + `coalesce(rsd_fail, 0) == 0`.
    """
    group_cols = [getattr(measurements_subquery.c, name) for name in group_col_names]
    value_col = getattr(measurements_subquery.c, value_col_name)
    analysis_type_col = (
        getattr(measurements_subquery.c, analysis_type_col_name)
        if analysis_type_col_name in measurements_subquery.c
        else literal(analysis_type_col_name)
    )
    unit_col = getattr(measurements_subquery.c, unit_col_name)

    extra_group_cols = []
    if analysis_type_col_name in measurements_subquery.c and analysis_type_col_name not in group_col_names:
        extra_group_cols.append(analysis_type_col)
    if unit_col_name in measurements_subquery.c and unit_col_name not in group_col_names:
        extra_group_cols.append(unit_col)

    stmt = (
        select(
            *group_cols,
            get_replicate_rsd_fail_expr(
                func.count(value_col),
                func.avg(value_col),
                func.stddev(value_col),
                analysis_type_col,
                unit_col,
            ).label("rsd_fail"),
        )
        .group_by(*group_cols, *extra_group_cols)
    )
    if use_cte:
        return stmt.cte(subquery_name) if subquery_name else stmt.cte()
    return stmt.subquery(subquery_name) if subquery_name else stmt.subquery()


def get_linked_parameter_rsd_cascade_subquery(
    rsd_stats_subquery,
    panel_col_names=("resource_id", "prepared_sample_id", "experiment_id", "analysis_type"),
    analysis_type_col_name="analysis_type",
    parameter_col_name="parameter_name",
    subquery_name=None,
    use_cte=False,
):
    """Compute panel-level linked-parameter RSD cascade flags for proximate & compositional.

    Flags (each in {0, 1}):
    - `prox_root_fail`: moisture or total solids failed RSD -> drop all proximate params
    - `prox_furnace_fail`: ash / ash solids / volatile solids / fixed carbon failed RSD
      -> drop furnace-derived subset only (preserving moisture & total solids)
    - `comp_glucan_fail`: glucan or glucose failed RSD -> drop both glucan & glucose
    - `comp_xylan_fail`: xylan or xylose failed RSD -> drop both xylan & xylose
    """
    panel_cols = [getattr(rsd_stats_subquery.c, name) for name in panel_col_names]
    atype_norm = func.lower(func.trim(func.coalesce(getattr(rsd_stats_subquery.c, analysis_type_col_name), literal(""))))
    param_norm = func.lower(func.trim(func.coalesce(getattr(rsd_stats_subquery.c, parameter_col_name), literal(""))))
    rsd_fail_col = rsd_stats_subquery.c.rsd_fail

    stmt = (
        select(
            *panel_cols,
            func.max(
                case(
                    (
                        and_(
                            atype_norm.in_(PROXIMATE_ANALYSIS_TYPES),
                            param_norm.in_(PROXIMATE_ROOT_PARAMETERS),
                        ),
                        rsd_fail_col,
                    ),
                    else_=literal(0),
                )
            ).label("prox_root_fail"),
            func.max(
                case(
                    (
                        and_(
                            atype_norm.in_(PROXIMATE_ANALYSIS_TYPES),
                            param_norm.in_(PROXIMATE_FURNACE_PARAMETERS),
                        ),
                        rsd_fail_col,
                    ),
                    else_=literal(0),
                )
            ).label("prox_furnace_fail"),
            func.max(
                case(
                    (
                        and_(
                            atype_norm.in_(COMPOSITIONAL_ANALYSIS_TYPES),
                            param_norm.in_(COMPOSITIONAL_GLUCAN_PARAMETERS),
                        ),
                        rsd_fail_col,
                    ),
                    else_=literal(0),
                )
            ).label("comp_glucan_fail"),
            func.max(
                case(
                    (
                        and_(
                            atype_norm.in_(COMPOSITIONAL_ANALYSIS_TYPES),
                            param_norm.in_(COMPOSITIONAL_XYLAN_PARAMETERS),
                        ),
                        rsd_fail_col,
                    ),
                    else_=literal(0),
                )
            ).label("comp_xylan_fail"),
        )
        .group_by(*panel_cols)
    )
    if use_cte:
        return stmt.cte(subquery_name) if subquery_name else stmt.cte()
    return stmt.subquery(subquery_name) if subquery_name else stmt.subquery()


def get_linked_parameter_rsd_pass_clause(analysis_type_col, parameter_col, cascade_subquery):
    """Return SQLAlchemy predicate enforcing linked-parameter proximate/compositional RSD cascades."""
    atype_norm = func.lower(func.trim(func.coalesce(analysis_type_col, literal(""))))
    param_norm = func.lower(func.trim(func.coalesce(parameter_col, literal(""))))

    return and_(
        or_(
            atype_norm.notin_(PROXIMATE_ANALYSIS_TYPES),
            func.coalesce(cascade_subquery.c.prox_root_fail, 0) == 0,
        ),
        or_(
            atype_norm.notin_(PROXIMATE_ANALYSIS_TYPES),
            param_norm.notin_(PROXIMATE_FURNACE_PARAMETERS),
            func.coalesce(cascade_subquery.c.prox_furnace_fail, 0) == 0,
        ),
        or_(
            atype_norm.notin_(COMPOSITIONAL_ANALYSIS_TYPES),
            param_norm.notin_(COMPOSITIONAL_GLUCAN_PARAMETERS),
            func.coalesce(cascade_subquery.c.comp_glucan_fail, 0) == 0,
        ),
        or_(
            atype_norm.notin_(COMPOSITIONAL_ANALYSIS_TYPES),
            param_norm.notin_(COMPOSITIONAL_XYLAN_PARAMETERS),
            func.coalesce(cascade_subquery.c.comp_xylan_fail, 0) == 0,
        ),
    )


# =============================================================================
# DROP VISIBILITY (issues #475, #477, #478 touch-points)
# =============================================================================
# Lightweight logging helper so callers (e.g. refresh_all_views) can report
# how many rows a named filter dimension removed, without building a new
# logging subsystem. This does not change filter behavior; it only makes
# existing drops visible, addressing the "silent data drops aren't logged"
# half of issue #478 for the view layer. The broader ETL-side logging gap
# in #478 is out of scope for this refactor.
def log_filter_summary(label, before_count, after_count):
    """Print how many rows a named filter dimension removed.

    Args:
        label: Human-readable name of the filter dimension (e.g. "resource blacklist").
        before_count: Row count before this filter was applied.
        after_count: Row count after this filter was applied.
    """
    removed = before_count - after_count
    pct = (removed / before_count * 100) if before_count else 0
    print(f"[filter] {label}: {before_count} -> {after_count} (removed {removed}, {pct:.1f}%)")
