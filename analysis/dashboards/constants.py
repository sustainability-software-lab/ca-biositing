"""Canonical constants for the modular BioCirV dashboard compiler and analytical suite.

Provides the single Python source of truth for external repository/CDN URLs,
the 10 Aim 1 & Aim 2 analytical domain definitions, IUPAC chemical element
symbol normalization, and statistical QC / trace-abundance screening thresholds.
"""

from __future__ import annotations

from collections.abc import Iterable
import warnings
from typing import Any, TypedDict


class DomainDef(TypedDict):
    """Metadata descriptor for one of the 10 Aim 1 & Aim 2 analytical domains."""

    key: str
    slug: str
    label: str
    analysisType: str
    analysis_type: str
    record_table: str
    tab: str
    aim: str


GITHUB_REPO_SLUG: str = "sustainability-software-lab/ca-biositing"
GITHUB_ISSUES_NEW_URL: str = f"https://github.com/{GITHUB_REPO_SLUG}/issues/new"

PLOTLY_CDN_URL: str = "https://cdn.plot.ly/plotly-2.32.0.min.js"
TAILWIND_CDN_URL: str = "https://cdn.tailwindcss.com"

DOMAIN_DEFS: tuple[DomainDef, ...] = (
    {
        "key": "proximate",
        "slug": "proximate",
        "label": "Proximate",
        "analysisType": "Proximate Analysis",
        "analysis_type": "Proximate Analysis",
        "record_table": "proximate_record",
        "tab": "proximate",
        "aim": "aim1",
    },
    {
        "key": "calorimetry",
        "slug": "calorimetry",
        "label": "Calorimetry",
        "analysisType": "Calorimetry",
        "analysis_type": "Calorimetry",
        "record_table": "calorimetry_record",
        "tab": "proximate",
        "aim": "aim1",
    },
    {
        "key": "compositional",
        "slug": "compositional",
        "label": "Compositional",
        "analysisType": "Compositional Analysis",
        "analysis_type": "Compositional Analysis",
        "record_table": "compositional_record",
        "tab": "compositional",
        "aim": "aim1",
    },
    {
        "key": "ultimate",
        "slug": "ultimate",
        "label": "Ultimate",
        "analysisType": "Ultimate Analysis",
        "analysis_type": "Ultimate Analysis",
        "record_table": "ultimate_record",
        "tab": "compositional",
        "aim": "aim1",
    },
    {
        "key": "xrd",
        "slug": "xrd",
        "label": "XRD",
        "analysisType": "XRD Crystallinity",
        "analysis_type": "XRD Crystallinity",
        "record_table": "xrd_record",
        "tab": "compositional",
        "aim": "aim1",
    },
    {
        "key": "icp",
        "slug": "icp",
        "label": "ICP",
        "analysisType": "ICP-OES / ICP-MS",
        "analysis_type": "ICP-OES / ICP-MS",
        "record_table": "icp_record",
        "tab": "elemental",
        "aim": "aim1",
    },
    {
        "key": "xrf",
        "slug": "xrf",
        "label": "XRF",
        "analysisType": "XRF Elemental",
        "analysis_type": "XRF Elemental",
        "record_table": "xrf_record",
        "tab": "elemental",
        "aim": "aim1",
    },
    {
        "key": "pretreatment",
        "slug": "pretreatment",
        "label": "Pretreatment",
        "analysisType": "Pretreatment",
        "analysis_type": "Pretreatment",
        "record_table": "pretreatment_record",
        "tab": "pretreatment",
        "aim": "aim2",
    },
    {
        "key": "fermentation",
        "slug": "fermentation",
        "label": "Fermentation",
        "analysisType": "Fermentation",
        "analysis_type": "Fermentation",
        "record_table": "fermentation_record",
        "tab": "fermentation",
        "aim": "aim2",
    },
    {
        "key": "gasification",
        "slug": "gasification",
        "label": "Gasification",
        "analysisType": "Gasification",
        "analysis_type": "Gasification",
        "record_table": "gasification_record",
        "tab": "fermentation",
        "aim": "aim2",
    },
)

CANONICAL_DOMAIN_SLUGS: tuple[str, ...] = (
    "proximate",
    "ultimate",
    "compositional",
    "calorimetry",
    "xrd",
    "icp",
    "xrf",
    "pretreatment",
    "fermentation",
    "gasification",
)

