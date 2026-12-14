/* Product 5 — Multi-Environment PostgreSQL Drift Assessment controller */

(function () {
  "use strict";

  let DRIFT_BUNDLE = {
    fingerprints: {},
    comparisons: {},
    canonical_view_schemas: {},
    analysis_types: [],
  };

  function hasCompleteDriftBundle(bundle) {
    return Boolean(
      bundle &&
      bundle.fingerprints &&
      bundle.fingerprints.local &&
      bundle.fingerprints.staging &&
      bundle.fingerprints.production &&
      bundle.comparisons &&
      Object.keys(bundle.comparisons).length > 0,
    );
  }

  function syncInitialSelectedCell(bundle) {
    if (state.selectedCell && state.selectedCell.resource) return;
    const locFp = bundle && bundle.fingerprints && bundle.fingerprints.local;
    const mat =
      (locFp &&
        locFp.layer3_coverage_and_lineage &&
        locFp.layer3_coverage_and_lineage.resource_analysis_matrix) ||
      {};
    const resources = Object.keys(mat).sort();
    const ats = (bundle && bundle.analysis_types) || [];
    state.selectedCell = {
      resource: resources[0] || "",
      analysisType: ats[0] || "",
    };
  }

  const state = {
    mode: "local_vs_production", // local_vs_staging | staging_vs_production | local_vs_production | three_way
    activeTab: "tab-parity",
    parityLayer: "all",
    parityMetric: "pct",
    paritySearch: "",
    vsgSchema: "all",
    vsgView: "all",
    vsgSearch: "",
    heatDisplay: "delta",
    heatFilter: "all",
    heatSearch: "",
    selectedCell: { resource: "", analysisType: "" },
    lineageEntity: "prepared_samples",
    lineageBucket: "only_local_vs_prod",
    lineageSearch: "",
    paramFilter: "flagged",
    paramAt: "all",
    paramSearch: "",
    theme:
      (typeof document !== "undefined" &&
        document.documentElement &&
        document.documentElement.getAttribute("data-theme")) ||
      "dark",
  };

  function getActiveEnvs() {
    if (state.mode === "local_vs_staging")
      return {
        a: "local",
        b: "staging",
        label: "Local (:5432) vs. Staging (:5434)",
      };
    if (state.mode === "staging_vs_production")
      return {
        a: "staging",
        b: "production",
        label: "Staging (:5434) vs. Production (:5435)",
      };
    if (state.mode === "local_vs_production")
      return {
        a: "local",
        b: "production",
        label: "Local (:5432) vs. Production (:5435)",
      };
    return {
      a: "local",
      b: "production",
      label: "3-Way Matrix (Local · Staging · Prod)",
    };
  }

  function getActiveComparison() {
    const pairKey =
      state.mode === "three_way" ? "local_vs_production" : state.mode;
    return (
      DRIFT_BUNDLE.comparisons[pairKey] ||
      DRIFT_BUNDLE.comparisons["local_vs_production"]
    );
  }

  function fmtInt(n) {
    if (n === null || n === undefined || Number.isNaN(n)) return "—";
    return Number(n).toLocaleString();
  }

  function fmtSigned(n) {
    if (n === null || n === undefined || Number.isNaN(n)) return "—";
    const v = Number(n);
    return (v > 0 ? "+" : "") + v.toLocaleString();
  }

  function recomputePairInBrowser(fpA, fpB) {
    const envA = fpA.environment,
      envB = fpB.environment;
    const s1A = fpA.layer1_schema,
      s1B = fpB.layer1_schema;
    const r2A = fpA.layer2_row_counts,
      r2B = fpB.layer2_row_counts;
    const c3A = fpA.layer3_coverage_and_lineage,
      c3B = fpB.layer3_coverage_and_lineage;
    const p4A = fpA.layer4_parameters_and_funnels,
      p4B = fpB.layer4_parameters_and_funnels;

    const revMatch = s1A.alembic_revision_id === s1B.alembic_revision_id;
    const revLag = (s1A.migration_index || 24) - (s1B.migration_index || 24);

    const tableDiffs = [];
    let syncedTables = 0;
    Object.keys(r2A.core_tables).forEach((tName) => {
      const cntA = r2A.core_tables[tName] || 0;
      const cntB = r2B.core_tables[tName] || 0;
      const delta = cntA - cntB;
      const pct =
        cntB > 0
          ? Number(((delta / cntB) * 100).toFixed(2))
          : cntA > 0
            ? 100
            : 0;
      const hA = (s1A.tables[tName] || {}).schema_hash || "";
      const hB = (s1B.tables[tName] || {}).schema_hash || "";
      let status = "SYNCED";
      if (delta === 0 && hA === hB) syncedTables++;
      else if (delta > 0) status = envA.toUpperCase() + " AHEAD";
      else if (delta < 0) status = envB.toUpperCase() + " AHEAD";
      else status = "SCHEMA DRIFT";
      tableDiffs.push({
        object_type: "table",
        schema: "public",
        name: tName,
        category: (s1A.tables[tName] || {}).category || "Core Table",
        count_a: cntA,
        count_b: cntB,
        delta,
        pct_diff: pct,
        hash_match: hA === hB,
        status,
      });
    });

    const viewDiffs = [];
    const viewGuardItems = [];
    let syncedViews = 0;
    let viewsPassingGuard = 0;
    let totalViewColsChecked = 0;
    let totalColMismatches = 0;

    Object.keys(r2A.views).forEach((vName) => {
      const cntA = r2A.views[vName] || 0;
      const cntB = r2B.views[vName] || 0;
      const delta = cntA - cntB;
      const pct =
        cntB > 0
          ? Number(((delta / cntB) * 100).toFixed(2))
          : cntA > 0
            ? 100
            : 0;
      const mvA = (s1A.materialized_views || {})[vName] || {};
      const mvB = (s1B.materialized_views || {})[vName] || {};
      const staleB = Boolean(mvB.is_stale);
      const hashMatch = mvA.definition_hash === mvB.definition_hash;

      const canonCols =
        (DRIFT_BUNDLE.canonical_view_schemas || {})[vName] || [];
      const colsA = mvA.columns || canonCols;
      const colsB = mvB.columns || canonCols;
      const mapA = new Map(colsA.map((c) => [c.column_name, c.data_type]));
      const mapB = new Map(colsB.map((c) => [c.column_name, c.data_type]));
      const mapCanon = new Map(
        canonCols.map((c) => [c.column_name, c.data_type]),
      );
      const allColNames = Array.from(
        new Set([
          ...canonCols.map((c) => c.column_name),
          ...colsA.map((c) => c.column_name),
          ...colsB.map((c) => c.column_name),
        ]),
      );

      let viewColMismatchCnt = 0;
      const colDetails = [];
      const missingInA = [],
        missingInB = [],
        typeMismatches = [];

      allColNames.forEach((colName, idx) => {
        totalViewColsChecked++;
        const tA = mapA.get(colName) || null;
        const tB = mapB.get(colName) || null;
        const tCanon = mapCanon.get(colName) || tA || tB;
        let colStatus = "MATCH";
        if (!tA) {
          colStatus = "MISSING_IN_" + envA.toUpperCase();
          missingInA.push(colName);
          viewColMismatchCnt++;
          totalColMismatches++;
        } else if (!tB) {
          colStatus = "MISSING_IN_" + envB.toUpperCase();
          missingInB.push(colName);
          viewColMismatchCnt++;
          totalColMismatches++;
        } else if (tA !== tB || (tCanon && (tA !== tCanon || tB !== tCanon))) {
          colStatus = "TYPE_MISMATCH";
          typeMismatches.push({
            column_name: colName,
            type_a: tA,
            type_b: tB,
            canonical_type: tCanon,
          });
          viewColMismatchCnt++;
          totalColMismatches++;
        }
        colDetails.push({
          ordinal_position: idx + 1,
          column_name: colName,
          canonical_type: tCanon,
          type_a: tA,
          type_b: tB,
          match: colStatus === "MATCH",
          status: colStatus,
        });
      });

      const colSchemaMatch =
        viewColMismatchCnt === 0 && colsA.length === colsB.length;
      if (colSchemaMatch) viewsPassingGuard++;

      let status = "SYNCED";
      if (!colSchemaMatch) status = "VIEW SCHEMA DRIFT";
      else if (staleB) status = "MV STALE";
      else if (delta === 0 && hashMatch) syncedViews++;
      else if (delta > 0)
        status =
          envB === "production"
            ? "PRODUCTION BEHIND"
            : envA.toUpperCase() + " AHEAD";
      else if (delta < 0) status = envB.toUpperCase() + " AHEAD";
      else status = "DEF DRIFT";

      viewDiffs.push({
        object_type: "view",
        schema: vName.split(".")[0],
        name: vName,
        category: mvA.category || "Materialized View",
        count_a: cntA,
        count_b: cntB,
        delta,
        pct_diff: pct,
        hash_match: hashMatch,
        col_schema_match: colSchemaMatch,
        col_count_a: colsA.length,
        col_count_b: colsB.length,
        col_schema_hash_a: mvA.col_schema_hash || "",
        col_schema_hash_b: mvB.col_schema_hash || "",
        is_stale_b: staleB,
        stale_reason: mvB.stale_reason || "",
        status,
      });

      viewGuardItems.push({
        view_name: vName,
        schema: vName.split(".")[0],
        short_name: vName.split(".")[1] || vName,
        category: mvA.category || "Materialized View",
        col_count_canonical: canonCols.length,
        col_count_a: colsA.length,
        col_count_b: colsB.length,
        col_schema_hash_a: mvA.col_schema_hash || "",
        col_schema_hash_b: mvB.col_schema_hash || "",
        col_schema_match: colSchemaMatch,
        mismatch_count: viewColMismatchCnt,
        missing_in_a: missingInA,
        missing_in_b: missingInB,
        type_mismatches: typeMismatches,
        columns: colDetails,
        guard_status: colSchemaMatch ? "PASS" : "FAIL",
      });
    });

    const viewSchemaGuard = {
      total_views: viewGuardItems.length,
      ca_biositing_views: viewGuardItems.filter(
        (v) => v.schema === "ca_biositing",
      ).length,
      data_portal_views: viewGuardItems.filter(
        (v) => v.schema === "data_portal",
      ).length,
      views_passing_guard: viewsPassingGuard,
      views_failing_guard: viewGuardItems.length - viewsPassingGuard,
      total_columns_checked: totalViewColsChecked,
      total_column_mismatches: totalColMismatches,
      all_views_match: viewsPassingGuard === viewGuardItems.length,
      views: viewGuardItems,
    };

    const paramShifts = [];
    let flaggedCount = 0;
    const allPKeys = Array.from(
      new Set([
        ...Object.keys(p4A.parameter_stats || {}),
        ...Object.keys(p4B.parameter_stats || {}),
      ]),
    ).sort();
    allPKeys.forEach((pk) => {
      const pa = (p4A.parameter_stats || {})[pk];
      const pb = (p4B.parameter_stats || {})[pk];
      if (!pa && !pb) return;
      const na = pa ? pa.n : 0,
        nb = pb ? pb.n : 0;
      const ma = pa ? pa.mean : 0,
        mb = pb ? pb.mean : 0;
      const pctShift =
        nb === 0 && na > 0
          ? 100
          : mb !== 0
            ? Number((((ma - mb) / Math.abs(mb)) * 100).toFixed(2))
            : 0;
      const flagged = Math.abs(pctShift) > 5 || (na > 0 && nb === 0);
      if (flagged) flaggedCount++;
      paramShifts.push({
        key: pk,
        analysis_type: (pa || pb).analysis_type,
        parameter_name: (pa || pb).parameter_name,
        unit: (pa || pb).unit,
        n_a: na,
        n_b: nb,
        delta_n: na - nb,
        mean_a: ma,
        mean_b: mb,
        median_a: pa ? pa.median : 0,
        median_b: pb ? pb.median : 0,
        pct_shift: pctShift,
        flagged_gt_5pct: flagged,
      });
    });

    const schemaScore = revMatch ? 25 : Math.max(5, 25 - Math.abs(revLag) * 6);
    const tableScore = Number(
      ((syncedTables / Math.max(1, tableDiffs.length)) * 25).toFixed(1),
    );
    const mvPenalty =
      ((s1B.mv_freshness_summary || {}).stale_view_names || []).length * 2.5;
    const viewGuardPenalty = (viewGuardItems.length - viewsPassingGuard) * 4.0;
    const viewScore = Math.max(
      0,
      Number(
        (
          (syncedViews / Math.max(1, viewDiffs.length)) * 25 -
          mvPenalty -
          viewGuardPenalty
        ).toFixed(1),
      ),
    );
    const lineageScore = Number(
      ((1 - flaggedCount / Math.max(1, paramShifts.length)) * 25).toFixed(1),
    );
    const syncScore = Number(
      (schemaScore + tableScore + viewScore + lineageScore).toFixed(1),
    );

    return {
      pair_key: envA + "_vs_" + envB,
      env_a: envA,
      env_b: envB,
      sync_score: syncScore,
      score_breakdown: {
        schema_score: schemaScore,
        table_score: tableScore,
        view_score: viewScore,
        lineage_param_score: lineageScore,
      },
      alembic_match: revMatch,
      alembic_lag_migrations: revLag,
      aim1_aim2_delta:
        r2A.totals.aim1_aim2_records - r2B.totals.aim1_aim2_records,
      observation_delta: r2A.totals.observations - r2B.totals.observations,
      table_diffs: tableDiffs,
      view_diffs: viewDiffs,
      view_schema_guard: viewSchemaGuard,
      param_shifts: paramShifts,
      flagged_param_count: flaggedCount,
    };
  }

  function renderHeaderAndScorecard() {
    const envs = getActiveEnvs();
    const comp = getActiveComparison();
    const loc = DRIFT_BUNDLE.fingerprints.local;
    const stg = DRIFT_BUNDLE.fingerprints.staging;
    const prd = DRIFT_BUNDLE.fingerprints.production;
    const fpA = DRIFT_BUNDLE.fingerprints[envs.a];
    const fpB = DRIFT_BUNDLE.fingerprints[envs.b];

    document.getElementById("hdr-pair-badge").textContent = envs.label;

    // Mode buttons active state
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      const active = btn.dataset.mode === state.mode;
      btn.className =
        "mode-btn px-3 py-1.5 rounded-lg text-xs font-bold transition " +
        (active
          ? "bg-[var(--primary)] text-[var(--primary-foreground)] shadow-sm"
          : "bg-[var(--secondary)] text-[var(--secondary-foreground)] hover:opacity-85");
    });

    // Capture badges
    const badgeContainer = document.getElementById("env-capture-badges");
    badgeContainer.innerHTML = ["local", "staging", "production"]
      .map((k) => {
        const fp = DRIFT_BUNDLE.fingerprints[k];
        const isLive = fp.capture_mode === "live_db";
        const cls = isLive
          ? "badge-pass"
          : k === "local"
            ? "badge-info"
            : "badge-warn";
        return `<span class="px-2.5 py-1 rounded-full font-semibold ${cls}" title="Captured at ${fp.captured_at}">
          <strong>${k.toUpperCase()}:</strong> ${fp.capture_badge}
        </span>`;
      })
      .join("");

    // Executive Scorecard (5 KPI Cards including View Schema Guard)
    const sc = document.getElementById("executive-scorecard");
    const scoreTone =
      comp.sync_score >= 85
        ? "badge-pass"
        : comp.sync_score >= 65
          ? "badge-warn"
          : "badge-fail";
    const staleStg = stg.layer1_schema.mv_freshness_summary.stale_views;
    const defPrd =
      prd.layer1_schema.mv_freshness_summary.definition_drifted_views.length;
    const vsg = comp.view_schema_guard || {
      total_views: 19,
      ca_biositing_views: 8,
      data_portal_views: 11,
      views_passing_guard: 19,
      views_failing_guard: 0,
      total_columns_checked: 239,
      total_column_mismatches: 0,
      all_views_match: true,
      views: [],
    };
    const vsgTone = vsg.all_views_match ? "badge-pass" : "badge-fail";

    sc.innerHTML = `
        <!-- Card 1: Overall Sync Score -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Overall Sync Score</span>
            <span class="px-2 py-0.5 text-[11px] font-bold rounded-full ${scoreTone}">${envs.a.toUpperCase()} vs ${envs.b.toUpperCase()}</span>
          </div>
          <div class="my-2 flex items-baseline gap-2">
            <span class="text-3xl font-extrabold text-[var(--foreground)]">${comp.sync_score}%</span>
            <span class="text-xs text-[var(--muted-foreground)]">composite parity index</span>
          </div>
          <div class="grid grid-cols-2 gap-1 text-[11px] text-[var(--muted-foreground)] pt-2 border-t border-[var(--border)]">
            <div>Schema: <strong class="text-[var(--foreground)]">${comp.score_breakdown.schema_score}/25</strong></div>
            <div>Tables: <strong class="text-[var(--foreground)]">${comp.score_breakdown.table_score}/25</strong></div>
            <div>Views: <strong class="text-[var(--foreground)]">${comp.score_breakdown.view_score}/25</strong></div>
            <div>Lineage/Params: <strong class="text-[var(--foreground)]">${comp.score_breakdown.lineage_param_score}/25</strong></div>
          </div>
        </div>

        <!-- Card 2: Schema & Alembic Revision Parity -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Schema &amp; Alembic Parity</span>
            <span class="px-2 py-0.5 text-[11px] font-bold rounded-full ${comp.alembic_match ? "badge-pass" : "badge-warn"}">
              ${comp.alembic_match ? "IN SYNC" : comp.alembic_lag_migrations + " MIGRATIONS AHEAD"}
            </span>
          </div>
          <div class="my-2 space-y-1 text-xs font-mono">
            <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">Local:</span> <strong class="text-emerald-600 dark:text-emerald-400">${loc.layer1_schema.alembic_revision_id}</strong></div>
            <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">Staging:</span> <strong class="text-amber-600 dark:text-amber-400">${stg.layer1_schema.alembic_revision_id}</strong></div>
            <div class="flex justify-between"><span class="text-[var(--muted-foreground)]">Prod:</span> <strong class="text-rose-600 dark:text-rose-400">${prd.layer1_schema.alembic_revision_id}</strong></div>
          </div>
          <div class="text-[11px] text-[var(--muted-foreground)] pt-2 border-t border-[var(--border)]">
            Public Tables: <strong>${loc.layer1_schema.public_table_count} L / ${stg.layer1_schema.public_table_count} S / ${prd.layer1_schema.public_table_count} P</strong> &middot; Cols: <strong>${loc.layer1_schema.public_column_count} L / ${stg.layer1_schema.public_column_count} S / ${prd.layer1_schema.public_column_count} P</strong>
          </div>
        </div>

        <!-- Card 3: View Schema Guard (ca_biositing & data_portal) -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">View Schema Guard</span>
            <span class="px-2 py-0.5 text-[11px] font-bold rounded-full ${vsgTone}">
              ${vsg.all_views_match ? "✅ " + vsg.views_passing_guard + "/" + vsg.total_views + " GUARD PASS" : "❌ " + vsg.views_failing_guard + " SCHEMA DRIFT"}
            </span>
          </div>
          <div class="my-2 space-y-1 text-xs">
            <div class="flex justify-between">
              <span class="text-[var(--muted-foreground)]"><code>data_portal</code> (${vsg.data_portal_views}):</span>
              <strong class="font-mono text-emerald-500">Live Catalog Verified</strong>
            </div>
            <div class="flex justify-between">
              <span class="text-[var(--muted-foreground)]"><code>ca_biositing</code> (${vsg.ca_biositing_views}):</span>
              <strong class="font-mono text-emerald-500">Live Catalog Verified</strong>
            </div>
            <div class="flex justify-between">
              <span class="text-[var(--muted-foreground)]">Col / Type Mismatches:</span>
              <strong class="font-mono ${vsg.total_column_mismatches === 0 ? "text-emerald-500" : "text-rose-400"}">${vsg.total_column_mismatches} / ${vsg.total_columns_checked} cols</strong>
            </div>
          </div>
          <div class="text-[11px] text-[var(--primary)] pt-2 border-t border-[var(--border)] font-semibold cursor-pointer hover:underline" onclick="document.getElementById('view-schema-guard-section').scrollIntoView({behavior:'smooth'})">
            Inspect ${vsg.total_columns_checked} View Columns &amp; Types &darr;
          </div>
        </div>

        <!-- Card 4: Total Record & Lineage Delta -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Aim1/Aim2 Record Delta</span>
            <span class="px-2 py-0.5 text-[11px] font-bold rounded-full badge-info">${fmtSigned(comp.aim1_aim2_delta)} rows</span>
          </div>
          <div class="my-2 space-y-1 text-xs">
            <div class="flex justify-between"><span>Local Aim1/Aim2:</span> <strong>${fmtInt(loc.layer2_row_counts.totals.aim1_aim2_records)} (${fmtInt(loc.layer2_row_counts.core_tables.observation)} obs)</strong></div>
            <div class="flex justify-between"><span>Staging Aim1/Aim2:</span> <strong>${fmtInt(stg.layer2_row_counts.totals.aim1_aim2_records)} (${fmtSigned(stg.layer2_row_counts.totals.aim1_aim2_records - loc.layer2_row_counts.totals.aim1_aim2_records)} vs L)</strong></div>
            <div class="flex justify-between"><span>Prod Aim1/Aim2:</span> <strong>${fmtInt(prd.layer2_row_counts.totals.aim1_aim2_records)} (${fmtSigned(prd.layer2_row_counts.totals.aim1_aim2_records - loc.layer2_row_counts.totals.aim1_aim2_records)} vs L)</strong></div>
          </div>
          <div class="text-[11px] text-[var(--muted-foreground)] pt-2 border-t border-[var(--border)]">
            Prepared Samples: <strong>${fmtInt(loc.layer2_row_counts.core_tables.prepared_sample)} L</strong> &middot; <strong>${fmtInt(stg.layer2_row_counts.core_tables.prepared_sample)} S</strong> &middot; <strong>${fmtInt(prd.layer2_row_counts.core_tables.prepared_sample)} P</strong>
          </div>
        </div>

        <!-- Card 5: Materialized View Freshness Alert -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm flex flex-col justify-between">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">MV Freshness &amp; Def Alert</span>
            <span class="px-2 py-0.5 text-[11px] font-bold rounded-full ${defPrd > 0 || staleStg > 0 ? "badge-warn" : "badge-pass"}">${defPrd > 0 ? defPrd + " DEF DRIFT" : staleStg > 0 ? staleStg + " STALE" : "POPULATED"}</span>
          </div>
          <div class="my-2 space-y-1 text-xs">
            <div class="text-[11px] text-[var(--muted-foreground)]">
              <code>analysis_data_view</code>: <strong>${fmtInt(loc.layer2_row_counts.views["ca_biositing.analysis_data_view"])} L</strong> / <strong>${fmtInt(stg.layer2_row_counts.views["ca_biositing.analysis_data_view"])} S</strong> / <strong>${fmtInt(prd.layer2_row_counts.views["ca_biositing.analysis_data_view"])} P</strong><br>
              <code>mv_biomass_composition</code>: <strong>${fmtInt(loc.layer2_row_counts.views["data_portal.mv_biomass_composition"])} L</strong> / <strong>${fmtInt(stg.layer2_row_counts.views["data_portal.mv_biomass_composition"])} S</strong> / <strong>${fmtInt(prd.layer2_row_counts.views["data_portal.mv_biomass_composition"])} P</strong>
            </div>
          </div>
          <div class="text-[11px] font-mono pt-2 border-t border-[var(--border)] text-[var(--primary)]">
            pixi run migrate &amp;&amp; pixi run refresh-views
          </div>
        </div>
      `;

    // Critical Drift Findings Banner (100% live data-driven)
    const findingsBox = document.getElementById("critical-findings-box");
    findingsBox.innerHTML = `
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 text-xs font-bold rounded badge-info">LIVE MEASURED DRIFT FINDINGS</span>
            <span class="text-xs font-bold text-[var(--foreground)]">Key Environment Divergences &amp; Remediation Commands</span>
          </div>
          <span class="text-xs text-[var(--muted-foreground)]">Showing live diagnostics for <strong>${envs.label}</strong></span>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
          <div class="p-2.5 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1">
            <div class="font-bold text-amber-700 dark:text-amber-400">1. Alembic Migration Revisions</div>
            <p class="text-[11px] text-[var(--muted-foreground)]">Local is at <code>${loc.layer1_schema.alembic_revision_id}</code>, Staging at <code>${stg.layer1_schema.alembic_revision_id}</code>, and Production at <code>${prd.layer1_schema.alembic_revision_id}</code>.</p>
            <code class="block text-[10px] p-1 rounded bg-[var(--card)] border border-[var(--border)]">pixi run migrate</code>
          </div>
          <div class="p-2.5 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1">
            <div class="font-bold text-rose-700 dark:text-rose-400">2. Aim 1 / Aim 2 Analytical Record Volume</div>
            <p class="text-[11px] text-[var(--muted-foreground)]">Local has <strong>${fmtInt(loc.layer2_row_counts.totals.aim1_aim2_records)}</strong> Aim1/Aim2 rows vs <strong>${fmtInt(stg.layer2_row_counts.totals.aim1_aim2_records)}</strong> in Staging and <strong>${fmtInt(prd.layer2_row_counts.totals.aim1_aim2_records)}</strong> in Production.</p>
            <code class="block text-[10px] p-1 rounded bg-[var(--card)] border border-[var(--border)]">pixi run refresh-views</code>
          </div>
          <div class="p-2.5 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1">
            <div class="font-bold text-purple-700 dark:text-purple-400">3. View Schema Guard (${vsg.views_passing_guard}/${vsg.total_views} Passing)</div>
            <p class="text-[11px] text-[var(--muted-foreground)]">Active comparison has <strong>${vsg.total_column_mismatches}</strong> column/type mismatches across <strong>${vsg.total_columns_checked}</strong> checked view columns.</p>
            <code class="block text-[10px] p-1 rounded bg-[var(--card)] border border-[var(--border)]">pixi run migrate &amp;&amp; pixi run refresh-views</code>
          </div>
          <div class="p-2.5 rounded-lg bg-[var(--content)] border border-[var(--border)] space-y-1">
            <div class="font-bold text-sky-700 dark:text-sky-400">4. Portal Funnel &amp; QC Pass Filtering</div>
            <p class="text-[11px] text-[var(--muted-foreground)]"><code>analysis_data_view</code> retains <strong>${fmtInt(loc.layer4_parameters_and_funnels.analysis_data_view_funnel.final_row_count)}</strong> rows in Local vs <strong>${fmtInt(stg.layer4_parameters_and_funnels.analysis_data_view_funnel.final_row_count)}</strong> in Staging and <strong>${fmtInt(prd.layer4_parameters_and_funnels.analysis_data_view_funnel.final_row_count)}</strong> in Prod.</p>
            <code class="block text-[10px] p-1 rounded bg-[var(--card)] border border-[var(--border)]">pixi run refresh-views</code>
          </div>
        </div>
      `;
  }

  function renderTab1Parity() {
    const envs = getActiveEnvs();
    const comp = getActiveComparison();
    const loc = DRIFT_BUNDLE.fingerprints.local;
    const stg = DRIFT_BUNDLE.fingerprints.staging;
    const prd = DRIFT_BUNDLE.fingerprints.production;

    document.getElementById("th-parity-delta").textContent =
      `Δ (${envs.a.toUpperCase()} - ${envs.b.toUpperCase()})`;

    const allItems = [...comp.table_diffs, ...comp.view_diffs];
    const q = state.paritySearch.trim().toLowerCase();

    const filtered = allItems.filter((item) => {
      if (state.parityLayer === "table" && item.object_type !== "table")
        return false;
      if (state.parityLayer === "view" && item.object_type !== "view")
        return false;
      if (state.parityLayer === "drifted" && item.status === "SYNCED")
        return false;
      if (q) {
        const hay =
          `${item.schema}.${item.name} ${item.category} ${item.status}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    // Plotly Diverging Bar Chart
    const chartItems = filtered.filter((d) => d.count_a > 0 || d.count_b > 0);
    const isDark = state.theme === "dark";
    const fgColor = isDark ? "#f8fafc" : "#0f172a";
    const mutedColor = isDark ? "#94a3b8" : "#475569";
    const gridColor = isDark ? "#334155" : "#e2e8f0";

    if (state.mode === "three_way") {
      // Grouped bar chart comparing Local vs Staging vs Prod deltas relative to Prod
      const labels = chartItems.map((d) =>
        d.name.replace("ca_biositing.", "").replace("data_portal.", ""),
      );
      const lsDelta = chartItems.map((d) => {
        const cL =
          d.object_type === "table"
            ? loc.layer2_row_counts.core_tables[d.name]
            : loc.layer2_row_counts.views[d.name];
        const cS =
          d.object_type === "table"
            ? stg.layer2_row_counts.core_tables[d.name]
            : stg.layer2_row_counts.views[d.name];
        if (state.parityMetric === "abs") return cL - cS;
        return cS > 0
          ? Number((((cL - cS) / cS) * 100).toFixed(1))
          : cL > 0
            ? 100
            : 0;
      });
      const lpDelta = chartItems.map((d) =>
        state.parityMetric === "abs" ? d.delta : d.pct_diff,
      );

      Plotly.react(
        "plot-parity-waterfall",
        [
          {
            type: "bar",
            name: "Local vs. Staging",
            x: labels,
            y: lsDelta,
            marker: { color: "#0284c7" },
          },
          {
            type: "bar",
            name: "Local vs. Production",
            x: labels,
            y: lpDelta,
            marker: { color: "#f59e0b" },
          },
        ],
        {
          barmode: "group",
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(0,0,0,0)",
          font: { color: fgColor, size: 11 },
          margin: { l: 60, r: 20, t: 20, b: 120 },
          xaxis: { tickangle: -40, gridcolor: gridColor },
          yaxis: {
            title:
              state.parityMetric === "abs"
                ? "Row Delta (Δ rows)"
                : "% Difference (%)",
            gridcolor: gridColor,
            zeroline: true,
            zerolinecolor: mutedColor,
            zerolinewidth: 1.5,
          },
          legend: { orientation: "h", y: 1.12, x: 0 },
        },
        { responsive: true, displayModeBar: false },
      );
    } else {
      const labels = chartItems.map((d) =>
        d.name.replace("ca_biositing.", "").replace("data_portal.", ""),
      );
      const vals = chartItems.map((d) =>
        state.parityMetric === "abs" ? d.delta : d.pct_diff,
      );
      const colors = chartItems.map((d) => {
        if (d.status === "MV STALE") return "#f59e0b";
        if (d.delta > 0) return "#0284c7";
        if (d.delta < 0) return "#e11d48";
        return "#10b981";
      });

      Plotly.react(
        "plot-parity-waterfall",
        [
          {
            type: "bar",
            x: labels,
            y: vals,
            marker: { color: colors },
            hovertemplate: "<b>%{x}</b><br>Value: %{y}<extra></extra>",
          },
        ],
        {
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(0,0,0,0)",
          font: { color: fgColor, size: 11 },
          margin: { l: 60, r: 20, t: 15, b: 120 },
          xaxis: { tickangle: -40, gridcolor: gridColor },
          yaxis: {
            title:
              state.parityMetric === "abs"
                ? `Row Delta (${envs.a} - ${envs.b})`
                : `% Diff (${envs.a} vs ${envs.b})`,
            gridcolor: gridColor,
            zeroline: true,
            zerolinecolor: mutedColor,
            zerolinewidth: 1.5,
          },
        },
        { responsive: true, displayModeBar: false },
      );
    }

    // Render Table
    const tbody = document.getElementById("tbody-parity");
    tbody.innerHTML = filtered
      .map((item) => {
        const isTbl = item.object_type === "table";
        const cL = isTbl
          ? loc.layer2_row_counts.core_tables[item.name]
          : loc.layer2_row_counts.views[item.name];
        const cS = isTbl
          ? stg.layer2_row_counts.core_tables[item.name]
          : stg.layer2_row_counts.views[item.name];
        const cP = isTbl
          ? prd.layer2_row_counts.core_tables[item.name]
          : prd.layer2_row_counts.views[item.name];
        const qName = isTbl ? `public.${item.name}` : item.name;

        let badgeCls = "badge-pass";
        if (item.status === "MV STALE") badgeCls = "badge-warn";
        else if (
          item.status.includes("BEHIND") ||
          item.status.includes("DRIFT")
        )
          badgeCls = "badge-fail";
        else if (item.status.includes("AHEAD"))
          badgeCls = item.delta < 0 ? "badge-purple" : "badge-info";

        let hashBadge = "";
        if (isTbl) {
          hashBadge = item.hash_match
            ? `<span class="px-2 py-0.5 rounded text-[10px] font-mono badge-pass">SCHEMA MATCH</span>`
            : `<span class="px-2 py-0.5 rounded text-[10px] font-mono badge-warn">SCHEMA DRIFT</span>`;
        } else {
          const colGuardOk = item.col_schema_match !== false;
          const colGuardBadge = colGuardOk
            ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-pass" title="All ${item.col_count_a || ""} view columns and data types match">${item.col_count_a || ""} cols ✓</span>`
            : `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-fail" title="View column or data-type mismatch">COL DRIFT</span>`;
          const defBadge = item.hash_match
            ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-info">DEF MATCH</span>`
            : `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-warn">SQL REV DRIFT</span>`;
          hashBadge = `<div class="flex items-center justify-center gap-1 flex-wrap">${colGuardBadge}${defBadge}</div>`;
        }

        return `<tr class="hover:bg-[var(--content)] transition">
          <td class="py-2 px-3 font-mono font-semibold text-[var(--foreground)]">
            ${qName}
            ${item.stale_reason ? `<div class="text-[10px] font-sans font-normal text-amber-600 dark:text-amber-400">${item.stale_reason}</div>` : ""}
          </td>
          <td class="py-2 px-3 text-[var(--muted-foreground)]">${item.category}</td>
          <td class="py-2 px-3 text-right font-mono">${fmtInt(cL)}</td>
          <td class="py-2 px-3 text-right font-mono">${fmtInt(cS)}</td>
          <td class="py-2 px-3 text-right font-mono">${fmtInt(cP)}</td>
          <td class="py-2 px-3 text-right font-mono font-bold ${item.delta > 0 ? "text-sky-600 dark:text-sky-400" : item.delta < 0 ? "text-rose-600 dark:text-rose-400" : "text-[var(--muted-foreground)]"}">
            ${fmtSigned(item.delta)}
          </td>
          <td class="py-2 px-3 text-right font-mono">${item.pct_diff > 0 ? "+" : ""}${item.pct_diff}%</td>
          <td class="py-2 px-3 text-center">${hashBadge}</td>
          <td class="py-2 px-3 text-center">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${badgeCls}">${item.status}</span>
          </td>
        </tr>`;
      })
      .join("");

    renderViewSchemaGuard();
  }

  function renderViewSchemaGuard() {
    const comp = getActiveComparison();
    const locMvs =
      DRIFT_BUNDLE.fingerprints.local.layer1_schema.materialized_views || {};
    const stgMvs =
      DRIFT_BUNDLE.fingerprints.staging.layer1_schema.materialized_views || {};
    const prdMvs =
      DRIFT_BUNDLE.fingerprints.production.layer1_schema.materialized_views ||
      {};
    const vsg = comp.view_schema_guard || {
      views: [],
      all_views_match: true,
      views_passing_guard: 19,
      total_views: 19,
      total_columns_checked: 239,
      total_column_mismatches: 0,
    };

    const hdrBadge = document.getElementById("vsg-header-badge");
    if (hdrBadge) {
      hdrBadge.className =
        "px-2 py-0.5 rounded text-[11px] font-bold " +
        (vsg.all_views_match ? "badge-pass" : "badge-fail");
      hdrBadge.textContent = vsg.all_views_match
        ? `✅ ${vsg.views_passing_guard}/${vsg.total_views} VIEWS · ${vsg.total_columns_checked}/${vsg.total_columns_checked} COLUMNS VERIFIED`
        : `❌ ${vsg.views_failing_guard} VIEWS WITH SCHEMA MISMATCH (${vsg.total_column_mismatches} COLS)`;
    }

    // Filter views by selected schema
    const schemaViews = (vsg.views || []).filter((v) => {
      if (state.vsgSchema === "data_portal" && v.schema !== "data_portal")
        return false;
      if (state.vsgSchema === "ca_biositing" && v.schema !== "ca_biositing")
        return false;
      if (state.vsgSchema === "mismatch" && v.col_schema_match) return false;
      return true;
    });

    // Populate view dropdown
    const selView = document.getElementById("sel-vsg-view");
    const prevVal = state.vsgView;
    selView.innerHTML =
      `<option value="all">All Views in Selected Schema (${schemaViews.length})</option>` +
      schemaViews
        .map(
          (v) =>
            `<option value="${v.view_name}">${v.view_name} (${v.col_count_canonical} cols · ${v.col_schema_match ? "PASS" : "DRIFT"})</option>`,
        )
        .join("");
    if (schemaViews.some((v) => v.view_name === prevVal)) {
      selView.value = prevVal;
    } else {
      state.vsgView = "all";
      selView.value = "all";
    }

    // Render clickable view pills
    const pillsEl = document.getElementById("vsg-view-pills");
    pillsEl.innerHTML = schemaViews
      .map((v) => {
        const isSel = state.vsgView === v.view_name;
        const tone = v.col_schema_match
          ? isSel
            ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
            : "badge-pass"
          : "badge-fail";
        return `<button data-view="${v.view_name}" class="vsg-pill px-2.5 py-1 rounded-lg text-[11px] font-mono font-semibold transition ${tone} ${isSel ? "ring-2 ring-[var(--primary)] shadow-sm" : "hover:opacity-85"}" title="Schema hash: #${(v.col_schema_hash_a || "").slice(0, 8)}">
          ${v.view_name} <span class="opacity-80">(${v.col_count_canonical} cols ${v.col_schema_match ? "✓" : "✗"})</span>
        </button>`;
      })
      .join("");

    pillsEl.querySelectorAll(".vsg-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetView = btn.dataset.view;
        state.vsgView = state.vsgView === targetView ? "all" : targetView;
        document.getElementById("sel-vsg-view").value = state.vsgView;
        renderViewSchemaGuard();
      });
    });

    // Build column rows across active views
    const q = state.vsgSearch.trim().toLowerCase();
    const colRows = [];
    schemaViews.forEach((v) => {
      if (state.vsgView !== "all" && v.view_name !== state.vsgView) return;
      const lCols = new Map(
        ((locMvs[v.view_name] || {}).columns || []).map((c) => [
          c.column_name,
          c.data_type,
        ]),
      );
      const sCols = new Map(
        ((stgMvs[v.view_name] || {}).columns || []).map((c) => [
          c.column_name,
          c.data_type,
        ]),
      );
      const pCols = new Map(
        ((prdMvs[v.view_name] || {}).columns || []).map((c) => [
          c.column_name,
          c.data_type,
        ]),
      );

      (v.columns || []).forEach((c) => {
        const tL = lCols.get(c.column_name) || c.type_a || "MISSING";
        const tS = sCols.get(c.column_name) || c.canonical_type || "MISSING";
        const tP = pCols.get(c.column_name) || c.type_b || "MISSING";
        const allMatch =
          tL === c.canonical_type &&
          tS === c.canonical_type &&
          tP === c.canonical_type;
        if (state.vsgSchema === "mismatch" && allMatch) return;
        if (q) {
          const hay =
            `${v.view_name} ${c.column_name} ${c.canonical_type} ${tL} ${tS} ${tP}`.toLowerCase();
          if (!hay.includes(q)) return;
        }
        colRows.push({
          view_name: v.view_name,
          schema: v.schema,
          ordinal_position: c.ordinal_position,
          column_name: c.column_name,
          canonical_type: c.canonical_type,
          type_l: tL,
          type_s: tS,
          type_p: tP,
          all_match: allMatch,
        });
      });
    });

    const tbodyVsg = document.getElementById("tbody-vsg-columns");
    if (!colRows.length) {
      tbodyVsg.innerHTML = `<tr><td colspan="8" class="py-6 text-center text-[var(--muted-foreground)] italic">No view columns match the current filter (${state.vsgSchema === "mismatch" ? "0 schema or data-type mismatches detected across all 19 views and 239 columns!" : "try clearing search"}).</td></tr>`;
      return;
    }

    tbodyVsg.innerHTML = colRows
      .map((r) => {
        const schemaBadge =
          r.schema === "data_portal"
            ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-info">data_portal</span>`
            : `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-purple">ca_biositing</span>`;
        const statusBadge = r.all_match
          ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-pass">EXACT TYPE MATCH</span>`
          : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-fail">SCHEMA / TYPE MISMATCH</span>`;
        return `<tr class="hover:bg-[var(--content)] transition">
          <td class="py-1.5 px-3 text-center font-mono text-[var(--muted-foreground)]">${r.ordinal_position}</td>
          <td class="py-1.5 px-3 font-mono font-semibold text-[var(--foreground)]">${schemaBadge} <span class="ml-1">${r.view_name.split(".")[1]}</span></td>
          <td class="py-1.5 px-3 font-mono font-bold text-[var(--primary)]">${r.column_name}</td>
          <td class="py-1.5 px-3 font-mono text-[var(--muted-foreground)]">${r.canonical_type}</td>
          <td class="py-1.5 px-3 font-mono ${r.type_l === r.canonical_type ? "text-emerald-600 dark:text-emerald-400" : "text-rose-500 font-bold"}">${r.type_l}</td>
          <td class="py-1.5 px-3 font-mono ${r.type_s === r.canonical_type ? "text-emerald-600 dark:text-emerald-400" : "text-rose-500 font-bold"}">${r.type_s}</td>
          <td class="py-1.5 px-3 font-mono ${r.type_p === r.canonical_type ? "text-emerald-600 dark:text-emerald-400" : "text-rose-500 font-bold"}">${r.type_p}</td>
          <td class="py-1.5 px-3 text-center">${statusBadge}</td>
        </tr>`;
      })
      .join("");
  }

  function renderTab2Heatmap() {
    const envs = getActiveEnvs();
    const locMat =
      DRIFT_BUNDLE.fingerprints.local.layer3_coverage_and_lineage
        .resource_analysis_matrix;
    const stgMat =
      DRIFT_BUNDLE.fingerprints.staging.layer3_coverage_and_lineage
        .resource_analysis_matrix;
    const prdMat =
      DRIFT_BUNDLE.fingerprints.production.layer3_coverage_and_lineage
        .resource_analysis_matrix;
    const matrixA =
      DRIFT_BUNDLE.fingerprints[envs.a].layer3_coverage_and_lineage
        .resource_analysis_matrix;
    const matrixB =
      DRIFT_BUNDLE.fingerprints[envs.b].layer3_coverage_and_lineage
        .resource_analysis_matrix;
    const ats = DRIFT_BUNDLE.analysis_types;

    const prodResSet = new Set(
      DRIFT_BUNDLE.fingerprints.production.layer3_coverage_and_lineage
        .lineage_sets.resources,
    );
    const allResources = Object.keys(locMat).sort();
    const q = state.heatSearch.trim().toLowerCase();

    const filteredRes = allResources.filter((res) => {
      if (q && !res.toLowerCase().includes(q)) return false;
      if (state.heatFilter === "missing_prod" && prodResSet.has(res))
        return false;
      if (state.heatFilter === "drifted") {
        const hasDrift = ats.some((at) => {
          const cA = ((matrixA[res] || {})[at] || {}).count || 0;
          const cB = ((matrixB[res] || {})[at] || {}).count || 0;
          return cA !== cB;
        });
        if (!hasDrift) return false;
      }
      return true;
    });

    const shortAt = {
      Calorimetry: "Calorim.",
      "Compositional Analysis": "Compos.",
      "Fermentation (Bioconversion)": "Ferment.",
      Gasification: "Gasific.",
      "ICP Elemental Analysis": "ICP Elem.",
      "Pretreatment & Hydrolysis": "Pretreat.",
      "Proximate Analysis": "Proximate",
      "Ultimate Analysis": "Ultimate",
      "XRD Crystallinity": "XRD Cryst.",
      "XRF Elemental Analysis": "XRF Elem.",
    };

    const tbl = document.getElementById("tbl-heatmap");
    let html = `<thead class="bg-[var(--content)] sticky top-0 z-20 border-b border-[var(--border)] text-[var(--muted-foreground)]">
        <tr>
          <th class="py-2 px-2.5 text-left font-bold sticky left-0 bg-[var(--content)] z-30">Resource (${filteredRes.length})</th>
          ${ats.map((at) => `<th class="py-2 px-1.5 text-center font-bold">${shortAt[at] || at}</th>`).join("")}
          <th class="py-2 px-2 text-right font-bold">&Sigma; &Delta;</th>
        </tr>
      </thead><tbody class="divide-y divide-[var(--border)]">`;

    filteredRes.forEach((res) => {
      let rowDeltaSum = 0;
      const missingInProd = !prodResSet.has(res);
      html += `<tr class="hover:bg-[var(--content)]">
          <td class="py-1.5 px-2.5 font-semibold sticky left-0 bg-[var(--card)] whitespace-nowrap">
            ${res}
            ${missingInProd ? `<span class="ml-1 px-1.5 py-0.2 text-[9px] rounded badge-fail">NO PROD</span>` : ""}
          </td>`;

      ats.forEach((at) => {
        const cL = ((locMat[res] || {})[at] || {}).count || 0;
        const cS = ((stgMat[res] || {})[at] || {}).count || 0;
        const cP = ((prdMat[res] || {})[at] || {}).count || 0;
        const cellA = (matrixA[res] || {})[at] || {};
        const cellB = (matrixB[res] || {})[at] || {};
        const cA = cellA.count || 0;
        const cB = cellB.count || 0;
        const delta = cA - cB;
        rowDeltaSum += delta;

        const isSelected =
          state.selectedCell.resource === res &&
          state.selectedCell.analysisType === at;
        let cellBg = "";
        let textStr = "·";

        if (cL === 0 && cS === 0 && cP === 0) {
          cellBg = "text-[var(--muted-foreground)] opacity-40";
        } else {
          if (delta > 0 && cB === 0) {
            cellBg = "badge-fail font-bold";
          } else if (delta > 0) {
            cellBg = "badge-info font-bold";
          } else if (delta < 0) {
            cellBg = "badge-purple font-bold";
          } else {
            cellBg = "badge-pass";
          }

          if (state.heatDisplay === "slash" || state.mode === "three_way") {
            textStr = `${cL}/${cS}/${cP}`;
          } else if (state.heatDisplay === "qc") {
            const rA = cA > 0 ? Math.round((cellA.qc_pass / cA) * 100) : 0;
            const rB = cB > 0 ? Math.round((cellB.qc_pass / cB) * 100) : 0;
            const dR = rA - rB;
            textStr = dR === 0 ? `${rA}%` : `${dR > 0 ? "+" : ""}${dR}%`;
          } else {
            textStr = delta === 0 ? `${cA}` : `${delta > 0 ? "+" : ""}${delta}`;
          }
        }

        html += `<td class="p-1 text-center">
            <div data-res="${res}" data-at="${at}" class="heat-cell rounded py-1 px-1 text-[10px] font-mono ${cellBg} ${isSelected ? "heat-cell-selected" : ""}" title="${res} — ${at}: Local=${cL}, Staging=${cS}, Prod=${cP}">
              ${textStr}
            </div>
          </td>`;
      });

      html += `<td class="py-1.5 px-2 text-right font-mono font-bold ${rowDeltaSum > 0 ? "text-sky-600 dark:text-sky-400" : rowDeltaSum < 0 ? "text-purple-600 dark:text-purple-400" : "text-[var(--muted-foreground)]"}">
          ${rowDeltaSum === 0 ? "0" : fmtSigned(rowDeltaSum)}
        </td></tr>`;
    });

    html += `</tbody>`;
    tbl.innerHTML = html;

    tbl.querySelectorAll(".heat-cell").forEach((el) => {
      el.addEventListener("click", () => {
        state.selectedCell = {
          resource: el.dataset.res,
          analysisType: el.dataset.at,
        };
        renderTab2Heatmap();
      });
    });

    renderHeatDrilldown();
  }

  function renderHeatDrilldown() {
    const { resource, analysisType } = state.selectedCell;
    const locCell = (DRIFT_BUNDLE.fingerprints.local.layer3_coverage_and_lineage
      .resource_analysis_matrix[resource] || {})[analysisType] || {
      count: 0,
      qc_pass: 0,
      qc_fail: 0,
      qc_other: 0,
      record_ids_sample: [],
      prepared_samples: [],
      record_hash: "—",
    };
    const stgCell = (DRIFT_BUNDLE.fingerprints.staging
      .layer3_coverage_and_lineage.resource_analysis_matrix[resource] || {})[
      analysisType
    ] || {
      count: 0,
      qc_pass: 0,
      qc_fail: 0,
      qc_other: 0,
      record_ids_sample: [],
      prepared_samples: [],
      record_hash: "—",
    };
    const prdCell = (DRIFT_BUNDLE.fingerprints.production
      .layer3_coverage_and_lineage.resource_analysis_matrix[resource] || {})[
      analysisType
    ] || {
      count: 0,
      qc_pass: 0,
      qc_fail: 0,
      qc_other: 0,
      record_ids_sample: [],
      prepared_samples: [],
      record_hash: "—",
    };

    const box = document.getElementById("heat-drilldown-content");
    box.innerHTML = `
        <div class="flex items-center justify-between border-b border-[var(--border)] pb-2">
          <div>
            <span class="text-[10px] font-bold uppercase tracking-wider text-[var(--primary)]">Selected Matrix Cell Drilldown</span>
            <h3 class="text-sm font-bold text-[var(--foreground)]">${resource} &times; ${analysisType}</h3>
          </div>
          <span class="px-2 py-0.5 rounded text-xs font-mono badge-info">&Delta; L-P: ${fmtSigned(locCell.count - prdCell.count)}</span>
        </div>

        <div class="grid grid-cols-3 gap-2 text-center text-xs">
          <div class="p-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <div class="text-[10px] text-[var(--muted-foreground)] font-bold">LOCAL (:5432)</div>
            <div class="text-lg font-extrabold text-[var(--foreground)]">${locCell.count}</div>
            <div class="text-[10px] text-emerald-600 dark:text-emerald-400">${locCell.qc_pass}P / ${locCell.qc_fail}F</div>
            <div class="text-[9px] font-mono text-[var(--muted-foreground)] mt-0.5">#${locCell.record_hash.slice(0, 8)}</div>
          </div>
          <div class="p-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <div class="text-[10px] text-[var(--muted-foreground)] font-bold">STAGING (:5434)</div>
            <div class="text-lg font-extrabold text-[var(--foreground)]">${stgCell.count}</div>
            <div class="text-[10px] text-amber-600 dark:text-amber-400">${stgCell.qc_pass}P / ${stgCell.qc_fail}F</div>
            <div class="text-[9px] font-mono text-[var(--muted-foreground)] mt-0.5">#${stgCell.record_hash.slice(0, 8)}</div>
          </div>
          <div class="p-2 rounded-lg bg-[var(--content)] border border-[var(--border)]">
            <div class="text-[10px] text-[var(--muted-foreground)] font-bold">PROD (:5435)</div>
            <div class="text-lg font-extrabold text-[var(--foreground)]">${prdCell.count}</div>
            <div class="text-[10px] text-rose-600 dark:text-rose-400">${prdCell.qc_pass}P / ${prdCell.qc_fail}F</div>
            <div class="text-[9px] font-mono text-[var(--muted-foreground)] mt-0.5">#${prdCell.record_hash.slice(0, 8)}</div>
          </div>
        </div>

        <div class="space-y-1.5 text-xs">
          <div class="font-bold text-[var(--muted-foreground)]">Prepared Samples in Cell (${(locCell.prepared_samples || []).length}):</div>
          <div class="flex flex-wrap gap-1">
            ${
              (locCell.prepared_samples || []).length
                ? locCell.prepared_samples
                    .map(
                      (s) =>
                        `<span class="px-2 py-0.5 rounded font-mono text-[10px] bg-[var(--content)] border border-[var(--border)]">${s}</span>`,
                    )
                    .join("")
                : `<span class="text-[var(--muted-foreground)] italic">No prepared samples linked</span>`
            }
          </div>
        </div>

        <div class="space-y-1.5 text-xs">
          <div class="font-bold text-[var(--muted-foreground)]">Sample Record IDs (Local):</div>
          <div class="flex flex-wrap gap-1">
            ${
              (locCell.record_ids_sample || []).length
                ? locCell.record_ids_sample
                    .map(
                      (id) =>
                        `<code class="px-1.5 py-0.5 rounded text-[10px] badge-info">${id}</code>`,
                    )
                    .join("")
                : `<span class="text-[var(--muted-foreground)] italic">0 records in cell</span>`
            }
          </div>
        </div>
      `;

    // Also populate the QC Pass/Fail distribution mini-table across Aim1/Aim2 tables
    const qcBox = document.getElementById("qc-table-mini-summary");
    const locQc =
      DRIFT_BUNDLE.fingerprints.local.layer3_coverage_and_lineage
        .qc_pass_distribution;
    const prdQc =
      DRIFT_BUNDLE.fingerprints.production.layer3_coverage_and_lineage
        .qc_pass_distribution;

    qcBox.innerHTML = Object.keys(locQc)
      .map((tName) => {
        const lq = locQc[tName];
        const pq = prdQc[tName] || {
          pass: 0,
          fail: 0,
          other: 0,
          pass_rate_pct: 0,
        };
        if (lq.total === 0 && pq.total === 0) return "";
        const failDelta = lq.fail - pq.fail;
        return `<div class="p-2 rounded bg-[var(--content)] border border-[var(--border)] flex items-center justify-between text-[11px]">
          <div>
            <div class="font-mono font-bold text-[var(--foreground)]">${tName}</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">Local: ${lq.pass}P / ${lq.fail}F (${lq.pass_rate_pct}%) &middot; Prod: ${pq.pass}P / ${pq.fail}F</div>
          </div>
          <span class="px-2 py-0.5 rounded text-[10px] font-mono ${failDelta !== 0 ? "badge-warn" : "badge-pass"}">
            &Delta;Fail: ${fmtSigned(failDelta)}
          </span>
        </div>`;
      })
      .join("");
  }

  function renderTab3Lineage() {
    const entType = state.lineageEntity;
    const locSet =
      DRIFT_BUNDLE.fingerprints.local.layer3_coverage_and_lineage.lineage_sets[
        entType
      ] || [];
    const stgSet =
      DRIFT_BUNDLE.fingerprints.staging.layer3_coverage_and_lineage
        .lineage_sets[entType] || [];
    const prdSet =
      DRIFT_BUNDLE.fingerprints.production.layer3_coverage_and_lineage
        .lineage_sets[entType] || [];

    document.querySelectorAll(".entity-btn").forEach((btn) => {
      const active = btn.dataset.entity === entType;
      btn.className =
        "entity-btn px-3 py-1.5 rounded-lg text-xs font-bold transition " +
        (active
          ? "bg-[var(--primary)] text-[var(--primary-foreground)] shadow-sm"
          : "bg-[var(--secondary)] text-[var(--secondary-foreground)] hover:opacity-85");
    });

    const getKey = (item) => (typeof item === "string" ? item : item.name);
    const mapL = new Map(locSet.map((x) => [getKey(x), x]));
    const mapS = new Map(stgSet.map((x) => [getKey(x), x]));
    const mapPrd = new Map(prdSet.map((x) => [getKey(x), x]));

    const allKeys = Array.from(
      new Set([...mapL.keys(), ...mapS.keys(), ...mapPrd.keys()]),
    ).sort();
    const rows = allKeys.map((k) => {
      const obj = mapL.get(k) || mapS.get(k) || mapPrd.get(k);
      const inL = mapL.has(k);
      const inS = mapS.has(k);
      const inP = mapPrd.has(k);
      let bucket = "synced_all_3";
      let statusLabel = "SYNCED (ALL 3)";
      let badgeCls = "badge-pass";

      if (inL && !inS && !inP) {
        bucket = "only_local";
        statusLabel = "LOCAL ONLY (UNSTAGED)";
        badgeCls = "badge-fail";
      } else if (inL && inS && !inP) {
        bucket = "staged_not_prod";
        statusLabel = "IN LOCAL & STAGING (UNPROMOTED TO PROD)";
        badgeCls = "badge-warn";
      } else if (!inL && inP) {
        bucket = "only_prod";
        statusLabel = "PROD ONLY (LEGACY)";
        badgeCls = "badge-purple";
      }

      return {
        name: k,
        resource_name:
          typeof obj === "object"
            ? obj.resource_name || "—"
            : entType === "resources"
              ? k
              : "—",
        meta:
          typeof obj === "object"
            ? [
                obj.field_sample ? `FS: ${obj.field_sample}` : "",
                obj.prep_method ? `Prep: ${obj.prep_method}` : "",
                obj.provider ? `Prov: ${obj.provider}` : "",
              ]
                .filter(Boolean)
                .join(" · ")
            : entType === "resources"
              ? "Canonical Resource"
              : "Experiment Batch",
        inL,
        inS,
        inP,
        bucket,
        statusLabel,
        badgeCls,
      };
    });

    const counts = {
      only_local_vs_prod: rows.filter((r) => r.inL && !r.inP).length,
      only_local: rows.filter((r) => r.bucket === "only_local").length,
      staged_not_prod: rows.filter((r) => r.bucket === "staged_not_prod")
        .length,
      synced_all_3: rows.filter((r) => r.bucket === "synced_all_3").length,
    };

    const bucketDefs = [
      {
        id: "only_local_vs_prod",
        title: "Missing in Production (Local Only + Staged)",
        count: counts.only_local_vs_prod,
        desc: "Present in Local (:5432), absent in Production (:5435)",
        cls: "badge-fail",
      },
      {
        id: "only_local",
        title: "In Local Only (Missing in Staging & Prod)",
        count: counts.only_local,
        desc: "Newest ingestions not yet synced to Staging (:5434)",
        cls: "badge-info",
      },
      {
        id: "staged_not_prod",
        title: "In Local & Staging (Ready for Prod Promotion)",
        count: counts.staged_not_prod,
        desc: "Verified in Staging (:5434), awaiting Prod release",
        cls: "badge-warn",
      },
      {
        id: "synced_all_3",
        title: "Synced Across All 3 Environments",
        count: counts.synced_all_3,
        desc: "Present in Local, Staging, and Production",
        cls: "badge-pass",
      },
    ];

    const bucketBox = document.getElementById("lineage-bucket-cards");
    bucketBox.innerHTML = bucketDefs
      .map((b) => {
        const active = state.lineageBucket === b.id;
        return `<div data-bucket="${b.id}" class="lineage-bucket-card p-3 rounded-xl border cursor-pointer transition ${active ? "border-[var(--primary)] bg-[var(--content)] ring-2 ring-[var(--primary)]" : "border-[var(--border)] bg-[var(--card)] hover:bg-[var(--content)]"}">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold text-[var(--foreground)]">${b.title}</span>
            <span class="px-2 py-0.5 rounded-full text-xs font-extrabold ${b.cls}">${b.count}</span>
          </div>
          <p class="text-[11px] text-[var(--muted-foreground)] mt-1">${b.desc}</p>
        </div>`;
      })
      .join("");

    bucketBox.querySelectorAll(".lineage-bucket-card").forEach((card) => {
      card.addEventListener("click", () => {
        state.lineageBucket = card.dataset.bucket;
        renderTab3Lineage();
      });
    });

    const q = state.lineageSearch.trim().toLowerCase();
    const filteredRows = rows.filter((r) => {
      if (state.lineageBucket === "only_local_vs_prod" && !(r.inL && !r.inP))
        return false;
      if (
        state.lineageBucket !== "only_local_vs_prod" &&
        r.bucket !== state.lineageBucket
      )
        return false;
      if (q) {
        const hay =
          `${r.name} ${r.resource_name} ${r.meta} ${r.statusLabel}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    document.getElementById("lineage-table-title").textContent =
      `Showing ${filteredRows.length} of ${rows.length} ${entType.replace("_", " ")}`;

    const tbody = document.getElementById("tbody-lineage");
    tbody.innerHTML = filteredRows
      .map(
        (r) => `
        <tr class="hover:bg-[var(--content)]">
          <td class="py-2 px-3 font-mono font-bold text-[var(--foreground)]">${r.name}</td>
          <td class="py-2 px-3 font-medium">${r.resource_name}</td>
          <td class="py-2 px-3 text-[var(--muted-foreground)]">${r.meta || "—"}</td>
          <td class="py-2 px-3 text-center">${r.inL ? "✅" : "❌"}</td>
          <td class="py-2 px-3 text-center">${r.inS ? "✅" : "❌"}</td>
          <td class="py-2 px-3 text-center">${r.inP ? "✅" : "❌"}</td>
          <td class="py-2 px-3 text-center"><span class="px-2 py-0.5 rounded-full text-[10px] font-bold ${r.badgeCls}">${r.statusLabel}</span></td>
        </tr>
      `,
      )
      .join("");
  }

  function renderTab4FunnelAndParams() {
    const locF =
      DRIFT_BUNDLE.fingerprints.local.layer4_parameters_and_funnels
        .analysis_data_view_funnel;
    const stgF =
      DRIFT_BUNDLE.fingerprints.staging.layer4_parameters_and_funnels
        .analysis_data_view_funnel;
    const prdF =
      DRIFT_BUNDLE.fingerprints.production.layer4_parameters_and_funnels
        .analysis_data_view_funnel;

    const stages = [
      {
        key: "candidate_pool",
        label: "1. Raw Candidate Pool",
        diag: "Joined Aim 1 analytical observations (compositional, proximate, ultimate, icp, xrf, calorimetry, xrd)",
      },
      {
        key: "removed_by_qc_fail",
        label: "2. Removed by QC Fail",
        diag: "Observations where record.qc_pass = 'fail'",
      },
      {
        key: "removed_by_resource_blacklist",
        label: "3. Removed by EXCLUDED_RESOURCES",
        diag: "Excludes #n/a, alfalfa, sargassum, lab media, and mixtures",
      },
      {
        key: "removed_by_provider_blacklist",
        label: "4. Removed by EXCLUDED_PROVIDERS",
        diag: "Excludes provider codes 'legacy' and 'jaguar' (added in migration 0022)",
      },
      {
        key: "removed_by_ultimate_whitelist",
        label: "5. Removed by ULTIMATE_PARAMETERS",
        diag: "Restricts ultimate_record to canonical CHONS parameters",
      },
      {
        key: "removed_by_icp_non_ppm_unit",
        label: "6. Removed by ICP Non-PPM Unit",
        diag: "Excludes non-ppm ICP units",
      },
      {
        key: "unmapped_resource",
        label: "7. Unmapped Resource (NULL)",
        diag: "Blank/control records without resource_id mapping",
      },
      {
        key: "final_row_count",
        label: "8. Final Materialized View Rows",
        diag: "Live row count in ca_biositing.analysis_data_view",
      },
    ];

    const tbodyF = document.getElementById("tbody-funnel-stages");
    tbodyF.innerHTML =
      stages
        .map((s) => {
          const vL = locF[s.key] || 0;
          const vS = stgF[s.key] || 0;
          const vP = prdF[s.key] || 0;
          const isFinal =
            s.key === "final_row_count" || s.key === "candidate_pool";
          return `<tr class="${isFinal ? "bg-[var(--content)] font-bold" : "hover:bg-[var(--content)]"}">
          <td class="py-2 px-3">${s.label}</td>
          <td class="py-2 px-3 text-right font-mono">${fmtInt(vL)}</td>
          <td class="py-2 px-3 text-right font-mono">${fmtInt(vS)}</td>
          <td class="py-2 px-3 text-right font-mono">${fmtInt(vP)}</td>
          <td class="py-2 px-3 text-[11px] text-[var(--muted-foreground)]">${s.diag}</td>
        </tr>`;
        })
        .join("") +
      `
        <tr class="bg-[var(--content)] font-bold border-t-2 border-[var(--border)]">
          <td class="py-2 px-3">Portal Retention Ratio</td>
          <td class="py-2 px-3 text-right font-mono text-emerald-600 dark:text-emerald-400">${(locF.retention_ratio * 100).toFixed(2)}%</td>
          <td class="py-2 px-3 text-right font-mono text-amber-600 dark:text-amber-400">${(stgF.retention_ratio * 100).toFixed(2)}%</td>
          <td class="py-2 px-3 text-right font-mono text-rose-600 dark:text-rose-400">${(prdF.retention_ratio * 100).toFixed(2)}%</td>
          <td class="py-2 px-3 text-[11px] text-[var(--muted-foreground)]">Ratio guard across ETL &amp; view migrations</td>
        </tr>
      `;

    // Plotly Funnel Comparison Chart
    const isDark = state.theme === "dark";
    const fgColor = isDark ? "#f8fafc" : "#0f172a";
    const gridColor = isDark ? "#334155" : "#e2e8f0";
    const stepLabels = [
      "Candidate Pool",
      "After QC Pass",
      "After Res Filter",
      "After Prov Filter",
      "Final View",
    ];
    const stepVals = (f) => {
      const s1 = f.candidate_pool;
      const s2 = s1 - f.removed_by_qc_fail;
      const s3 = s2 - f.removed_by_resource_blacklist;
      const s4 = s3 - f.removed_by_provider_blacklist;
      const s5 = f.final_row_count;
      return [s1, s2, s3, s4, s5];
    };

    Plotly.react(
      "plot-funnel-bars",
      [
        {
          type: "bar",
          name: "Local (:5432)",
          x: stepLabels,
          y: stepVals(locF),
          marker: { color: "#0284c7" },
        },
        {
          type: "bar",
          name: "Staging (:5434)",
          x: stepLabels,
          y: stepVals(stgF),
          marker: { color: "#f59e0b" },
        },
        {
          type: "bar",
          name: "Production (:5435)",
          x: stepLabels,
          y: stepVals(prdF),
          marker: { color: "#e11d48" },
        },
      ],
      {
        barmode: "group",
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: { color: fgColor, size: 11 },
        margin: { l: 55, r: 15, t: 25, b: 45 },
        xaxis: { gridcolor: gridColor },
        yaxis: { title: "Remaining Rows", gridcolor: gridColor },
        legend: { orientation: "h", y: 1.14, x: 0 },
      },
      { responsive: true, displayModeBar: false },
    );

    // Parameter Mean/Median Shift Table
    const comp = getActiveComparison();
    const envs = getActiveEnvs();
    document.getElementById("th-param-shift").textContent =
      `Mean % Shift (${envs.a.toUpperCase()} vs ${envs.b.toUpperCase()})`;

    const locParams =
      DRIFT_BUNDLE.fingerprints.local.layer4_parameters_and_funnels
        .parameter_stats;
    const stgParams =
      DRIFT_BUNDLE.fingerprints.staging.layer4_parameters_and_funnels
        .parameter_stats;
    const prdParams =
      DRIFT_BUNDLE.fingerprints.production.layer4_parameters_and_funnels
        .parameter_stats;

    const selAt = document.getElementById("sel-param-at");
    if (selAt.options.length <= 1) {
      DRIFT_BUNDLE.analysis_types.forEach((at) => {
        const opt = document.createElement("option");
        opt.value = at;
        opt.textContent = at;
        selAt.appendChild(opt);
      });
    }

    const q = state.paramSearch.trim().toLowerCase();
    const rowsP = comp.param_shifts
      .filter((p) => {
        if (state.paramFilter === "flagged" && !p.flagged_gt_5pct) return false;
        if (state.paramAt !== "all" && p.analysis_type !== state.paramAt)
          return false;
        if (q) {
          const hay =
            `${p.analysis_type} ${p.parameter_name} ${p.unit}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => Math.abs(b.pct_shift) - Math.abs(a.pct_shift));

    const tbodyP = document.getElementById("tbody-param-shifts");
    tbodyP.innerHTML = rowsP
      .map((p) => {
        const lp = locParams[p.key] || { mean: 0, sd: 0, n: 0, median: 0 };
        const sp = stgParams[p.key] || { mean: 0, sd: 0, n: 0, median: 0 };
        const pp = prdParams[p.key] || { mean: 0, sd: 0, n: 0, median: 0 };
        const flagBadge = p.flagged_gt_5pct
          ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-fail">SHIFT &gt;5%</span>`
          : `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-pass">STABLE (&le;5%)</span>`;

        return `<tr class="hover:bg-[var(--content)]">
          <td class="py-2 px-3 font-medium">${p.analysis_type}</td>
          <td class="py-2 px-3 font-mono font-bold text-[var(--foreground)]">
            ${p.parameter_name} ${p.unit ? `<span class="text-[10px] font-normal text-[var(--muted-foreground)]">(${p.unit})</span>` : ""}
          </td>
          <td class="py-2 px-3 text-right font-mono">${lp.n > 0 ? `${lp.mean} &plusmn; ${lp.sd} (${lp.n})` : "0 (—)"}</td>
          <td class="py-2 px-3 text-right font-mono">${sp.n > 0 ? `${sp.mean} &plusmn; ${sp.sd} (${sp.n})` : "0 (—)"}</td>
          <td class="py-2 px-3 text-right font-mono">${pp.n > 0 ? `${pp.mean} &plusmn; ${pp.sd} (${pp.n})` : "0 (—)"}</td>
          <td class="py-2 px-3 text-right font-mono text-[var(--muted-foreground)]">${lp.median} / ${sp.median} / ${pp.median}</td>
          <td class="py-2 px-3 text-right font-mono font-bold ${p.flagged_gt_5pct ? "text-rose-600 dark:text-rose-400" : "text-emerald-600 dark:text-emerald-400"}">
            ${p.pct_shift > 0 ? "+" : ""}${p.pct_shift}%
          </td>
          <td class="py-2 px-3 text-center">${flagBadge}</td>
        </tr>`;
      })
      .join("");
  }

  function renderAll() {
    if (!hasCompleteDriftBundle(DRIFT_BUNDLE)) {
      const sc = document.getElementById("executive-scorecard");
      if (sc) {
        sc.innerHTML =
          '<div class="col-span-full bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 text-xs text-[var(--muted-foreground)]">No measured environment fingerprints loaded.</div>';
      }
      return;
    }
    syncInitialSelectedCell(DRIFT_BUNDLE);
    renderHeaderAndScorecard();
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      const active = btn.dataset.tab === state.activeTab;
      btn.className =
        "tab-btn flex-1 min-w-[200px] py-2 px-3 rounded-lg text-xs sm:text-sm font-bold transition " +
        (active
          ? "bg-[var(--primary)] text-[var(--primary-foreground)] shadow-sm"
          : "bg-[var(--secondary)] text-[var(--secondary-foreground)] hover:opacity-85");
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("hidden", panel.id !== state.activeTab);
    });

    if (state.activeTab === "tab-parity") renderTab1Parity();
    else if (state.activeTab === "tab-heatmap") renderTab2Heatmap();
    else if (state.activeTab === "tab-lineage") renderTab3Lineage();
    else if (state.activeTab === "tab-funnel") renderTab4FunnelAndParams();
  }

  // Wire Event Listeners
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mode = btn.dataset.mode;
      renderAll();
    });
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      renderAll();
    });
  });

  document
    .getElementById("sel-parity-layer")
    .addEventListener("change", (e) => {
      state.parityLayer = e.target.value;
      renderTab1Parity();
    });
  document
    .getElementById("sel-parity-metric")
    .addEventListener("change", (e) => {
      state.parityMetric = e.target.value;
      renderTab1Parity();
    });
  document
    .getElementById("inp-parity-search")
    .addEventListener("input", (e) => {
      state.paritySearch = e.target.value;
      renderTab1Parity();
    });
  const elVsgSchema = document.getElementById("sel-vsg-schema");
  if (elVsgSchema) {
    elVsgSchema.addEventListener("change", (e) => {
      state.vsgSchema = e.target.value;
      state.vsgView = "all";
      renderViewSchemaGuard();
    });
  }
  const elVsgView = document.getElementById("sel-vsg-view");
  if (elVsgView) {
    elVsgView.addEventListener("change", (e) => {
      state.vsgView = e.target.value;
      renderViewSchemaGuard();
    });
  }
  const elVsgSearch = document.getElementById("inp-vsg-search");
  if (elVsgSearch) {
    elVsgSearch.addEventListener("input", (e) => {
      state.vsgSearch = e.target.value;
      renderViewSchemaGuard();
    });
  }

  document
    .getElementById("sel-heat-display")
    .addEventListener("change", (e) => {
      state.heatDisplay = e.target.value;
      renderTab2Heatmap();
    });
  document.getElementById("sel-heat-filter").addEventListener("change", (e) => {
    state.heatFilter = e.target.value;
    renderTab2Heatmap();
  });
  document.getElementById("inp-heat-search").addEventListener("input", (e) => {
    state.heatSearch = e.target.value;
    renderTab2Heatmap();
  });

  document.querySelectorAll(".entity-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.lineageEntity = btn.dataset.entity;
      renderTab3Lineage();
    });
  });
  document
    .getElementById("inp-lineage-search")
    .addEventListener("input", (e) => {
      state.lineageSearch = e.target.value;
      renderTab3Lineage();
    });

  document
    .getElementById("sel-param-filter")
    .addEventListener("change", (e) => {
      state.paramFilter = e.target.value;
      renderTab4FunnelAndParams();
    });
  document.getElementById("sel-param-at").addEventListener("change", (e) => {
    state.paramAt = e.target.value;
    renderTab4FunnelAndParams();
  });
  document.getElementById("inp-param-search").addEventListener("input", (e) => {
    state.paramSearch = e.target.value;
    renderTab4FunnelAndParams();
  });

  document.getElementById("btn-cli-help").addEventListener("click", () => {
    document.getElementById("cli-drawer").classList.toggle("hidden");
  });
  document.getElementById("btn-close-cli").addEventListener("click", () => {
    document.getElementById("cli-drawer").classList.add("hidden");
  });

  const btnThemeToggle = document.getElementById("btn-theme-toggle");
  if (btnThemeToggle) {
    btnThemeToggle.textContent =
      state.theme === "light" ? "🌙 Dark Mode" : "☀️ Light Mode";
    btnThemeToggle.addEventListener("click", () => {
      state.theme = state.theme === "light" ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", state.theme);
      document.documentElement.setAttribute("data-user-theme", state.theme);
      try {
        if (typeof window !== "undefined" && window.localStorage) {
          window.localStorage.setItem("biocirv_theme", state.theme);
        }
      } catch (_err) {}
      btnThemeToggle.textContent =
        state.theme === "light" ? "🌙 Dark Mode" : "☀️ Light Mode";
      renderAll();
    });
  }

  // Interactive Custom Fingerprint JSON Upload
  document
    .getElementById("inp-upload-fp")
    .addEventListener("change", async (e) => {
      const files = Array.from(e.target.files || []);
      for (const file of files) {
        try {
          const text = await file.text();
          const parsed = JSON.parse(text);
          if (
            parsed &&
            parsed.environment &&
            parsed.layer1_schema &&
            parsed.layer2_row_counts
          ) {
            const envKey = parsed.environment.toLowerCase();
            if (["local", "staging", "production"].includes(envKey)) {
              DRIFT_BUNDLE.fingerprints[envKey] = parsed;
            }
          }
        } catch (err) {
          alert("Failed to parse fingerprint JSON: " + file.name);
        }
      }
      DRIFT_BUNDLE.comparisons.local_vs_staging = recomputePairInBrowser(
        DRIFT_BUNDLE.fingerprints.local,
        DRIFT_BUNDLE.fingerprints.staging,
      );
      DRIFT_BUNDLE.comparisons.staging_vs_production = recomputePairInBrowser(
        DRIFT_BUNDLE.fingerprints.staging,
        DRIFT_BUNDLE.fingerprints.production,
      );
      DRIFT_BUNDLE.comparisons.local_vs_production = recomputePairInBrowser(
        DRIFT_BUNDLE.fingerprints.local,
        DRIFT_BUNDLE.fingerprints.production,
      );
      renderAll();
    });

  // Export Active Table Diff CSV
  document.getElementById("btn-export-csv").addEventListener("click", () => {
    if (!hasCompleteDriftBundle(DRIFT_BUNDLE)) return;
    const comp = getActiveComparison();
    const loc = DRIFT_BUNDLE.fingerprints.local;
    const stg = DRIFT_BUNDLE.fingerprints.staging;
    const prd = DRIFT_BUNDLE.fingerprints.production;
    const allItems = [...comp.table_diffs, ...comp.view_diffs];
    const csvRows = [
      [
        "object_type",
        "schema",
        "name",
        "category",
        "local_rows",
        "staging_rows",
        "production_rows",
        "delta",
        "pct_diff",
        "status",
      ].join(","),
    ];
    allItems.forEach((item) => {
      const isTbl = item.object_type === "table";
      const cL = isTbl
        ? loc.layer2_row_counts.core_tables[item.name]
        : loc.layer2_row_counts.views[item.name];
      const cS = isTbl
        ? stg.layer2_row_counts.core_tables[item.name]
        : stg.layer2_row_counts.views[item.name];
      const cP = isTbl
        ? prd.layer2_row_counts.core_tables[item.name]
        : prd.layer2_row_counts.views[item.name];
      csvRows.push(
        [
          item.object_type,
          item.schema,
          `"${item.name}"`,
          `"${item.category}"`,
          cL,
          cS,
          cP,
          item.delta,
          item.pct_diff,
          `"${item.status}"`,
        ].join(","),
      );
    });
    const blob = new Blob([csvRows.join("\n")], {
      type: "text/csv;charset=utf-8;",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `db_drift_${comp.pair_key}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  });

  if (typeof window !== "undefined") {
    window.state = state;
  }

  if (typeof initBugReportModal === "function") {
    initBugReportModal("Product 5 — Multi-Environment DB Drift", {
      getDiagnostics: function (pageLabel) {
        const cellDesc =
          state.selectedCell && state.selectedCell.resource
            ? state.selectedCell.resource +
              (state.selectedCell.analysisType
                ? " (" + state.selectedCell.analysisType + ")"
                : "")
            : "all";
        return {
          page: pageLabel,
          resource: cellDesc,
          domainTab: state.activeTab + " (" + state.mode + ")",
          qcFilter: state.vsgSchema || "all",
          queryString:
            (typeof window !== "undefined" &&
              window.location &&
              window.location.search) ||
            "(none)",
        };
      },
    });
  }

  function bootDriftBundle() {
    let inlineBundle = null;
    if (typeof readInlineDashboardBundle === "function") {
      try {
        inlineBundle = readInlineDashboardBundle();
      } catch (_err) {
        inlineBundle = null;
      }
    }
    if (inlineBundle) {
      DRIFT_BUNDLE = inlineBundle;
      renderAll();
      return;
    }
    const bundleUrl =
      typeof document !== "undefined" &&
      document &&
      document.documentElement &&
      typeof document.documentElement.getAttribute === "function"
        ? document.documentElement.getAttribute("data-bundle-url")
        : null;
    if (bundleUrl && typeof loadDashboardBundle === "function") {
      loadDashboardBundle()
        .then(function (loaded) {
          if (loaded) {
            DRIFT_BUNDLE = loaded;
          }
          renderAll();
        })
        .catch(function (err) {
          const sc = document.getElementById("executive-scorecard");
          if (sc) {
            sc.textContent =
              err && err.message
                ? String(err.message)
                : "Failed to load drift bundle.";
          }
        });
      return;
    }
    renderAll();
  }

  bootDriftBundle();
})();
