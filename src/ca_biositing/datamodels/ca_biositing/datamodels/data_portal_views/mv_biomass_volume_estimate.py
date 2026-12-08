"""
mv_volume_estimation.py

Volume estimation views combining production-based and census-based residue calculations.

This module provides multi-path volume estimation:
1. Production-based (Path A): county_ag_report_record × residue_factors (weight type) for most agricultural residues
2. Census-based (Path B): USDA census acres × prune_trim_yield for orchard crops (weight-type)
3. Commodity-direct (Path C): county_ag_report_record production value IS the resource volume (e.g. almond hulls)
4. Acreage-based (Path D): USDA census harvested/bearing/BNB acres × area-type residue factors

Acreage parameter selection (Paths B & D):
- Orchard crops (almonds, walnuts, grapes): 'area bearing & non-bearing' preferred over 'area bearing'
- Field crops (cotton, wheat): 'area harvested'
- Implemented via COALESCE(avg(BNB), avg(bearing), avg(harvested)) logic per census record

Required indexes:
    CREATE UNIQUE INDEX idx_mv_biomass_volume_estimate_id ON data_portal.mv_biomass_volume_estimate (id)
    CREATE INDEX idx_mv_biomass_volume_estimate_resource_id ON data_portal.mv_biomass_volume_estimate (resource_id)
    CREATE INDEX idx_mv_biomass_volume_estimate_geoid ON data_portal.mv_biomass_volume_estimate (geoid)
    CREATE INDEX idx_mv_biomass_volume_estimate_resource_year ON data_portal.mv_biomass_volume_estimate (resource_id, dataset_year)
"""

from sqlalchemy import select, func, union_all, literal, case, cast, String, Integer, Numeric, and_, or_, text
from sqlalchemy.orm import aliased

from ca_biositing.datamodels.data_portal_views.common import (
    get_min_year_filter,
    get_volume_resource_filter,
)
from ca_biositing.datamodels.models.resource_information.resource import Resource
from ca_biositing.datamodels.models.resource_information.primary_ag_product import PrimaryAgProduct
from ca_biositing.datamodels.models.resource_information.residue_factor import ResidueFactor
from ca_biositing.datamodels.models.external_data.county_ag_report_record import CountyAgReportRecord
from ca_biositing.datamodels.models.external_data.usda_census import UsdaCensusRecord, UsdaCommodity
from ca_biositing.datamodels.models.external_data.resource_usda_commodity_map import ResourceUsdaCommodityMap
from ca_biositing.datamodels.models.places.place import Place
from ca_biositing.datamodels.models.methods_parameters_units.parameter import Parameter
from ca_biositing.datamodels.models.methods_parameters_units.unit import Unit
from ca_biositing.datamodels.models.general_analysis.observation import Observation


# ── Aliased Unit tables for observation vs. yield units ────────────────────
ObsUnit = aliased(Unit, name="obs_unit")
YieldUnit = aliased(Unit, name="yield_unit")

# Shared conditional aggregation expressions matching Parameter and Unit by lowercase name
# (Zero hardcoded primary key IDs — resilient to database rebuilds and ID re-sequencing)
_bnb_acres_expr = func.avg(
    case(
        (
            and_(
                func.lower(Parameter.name) == "area bearing & non-bearing",
                func.lower(ObsUnit.name) == "acres",
            ),
            Observation.value,
        ),
        else_=None,
    )
)
_bearing_acres_expr = func.avg(
    case(
        (
            and_(
                func.lower(Parameter.name) == "area bearing",
                func.lower(ObsUnit.name) == "acres",
            ),
            Observation.value,
        ),
        else_=None,
    )
)
_harvested_acres_expr = func.avg(
    case(
        (
            and_(
                func.lower(Parameter.name) == "area harvested",
                func.lower(ObsUnit.name) == "acres",
            ),
            Observation.value,
        ),
        else_=None,
    )
)
_path_b_acres_expr = func.coalesce(_bnb_acres_expr, _bearing_acres_expr)
_path_d_acres_expr = func.coalesce(_bnb_acres_expr, _bearing_acres_expr, _harvested_acres_expr)

# Physical basis, moisture, processing-share, and collectibility helpers (#511)
_moisture_expr = func.coalesce(ResidueFactor.moisture_content, 0.0)
_dry_fraction_expr = 1.0 - _moisture_expr
_collectible_multiplier_expr = (
    func.coalesce(ResidueFactor.processing_share, 1.0)
    * func.coalesce(ResidueFactor.collectible_fraction, 1.0)
)
_non_substream_filter = func.coalesce(ResidueFactor.is_substream, False).is_(False)


