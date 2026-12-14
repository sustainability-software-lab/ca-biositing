#!/usr/bin/env python3
"""Unified dual-mode BioCirV dashboard suite builder (Products 1–5 + Gallery + Login).

Compiles the full BioCirV dashboard suite into ``<portal_root>`` (default ``exports/plots``)
in either shared-asset ``portal`` mode (default) or self-contained ``standalone`` mode:

- **Shared Single-Bundle Invariant (`mode="portal"`)**:
  Computes ``unified_bundle = prepare_dashboard_payload(raw_payload, insights)`` ONCE
  and passes a single ``shared_data_cache`` across Pages 1, 2, and 3 so all three pages
  reference the exact same content-hashed ``metadata/dashboard_bundle.<sha8>.json``.
- **RBAC Asset Isolation**:
  - Products 1–3 -> ``metadata/dashboard_bundle.<sha8>.json``
  - Product 4 -> ``metadata/workbench_payload.<sha8>.json``
  - Product 5 -> ``audit/drift_payload.<sha8>.json`` (strictly under ``audit/``)
  - Login -> ``login.html`` (100% self-contained with zero unauthenticated asset fetches)
- **Stale Hashed Asset Pruning**:
  Removes obsolete ``*.<sha8>.{css,js,json}`` files under ``assets/``, ``metadata/``,
  and ``audit/`` not referenced in the freshly emitted ``assets/manifest.json``.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import re
import sys
from typing import Any

REPO_ROOT: Path = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analysis.dashboards.compiler import DashboardCompiler  # noqa: E402

DEFAULT_PORTAL_ROOT: Path = Path("exports/plots")
DEFAULT_SIDECAR_PATH: Path = REPO_ROOT / "data" / "insights" / "resource_ai_insights.json"
DEFAULT_FINGERPRINTS_DIR: Path = REPO_ROOT / "audit" / "output" / "env_fingerprints"

_HASHED_PORTAL_ASSET_RE = re.compile(r"^.+?\.[0-9a-f]{8}\.(?:css|js|json)$")


def _extract_entry_asset_paths(page_entry: dict[str, Any]) -> list[str]:
    """Return all relative asset paths (`css`, `js`, `data_bundle`) declared on a manifest entry."""
    asset_paths: list[str] = []
    for list_key in ("css", "js"):
        items = page_entry.get(list_key)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("path"), str):
                    asset_paths.append(item["path"])
    data_bundle = page_entry.get("data_bundle")
    if isinstance(data_bundle, dict) and isinstance(data_bundle.get("path"), str):
        asset_paths.append(data_bundle["path"])
    return asset_paths


def _page_entry_still_live_on_disk(
    page_entry: Any,
    *,
    portal_root: Path,
) -> bool:
    """Return True if a non-rebuilt manifest page still exists on disk and references its portal assets."""
    if not isinstance(page_entry, dict):
        return False
    out_rel = page_entry.get("output_rel_path")
    if not isinstance(out_rel, str) or not out_rel:
        return False
    html_file = (portal_root / out_rel).resolve()
    if not html_file.is_relative_to(portal_root) or not html_file.is_file():
        return False
    entry_asset_paths = _extract_entry_asset_paths(page_entry)
    if not entry_asset_paths:
        return True
    try:
        html_text = html_file.read_text(encoding="utf-8")
    except OSError:
        return False
    expected_targets = {(portal_root / rel_p).resolve() for rel_p in entry_asset_paths}
    html_dir = html_file.parent
    raw_refs = re.findall(
        r"""\b(?:href|src|data-bundle-url)\s*=\s*["']([^"']+)["']""",
        html_text,
        flags=re.IGNORECASE,
    )
    for raw_ref in raw_refs:
        cleaned = raw_ref.strip().split("?", 1)[0].split("#", 1)[0]
        if not cleaned or re.match(
            r"^(?:https?:|//|data:|blob:|javascript:|#)", cleaned, flags=re.IGNORECASE
        ):
            continue
        if (html_dir / cleaned).resolve() in expected_targets:
            return True
    return False


def prune_stale_portal_assets(
    portal_root: Path | str,
    *,
    manifest_path: Path | str | None = None,
    active_page_ids: set[str] | None = None,
) -> list[Path]:
    """Remove stale ``*.[0-9a-f]{8}.{css,js,json}`` files not referenced in ``assets/manifest.json``."""
    resolved_root = Path(portal_root).expanduser().resolve()
    resolved_manifest = (
        Path(manifest_path).expanduser().resolve()
        if manifest_path is not None
        else (resolved_root / "assets" / "manifest.json").resolve()
    )
    if not resolved_manifest.is_file():
        return []

    manifest = json.loads(resolved_manifest.read_text(encoding="utf-8"))
    pages = manifest.get("pages")
    if not isinstance(pages, dict):
        return []

    if active_page_ids is not None:
        stale_page_keys = [
            k
            for k in list(pages.keys())
            if k not in active_page_ids
            and not _page_entry_still_live_on_disk(pages.get(k), portal_root=resolved_root)
        ]
        if stale_page_keys:
            for k in stale_page_keys:
                pages.pop(k, None)
            resolved_manifest.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

    referenced_rel_paths: set[str] = set()
    for page_entry in pages.values():
        if not isinstance(page_entry, dict):
            continue
        out_rel = page_entry.get("output_rel_path")
        if isinstance(out_rel, str) and out_rel:
            referenced_rel_paths.add(out_rel)
        referenced_rel_paths.update(_extract_entry_asset_paths(page_entry))

    pruned: list[Path] = []
    for subdir in ("assets", "metadata", "audit"):
        target_dir = resolved_root / subdir
        if not target_dir.is_dir():
            continue
        for candidate in sorted(target_dir.iterdir(), key=lambda p: p.name):
            if not candidate.is_file():
                continue
            if not _HASHED_PORTAL_ASSET_RE.match(candidate.name):
                continue
            rel_posix = candidate.resolve().relative_to(resolved_root).as_posix()
            if rel_posix not in referenced_rel_paths:
                candidate.unlink()
                pruned.append(candidate)

    return pruned


def build_portal_suite(
    *,
    from_snapshot: Path | str | None = None,
    sidecar: Path | str = DEFAULT_SIDECAR_PATH,
    recompute_sidecar: bool = False,
    write_sidecar: bool = False,
    portal_root: Path | str = DEFAULT_PORTAL_ROOT,
    mode: str = "portal",
    include_drift: bool | None = None,
    require_drift: bool = False,
    fingerprints_dir: Path | str | None = None,
    drift_report_path: Path | str | None = None,
    prune_stale_assets: bool = True,
) -> dict[str, Any]:
    """Compile the 5-product BioCirV dashboard suite, gallery index, and login portal."""
    if mode not in ("portal", "standalone"):
        raise ValueError(f"Unsupported mode={mode!r}; expected 'portal' or 'standalone'.")
    if include_drift is False and require_drift:
        raise ValueError("Cannot combine include_drift=False (--skip-drift) with require_drift=True.")

    from analysis.audit.db_environment_drift import (
        build_drift_payload,
        compute_pair_comparison,
        emit_drift_portal_page,
        generate_markdown_drift_report,
        render_drift_dashboard_html,
    )
    from analysis.metadata.resource_analysis_dashboard import (
        build_analysis_dashboard_html,
        build_qc_outlier_dashboard_html,
        emit_analysis_portal_pages,
        prepare_dashboard_payload,
    )
    from analysis.metadata.resource_audit_workbench import (
        build_workbench_payload,
        emit_workbench_portal_page,
        render_workbench_html,
    )
    from analysis.metadata.resource_explorer_dashboard import (
        build_full_dashboard_html,
        emit_visualizer_portal_page,
        fetch_all_resource_data,
    )
    from analysis.metadata.resource_insights_engine import build_resource_insights
    from scripts.generate_dashboard_gallery import generate_gallery

    resolved_portal_root = Path(portal_root).expanduser().resolve()
    metadata_dir = resolved_portal_root / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)

    snapshot_written: Path | None = None
    if from_snapshot is not None:
        snap_path = Path(from_snapshot).expanduser().resolve()
        if not snap_path.is_file():
            raise FileNotFoundError(f"Dashboard data snapshot not found: {snap_path}")
        raw_payload = json.loads(snap_path.read_text(encoding="utf-8"))
    else:
        raw_payload = fetch_all_resource_data()
        snapshot_written = metadata_dir / "dashboard_data_snapshot.json"
        snapshot_written.write_text(
            json.dumps(raw_payload, separators=(",", ":")),
            encoding="utf-8",
        )

    sidecar_path = Path(sidecar).expanduser().resolve()
    sidecar_written: Path | None = None
    if not recompute_sidecar and sidecar_path.is_file():
        insights = json.loads(sidecar_path.read_text(encoding="utf-8"))
    else:
        insights = build_resource_insights(raw_payload)
        if write_sidecar:
            sidecar_path.parent.mkdir(parents=True, exist_ok=True)
            sidecar_path.write_text(
                json.dumps(insights, indent=2) + "\n",
                encoding="utf-8",
            )
            sidecar_written = sidecar_path

    # Shared single-bundle invariant: compute unified_bundle once for Pages 1, 2, and 3.
    unified_bundle = prepare_dashboard_payload(raw_payload, insights)
    workbench_payload = build_workbench_payload(raw_payload)

    effective_fp_dir = (
        Path(fingerprints_dir).expanduser().resolve()
        if fingerprints_dir is not None
        else DEFAULT_FINGERPRINTS_DIR.resolve()
    )
    fp_paths = {
        env_k: effective_fp_dir / f"{env_k}_fingerprint.json"
        for env_k in ("local", "staging", "production")
    }
    missing_fps = [p for p in fp_paths.values() if not p.is_file()]

    drift_payload: dict[str, Any] | None = None
    if include_drift is not False:
        if missing_fps:
            if require_drift:
                missing_str = ", ".join(str(p) for p in missing_fps)
                raise FileNotFoundError(
                    f"Required DB environment fingerprints missing: {missing_str}"
                )
        else:
            fingerprints = {
                env_k: json.loads(p.read_text(encoding="utf-8"))
                for env_k, p in fp_paths.items()
            }
            comparisons = {
                "local_vs_staging": compute_pair_comparison(
                    fingerprints["local"], fingerprints["staging"]
                ),
                "staging_vs_production": compute_pair_comparison(
                    fingerprints["staging"], fingerprints["production"]
                ),
                "local_vs_production": compute_pair_comparison(
                    fingerprints["local"], fingerprints["production"]
                ),
            }
            if drift_report_path is not None:
                generate_markdown_drift_report(
                    fingerprints,
                    comparisons,
                    Path(drift_report_path).expanduser().resolve(),
                )
            drift_payload = build_drift_payload(fingerprints, comparisons)

    shared_data_cache: dict[str, Path] = {}
    drift_path: Path | None = None

    if mode == "portal":
        compiler = DashboardCompiler()
        char_path, qc_path = emit_analysis_portal_pages(
            unified_bundle,
            portal_root=resolved_portal_root,
            shared_data_cache=shared_data_cache,
            compiler=compiler,
        )
        explorer_path = emit_visualizer_portal_page(
            unified_bundle,
            portal_root=resolved_portal_root,
            shared_data_cache=shared_data_cache,
        )
        workbench_path = emit_workbench_portal_page(
            workbench_payload,
            portal_root=resolved_portal_root,
            shared_data_cache=shared_data_cache,
        )
        if drift_payload is not None:
            drift_path = emit_drift_portal_page(
                drift_payload,
                portal_root=resolved_portal_root,
                shared_data_cache=shared_data_cache,
            )
        gallery_file, login_file = generate_gallery(
            output_dir=str(resolved_portal_root),
            mode="portal",
        )
        manifest_path: Path | None = resolved_portal_root / "assets" / "manifest.json"
        active_pages = {
            "characterization",
            "qc_outlier",
            "visualizer",
            "audit_workbench",
            "gallery",
            "login",
        }
        if drift_path is not None:
            active_pages.add("db_drift")
        pruned_assets = (
            prune_stale_portal_assets(
                resolved_portal_root,
                manifest_path=manifest_path,
                active_page_ids=active_pages,
            )
            if prune_stale_assets
            else []
        )
    else:
        char_path = metadata_dir / "resource_analysis_dashboard.html"
        qc_path = metadata_dir / "resource_qc_outlier_dashboard.html"
        explorer_path = metadata_dir / "resource_explorer_dashboard.html"
        workbench_path = metadata_dir / "resource_audit_workbench.html"

        char_path.write_text(
            build_analysis_dashboard_html(unified_bundle),
            encoding="utf-8",
        )
        qc_path.write_text(
            build_qc_outlier_dashboard_html(unified_bundle),
            encoding="utf-8",
        )
        explorer_path.write_text(
            build_full_dashboard_html(unified_bundle),
            encoding="utf-8",
        )
        workbench_path.write_text(
            render_workbench_html(workbench_payload),
            encoding="utf-8",
        )
        if drift_payload is not None:
            drift_path = (
                resolved_portal_root / "audit" / "db_environment_drift_dashboard.html"
            )
            drift_path.parent.mkdir(parents=True, exist_ok=True)
            drift_path.write_text(
                render_drift_dashboard_html(drift_payload, mode="standalone"),
                encoding="utf-8",
            )
        gallery_file, login_file = generate_gallery(
            output_dir=str(resolved_portal_root),
            mode="standalone",
        )
        manifest_path = None
        pruned_assets = []

    return {
        "mode": mode,
        "portal_root": resolved_portal_root,
        "manifest_path": manifest_path,
        "snapshot_written": snapshot_written,
        "sidecar_written": sidecar_written,
        "pages": {
            "characterization": char_path,
            "qc_outlier": qc_path,
            "visualizer": explorer_path,
            "audit_workbench": workbench_path,
            "db_drift": drift_path,
            "gallery": Path(gallery_file).resolve(),
            "login": Path(login_file).resolve(),
        },
        "shared_dashboard_bundle": shared_data_cache.get(
            "metadata/dashboard_bundle.json"
        ),
        "workbench_bundle": shared_data_cache.get("metadata/workbench_payload.json"),
        "drift_bundle": shared_data_cache.get("audit/drift_payload.json"),
        "drift_included": drift_path is not None,
        "pruned_assets": pruned_assets,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the unified BioCirV dashboard suite builder."""
    parser = argparse.ArgumentParser(
        description="Build the modular BioCirV 5-product dashboard suite, gallery, and login portal."
    )
    parser.add_argument(
        "--from-snapshot",
        type=Path,
        default=None,
        help="Optional path to pre-extracted dashboard_data_snapshot.json (queries live PostgreSQL once when omitted).",
    )
    parser.add_argument(
        "--sidecar",
        type=Path,
        default=DEFAULT_SIDECAR_PATH,
        help="Path to resource_ai_insights.json sidecar (default: data/insights/resource_ai_insights.json).",
    )
    parser.add_argument(
        "--recompute-sidecar",
        action="store_true",
        help="Force deterministic recomputation of resource insights even when --sidecar exists on disk.",
    )
    parser.add_argument(
        "--write-sidecar",
        action="store_true",
        help="Persist computed resource insights JSON to --sidecar.",
    )
    parser.add_argument(
        "--portal-root",
        type=Path,
        default=DEFAULT_PORTAL_ROOT,
        help="Target root directory for emitted suite artifacts (default: exports/plots).",
    )
    parser.add_argument(
        "--mode",
        choices=("portal", "standalone"),
        default="portal",
        help="Compilation mode: 'portal' (default, shared content-hashed assets) or 'standalone' (self-contained HTML).",
    )

    drift_group = parser.add_mutually_exclusive_group()
    drift_group.add_argument(
        "--include-drift",
        dest="include_drift",
        action="store_true",
        default=None,
        help="Compile Product 5 DB Drift when local/staging/production fingerprints are present (default behavior).",
    )
    drift_group.add_argument(
        "--skip-drift",
        dest="include_drift",
        action="store_false",
        help="Skip compiling Product 5 DB Drift even when fingerprints exist on disk.",
    )
    parser.add_argument(
        "--require-drift",
        action="store_true",
        help="Fail if any of local/staging/production environment fingerprints are missing.",
    )
    parser.add_argument(
        "--fingerprints-dir",
        type=Path,
        default=None,
        help="Optional directory override for {local,staging,production}_fingerprint.json.",
    )
    parser.add_argument(
        "--prune-stale-assets",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Prune unreferenced content-hashed *.<sha8>.{css,js,json} files in portal mode (default: True).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for compiling the BioCirV dashboard suite."""
    args = parse_args(argv)
    summary = build_portal_suite(
        from_snapshot=args.from_snapshot,
        sidecar=args.sidecar,
        recompute_sidecar=args.recompute_sidecar,
        write_sidecar=args.write_sidecar,
        portal_root=args.portal_root,
        mode=args.mode,
        include_drift=args.include_drift,
        require_drift=args.require_drift,
        fingerprints_dir=args.fingerprints_dir,
        prune_stale_assets=args.prune_stale_assets,
    )
    built_count = sum(1 for p in summary["pages"].values() if p is not None)
    print(
        f"[build-suite] Compiled {built_count} HTML artifacts in mode={summary['mode']!r} "
        f"under {summary['portal_root']}"
    )
    if summary["shared_dashboard_bundle"] is not None:
        print(
            f"[build-suite] Shared Pages 1-3 data bundle: {summary['shared_dashboard_bundle'].name}"
        )
    if summary["pruned_assets"]:
        print(f"[build-suite] Pruned {len(summary['pruned_assets'])} stale hashed asset(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
