"""
mv_biomass_fermentation.py

Fermentation analysis data with aggregated observations by strain and method.

QC: filtered to exclude "fail" - only includes observations from records that are not marked as failed

Required index:
    CREATE UNIQUE INDEX idx_mv_biomass_fermentation_id ON data_portal.mv_biomass_fermentation (id)
"""

from sqlalchemy import select, func, and_, or_, case, cast, literal, Numeric
from sqlalchemy.orm import aliased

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
from ca_biositing.datamodels.models.methods_parameters_units.method import Method
from ca_biositing.datamodels.models.aim2_records.bioconversion_method import BioconversionMethod
from ca_biositing.datamodels.models.aim2_records.fermentation_record import FermentationRecord
from ca_biositing.datamodels.models.aim2_records.strain import Strain
from ca_biositing.datamodels.models.aim2_records.pretreatment_setup import PretreatmentSetup
from ca_biositing.datamodels.models.aim2_records.enz_hydr_method import EnzymaticHydrolysisMethod
from ca_biositing.datamodels.models.sample_preparation.prepared_sample import PreparedSample
from ca_biositing.datamodels.models.field_sampling.field_sample import FieldSample
from ca_biositing.datamodels.models.places.location_address import LocationAddress
from ca_biositing.datamodels.models.places.place import Place
from ca_biositing.datamodels.models.people.provider import Provider


PM = aliased(Method, name="pm")
EM = aliased(Method, name="em")
BCM = aliased(BioconversionMethod, name="bcm")
PS = aliased(PretreatmentSetup, name="ps")
PSDM = aliased(Method, name="psdm")
EHM = aliased(EnzymaticHydrolysisMethod, name="ehm")
ELAPSED_TIME = func.coalesce(PM.duration, EM.duration, BCM.time_h, EHM.time_h)

# Updated labels based on user feedback
# Primary mapping is now raw Decon_method (via pretreatment_method_id mapping to Method.name)
_raw_pretreatment = func.coalesce(PM.name, PS.pretreatment_exper_name)
PRETREATMENT_LABEL = case(
    (func.lower(_raw_pretreatment) == "cho10pc", "Cholinium Lysinate 140°C"),
    (func.lower(_raw_pretreatment) == "h2o140c", "Water 140°C"),
    (func.lower(_raw_pretreatment) == "none20c", "No Pretreatment"),
    (func.lower(_raw_pretreatment) == "butknt140c", "Butylamine 140°C"),
    else_=_raw_pretreatment,
)
# Display enzyme_formulation, keyed by method_id if formulation is null
ENZYME_LABEL = func.coalesce(EHM.enzyme_formulation, EHM.method_id)

SPECIES_DISPLAY_NAME = func.concat(
    func.upper(func.left(Strain.genus, 1)),
    ". ",
    func.lower(Strain.species)
)

# QC: Base fermentation observations filtered by QC, load date, resource, provider, and experiment
fermentation_base = (
    select(
        FermentationRecord.resource_id.label("resource_id"),
        Resource.name.label("resource_name"),
        FermentationRecord.prepared_sample_id.label("prepared_sample_id"),
        FermentationRecord.experiment_id.label("experiment_id"),
        LocationAddress.geography_id.label("geoid"),
        Place.county_name.label("county"),
        Strain.name.label("strain_name"),
        Strain.genus.label("strain_genus"),
        Strain.species.label("strain_species"),
        SPECIES_DISPLAY_NAME.label("species_display_name"),
        PRETREATMENT_LABEL.label("pretreatment_method"),
        ENZYME_LABEL.label("enzyme_name"),
        BCM.name.label("bioconversion_method"),
        ELAPSED_TIME.label("elapsed_time"),
        Parameter.name.label("parameter_name"),
        Observation.value.label("value"),
        Unit.name.label("unit"),
        Observation.dimension_type_id.label("dimension_type_id"),
        Observation.dimension_value.label("dimension_value"),
        literal("fermentation").label("analysis_type"),
    )
    .select_from(FermentationRecord)
    .join(Resource, FermentationRecord.resource_id == Resource.id)
    .outerjoin(Experiment, FermentationRecord.experiment_id == Experiment.id)
    .outerjoin(PreparedSample, FermentationRecord.prepared_sample_id == PreparedSample.id)
    .outerjoin(FieldSample, PreparedSample.field_sample_id == FieldSample.id)
    .outerjoin(LocationAddress, FieldSample.sampling_location_id == LocationAddress.id)
    .outerjoin(Place, LocationAddress.geography_id == Place.geoid)
    .outerjoin(Strain, FermentationRecord.strain_id == Strain.id)
    .outerjoin(PM, FermentationRecord.pretreatment_method_id == PM.id)
    .outerjoin(PS, FermentationRecord.pretreatment_setup_id == PS.id)
    .outerjoin(PSDM, PS.decon_method_id == PSDM.id)
    .outerjoin(EM, FermentationRecord.eh_method_id == EM.id)
    .outerjoin(EHM, FermentationRecord.eh_method_id_new == EHM.id)
    .outerjoin(BCM, FermentationRecord.bioconversion_method_id == BCM.id)
    .outerjoin(Provider, FieldSample.provider_id == Provider.id)
    .join(Observation, func.lower(Observation.record_id) == func.lower(FermentationRecord.record_id))
    .join(Parameter, Observation.parameter_id == Parameter.id)
    .outerjoin(Unit, Observation.unit_id == Unit.id)
    .where(
        and_(
            get_qc_status_filter(FermentationRecord.qc_pass),
            get_etl_load_date_filter(FermentationRecord.created_at),
            get_experiment_filter(Experiment),
            get_resource_filter(Resource),
            get_provider_filter(Provider),
        )
    )
).cte("fermentation_base")

