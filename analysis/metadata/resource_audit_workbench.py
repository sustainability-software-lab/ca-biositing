#!/usr/bin/env python3
"""Product 4: Dual-mode Resource QC & Data Audit Workbench generator.

Builds ``exports/plots/metadata/resource_audit_workbench.html`` (standalone or
portal mode) from a compact dashboard data snapshot (``--from-snapshot``).
Cross-links seamlessly with Page 2 (Statistical Snapshot) and Page 3
(Interactive Data Visualizer) via shared 6-part replicate group keys and
``BroadcastChannel("biocirv_qc_decisions")``.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import sys
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parents[1]
for _sys_entry in (str(_REPO_ROOT), str(_SCRIPT_DIR)):
    if _sys_entry not in sys.path:
        sys.path.insert(0, _sys_entry)

from analysis.dashboards.compiler import DashboardCompiler, PageBuildSpec  # noqa: E402
from analysis.dashboards.constants import (  # noqa: E402
    ANALYSIS_TABLE_MAP,
    CANONICAL_DOMAIN_LOOKUP,
    CANONICAL_DOMAIN_SLUGS,
    DOMAIN_SLUG_TO_RECORD_TABLE,
    PROXIMATE_CLOSURE_PARAMETERS,
    PROXIMATE_COMPONENT_BUCKET_MAP,
)
from analysis.dashboards.replicate_keys import (  # noqa: E402
    canonical_domain_slug,
    compute_canonical_method_signature,
    group_context_label,
    matches_replicate_group_key,
    normalize_replicate_group_key,
    proximate_component_bucket,
    resolve_record_table,
)
from resource_insights_engine import _check_abundance_cutoff  # noqa: E402

DEFAULT_SNAPSHOT_PATH = Path("exports/plots/metadata/dashboard_data_snapshot.json")
DEFAULT_OUTPUT_PATH = Path("exports/plots/metadata/resource_audit_workbench.html")

PRODUCT_4_SPEC = PageBuildSpec(
    page_id="audit_workbench",
    template_name="pages/audit_workbench.html.j2",
    output_rel_path="metadata/resource_audit_workbench.html",
    css_files=("css/pages/audit_workbench.css",),
    js_files=("js/pages/audit_workbench.js",),
    include_core_assets=True,
    include_plotly=True,
    data_bundle_rel_path="metadata/workbench_payload.json",
)

__all__ = [
    "ANALYSIS_TABLE_MAP",
    "CANONICAL_DOMAIN_LOOKUP",
    "CANONICAL_DOMAIN_SLUGS",
    "DEFAULT_OUTPUT_PATH",
    "DEFAULT_SNAPSHOT_PATH",
    "DOMAIN_SLUG_TO_RECORD_TABLE",
    "PRODUCT_4_SPEC",
    "PROXIMATE_CLOSURE_PARAMETERS",
    "PROXIMATE_COMPONENT_BUCKET_MAP",
    "build_resource_audit_workbench",
    "build_workbench_payload",
    "canonical_domain_slug",
    "compute_canonical_method_signature",
    "emit_workbench_portal_page",
    "group_context_label",
    "load_snapshot",
    "main",
    "matches_replicate_group_key",
    "normalize_replicate_group_key",
    "parse_args",
    "proximate_component_bucket",
    "render_workbench_html",
    "resolve_record_table",
    "unpack_snapshot_records",
]


def _fetch_live_resource_data() -> dict[str, Any]:
    """Import and invoke fetch_all_resource_data without permanently mutating sys.path."""
    try:
        from analysis.metadata.resource_explorer_dashboard import fetch_all_resource_data
    except ImportError:
        parent_dir = str(Path(__file__).resolve().parent)
        added = parent_dir not in sys.path
        if added:
            sys.path.insert(0, parent_dir)
        try:
            from resource_explorer_dashboard import (  # type: ignore[import-not-found,no-redef]
                fetch_all_resource_data,
            )
        finally:
            if added and parent_dir in sys.path:
                sys.path.remove(parent_dir)
    return fetch_all_resource_data()


def load_snapshot(snapshot_path: Path) -> dict[str, Any]:
    """Load a dashboard data snapshot JSON file from disk, or fetch live from PostgreSQL."""
    resolved = snapshot_path.expanduser().resolve()
    default_resolved = DEFAULT_SNAPSHOT_PATH.expanduser().resolve()
    if not resolved.exists() and (
        snapshot_path == DEFAULT_SNAPSHOT_PATH or resolved == default_resolved
    ):
        try:
            print("Snapshot not found on disk; querying PostgreSQL for Product 4 QC Audit Workbench...")
            live_data = _fetch_live_resource_data()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            resolved.write_text(json.dumps(live_data, separators=(",", ":")), encoding="utf-8")
            return live_data
        except Exception as exc:
            fallback_fixture = _REPO_ROOT / "tests" / "fixtures" / "minimal_dashboard_snapshot.json"
            print(f"Warning: could not fetch live data ({exc}); falling back to {fallback_fixture}.")
            if fallback_fixture.exists():
                resolved = fallback_fixture
    if not resolved.exists():
        raise FileNotFoundError(f"Dashboard snapshot not found: {resolved}")
    with resolved.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or "rows" not in data:
        raise ValueError(f"Invalid dashboard snapshot structure in {resolved}: missing 'rows'")
    return data


def _infer_record_table(analysis_type: str) -> str:
    return resolve_record_table(analysis_type)


def unpack_snapshot_records(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Decode compact dictionary-encoded rows from the snapshot into flat dicts."""
    str_cols: list[str] = list(snapshot.get("str_cols", []))
    dicts: dict[str, list[str]] = snapshot.get("dicts", {})
    rows: list[list[Any]] = snapshot.get("rows", [])
    records: list[dict[str, Any]] = []
    num_str_cols = len(str_cols)

    for raw_row in rows:
        if not isinstance(raw_row, list) or len(raw_row) < num_str_cols + 3:
            continue
        decoded: dict[str, Any] = {"record_id": str(raw_row[0])}
        for idx, col_name in enumerate(str_cols):
            dict_idx = raw_row[idx + 1]
            col_values = dicts.get(col_name, [])
            decoded[col_name] = (
                col_values[dict_idx]
                if isinstance(dict_idx, int) and 0 <= dict_idx < len(col_values)
                else ""
            )

        replicate_no = raw_row[num_str_cols + 1]
        raw_value = raw_row[num_str_cols + 2]
        exp_date = raw_row[num_str_cols + 3] if len(raw_row) > num_str_cols + 3 else ""
        raw_time_h = raw_row[num_str_cols + 4] if len(raw_row) > num_str_cols + 4 else None
        try:
            numeric_value = float(raw_value) if raw_value is not None else None
        except (TypeError, ValueError):
            numeric_value = None

        decoded["replicate_no"] = int(replicate_no) if isinstance(replicate_no, (int, float)) else 1
        decoded["value"] = numeric_value
        decoded["exp_date"] = str(exp_date or "")
        decoded["time_h"] = raw_time_h
        decoded["parameter_name"] = decoded.get("parameter", "")
        decoded["record_table"] = resolve_record_table(decoded.get("analysis_type", ""))
        ctx_method = group_context_label(decoded)
        decoded["group_context_label"] = ctx_method
        decoded["replicate_group_key"] = normalize_replicate_group_key(
            resource_name=decoded.get("resource_name", ""),
            prepared_sample=decoded.get("prepared_sample", ""),
            analysis_type=decoded.get("analysis_type", ""),
            parameter=decoded.get("parameter", ""),
            prep_method=ctx_method,
            experiment=decoded.get("experiment", ""),
        )
        records.append(decoded)
    return records


