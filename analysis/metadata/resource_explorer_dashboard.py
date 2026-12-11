# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: light
#       format_version: '1.5'
#       jupytext_version: 1.16.1
#   kernelspec:
#     display_name: Pixi
#     language: python
#     name: pixi
# ---

"""Interactive Feedstock Data Visualizer (Page 3) & Quick Resource Widget Generator.

Queries PostgreSQL across all resources, field samples, prepared samples, and all 10
active Aim 1 & Aim 2 analytical/bioconversion record tables, dictionary-encodes the
dataset into a compact payload, and compiles Page 3 (`resource_explorer_dashboard.html`)
and the Quick Resource Canvas Widget (`quick_resource_widget.html`) in either
self-contained `standalone` mode or content-hashed `portal` mode via `DashboardCompiler`.

Run with:
    pixi run python analysis/metadata/resource_explorer_dashboard.py
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from analysis.dashboards.compiler import DashboardCompiler, PageBuildSpec
from analysis.dashboards.constants import get_public_release_config

try:
    from ca_biositing.datamodels.data_portal_views.common import (
        EXCLUDED_PROVIDERS,
        EXCLUDED_RESOURCES,
    )
except Exception:
    EXCLUDED_RESOURCES = {
        "sargassum",
        "#n/a",
        "lab media",
        "alfalfa",
        "almond hulls and shells mix",
        "almond shells and hulls mix",
        "almond woodchips",
    }
    EXCLUDED_PROVIDERS = {"jaguar"}

VISUALIZER_PAGE_TITLE: str = "BioCirV — Interactive Feedstock Data Visualizer"
QUICK_WIDGET_PAGE_TITLE: str = "BioCirV — Quick Resource Canvas Widget"

PAGE_3_SPEC = PageBuildSpec(
    page_id="visualizer",
    template_name="pages/visualizer.html.j2",
    output_rel_path="metadata/resource_explorer_dashboard.html",
    css_files=("css/pages/visualizer.css",),
    js_files=("js/pages/visualizer.js",),
    include_core_assets=True,
    include_plotly=False,
    data_bundle_rel_path="metadata/dashboard_bundle.json",
)

QUICK_WIDGET_SPEC = PageBuildSpec(
    page_id="quick_widget",
    template_name="pages/quick_widget.html.j2",
    output_rel_path="metadata/quick_resource_widget.html",
    css_files=("css/pages/quick_widget.css",),
    js_files=("js/pages/quick_widget.js",),
    include_core_assets=False,
    include_plotly=False,
)

_SLICE_METADATA_KEYS: tuple[str, ...] = (
    "collaborator_slice_mode",
    "single_resource",
    "slice_resources",
    "slice_pages",
    "slice_date_type",
    "slice_from_date",
    "slice_to_date",
    "slice_filters",
    "slice_qc_statuses",
    "exclude_analyst_default",
)


def fetch_all_resource_data() -> dict[str, Any]:
    """Query PostgreSQL for all resources, samples, and 10 analysis record tables."""
    os.environ.setdefault("POSTGRES_HOST", "localhost")
    from sqlalchemy import text
    from ca_biositing.datamodels.database import get_engine

    engine = get_engine()
    with engine.connect() as conn:
        resources = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT r.id, r.name,
                           COALESCE(r.resource_code, '') AS code,
                           COALESCE(rc.name, 'Unclassified') AS resource_class,
                           COALESCE(rsc.name, 'N/A') AS resource_subclass,
                           COALESCE(pap.name, 'N/A') AS primary_ag_product,
                           COALESCE(r.description, '') AS description
                    FROM resource r
                    LEFT JOIN resource_class rc ON r.resource_class_id = rc.id
                    LEFT JOIN resource_subclass rsc ON r.resource_subclass_id = rsc.id
                    LEFT JOIN primary_ag_product pap ON r.primary_ag_product_id = pap.id
                    ORDER BY r.name
                    """
                )
            )
            .mappings()
            .all()
        ]

        field_samples = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT fs.id, fs.name, fs.resource_id,
                           COALESCE(r.name, 'Unassigned') AS resource_name,
                           COALESCE(p.codename, 'unknown') AS provider,
                           COALESCE(la.geography_id::text, '') AS geoid,
                           COALESCE(fs.collection_timestamp::text, '') AS collected_at,
                           COALESCE(fs.sample_collection_source, '') AS sample_source,
                           COALESCE(fs.note, '') AS note
                    FROM field_sample fs
                    LEFT JOIN resource r ON fs.resource_id = r.id
                    LEFT JOIN provider p ON fs.provider_id = p.id
                    LEFT JOIN location_address la ON fs.sampling_location_id = la.id
                    ORDER BY fs.name
                    """
                )
            )
            .mappings()
            .all()
        ]

        prepared_samples = [
            dict(r)
            for r in conn.execute(
                text(
                    """
                    SELECT ps.id, ps.name,
                           COALESCE(fs.resource_id, -1) AS resource_id,
                           ps.field_sample_id,
                           COALESCE(r.name, 'Unassigned') AS resource_name,
                           COALESCE(fs.name, 'Unassigned') AS field_sample_name,
                           COALESCE(p.codename, 'unknown') AS provider,
                           COALESCE(pm.name, 'N/A') AS prep_method,
                           COALESCE(ps.prep_date::text, '') AS prep_date,
                           COALESCE(c.email, c.name, 'Unassigned') AS preparer,
                           COALESCE(ps.note, '') AS note
                    FROM prepared_sample ps
                    LEFT JOIN field_sample fs ON ps.field_sample_id = fs.id
                    LEFT JOIN resource r ON fs.resource_id = r.id
                    LEFT JOIN provider p ON fs.provider_id = p.id
                    LEFT JOIN preparation_method pm ON ps.prep_method_id = pm.id
                    LEFT JOIN contact c ON ps.preparer_id = c.id
                    ORDER BY ps.name
                    """
                )
            )
            .mappings()
            .all()
        ]

        unified_sql = text(
            """
            WITH all_recs AS (
                SELECT 'Proximate Analysis' AS analysis_type, record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no AS replicate_no,
                       qc_pass, note,
                       NULL::int AS pt_method_id, NULL::int AS eh_method_id, NULL::int AS eh_method_id_new,
                       NULL::int AS vessel_id, NULL::int AS strain_id, NULL::int AS bioconv_id, '' AS pos
                FROM proximate_record
                UNION ALL
                SELECT 'Compositional Analysis', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, NULL, NULL, NULL, ''
                FROM compositional_record
                UNION ALL
                SELECT 'Ultimate Analysis', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, NULL, NULL, NULL, ''
                FROM ultimate_record
                UNION ALL
                SELECT 'ICP Elemental Analysis', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, NULL, NULL, NULL, ''
                FROM icp_record
                UNION ALL
                SELECT 'XRF Elemental Analysis', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, NULL, NULL, NULL, ''
                FROM xrf_record
                UNION ALL
                SELECT 'Calorimetry', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, NULL, NULL, NULL, ''
                FROM calorimetry_record
                UNION ALL
                SELECT 'XRD Crystallinity', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, NULL, NULL, NULL, ''
                FROM xrd_record
                UNION ALL
                SELECT 'Pretreatment & Hydrolysis', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, COALESCE(replicate_no, technical_replicate_no),
                       qc_pass, note, pretreatment_method_id, eh_method_id, NULL,
                       vessel_id, NULL, NULL, COALESCE(block_position, '')
                FROM pretreatment_record
                UNION ALL
                SELECT 'Fermentation (Bioconversion)', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, pretreatment_method_id, eh_method_id, eh_method_id_new,
                       vessel_id, strain_id, bioconversion_method_id, COALESCE(well_position, '')
                FROM fermentation_record
                UNION ALL
                SELECT 'Gasification', record_id, resource_id, prepared_sample_id,
                       experiment_id, method_id, analyst_id, dataset_id, technical_replicate_no,
                       qc_pass, note, NULL, NULL, NULL, reactor_type_id, NULL, NULL, ''
                FROM gasification_record
            )
            SELECT
                ar.analysis_type, ar.record_id,
                COALESCE(r.name, r_via_ps.name, 'Unassigned') AS resource_name,
                COALESCE(ps.name, 'Unassigned') AS prepared_sample,
                COALESCE(fs.name, 'Unassigned') AS field_sample,
                COALESCE(prov.codename, 'unknown') AS provider,
                COALESCE(pm.name, 'N/A') AS prep_method,
                COALESCE(exp.name, 'Unassigned') AS experiment,
                COALESCE(CAST(exp.exper_start_date AS TEXT), '') AS exp_date,
                COALESCE(c.email, c.name, 'Unassigned') AS analyst,
                LOWER(COALESCE(ar.qc_pass, 'unknown')) AS qc_status,
                ar.replicate_no AS replicate,
                COALESCE(ar.note, '') AS note,
                COALESCE(ptm.name, 'N/A') AS pt_method,
                COALESCE(ehm_new.name, ehm.name, 'N/A') AS eh_method,
                COALESCE(v.name, 'N/A') AS vessel,
                COALESCE(st.name, 'N/A') AS strain,
                COALESCE(bm.name, 'N/A') AS bioconv,
                ar.pos AS well_or_block,
                COALESCE(param.name, '(metadata only)') AS parameter,
                o.value AS value,
                COALESCE(u.name, '') AS unit
            FROM all_recs ar
            LEFT JOIN observation o ON ar.record_id = o.record_id
            LEFT JOIN parameter param ON o.parameter_id = param.id
            LEFT JOIN unit u ON o.unit_id = u.id
            LEFT JOIN resource r ON ar.resource_id = r.id
            LEFT JOIN prepared_sample ps ON ar.prepared_sample_id = ps.id
            LEFT JOIN field_sample fs ON ps.field_sample_id = fs.id
            LEFT JOIN resource r_via_ps ON fs.resource_id = r_via_ps.id
            LEFT JOIN provider prov ON fs.provider_id = prov.id
            LEFT JOIN preparation_method pm ON ps.prep_method_id = pm.id
            LEFT JOIN experiment exp ON ar.experiment_id = exp.id
            LEFT JOIN contact c ON ar.analyst_id = c.id
            LEFT JOIN method ptm ON ar.pt_method_id = ptm.id
            LEFT JOIN method ehm ON ar.eh_method_id = ehm.id
            LEFT JOIN enz_hydr_method ehm_new ON ar.eh_method_id_new = ehm_new.id
            LEFT JOIN decon_vessel v ON ar.vessel_id = v.id
            LEFT JOIN strain st ON ar.strain_id = st.id
            LEFT JOIN bioconversion_method bm ON ar.bioconv_id = bm.id
            WHERE ar.analysis_type != 'ICP Elemental Analysis'
               OR o.value IS NULL
               OR LOWER(u.name) = 'ppm'
            ORDER BY COALESCE(r.name, r_via_ps.name, 'Unassigned'), ar.analysis_type, ar.record_id
            """
        )
        rows = [dict(r) for r in conn.execute(unified_sql).mappings().all()]

    for res in resources:
        res["excluded_portal"] = res["name"].strip().lower() in EXCLUDED_RESOURCES

    str_cols = [
        "resource_name", "analysis_type", "prepared_sample", "field_sample",
        "provider", "prep_method", "experiment", "analyst", "qc_status",
        "pt_method", "eh_method", "vessel", "strain", "bioconv",
        "well_or_block", "parameter", "unit", "note",
    ]
    dicts: dict[str, list[str]] = {}
    dict_maps: dict[str, dict[str, int]] = {}
    for col in str_cols:
        vals = sorted({str(r[col] or "") for r in rows})
        dicts[col] = vals
        dict_maps[col] = {v: i for i, v in enumerate(vals)}

    compact_rows = []
    for r in rows:
        val = round(float(r["value"]), 4) if r["value"] is not None else None
        encoded_row = [r["record_id"], *(dict_maps[col][str(r[col] or "")] for col in str_cols)]
        encoded_row.extend([r["replicate"], val, str(r.get("exp_date") or "")[:10]])
        compact_rows.append(encoded_row)

    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "excluded_resources": sorted(EXCLUDED_RESOURCES), "excluded_providers": sorted(EXCLUDED_PROVIDERS),
        "public_release": get_public_release_config(),
        "str_cols": str_cols, "dicts": dicts, "rows": compact_rows,
        "resources": resources, "field_samples": field_samples, "prepared_samples": prepared_samples,
    }


def load_ca_counties_lookup() -> dict[str, str]:
    """Load canonical California 5-digit county FIPS GEOID -> county name mapping."""
    return {
        "06000": "California (Statewide)",
        "06001": "Alameda", "06003": "Alpine", "06005": "Amador", "06007": "Butte",
        "06009": "Calaveras", "06011": "Colusa", "06013": "Contra Costa", "06015": "Del Norte",
        "06017": "El Dorado", "06019": "Fresno", "06021": "Glenn", "06023": "Humboldt",
        "06025": "Imperial", "06027": "Inyo", "06029": "Kern", "06031": "Kings",
        "06033": "Lake", "06035": "Lassen", "06037": "Los Angeles", "06039": "Madera",
        "06041": "Marin", "06043": "Mariposa", "06045": "Mendocino", "06047": "Merced",
        "06049": "Modoc", "06051": "Mono", "06053": "Monterey", "06055": "Napa",
        "06057": "Nevada", "06059": "Orange", "06061": "Placer", "06063": "Plumas",
        "06065": "Riverside", "06067": "Sacramento", "06069": "San Benito", "06071": "San Bernardino",
        "06073": "San Diego", "06075": "San Francisco", "06077": "San Joaquin", "06079": "San Luis Obispo",
        "06081": "San Mateo", "06083": "Santa Barbara", "06085": "Santa Clara", "06087": "Santa Cruz",
        "06089": "Shasta", "06091": "Sierra", "06093": "Siskiyou", "06095": "Solano",
        "06097": "Sonoma", "06099": "Stanislaus", "06101": "Sutter", "06103": "Tehama",
        "06105": "Trinity", "06107": "Tulare", "06109": "Tuolumne", "06111": "Ventura",
        "06113": "Yolo", "06115": "Yuba",
    }


def prepare_visualizer_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Prepare the dictionary-compressed payload for the Interactive Data Visualizer (Page 3)."""
    slim_payload: dict[str, Any] = {
        "generated_utc": payload.get("generated_utc", ""),
        "excluded_resources": payload.get("excluded_resources", []),
        "excluded_providers": payload.get("excluded_providers", []),
        "public_release": payload.get("public_release") or get_public_release_config(),
        "str_cols": payload["str_cols"],
        "dicts": payload["dicts"],
        "rows": payload["rows"],
        "resources": payload.get("resources", []),
        "field_samples": payload.get("field_samples", []),
        "prepared_samples": payload.get("prepared_samples", []),
        "county_lookup": {**load_ca_counties_lookup(), **(payload.get("county_lookup") or {})},
    }
    for slice_key in _SLICE_METADATA_KEYS:
        if slice_key in payload:
            slim_payload[slice_key] = payload[slice_key]
    return slim_payload


