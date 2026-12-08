"""
mv_biomass_composition.py

Compositional analysis data aggregated across different analysis types
(compositional, proximate, ultimate, xrf, icp, calorimetry, xrd, ftnir, pretreatment).

Grouped by resource_id, analysis_type, parameter_name, unit, and geoid from field sample.

QC: filtered to pass only - only includes observations from records with qc_pass = "pass"

Required index:
    CREATE UNIQUE INDEX idx_mv_biomass_composition_id ON data_portal.mv_biomass_composition (id)
"""

from sqlalchemy import select, func, union_all, literal, case, and_, or_, cast
from sqlalchemy.types import Integer, Numeric, String
from ca_biositing.datamodels.data_portal_views.common import (
    get_resource_filter,
    get_ultimate_filter,
    get_icp_filter,
    get_provider_filter,
    get_experiment_filter,
    get_qc_status_filter,
    get_etl_load_date_filter,
    get_replicate_rsd_stats_subquery,
    get_linked_parameter_rsd_cascade_subquery,
    get_linked_parameter_rsd_pass_clause,
    normalize_parameter_name_expr,
    PROXIMATE_SUM_MIN,
    PROXIMATE_SUM_MAX,
    COMPOSITIONAL_SUM_MIN,
    COMPOSITIONAL_SUM_MAX,
    ICP_MAX_PPM,
)
from ca_biositing.datamodels.models.experiment_equipment.experiment import Experiment
from ca_biositing.datamodels.models.resource_information.resource import Resource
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
from ca_biositing.datamodels.models.sample_preparation.prepared_sample import PreparedSample
from ca_biositing.datamodels.models.field_sampling.field_sample import FieldSample
from ca_biositing.datamodels.models.places.location_address import LocationAddress
from ca_biositing.datamodels.models.places.place import Place
from ca_biositing.datamodels.models.people.provider import Provider


def get_composition_query(model, analysis_type):
    """Generate a select statement for a specific analysis record type with geoid from field sample.
    QC: filtered to exclude "fail" - only include records that are not marked as failed"""
    if model is PretreatmentRecord:
        condition_key_expr = func.concat(
            func.coalesce(cast(PretreatmentRecord.pretreatment_method_id, String), ""),
            literal("|"),
            func.coalesce(cast(PretreatmentRecord.eh_method_id, String), ""),
            literal("|"),
            func.coalesce(cast(PretreatmentRecord.temperature, String), ""),
        )
    else:
        condition_key_expr = cast(literal(None), String)

    return select(
        model.resource_id,
        model.prepared_sample_id,
        model.experiment_id,
        literal(analysis_type).label("analysis_type"),
        normalize_parameter_name_expr(Parameter.name, map_ash_to_ash_solids=True).label("parameter_name"),
        Observation.value.label("value"),
        Unit.name.label("unit"),
        LocationAddress.geography_id.label("geoid"),
        Observation.dimension_type_id.label("dimension_type_id"),
        Observation.dimension_value.label("dimension_value"),
        condition_key_expr.label("condition_key"),
    ).join(Observation, func.lower(Observation.record_id) == func.lower(model.record_id))\
     .join(Parameter, Observation.parameter_id == Parameter.id)\
     .outerjoin(Unit, Observation.unit_id == Unit.id)\
     .outerjoin(Experiment, model.experiment_id == Experiment.id)\
     .outerjoin(PreparedSample, model.prepared_sample_id == PreparedSample.id)\
     .outerjoin(FieldSample, PreparedSample.field_sample_id == FieldSample.id)\
     .outerjoin(LocationAddress, FieldSample.sampling_location_id == LocationAddress.id)\
     .outerjoin(Provider, FieldSample.provider_id == Provider.id)\
     .where(
         and_(
             get_qc_status_filter(model.qc_pass),
             get_etl_load_date_filter(model.created_at),
             get_experiment_filter(Experiment),
             get_provider_filter(Provider),
             get_ultimate_filter(literal(analysis_type), Parameter.name),
             get_icp_filter(literal(analysis_type), Unit.name),
             or_(
                 literal(analysis_type) != "ultimate",
                 Observation.value <= 100
             )
         )
     )


comp_queries = [
    get_composition_query(CompositionalRecord, "compositional"),
    get_composition_query(ProximateRecord, "proximate"),
    get_composition_query(UltimateRecord, "ultimate"),
    get_composition_query(XrfRecord, "xrf"),
    get_composition_query(IcpRecord, "icp"),
    get_composition_query(CalorimetryRecord, "calorimetry"),
    get_composition_query(XrdRecord, "xrd"),
    get_composition_query(FtnirRecord, "ftnir"),
    get_composition_query(PretreatmentRecord, "pretreatment")
]