# Path A: Production-based volume estimation
# Uses county_ag_report_record × residue_factors for residue calculation
# Join path: CountyAgReportRecord -> PrimaryAgProduct -> Resource -> ResidueFactor
_path_a_prod_expr = func.avg(case((func.lower(Parameter.name) == "production", Observation.value), else_=None))
production_based_volumes = select(
    Resource.id.label("resource_id"),
    Resource.name.label("resource_name"),
    CountyAgReportRecord.geoid,
    Place.county_name.label("county"),
    Place.county_fips,
    Place.state_name.label("state"),
    CountyAgReportRecord.data_year.label("dataset_year"),
    CountyAgReportRecord.record_id,
    # Aggregate observations for production volume
    _path_a_prod_expr.label("primary_product_volume"),
    # Harvested acres for the crop
    func.avg(case((func.lower(Parameter.name) == "harvested acres", Observation.value), else_=None)).label("county_crop_acres"),
    # Capture unit from observations
    func.max(case((func.lower(Parameter.name) == "production", Unit.name), else_=None)).label("volume_unit"),
    # Residue factor values
    ResidueFactor.factor_min,
    ResidueFactor.factor_mid,
    ResidueFactor.factor_max,
    # Gross bone-dry volumes (min, mid, max)
    (_path_a_prod_expr * ResidueFactor.factor_min).label("estimated_residue_volume_min"),
    (_path_a_prod_expr * ResidueFactor.factor_mid).label("estimated_residue_volume_mid"),
    (_path_a_prod_expr * ResidueFactor.factor_max).label("estimated_residue_volume_max"),
    literal("production_based").label("volume_source"),
    literal("dry_tons").label("biomass_unit"),
    # Sustainably collectible dry volumes & as-generated wet volume (#511)
    (_path_a_prod_expr * ResidueFactor.factor_min * _collectible_multiplier_expr).label("estimated_collectible_volume_min"),
    (_path_a_prod_expr * ResidueFactor.factor_mid * _collectible_multiplier_expr).label("estimated_collectible_volume_mid"),
    (_path_a_prod_expr * ResidueFactor.factor_max * _collectible_multiplier_expr).label("estimated_collectible_volume_max"),
    ((_path_a_prod_expr * ResidueFactor.factor_mid) / func.nullif(_dry_fraction_expr, 0.0)).label("estimated_wet_volume_mid"),
    ResidueFactor.moisture_content,
    ResidueFactor.processing_share,
    ResidueFactor.collectible_fraction,
).select_from(CountyAgReportRecord)\
 .join(Resource, CountyAgReportRecord.primary_ag_product_id == Resource.primary_ag_product_id)\
 .join(ResidueFactor, ResidueFactor.resource_id == Resource.id)\
 .join(Place, CountyAgReportRecord.geoid == Place.geoid)\
 .outerjoin(Observation, and_(Observation.record_id == CountyAgReportRecord.record_id, Observation.record_type == "county_ag_report_record"))\
 .outerjoin(Parameter, Observation.parameter_id == Parameter.id)\
 .outerjoin(Unit, Observation.unit_id == Unit.id)\
 .where(and_(
     ResidueFactor.factor_type == "weight",
     _non_substream_filter,
     get_min_year_filter(CountyAgReportRecord.data_year),
     get_volume_resource_filter(Resource),
     func.lower(Place.county_name).in_(["san joaquin", "stanislaus", "merced"])
 ))\
 .group_by(
     Resource.id,
     Resource.name,
     CountyAgReportRecord.geoid,
     Place.county_name,
     Place.county_fips,
     Place.state_name,
     CountyAgReportRecord.data_year,
     CountyAgReportRecord.record_id,
     ResidueFactor.factor_min,
     ResidueFactor.factor_mid,
     ResidueFactor.factor_max,
     ResidueFactor.moisture_content,
     ResidueFactor.processing_share,
     ResidueFactor.collectible_fraction,
 ).subquery()


