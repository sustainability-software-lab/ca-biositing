---
type: Bug
title: deployment/README.md describes a dashboard privacy gate and bucket settings the code does not implement
description: gh-pages.yml now implements the opt-in empty GH_PAGES_GALLERY_GLOB and unconditional denylist; storage.py public_access_prevention wording in deployment/README.md remains open.
tags: [bug, docs, drift, dashboards, github-pages, privacy]
generated: { by: "antigravity:gemini-4-carbon", at: "2026-12-11T19:30:23Z" }
status: stable
governance: context
code_refs: [deployment/README.md, deployment/cloud/gcp/infrastructure/storage.py, .github/workflows/gh-pages.yml]
stale_after: 2026-12-31
---

## Status
Partially resolved in `.github/workflows/gh-pages.yml`:
- `GH_PAGES_GALLERY_GLOB` now defaults to `""` (opt-in via repository variable `vars.GH_PAGES_GALLERY_GLOB`), matching `deployment/README.md:1046-1049`.
- The unconditional `case` denylist in `gh-pages.yml` now blocks all 5 internal dashboard HTML files (`resource_analysis_dashboard.html`, `resource_qc_outlier_dashboard.html`, `resource_explorer_dashboard.html`, `resource_audit_workbench.html`, `db_environment_drift_dashboard.html`), `index.html`, `login.html`, `assets/manifest.json`, and all JSON payloads/snapshots (`dashboard_bundle*.json`, `dashboard_data_snapshot*.json`, `workbench_payload*.json`, `*db_snapshot*.json`, `*env_fingerprint*.json`, `*resource_ai_insights*.json`, `audit/*`).

## Remaining item
- `deployment/README.md:1000` still mentions `public_access_prevention="enforced"` on the GCS bucket (`deployment/cloud/gcp/infrastructure/storage.py` uses uniform bucket-level access without setting `public_access_prevention` explicitly) and says `gh-pages.yml` copies into MkDocs `site/` rather than `_site/gallery/`.
