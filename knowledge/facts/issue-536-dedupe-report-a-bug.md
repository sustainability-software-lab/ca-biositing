---
type: Fact
title: "Open issue #536: deduplicate the Report a Bug modal across the dashboard suite"
description: "Issue #536 (deduplicate Report a Bug modal across all 5 dashboard products and gallery) is resolved by partials/modal_bug_report.html.j2, bug_report_modal.js, and GITHUB_REPO_SLUG in analysis/dashboards/."
tags: [issue, dashboards, refactor, snapshot]
generated: { by: "antigravity:gemini-4-carbon", at: "2026-12-08T01:35:07Z" }
status: stable
governance: context
code_refs: [analysis/dashboards/templates/partials/modal_bug_report.html.j2, analysis/dashboards/static/js/components/bug_report_modal.js, analysis/dashboards/constants.py, analysis/metadata/resource_analysis_dashboard.py, analysis/metadata/resource_audit_workbench.py, analysis/audit/db_environment_drift.py, scripts/generate_dashboard_gallery.py, tests/test_resource_slice_export.py]
stale_after: 2027-06-30
---

## Resolution
Resolved in the `analysis/dashboards/` modular refactoring campaign:
- **Single Jinja2 Partial**: `analysis/dashboards/templates/partials/modal_bug_report.html.j2` (rendered directly on Product 4, Product 5, and Gallery, and included via `partials/modals_suite_shared.html.j2` on Pages 1-3).
- **Single UMD Component**: `analysis/dashboards/static/js/components/bug_report_modal.js` (`initBugReportModal(pageLabel, opts)`, `openBugReportModal`, `closeBugReportModal`, `getBugDiagnosticsObject`), supporting per-page diagnostics callbacks, one `escapeHtml` implementation, `??` nullish coalescing for status/toast messages, `POST /v1/qc/github-issue` persistence, and pre-filled GitHub URL fallback.
- **Single Canonical Repo Constant**: `GITHUB_REPO_SLUG` and `GITHUB_ISSUES_NEW_URL` in `analysis/dashboards/constants.py` and `analysis/dashboards/static/js/core/domain_defs.js`.
- Verified across all five products and the gallery by `tests/test_resource_slice_export.py` and `tests/dashboards_js/`.

## Superseded (Historical Snapshot at `a2c8de8`)
Previously, four separate inline copies of the Report a Bug modal HTML and JS lived in `resource_analysis_dashboard.py` (Products 1-3), `resource_audit_workbench.py` (Product 4), `db_environment_drift.py` (Product 5), and `scripts/generate_dashboard_gallery.py` (Gallery).

# Related Concepts
- [Report a Bug links and the bug-issue API default point at uw-ssec/ca-biositing, not the origin repo](../bugs/dashboards-report-bug-github-repo-mismatch.md): repo-name divergence the issue does not cover
- [Five-product BioCirV resource dashboard suite and how each is generated](../architecture/analysis-resource-dashboard-suite.md): the suite whose four copies the issue consolidates
- [Plot regeneration, HTML gallery index, and GitHub Pages deploy](../architecture/analysis-regeneration-and-gallery.md): gallery and dashboard generation that the modal copies live in
