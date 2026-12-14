---
type: Bug
title: "Report a Bug links and the bug-issue API default point at uw-ssec/ca-biositing, not the origin repo"
description: "Resolved: Report a Bug modal, constants.py, domain_defs.js, and /v1/qc/github-issue all default to sustainability-software-lab/ca-biositing."
tags: [bug, dashboards, github-issues, qc]
generated: { by: "antigravity:gemini-4-carbon", at: "2026-12-11T19:30:43Z" }
status: stable
governance: context
code_refs: [analysis/metadata/resource_analysis_dashboard.py, analysis/metadata/resource_audit_workbench.py, analysis/audit/db_environment_drift.py, scripts/generate_dashboard_gallery.py, src/ca_biositing/webservice/ca_biositing/webservice/v1/endpoints/qc_review.py, tests/test_resource_slice_export.py]
stale_after: 2026-12-31
---

## Resolution
Unified all client and server GitHub issue targets onto the canonical origin repository `sustainability-software-lab/ca-biositing`:
- `analysis/dashboards/constants.py`: `GITHUB_REPO_SLUG = "sustainability-software-lab/ca-biositing"` and `GITHUB_ISSUES_NEW_URL`.
- `analysis/dashboards/static/js/core/domain_defs.js`, `bug_report_modal.js`, and `submit_finding_modal.js`: unified onto `sustainability-software-lab/ca-biositing`.
- `src/ca_biositing/webservice/ca_biositing/webservice/v1/endpoints/qc_review.py`: updated `os.getenv("GITHUB_REPO", "sustainability-software-lab/ca-biositing")` default so `urllib.request.urlopen` `POST /repos/{repo}/issues` hits the canonical repository directly without a `301` redirect converting `POST` to `GET`, and added a defensive `isinstance(resp_payload, dict)` guard.

## Superseded
Previously Products 4-5, the gallery, and `qc_review.py` defaulted to `uw-ssec/ca-biositing` (PR #535, commit `a2c8de8`), causing `301` redirects on `POST` requests.