# Path B: Census-based volume estimation
# Uses USDA census acres × prune_trim_yield for non-area-type resources
# that have a prune_trim_yield factor (e.g. grape vines, almond woodchips).
#
# Acreage parameter selection (via conditional aggregation + COALESCE):
#   - Orchard crops (almonds, walnuts, grapes): 'area bearing & non-bearing'
#     preferred over 'area bearing' to include pruning/trimming from all managed trees.
#   - Resources where factor_type != 'area', since area-type resources are handled by Path D.
#
# Resources covered (matched dynamically via ResourceUsdaCommodityMap):
#   - grape vines      (weight type) → all grapes
#   - almond woodchips (weight type, excluded by EXCLUDED_RESOURCES) → almonds
census_based_volumes = select(
    Resource.id.label("resource_id"),
    Resource.name.label("resource_name"),
    UsdaCensusRecord.geoid,
    Place.county_name.label("county"),
    Place.county_fips,
    Place.state_name.label("state"),
    UsdaCensusRecord.year.label("dataset_year"),
    UsdaCensusRecord.id.label("record_id"),
    # Acreage: COALESCE(area bearing & non-bearing, area bearing)
    # Prefer bearing & non-bearing to capture total managed footprint for pruning.
    _path_b_acres_expr.label("bearing_acres"),
    _path_b_acres_expr.label("county_crop_acres"),
    literal("acres").label("volume_unit"),
    # Residue factor yield values
    ResidueFactor.prune_trim_yield,
    ResidueFactor.prune_trim_yield_unit_id,
    func.max(YieldUnit.name).label("yield_unit"),
    # Calculated volumes (acres × prune_trim_yield)
    (_path_b_acres_expr * ResidueFactor.prune_trim_yield).label("estimated_residue_volume_min"),
    (_path_b_acres_expr * ResidueFactor.prune_trim_yield).label("estimated_residue_volume_mid"),
    (_path_b_acres_expr * ResidueFactor.prune_trim_yield).label("estimated_residue_volume_max"),
    literal("prune_acres").label("volume_source"),
    literal("dry_tons").label("biomass_unit"),
    # Sustainably collectible dry volumes & as-generated wet volume (#511)
    (_path_b_acres_expr * ResidueFactor.prune_trim_yield * _collectible_multiplier_expr).label("estimated_collectible_volume_min"),
    (_path_b_acres_expr * ResidueFactor.prune_trim_yield * _collectible_multiplier_expr).label("estimated_collectible_volume_mid"),
    (_path_b_acres_expr * ResidueFactor.prune_trim_yield * _collectible_multiplier_expr).label("estimated_collectible_volume_max"),
    ((_path_b_acres_expr * ResidueFactor.prune_trim_yield) / func.nullif(_dry_fraction_expr, 0.0)).label("estimated_wet_volume_mid"),
    ResidueFactor.moisture_content,
    ResidueFactor.processing_share,
    ResidueFactor.collectible_fraction,
).select_from(UsdaCensusRecord)\
 .join(UsdaCommodity, UsdaCensusRecord.commodity_code == UsdaCommodity.id)\
 .join(ResourceUsdaCommodityMap, ResourceUsdaCommodityMap.usda_commodity_id == UsdaCommodity.id)\
 .join(Resource, Resource.id == ResourceUsdaCommodityMap.resource_id)\
 .join(ResidueFactor, ResidueFactor.resource_id == Resource.id)\
 .join(Place, UsdaCensusRecord.geoid == Place.geoid)\
 .outerjoin(Observation, and_(
     Observation.record_id == cast(UsdaCensusRecord.id, String),
     Observation.record_type == "usda_census_record",
 ))\
 .outerjoin(Parameter, Observation.parameter_id == Parameter.id)\
 .outerjoin(ObsUnit, Observation.unit_id == ObsUnit.id)\
 .outerjoin(YieldUnit, ResidueFactor.prune_trim_yield_unit_id == YieldUnit.id)\
 .where(and_(
     ResidueFactor.prune_trim_yield.isnot(None),
     ResidueFactor.factor_type != "area",
     _non_substream_filter,
     get_min_year_filter(UsdaCensusRecord.year),
     get_volume_resource_filter(Resource),
     func.lower(Place.county_name).in_(["san joaquin", "stanislaus", "merced"])
 ))\
 .group_by(
     Resource.id,
     Resource.name,
     UsdaCensusRecord.geoid,
     Place.county_name,
     Place.county_fips,
     Place.state_name,
     UsdaCensusRecord.year,
     UsdaCensusRecord.id,
     ResidueFactor.prune_trim_yield,
     ResidueFactor.prune_trim_yield_unit_id,
     ResidueFactor.moisture_content,
     ResidueFactor.processing_share,
     ResidueFactor.collectible_fraction,
 ).subquery()


# Matches CountyAgReportRecord.primary_ag_product_id (via name) to Resource.id (via name).
mapping_names = union_all(
    select(literal("almond hulls").label("pap_name"), literal("almond hulls").label("res_name")),
    select(literal("almond shells"), literal("almond shells")),
    select(literal("hay - alfalfa"), literal("alfalfa")),
    select(literal("silage - alfalfa"), literal("alfalfa")),
    select(literal("alfalfa & mixtures"), literal("alfalfa")),
    select(literal("alfalfa & alfalfa mixtures"), literal("alfalfa"))
).subquery("mapping_names")

commodity_map = select(
    PrimaryAgProduct.id.label("pap_id"),
    Resource.id.label("resource_id")
).select_from(mapping_names)\
 .join(PrimaryAgProduct, func.lower(PrimaryAgProduct.name) == mapping_names.c.pap_name)\
 .join(Resource, func.lower(Resource.name) == mapping_names.c.res_name)\
 .subquery("commodity_map")