# QC: Subquery to calculate fermentation QC metrics per group
# Used to validate sugar consumption: sugar_cons ≈ ((sugart0 - sugarteof) / sugart0) * 100
fermentation_qc_stats = (
    select(
        fermentation_base.c.resource_id,
        fermentation_base.c.geoid,
        fermentation_base.c.strain_name,
        fermentation_base.c.pretreatment_method,
        fermentation_base.c.enzyme_name,
        fermentation_base.c.bioconversion_method,
        fermentation_base.c.elapsed_time,
        func.avg(case((func.lower(fermentation_base.c.parameter_name) == "sugar_cons", fermentation_base.c.value))).label("avg_sugar_cons"),
        func.avg(case((func.lower(fermentation_base.c.parameter_name) == "sugart0", fermentation_base.c.value))).label("avg_sugart0"),
        func.avg(case((func.lower(fermentation_base.c.parameter_name) == "sugarteof", fermentation_base.c.value))).label("avg_sugarteof"),
    )
    .group_by(
        fermentation_base.c.resource_id,
        fermentation_base.c.geoid,
        fermentation_base.c.strain_name,
        fermentation_base.c.pretreatment_method,
        fermentation_base.c.enzyme_name,
        fermentation_base.c.bioconversion_method,
        fermentation_base.c.elapsed_time,
    )
    .subquery("fermentation_qc_stats")
)

# Replicate-set RSD > 20% filter grouped by full fermentation condition & timepoint keys
fermentation_rsd_stats = get_replicate_rsd_stats_subquery(
    fermentation_base,
    group_col_names=(
        "resource_id",
        "prepared_sample_id",
        "experiment_id",
        "strain_name",
        "pretreatment_method",
        "enzyme_name",
        "bioconversion_method",
        "elapsed_time",
        "parameter_name",
        "unit",
        "dimension_type_id",
        "dimension_value",
    ),
    analysis_type_col_name="analysis_type",
    unit_col_name="unit",
    subquery_name="fermentation_rsd_stats",
)