def _compute_quantiles(values: list[float]) -> dict[str, float]:
    """Compute summary statistics and Tukey IQR fences for a numeric value list."""
    if not values:
        keys = ("mean", "std", "within_sd", "median", "q1", "q3", "iqr", "lower_fence", "upper_fence", "min", "max", "rsd_pct")
        return {"count": 0, **{k: 0.0 for k in keys}}

    ordered = sorted(values)
    n = len(ordered)
    mean_val = statistics.fmean(ordered)
    std_val = statistics.stdev(ordered) if n >= 2 else 0.0
    median_val = statistics.median(ordered)
    if n >= 4:
        q = statistics.quantiles(ordered, n=4, method="inclusive")
        q1, q3 = q[0], q[2]
    elif n >= 2:
        q1, q3 = ordered[0], ordered[-1]
    else:
        q1 = q3 = ordered[0]

    iqr = max(0.0, q3 - q1)
    rsd_pct = abs(std_val / mean_val) * 100.0 if n >= 2 and abs(mean_val) > 1e-12 else 0.0
    rounded_std = round(std_val, 4)
    return {
        "count": n, "mean": round(mean_val, 4), "std": rounded_std, "within_sd": rounded_std,
        "median": round(median_val, 4), "q1": round(q1, 4), "q3": round(q3, 4),
        "iqr": round(iqr, 4), "lower_fence": round(q1 - 1.5 * iqr, 4),
        "upper_fence": round(q3 + 1.5 * iqr, 4), "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4), "rsd_pct": round(rsd_pct, 2),
    }