# Path C: Commodity-direct resource volumes
# For resources (e.g. almond hulls, almond shells) that are themselves tracked
# as primary commodities in county_ag_report_record. Deducts as-marketed
# moisture_content (#511) for bone-dry volumes while exposing raw marketed tons
# in estimated_wet_volume_mid.
_path_c_prod_expr = func.avg(case((func.lower(Parameter.name) == "production", Observation.value), else_=None))
commodity_direct_volumes = select(
    Resource.id.label("resource_id"),
    Resource.name.label("resource_name"),
    CountyAgReportRecord.geoid,
    Place.county_name.label("county"),
    Place.county_fips,
    Place.state_name.label("state"),
    CountyAgReportRecord.data_year.label("dataset_year"),
    CountyAgReportRecord.record_id,
    # Aggregate observations for production volume
    _path_c_prod_expr.label("primary_product_volume"),
    cast(literal(None), Numeric).label("county_crop_acres"),
    # Capture unit from observations
    func.max(case((func.lower(Parameter.name) == "production", Unit.name), else_=None)).label("volume_unit"),
    # Identity factor (direct measurement)
    cast(literal(None), Numeric).label("factor_min"),
    cast(literal(1.0), Numeric).label("factor_mid"),
    cast(literal(None), Numeric).label("factor_max"),
    # Bone-dry volume = marketed wet production * (1 - COALESCE(moisture_content, 0))
    (_path_c_prod_expr * _dry_fraction_expr).label("estimated_residue_volume_min"),
    (_path_c_prod_expr * _dry_fraction_expr).label("estimated_residue_volume_mid"),
    (_path_c_prod_expr * _dry_fraction_expr).label("estimated_residue_volume_max"),
    literal("commodity_direct").label("volume_source"),
    literal("dry_tons").label("biomass_unit"),
    # Sustainably collectible dry volumes & raw as-marketed wet volume (#511)
    (_path_c_prod_expr * _dry_fraction_expr * _collectible_multiplier_expr).label("estimated_collectible_volume_min"),
    (_path_c_prod_expr * _dry_fraction_expr * _collectible_multiplier_expr).label("estimated_collectible_volume_mid"),
    (_path_c_prod_expr * _dry_fraction_expr * _collectible_multiplier_expr).label("estimated_collectible_volume_max"),
    _path_c_prod_expr.label("estimated_wet_volume_mid"),
    ResidueFactor.moisture_content,
    ResidueFactor.processing_share,
    ResidueFactor.collectible_fraction,
).select_from(CountyAgReportRecord)\
 .join(commodity_map, commodity_map.c.pap_id == CountyAgReportRecord.primary_ag_product_id)\
 .join(Resource, Resource.id == commodity_map.c.resource_id)\
 .outerjoin(ResidueFactor, and_(
     ResidueFactor.resource_id == Resource.id,
     ResidueFactor.factor_type == "commodity",
 ))\
 .join(Place, CountyAgReportRecord.geoid == Place.geoid)\
 .outerjoin(Observation, and_(
     Observation.record_id == CountyAgReportRecord.record_id,
     Observation.record_type == "county_ag_report_record"
 ))\
 .outerjoin(Parameter, Observation.parameter_id == Parameter.id)\
 .outerjoin(Unit, Observation.unit_id == Unit.id)\
 .where(and_(
     _non_substream_filter,
     get_min_year_filter(CountyAgReportRecord.data_year),
     get_volume_resource_filter(Resource),
     func.lower(Place.county_name).in_(["san joaquin", "stanislaus", "merced"])
 ))\
 .group_by(
     Resource.id,
     Resource.name,
     CountyAgReportRecord.geoid,
     Place.county_name,
     Place.county_fips,
     Place.state_name,
     CountyAgReportRecord.data_year,
     CountyAgReportRecord.record_id,
     ResidueFactor.moisture_content,
     ResidueFactor.processing_share,
     ResidueFactor.collectible_fraction,
 ).subquery()


# Path D: Acreage-based volume estimation
# Uses USDA census harvested/bearing acres × area-type residue factors.
# Join path: UsdaCensusRecord -> ResourceUsdaCommodityMap -> Resource -> ResidueFactor (area)
#
# Acreage parameter selection (via conditional aggregation + COALESCE):
#   - Orchard crops (almonds, walnuts, grapes): 'area bearing & non-bearing'
#     preferred over 'area bearing' to include pruning/trimming from all managed trees.
#   - Field crops (cotton, wheat): 'area harvested'
#   COALESCE(bnb, bearing, harvested) picks the appropriate parameter in priority order.
#
# Resources covered (factor_type='area', matched dynamically via ResourceUsdaCommodityMap):
#   - almond branches    → almonds
#   - cotton stem mix    → cotton, upland
#   - grape stem         → grapes
#   - walnut tree sticks → walnuts, english
#   - wheat straw        → wheat
acreage_based_volumes = select(
 Resource.id.label("resource_id"),
 Resource.name.label("resource_name"),
 UsdaCensusRecord.geoid,
 Place.county_name.label("county"),
 Place.county_fips,
 Place.state_name.label("state"),
 UsdaCensusRecord.year.label("dataset_year"),
 cast(UsdaCensusRecord.id, String).label("record_id"),
 # Acreage: COALESCE(area bearing & non-bearing, area bearing, area harvested)
 _path_d_acres_expr.label("county_crop_acres"),
 # Residue factor values (COALESCE with prune_trim_yield for acreage-based estimation)
 # Most area-type resources use prune_trim_yield as the primary tons/acre factor.
 # Wheat straw uses factor_min/mid/max (0.6/0.7/0.8).
 func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_min).label("factor_min"),
 func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_mid).label("factor_mid"),
 func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_max).label("factor_max"),
 # Calculated volumes: acres × factor (NULL when factor is NULL)
 (
     _path_d_acres_expr * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_min)
 ).label("estimated_residue_volume_min"),
 (
     _path_d_acres_expr * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_mid)
 ).label("estimated_residue_volume_mid"),
 (
     _path_d_acres_expr * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_max)
 ).label("estimated_residue_volume_max"),
 literal("acreage_based").label("volume_source"),
 literal("dry_tons").label("biomass_unit"),
 # Sustainably collectible dry volumes & as-generated wet volume (#511)
 (
     _path_d_acres_expr
     * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_min)
     * _collectible_multiplier_expr
 ).label("estimated_collectible_volume_min"),
 (
     _path_d_acres_expr
     * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_mid)
     * _collectible_multiplier_expr
 ).label("estimated_collectible_volume_mid"),
 (
     _path_d_acres_expr
     * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_max)
     * _collectible_multiplier_expr
 ).label("estimated_collectible_volume_max"),
 (
     (_path_d_acres_expr * func.coalesce(ResidueFactor.prune_trim_yield, ResidueFactor.factor_mid))
     / func.nullif(_dry_fraction_expr, 0.0)
 ).label("estimated_wet_volume_mid"),
 ResidueFactor.moisture_content,
 ResidueFactor.processing_share,
 ResidueFactor.collectible_fraction,
).select_from(UsdaCensusRecord)\
.join(ResourceUsdaCommodityMap, ResourceUsdaCommodityMap.usda_commodity_id == UsdaCensusRecord.commodity_code)\
.join(Resource, Resource.id == ResourceUsdaCommodityMap.resource_id)\
.join(ResidueFactor, and_(
  ResidueFactor.resource_id == Resource.id,
  ResidueFactor.factor_type == "area"
))\
.join(Place, UsdaCensusRecord.geoid == Place.geoid)\
.outerjoin(Observation, and_(
  Observation.record_id == cast(UsdaCensusRecord.id, String),
  Observation.record_type == "usda_census_record",
))\
.outerjoin(Parameter, Observation.parameter_id == Parameter.id)\
.outerjoin(ObsUnit, Observation.unit_id == ObsUnit.id)\
.where(and_(
  _non_substream_filter,
  get_min_year_filter(UsdaCensusRecord.year),
  get_volume_resource_filter(Resource),
  func.lower(Place.county_name).in_(["san joaquin", "stanislaus", "merced"])
))\
.group_by(
  Resource.id,
  Resource.name,
  UsdaCensusRecord.geoid,
  Place.county_name,
  Place.county_fips,
  Place.state_name,
  UsdaCensusRecord.year,
  UsdaCensusRecord.id,
  ResidueFactor.prune_trim_yield,
  ResidueFactor.factor_min,
  ResidueFactor.factor_mid,
  ResidueFactor.factor_max,
  ResidueFactor.moisture_content,
  ResidueFactor.processing_share,
  ResidueFactor.collectible_fraction,
).subquery()