ANALYSIS_TABLE_MAP: dict[str, str] = {
    "Proximate Analysis": "proximate_record",
    "Ultimate Analysis": "ultimate_record",
    "Compositional Analysis": "compositional_record",
    "ICP Analysis": "icp_record",
    "Calorimetry Analysis": "calorimetry_record",
    "Fermentation": "fermentation_record",
    "Pretreatment": "pretreatment_record",
    "Gasification": "gasification_record",
    "XRD": "xrd_record",
    "XRF": "xrf_record",
}

DOMAIN_SLUG_TO_RECORD_TABLE: dict[str, str] = {
    "proximate": "proximate_record",
    "ultimate": "ultimate_record",
    "compositional": "compositional_record",
    "icp": "icp_record",
    "calorimetry": "calorimetry_record",
    "fermentation": "fermentation_record",
    "pretreatment": "pretreatment_record",
    "gasification": "gasification_record",
    "xrd": "xrd_record",
    "xrf": "xrf_record",
}

CANONICAL_DOMAIN_LOOKUP: dict[str, str] = {
    "proximate analysis": "proximate",
    "proximate": "proximate",
    "ultimate analysis": "ultimate",
    "ultimate": "ultimate",
    "compositional analysis": "compositional",
    "compositional": "compositional",
    "calorimetry": "calorimetry",
    "calorimetry analysis": "calorimetry",
    "calorimetry_xrd": "calorimetry",
    "xrd": "xrd",
    "xrd analysis": "xrd",
    "xrd crystallinity": "xrd",
    "icp": "icp",
    "icp-oes / icp-ms": "icp",
    "icp elemental analysis": "icp",
    "icp analysis": "icp",
    "xrf": "xrf",
    "xrf elemental": "xrf",
    "xrf elemental analysis": "xrf",
    "xrf analysis": "xrf",
    "ash": "xrf",
    "pretreatment": "pretreatment",
    "pretreatment & hydrolysis": "pretreatment",
    "fermentation": "fermentation",
    "fermentation (bioconversion)": "fermentation",
    "gasification": "gasification",
}

IUPAC_ELEMENT_SYMBOLS: tuple[str, ...] = (
    "H",
    "He",
    "Li",
    "Be",
    "B",
    "C",
    "N",
    "O",
    "F",
    "Ne",
    "Na",
    "Mg",
    "Al",
    "Si",
    "P",
    "S",
    "Cl",
    "Ar",
    "K",
    "Ca",
    "Sc",
    "Ti",
    "V",
    "Cr",
    "Mn",
    "Fe",
    "Co",
    "Ni",
    "Cu",
    "Zn",
    "Ga",
    "Ge",
    "As",
    "Se",
    "Br",
    "Kr",
    "Rb",
    "Sr",
    "Y",
    "Zr",
    "Nb",
    "Mo",
    "Tc",
    "Ru",
    "Rh",
    "Pd",
    "Ag",
    "Cd",
    "In",
    "Sn",
    "Sb",
    "T" "e",  # Tellurium (Z=52; split literal avoids codespell false positive)
    "I",
    "Xe",
    "Cs",
    "Ba",
    "La",
    "Ce",
    "Pr",
    "Nd",
    "Pm",
    "Sm",
    "Eu",
    "Gd",
    "Tb",
    "Dy",
    "Ho",
    "Er",
    "Tm",
    "Yb",
    "Lu",
    "Hf",
    "Ta",
    "W",
    "Re",
    "Os",
    "Ir",
    "Pt",
    "Au",
    "Hg",
    "Tl",
    "Pb",
    "Bi",
    "Po",
    "At",
    "Rn",
)

CHEMICAL_SYMBOLS: dict[str, str] = {
    sym.lower(): sym for sym in IUPAC_ELEMENT_SYMBOLS
}

PROXIMATE_CLOSURE_PARAMETERS: frozenset[str] = frozenset(
    {
        "ash",
        "ash solids",
        "volatile solids",
        "volatile matter",
        "fixed carbon",
        "moisture",
    }
)

PROXIMATE_COMPONENT_BUCKET_MAP: dict[str, str] = {
    "moisture": "moisture",
    "ash": "ash",
    "ash solids": "ash",
    "volatile solids": "volatile_solids",
    "volatile matter": "volatile_solids",
    "fixed carbon": "fixed_carbon",
}

