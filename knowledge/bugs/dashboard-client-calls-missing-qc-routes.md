---
type: Bug
title: Dashboard client calls /v1/qc routes that do not exist; failures fall back to local-only state
description: "Resolved: modular qc_client.js and live_qc_overlay.js call registered /v1/qc/decisions, /v1/qc/decisions/{id}/revert, and /v1/qc/auth/config routes in qc_review.py."
tags: [qc, dashboard, frontend, bug]
generated: { by: "antigravity:gemini-4-carbon", at: "2026-12-08T01:35:07Z" }
status: stable
governance: context
code_refs: [analysis/dashboards/static/js/core/qc_client.js, analysis/dashboards/static/js/components/live_qc_overlay.js, analysis/metadata/resource_analysis_dashboard.py, src/ca_biositing/webservice/ca_biositing/webservice/v1/endpoints/qc_review.py]
stale_after: 2026-12-31
---

## Resolution
Resolved in the `analysis/dashboards/` modular client and `/v1/qc` endpoint alignment:
- **Approve / Submit Stage 1 Decision**: `BioCirvQcClient.submitDecision` and `approveDecision` in `analysis/dashboards/static/js/core/qc_client.js` post to the registered `POST /v1/qc/decisions` endpoint (`qc_review.py`).
- **Revert Decision**: `BioCirvQcClient.revertDecision` in `analysis/dashboards/static/js/core/qc_client.js` posts to `POST /v1/qc/decisions/{decision_id}/revert`, which is registered on the `/v1/qc` router in `src/ca_biositing/webservice/ca_biositing/webservice/v1/endpoints/qc_review.py` (guarded by `normalizeServerDecisionId` so offline-only local IDs are not sent as invalid integer path params).
- **Auth Config**: `initAnalystSignInBar` in `analysis/dashboards/static/js/components/live_qc_overlay.js` fetches the registered `GET /v1/qc/auth/config` route (`qc_review.py`).
- Offline fallback entries are explicitly tagged `sync_status: "local_only"` and `source: "local"` (`status: "saved_offline"` / `"approved_offline"` / `"reverted_offline"`).

## Superseded (Historical Symptom at `a2c8de8`)
At `a2c8de8`, inline JS embedded inside `analysis/metadata/resource_analysis_dashboard.py` posted to unregistered `/v1/qc/decisions/approve`, `/v1/qc/decisions/{id}/revert`, and `/v1/qc/auth-config` paths and silently fell back to `localStorage`.

# Related Concepts
- [/v1/qc API: routes, auth, request and response shapes](../architecture/qc-review-api-v1-qc.md): the registered routes
- [Metadata and summary dashboards (analysis/metadata)](../architecture/analysis-metadata-dashboards.md): generator that embeds the client