# Path E: Census Production-based volume estimation
# Uses USDA census production values × residue_factors (weight type).
# Silage-vs-grain guard (#507): for corn, USDA Census 'tons' is whole-plant
# corn silage (zero harvestable stover), whereas grain corn is reported in
# bushels ('bu'/'bushels') and converted at 56 lb/bu = 0.028 short tons/bu.
# Note: 56 lb/bu applies to field/grain corn (currently the only '%corn%' row
# in usda_commodity is 'corn  all'; tighten if popcorn/sweet-corn variants are added).
_CORN_BUSHEL_TO_TONS = 0.028
_is_corn_commodity = func.lower(UsdaCommodity.name).like("%corn%")
_path_e_production_expr = func.avg(
    case(
        (
            and_(
                func.lower(Parameter.name) == "production",
                _is_corn_commodity,
                func.lower(ObsUnit.name).in_(["bu", "bushels"]),
            ),
            Observation.value * _CORN_BUSHEL_TO_TONS,
        ),
        (
            and_(
                func.lower(Parameter.name) == "production",
                ~_is_corn_commodity,
                func.lower(ObsUnit.name) == "tons",
            ),
            Observation.value,
        ),
        else_=None,
    )
)
_path_e_unit_expr = func.max(
    case(
        (
            and_(
                func.lower(Parameter.name) == "production",
                _is_corn_commodity,
                func.lower(ObsUnit.name).in_(["bu", "bushels"]),
            ),
            literal("tons"),
        ),
        (
            and_(
                func.lower(Parameter.name) == "production",
                ~_is_corn_commodity,
                func.lower(ObsUnit.name) == "tons",
            ),
            ObsUnit.name,
        ),
        else_=None,
    )
)