ICP_TRACE_CUTOFF_PPM: float = 100.0
XRF_TRACE_CUTOFF_PCT: float = 0.5
DIXON_MIN_RSD_PCT: float = 10.0
HIGH_RSD_THRESHOLD_PCT: float = 20.0
PROXIMATE_CLOSURE_MIN_PCT: float = 95.0
PROXIMATE_CLOSURE_MAX_PCT: float = 105.0

BIOCIRV_PUBLIC_ZENODO_CONCEPT_DOI: str = "10.5281/zenodo.25077528"


def get_public_release_config() -> dict[str, Any]:
    """Return the canonical Stage 1 `biocirv_public` release filter specification.

    Imports directly from `ca_biositing.datamodels.biocirv_public_views` and
    `ca_biositing.datamodels.data_portal_views.common` so the dashboard filter
    stays in lockstep with the 3 materialized views (`mv_analytical_summary`,
    `mv_resources`, `mv_parameters`) and the Zenodo Living Analytical Dataset.
    """
    try:
        from ca_biositing.datamodels.biocirv_public_views import (
            BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES,
            BIOCIRV_PUBLIC_ALLOWED_RESOURCES,
            BIOCIRV_PUBLIC_SCHEMA,
            BIOCIRV_PUBLIC_VIEW_NAMES,
        )
        from ca_biositing.datamodels.data_portal_views.common import (
            COMPOSITIONAL_GLUCAN_PARAMETERS,
            COMPOSITIONAL_SUM_MAX,
            COMPOSITIONAL_SUM_MIN,
            COMPOSITIONAL_XYLAN_PARAMETERS,
            EXCLUDED_EXPERIMENTS,
            EXCLUDED_PROVIDERS,
            EXCLUDED_RESOURCES,
            ICP_MAX_PPM,
            MAX_REPLICATE_RSD_PERCENT,
            PROXIMATE_FURNACE_PARAMETERS,
            PROXIMATE_ROOT_PARAMETERS,
            PROXIMATE_SUM_MAX,
            PROXIMATE_SUM_MIN,
            RSD_PPM_UNITS,
            RSD_TRACE_FLOOR_PPM,
            RSD_ZERO_MEAN_EPSILON,
        )
    except ImportError as exc:
        warnings.warn(
            f"ca_biositing.datamodels unavailable ({exc}); falling back to built-in Stage 1 biocirv_public defaults.",
            RuntimeWarning,
            stacklevel=2,
        )
        BIOCIRV_PUBLIC_SCHEMA = "biocirv_public"
        BIOCIRV_PUBLIC_VIEW_NAMES = (
            "mv_analytical_summary",
            "mv_resources",
            "mv_parameters",
        )
        BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES = ("proximate", "compositional", "icp")
        BIOCIRV_PUBLIC_ALLOWED_RESOURCES = (
            "almond shells",
            "almond hulls",
            "almond branches",
            "grape pomace",
            "grape stem",
            "walnut shells",
            "walnut tree sticks",
        )
        EXCLUDED_RESOURCES = [
            "sargassum",
            "#n/a",
            "n/a",
            "",
            "lab media",
            "alfalfa",
            "almond hulls and shells mix",
            "almond shells and hulls mix",
            "almond woodchips",
        ]
        EXCLUDED_PROVIDERS = ["jaguar"]
        EXCLUDED_EXPERIMENTS = ["icp27kh"]
        ICP_MAX_PPM = 500_000
        PROXIMATE_SUM_MIN, PROXIMATE_SUM_MAX = 95, 105
        COMPOSITIONAL_SUM_MIN, COMPOSITIONAL_SUM_MAX = 40, 105
        MAX_REPLICATE_RSD_PERCENT = 20.0
        RSD_ZERO_MEAN_EPSILON = 1e-12
        RSD_TRACE_FLOOR_PPM = 100.0
        RSD_PPM_UNITS = ("ppm", "mg/kg", "ug/g", "µg/g")
        PROXIMATE_ROOT_PARAMETERS = ("moisture", "total solids")
        PROXIMATE_FURNACE_PARAMETERS = (
            "ash",
            "ash solids",
            "volatile solids",
            "fixed carbon",
        )
        COMPOSITIONAL_GLUCAN_PARAMETERS = ("glucan", "glucose")
        COMPOSITIONAL_XYLAN_PARAMETERS = ("xylan", "xylose")

    return {
        "schema": str(BIOCIRV_PUBLIC_SCHEMA),
        "views": [str(v) for v in BIOCIRV_PUBLIC_VIEW_NAMES],
        "allowed_analysis_types": [
            str(t).strip().lower() for t in BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES
        ],
        "allowed_resources": [
            str(r).strip().lower() for r in BIOCIRV_PUBLIC_ALLOWED_RESOURCES
        ],
        "excluded_resources": sorted(
            {str(r).strip().lower() for r in EXCLUDED_RESOURCES}
        ),
        "excluded_providers": sorted(
            {str(p).strip().lower() for p in EXCLUDED_PROVIDERS}
        ),
        "excluded_experiments": sorted(
            {str(e).strip().lower() for e in EXCLUDED_EXPERIMENTS}
        ),
        "icp_max_ppm": float(ICP_MAX_PPM),
        "proximate_sum_min": float(PROXIMATE_SUM_MIN),
        "proximate_sum_max": float(PROXIMATE_SUM_MAX),
        "compositional_sum_min": float(COMPOSITIONAL_SUM_MIN),
        "compositional_sum_max": float(COMPOSITIONAL_SUM_MAX),
        "max_replicate_rsd_percent": float(MAX_REPLICATE_RSD_PERCENT),
        "rsd_zero_mean_epsilon": float(RSD_ZERO_MEAN_EPSILON),
        "rsd_trace_floor_ppm": float(RSD_TRACE_FLOOR_PPM),
        "rsd_ppm_units": [str(u).strip().lower() for u in RSD_PPM_UNITS],
        "proximate_root_parameters": [
            str(p).strip().lower() for p in PROXIMATE_ROOT_PARAMETERS
        ],
        "proximate_furnace_parameters": [
            str(p).strip().lower() for p in PROXIMATE_FURNACE_PARAMETERS
        ],
        "compositional_glucan_parameters": [
            str(p).strip().lower() for p in COMPOSITIONAL_GLUCAN_PARAMETERS
        ],
        "compositional_xylan_parameters": [
            str(p).strip().lower() for p in COMPOSITIONAL_XYLAN_PARAMETERS
        ],
        "zenodo_concept_doi": BIOCIRV_PUBLIC_ZENODO_CONCEPT_DOI,
    }