def _method_stratum_key(rec: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """Return method-stratified key (resource_name, analysis_type, parameter, prep_method, unit)."""
    ctx = rec.get("group_context_label")
    ctx_method = ctx if ctx is not None else group_context_label(rec)
    return (
        str(rec.get("resource_name", "")).strip().lower(),
        canonical_domain_slug(rec.get("analysis_type", "")),
        str(rec.get("parameter") or rec.get("parameter_name") or "").strip().lower(),
        str(ctx_method or "").strip().lower(),
        str(rec.get("unit", "")).strip().lower(),
    )


def build_workbench_payload(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Build the normalized payload embedded into or fetched by the Product 4 workbench."""
    records = unpack_snapshot_records(snapshot)
    generated_utc = str(
        snapshot.get("generated_utc") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    param_values_by_res: dict[str, list[float]] = defaultdict(list)
    param_values_global: dict[str, list[float]] = defaultdict(list)
    groups_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sample_params_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    stratum_sample_values: dict[tuple[str, str, str, str, str], dict[str, list[float]]] = (
        defaultdict(lambda: defaultdict(list))
    )

    for rec in records:
        val = rec.get("value")
        if val is None or (isinstance(val, float) and math.isnan(val)):
            continue
        fval = float(val)
        param_values_by_res[f"{rec['resource_name']}::{rec['analysis_type']}::{rec['parameter']}"].append(fval)
        param_values_global[f"{rec['analysis_type']}::{rec['parameter']}"].append(fval)
        groups_map[rec["replicate_group_key"]].append(rec)
        stratum_sample_values[_method_stratum_key(rec)][str(rec.get("prepared_sample", "")).strip().lower()].append(fval)

    between_stats_by_stratum: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    for stratum_key, sample_vals_map in stratum_sample_values.items():
        sample_means = [statistics.fmean(svals) for svals in sample_vals_map.values() if svals]
        k_groups = len(sample_means)
        if k_groups >= 2:
            mean_of_means = statistics.fmean(sample_means)
            raw_between_sd = statistics.stdev(sample_means)
            between_sd: float | None = round(raw_between_sd, 4)
            between_rsd_pct: float | None = (
                round(abs(raw_between_sd / mean_of_means) * 100.0, 2) if abs(mean_of_means) > 1e-12 else 0.0
            )
        else:
            between_sd = between_rsd_pct = None
        between_stats_by_stratum[stratum_key] = {
            "between_k_groups": k_groups, "between_sd": between_sd, "between_rsd_pct": between_rsd_pct,
        }

    res_param_stats = {k: _compute_quantiles(v) for k, v in param_values_by_res.items()}
    global_param_stats = {k: _compute_quantiles(v) for k, v in param_values_global.items()}

    proximate_stratum_vals: dict[tuple[str, str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    stratum_samples: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for rec in records:
        if canonical_domain_slug(rec.get("analysis_type", "")) != "proximate":
            continue
        if str(rec.get("qc_status") or "pass").strip().lower() == "fail":
            continue
        bucket = proximate_component_bucket(rec.get("parameter"))
        val = rec.get("value")
        if bucket is None or val is None or (isinstance(val, float) and math.isnan(val)):
            continue
        s_key = (
            str(rec.get("resource_name", "")),
            str(rec.get("experiment") or "unassigned"),
            str(rec.get("group_context_label") or group_context_label(rec) or "unassigned"),
        )
        proximate_stratum_vals[s_key][bucket].append(float(val))
        stratum_samples[s_key].add(str(rec.get("prepared_sample", "")))

    proximate_closure_by_stratum: dict[str, dict[str, Any]] = {}
    proximate_closure_by_sample: dict[str, dict[str, Any]] = {}
    for (res_name, exp_name, prep_method), bucket_vals in proximate_stratum_vals.items():
        comp_map = {b: round(statistics.fmean(vals), 3) for b, vals in bucket_vals.items() if vals}
        avg_m, avg_a = comp_map.get("moisture"), comp_map.get("ash")
        avg_vs, avg_fc = comp_map.get("volatile_solids"), comp_map.get("fixed_carbon")
        has_closure_pair = (avg_vs is not None or avg_fc is not None) and (avg_m is not None or avg_a is not None)
        vs_or_fc = avg_vs if avg_vs is not None else (100.0 - avg_fc if avg_fc is not None else 0.0)
        total_pct = round((avg_m or 0.0) + (avg_a or 0.0) + vs_or_fc, 2)
        out_of_bounds = bool(has_closure_pair and total_pct > 0.0 and (total_pct < 95.0 or total_pct > 105.0))
        entry = {
            "resource_name": res_name, "experiment": exp_name, "prep_method": prep_method,
            "components": comp_map, "closure_sum_pct": total_pct,
            "proximate_sum_pct": total_pct, "out_of_bounds": out_of_bounds,
        }
        proximate_closure_by_stratum[f"{res_name}::{exp_name}::{prep_method}"] = entry
        for prep_sample in sorted(stratum_samples[(res_name, exp_name, prep_method)]):
            proximate_closure_by_sample[f"{res_name}::{prep_sample}"] = {**entry, "prepared_sample": prep_sample}

    replicate_groups: dict[str, dict[str, Any]] = {}
    candidate_decisions: list[dict[str, Any]] = []
    decision_counter = 1
    meta_fields = (
        "resource_name", "prepared_sample", "field_sample", "analysis_type", "unit", "provider",
        "analyst", "experiment", "prep_method", "vessel", "eh_method", "strain", "group_context_label", "exp_date",
    )

    for group_key in sorted(groups_map.keys()):
        group_recs = sorted(
            groups_map[group_key],
            key=lambda r: (int(r.get("replicate_no", 1)), str(r.get("record_id", ""))),
        )
        first = group_recs[0]
        vals = [float(r["value"]) for r in group_recs if r.get("value") is not None]
        group_stats = _compute_quantiles(vals)
        between_info = between_stats_by_stratum.get(
            _method_stratum_key(first),
            {"between_k_groups": 1, "between_sd": None, "between_rsd_pct": None},
        )
        within_sd = group_stats["std"]
        between_sd, between_rsd_pct, between_k_groups = (
            between_info["between_sd"], between_info["between_rsd_pct"], between_info["between_k_groups"],
        )
        group_stats.update({"between_sd": between_sd, "between_rsd_pct": between_rsd_pct, "between_k_groups": between_k_groups})

        res_param_key = f"{first['resource_name']}::{first['analysis_type']}::{first['parameter']}"
        ref_stats = res_param_stats.get(res_param_key) or global_param_stats.get(
            f"{first['analysis_type']}::{first['parameter']}", group_stats
        )

        outlier_record_ids: list[str] = []
        analyst_flagged_ids: list[str] = []
        replicate_rows: list[dict[str, Any]] = []

        for rec in group_recs:
            val = float(rec["value"])
            qc_raw = str(rec.get("qc_status", "pass")).strip().lower()
            is_analyst_flagged = qc_raw in {"fail", "failed", "flagged", "retest", "rejected"}
            if is_analyst_flagged:
                analyst_flagged_ids.append(rec["record_id"])

            is_iqr_outlier = bool(
                (group_stats["count"] >= 4 and group_stats["iqr"] > 0 and (val < group_stats["lower_fence"] or val > group_stats["upper_fence"]))
                or (ref_stats["count"] >= 4 and ref_stats["iqr"] > 0 and (val < ref_stats["lower_fence"] or val > ref_stats["upper_fence"]))
                or (
                    group_stats["count"] >= 3 and group_stats["std"] > 0
                    and abs(val - group_stats["median"]) > max(2.0 * group_stats["iqr"], 1.35 * group_stats["std"])
                    and group_stats["rsd_pct"] > 10.0
                )
            )
            if is_iqr_outlier:
                outlier_record_ids.append(rec["record_id"])

            deviation_pct = (
                round(((val - group_stats["median"]) / group_stats["median"]) * 100.0, 2)
                if abs(group_stats["median"]) > 1e-12
                else 0.0
            )
            replicate_rows.append(
                {
                    "record_id": rec["record_id"], "replicate_no": rec["replicate_no"], "value": val,
                    "unit": rec.get("unit", ""), "qc_status": rec.get("qc_status", "pass"),
                    "qc_pass": rec.get("qc_status", "pass"), "analyst": rec.get("analyst", ""),
                    "exp_date": rec.get("exp_date", ""), "experiment": rec.get("experiment", ""),
                    "prep_method": rec.get("prep_method", ""), "vessel": rec.get("vessel", ""),
                    "eh_method": rec.get("eh_method", ""), "strain": rec.get("strain", ""),
                    "time_h": rec.get("time_h"), "group_context_label": rec.get("group_context_label", ""),
                    "note": rec.get("note", ""), "deviation_from_median_pct": deviation_pct,
                    "is_iqr_outlier": is_iqr_outlier, "is_analyst_flagged": is_analyst_flagged,
                }
            )

        sample_closure_key = f"{first.get('resource_name', '')}::{first.get('prepared_sample', '')}"
        stratum_closure_key = (
            f"{first.get('resource_name', '')}::{first.get('experiment') or 'unassigned'}::"
            f"{first.get('group_context_label') or group_context_label(first) or 'unassigned'}"
        )
        closure_info = proximate_closure_by_stratum.get(stratum_closure_key) or proximate_closure_by_sample.get(sample_closure_key)
        is_proximate = canonical_domain_slug(first.get("analysis_type", "")) == "proximate"
        is_proximate_violation = bool(
            closure_info and closure_info.get("out_of_bounds") and is_proximate
            and proximate_component_bucket(first.get("parameter", "")) is not None
        )

        flag_types: list[str] = []
        trigger_parts: list[str] = []
        if group_stats["count"] >= 2 and group_stats["rsd_pct"] > 10.0:
            flag_types.append("rsd_gt_10")
            trigger_parts.append(f"RSD {group_stats['rsd_pct']:.1f}% > 10% (n={group_stats['count']})")
        if group_stats["count"] >= 2 and group_stats["rsd_pct"] > 20.0:
            flag_types.append("rsd_gt_20")
            trigger_parts.append(f"RSD {group_stats['rsd_pct']:.1f}% > 20% (n={group_stats['count']})")
        if outlier_record_ids:
            flag_types.append("iqr_outlier")
            trigger_parts.append(f"IQR outlier ({', '.join(outlier_record_ids)})")
        if is_proximate_violation and closure_info is not None:
            flag_types.append("proximate_sum")
            trigger_parts.append(f"Proximate sum {closure_info['closure_sum_pct']:.1f}% outside 95–105%")
        if analyst_flagged_ids:
            flag_types.append("analyst_flagged")
            trigger_parts.append(f"Analyst flagged ({', '.join(analyst_flagged_ids)})")

        lab_notes_seen: list[str] = []
        for r_item in replicate_rows:
            n_val = str(r_item.get("note") or "").strip()
            if n_val and n_val not in lab_notes_seen:
                lab_notes_seen.append(n_val)
        group_lab_note = " | ".join(lab_notes_seen)

        below_cutoff, cutoff_label = _check_abundance_cutoff(
            first.get("analysis_type", ""), first.get("parameter", ""), first.get("unit", ""), group_stats.get("mean"),
        )
        shared_meta = {k: first.get(k, "") for k in meta_fields}
        shared_meta.update(
            {
                "parameter_name": first.get("parameter", ""), "time_h": first.get("time_h"),
                "lab_lineage_note": group_lab_note, "record_table": first.get("record_table", "proximate_record"),
                "rsd_pct": group_stats["rsd_pct"], "below_cutoff": below_cutoff, "cutoff_label": cutoff_label,
                "within_sd": within_sd, "between_rsd_pct": between_rsd_pct, "between_sd": between_sd,
                "between_k_groups": between_k_groups, "replicate_count": group_stats["count"],
            }
        )

        replicate_groups[group_key] = {
            "replicate_group_key": group_key, **shared_meta,
            "stats": group_stats, "reference_stats": ref_stats,
            "replicates": replicate_rows, "records": replicate_rows, "flag_types": flag_types,
            "proximate_closure": closure_info,
            "proximate_sum_pct": closure_info["proximate_sum_pct"] if closure_info and is_proximate else None,
            "proximate_components": closure_info["components"] if closure_info and is_proximate else {},
        }

        sample_params_map[sample_closure_key].append(
            {
                "replicate_group_key": group_key, "parameter_name": first.get("parameter", ""),
                "analysis_type": first.get("analysis_type", ""), "unit": first.get("unit", ""),
                "mean": group_stats["mean"], "median": group_stats["median"], "rsd_pct": group_stats["rsd_pct"],
                "within_sd": within_sd, "between_rsd_pct": between_rsd_pct, "between_sd": between_sd,
                "between_k_groups": between_k_groups, "count": group_stats["count"], "flag_types": flag_types,
            }
        )

        if flag_types:
            primary_record_id = (
                outlier_record_ids[0] if outlier_record_ids
                else (analyst_flagged_ids[0] if analyst_flagged_ids else group_recs[0]["record_id"])
            )
            old_qc_pass = "fail" if analyst_flagged_ids else "pass"
            decision_id = f"QC-{decision_counter:04d}"
            decision_counter += 1
            candidate_decisions.append(
                {
                    "id": decision_id, "decision_id": decision_id, "db_id": None,
                    "replicate_group_key": group_key, "record_id": primary_record_id,
                    "record_ids": [r["record_id"] for r in group_recs], **shared_meta,
                    "source_label": "Auto-QC Screening", "flag_type": flag_types[0], "flag_types": flag_types,
                    "flag_trigger_value": "; ".join(trigger_parts), "median_value": group_stats["median"],
                    "mean_value": group_stats["mean"], "old_qc_pass": old_qc_pass, "new_qc_pass": old_qc_pass,
                    "decision_status": "open", "decision_action": "open", "scope_mode": "group",
                    "rationale_chips": [], "review_note": "", "assigned_to_email": None,
                    "submitted_by_email": "auto-qc-engine@biocirv.org",
                    "created_at": generated_utc, "submitted_at": generated_utc,
                    "resolved_by_email": None, "resolved_at": None,
                    "synced_to_gsheet": False, "sync_error": None,
                    "gsheet_synced_at": None, "gsheet_synced_by_email": None,
                }
            )

    return {
        "generated_utc": generated_utc,
        "total_records": len(records),
        "total_replicate_groups": len(replicate_groups),
        "total_flagged_groups": len(candidate_decisions),
        "facets": {
            "resources": sorted({str(r.get("resource_name", "")) for r in records if r.get("resource_name")}),
            "analysis_types": sorted({str(r.get("analysis_type", "")) for r in records if r.get("analysis_type")}),
            "parameters": sorted({str(r.get("parameter", "")) for r in records if r.get("parameter")}),
            "flag_types": [
                "rsd_gt_10", "rsd_gt_20", "iqr_outlier", "proximate_sum",
                "visualizer_flagged", "stat_snapshot_flagged", "analyst_flagged",
            ],
            "analysts": sorted({str(r.get("analyst", "")) for r in records if r.get("analyst")}),
        },
        "decisions": candidate_decisions,
        "replicate_groups": replicate_groups,
        "co_measured_by_sample": dict(sample_params_map),
        "proximate_closure_by_stratum": proximate_closure_by_stratum,
        "proximate_closure_by_sample": proximate_closure_by_sample,
    }


def _build_workbench_template_ctx(payload: dict[str, Any]) -> dict[str, Any]:
    """Build Jinja2 template context variables for Product 4."""
    return {
        "page_title": "Product 4 — Resource QC & Data Audit Workbench | BioCIRV",
        "default_theme": "dark",
        "generated_utc": str(payload.get("generated_utc", "")),
        "total_records": int(payload.get("total_records", 0)),
        "total_groups": int(payload.get("total_replicate_groups", 0)),
        "total_flagged": int(payload.get("total_flagged_groups", 0)),
    }


def render_workbench_html(payload: dict[str, Any]) -> str:
    """Render the self-contained standalone HTML5 + JS application for Product 4."""
    return DashboardCompiler().render_standalone_html(
        PRODUCT_4_SPEC,
        payload=payload,
        template_ctx=_build_workbench_template_ctx(payload),
    )


def emit_workbench_portal_page(
    payload: dict[str, Any],
    *,
    portal_root: Path,
    shared_data_cache: dict[str, Path] | None = None,
) -> Path:
    """Compile and emit Product 4 in portal mode with content-hashed assets and JSON bundle."""
    return DashboardCompiler().emit_portal_page(
        PRODUCT_4_SPEC,
        portal_root=portal_root,
        payload=payload,
        shared_data_cache=shared_data_cache,
        template_ctx=_build_workbench_template_ctx(payload),
    )


def build_resource_audit_workbench(
    snapshot_path: Path = DEFAULT_SNAPSHOT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    *,
    mode: str = "standalone",
    portal_root: Path | None = None,
    shared_data_cache: dict[str, Path] | None = None,
) -> Path:
    """Build the Product 4 Resource QC & Data Audit Workbench HTML artifact."""
    snapshot = load_snapshot(snapshot_path)
    payload = build_workbench_payload(snapshot)
    if mode == "portal":
        target_portal_root = (
            portal_root.expanduser().resolve()
            if portal_root is not None
            else output_path.expanduser().resolve().parents[1]
        )
        return emit_workbench_portal_page(
            payload,
            portal_root=target_portal_root,
            shared_data_cache=shared_data_cache,
        )

    html_content = render_workbench_html(payload)
    resolved_out = output_path.expanduser().resolve()
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    resolved_out.write_text(html_content, encoding="utf-8")
    return resolved_out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for generating Product 4."""
    parser = argparse.ArgumentParser(
        description="Generate Product 4: Resource QC & Data Audit Workbench HTML."
    )
    parser.add_argument(
        "--from-snapshot",
        type=Path,
        default=DEFAULT_SNAPSHOT_PATH,
        help="Path to dashboard_data_snapshot.json (default: exports/plots/metadata/dashboard_data_snapshot.json).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output HTML path in standalone mode (default: exports/plots/metadata/resource_audit_workbench.html).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output directory override.",
    )
    parser.add_argument(
        "--mode",
        choices=("standalone", "portal"),
        default="standalone",
        help="Compilation mode: 'standalone' (single self-contained HTML) or 'portal' (hashed external assets).",
    )
    parser.add_argument(
        "--portal-root",
        type=Path,
        default=None,
        help="Portal root directory when --mode=portal (default: --output-dir or exports/plots).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    if args.mode == "portal":
        portal_root = args.portal_root or args.output_dir or Path("exports/plots")
        written = build_resource_audit_workbench(
            snapshot_path=args.from_snapshot,
            mode="portal",
            portal_root=portal_root,
        )
        print(f"Generated Product 4 QC Audit Workbench (portal mode): {written}")
        return 0

    if args.output is not None:
        output_path = args.output
    elif args.output_dir is not None:
        output_path = args.output_dir / "metadata" / "resource_audit_workbench.html"
    else:
        output_path = DEFAULT_OUTPUT_PATH

    written = build_resource_audit_workbench(
        snapshot_path=args.from_snapshot,
        output_path=output_path,
    )
    print(f"Generated Product 4 QC Audit Workbench: {written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