census_production_based_volumes = select(
    Resource.id.label("resource_id"),
    Resource.name.label("resource_name"),
    UsdaCensusRecord.geoid,
    Place.county_name.label("county"),
    Place.county_fips,
    Place.state_name.label("state"),
    UsdaCensusRecord.year.label("dataset_year"),
    cast(UsdaCensusRecord.id, String).label("record_id"),
    # Aggregate observations for production volume (grain bushels -> tons for corn; tons otherwise)
    _path_e_production_expr.label("primary_product_volume"),
    # Harvested acres for the crop (census parameter is 'area harvested' in 'acres')
    _harvested_acres_expr.label("county_crop_acres"),
    # Capture unit from observations
    _path_e_unit_expr.label("volume_unit"),
    # Residue factor values
    ResidueFactor.factor_min,
    ResidueFactor.factor_mid,
    ResidueFactor.factor_max,
    # Calculated volumes (min, mid, max)
    (_path_e_production_expr * ResidueFactor.factor_min).label("estimated_residue_volume_min"),
    (_path_e_production_expr * ResidueFactor.factor_mid).label("estimated_residue_volume_mid"),
    (_path_e_production_expr * ResidueFactor.factor_max).label("estimated_residue_volume_max"),
    literal("census_production_based").label("volume_source"),
    literal("dry_tons").label("biomass_unit"),
    # Sustainably collectible dry volumes & as-generated wet volume (#511)
    (_path_e_production_expr * ResidueFactor.factor_min * _collectible_multiplier_expr).label("estimated_collectible_volume_min"),
    (_path_e_production_expr * ResidueFactor.factor_mid * _collectible_multiplier_expr).label("estimated_collectible_volume_mid"),
    (_path_e_production_expr * ResidueFactor.factor_max * _collectible_multiplier_expr).label("estimated_collectible_volume_max"),
    ((_path_e_production_expr * ResidueFactor.factor_mid) / func.nullif(_dry_fraction_expr, 0.0)).label("estimated_wet_volume_mid"),
    ResidueFactor.moisture_content,
    ResidueFactor.processing_share,
    ResidueFactor.collectible_fraction,
).select_from(UsdaCensusRecord) .join(UsdaCommodity, UsdaCensusRecord.commodity_code == UsdaCommodity.id) .join(ResourceUsdaCommodityMap, ResourceUsdaCommodityMap.usda_commodity_id == UsdaCensusRecord.commodity_code) .join(Resource, Resource.id == ResourceUsdaCommodityMap.resource_id) .join(ResidueFactor, ResidueFactor.resource_id == Resource.id) .join(Place, UsdaCensusRecord.geoid == Place.geoid) .outerjoin(Observation, and_(
     Observation.record_id == cast(UsdaCensusRecord.id, String),
     Observation.record_type == "usda_census_record"
 )) .outerjoin(Parameter, Observation.parameter_id == Parameter.id) .outerjoin(ObsUnit, Observation.unit_id == ObsUnit.id) .where(and_(
     ResidueFactor.factor_type == "weight",
     _non_substream_filter,
     get_min_year_filter(UsdaCensusRecord.year),
     get_volume_resource_filter(Resource),
     func.lower(Place.county_name).in_(["san joaquin", "stanislaus", "merced"]),
     # Only include resources that don't have production data in county ag reports
     # to avoid double counting
     ~Resource.id.in_(
         select(Resource.id)
         .join(PrimaryAgProduct, Resource.primary_ag_product_id == PrimaryAgProduct.id)
         .join(CountyAgReportRecord, CountyAgReportRecord.primary_ag_product_id == PrimaryAgProduct.id)
     )
 )) .group_by(
     Resource.id,
     Resource.name,
     UsdaCensusRecord.geoid,
     Place.county_name,
     Place.county_fips,
     Place.state_name,
     UsdaCensusRecord.year,
     UsdaCensusRecord.id,
     ResidueFactor.factor_min,
     ResidueFactor.factor_mid,
     ResidueFactor.factor_max,
     ResidueFactor.moisture_content,
     ResidueFactor.processing_share,
     ResidueFactor.collectible_fraction,
 ).subquery()