def scope_public_release_config_for_slice(
    cfg: dict[str, Any],
    surviving_resources: Iterable[str] | None,
    surviving_providers: Iterable[str] | None = None,
    surviving_experiments: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Scope `public_release` metadata to surviving slice entities without leaking others.

    - `allowed_resources` is intersected with `surviving_resources`.
    - `excluded_resources` is cleared (the allowlist already blocks non-release resources).
    - `excluded_providers` and `excluded_experiments` retain ONLY rules matching providers
      or experiments already present in the sliced rows — preventing both data leakage of
      absent internal names and false-positive `in_biocirv_public` marks on `jaguar` /
      `icp27kh` rows inside a released-resource slice.
    """
    scoped = dict(cfg)
    if surviving_resources is not None:
        keep = {str(r).strip().lower() for r in surviving_resources if str(r).strip()}
        scoped["allowed_resources"] = [
            r
            for r in (cfg.get("allowed_resources") or [])
            if str(r).strip().lower() in keep
        ]
    scoped["excluded_resources"] = []
    if surviving_providers is not None:
        keep_prov = {
            str(p).strip().lower() for p in surviving_providers if str(p).strip()
        }
        scoped["excluded_providers"] = [
            p
            for p in (cfg.get("excluded_providers") or [])
            if str(p).strip().lower() in keep_prov
        ]
    else:
        scoped["excluded_providers"] = []
    if surviving_experiments is not None:
        keep_exp = {
            str(e).strip().lower() for e in surviving_experiments if str(e).strip()
        }
        scoped["excluded_experiments"] = [
            ex
            for ex in (cfg.get("excluded_experiments") or [])
            if str(ex).strip().lower() in keep_exp
        ]
    else:
        scoped["excluded_experiments"] = []
    return scoped