def prepare_quick_widget_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Prepare the compact payload for the Quick Resource Canvas Widget."""
    return {
        "generated_utc": payload.get("generated_utc", ""),
        "str_cols": payload["str_cols"],
        "dicts": payload["dicts"],
        "rows": payload["rows"],
        "resources": payload.get("resources", []),
        "excluded_resources": payload.get("excluded_resources", []),
        "excluded_providers": payload.get("excluded_providers", []),
    }


def build_full_dashboard_html(payload: dict[str, Any]) -> str:
    """Compile the self-contained standalone HTML for Page 3 (Interactive Data Visualizer)."""
    return DashboardCompiler().render_standalone_html(
        PAGE_3_SPEC,
        payload=prepare_visualizer_payload(payload),
        template_ctx={"page_title": VISUALIZER_PAGE_TITLE},
    )


def emit_visualizer_portal_page(
    payload: dict[str, Any],
    *,
    portal_root: Path,
    shared_data_cache: dict[str, Path] | None = None,
) -> Path:
    """Emit Page 3 into ``portal_root`` in ``mode="portal"`` sharing ``metadata/dashboard_bundle.<sha8>.json``."""
    cache_key = PAGE_3_SPEC.data_bundle_rel_path or "metadata/dashboard_bundle.json"
    if (
        shared_data_cache is not None
        and cache_key in shared_data_cache
        and shared_data_cache[cache_key].is_file()
    ):
        portal_payload = payload
    else:
        portal_payload = prepare_visualizer_payload(payload)
        for shared_key in ("catalog_medians", "insights"):
            if shared_key in payload:
                portal_payload[shared_key] = payload[shared_key]
    return DashboardCompiler().emit_portal_page(
        PAGE_3_SPEC,
        portal_root=portal_root,
        payload=portal_payload,
        shared_data_cache=shared_data_cache,
        template_ctx={"page_title": VISUALIZER_PAGE_TITLE},
    )


def build_quick_widget_html(payload: dict[str, Any]) -> str:
    """Compile the self-contained standalone HTML for the Quick Resource Canvas Widget."""
    return DashboardCompiler().render_standalone_html(
        QUICK_WIDGET_SPEC,
        payload=prepare_quick_widget_payload(payload),
        template_ctx={"page_title": QUICK_WIDGET_PAGE_TITLE},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Interactive Data Visualizer (Page 3) & Quick Widget.")
    parser.add_argument("--output-dir", default="exports/plots/metadata", help="Target directory for HTML outputs.")
    parser.add_argument("--output", default=None, help="Explicit output HTML file path (overrides --output-dir).")
    parser.add_argument("--mode", choices=("standalone", "portal"), default="standalone", help="Compilation mode.")
    parser.add_argument("--portal-root", default=None, help="Portal root directory when --mode portal is used.")
    parser.add_argument("--artifact-dir", default=None, help="Optional artifact directory to mirror HTML body.")
    parser.add_argument("--from-snapshot", default=None, help="Load pre-fetched JSON snapshot instead of PostgreSQL.")
    args = parser.parse_args()

    if args.from_snapshot:
        snap_path = Path(args.from_snapshot)
        if not snap_path.exists():
            raise FileNotFoundError(f"Could not read snapshot from {snap_path}")
        payload = json.loads(snap_path.read_text(encoding="utf-8"))
        print(f"Loaded snapshot from {snap_path}")
    else:
        print("Querying PostgreSQL across all resources and 10 analysis record tables...")
        payload = fetch_all_resource_data()

    print(
        f"Loaded {len(payload['resources'])} resources, "
        f"{len(payload['field_samples'])} field samples, "
        f"{len(payload['prepared_samples'])} prepared samples, "
        f"and {len(payload['rows'])} record-observation rows."
    )

    if args.mode == "portal" and not args.output:
        out_candidate = Path(args.output_dir)
        portal_root = Path(args.portal_root) if args.portal_root else (
            out_candidate.parent if out_candidate.name == "metadata" else out_candidate
        )
        portal_root.mkdir(parents=True, exist_ok=True)
        snap_out_dir = portal_root / "metadata"
        snap_out_dir.mkdir(parents=True, exist_ok=True)
        if not args.from_snapshot:
            snap_out_path = snap_out_dir / "dashboard_data_snapshot.json"
            snap_out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            print(f"Wrote data snapshot: {snap_out_path} ({snap_out_path.stat().st_size / 1024:.1f} KB)")
        dashboard_path = emit_visualizer_portal_page(payload, portal_root=portal_root, shared_data_cache={})
        print(f"Emitted portal visualizer: {dashboard_path} ({dashboard_path.stat().st_size / 1024:.1f} KB)")
        dashboard_html = dashboard_path.read_text(encoding="utf-8")
    else:
        dashboard_html = build_full_dashboard_html(payload)
        if args.output:
            dashboard_path = Path(args.output)
            dashboard_path.parent.mkdir(parents=True, exist_ok=True)
            snap_out_dir = dashboard_path.parent
        else:
            out_dir = Path(args.output_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            dashboard_path = out_dir / "resource_explorer_dashboard.html"
            snap_out_dir = out_dir

        if not args.from_snapshot:
            snap_out_path = snap_out_dir / "dashboard_data_snapshot.json"
            snap_out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            print(f"Wrote data snapshot: {snap_out_path} ({snap_out_path.stat().st_size / 1024:.1f} KB)")

        dashboard_path.write_text(dashboard_html, encoding="utf-8")
        print(f"Wrote full dashboard: {dashboard_path} ({dashboard_path.stat().st_size / 1024:.1f} KB)")

    if args.artifact_dir:
        dash_body = dashboard_html.rstrip()
        if dash_body.endswith("</html>"):
            dash_body = dash_body[: -len("</html>")].rstrip() + "\n"
        art_dir = Path(args.artifact_dir)
        art_dir.mkdir(parents=True, exist_ok=True)
        (art_dir / "resource_explorer_dashboard.html").write_text(dash_body, encoding="utf-8")
        print(f"Mirrored artifact body to {art_dir}")


if __name__ == "__main__":
    main()
