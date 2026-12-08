"""
mv_biomass_gasification.py

Gasification analysis data with aggregated observations by reactor type, parameter, and geoid.

Includes geoid from the associated field sample's sampling location.

QC: filtered to exclude "fail" - only includes observations from records that are not marked as failed

Required index:
    CREATE UNIQUE INDEX idx_mv_biomass_gasification_id ON data_portal.mv_biomass_gasification (id)
"""

from sqlalchemy import select, func, and_, literal

from ca_biositing.datamodels.data_portal_views.common import (
    get_resource_filter,
    get_provider_filter,
    get_experiment_filter,
    get_qc_status_filter,
    get_etl_load_date_filter,
    get_replicate_rsd_stats_subquery,
)
from ca_biositing.datamodels.models.experiment_equipment.experiment import Experiment
from ca_biositing.datamodels.models.resource_information.resource import Resource
from ca_biositing.datamodels.models.general_analysis.observation import Observation
from ca_biositing.datamodels.models.methods_parameters_units.parameter import Parameter
from ca_biositing.datamodels.models.methods_parameters_units.unit import Unit
from ca_biositing.datamodels.models.experiment_equipment.decon_vessel import DeconVessel
from ca_biositing.datamodels.models.aim2_records.gasification_record import GasificationRecord
from ca_biositing.datamodels.models.sample_preparation.prepared_sample import PreparedSample
from ca_biositing.datamodels.models.field_sampling.field_sample import FieldSample
from ca_biositing.datamodels.models.places.location_address import LocationAddress
from ca_biositing.datamodels.models.people.provider import Provider


gasification_base = (
    select(
        GasificationRecord.resource_id.label("resource_id"),
        Resource.name.label("resource_name"),
        GasificationRecord.prepared_sample_id.label("prepared_sample_id"),
        GasificationRecord.experiment_id.label("experiment_id"),
        DeconVessel.name.label("reactor_type"),
        Parameter.name.label("raw_parameter_name"),
        func.replace(Parameter.name, "unc-bio", "unconverted biomass").label("parameter_name"),
        LocationAddress.geography_id.label("geoid"),
        Observation.value.label("value"),
        Unit.name.label("unit"),
        Observation.dimension_type_id.label("dimension_type_id"),
        Observation.dimension_value.label("dimension_value"),
        literal("gasification").label("analysis_type"),
    )
    .select_from(GasificationRecord)
    .join(Resource, GasificationRecord.resource_id == Resource.id)
    .outerjoin(Experiment, GasificationRecord.experiment_id == Experiment.id)
    .outerjoin(PreparedSample, GasificationRecord.prepared_sample_id == PreparedSample.id)
    .outerjoin(FieldSample, PreparedSample.field_sample_id == FieldSample.id)
    .outerjoin(LocationAddress, FieldSample.sampling_location_id == LocationAddress.id)
    .outerjoin(DeconVessel, GasificationRecord.reactor_type_id == DeconVessel.id)
    .outerjoin(Provider, FieldSample.provider_id == Provider.id)
    .join(Observation, func.lower(Observation.record_id) == func.lower(GasificationRecord.record_id))
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .outerjoin(Unit, Observation.unit_id == Unit.id)
    .where(
        and_(
            get_qc_status_filter(GasificationRecord.qc_pass),
            get_etl_load_date_filter(GasificationRecord.created_at),
            get_experiment_filter(Experiment),
            get_resource_filter(Resource),
            get_provider_filter(Provider),
        )
    )
).cte("gasification_base")

# Replicate-set RSD > 20% filter grouped by gasification's schema keys
gasification_rsd_stats = get_replicate_rsd_stats_subquery(
    gasification_base,
    group_col_names=(
        "resource_id",
        "prepared_sample_id",
        "experiment_id",
        "reactor_type",
        "raw_parameter_name",
        "unit",
        "dimension_type_id",
        "dimension_value",
    ),
    analysis_type_col_name="analysis_type",
    unit_col_name="unit",
    subquery_name="gasification_rsd_stats",
)

mv_biomass_gasification = (
    select(
        func.row_number().over(
            order_by=(
                gasification_base.c.resource_id,
                gasification_base.c.geoid,
                gasification_base.c.reactor_type,
                gasification_base.c.raw_parameter_name,
                gasification_base.c.unit,
            )
        ).label("id"),
        gasification_base.c.resource_id,
        gasification_base.c.resource_name,
        gasification_base.c.reactor_type,
        gasification_base.c.parameter_name,
        gasification_base.c.geoid,
        func.avg(gasification_base.c.value).label("avg_value"),
        func.min(gasification_base.c.value).label("min_value"),
        func.max(gasification_base.c.value).label("max_value"),
        func.stddev(gasification_base.c.value).label("std_dev"),
        func.count().label("observation_count"),
        gasification_base.c.unit,
    )
    .select_from(gasification_base)
    .outerjoin(
        gasification_rsd_stats,
        and_(
            gasification_base.c.resource_id.is_not_distinct_from(gasification_rsd_stats.c.resource_id),
            gasification_base.c.prepared_sample_id.is_not_distinct_from(gasification_rsd_stats.c.prepared_sample_id),
            gasification_base.c.experiment_id.is_not_distinct_from(gasification_rsd_stats.c.experiment_id),
            gasification_base.c.reactor_type.is_not_distinct_from(gasification_rsd_stats.c.reactor_type),
            gasification_base.c.raw_parameter_name.is_not_distinct_from(gasification_rsd_stats.c.raw_parameter_name),
            gasification_base.c.unit.is_not_distinct_from(gasification_rsd_stats.c.unit),
            gasification_base.c.dimension_type_id.is_not_distinct_from(gasification_rsd_stats.c.dimension_type_id),
            gasification_base.c.dimension_value.is_not_distinct_from(gasification_rsd_stats.c.dimension_value),
        ),
    )
    .where(func.coalesce(gasification_rsd_stats.c.rsd_fail, 0) == 0)
    .group_by(
        gasification_base.c.resource_id,
        gasification_base.c.resource_name,
        gasification_base.c.geoid,
        gasification_base.c.reactor_type,
        gasification_base.c.raw_parameter_name,
        gasification_base.c.parameter_name,
        gasification_base.c.unit,
    )
)
