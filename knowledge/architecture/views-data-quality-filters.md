---
type: Architecture
title: "common.py: the single gatekeeper for view data-quality filters"
description: "Lists every filter dimension, constant, and helper in data_portal_views/common.py, including EXCLUDED_EXPERIMENTS (icp27kh), global replicate RSD > 20% with ICP/XRF 100 ppm floor, linked-parameter cascades, and lignin+ coalescing."
tags: [views, data-quality, filters, qc, common.py, pipeline, datamodels, fact]
generated: { by: agent/cli, at: "2026-12-02T18:24:20Z" }
status: stable
governance: constraint
code_refs: [src/ca_biositing/datamodels/ca_biositing/datamodels/data_portal_views/common.py, src/ca_biositing/datamodels/tests/test_view_filters.py, scripts/filter_funnel_snapshot.py]
---

## Purpose
`data_portal_views/common.py` is where every record-exclusion rule for the views lives. Its docstring states the rule: add exclusions here, then run `pixi run compile-mv-fixes`; do not add inline literals to view modules.

## Key files
| Path | Symbol | Current value / role |
|---|---|---|
| `common.py` | `EXCLUDED_RESOURCES`, `get_resource_filter` | Excludes sargassum, #n/a, n/a, blank, lab media, alfalfa, almond hulls/shells mix variants, almond woodchips |
| `common.py` | `EXCLUDED_VOLUME_SUBSTREAMS` | Corn stover cobs, husks, stalks (volume estimate only) |
| `common.py` | `EXCLUDED_PRIMARY_AG_PRODUCTS` | empty placeholder |
| `common.py` | `EXCLUDED_EXPERIMENTS`, `get_experiment_filter` | `["icp27kh"]` (Sept 5, 2025 ICP-OES batch `ucd_anlab_26f046_20250905`); case/whitespace-normalized, preserves `Experiment.id IS NULL` |
| `common.py` | `EXCLUDED_REPLICATES` | empty placeholder (direct replicate-no blacklisting) |
| `common.py` | `MAX_REPLICATE_RSD_PERCENT`, `RSD_ZERO_MEAN_EPSILON` | `20.0%` global replicate-set RSD cap, `1e-12` zero-mean guard (retains singletons `n=1` and zero-mean groups) |
| `common.py` | `RSD_TRACE_FLOOR_ANALYSIS_TYPES`, `RSD_TRACE_FLOOR_PPM`, `RSD_PPM_UNITS` | `100.0 ppm` trace-floor exemption applied ONLY to ICP and XRF in ppm-like units (`ppm`, `mg/kg`, `ug/g`, `µg/g`) |
| `common.py` | `PROXIMATE_ROOT_PARAMETERS`, `PROXIMATE_FURNACE_PARAMETERS`, `COMPOSITIONAL_GLUCAN_PARAMETERS`, `COMPOSITIONAL_XYLAN_PARAMETERS` | Linked-parameter RSD cascade groups: proximate moisture/total solids -> drop all proximate; ash/ash solids/volatile solids/fixed carbon -> drop furnace subset; compositional glucan<->glucose and xylan<->xylose drop as pairs; lignin is independent |
| `common.py` | `normalize_parameter_name_expr` | Coalesces `lignin+` / `lignin +` into `lignin` everywhere (optionally maps `ash` -> `ash solids`) |
| `common.py` | `get_replicate_rsd_fail_expr`, `get_replicate_rsd_stats_subquery`, `get_linked_parameter_rsd_cascade_subquery`, `get_linked_parameter_rsd_pass_clause` | CTE-capable SQLAlchemy helpers enforcing global Aim 1 + Aim 2 RSD > 20% exclusion with `CASE` + `NULLIF(..., 0.0, type_=Float)` division-by-zero protection |
| `common.py` | `EXCLUDED_PROVIDERS`, `get_provider_filter` | `["jaguar"]` |
| `common.py` | `MIN_PRODUCTION_DATA_YEAR`, `get_min_year_filter` | `2017`; used by `mv_usda_county_production` and `mv_biomass_volume_estimate` |
| `common.py` | `MAX_ETL_LOAD_DATE`, `get_etl_load_date_filter` | `2026-12-31` stopgap tracked in issue #566 |
| `common.py` | `EXCLUDED_QC_STATUSES`, `get_qc_status_filter` | `["fail"]` |
| `common.py` | `PROXIMATE_SUM_*` (95-105), `COMPOSITIONAL_SUM_*` (40-105), `ICP_MAX_PPM` (500000), `ULTIMATE_MAX_PERCENT` (100) | value checks |
| `common.py` | `ULTIMATE_PARAMETERS` | carbon, nitrogen, oxygen, sulfur, hydrogen |
| `common.py` | `analysis_metrics`, `resource_analysis_map` | shared subqueries (QC, load date, and experiment exclusions applied across all 11 branches) |
| `common.py` | `get_ultimate_filter`, `get_icp_filter`, `get_sum_constraints_subquery` | parameter whitelist, ICP ppm enforcement & cap, per-experiment proximate/compositional sums |
| `common.py` | `log_filter_summary` | prints rows removed per filter (used by `refresh_all_views(log_summary=True)`) |

Structural & behavioral tests: `src/ca_biositing/datamodels/tests/test_view_filters.py` and `src/ca_biositing/datamodels/tests/test_biocirv_public_views.py`.

## How it works
Each analytical view imports the helpers it needs from `common.py` (`biocirv_public_views/_base_observations.py`, `views.py`, `mv_biomass_composition.py`, `mv_biomass_sample_stats.py`, `mv_biomass_fermentation.py`, `mv_biomass_gasification.py`). Proximate/compositional mass-balance sum constraints are evaluated on pre-RSD QC-passing rows, then replicate-set RSD > 20% and linked-parameter cascades are applied via `WITH` CTEs and `IS NOT DISTINCT FROM` joins.

## Gotchas
- `usda_census_view`, `mv_usda_county_production` and `mv_billion_ton_county_production` apply none of these filters by design.
- Filter changes are not retroactive: they show up only after `compile-mv-fixes`, `migrate`, and `refresh-views`.
- `get_replicate_rsd_stats_subquery` must remain an unfiltered `GROUP BY` (no `WHERE` clause) so downstream `outerjoin` + `coalesce(rsd_fail, 0) == 0` always finds a matching stats group.

## History
- 5ab52b8 (PR #382, 2026-06-01): filters added to analysis tables.
- c0f0b62 (PR #431): alfalfa, almond exclusions.
- d4f6b33 (PR #472, 2026-09-02): jaguar provider excluded (migration 0022).
- 85373ad (PR #492, closes #476/#480, 2026-10-08): centralization and baseline funnel snapshot.
- 2026-12-02 (`feat/global-icp-cutoff-and-rsd-filter`, migration 0036): excluded `icp27kh`, enforced global Aim 1 + Aim 2 replicate-set RSD > 20% with ICP/XRF 100 ppm trace floor and linked-parameter proximate/compositional cascades, and coalesced `lignin+` into `lignin` everywhere.
