---
type: Architecture
title: Five-product BioCirV resource dashboard suite and how each is generated
description: "Modular dual-mode (portal/standalone) 5-product BioCirV dashboard suite compiled via analysis/dashboards/ (Jinja2 templates, content-hashed UMD static assets, and build_suite.py)."
tags: [dashboards, analysis, qc, html, snapshot, pixi]
generated: { by: "antigravity:gemini-4-carbon", at: "2026-12-11T19:30:22Z" }
status: stable
governance: context
code_refs: [analysis/dashboards/build_suite.py, analysis/dashboards/compiler.py, analysis/metadata/resource_analysis_dashboard.py, analysis/metadata/resource_explorer_dashboard.py, analysis/metadata/resource_insights_engine.py, analysis/metadata/resource_audit_workbench.py, analysis/audit/db_environment_drift.py, scripts/generate_dashboard_gallery.py, .github/workflows/dashboard-artifacts.yml, .github/workflows/gh-pages.yml, tests/fixtures/minimal_dashboard_snapshot.json, .agents/skills/resource-analysis-dashboards/SKILL.md]
stale_after: 2026-12-31
---

## Purpose
The BioCirV analysis dashboards are compiled from shared Jinja2 templates (`analysis/dashboards/templates/`) and modular UMD CSS/JS assets (`analysis/dashboards/static/`) via `analysis.dashboards.DashboardCompiler` and the unified orchestrator `analysis/dashboards/build_suite.py`. Together they make up the five-product suite, gallery index (`index.html`), and login portal (`login.html`).

## Compilation modes (`portal` vs `standalone`)
- **`mode="portal"` (default in `build_suite.py`, Pixi `refresh-dashboards` / `build-dashboard-suite`, and CI/GCS)**:
  - Emits lightweight HTML shells (`< 100 KB`, typically `~20–85 KB`) referencing content-hashed shared core bundles (`assets/biocirv-core.<sha8>.css`, `assets/biocirv-core.<sha8>.js`), page-specific bundles (`assets/<page_id>.<sha8>.{css,js}`), and `assets/manifest.json`.
  - Enforces the **Shared Single-Bundle Invariant**: `prepare_dashboard_payload(raw_payload, insights)` runs once and shares a single `shared_data_cache` across Pages 1, 2, and 3 so all three pages load the exact same `metadata/dashboard_bundle.<sha8>.json`.
  - Preserves RBAC asset boundaries: Product 4 writes `metadata/workbench_payload.<sha8>.json`; Product 5 writes `audit/drift_payload.<sha8>.json` strictly under `audit/` (gated to `admin` by `/v1/dashboards/*`); `login.html` is always rendered 100% self-contained (`include_core_assets=False`) so unauthenticated users trigger zero sub-asset redirects; `GET /v1/dashboards` redirects (`307`) to `/v1/dashboards/index.html` so relative `./assets/*` and card links resolve under `/v1/dashboards/`.
  - Prunes unreferenced `*.[0-9a-f]{8}.{css,js,json}` files under `assets/`, `metadata/`, and `audit/` (`--prune-stale-assets`, default `True`).
  - FastAPI (`_serve_authenticated_dashboard` in `main.py`) serves `*.[0-9a-f]{8}.{js,css,json}` with `Cache-Control: private, max-age=31536000, immutable` (never `public`) and `.html` / `manifest.json` with `Cache-Control: private, no-cache`.
- **`mode="standalone"` (default on individual single-script CLIs and collaborator `.html` slice exports)**:
  - Inlines all CSS, UMD JS, and escaped JSON (`window.__BIOCIRV_INLINE_BUNDLE__`) into a single self-contained `.html` file that opens offline via `file://`. In portal mode, in-browser collaborator slice export (`slice_bundler.js`) uses `injectSlicedBundleIntoHtml`, `inlineExternalAssetsForStandaloneSlice`, and `appendBundledPagesScript` to produce an offline standalone `.html` slice.

