"""mv_parameters.py

Parameter data dictionary (`biocirv_public.mv_parameters`).

Grain:
    One row per `(analysis_type, parameter_name, unit_name)` observed in the
    inlined `_base_observations.mv_analytical_observations` SQLAlchemy query,
    providing curated public parameter definitions and Stage 1 dataset coverage
    counts.

Description Precedence:
    Curated Stage 1 definitions (`CURATED_PARAMETER_DESCRIPTIONS` and
    `CURATED_ICP_ELEMENTS_DESCRIPTION`) take precedence for the core Stage 1
    parameters and ICP-OES elements, falling back to `Parameter.description`
    from the database for any other parameter.

Required index:
    CREATE UNIQUE INDEX idx_mv_biocirv_parameters_key
    ON biocirv_public.mv_parameters (analysis_type, parameter_name, unit_name)
"""

from __future__ import annotations

from sqlalchemy import and_, case, func, literal, select

from ._base_observations import mv_analytical_observations

# Curated Stage 1 parameter definitions for the BioCirV Living Dataset data dictionary.
CURATED_PARAMETER_DESCRIPTIONS: dict[str, str] = {
    "moisture": (
        "The proportion of the sample that is water, determined from the mass lost "
        "during oven drying. Moisture is important because it affects sample weight "
        "and is used to express other results on a dry-mass basis."
    ),
    "total solids": (
        "The portion of the original sample remaining after moisture is removed by "
        "drying; it represents the sample's dry matter. Inferred from the drying "
        "measurement: total solids are generally the complement of moisture when "
        "both are reported as percentages of the original sample."
    ),
    "ash": (
        "The non-combustible inorganic residue remaining after the sample is heated "
        "in a muffle furnace. Ash represents mineral and other inorganic material "
        "rather than organic biomass."
    ),
    "volatile solids": (
        "The fraction of sample mass that is lost when heated at high temperature, "
        "reflecting material that volatilizes or decomposes under the test "
        "conditions. In the cited proximate protocol this is termed volatile matter "
        "and is measured using a 950 °C heating step; it should therefore be "
        "interpreted in the context of that specific method."
    ),
    "glucose": (
        "The concentration of the free glucose monomer measured in the liquid "
        "hydrolysate by HPLC after acid hydrolysis. It indicates glucose released "
        "from carbohydrate polymers in the biomass."
    ),
    "glucan": (
        "The estimated amount of glucose-containing structural polysaccharide in "
        "the original biomass, principally cellulose. It is calculated from "
        "measured glucose after hydrolysis, with appropriate conversion and "
        "recovery corrections."
    ),
    "xylose": (
        "The concentration of the free xylose monomer measured in the liquid "
        "hydrolysate by HPLC after acid hydrolysis. It indicates xylose released "
        "from hemicellulose-derived carbohydrates."
    ),
    "xylan": (
        "The estimated amount of xylose-containing structural polysaccharide in "
        "the original biomass, commonly a major hemicellulose component. It is "
        "calculated from measured xylose after hydrolysis, with appropriate "
        "conversion and recovery corrections."
    ),
    "lignin": (
        "The non-carbohydrate, aromatic structural material in plant biomass that "
        "contributes rigidity and resistance to degradation. In this workflow, "
        "lignin reflects acid-insoluble material retained after hydrolysis, "
        "corrected for residual ash, together with acid-soluble lignin measured in "
        "the hydrolysate."
    ),
}

CURATED_ICP_ELEMENTS_DESCRIPTION = (
    "Individual elemental concentrations—such as mineral nutrients or metals—"
    "measured after ash is digested in nitric acid and analyzed by ICP-OES. "
    "Together, these results describe the inorganic elemental composition of the "
    "biomass ash or other prepared sample."
)

_obs = mv_analytical_observations.subquery("obs_for_parameters")
_norm_param = func.lower(func.trim(_obs.c.parameter_name))

_analysis_label_expr = case(
    (_obs.c.analysis_type == "proximate", literal("Proximate")),
    (_obs.c.analysis_type == "compositional", literal("Compositional")),
    (_obs.c.analysis_type == "icp", literal("ICP-OES")),
    else_=_obs.c.analysis_type,
)

_parameter_description_expr = case(
    (
        and_(
            _obs.c.analysis_type.in_(("proximate", "compositional")),
            _norm_param == "moisture",
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["moisture"]),
    ),
    (
        and_(
            _obs.c.analysis_type.in_(("proximate", "compositional")),
            _norm_param == "total solids",
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["total solids"]),
    ),
    (
        and_(
            _obs.c.analysis_type.in_(("proximate", "compositional")),
            _norm_param.in_(("ash", "ash solids")),
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["ash"]),
    ),
    (
        and_(
            _obs.c.analysis_type == "proximate",
            _norm_param.in_(("volatile solids", "volatile matter")),
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["volatile solids"]),
    ),
    (
        and_(
            _obs.c.analysis_type == "compositional",
            _norm_param == "glucose",
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["glucose"]),
    ),
    (
        and_(
            _obs.c.analysis_type == "compositional",
            _norm_param == "glucan",
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["glucan"]),
    ),
    (
        and_(
            _obs.c.analysis_type == "compositional",
            _norm_param == "xylose",
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["xylose"]),
    ),
    (
        and_(
            _obs.c.analysis_type == "compositional",
            _norm_param == "xylan",
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["xylan"]),
    ),
    (
        and_(
            _obs.c.analysis_type == "compositional",
            _norm_param.in_(("lignin", "lignin+")),
        ),
        literal(CURATED_PARAMETER_DESCRIPTIONS["lignin"]),
    ),
    (
        _obs.c.analysis_type == "icp",
        literal(CURATED_ICP_ELEMENTS_DESCRIPTION),
    ),
    else_=func.max(func.nullif(func.trim(_obs.c.parameter_description), "")),
)

mv_parameters = (
    select(
        _obs.c.analysis_type,
        _analysis_label_expr.label("analysis_label"),
        _obs.c.parameter_name,
        _obs.c.unit_name,
        _parameter_description_expr.label("parameter_description"),
        func.count(func.distinct(_obs.c.resource_name)).label("resource_count"),
        func.count().label("observation_count"),
    )
    .select_from(_obs)
    .group_by(
        _obs.c.analysis_type,
        _obs.c.parameter_name,
        _obs.c.unit_name,
    )
)