mv_biomass_fermentation = (
    select(
        func.row_number().over(
            order_by=(
                fermentation_base.c.resource_id,
                fermentation_base.c.geoid,
                fermentation_base.c.strain_name,
                fermentation_base.c.pretreatment_method,
                fermentation_base.c.enzyme_name,
                fermentation_base.c.bioconversion_method,
                fermentation_base.c.parameter_name,
                fermentation_base.c.unit,
            )
        ).label("id"),
        fermentation_base.c.resource_id,
        fermentation_base.c.resource_name,
        fermentation_base.c.geoid,
        fermentation_base.c.county,
        fermentation_base.c.species_display_name.label("strain_name"),
        fermentation_base.c.pretreatment_method,
        fermentation_base.c.enzyme_name,
        fermentation_base.c.bioconversion_method,
        fermentation_base.c.elapsed_time,
        fermentation_base.c.parameter_name.label("product_name"),
        func.avg(fermentation_base.c.value).label("avg_value"),
        func.min(fermentation_base.c.value).label("min_value"),
        func.max(fermentation_base.c.value).label("max_value"),
        func.stddev(fermentation_base.c.value).label("std_dev"),
        func.count().label("observation_count"),
        fermentation_base.c.unit,
    )
    .select_from(fermentation_base)
    .join(
        fermentation_qc_stats,
        and_(
            fermentation_base.c.resource_id.is_not_distinct_from(fermentation_qc_stats.c.resource_id),
            fermentation_base.c.geoid.is_not_distinct_from(fermentation_qc_stats.c.geoid),
            fermentation_base.c.strain_name.is_not_distinct_from(fermentation_qc_stats.c.strain_name),
            fermentation_base.c.pretreatment_method.is_not_distinct_from(fermentation_qc_stats.c.pretreatment_method),
            fermentation_base.c.enzyme_name.is_not_distinct_from(fermentation_qc_stats.c.enzyme_name),
            fermentation_base.c.bioconversion_method.is_not_distinct_from(fermentation_qc_stats.c.bioconversion_method),
            fermentation_base.c.elapsed_time.is_not_distinct_from(fermentation_qc_stats.c.elapsed_time),
        ),
    )
    .outerjoin(
        fermentation_rsd_stats,
        and_(
            fermentation_base.c.resource_id.is_not_distinct_from(fermentation_rsd_stats.c.resource_id),
            fermentation_base.c.prepared_sample_id.is_not_distinct_from(fermentation_rsd_stats.c.prepared_sample_id),
            fermentation_base.c.experiment_id.is_not_distinct_from(fermentation_rsd_stats.c.experiment_id),
            fermentation_base.c.strain_name.is_not_distinct_from(fermentation_rsd_stats.c.strain_name),
            fermentation_base.c.pretreatment_method.is_not_distinct_from(fermentation_rsd_stats.c.pretreatment_method),
            fermentation_base.c.enzyme_name.is_not_distinct_from(fermentation_rsd_stats.c.enzyme_name),
            fermentation_base.c.bioconversion_method.is_not_distinct_from(fermentation_rsd_stats.c.bioconversion_method),
            fermentation_base.c.elapsed_time.is_not_distinct_from(fermentation_rsd_stats.c.elapsed_time),
            fermentation_base.c.parameter_name.is_not_distinct_from(fermentation_rsd_stats.c.parameter_name),
            fermentation_base.c.unit.is_not_distinct_from(fermentation_rsd_stats.c.unit),
            fermentation_base.c.dimension_type_id.is_not_distinct_from(fermentation_rsd_stats.c.dimension_type_id),
            fermentation_base.c.dimension_value.is_not_distinct_from(fermentation_rsd_stats.c.dimension_value),
        ),
    )
    .where(
        and_(
            func.coalesce(fermentation_rsd_stats.c.rsd_fail, 0) == 0,
            # Sugar consumption validation with ~100% tolerance
            or_(
                # If required metrics are missing or sugart0 is 0, we bypass validation
                fermentation_qc_stats.c.avg_sugar_cons.is_(None),
                fermentation_qc_stats.c.avg_sugart0.is_(None),
                fermentation_qc_stats.c.avg_sugart0 == 0,
                # Otherwise, validate sugar consumption consistency (abs error <= 100%)
                func.abs(
                    fermentation_qc_stats.c.avg_sugar_cons
                    - (
                        (fermentation_qc_stats.c.avg_sugart0 - fermentation_qc_stats.c.avg_sugarteof)
                        / cast(fermentation_qc_stats.c.avg_sugart0, Numeric)
                    )
                    * 100
                )
                <= 100,
            ),
        )
    )
    .group_by(
        fermentation_base.c.resource_id,
        fermentation_base.c.resource_name,
        fermentation_base.c.geoid,
        fermentation_base.c.county,
        fermentation_base.c.strain_name,
        fermentation_base.c.strain_genus,
        fermentation_base.c.strain_species,
        fermentation_base.c.species_display_name,
        fermentation_base.c.pretreatment_method,
        fermentation_base.c.enzyme_name,
        fermentation_base.c.bioconversion_method,
        fermentation_base.c.elapsed_time,
        fermentation_base.c.parameter_name,
        fermentation_base.c.unit,
    )
    .having(
        or_(
            func.lower(fermentation_base.c.parameter_name).not_like("%yield%"),
            and_(
                func.avg(fermentation_base.c.value) >= 0,
                func.avg(fermentation_base.c.value) <= 105,
            ),
        )
    )
)