## Key files
| Path | Role |
| --- | --- |
| `analysis/dashboards/compiler.py` | `DashboardCompiler`, `PageBuildSpec`, `render_standalone_html`, `emit_portal_page`, `escape_json_for_html_script`, `node --check` validation |
| `analysis/dashboards/build_suite.py` | `build_portal_suite()` and CLI (`--from-snapshot`, `--sidecar`, `--recompute-sidecar`, `--write-sidecar`, `--mode`, `--portal-root`, `--include-drift`/`--skip-drift`/`--require-drift`, `--prune-stale-assets`) |
| `analysis/dashboards/constants.py` | Shared analytical domain definitions (`DOMAIN_DEFS`), IUPAC symbols, QC thresholds, `GITHUB_REPO_SLUG` (`sustainability-software-lab/ca-biositing`), CDN URLs |
| `analysis/dashboards/replicate_keys.py` | Canonical 6-part replicate group key normalization and matching shared across Python generators |
| `analysis/dashboards/templates/` | `base.html.j2`, shared partials (`modal_bug_report.html.j2`, `modal_slice_export.html.j2`, `popover_show_me.html.j2`), and 7 page templates |
| `analysis/dashboards/static/` | Shared tokens/shell CSS, page CSS, and UMD JS modules (`core/*`, `components/*`, `pages/*`) tested via `node --test tests/dashboards_js/` |
| `analysis/metadata/resource_analysis_dashboard.py` | `prepare_dashboard_payload()`, `emit_analysis_portal_pages()`, and standalone builders for Page 1 & Page 2 |
| `analysis/metadata/resource_explorer_dashboard.py` | `fetch_all_resource_data()` (single-pass live SQL query), `emit_visualizer_portal_page()`, and standalone builders for Page 3 & Quick Widget |
| `analysis/metadata/resource_insights_engine.py` | Deterministic statistical outlier screening, RSD variance decomposition, and bench-note AI insights sidecar |
| `analysis/metadata/resource_audit_workbench.py` | `build_workbench_payload()`, `emit_workbench_portal_page()`, and standalone builder for Product 4 |
| `analysis/audit/db_environment_drift.py` | 4-layer DB fingerprint extraction, `emit_drift_portal_page()`, and standalone builder for Product 5 |
| `scripts/generate_dashboard_gallery.py` | `generate_gallery(..., mode="standalone" | "portal")` emitting `index.html` and self-contained `login.html` |

## Commands & CI
- Pixi tasks (`pixi.toml`): `build-dashboard-suite`, `refresh-dashboards` / `update-resource-dashboard` (single-pass live DB query + `--recompute-sidecar --write-sidecar --mode portal`), `test-dashboard-js` (`node --test tests/dashboards_js/`), plus individual standalone tasks (`build-resource-analysis-dashboard`, `build-resource-explorer-dashboard`, `build-resource-audit-workbench`, `db-drift-compare`, `update-gallery`).
- `.github/workflows/dashboard-artifacts.yml` compiles `exports/plots/` in `--mode portal`, runs `pixi run test-dashboard-js` and `node --check` + local asset link verification across all 7 HTML files and `assets/*.js`, and rsyncs `exports/plots/` to GCS (`--delete-unmatched-destination-objects` on `latest/`).
- `.github/workflows/gh-pages.yml` defaults `GH_PAGES_GALLERY_GLOB` to `""` (opt-in only) and enforces an unconditional denylist blocking all 5 internal dashboards, `index.html`, `login.html`, `assets/manifest.json`, and raw JSON data bundles (`dashboard_bundle*.json`, `workbench_payload*.json`, `audit/*`), rendering a public fallback banner pointing users to `/v1/dashboards/`.

## Superseded
Prior to the `analysis/dashboards/` strangler-fig refactoring, each generator embedded inline multi-thousand-line HTML/CSS/JS template strings directly inside Python modules and emitted only monolithic multi-megabyte standalone HTML files with duplicated shared helpers and 3x serialized copies of the dataset across Pages 1-3.
