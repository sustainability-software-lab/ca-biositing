"""Modular BioCirV Dashboard Compiler, Shared Constants & Replicate-Key Foundation.

Provides:
- Dual-mode Jinja2 + content-hashed static asset compilation (`compiler.py`)
  supporting self-contained standalone HTML exports (`mode="standalone"`) and
  multi-page content-hashed portal deployment (`mode="portal"`).
- Canonical analytical domain definitions, IUPAC element symbols, external URLs,
  and statistical QC thresholds (`constants.py`).
- Canonical 6-part (and legacy 4-part) replicate group key construction and
  matching utilities (`replicate_keys.py`).
"""

from __future__ import annotations

from analysis.dashboards.build_suite import (
    build_portal_suite,
    prune_stale_portal_assets,
)
from analysis.dashboards.compiler import (
    DASHBOARDS_PACKAGE_DIR,
    DEFAULT_CORE_CSS_FILES,
    DEFAULT_CORE_JS_FILES,
    STATIC_ROOT,
    TEMPLATES_ROOT,
    DashboardCompiler,
    PageBuildSpec,
    concatenate_static_files,
    content_sha8,
    emit_portal_page,
    escape_json_for_html_script,
    get_shared_core_css,
    get_shared_core_js,
    render_bug_report_modal_html,
    render_shared_modals_html,
    render_standalone_html,
    validate_html_inline_scripts,
    validate_js_syntax,
)
from analysis.dashboards.constants import (
    ANALYSIS_TABLE_MAP,
    CANONICAL_DOMAIN_LOOKUP,
    CANONICAL_DOMAIN_SLUGS,
    CHEMICAL_SYMBOLS,
    DIXON_MIN_RSD_PCT,
    DOMAIN_DEFS,
    DOMAIN_SLUG_TO_RECORD_TABLE,
    GITHUB_ISSUES_NEW_URL,
    GITHUB_REPO_SLUG,
    HIGH_RSD_THRESHOLD_PCT,
    ICP_TRACE_CUTOFF_PPM,
    IUPAC_ELEMENT_SYMBOLS,
    PLOTLY_CDN_URL,
    PROXIMATE_CLOSURE_MAX_PCT,
    PROXIMATE_CLOSURE_MIN_PCT,
    PROXIMATE_CLOSURE_PARAMETERS,
    PROXIMATE_COMPONENT_BUCKET_MAP,
    TAILWIND_CDN_URL,
    XRF_TRACE_CUTOFF_PCT,
    DomainDef,
)
from analysis.dashboards.replicate_keys import (
    canonical_domain_slug,
    compute_canonical_method_signature,
    group_context_label,
    matches_replicate_group_key,
    normalize_replicate_group_key,
    proximate_component_bucket,
    resolve_record_table,
)

__all__ = [
    "ANALYSIS_TABLE_MAP",
    "CANONICAL_DOMAIN_LOOKUP",
    "CANONICAL_DOMAIN_SLUGS",
    "CHEMICAL_SYMBOLS",
    "DASHBOARDS_PACKAGE_DIR",
    "DEFAULT_CORE_CSS_FILES",
    "DEFAULT_CORE_JS_FILES",
    "DIXON_MIN_RSD_PCT",
    "DOMAIN_DEFS",
    "DOMAIN_SLUG_TO_RECORD_TABLE",
    "DashboardCompiler",
    "DomainDef",
    "GITHUB_ISSUES_NEW_URL",
    "GITHUB_REPO_SLUG",
    "HIGH_RSD_THRESHOLD_PCT",
    "ICP_TRACE_CUTOFF_PPM",
    "IUPAC_ELEMENT_SYMBOLS",
    "PLOTLY_CDN_URL",
    "PROXIMATE_CLOSURE_MAX_PCT",
    "PROXIMATE_CLOSURE_MIN_PCT",
    "PROXIMATE_CLOSURE_PARAMETERS",
    "PROXIMATE_COMPONENT_BUCKET_MAP",
    "PageBuildSpec",
    "STATIC_ROOT",
    "TAILWIND_CDN_URL",
    "TEMPLATES_ROOT",
    "XRF_TRACE_CUTOFF_PCT",
    "build_portal_suite",
    "canonical_domain_slug",
    "compute_canonical_method_signature",
    "concatenate_static_files",
    "content_sha8",
    "emit_portal_page",
    "escape_json_for_html_script",
    "get_shared_core_css",
    "get_shared_core_js",
    "group_context_label",
    "matches_replicate_group_key",
    "normalize_replicate_group_key",
    "proximate_component_bucket",
    "prune_stale_portal_assets",
    "render_bug_report_modal_html",
    "render_shared_modals_html",
    "render_standalone_html",
    "resolve_record_table",
    "validate_html_inline_scripts",
    "validate_js_syntax",
]