# Minimal queries for fermentation and gasification to flag presence in search
# These don't need full observation data, just detection of record existence
# Cast NULL values to match types from observation queries
fermentation_presence = select(
    FermentationRecord.resource_id,
    cast(literal(None), Integer).label("prepared_sample_id"),
    cast(literal(None), Integer).label("experiment_id"),
    literal("fermentation").label("analysis_type"),
    literal("fermentation").label("parameter_name"),
    cast(literal(None), Numeric).label("value"),
    cast(literal(None), String).label("unit"),
    cast(literal(None), String).label("geoid"),
    cast(literal(None), Integer).label("dimension_type_id"),
    cast(literal(None), Numeric).label("dimension_value"),
    cast(literal(None), String).label("condition_key"),
).outerjoin(Experiment, FermentationRecord.experiment_id == Experiment.id)\
 .where(
    and_(
        get_qc_status_filter(FermentationRecord.qc_pass),
        get_etl_load_date_filter(FermentationRecord.created_at),
        get_experiment_filter(Experiment),
    )
).distinct()

gasification_presence = select(
    GasificationRecord.resource_id,
    cast(literal(None), Integer).label("prepared_sample_id"),
    cast(literal(None), Integer).label("experiment_id"),
    literal("gasification").label("analysis_type"),
    literal("gasification").label("parameter_name"),
    cast(literal(None), Numeric).label("value"),
    cast(literal(None), String).label("unit"),
    cast(literal(None), String).label("geoid"),
    cast(literal(None), Integer).label("dimension_type_id"),
    cast(literal(None), Numeric).label("dimension_value"),
    cast(literal(None), String).label("condition_key"),
).outerjoin(Experiment, GasificationRecord.experiment_id == Experiment.id)\
 .where(
    and_(
        get_qc_status_filter(GasificationRecord.qc_pass),
        get_etl_load_date_filter(GasificationRecord.created_at),
        get_experiment_filter(Experiment),
    )
).distinct()

comp_queries.extend([fermentation_presence, gasification_presence])

all_measurements = union_all(*comp_queries).cte("all_measurements")

# QC Analysis Filtering: Calculate sums per (resource, experiment, analysis_type)
# on pre-RSD QC-passing rows.
qc_analysis_stats = select(
    all_measurements.c.resource_id,
    all_measurements.c.experiment_id,
    all_measurements.c.analysis_type,
    (
        func.coalesce(func.avg(case((all_measurements.c.parameter_name == "moisture", all_measurements.c.value))), 0) +
        func.coalesce(func.avg(case((all_measurements.c.parameter_name == "ash solids", all_measurements.c.value))), 0) +
        func.coalesce(
            func.avg(case((all_measurements.c.parameter_name == "volatile solids", all_measurements.c.value))),
            100 - func.coalesce(func.avg(case((all_measurements.c.parameter_name == "fixed carbon", all_measurements.c.value))), 0)
        )
    ).label("proximate_sum"),
    (
        func.coalesce(func.avg(case((all_measurements.c.parameter_name == "glucan", all_measurements.c.value))), 0) +
        func.coalesce(func.avg(case((all_measurements.c.parameter_name == "xylan", all_measurements.c.value))), 0) +
        func.coalesce(func.avg(case((all_measurements.c.parameter_name == "lignin", all_measurements.c.value))), 0)
    ).label("compositional_sum"),
    func.max(
        case(
            (and_(all_measurements.c.analysis_type == "icp", all_measurements.c.unit == "ppm"), all_measurements.c.value),
            else_=0
        )
    ).label("max_icp_ppm")
).group_by(
    all_measurements.c.resource_id,
    all_measurements.c.experiment_id,
    all_measurements.c.analysis_type
).subquery()

# Replicate-set RSD > 20% stats + proximate/compositional linked-parameter cascade
comp_rsd_stats = get_replicate_rsd_stats_subquery(
    all_measurements,
    group_col_names=(
        "resource_id",
        "prepared_sample_id",
        "experiment_id",
        "analysis_type",
        "parameter_name",
        "unit",
        "dimension_type_id",
        "dimension_value",
        "condition_key",
    ),
    analysis_type_col_name="analysis_type",
    unit_col_name="unit",
    subquery_name="comp_rsd_stats",
    use_cte=True,
)

comp_rsd_cascade = get_linked_parameter_rsd_cascade_subquery(
    comp_rsd_stats,
    panel_col_names=("resource_id", "prepared_sample_id", "experiment_id", "analysis_type"),
    analysis_type_col_name="analysis_type",
    parameter_col_name="parameter_name",
    subquery_name="comp_rsd_cascade",
    use_cte=True,
)

