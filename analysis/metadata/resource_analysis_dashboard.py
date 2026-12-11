"""Modular Multi-Resource Analytical & Bioconversion Dashboard Suite (v2).

Compiles Page 1 (`metadata/resource_analysis_dashboard.html`) and Page 2
(`metadata/resource_qc_outlier_dashboard.html`) via `analysis.dashboards.DashboardCompiler`
from external Jinja2 templates and modular CSS/JS assets in both `standalone` and `portal` modes.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
from typing import Any
from urllib.parse import urlencode

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analysis.dashboards import (  # noqa: E402
    DashboardCompiler,
    PageBuildSpec,
    escape_json_for_html_script,
    get_shared_core_css,
    get_shared_core_js,
    render_shared_modals_html,
)
from analysis.dashboards.constants import (  # noqa: E402
    GITHUB_ISSUES_NEW_URL,
    get_public_release_config,
    scope_public_release_config_for_slice,
)

try:
    from analysis.metadata.resource_insights_engine import DEFAULT_SIDECAR_PATH, build_resource_insights
except ImportError:
    from resource_insights_engine import DEFAULT_SIDECAR_PATH, build_resource_insights  # type: ignore[no-redef]

DEFAULT_OUTPUT_DIR = REPO_ROOT / "exports" / "plots" / "metadata"

SHARED_CSS: str = get_shared_core_css()
SHARED_SLICE_AND_BUG_MODALS_HTML: str = render_shared_modals_html()
SHARED_SLICE_AND_BUG_MODALS_JS: str = get_shared_core_js()

PAGE_1_SPEC = PageBuildSpec(
    page_id="characterization", template_name="pages/characterization.html.j2",
    output_rel_path="metadata/resource_analysis_dashboard.html",
    css_files=("css/pages/characterization.css",), js_files=("js/pages/characterization.js",),
    data_bundle_rel_path="metadata/dashboard_bundle.json",
)
PAGE_2_SPEC = PageBuildSpec(
    page_id="qc_outlier", template_name="pages/qc_outlier.html.j2",
    output_rel_path="metadata/resource_qc_outlier_dashboard.html",
    css_files=("css/pages/qc_outlier.css",), js_files=("js/pages/qc_outlier.js",),
    data_bundle_rel_path="metadata/dashboard_bundle.json",
)


def build_github_bug_issue_url(
    title: str, category: str = "UI / Chart Rendering Bug", description: str = "",
    expected_behavior: str = "", page: str = "Page 1 — Characterization & AI Brief",
    resource: str = "", domain_tab: str = "", qc_filter: str = "pass",
    query_string: str = "", reporter_email: str = "", repo_issues_url: str = GITHUB_ISSUES_NEW_URL,
) -> str:
    """Build a pre-populated GitHub issue creation URL with structured diagnostic context."""
    clean_title = title.strip() or f"[BioCirV Dashboard] {category} ({resource or 'all resources'})"
    body_lines = [
        "### Bug / Issue Report — BioCirV Resource & QC Dashboard Suite", "", f"**Category:** {category}", "",
        "#### Description & Steps to Reproduce",
        description.strip() or "_Please describe what happened and the steps to reproduce._", "",
        "#### Expected Behavior",
        expected_behavior.strip() or "_Please describe what you expected to see._", "",
        "#### Auto-Captured Dashboard Diagnostic State", "| Field | Value |", "| :--- | :--- |",
        f"| **Dashboard Page** | `{page}` |", f"| **Active Resource** | `{resource or 'N/A'}` |",
        f"| **Active Domain / Tab** | `{domain_tab or 'N/A'}` |", f"| **Active QC Filter** | `{qc_filter or 'pass'}` |",
        f"| **URL Query String** | `{query_string or '(none)'}` |",
    ]
    if reporter_email.strip():
        body_lines.append(f"| **Reporter** | `{reporter_email.strip()}` |")
    return f"{repo_issues_url}?{urlencode({'title': clean_title, 'labels': 'bug,dashboard-qc', 'body': chr(10).join(body_lines)})}"


def _normalize_qc_statuses(slice_qc_status: Sequence[str] | str | None) -> set[str] | None:
    """Normalize a QC status filter specification into a set of allowed lowercase statuses."""
    if slice_qc_status is None:
        return None
    raw = slice_qc_status.split(",") if isinstance(slice_qc_status, str) else slice_qc_status
    tokens = [str(t).strip().lower() for t in raw if str(t).strip()]
    if not tokens or "all" in tokens:
        return None
    allowed: set[str] = set()
    for token in tokens:
        if token in ("pass", "qc_pass"):
            allowed.add("pass")
        elif token in ("fail", "qc_fail"):
            allowed.add("fail")
        elif token in ("unscored", "provisional", "unknown"):
            allowed.update({"unscored", "provisional", "unknown", ""})
        else:
            allowed.add(token)
    return allowed


def load_ca_counties_lookup() -> dict[str, str]:
    """Load canonical GEOID -> County Name mapping from data/static/ca_counties.geojson."""
    lookup: dict[str, str] = {"06000": "California (Statewide)"}
    geojson_path = REPO_ROOT / "data" / "static" / "ca_counties.geojson"
    if geojson_path.exists():
        try:
            geo = json.loads(geojson_path.read_text(encoding="utf-8"))
            for feat in geo.get("features", []):
                props = feat.get("properties", {})
                geoid = str(props.get("GEOID") or props.get("geoid") or "").strip()
                raw_name = str(props.get("display_name") or props.get("NAME") or props.get("name") or props.get("county_name") or "").strip()
                raw_name = raw_name[: -len(" County")].strip() if raw_name.endswith(" County") else raw_name
                if geoid and raw_name:
                    lookup[geoid] = raw_name.title() if raw_name.islower() else raw_name
        except Exception:
            pass
    return lookup


def _normalize_filter_list(spec: Sequence[str] | str | None) -> list[str]:
    """Normalize a filter specification into a deduplicated list of lowercase tokens."""
    if spec is None:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in spec.split(",") if isinstance(spec, str) else list(spec):
        tok = str(item or "").strip().lower()
        if tok and tok != "all" and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def prepare_dashboard_payload(
    raw_payload: dict[str, Any],
    insights_sidecar: dict[str, Any],
    single_resource: str | Sequence[str] | None = None,
    exclude_analyst: bool = False,
    slice_qc_status: Sequence[str] | str | None = None,
    qc_statuses: Sequence[str] | str | None = None,
    collaborator_slice_mode: bool | None = None,
    resources: Sequence[str] | str | None = None,
    prepared_samples: Sequence[str] | str | None = None,
    field_samples: Sequence[str] | str | None = None,
    parameters: Sequence[str] | str | None = None,
    methods: Sequence[str] | str | None = None,
    slice_pages: Sequence[str] | str | None = None,
    date_type: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
) -> dict[str, Any]:
    """Filter or anonymize the payload and bundle AI insights for HTML/JSON embedding."""
    payload = deepcopy(raw_payload)
    str_cols: list[str] = payload["str_cols"]
    dicts: dict[str, list[str]] = payload["dicts"]
    allowed_qc = _normalize_qc_statuses(qc_statuses if qc_statuses is not None else slice_qc_status)

    target_resources = _normalize_filter_list(resources if resources is not None else single_resource)
    target_res_set = set(target_resources)
    single_resource_val = target_resources[0] if len(target_resources) == 1 else None
    target_ps_list, target_fs_list = _normalize_filter_list(prepared_samples), _normalize_filter_list(field_samples)
    target_param_list, target_method_list = _normalize_filter_list(parameters), _normalize_filter_list(methods)
    target_ps_set, target_fs_set = set(target_ps_list), set(target_fs_list)
    target_param_set, target_method_set = set(target_param_list), set(target_method_list)

    norm_date_type = str(date_type or "any").strip().lower()
    if norm_date_type not in ("collected", "run", "any"):
        norm_date_type = "any"
    norm_from_date = str(from_date or "").strip()[:10] or None
    norm_to_date = str(to_date or "").strip()[:10] or None
    if norm_from_date and norm_to_date and norm_from_date > norm_to_date:
        norm_from_date, norm_to_date = norm_to_date, norm_from_date
    has_date_filter = bool(norm_from_date or norm_to_date)

    norm_pages = [p for p in _normalize_filter_list(slice_pages) if p in ("char", "explorer", "qc")]
    has_any_slice_filter = bool(
        target_res_set or target_ps_set or target_fs_set or target_param_set
        or target_method_set or has_date_filter or norm_pages
    )
    if collaborator_slice_mode is None:
        collaborator_slice_mode = has_any_slice_filter
    if collaborator_slice_mode and not norm_pages:
        norm_pages = ["char", "explorer"]

    if exclude_analyst and "analyst" in dicts:
        dicts["analyst"] = ["—" if a not in ("Unassigned", "") else a for a in dicts["analyst"]]
        for ps in payload.get("prepared_samples", []):
            ps["preparer"] = "—"

    res_col_idx = str_cols.index("resource_name") + 1 if "resource_name" in str_cols else -1
    for col_key, target_set in (("resource_name", target_res_set), ("prepared_sample", target_ps_set), ("field_sample", target_fs_set)):
        if target_set and col_key in str_cols:
            c_idx = str_cols.index(col_key) + 1
            matching = {i for i, v in enumerate(dicts[col_key]) if str(v).strip().lower() in target_set}
            payload["rows"] = [r for r in payload["rows"] if r[c_idx] in matching]

    if target_param_set and "parameter" in str_cols:
        p_idx, p_dict = str_cols.index("parameter") + 1, dicts["parameter"]
        u_idx, u_dict = (str_cols.index("unit") + 1 if "unit" in str_cols else -1), dicts.get("unit", [])

        def _matches_param(row: list[Any]) -> bool:
            p_str = str(p_dict[row[p_idx]] if row[p_idx] < len(p_dict) else "").strip().lower()
            if p_str in target_param_set:
                return True
            if u_idx > 0 and row[u_idx] < len(u_dict):
                u_str = str(u_dict[row[u_idx]]).strip().lower()
                return bool(u_str and f"{p_str} ({u_str})" in target_param_set)
            return False

        payload["rows"] = [r for r in payload["rows"] if _matches_param(r)]

    if target_method_set:
        m_specs = [(str_cols.index(c) + 1, dicts.get(c, [])) for c in ("prep_method", "pt_method", "eh_method", "strain", "experiment", "vessel") if c in str_cols]
        if m_specs:
            payload["rows"] = [
                r for r in payload["rows"]
                if any(r[c_i] < len(c_d) and str(c_d[r[c_i]]).strip().lower() in target_method_set for c_i, c_d in m_specs)
            ]

    if has_date_filter:
        fs_dates = {
            str(fs.get("name") or "").strip().lower(): str(fs.get("collected_at") or "").strip()[:10]
            for fs in payload.get("field_samples", [])
            if str(fs.get("name") or "").strip() and str(fs.get("collected_at") or "").strip()
        }
        ps_dates, ps_fs_map = {}, {}
        for ps in payload.get("prepared_samples", []):
            pn = str(ps.get("name") or "").strip().lower()
            pd_val = str(ps.get("prep_date") or "").strip()[:10]
            fn = str(ps.get("field_sample_name") or ps.get("field_sample") or "").strip().lower()
            if pn and pd_val:
                ps_dates[pn] = pd_val
            if pn and fn:
                ps_fs_map[pn] = fn
        ps_idx = str_cols.index("prepared_sample") + 1 if "prepared_sample" in str_cols else -1
        fs_idx = str_cols.index("field_sample") + 1 if "field_sample" in str_cols else -1
        ps_dict, fs_dict, exp_date_idx = dicts.get("prepared_sample", []), dicts.get("field_sample", []), len(str_cols) + 3

        def _in_range(d_val: str) -> bool:
            return bool(d_val) and (not norm_from_date or d_val >= norm_from_date) and (not norm_to_date or d_val <= norm_to_date)

        def _matches_date(row: list[Any]) -> bool:
            ps_name = str(ps_dict[row[ps_idx]]).strip().lower() if ps_idx > 0 and row[ps_idx] < len(ps_dict) else ""
            fs_name = (str(fs_dict[row[fs_idx]]).strip().lower() if fs_idx > 0 and row[fs_idx] < len(fs_dict) else "") or ps_fs_map.get(ps_name, "")
            col_date, prep_raw = fs_dates.get(fs_name, ""), ps_dates.get(ps_name, "")
            exp_raw = str(row[exp_date_idx] or "").strip()[:10] if len(row) > exp_date_idx else ""
            run_date = exp_raw or prep_raw
            if norm_date_type == "collected":
                return _in_range(col_date)
            if norm_date_type == "run":
                return _in_range(run_date) or _in_range(prep_raw)
            return _in_range(col_date) or _in_range(run_date) or _in_range(prep_raw)

        payload["rows"] = [r for r in payload["rows"] if _matches_date(r)]

    if allowed_qc is not None and "qc_status" in str_cols:
        qc_idx = str_cols.index("qc_status") + 1
        matching_qc = {i for i, sv in enumerate(dicts["qc_status"]) if str(sv).strip().lower() in allowed_qc}
        payload["rows"] = [r for r in payload["rows"] if r[qc_idx] in matching_qc]

    surviving_res_set: set[str] | None = None
    if target_res_set:
        surviving_res_set = set(target_res_set)
    elif (target_ps_set or target_fs_set or target_param_set or target_method_set or has_date_filter) and res_col_idx > 0:
        res_dict = dicts["resource_name"]
        surviving_res_set = {str(res_dict[r[res_col_idx]]).strip().lower() for r in payload["rows"] if r[res_col_idx] < len(res_dict)}

    if surviving_res_set is not None:
        payload["resources"] = [r for r in payload.get("resources", []) if str(r.get("name", "")).strip().lower() in surviving_res_set]
        payload["field_samples"] = [fs for fs in payload.get("field_samples", []) if str(fs.get("resource_name") or fs.get("resource") or "").strip().lower() in surviving_res_set]
        payload["prepared_samples"] = [ps for ps in payload.get("prepared_samples", []) if str(ps.get("resource_name") or ps.get("resource") or "").strip().lower() in surviving_res_set]
        payload["excluded_resources"] = [er for er in payload.get("excluded_resources", []) if str(er).strip().lower() in surviving_res_set]
        filtered_insights = deepcopy({k: v for k, v in insights_sidecar.get("resources", {}).items() if k.strip().lower() in surviving_res_set})
    else:
        filtered_insights = deepcopy(insights_sidecar.get("resources", {}))

    if target_ps_set:
        payload["prepared_samples"] = [ps for ps in payload.get("prepared_samples", []) if str(ps.get("name", "")).strip().lower() in target_ps_set]
        if not target_fs_set:
            linked_fs = {str(ps.get("field_sample_name") or ps.get("field_sample") or "").strip().lower() for ps in payload.get("prepared_samples", [])} - {""}
            if "field_sample" in str_cols:
                fs_idx, fs_dict = str_cols.index("field_sample") + 1, dicts["field_sample"]
                linked_fs |= {str(fs_dict[r[fs_idx]]).strip().lower() for r in payload["rows"] if r[fs_idx] < len(fs_dict)} - {""}
            payload["field_samples"] = [fs for fs in payload.get("field_samples", []) if str(fs.get("name", "")).strip().lower() in linked_fs]

    if target_fs_set:
        payload["field_samples"] = [fs for fs in payload.get("field_samples", []) if str(fs.get("name", "")).strip().lower() in target_fs_set]

    if has_date_filter and "prepared_sample" in str_cols and "field_sample" in str_cols:
        ps_idx, fs_idx = str_cols.index("prepared_sample") + 1, str_cols.index("field_sample") + 1
        ps_dict, fs_dict = dicts["prepared_sample"], dicts["field_sample"]
        surviving_ps = {str(ps_dict[r[ps_idx]]).strip().lower() for r in payload["rows"] if r[ps_idx] < len(ps_dict)} - {""}
        surviving_fs = {str(fs_dict[r[fs_idx]]).strip().lower() for r in payload["rows"] if r[fs_idx] < len(fs_dict)} - {""}
        payload["prepared_samples"] = [ps for ps in payload.get("prepared_samples", []) if str(ps.get("name", "")).strip().lower() in surviving_ps]
        for ps in payload["prepared_samples"]:
            fn = str(ps.get("field_sample_name") or ps.get("field_sample") or "").strip().lower()
            if fn:
                surviving_fs.add(fn)
        payload["field_samples"] = [fs for fs in payload.get("field_samples", []) if str(fs.get("name", "")).strip().lower() in surviving_fs]

    if has_any_slice_filter or allowed_qc is not None or collaborator_slice_mode:
        new_dicts: dict[str, list[str]] = {}
        col_index_maps: list[dict[int, int]] = []
        for col_idx, col_name in enumerate(str_cols):
            old_list = dicts[col_name]
            used_old = sorted({r[col_idx + 1] for r in payload["rows"]})
            new_list = [old_list[old_i] for old_i in used_old]
            if col_name == "resource_name" and target_resources:
                existing_lower = {str(n).strip().lower() for n in new_list}
                old_by_lower = {str(n).strip().lower(): n for n in old_list}
                for tr in target_resources:
                    tr_low = str(tr).strip().lower()
                    if tr_low and tr_low not in existing_lower:
                        new_list.append(old_by_lower.get(tr_low, tr))
                        existing_lower.add(tr_low)
            new_dicts[col_name] = new_list
            col_index_maps.append({old_i: new_i for new_i, old_i in enumerate(used_old)})

        payload["rows"] = [[r[0], *(col_index_maps[i][r[i + 1]] for i in range(len(str_cols))), *r[len(str_cols) + 1 :]] for r in payload["rows"]]
        dicts = new_dicts
        payload["dicts"] = dicts

    slice_qc_list = sorted(allowed_qc - {""}) if allowed_qc is not None else ["all"]
    fs_prov_by_name: dict[str, str] = {}
    for fs in payload.get("field_samples", []):
        p_code = str(fs.get("provider_code") or fs.get("provider") or "unknown").strip() or "unknown"
        fs["provider"] = fs["provider_code"] = p_code
        if str(fs.get("name") or "").strip():
            fs_prov_by_name[str(fs.get("name")).strip()] = p_code
    for ps in payload.get("prepared_samples", []):
        parent_fn = str(ps.get("field_sample_name") or ps.get("field_sample") or "").strip()
        p_code = str(ps.get("provider_code") or ps.get("provider") or fs_prov_by_name.get(parent_fn) or "unknown").strip() or "unknown"
        ps["provider"] = ps["provider_code"] = p_code

    if surviving_res_set is not None or collaborator_slice_mode or has_any_slice_filter:
        prov_keep = {str(p).strip().lower() for p in dicts.get("provider", []) if str(p).strip()}
        payload["excluded_providers"] = [ep for ep in payload.get("excluded_providers", []) if str(ep).strip().lower() in prov_keep]

    base_public_release = payload.get("public_release") or get_public_release_config()
    if surviving_res_set is not None or collaborator_slice_mode:
        effective_public_release = scope_public_release_config_for_slice(
            base_public_release,
            surviving_res_set,
            surviving_providers=dicts.get("provider", []),
            surviving_experiments=dicts.get("experiment", []),
        )
    else:
        effective_public_release = base_public_release

    return {
        "generated_utc": payload.get("generated_utc", ""),
        "excluded_resources": payload.get("excluded_resources", []),
        "excluded_providers": payload.get("excluded_providers", []),
        "public_release": effective_public_release,
        "exclude_analyst_default": exclude_analyst,
        "single_resource": single_resource_val,
        "slice_resources": target_resources,
        "slice_pages": norm_pages if norm_pages else ["char", "explorer", "qc"],
        "slice_date_type": norm_date_type,
        "slice_from_date": norm_from_date,
        "slice_to_date": norm_to_date,
        "slice_filters": {
            "resources": target_resources,
            "prepared_samples": target_ps_list,
            "field_samples": target_fs_list,
            "parameters": target_param_list,
            "methods": target_method_list,
            "date_type": norm_date_type,
            "from_date": norm_from_date,
            "to_date": norm_to_date,
        },
        "slice_qc_statuses": slice_qc_list,
        "collaborator_slice_mode": bool(collaborator_slice_mode),
        "str_cols": str_cols,
        "dicts": dicts,
        "rows": payload["rows"],
        "resources": payload.get("resources", []),
        "field_samples": payload.get("field_samples", []),
        "prepared_samples": payload.get("prepared_samples", []),
        "county_lookup": load_ca_counties_lookup(),
        "catalog_medians": insights_sidecar.get("catalog_medians", {}),
        "insights": filtered_insights,
    }


def _resolve_resource_and_title(bundle: dict[str, Any], requested_default: str) -> tuple[str, str]:
    """Resolve effective default resource and HTML `<title>` prefix without synthetic fallback data."""
    single_res = bundle.get("single_resource")
    slice_res = bundle.get("slice_resources") or []
    dict_res = (bundle.get("dicts") or {}).get("resource_name") or []
    if single_res:
        return str(single_res).lower(), str(single_res).title()
    if slice_res:
        lower_slice = {str(r).lower() for r in slice_res}
        eff = requested_default.lower() if requested_default and requested_default.lower() in lower_slice else str(slice_res[0]).lower()
        return eff, (f"{len(slice_res)}-Resource Slice" if len(slice_res) > 1 else str(slice_res[0]).title())
    if dict_res:
        lower_set = {str(x).lower() for x in dict_res}
        eff = requested_default.lower() if requested_default and requested_default.lower() in lower_set else str(dict_res[0]).lower()
        return eff, "All-Resources"
    return "", "All-Resources"


def build_analysis_dashboard_html(
    bundle: dict[str, Any],
    default_resource: str = "almond hulls",
    qc_page_filename: str = "resource_qc_outlier_dashboard.html",
) -> str:
    """Compile Page 1 (Characterization & AI Brief) as a self-contained standalone HTML string."""
    eff_default, title_prefix = _resolve_resource_and_title(bundle, default_resource)
    return DashboardCompiler().render_standalone_html(
        PAGE_1_SPEC,
        payload=bundle,
        template_ctx={
            "title_prefix": title_prefix,
            "default_resource": eff_default,
            "default_resource_json": escape_json_for_html_script(eff_default),
            "qc_page_filename": qc_page_filename,
        },
    )


def build_qc_outlier_dashboard_html(
    bundle: dict[str, Any],
    default_resource: str = "almond hulls",
    char_page_filename: str = "resource_analysis_dashboard.html",
) -> str:
    """Compile Page 2 (Statistical QC & Lab Notes Audit) as a self-contained standalone HTML string."""
    eff_default, title_prefix = _resolve_resource_and_title(bundle, default_resource)
    return DashboardCompiler().render_standalone_html(
        PAGE_2_SPEC,
        payload=bundle,
        template_ctx={
            "title_prefix": title_prefix,
            "default_resource": eff_default,
            "default_resource_json": escape_json_for_html_script(eff_default),
            "char_page_filename": char_page_filename,
        },
    )


def emit_analysis_portal_pages(
    bundle: dict[str, Any],
    *,
    portal_root: Path,
    shared_data_cache: dict[str, Path] | None = None,
    default_resource: str = "almond hulls",
    char_page_filename: str = "resource_analysis_dashboard.html",
    qc_page_filename: str = "resource_qc_outlier_dashboard.html",
    compiler: DashboardCompiler | None = None,
) -> tuple[Path, Path]:
    """Emit Page 1 and Page 2 in `mode="portal"` sharing a single hashed `metadata/dashboard_bundle.<sha8>.json`."""
    active_compiler = compiler or DashboardCompiler()
    cache = shared_data_cache if shared_data_cache is not None else {}
    eff_default, title_prefix = _resolve_resource_and_title(bundle, default_resource)
    p1_spec = PAGE_1_SPEC if char_page_filename == "resource_analysis_dashboard.html" else replace(PAGE_1_SPEC, output_rel_path=f"metadata/{char_page_filename}")
    p2_spec = PAGE_2_SPEC if qc_page_filename == "resource_qc_outlier_dashboard.html" else replace(PAGE_2_SPEC, output_rel_path=f"metadata/{qc_page_filename}")
    base_ctx = {
        "title_prefix": title_prefix,
        "default_resource": eff_default,
        "default_resource_json": escape_json_for_html_script(eff_default),
    }
    char_path = active_compiler.emit_portal_page(
        p1_spec, portal_root=portal_root, payload=bundle, shared_data_cache=cache,
        template_ctx={**base_ctx, "qc_page_filename": qc_page_filename},
    )
    qc_path = active_compiler.emit_portal_page(
        p2_spec, portal_root=portal_root, payload=bundle, shared_data_cache=cache,
        template_ctx={**base_ctx, "char_page_filename": char_page_filename},
    )
    return char_path, qc_path


def build_collaborator_slice_html(
    raw_payload: dict[str, Any], insights_sidecar: dict[str, Any],
    resource_name: str | Sequence[str] | None = None, qc_statuses: Sequence[str] | str = ("pass",),
    exclude_analyst: bool = True, *, resources: Sequence[str] | str | None = None,
    prepared_samples: Sequence[str] | str | None = None, field_samples: Sequence[str] | str | None = None,
    parameters: Sequence[str] | str | None = None, methods: Sequence[str] | str | None = None,
    slice_pages: Sequence[str] | str | None = None, date_type: str = "any",
    from_date: str | None = None, to_date: str | None = None,
) -> str:
    """Build a standalone, leak-free single- or multi-resource HTML slice for external collaborators."""
    bundle = prepare_dashboard_payload(
        raw_payload, insights_sidecar,
        single_resource=resource_name if isinstance(resource_name, str) and resources is None else None,
        resources=resources if resources is not None else resource_name,
        exclude_analyst=exclude_analyst, slice_qc_status=qc_statuses, collaborator_slice_mode=True,
        prepared_samples=prepared_samples, field_samples=field_samples, parameters=parameters,
        methods=methods, slice_pages=slice_pages, date_type=date_type, from_date=from_date, to_date=to_date,
    )
    slice_res_list = bundle.get("slice_resources") or []
    if slice_res_list:
        default_res = str(slice_res_list[0]).strip().lower()
    elif isinstance(resource_name, str) and resource_name.strip():
        default_res = resource_name.strip().lower()
    else:
        dict_res = bundle.get("dicts", {}).get("resource_name") or []
        default_res = str(dict_res[0]).strip().lower() if dict_res else ""
    return build_analysis_dashboard_html(bundle, default_resource=default_res)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the 2-page Resource Characterization + Statistical QC Dashboard Suite.")
    parser.add_argument("--from-snapshot", type=Path, default=None, help="Path to JSON snapshot.")
    parser.add_argument("--sidecar", type=Path, default=DEFAULT_SIDECAR_PATH, help="Path to AI insights sidecar JSON.")
    parser.add_argument("--write-sidecar", action="store_true", help="Persist computed sidecar JSON when missing.")
    parser.add_argument("--output", type=Path, default=None, help="Explicit output file path for Page 1 HTML.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for Page 1 & 2 HTML.")
    parser.add_argument("--artifact-dir", type=Path, default=None, help="Optional directory to mirror generated HTML.")
    parser.add_argument("--single-resource", type=str, default=None, help="Single-resource collaborator filter.")
    parser.add_argument("--slice-resource", type=str, default=None, help="Resource name for standalone slice export.")
    parser.add_argument("--slice-qc-status", type=str, default=None, help="Comma-separated QC statuses for slice.")
    parser.add_argument("--slice-output", type=Path, default=None, help="Explicit output path for --slice-resource.")
    parser.add_argument("--exclude-analyst", action="store_true", help="Mask analyst emails for external sharing.")
    parser.add_argument("--mode", choices=("standalone", "portal"), default="standalone", help="Compilation mode.")
    parser.add_argument("--portal-root", type=Path, default=None, help="Portal root directory when --mode=portal.")
    args = parser.parse_args()

    if args.from_snapshot is not None:
        raw_payload = json.loads(args.from_snapshot.read_text(encoding="utf-8"))
    else:
        try:
            from analysis.metadata.resource_explorer_dashboard import fetch_all_resource_data
        except ImportError:
            from resource_explorer_dashboard import fetch_all_resource_data  # type: ignore[no-redef]
        raw_payload = fetch_all_resource_data()

    if args.sidecar.exists():
        insights_sidecar = json.loads(args.sidecar.read_text(encoding="utf-8"))
    else:
        insights_sidecar = build_resource_insights(raw_payload)
        if args.write_sidecar:
            args.sidecar.parent.mkdir(parents=True, exist_ok=True)
            args.sidecar.write_text(json.dumps(insights_sidecar, indent=2), encoding="utf-8")

    out_dir = args.output.parent if args.output is not None else args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.slice_resource:
        qc_spec = args.slice_qc_status if args.slice_qc_status is not None else "pass"
        slice_html = build_collaborator_slice_html(
            raw_payload, insights_sidecar, resource_name=args.slice_resource, qc_statuses=qc_spec, exclude_analyst=True
        )
        slug = args.slice_resource.strip().lower().replace(" ", "_")
        slice_file = args.slice_output or args.output or (out_dir / f"{slug}_collaborator_slice.html")
        slice_file.parent.mkdir(parents=True, exist_ok=True)
        slice_file.write_text(slice_html, encoding="utf-8")
        print(f"Wrote Collaborator Slice HTML ({args.slice_resource}, qc={qc_spec}): {slice_file}")
        return

    bundle = prepare_dashboard_payload(
        raw_payload, insights_sidecar,
        single_resource=args.single_resource, exclude_analyst=args.exclude_analyst, slice_qc_status=args.slice_qc_status,
    )
    if args.single_resource:
        slug = args.single_resource.strip().lower().replace(" ", "_")
        char_name = args.output.name if args.output is not None else f"{slug}_analysis_dashboard.html"
        qc_name = f"{slug}_qc_outlier_dashboard.html"
    else:
        char_name = args.output.name if args.output is not None else "resource_analysis_dashboard.html"
        qc_name = "resource_qc_outlier_dashboard.html"

    if args.mode == "portal":
        resolved_root = args.portal_root or (out_dir.parent if out_dir.name == "metadata" else out_dir)
        char_file, qc_file = emit_analysis_portal_pages(
            bundle, portal_root=resolved_root, char_page_filename=char_name, qc_page_filename=qc_name
        )
        print(f"Emitted Portal Page 1: {char_file} ({char_file.stat().st_size / 1024:.1f} KB)")
        print(f"Emitted Portal Page 2: {qc_file} ({qc_file.stat().st_size / 1024:.1f} KB)")
        return

    char_html = build_analysis_dashboard_html(bundle, qc_page_filename=qc_name)
    qc_html = build_qc_outlier_dashboard_html(bundle, char_page_filename=char_name)
    char_file = args.output if args.output is not None else (out_dir / char_name)
    qc_file = out_dir / qc_name
    char_file.write_text(char_html, encoding="utf-8")
    qc_file.write_text(qc_html, encoding="utf-8")
    print(f"Wrote Page 1 (Characterization & AI Brief): {char_file} ({char_file.stat().st_size / 1024:.1f} KB)")
    print(f"Wrote Page 2 (Statistical QC & Lab Notes Audit): {qc_file} ({qc_file.stat().st_size / 1024:.1f} KB)")

    if args.artifact_dir is not None:
        args.artifact_dir.mkdir(parents=True, exist_ok=True)
        for fname, html_content in [(char_name, char_html), (qc_name, qc_html)]:
            art_file = args.artifact_dir / fname
            art_file.write_text(html_content, encoding="utf-8")
            print(f"Mirrored to {art_file}")


if __name__ == "__main__":
    main()
