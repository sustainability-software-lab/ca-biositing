---
type: Architecture
title: "gh-pages.yml: builds the public Pages gallery from the GCS latest bundle"
description: Pages deploy that enforces an opt-in empty GH_PAGES_GALLERY_GLOB default and unconditional denylist blocking all 5 internal dashboards and raw JSON payloads.
tags: [ci, github-pages, dashboards, gcs, privacy]
generated: { by: "antigravity:gemini-4-carbon", at: "2026-12-11T19:30:22Z" }
status: stable
governance: context
code_refs: [.github/workflows/gh-pages.yml, resources/assets/index.html, scripts/generate_dashboard_gallery.py]
stale_after: 2026-12-31
---

## Purpose
Deploys the public GitHub Pages site while enforcing a two-layer privacy gate so internal laboratory dashboards, bench notes, raw snapshots, and analyst emails are never exposed publicly by default.

## Key files
| path:line | role |
|---|---|
| `.github/workflows/gh-pages.yml:3-18` | `push` and `pull_request` triggers on `resources/assets`, gallery scripts, and `analysis/dashboards/**` |
| `.github/workflows/gh-pages.yml:19-26` | `workflow_run` on `Build & Export BioCirV Dashboards & Drift Audit`, branch `main` |
| `.github/workflows/gh-pages.yml:37-47` | `DASHBOARDS_ENV` (`staging`), bucket, reader SA, and opt-in empty default `GH_PAGES_GALLERY_GLOB: ""` |
| `.github/workflows/gh-pages.yml:90-147` | Optional GCS fetch when `GALLERY_GLOB` is set, unconditional `case` denylist blocking all internal HTML/JSON/JS/CSS bundles, and public placeholder `_site/gallery/index.html` pointing to `/v1/dashboards/` |

## How it works
1. Runs after `dashboard-artifacts.yml` completes successfully on `main`, or on a push/PR touching its watched paths.
2. Uses `GALLERY_GLOB` (`vars.GH_PAGES_GALLERY_GLOB || env.GH_PAGES_GALLERY_GLOB`, defaulting to `""`).
3. Even when `vars.GH_PAGES_GALLERY_GLOB` is configured (e.g., for explicit public slice HTML exports), the `case "$rel_path"` denylist unconditionally rejects `index.html`, `login.html`, `assets/manifest.json`, all 5 internal product HTMLs, `metadata/dashboard_bundle*.json`, `metadata/dashboard_data_snapshot*.json`, `metadata/workbench_payload*.json`, `*db_snapshot*.json`, `*env_fingerprint*.json`, `*resource_ai_insights*.json`, `audit/*`, and internal page JS/CSS bundles.
4. When `_site/gallery/index.html` is not staged, writes the public fallback landing page directing users to the authenticated BioCirV Portal (`/v1/dashboards/`).

## Superseded
Previously `GH_PAGES_GALLERY_GLOB` defaulted to staging `index.html` and Product 1 (`metadata/resource_analysis_dashboard.html`). Owner confirmed internal characterization data, bench notes, and analyst emails should not be published publicly on GitHub Pages.