mv_biomass_composition = select(
    func.row_number().over(order_by=(all_measurements.c.resource_id, all_measurements.c.geoid, all_measurements.c.analysis_type, all_measurements.c.parameter_name, all_measurements.c.unit)).label("id"),
    all_measurements.c.resource_id,
    Resource.name.label("resource_name"),
    all_measurements.c.analysis_type,
    all_measurements.c.parameter_name,
    all_measurements.c.geoid,
    Place.county_name.label("county"),
    all_measurements.c.unit,
    func.avg(all_measurements.c.value).label("avg_value"),
    func.min(all_measurements.c.value).label("min_value"),
    func.max(all_measurements.c.value).label("max_value"),
    func.stddev(all_measurements.c.value).label("std_dev"),
    func.count().label("observation_count")
).select_from(all_measurements)\
 .join(Resource, all_measurements.c.resource_id == Resource.id)\
 .outerjoin(Place, all_measurements.c.geoid == Place.geoid)\
 .join(
     qc_analysis_stats,
     and_(
         all_measurements.c.resource_id == qc_analysis_stats.c.resource_id,
         all_measurements.c.experiment_id.is_not_distinct_from(qc_analysis_stats.c.experiment_id),
         all_measurements.c.analysis_type == qc_analysis_stats.c.analysis_type
     )
  )\
 .outerjoin(
     comp_rsd_stats,
     and_(
         all_measurements.c.resource_id.is_not_distinct_from(comp_rsd_stats.c.resource_id),
         all_measurements.c.prepared_sample_id.is_not_distinct_from(comp_rsd_stats.c.prepared_sample_id),
         all_measurements.c.experiment_id.is_not_distinct_from(comp_rsd_stats.c.experiment_id),
         all_measurements.c.analysis_type.is_not_distinct_from(comp_rsd_stats.c.analysis_type),
         all_measurements.c.parameter_name.is_not_distinct_from(comp_rsd_stats.c.parameter_name),
         all_measurements.c.unit.is_not_distinct_from(comp_rsd_stats.c.unit),
         all_measurements.c.dimension_type_id.is_not_distinct_from(comp_rsd_stats.c.dimension_type_id),
         all_measurements.c.dimension_value.is_not_distinct_from(comp_rsd_stats.c.dimension_value),
         all_measurements.c.condition_key.is_not_distinct_from(comp_rsd_stats.c.condition_key),
     )
  )\
 .outerjoin(
     comp_rsd_cascade,
     and_(
         all_measurements.c.resource_id.is_not_distinct_from(comp_rsd_cascade.c.resource_id),
         all_measurements.c.prepared_sample_id.is_not_distinct_from(comp_rsd_cascade.c.prepared_sample_id),
         all_measurements.c.experiment_id.is_not_distinct_from(comp_rsd_cascade.c.experiment_id),
         all_measurements.c.analysis_type.is_not_distinct_from(comp_rsd_cascade.c.analysis_type),
     )
  )\
 .where(
      and_(
          get_resource_filter(Resource),
          func.coalesce(comp_rsd_stats.c.rsd_fail, 0) == 0,
          get_linked_parameter_rsd_pass_clause(
              all_measurements.c.analysis_type,
              all_measurements.c.parameter_name,
              comp_rsd_cascade,
          ),
          or_(
              # For proximate: apply sum filter (95-105) or no data
              and_(
                  all_measurements.c.analysis_type == "proximate",
                  or_(
                      qc_analysis_stats.c.proximate_sum == 0,
                      and_(
                          qc_analysis_stats.c.proximate_sum >= PROXIMATE_SUM_MIN,
                          qc_analysis_stats.c.proximate_sum <= PROXIMATE_SUM_MAX
                      )
                  )
              ),
              # For compositional: apply sum filter (COMPOSITIONAL_SUM_MIN-MAX) or no data
              and_(
                  all_measurements.c.analysis_type == "compositional",
                  or_(
                      qc_analysis_stats.c.compositional_sum == 0,
                      and_(
                          qc_analysis_stats.c.compositional_sum >= COMPOSITIONAL_SUM_MIN,
                          qc_analysis_stats.c.compositional_sum <= COMPOSITIONAL_SUM_MAX
                      )
                  )
              ),
              # For ICP: filter out experiments with any value > ICP_MAX_PPM
              and_(
                  all_measurements.c.analysis_type == "icp",
                  or_(
                      qc_analysis_stats.c.max_icp_ppm == None,
                      qc_analysis_stats.c.max_icp_ppm <= ICP_MAX_PPM
                  )
              ),
              # For all other analysis types: no filtering, include all
              all_measurements.c.analysis_type.notin_(["proximate", "compositional", "icp"])
          )
      )
  )\
 .group_by(
     all_measurements.c.resource_id,
     Resource.name,
     all_measurements.c.analysis_type,
     all_measurements.c.parameter_name,
     all_measurements.c.geoid,
     Place.county_name,
     all_measurements.c.unit
 )
