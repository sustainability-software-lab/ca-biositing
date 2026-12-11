"""Canonical constants for the modular BioCirV dashboard compiler and analytical suite.

Provides the single Python source of truth for external repository/CDN URLs,
the 10 Aim 1 & Aim 2 analytical domain definitions, IUPAC chemical element
symbol normalization, and statistical QC / trace-abundance screening thresholds.
"""

from __future__ import annotations

from typing import TypedDict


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
