/* BioCirV Component: Contextual Flag "Show me" Mini-Plot Popover & Shared Slice Stat Screening (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.showMePopover = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    if (k === "computeSliceStatScreening" && typeof root[k] === "function") {
      root.BioCirv[k] = root[k];
      continue;
    }
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.showMePopover = api;
    for (var j = 0; j < keys.length; j++) {
      var gk = keys[j];
      if (
        gk === "computeSliceStatScreening" &&
        typeof globalThis[gk] === "function"
      ) {
        globalThis.BioCirv[gk] = globalThis[gk];
        continue;
      }
      globalThis.BioCirv[gk] = api[gk];
      globalThis[gk] = api[gk];
    }
  }
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
})(
  typeof window !== "undefined"
    ? window
    : typeof globalThis !== "undefined"
      ? globalThis
      : typeof self !== "undefined"
        ? self
        : this,
  function (root, window) {
    "use strict";

    var domainDefsMod =
      root && root.canonicalDomainSlug
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/domain_defs.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var repKeysMod =
      root && root.normalizeReplicateGroupKey
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/replicate_keys.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var canonicalDomainSlug =
      domainDefsMod.canonicalDomainSlug ||
      function (s) {
        return (
          String(s || "")
            .trim()
            .toLowerCase() || "unknown"
        );
      };
    var groupContextLabel =
      repKeysMod.groupContextLabel ||
      function () {
        return "unassigned";
      };
    var normalizeReplicateGroupKey =
      repKeysMod.normalizeReplicateGroupKey ||
      function () {
        return "";
      };
    var matchesReplicateGroupKey =
      repKeysMod.matchesReplicateGroupKey ||
      function (a, b) {
        return Boolean(a && b && a === b);
      };
    var computeMedianNumeric =
      repKeysMod.computeMedianNumeric ||
      function (vals) {
        const clean = (vals || [])
          .filter((v) => typeof v === "number" && Number.isFinite(v))
          .slice()
          .sort((a, b) => a - b);
        if (!clean.length) return null;
        const mid = Math.floor(clean.length / 2);
        return clean.length % 2 === 1
          ? clean[mid]
          : (clean[mid - 1] + clean[mid]) / 2.0;
      };

    function resolveDoc() {
      if (typeof document !== "undefined" && document) return document;
      if (root && root.document) return root.document;
      return null;
    }

    function closeFlagShowMePopover() {
      const doc = resolveDoc();
      const pop = doc ? doc.getElementById("audit-flag-show-me-popover") : null;
      if (pop) {
        if (pop.classList) pop.classList.add("hidden");
        if (pop.style) pop.style.display = "none";
      }
    }
    window.closeFlagShowMePopover = closeFlagShowMePopover;

    const DIXON_Q_CRIT_95_SHARED = {
      3: 0.941,
      4: 0.765,
      5: 0.642,
      6: 0.56,
      7: 0.507,
      8: 0.468,
      9: 0.437,
      10: 0.412,
      11: 0.392,
      12: 0.376,
      13: 0.361,
      14: 0.349,
      15: 0.338,
      16: 0.329,
      17: 0.32,
      18: 0.313,
      19: 0.306,
      20: 0.3,
      21: 0.295,
      22: 0.29,
      23: 0.285,
      24: 0.281,
      25: 0.277,
      26: 0.273,
      27: 0.269,
      28: 0.266,
      29: 0.263,
      30: 0.26,
    };

    function computeSharedSliceStatScreening(rowsInput, opts) {
      const options = opts && typeof opts === "object" ? opts : {};
      const includeFailRows =
        options.includeFailed === undefined
          ? false
          : Boolean(options.includeFailed);
      const getFilteredFn =
        typeof getFilteredRecords === "function"
          ? getFilteredRecords
          : root && typeof root.getFilteredRecords === "function"
            ? root.getFilteredRecords
            : null;
      const allRecsPool =
        typeof ALL_RECORDS !== "undefined" && Array.isArray(ALL_RECORDS)
          ? ALL_RECORDS
          : root && Array.isArray(root.ALL_RECORDS)
            ? root.ALL_RECORDS
            : [];
      const rawCandidateRows = Array.isArray(rowsInput)
        ? rowsInput
        : getFilteredFn
          ? getFilteredFn()
          : allRecsPool;
      let excludedFailCount = 0;
      const rows = [];
      for (const r of rawCandidateRows) {
        if (!r || typeof r !== "object") continue;
        const val = Number(r.value !== undefined ? r.value : r.val);
        if (!Number.isFinite(val)) continue;
        const qcVal = String(
          r.qc_pass || r.qc_status || r.qc || "pass",
        ).toLowerCase();
        if (!includeFailRows && qcVal === "fail") {
          excludedFailCount += 1;
          continue;
        }
        rows.push(r);
      }
      const pageState =
        typeof state !== "undefined" && state
          ? state
          : root && root.state
            ? root.state
            : null;
      const groupMap = new Map();
      rows.forEach((r) => {
        const res = String(
          r.resource_name ||
            r.resource ||
            (pageState && pageState.resource) ||
            "unknown",
        ).trim();
        const rk = normalizeReplicateGroupKey(r, res);
        if (!groupMap.has(rk)) {
          groupMap.set(rk, {
            replicate_group_key: rk,
            resource_name: res,
            analysis_type: r.analysis_type || "",
            parameter: r.parameter || r.parameter_name || "",
            prepared_sample:
              r.prepared_sample ||
              r.prepared_sample_name ||
              r.field_sample ||
              "Unassigned",
            prep_method: groupContextLabel(r),
            experiment: r.experiment || r.experiment_name || "Unassigned",
            unit: r.unit || "",
            rows: [],
          });
        }
        groupMap.get(rk).rows.push(r);
      });

      const groups = [];
      const rowFlagsById = {};
      groupMap.forEach((g) => {
        const vals = g.rows
          .map((r) => Number(r.value !== undefined ? r.value : r.val))
          .filter((v) => Number.isFinite(v));
        const n = vals.length;
        const mean = n > 0 ? vals.reduce((s, v) => s + v, 0) / n : 0;
        const variance =
          n > 1
            ? vals.reduce((s, v) => s + Math.pow(v - mean, 2), 0) / (n - 1)
            : 0;
        const sd = Math.sqrt(variance);
        const rsdWithinPct =
          n >= 2 && Math.abs(mean) > 1e-9
            ? (sd / Math.abs(mean)) * 100.0
            : null;
        const hasIdentical = n >= 2 && sd <= 1e-12;
        const rawRsd20 = rsdWithinPct !== null && rsdWithinPct > 20.0;
        const rawRsd10 = rsdWithinPct !== null && rsdWithinPct > 10.0;

        let rawDixon = false;
        let dixonQ = null;
        let dixonCandidateId = null;
        if (n >= 3) {
          const sorted = [...g.rows].sort(
            (a, b) => Number(a.value ?? a.val) - Number(b.value ?? b.val),
          );
          const vMin = Number(sorted[0].value ?? sorted[0].val);
          const vNextMin = Number(sorted[1].value ?? sorted[1].val);
          const vPrevMax = Number(sorted[n - 2].value ?? sorted[n - 2].val);
          const vMax = Number(sorted[n - 1].value ?? sorted[n - 1].val);
          const rng = vMax - vMin;
          if (rng > 1e-12) {
            const qLow = (vNextMin - vMin) / rng;
            const qHigh = (vMax - vPrevMax) / rng;
            const qCrit = DIXON_Q_CRIT_95_SHARED[Math.min(30, n)] || 0.26;
            if (qHigh >= qLow) {
              dixonQ = qHigh;
              if (qHigh > qCrit) {
                rawDixon = true;
                dixonCandidateId = String(
                  sorted[n - 1].record_id || sorted[n - 1].id || "",
                );
              }
            } else {
              dixonQ = qLow;
              if (qLow > qCrit) {
                rawDixon = true;
                dixonCandidateId = String(
                  sorted[0].record_id || sorted[0].id || "",
                );
              }
            }
          }
        }
        const rawFlagged = Boolean(rawDixon || rawRsd20);
        const grpObj = {
          ...g,
          n,
          mean,
          sd,
          within_sd: sd,
          rsd_within_pct: rsdWithinPct,
          raw_dixon: rawDixon,
          dixon_q: dixonQ,
          dixon_candidate_id: dixonCandidateId,
          raw_rsd20: rawRsd20,
          raw_rsd10: rawRsd10,
          raw_sd3x: false,
          sd3x_candidate_ids: [],
          raw_proximate_sum: false,
          proximate_sum_pct: null,
          has_identical_replicates: hasIdentical,
          raw_flagged: rawFlagged,
          active_flagged: rawFlagged,
          replicates: g.rows.map((r, idx) => ({
            id: String(
              r.record_id || r.id || `${g.replicate_group_key}::rep-${idx + 1}`,
            ),
            record_id: String(
              r.record_id || r.id || `${g.replicate_group_key}::rep-${idx + 1}`,
            ),
            val: Number(r.value !== undefined ? r.value : r.val),
            value: Number(r.value !== undefined ? r.value : r.val),
            rep: Number(r.replicate || idx + 1),
            qc: String(
              r.qc_pass || r.qc_status || r.qc || "pass",
            ).toLowerCase(),
            prepared_sample: g.prepared_sample,
          })),
        };
        groups.push(grpObj);
        g.rows.forEach((r) => {
          const rid = String(r.record_id || r.id || "");
          if (rid) {
            rowFlagsById[rid] = {
              group: grpObj,
              isDixonCandidate: Boolean(rawDixon && dixonCandidateId === rid),
              isSd3xCandidate: false,
            };
          }
        });
      });

      const withinRsdMed = computeMedianNumeric(
        groups
          .filter((g) => g.n >= 2 && g.rsd_within_pct !== null)
          .map((g) => g.rsd_within_pct),
      );
      const withinSdMed = computeMedianNumeric(
        groups.filter((g) => g.n >= 2).map((g) => g.sd),
      );
      return {
        groups,
        paramBreakdown: [],
        flaggedGroups: groups.filter((g) => g.raw_flagged),
        activeFlaggedGroups: groups.filter((g) => g.active_flagged),
        dixonGroups: groups.filter((g) => g.raw_dixon),
        rsd20Groups: groups.filter((g) => g.raw_rsd20),
        rsd10Groups: groups.filter((g) => g.raw_rsd10),
        sd3xGroups: [],
        proxSumGroups: [],
        identicalGroups: groups.filter((g) => g.has_identical_replicates),
        withinRsdMedian: withinRsdMed,
        withinSdMedian: withinSdMed,
        betweenRsdMedian: null,
        betweenSdMedian: null,
        medianWithin: withinRsdMed,
        medianBetween: null,
        flaggedCount: groups.filter((g) => g.raw_flagged).length,
        suppressedCount: 0,
        multiRepCount: groups.filter((g) => g.n >= 2).length,
        multiRepGroupsCount: groups.filter((g) => g.n >= 2).length,
        excluded_fail_count: excludedFailCount,
        include_failed: includeFailRows,
        rowFlagsById,
      };
    }
    window.computeSharedSliceStatScreening = computeSharedSliceStatScreening;
    if (window && typeof window.computeSliceStatScreening !== "function") {
      window.computeSliceStatScreening = computeSharedSliceStatScreening;
    }

    function collectAllPageReplicateGroupsForShowMe(preferredResource) {
      const groupsMap = new Map();
      const addNormalizedGroup = (rawGrp, fallbackRes) => {
        if (!rawGrp || typeof rawGrp !== "object") return;
        const res = String(
          rawGrp.resource_name || rawGrp.resource || fallbackRes || "",
        ).trim();
        const at = String(rawGrp.analysis_type || rawGrp.domain || "").trim();
        const param = String(
          rawGrp.parameter || rawGrp.parameter_name || "",
        ).trim();
        const sample = String(
          rawGrp.prepared_sample ||
            rawGrp.prepared_sample_name ||
            rawGrp.field_sample ||
            "",
        ).trim();
        const method = String(
          rawGrp.prep_method ||
            rawGrp.method_label ||
            rawGrp.group_context_label ||
            "",
        ).trim();
        const exp = String(
          rawGrp.experiment || rawGrp.experiment_name || "",
        ).trim();
        const unit = String(rawGrp.unit || "").trim();
        const key = String(
          rawGrp.replicate_group_key ||
            rawGrp.group_key ||
            normalizeReplicateGroupKey(
              {
                resource_name: res,
                prepared_sample: sample,
                analysis_type: at,
                parameter: param,
                prep_method: method,
                experiment: exp,
              },
              res,
            ),
        )
          .trim()
          .toLowerCase();
        if (!key) return;

        const rawReps = Array.isArray(rawGrp.replicates)
          ? rawGrp.replicates
          : Array.isArray(rawGrp.rows)
            ? rawGrp.rows
            : [];
        const reps = rawReps
          .map((r, idx) => ({
            record_id: String(r.record_id || r.id || `${key}::rep-${idx + 1}`),
            value: Number(r.value !== undefined ? r.value : r.val),
            replicate: Number(
              r.replicate !== undefined
                ? r.replicate
                : r.replicate_no !== undefined
                  ? r.replicate_no
                  : r.rep !== undefined
                    ? r.rep
                    : idx + 1,
            ),
            qc: String(
              r.qc_pass || r.qc_status || r.qc || "pass",
            ).toLowerCase(),
            prepared_sample: String(
              r.prepared_sample_name || r.prepared_sample || sample || "—",
            ),
            is_iqr_outlier: Boolean(r.is_iqr_outlier),
            is_analyst_flagged: Boolean(r.is_analyst_flagged),
          }))
          .filter((r) => typeof r.value === "number" && !Number.isNaN(r.value));

        if (
          !reps.length &&
          typeof rawGrp.mean === "number" &&
          !Number.isNaN(rawGrp.mean)
        ) {
          reps.push({
            record_id: String(rawGrp.dixon_candidate_id || `${key}::rep-1`),
            value: Number(rawGrp.mean),
            replicate: 1,
            qc: "pass",
            prepared_sample: sample || "—",
            is_iqr_outlier: false,
            is_analyst_flagged: false,
          });
        }
        if (!reps.length) return;

        const vals = reps.map((r) => r.value);
        const meanVal =
          typeof rawGrp.mean === "number" && !Number.isNaN(rawGrp.mean)
            ? rawGrp.mean
            : typeof rawGrp.mean_value === "number" &&
                !Number.isNaN(rawGrp.mean_value)
              ? rawGrp.mean_value
              : vals.reduce((s, v) => s + v, 0) / vals.length;
        const sdVal =
          typeof rawGrp.within_sd === "number" &&
          !Number.isNaN(rawGrp.within_sd)
            ? rawGrp.within_sd
            : typeof rawGrp.sd === "number" && !Number.isNaN(rawGrp.sd)
              ? rawGrp.sd
              : typeof rawGrp.sd_value === "number" &&
                  !Number.isNaN(rawGrp.sd_value)
                ? rawGrp.sd_value
                : vals.length >= 2
                  ? Math.sqrt(
                      vals.reduce((s, v) => s + Math.pow(v - meanVal, 2), 0) /
                        (vals.length - 1),
                    )
                  : 0;
        const rsdVal =
          typeof rawGrp.rsd_within_pct === "number"
            ? rawGrp.rsd_within_pct
            : typeof rawGrp.rsd_pct === "number"
              ? rawGrp.rsd_pct
              : vals.length >= 2 && Math.abs(meanVal) > 1e-9
                ? (sdVal / Math.abs(meanVal)) * 100.0
                : 0;

        const flags = [];
        if (rawGrp.raw_dixon || rawGrp.dixon_pass === false) {
          flags.push("dixon_outlier");
        }
        if (rawGrp.raw_rsd20 || rsdVal > 20.0) flags.push("rsd_gt_20");
        else if (rawGrp.raw_rsd10 || rsdVal > 10.0) flags.push("rsd_gt_10");
        if (
          rawGrp.raw_sd3x ||
          (Array.isArray(rawGrp.sd3x_candidate_ids) &&
            rawGrp.sd3x_candidate_ids.length > 0)
        ) {
          flags.push("sd_gt_3x_pooled");
        }
        if (rawGrp.raw_proximate_sum || rawGrp.active_proximate_sum) {
          flags.push("proximate_sum");
        }
        if (rawGrp.has_identical_replicates || rawGrp.identical_replicates) {
          flags.push("identical_replicates");
        }
        if (rawGrp.qc_mixed) flags.push("qc_mixed");

        const existing = groupsMap.get(key);
        if (!existing || reps.length >= existing.replicates.length) {
          groupsMap.set(key, {
            replicate_group_key: key,
            resource_name: res,
            analysis_type: at,
            domain_slug: canonicalDomainSlug(at),
            parameter: param,
            prepared_sample: sample,
            prep_method: method,
            experiment: exp,
            unit: unit,
            n: reps.length,
            mean: meanVal,
            sd: sdVal,
            rsd_pct: rsdVal,
            dixon_candidate_id: rawGrp.dixon_candidate_id || null,
            sd3x_candidate_ids: Array.isArray(rawGrp.sd3x_candidate_ids)
              ? rawGrp.sd3x_candidate_ids
              : [],
            raw_proximate_sum: Boolean(
              rawGrp.raw_proximate_sum || rawGrp.active_proximate_sum,
            ),
            proximate_sum_pct:
              typeof rawGrp.proximate_sum_pct === "number"
                ? rawGrp.proximate_sum_pct
                : null,
            flags: flags,
            replicates: reps,
          });
        }
      };

      const ingestInsightsObj = (insObj, resKey) => {
        const out = insObj && insObj.outlier_screening;
        if (!out || typeof out !== "object") return;
        if (Array.isArray(out.groups)) {
          out.groups.forEach((g) => addNormalizedGroup(g, resKey));
        }
        if (Array.isArray(out.replicate_groups)) {
          out.replicate_groups.forEach((g) => addNormalizedGroup(g, resKey));
        }
        if (out.by_tab && typeof out.by_tab === "object") {
          Object.values(out.by_tab).forEach((tabObj) => {
            if (!tabObj || typeof tabObj !== "object") return;
            if (Array.isArray(tabObj.replicate_groups)) {
              tabObj.replicate_groups.forEach((g) =>
                addNormalizedGroup(g, resKey),
              );
            }
            if (Array.isArray(tabObj.groups)) {
              tabObj.groups.forEach((g) => addNormalizedGroup(g, resKey));
            }
          });
        }
      };

      const pageState =
        typeof state !== "undefined" && state
          ? state
          : root && root.state
            ? root.state
            : null;
      const defaultRes =
        preferredResource || (pageState && pageState.resource) || "";

      const getResInsightsFn =
        typeof getResourceInsights === "function"
          ? getResourceInsights
          : root && typeof root.getResourceInsights === "function"
            ? root.getResourceInsights
            : null;
      if (getResInsightsFn) {
        try {
          const ins = getResInsightsFn(defaultRes);
          if (ins) ingestInsightsObj(ins, defaultRes);
        } catch (_e) {}
      }

      const insightsDataRef =
        typeof INSIGHTS_DATA !== "undefined" && INSIGHTS_DATA
          ? INSIGHTS_DATA
          : root && root.INSIGHTS_DATA
            ? root.INSIGHTS_DATA
            : null;
      if (insightsDataRef && typeof insightsDataRef === "object") {
        Object.entries(insightsDataRef).forEach(([rKey, insObj]) =>
          ingestInsightsObj(insObj, rKey),
        );
      }

      const bundleRef =
        typeof BUNDLE !== "undefined" && BUNDLE
          ? BUNDLE
          : (root && root.BUNDLE) ||
            (window && window.__BIOCIRV_DATA__) ||
            null;
      if (
        bundleRef &&
        bundleRef.insights &&
        typeof bundleRef.insights === "object"
      ) {
        Object.entries(bundleRef.insights).forEach(([rKey, insObj]) => {
          if (
            rKey === "resources" &&
            insObj &&
            typeof insObj === "object" &&
            !Array.isArray(insObj)
          ) {
            Object.entries(insObj).forEach(([nestedKey, nestedIns]) =>
              ingestInsightsObj(nestedIns, nestedKey),
            );
          } else {
            ingestInsightsObj(insObj, rKey);
          }
        });
      }

      const lastScreenedRef =
        typeof lastScreenedGroups !== "undefined" &&
        Array.isArray(lastScreenedGroups)
          ? lastScreenedGroups
          : root && Array.isArray(root.lastScreenedGroups)
            ? root.lastScreenedGroups
            : null;
      const screeningFn =
        (window && typeof window.computeSliceStatScreening === "function"
          ? window.computeSliceStatScreening
          : null) || computeSharedSliceStatScreening;

      if (lastScreenedRef && lastScreenedRef.length) {
        lastScreenedRef.forEach((g) =>
          addNormalizedGroup(g, g.resource_name || defaultRes),
        );
      } else if (typeof screeningFn === "function") {
        try {
          const screened = screeningFn();
          if (screened && Array.isArray(screened.groups)) {
            screened.groups.forEach((g) =>
              addNormalizedGroup(g, g.resource_name || defaultRes),
            );
          }
        } catch (_e) {}
      }

      const allRowsRef =
        typeof ALL_ROWS !== "undefined" && Array.isArray(ALL_ROWS)
          ? ALL_ROWS
          : root && Array.isArray(root.ALL_ROWS)
            ? root.ALL_ROWS
            : null;
      if (
        allRowsRef &&
        allRowsRef.length &&
        typeof screeningFn === "function"
      ) {
        try {
          const allScreened = screeningFn(allRowsRef);
          if (allScreened && Array.isArray(allScreened.groups)) {
            allScreened.groups.forEach((g) =>
              addNormalizedGroup(g, g.resource_name || defaultRes),
            );
          }
        } catch (_e) {}
      }

      const getResRecsFn =
        typeof getResourceRecords === "function"
          ? getResourceRecords
          : root && typeof root.getResourceRecords === "function"
            ? root.getResourceRecords
            : null;
      if (getResRecsFn) {
        try {
          const rawRecs = getResRecsFn(defaultRes) || [];
          const byKey = new Map();
          rawRecs.forEach((r) => {
            if (!r || typeof r.value !== "number" || Number.isNaN(r.value)) {
              return;
            }
            const k = normalizeReplicateGroupKey(
              r,
              r.resource_name || defaultRes,
            );
            if (!byKey.has(k)) {
              byKey.set(k, {
                replicate_group_key: k,
                resource_name: r.resource_name || defaultRes,
                analysis_type: r.analysis_type || "",
                parameter: r.parameter || "",
                prepared_sample: r.prepared_sample || r.field_sample || "",
                prep_method: groupContextLabel(r),
                experiment: r.experiment || "",
                unit: r.unit || "",
                replicates: [],
              });
            }
            byKey.get(k).replicates.push({
              id: r.record_id,
              val: r.value,
              rep: r.replicate || byKey.get(k).replicates.length + 1,
              qc: r.qc_status || r.qc_pass || "pass",
              prepared_sample: r.prepared_sample || r.field_sample || "",
            });
          });
          byKey.forEach((g) => addNormalizedGroup(g, defaultRes));
        } catch (_e) {}
      }
      return Array.from(groupsMap.values());
    }
    window.collectAllPageReplicateGroupsForShowMe =
      collectAllPageReplicateGroupsForShowMe;

    function openFlagShowMePopover(opts, anchorEl) {
      const doc = resolveDoc();
      if (!doc) return null;
      const pop = doc.getElementById("audit-flag-show-me-popover");
      const svgEl = doc.getElementById("show-me-mini-svg");
      if (!pop || !svgEl) return null;

      const escSvg = (s) =>
        String(s ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;");

      const o =
        typeof opts === "string" ? { replicateGroupKey: opts } : opts || {};
      const pageState =
        typeof state !== "undefined" && state
          ? state
          : root && root.state
            ? root.state
            : null;
      const preferredRes =
        o.resource ||
        o.resource_name ||
        (pageState && pageState.resource) ||
        "";
      const allGroups = collectAllPageReplicateGroupsForShowMe(preferredRes);

      const reqKey = String(o.replicateGroupKey || o.replicate_group_key || "")
        .trim()
        .toLowerCase();
      const rLow = String(o.resource || o.resource_name || "")
        .trim()
        .toLowerCase();
      const hasExplicitSelector = Boolean(
        reqKey || rLow || o.parameter || o.preparedSample || o.prepared_sample,
      );
      let targetGroup = null;
      if (reqKey) {
        targetGroup =
          allGroups.find((g) => g.replicate_group_key === reqKey) ||
          allGroups.find((g) =>
            matchesReplicateGroupKey(g.replicate_group_key, reqKey),
          );
      } else if (rLow || o.parameter || o.preparedSample || o.prepared_sample) {
        const pLow = String(o.parameter || "")
          .trim()
          .toLowerCase();
        const sLow = String(o.preparedSample || o.prepared_sample || "")
          .trim()
          .toLowerCase();
        const atSlug = o.analysisType
          ? canonicalDomainSlug(o.analysisType)
          : "";
        targetGroup =
          allGroups.find(
            (g) =>
              (!rLow ||
                String(g.resource_name || "")
                  .trim()
                  .toLowerCase() === rLow) &&
              (!atSlug || g.domain_slug === atSlug) &&
              (!pLow ||
                String(g.parameter || "")
                  .trim()
                  .toLowerCase() === pLow) &&
              (!sLow ||
                String(g.prepared_sample || "")
                  .trim()
                  .toLowerCase() === sLow) &&
              g.flags &&
              g.flags.length > 0,
          ) ||
          allGroups.find(
            (g) =>
              (!rLow ||
                String(g.resource_name || "")
                  .trim()
                  .toLowerCase() === rLow) &&
              (!atSlug || g.domain_slug === atSlug) &&
              (!pLow ||
                String(g.parameter || "")
                  .trim()
                  .toLowerCase() === pLow) &&
              (!sLow ||
                String(g.prepared_sample || "")
                  .trim()
                  .toLowerCase() === sLow),
          );
      }
      if (!targetGroup && !hasExplicitSelector && allGroups.length > 0) {
        targetGroup =
          allGroups.find((g) => g.flags && g.flags.length > 0) || allGroups[0];
      }

      if (
        !targetGroup ||
        !Array.isArray(targetGroup.replicates) ||
        targetGroup.replicates.length === 0
      ) {
        svgEl.innerHTML = [
          `<rect x="28" y="18" width="368" height="102" rx="8" fill="rgba(15,23,42,0.04)" stroke="rgba(148,163,184,0.22)" stroke-width="1" />`,
          `<text x="210" y="74" text-anchor="middle" font-size="11" font-family="monospace" fill="#94a3b8">No matching database records found in snapshot.</text>`,
        ].join("");
        const subEl = doc.getElementById("show-me-popover-subtitle");
        if (subEl) subEl.textContent = "No matching database records found";
        const pillsEl = doc.getElementById("show-me-flag-pills");
        if (pillsEl) pillsEl.innerHTML = "";
        const statsEl = doc.getElementById("show-me-stats-summary");
        if (statsEl) statsEl.textContent = "No matching database records found";
        const proxBarEl = doc.getElementById("show-me-proximate-bar");
        if (proxBarEl) {
          if (proxBarEl.classList) proxBarEl.classList.add("hidden");
          if (proxBarEl.style) proxBarEl.style.display = "none";
          proxBarEl.innerHTML = "";
        }
        if (pop.classList) pop.classList.remove("hidden");
        if (pop.style) pop.style.display = "block";
        return {
          empty: true,
          replicateGroupKey: reqKey,
          peerCount: 0,
          targetGroupCount: 0,
          outlierCount: 0,
          hasProximateBar: false,
        };
      }

      const resolvedResource =
        o.resource || targetGroup.resource_name || preferredRes || "";
      const resolvedAnalysisType =
        o.analysisType || targetGroup.analysis_type || "";
      const resolvedDomSlug = canonicalDomainSlug(resolvedAnalysisType);
      const resolvedParameter = o.parameter || targetGroup.parameter || "";
      const resolvedMethod = o.method || targetGroup.prep_method || "";
      const resolvedSample =
        o.preparedSample || targetGroup.prepared_sample || "";
      const resolvedUnit = o.unit || targetGroup.unit || "";
      const activeFlags = Array.from(
        new Set(
          [
            ...(Array.isArray(o.flags) ? o.flags : o.flags ? [o.flags] : []),
            ...(Array.isArray(targetGroup.flags) ? targetGroup.flags : []),
          ].filter(Boolean),
        ),
      );

      const normStr = (v) =>
        String(v || "")
          .trim()
          .toLowerCase();
      const targetKey = targetGroup.replicate_group_key;
      let peerGroups = allGroups.filter(
        (g) =>
          g.replicate_group_key !== targetKey &&
          normStr(g.resource_name) === normStr(resolvedResource) &&
          g.domain_slug === resolvedDomSlug &&
          normStr(g.parameter) === normStr(resolvedParameter) &&
          (!resolvedMethod ||
            normStr(g.prep_method) === normStr(resolvedMethod)),
      );
      if (peerGroups.length === 0) {
        peerGroups = allGroups.filter(
          (g) =>
            g.replicate_group_key !== targetKey &&
            normStr(g.resource_name) === normStr(resolvedResource) &&
            normStr(g.parameter) === normStr(resolvedParameter),
        );
      }
      if (peerGroups.length === 0) {
        peerGroups = allGroups.filter(
          (g) =>
            g.replicate_group_key !== targetKey &&
            normStr(g.parameter) === normStr(resolvedParameter),
        );
      }
      if (peerGroups.length === 0) {
        peerGroups = allGroups.filter(
          (g) =>
            g.replicate_group_key !== targetKey &&
            normStr(g.resource_name) === normStr(resolvedResource) &&
            g.domain_slug === resolvedDomSlug,
        );
      }
      if (peerGroups.length === 0) {
        peerGroups = allGroups.filter(
          (g) => g.replicate_group_key !== targetKey,
        );
      }

      const targetReps = targetGroup.replicates.map((r) => ({ ...r }));
      const groupMean =
        targetReps.reduce((s, r) => s + Number(r.value), 0) /
        (targetReps.length || 1);
      const candId = String(
        o.outlierRecordId || targetGroup.dixon_candidate_id || "",
      ).trim();
      const sd3Set = new Set(
        (targetGroup.sd3x_candidate_ids || []).map((x) => String(x)),
      );

      targetReps.forEach((r) => {
        r.isTargetGroup = true;
        r.isOutlier = Boolean(
          (candId && String(r.record_id) === candId) ||
          sd3Set.has(String(r.record_id)) ||
          r.is_iqr_outlier ||
          r.is_analyst_flagged,
        );
      });

      if (targetReps.length >= 2) {
        const outlierCnt = targetReps.filter((r) => r.isOutlier).length;
        if (outlierCnt === 0 || outlierCnt === targetReps.length) {
          let furthestIdx = 0;
          let maxDist = -1;
          targetReps.forEach((r, idx) => {
            const dist =
              Math.abs(Number(r.value) - groupMean) +
              (r.qc === "fail" ? 1e-6 : 0);
            if (dist > maxDist) {
              maxDist = dist;
              furthestIdx = idx;
            }
          });
          targetReps.forEach((r, idx) => {
            r.isOutlier = idx === furthestIdx;
          });
        }
      } else if (targetReps.length === 1) {
        targetReps[0].isOutlier = true;
      }

      const peerPoints = [];
      peerGroups.slice(0, 25).forEach((pg) => {
        (pg.replicates || []).forEach((pr) => {
          if (typeof pr.value === "number" && !Number.isNaN(pr.value)) {
            peerPoints.push({
              record_id: String(pr.record_id || ""),
              value: Number(pr.value),
              replicate: Number(pr.replicate || 1),
              qc: String(pr.qc || "pass"),
              prepared_sample: String(
                pr.prepared_sample || pg.prepared_sample || "Peer Sample",
              ),
              replicate_group_key: pg.replicate_group_key,
              isTargetGroup: false,
              isOutlier: false,
            });
          }
        });
      });

      const allPoints = [...peerPoints, ...targetReps];
      const allVals = allPoints
        .map((p) => Number(p.value))
        .filter((v) => !Number.isNaN(v));
      const sliceMean = allVals.length
        ? allVals.reduce((s, v) => s + v, 0) / allVals.length
        : groupMean;
      const sliceSd =
        allVals.length >= 2
          ? Math.sqrt(
              allVals.reduce((s, v) => s + Math.pow(v - sliceMean, 2), 0) /
                (allVals.length - 1),
            )
          : targetGroup.sd || 0;

      let minVal = allVals.length ? Math.min(...allVals) : 0;
      let maxVal = allVals.length ? Math.max(...allVals) : 10;
      if (Math.abs(maxVal - minVal) < 1e-9) {
        minVal -= 1;
        maxVal += 1;
      } else {
        const pad = (maxVal - minVal) * 0.12;
        minVal -= pad;
        maxVal += pad;
      }

      const svgW = 420;
      const svgH = 150;
      const padL = 28;
      const padR = 24;
      const plotW = svgW - padL - padR;
      const xOf = (val) => {
        const t = (Number(val) - minVal) / (maxVal - minVal || 1);
        return Math.max(padL, Math.min(svgW - padR, padL + t * plotW));
      };

      const bandX1 = xOf(sliceMean - sliceSd);
      const bandX2 = xOf(sliceMean + sliceSd);
      const bandW = Math.max(2, bandX2 - bandX1);
      const targetMeanX = xOf(groupMean);
      const sliceMeanX = xOf(sliceMean);

      const renderQcFailDemarcation = (
        cxNum,
        cyNum,
        rSize,
        recId,
        titleText,
      ) => {
        const d = rSize + 1.5;
        const pts = `${cxNum.toFixed(1)},${(cyNum - d).toFixed(1)} ${(cxNum + d).toFixed(1)},${cyNum.toFixed(1)} ${cxNum.toFixed(1)},${(cyNum + d).toFixed(1)} ${(cxNum - d).toFixed(1)},${cyNum.toFixed(1)}`;
        const xOff = rSize * 0.55;
        return [
          `<polygon class="show-me-qc-fail-diamond show-me-pt-qc-fail" data-qc-status="fail" data-record-id="${escSvg(recId)}" points="${pts}" fill="rgba(239,68,68,0.18)" stroke="#ef4444" stroke-width="1.6" stroke-dasharray="2,1"><title>${titleText}</title></polygon>`,
          `<line class="show-me-qc-fail-cross" data-qc-status="fail" x1="${(cxNum - xOff).toFixed(1)}" y1="${(cyNum - xOff).toFixed(1)}" x2="${(cxNum + xOff).toFixed(1)}" y2="${(cyNum + xOff).toFixed(1)}" stroke="#ef4444" stroke-width="1.5" pointer-events="none" />`,
          `<line class="show-me-qc-fail-cross" data-qc-status="fail" x1="${(cxNum - xOff).toFixed(1)}" y1="${(cyNum + xOff).toFixed(1)}" x2="${(cxNum + xOff).toFixed(1)}" y2="${(cyNum - xOff).toFixed(1)}" stroke="#ef4444" stroke-width="1.5" pointer-events="none" />`,
        ].join("");
      };

      const peerCirclesSvg = peerPoints
        .map((pt, idx) => {
          const cxNum = xOf(pt.value);
          const cyNum = 44 + ((idx * 17) % 28);
          const cx = cxNum.toFixed(1);
          const cy = cyNum.toFixed(1);
          const isFail = String(pt.qc || "").toLowerCase() === "fail";
          const qcTag = isFail ? " [QC_FAIL]" : "";
          const titleText = `${escSvg(pt.record_id)} | ${escSvg(pt.prepared_sample)}${qcTag} | ${Number(pt.value).toFixed(2)} ${escSvg(resolvedUnit)}`;
          return [
            `<circle class="show-me-pt-peer${isFail ? " show-me-pt-qc-fail" : ""}" data-role="peer" data-qc-status="${isFail ? "fail" : "pass"}" data-record-id="${escSvg(pt.record_id)}" cx="${cx}" cy="${cy}" r="4.5" fill="rgba(148,163,184,0.45)" stroke="${isFail ? "#ef4444" : "#64748b"}" stroke-width="1.5"><title>${titleText}</title></circle>`,
            isFail
              ? renderQcFailDemarcation(
                  cxNum,
                  cyNum,
                  4.5,
                  pt.record_id,
                  titleText,
                )
              : "",
          ].join("");
        })
        .join("");

      const targetGroupCirclesSvg = targetReps
        .filter((pt) => !pt.isOutlier)
        .map((pt, idx) => {
          const cxNum = xOf(pt.value);
          const cyNum = 92 + ((idx * 13) % 18);
          const cx = cxNum.toFixed(1);
          const cy = cyNum.toFixed(1);
          const isFail = String(pt.qc || "").toLowerCase() === "fail";
          const qcTag = isFail ? " [QC_FAIL]" : "";
          const titleText = `${escSvg(pt.record_id)} | ${escSvg(pt.prepared_sample)} (Target Replicate Group)${qcTag} | ${Number(pt.value).toFixed(2)} ${escSvg(resolvedUnit)}`;
          return [
            `<circle class="show-me-pt-target-group${isFail ? " show-me-pt-qc-fail" : ""}" data-role="target-group" data-qc-status="${isFail ? "fail" : "pass"}" data-record-id="${escSvg(pt.record_id)}" cx="${cx}" cy="${cy}" r="6" fill="rgba(59,130,246,0.22)" stroke="#2563eb" stroke-width="2.5"><title>${titleText}</title></circle>`,
            isFail
              ? renderQcFailDemarcation(
                  cxNum,
                  cyNum,
                  6,
                  pt.record_id,
                  titleText,
                )
              : "",
          ].join("");
        })
        .join("");

      const outlierCirclesSvg = targetReps
        .filter((pt) => pt.isOutlier)
        .map((pt, idx) => {
          const cxNum = xOf(pt.value);
          const cyNum = 96 + ((idx * 11) % 14);
          const cx = cxNum.toFixed(1);
          const cy = cyNum.toFixed(1);
          const isFail = String(pt.qc || "").toLowerCase() === "fail";
          const qcTag = isFail ? " [QC_FAIL]" : "";
          const titleText = `${escSvg(pt.record_id)} | ${escSvg(pt.prepared_sample)} (Flagged Outlier)${qcTag} | ${Number(pt.value).toFixed(2)} ${escSvg(resolvedUnit)}`;
          return [
            `<circle class="show-me-outlier-pulse-ring" data-role="outlier-ring" data-record-id="${escSvg(pt.record_id)}" cx="${cx}" cy="${cy}" r="10.5" fill="none" stroke="#dc2626" stroke-width="1.5" stroke-dasharray="3,2" opacity="0.85" />`,
            `<circle class="show-me-pt-outlier${isFail ? " show-me-pt-qc-fail" : ""}" data-role="outlier" data-qc-status="${isFail ? "fail" : "pass"}" data-record-id="${escSvg(pt.record_id)}" cx="${cx}" cy="${cy}" r="7.5" fill="rgba(239,68,68,0.28)" stroke="#dc2626" stroke-width="3"><title>${titleText}</title></circle>`,
            isFail
              ? renderQcFailDemarcation(
                  cxNum,
                  cyNum,
                  7.5,
                  pt.record_id,
                  titleText,
                )
              : "",
          ].join("");
        })
        .join("");

      void svgH;
      svgEl.innerHTML = [
        `<rect x="${padL}" y="18" width="${plotW}" height="102" rx="8" fill="rgba(15,23,42,0.04)" stroke="rgba(148,163,184,0.22)" stroke-width="1" />`,
        `<rect class="show-me-slice-sd-band" x="${bandX1.toFixed(1)}" y="22" width="${bandW.toFixed(1)}" height="94" fill="rgba(96,165,250,0.16)" stroke="#60a5fa" stroke-width="1" stroke-dasharray="3,3" />`,
        `<line class="show-me-slice-mean-line" x1="${sliceMeanX.toFixed(1)}" y1="20" x2="${sliceMeanX.toFixed(1)}" y2="118" stroke="#64748b" stroke-width="1.2" stroke-dasharray="2,2" />`,
        `<line class="show-me-target-mean-line" x1="${targetMeanX.toFixed(1)}" y1="20" x2="${targetMeanX.toFixed(1)}" y2="118" stroke="#2563eb" stroke-width="2" stroke-dasharray="4,3" />`,
        `<text x="${padL + 4}" y="33" font-size="9" font-family="monospace" fill="#64748b">Peer Slice (n=${peerPoints.length})</text>`,
        `<text x="${padL + 4}" y="82" font-size="9" font-family="monospace" fill="#2563eb">Target Replicate Group (${escSvg(resolvedSample)}, n=${targetReps.length})</text>`,
        peerCirclesSvg,
        targetGroupCirclesSvg,
        outlierCirclesSvg,
        `<line x1="${padL}" y1="124" x2="${svgW - padR}" y2="124" stroke="#94a3b8" stroke-width="1" />`,
        `<text x="${padL}" y="138" font-size="9" font-family="monospace" fill="#64748b">${minVal.toFixed(2)} ${escSvg(resolvedUnit)}</text>`,
        `<text x="${(svgW / 2).toFixed(1)}" y="138" text-anchor="middle" font-size="9" font-family="monospace" fill="#2563eb">Grp Mean: ${groupMean.toFixed(2)} ${escSvg(resolvedUnit)}</text>`,
        `<text x="${svgW - padR}" y="138" text-anchor="end" font-size="9" font-family="monospace" fill="#64748b">${maxVal.toFixed(2)} ${escSvg(resolvedUnit)}</text>`,
      ].join("");

      const subEl = doc.getElementById("show-me-popover-subtitle");
      if (subEl) {
        subEl.textContent = `${resolvedResource} • ${resolvedAnalysisType} • ${resolvedParameter}${resolvedUnit ? " (" + resolvedUnit + ")" : ""} • ${resolvedSample}`;
      }

      const pillsEl = doc.getElementById("show-me-flag-pills");
      if (pillsEl) {
        const pillList = activeFlags.length ? activeFlags : ["flagged_group"];
        pillsEl.innerHTML = pillList
          .map(
            (f) =>
              `<span class="px-1.5 py-0.5 rounded badge-warn font-semibold">⚑ ${escSvg(f)}</span>`,
          )
          .join(" ");
      }

      const statsEl = doc.getElementById("show-me-stats-summary");
      if (statsEl) {
        const rsdTxt =
          typeof targetGroup.rsd_pct === "number"
            ? `${targetGroup.rsd_pct.toFixed(1)}%`
            : "—";
        statsEl.textContent = `Group Mean ${groupMean.toFixed(2)} (RSD ${rsdTxt}) vs Slice Mean ${sliceMean.toFixed(2)} ± ${sliceSd.toFixed(2)}`;
      }

      // Optional Proximate Sum Proportional 100% Stacked Horizontal Bar (#show-me-proximate-bar)
      const proxBarEl = doc.getElementById("show-me-proximate-bar");
      const hasProximateFlag = Boolean(
        activeFlags.some((f) =>
          String(f).toLowerCase().includes("proximate"),
        ) ||
        targetGroup.raw_proximate_sum ||
        typeof o.proximateSumPct === "number" ||
        typeof targetGroup.proximate_sum_pct === "number",
      );
      if (proxBarEl) {
        if (hasProximateFlag) {
          const normProxBucket = (pName) => {
            const p = String(pName || "")
              .trim()
              .toLowerCase();
            if (p === "moisture" || p === "moisture content") return "moisture";
            if (p === "ash" || p === "ash content") return "ash";
            if (
              p === "volatile solids" ||
              p === "volatile matter" ||
              p === "volatile solids (vs)" ||
              p === "vs"
            ) {
              return "vs";
            }
            if (
              p === "fixed carbon" ||
              p === "fixed carbon (fc)" ||
              p === "fc"
            ) {
              return "fc";
            }
            return null;
          };
          const bucketVals = { moisture: [], ash: [], vs: [], fc: [] };
          const targetExpNorm = normStr(targetGroup.experiment || "unassigned");
          const targetMethodNorm = normStr(
            targetGroup.prep_method || "unassigned",
          );
          allGroups.forEach((g) => {
            if (g.domain_slug !== "proximate") return;
            if (normStr(g.resource_name) !== normStr(resolvedResource)) return;
            if (normStr(g.experiment || "unassigned") !== targetExpNorm) return;
            if (normStr(g.prep_method || "unassigned") !== targetMethodNorm) {
              return;
            }
            const b = normProxBucket(g.parameter);
            if (!b) return;
            if (Array.isArray(g.replicates) && g.replicates.length) {
              g.replicates.forEach((r) => {
                if (typeof r.value === "number" && !Number.isNaN(r.value)) {
                  bucketVals[b].push(Number(r.value));
                }
              });
            } else if (typeof g.mean === "number" && !Number.isNaN(g.mean)) {
              bucketVals[b].push(Number(g.mean));
            }
          });
          const avgOf = (arr) =>
            arr.length ? arr.reduce((s, v) => s + v, 0) / arr.length : null;
          const comps =
            o.proximateComponents || targetGroup.proximate_components || {};
          const moistVal =
            typeof comps.moisture === "number"
              ? comps.moisture
              : avgOf(bucketVals.moisture);
          const ashVal =
            typeof comps.ash === "number" ? comps.ash : avgOf(bucketVals.ash);
          const vsRaw =
            typeof comps.vs === "number"
              ? comps.vs
              : typeof comps.volatile_solids === "number"
                ? comps.volatile_solids
                : avgOf(bucketVals.vs);
          const fcRaw =
            typeof comps.fc === "number"
              ? comps.fc
              : typeof comps.fixed_carbon === "number"
                ? comps.fixed_carbon
                : avgOf(bucketVals.fc);
          const vsOrFcVal =
            vsRaw !== null
              ? vsRaw
              : fcRaw !== null
                ? Math.max(0, 100.0 - fcRaw)
                : null;
          const computedSum =
            moistVal !== null || ashVal !== null || vsOrFcVal !== null
              ? Number(
                  ((moistVal || 0) + (ashVal || 0) + (vsOrFcVal || 0)).toFixed(
                    2,
                  ),
                )
              : null;
          const sumPct =
            typeof o.proximateSumPct === "number"
              ? o.proximateSumPct
              : typeof targetGroup.proximate_sum_pct === "number"
                ? targetGroup.proximate_sum_pct
                : computedSum;

          if (proxBarEl.classList) proxBarEl.classList.remove("hidden");
          if (proxBarEl.style) proxBarEl.style.display = "block";
          if (
            typeof sumPct === "number" &&
            !Number.isNaN(sumPct) &&
            sumPct > 0
          ) {
            const scaleMax = Math.max(120, sumPct * 1.05);
            const bandLeftPct = ((95.0 / scaleMax) * 100).toFixed(2);
            const bandWidthPct = (((105.0 - 95.0) / scaleMax) * 100).toFixed(2);
            const hasComponentBreakdown =
              moistVal !== null || ashVal !== null || vsOrFcVal !== null;
            const mW =
              hasComponentBreakdown && moistVal
                ? Math.max(0, (moistVal / scaleMax) * 100).toFixed(2)
                : "0";
            const aW =
              hasComponentBreakdown && ashVal
                ? Math.max(0, (ashVal / scaleMax) * 100).toFixed(2)
                : "0";
            const vW =
              hasComponentBreakdown && vsOrFcVal
                ? Math.max(0, (vsOrFcVal / scaleMax) * 100).toFixed(2)
                : "0";
            const totalW = Math.min(
              100,
              Math.max(0, (sumPct / scaleMax) * 100),
            ).toFixed(2);
            const barSegmentsHtml = hasComponentBreakdown
              ? [
                  moistVal
                    ? `<div class="h-full bg-sky-400" style="width:${mW}%" title="Moisture: ${moistVal.toFixed(2)}%"></div>`
                    : "",
                  ashVal
                    ? `<div class="h-full bg-amber-400" style="width:${aW}%" title="Ash: ${ashVal.toFixed(2)}%"></div>`
                    : "",
                  vsOrFcVal
                    ? `<div class="h-full bg-purple-400" style="width:${vW}%" title="VS / (100 - FC): ${vsOrFcVal.toFixed(2)}%"></div>`
                    : "",
                ].join("")
              : `<div class="h-full bg-amber-500/80" style="width:${totalW}%" title="Proximate Sum: ${sumPct.toFixed(2)}%"></div>`;
            const detailLine = hasComponentBreakdown
              ? `Moisture (${moistVal !== null ? moistVal.toFixed(1) + "%" : "—"}) + Ash (${ashVal !== null ? ashVal.toFixed(1) + "%" : "—"}) + VS / (100 - FC) (${vsOrFcVal !== null ? vsOrFcVal.toFixed(1) + "%" : "—"}) = ${sumPct.toFixed(2)}% (Target: 95%–105%)`
              : `Proximate Closure Sum = ${sumPct.toFixed(2)}% (Target Acceptance Band: 95%–105%)`;
            proxBarEl.innerHTML = [
              `<div class="flex items-center justify-between gap-2 font-bold text-amber-600 dark:text-amber-300">`,
              `  <span>⚖️ Proximate Mass-Balance Closure (95–105% Band)</span>`,
              `  <span class="px-1.5 py-0.5 rounded bg-amber-500/20 border border-amber-500/40 text-[10px] font-mono">Proximate Closure: ${sumPct.toFixed(2)}%</span>`,
              `</div>`,
              `<div class="relative w-full h-3.5 rounded bg-slate-900/30 border border-[var(--border)] overflow-hidden my-1.5" data-role="proximate-stacked-bar">`,
              `  <div class="flex h-full w-full">${barSegmentsHtml}</div>`,
              `  <div class="absolute top-0 bottom-0 border-x border-dashed border-emerald-400 bg-emerald-500/15 pointer-events-none" style="left:${bandLeftPct}%;width:${bandWidthPct}%;" title="95%–105% Acceptance Band"></div>`,
              `</div>`,
              `<div class="text-[10px] text-[var(--muted-foreground)]">${detailLine}</div>`,
            ].join("");
          } else {
            proxBarEl.innerHTML = `<div class="text-[10px] text-[var(--muted-foreground)]">Proximate closure sum unavailable for this slice in snapshot.</div>`;
          }
        } else {
          if (proxBarEl.classList) proxBarEl.classList.add("hidden");
          if (proxBarEl.style) proxBarEl.style.display = "none";
          proxBarEl.innerHTML = "";
        }
      }

      const vizLink = doc.getElementById("show-me-open-visualizer-link");
      if (vizLink) {
        const href = `resource_explorer_dashboard.html?resource=${encodeURIComponent(resolvedResource)}&resources=${encodeURIComponent(resolvedResource)}&domain=${encodeURIComponent(resolvedDomSlug)}&type=${encodeURIComponent(resolvedDomSlug)}&parameter=${encodeURIComponent(resolvedParameter)}&params=${encodeURIComponent(resolvedParameter)}&highlight_rk=${encodeURIComponent(targetKey)}`;
        if (typeof vizLink.setAttribute === "function") {
          vizLink.setAttribute("href", href);
        }
        vizLink.href = href;
      }

      if (pop.classList) pop.classList.remove("hidden");
      if (pop.style) {
        pop.style.display = "block";
        if (anchorEl && typeof anchorEl.getBoundingClientRect === "function") {
          try {
            const rect = anchorEl.getBoundingClientRect();
            const topPx = Math.max(
              16,
              Math.min((window.innerHeight || 800) - 340, rect.bottom + 8),
            );
            const leftPx = Math.max(
              16,
              Math.min((window.innerWidth || 1200) - 480, rect.left),
            );
            pop.style.top = `${topPx}px`;
            pop.style.left = `${leftPx}px`;
          } catch (_e) {}
        } else {
          pop.style.top = "96px";
          pop.style.right = "32px";
        }
      }

      return {
        replicateGroupKey: targetGroup.replicate_group_key,
        resource: resolvedResource,
        analysisType: resolvedAnalysisType,
        parameter: resolvedParameter,
        peerCount: peerPoints.length,
        targetGroupCount: targetReps.filter((r) => !r.isOutlier).length,
        outlierCount: targetReps.filter((r) => r.isOutlier).length,
        hasProximateBar: hasProximateFlag,
      };
    }
    window.openFlagShowMePopover = openFlagShowMePopover;
    window.openAuditFlagShowMePopover = openFlagShowMePopover;

    return {
      DIXON_Q_CRIT_95_SHARED: DIXON_Q_CRIT_95_SHARED,
      closeFlagShowMePopover: closeFlagShowMePopover,
      computeSharedSliceStatScreening: computeSharedSliceStatScreening,
      computeSliceStatScreening: computeSharedSliceStatScreening,
      collectAllPageReplicateGroupsForShowMe:
        collectAllPageReplicateGroupsForShowMe,
      openFlagShowMePopover: openFlagShowMePopover,
      openAuditFlagShowMePopover: openFlagShowMePopover,
    };
  },
);