# Combined volume estimation view
# Uses UNION ALL to combine multiple paths (A, B, C, D), with precedence logic for selection
# Use row_number with stable ordering on business key to ensure deterministic IDs
# Use offsets for branch IDs to ensure global uniqueness:
# - Path A (production_based):  0
# - Path B (census_based):      10,000,000
# - Path C (commodity_direct):  20,000,000
# - Path D (acreage_based):     30,000,000
mv_biomass_volume_estimate = union_all(
    select(
        func.row_number().over(
            order_by=(
                production_based_volumes.c.resource_id,
                production_based_volumes.c.geoid,
                production_based_volumes.c.dataset_year,
                production_based_volumes.c.volume_source,
                production_based_volumes.c.resource_name,
                production_based_volumes.c.county,
                production_based_volumes.c.state
            )
        ).label("id"),
        production_based_volumes.c.resource_id,
        production_based_volumes.c.resource_name,
        production_based_volumes.c.geoid,
        production_based_volumes.c.county,
        production_based_volumes.c.county_fips,
        production_based_volumes.c.state,
        production_based_volumes.c.dataset_year,
        cast(production_based_volumes.c.primary_product_volume, Numeric).label("production_volume"),
        cast(production_based_volumes.c.county_crop_acres, Numeric).label("county_crop_acres"),
        cast(production_based_volumes.c.volume_unit, String).label("production_unit"),
        cast(production_based_volumes.c.factor_min, Numeric).label("factor_min"),
        cast(production_based_volumes.c.factor_mid, Numeric).label("factor_mid"),
        cast(production_based_volumes.c.factor_max, Numeric).label("factor_max"),
        cast(production_based_volumes.c.estimated_residue_volume_min, Numeric).label("estimated_residue_volume_min"),
        cast(production_based_volumes.c.estimated_residue_volume_mid, Numeric).label("estimated_residue_volume_mid"),
        cast(production_based_volumes.c.estimated_residue_volume_max, Numeric).label("estimated_residue_volume_max"),
        cast(production_based_volumes.c.volume_source, String).label("volume_source"),
        cast(production_based_volumes.c.biomass_unit, String).label("biomass_unit"),
        cast(production_based_volumes.c.estimated_collectible_volume_min, Numeric).label("estimated_collectible_volume_min"),
        cast(production_based_volumes.c.estimated_collectible_volume_mid, Numeric).label("estimated_collectible_volume_mid"),
        cast(production_based_volumes.c.estimated_collectible_volume_max, Numeric).label("estimated_collectible_volume_max"),
        cast(production_based_volumes.c.estimated_wet_volume_mid, Numeric).label("estimated_wet_volume_mid"),
        cast(production_based_volumes.c.moisture_content, Numeric).label("moisture_content"),
        cast(production_based_volumes.c.processing_share, Numeric).label("processing_share"),
        cast(production_based_volumes.c.collectible_fraction, Numeric).label("collectible_fraction"),
    ).select_from(production_based_volumes),
    select(
        (func.row_number().over(
            order_by=(
                census_based_volumes.c.resource_id,
                census_based_volumes.c.geoid,
                census_based_volumes.c.dataset_year,
                census_based_volumes.c.volume_source,
                census_based_volumes.c.resource_name,
                census_based_volumes.c.county,
                census_based_volumes.c.state
            )
        ) + 10000000).label("id"),
        census_based_volumes.c.resource_id,
        census_based_volumes.c.resource_name,
        census_based_volumes.c.geoid,
        census_based_volumes.c.county,
        census_based_volumes.c.county_fips,
        census_based_volumes.c.state,
        census_based_volumes.c.dataset_year,
        cast(census_based_volumes.c.bearing_acres, Numeric).label("production_volume"),
        cast(census_based_volumes.c.county_crop_acres, Numeric).label("county_crop_acres"),
        cast(census_based_volumes.c.volume_unit, String).label("production_unit"),
        cast(literal(None), Numeric).label("factor_min"),
        cast(literal(None), Numeric).label("factor_mid"),
        cast(literal(None), Numeric).label("factor_max"),
        cast(census_based_volumes.c.estimated_residue_volume_min, Numeric).label("estimated_residue_volume_min"),
        cast(census_based_volumes.c.estimated_residue_volume_mid, Numeric).label("estimated_residue_volume_mid"),
        cast(census_based_volumes.c.estimated_residue_volume_max, Numeric).label("estimated_residue_volume_max"),
        cast(census_based_volumes.c.volume_source, String).label("volume_source"),
        cast(census_based_volumes.c.biomass_unit, String).label("biomass_unit"),
        cast(census_based_volumes.c.estimated_collectible_volume_min, Numeric).label("estimated_collectible_volume_min"),
        cast(census_based_volumes.c.estimated_collectible_volume_mid, Numeric).label("estimated_collectible_volume_mid"),
        cast(census_based_volumes.c.estimated_collectible_volume_max, Numeric).label("estimated_collectible_volume_max"),
        cast(census_based_volumes.c.estimated_wet_volume_mid, Numeric).label("estimated_wet_volume_mid"),
        cast(census_based_volumes.c.moisture_content, Numeric).label("moisture_content"),
        cast(census_based_volumes.c.processing_share, Numeric).label("processing_share"),
        cast(census_based_volumes.c.collectible_fraction, Numeric).label("collectible_fraction"),
    ).select_from(census_based_volumes),
    select(
        (func.row_number().over(
            order_by=(
                commodity_direct_volumes.c.resource_id,
                commodity_direct_volumes.c.geoid,
                commodity_direct_volumes.c.dataset_year,
                commodity_direct_volumes.c.volume_source,
                commodity_direct_volumes.c.resource_name,
                commodity_direct_volumes.c.county,
                commodity_direct_volumes.c.state
            )
        ) + 20000000).label("id"),
        commodity_direct_volumes.c.resource_id,
        commodity_direct_volumes.c.resource_name,
        commodity_direct_volumes.c.geoid,
        commodity_direct_volumes.c.county,
        commodity_direct_volumes.c.county_fips,
        commodity_direct_volumes.c.state,
        commodity_direct_volumes.c.dataset_year,
        cast(commodity_direct_volumes.c.primary_product_volume, Numeric).label("production_volume"),
        cast(commodity_direct_volumes.c.county_crop_acres, Numeric).label("county_crop_acres"),
        cast(commodity_direct_volumes.c.volume_unit, String).label("production_unit"),
        cast(commodity_direct_volumes.c.factor_min, Numeric).label("factor_min"),
        cast(commodity_direct_volumes.c.factor_mid, Numeric).label("factor_mid"),
        cast(commodity_direct_volumes.c.factor_max, Numeric).label("factor_max"),
        cast(commodity_direct_volumes.c.estimated_residue_volume_min, Numeric).label("estimated_residue_volume_min"),
        cast(commodity_direct_volumes.c.estimated_residue_volume_mid, Numeric).label("estimated_residue_volume_mid"),
        cast(commodity_direct_volumes.c.estimated_residue_volume_max, Numeric).label("estimated_residue_volume_max"),
        cast(commodity_direct_volumes.c.volume_source, String).label("volume_source"),
        cast(commodity_direct_volumes.c.biomass_unit, String).label("biomass_unit"),
        cast(commodity_direct_volumes.c.estimated_collectible_volume_min, Numeric).label("estimated_collectible_volume_min"),
        cast(commodity_direct_volumes.c.estimated_collectible_volume_mid, Numeric).label("estimated_collectible_volume_mid"),
        cast(commodity_direct_volumes.c.estimated_collectible_volume_max, Numeric).label("estimated_collectible_volume_max"),
        cast(commodity_direct_volumes.c.estimated_wet_volume_mid, Numeric).label("estimated_wet_volume_mid"),
        cast(commodity_direct_volumes.c.moisture_content, Numeric).label("moisture_content"),
        cast(commodity_direct_volumes.c.processing_share, Numeric).label("processing_share"),
        cast(commodity_direct_volumes.c.collectible_fraction, Numeric).label("collectible_fraction"),
    ).select_from(commodity_direct_volumes),
    select(
        (func.row_number().over(
            order_by=(
                acreage_based_volumes.c.resource_id,
                acreage_based_volumes.c.geoid,
                acreage_based_volumes.c.dataset_year,
                acreage_based_volumes.c.volume_source,
                acreage_based_volumes.c.resource_name,
                acreage_based_volumes.c.county,
                acreage_based_volumes.c.state
            )
        ) + 30000000).label("id"),
        acreage_based_volumes.c.resource_id,
        acreage_based_volumes.c.resource_name,
        acreage_based_volumes.c.geoid,
        acreage_based_volumes.c.county,
        acreage_based_volumes.c.county_fips,
        acreage_based_volumes.c.state,
        acreage_based_volumes.c.dataset_year,
        cast(acreage_based_volumes.c.county_crop_acres, Numeric).label("production_volume"),
        cast(acreage_based_volumes.c.county_crop_acres, Numeric).label("county_crop_acres"),
        cast(literal("acres"), String).label("production_unit"),
        cast(acreage_based_volumes.c.factor_min, Numeric).label("factor_min"),
        cast(acreage_based_volumes.c.factor_mid, Numeric).label("factor_mid"),
        cast(acreage_based_volumes.c.factor_max, Numeric).label("factor_max"),
        cast(acreage_based_volumes.c.estimated_residue_volume_min, Numeric).label("estimated_residue_volume_min"),
        cast(acreage_based_volumes.c.estimated_residue_volume_mid, Numeric).label("estimated_residue_volume_mid"),
        cast(acreage_based_volumes.c.estimated_residue_volume_max, Numeric).label("estimated_residue_volume_max"),
        cast(acreage_based_volumes.c.volume_source, String).label("volume_source"),
        cast(acreage_based_volumes.c.biomass_unit, String).label("biomass_unit"),
        cast(acreage_based_volumes.c.estimated_collectible_volume_min, Numeric).label("estimated_collectible_volume_min"),
        cast(acreage_based_volumes.c.estimated_collectible_volume_mid, Numeric).label("estimated_collectible_volume_mid"),
        cast(acreage_based_volumes.c.estimated_collectible_volume_max, Numeric).label("estimated_collectible_volume_max"),
        cast(acreage_based_volumes.c.estimated_wet_volume_mid, Numeric).label("estimated_wet_volume_mid"),
        cast(acreage_based_volumes.c.moisture_content, Numeric).label("moisture_content"),
        cast(acreage_based_volumes.c.processing_share, Numeric).label("processing_share"),
        cast(acreage_based_volumes.c.collectible_fraction, Numeric).label("collectible_fraction"),
    ).select_from(acreage_based_volumes),
    select(
        (func.row_number().over(
            order_by=(
                census_production_based_volumes.c.resource_id,
                census_production_based_volumes.c.geoid,
                census_production_based_volumes.c.dataset_year,
                census_production_based_volumes.c.volume_source,
                census_production_based_volumes.c.resource_name,
                census_production_based_volumes.c.county,
                census_production_based_volumes.c.state
            )
        ) + 40000000).label("id"),
        census_production_based_volumes.c.resource_id,
        census_production_based_volumes.c.resource_name,
        census_production_based_volumes.c.geoid,
        census_production_based_volumes.c.county,
        census_production_based_volumes.c.county_fips,
        census_production_based_volumes.c.state,
        census_production_based_volumes.c.dataset_year,
        cast(census_production_based_volumes.c.primary_product_volume, Numeric).label("production_volume"),
        cast(census_production_based_volumes.c.county_crop_acres, Numeric).label("county_crop_acres"),
        cast(census_production_based_volumes.c.volume_unit, String).label("production_unit"),
        cast(census_production_based_volumes.c.factor_min, Numeric).label("factor_min"),
        cast(census_production_based_volumes.c.factor_mid, Numeric).label("factor_mid"),
        cast(census_production_based_volumes.c.factor_max, Numeric).label("factor_max"),
        cast(census_production_based_volumes.c.estimated_residue_volume_min, Numeric).label("estimated_residue_volume_min"),
        cast(census_production_based_volumes.c.estimated_residue_volume_mid, Numeric).label("estimated_residue_volume_mid"),
        cast(census_production_based_volumes.c.estimated_residue_volume_max, Numeric).label("estimated_residue_volume_max"),
        cast(census_production_based_volumes.c.volume_source, String).label("volume_source"),
        cast(census_production_based_volumes.c.biomass_unit, String).label("biomass_unit"),
        cast(census_production_based_volumes.c.estimated_collectible_volume_min, Numeric).label("estimated_collectible_volume_min"),
        cast(census_production_based_volumes.c.estimated_collectible_volume_mid, Numeric).label("estimated_collectible_volume_mid"),
        cast(census_production_based_volumes.c.estimated_collectible_volume_max, Numeric).label("estimated_collectible_volume_max"),
        cast(census_production_based_volumes.c.estimated_wet_volume_mid, Numeric).label("estimated_wet_volume_mid"),
        cast(census_production_based_volumes.c.moisture_content, Numeric).label("moisture_content"),
        cast(census_production_based_volumes.c.processing_share, Numeric).label("processing_share"),
        cast(census_production_based_volumes.c.collectible_fraction, Numeric).label("collectible_fraction"),
    ).select_from(census_production_based_volumes)
)
