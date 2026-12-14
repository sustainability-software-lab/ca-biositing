/* BioCirV Core Leak-Free Collaborator Slice Bundler, Dual-Mode HTML Injector & Asset Inliner (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.sliceBundler = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.sliceBundler = api;
    for (var j = 0; j < keys.length; j++) {
      var gk = keys[j];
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

    var dateFiltersMod =
      root && root.normalizeFilterTokenArray
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("./date_and_filters.js");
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
                return require("./replicate_keys.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var normalizeFilterTokenArray =
      dateFiltersMod.normalizeFilterTokenArray ||
      function (spec) {
        if (!spec) return [];
        const arr = Array.isArray(spec) ? spec : String(spec).split(",");
        return arr
          .map((s) =>
            String(s || "")
              .trim()
              .toLowerCase(),
          )
          .filter((s) => Boolean(s && s !== "all"));
      };

    var normalizeDateRange =
      dateFiltersMod.normalizeDateRange ||
      function (f, t) {
        return { from: f || "", to: t || "", hasFilter: Boolean(f || t) };
      };

    var pubReleaseMod =
      root && root.evaluatePublicReleaseMembership
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("./public_release_filter.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var evaluatePublicReleaseFn =
      pubReleaseMod.evaluatePublicReleaseMembership || null;

    var fallbackNormalizeReplicateGroupKey =
      repKeysMod.normalizeReplicateGroupKey || null;

    function resolveDoc() {
      if (typeof document !== "undefined" && document) return document;
      if (root && root.document) return root.document;
      return null;
    }

    function escapeJsonForHtmlScript(value) {
      return JSON.stringify(value)
        .replace(/<\//g, "<\\/")
        .replace(/<!--/g, "\\u003c!--")
        .replace(/\u2028/g, "\\u2028")
        .replace(/\u2029/g, "\\u2029");
    }

    function buildClientSideSlicedBundle(
      baseBundle,
      targetRes,
      qcStatuses,
      maskAnalyst,
      extraFilters,
      selectedPages,
    ) {
      if (
        targetRes &&
        typeof targetRes === "object" &&
        !Array.isArray(targetRes) &&
        !(targetRes instanceof Set)
      ) {
        const optsObj = targetRes;
        targetRes =
          optsObj.resources ||
          optsObj.selectedResources ||
          optsObj.resource ||
          optsObj.targetRes ||
          [];
        qcStatuses =
          qcStatuses !== undefined
            ? qcStatuses
            : optsObj.qcStatuses || optsObj.qc_statuses || ["pass"];
        maskAnalyst =
          maskAnalyst !== undefined
            ? maskAnalyst
            : optsObj.maskAnalyst !== undefined
              ? optsObj.maskAnalyst
              : optsObj.exclude_analyst_default;
        extraFilters =
          extraFilters || optsObj.extraFilters || optsObj.filters || optsObj;
        selectedPages = selectedPages || optsObj.selectedPages || optsObj.pages;
      }
      const ef = extraFilters || {};
      let targetResources = normalizeFilterTokenArray(targetRes);
      if (
        targetResources.length === 0 &&
        (ef.resources || ef.selectedResources || ef.resource)
      ) {
        targetResources = normalizeFilterTokenArray(
          ef.resources || ef.selectedResources || ef.resource,
        );
      }
      const targetResSet = new Set(targetResources);
      const allowedSet = new Set();
      const qcStatusList = Array.isArray(qcStatuses)
        ? qcStatuses
        : typeof qcStatuses === "string" && qcStatuses.trim()
          ? [qcStatuses.trim()]
          : ["pass"];
      qcStatusList.forEach((s) => {
        const tok = String(s).trim().toLowerCase();
        if (tok === "all") {
          ["pass", "fail", "unscored", "provisional", "unknown", ""].forEach(
            (v) => allowedSet.add(v),
          );
        } else if (tok === "pass" || tok === "qc_pass") {
          allowedSet.add("pass");
        } else if (tok === "fail" || tok === "qc_fail") {
          allowedSet.add("fail");
        } else if (
          tok === "unscored" ||
          tok === "provisional" ||
          tok === "unknown"
        ) {
          allowedSet.add("unscored");
          allowedSet.add("provisional");
          allowedSet.add("unknown");
          allowedSet.add("");
        } else if (tok) {
          allowedSet.add(tok);
        }
      });

      const psFilterList = normalizeFilterTokenArray(
        ef.prepared_samples || ef.preparedSamples,
      );
      const psFilterSet = new Set(psFilterList);
      const fsFilterList = normalizeFilterTokenArray(
        ef.field_samples || ef.fieldSamples,
      );
      const fsFilterSet = new Set(fsFilterList);
      const paramFilterList = normalizeFilterTokenArray(ef.parameters);
      const paramFilterSet = new Set(paramFilterList);
      const methodFilterList = normalizeFilterTokenArray(ef.methods);
      const methodFilterSet = new Set(methodFilterList);

      const rawDateType = String(ef.date_type || ef.dateType || "any")
        .trim()
        .toLowerCase();
      const normDateType = ["collected", "run", "any"].includes(rawDateType)
        ? rawDateType
        : "any";
      const normRange = normalizeDateRange(
        ef.from_date || ef.fromDate || "",
        ef.to_date || ef.toDate || "",
      );
      const normFromDate = normRange.from || null;
      const normToDate = normRange.to || null;
      const hasDateFilter = normRange.hasFilter;

      const pageOrder = ["char", "explorer", "qc"];
      const normPages = normalizeFilterTokenArray(selectedPages).filter((p) =>
        pageOrder.includes(p),
      );
      const effectivePages = normPages.length
        ? normPages
        : ["char", "explorer"];

      const strCols = (baseBundle.str_cols || []).slice();
      const origDicts = JSON.parse(JSON.stringify(baseBundle.dicts || {}));
      if (maskAnalyst && origDicts.analyst) {
        origDicts.analyst = origDicts.analyst.map((a) =>
          a !== "Unassigned" && a !== "" ? "—" : a,
        );
      }

      const resColIdx = strCols.indexOf("resource_name") + 1;
      const qcColIdx = strCols.indexOf("qc_status") + 1;
      const psColIdx = strCols.indexOf("prepared_sample") + 1;
      const fsColIdx = strCols.indexOf("field_sample") + 1;
      const paramColIdx = strCols.indexOf("parameter") + 1;
      const unitColIdx = strCols.indexOf("unit") + 1;
      const methodColIndices = [
        "prep_method",
        "pt_method",
        "eh_method",
        "strain",
        "vessel",
        "experiment",
      ]
        .map((c) => ({
          name: c,
          idx: strCols.indexOf(c) + 1,
          dict: origDicts[c] || [],
        }))
        .filter((spec) => spec.idx > 0);

      const fsDateLookup = {};
      (baseBundle.field_samples || []).forEach((fs) => {
        const fn = String(fs.name || "")
          .trim()
          .toLowerCase();
        const cd = String(fs.collected_at || "")
          .trim()
          .slice(0, 10);
        if (fn && cd) fsDateLookup[fn] = cd;
      });
      const psDateLookup = {};
      const psFsLookup = {};
      (baseBundle.prepared_samples || []).forEach((ps) => {
        const pn = String(ps.name || "")
          .trim()
          .toLowerCase();
        const pdVal = String(ps.prep_date || "")
          .trim()
          .slice(0, 10);
        const fn = String(ps.field_sample_name || ps.field_sample || "")
          .trim()
          .toLowerCase();
        if (pn && pdVal) psDateLookup[pn] = pdVal;
        if (pn && fn) psFsLookup[pn] = fn;
      });

      const matchingResIdx = new Set();
      (origDicts.resource_name || []).forEach((n, idx) => {
        const normName = String(n).trim().toLowerCase();
        if (targetResSet.size === 0 || targetResSet.has(normName)) {
          matchingResIdx.add(idx);
        }
      });

      const matchingQcIdx = new Set();
      (origDicts.qc_status || []).forEach((q, idx) => {
        if (allowedSet.has(String(q).trim().toLowerCase())) {
          matchingQcIdx.add(idx);
        }
      });

      const matchingPsIdx = new Set();
      if (psFilterSet.size > 0 && psColIdx > 0) {
        (origDicts.prepared_sample || []).forEach((v, idx) => {
          if (psFilterSet.has(String(v).trim().toLowerCase())) {
            matchingPsIdx.add(idx);
          }
        });
      }

      const matchingFsIdx = new Set();
      if (fsFilterSet.size > 0 && fsColIdx > 0) {
        (origDicts.field_sample || []).forEach((v, idx) => {
          if (fsFilterSet.has(String(v).trim().toLowerCase())) {
            matchingFsIdx.add(idx);
          }
        });
      }

      const paramDict = origDicts.parameter || [];
      const unitDict = origDicts.unit || [];
      const rowMatchesParam = (r) => {
        if (paramFilterSet.size === 0 || paramColIdx <= 0) return true;
        const pVal = String(paramDict[r[paramColIdx]] || "")
          .trim()
          .toLowerCase();
        if (paramFilterSet.has(pVal)) return true;
        const uVal =
          unitColIdx > 0
            ? String(unitDict[r[unitColIdx]] || "")
                .trim()
                .toLowerCase()
            : "";
        if (uVal && paramFilterSet.has(`${pVal} (${uVal})`)) return true;
        return false;
      };

      const rowMatchesMethod = (r) => {
        if (methodFilterSet.size === 0 || methodColIndices.length === 0) {
          return true;
        }
        for (let i = 0; i < methodColIndices.length; i++) {
          const spec = methodColIndices[i];
          const mVal = String(spec.dict[r[spec.idx]] || "")
            .trim()
            .toLowerCase();
          if (methodFilterSet.has(mVal)) return true;
        }
        return false;
      };

      const psDictOrig = origDicts.prepared_sample || [];
      const fsDictOrig = origDicts.field_sample || [];
      const expDateColIdx = strCols.length + 3;
      const dateInRange = (dStr) => {
        if (!dStr) return false;
        if (normFromDate && dStr < normFromDate) return false;
        if (normToDate && dStr > normToDate) return false;
        return true;
      };
      const rowMatchesDate = (r) => {
        if (!hasDateFilter) return true;
        const psName =
          psColIdx > 0
            ? String(psDictOrig[r[psColIdx]] || "")
                .trim()
                .toLowerCase()
            : "";
        let fsName =
          fsColIdx > 0
            ? String(fsDictOrig[r[fsColIdx]] || "")
                .trim()
                .toLowerCase()
            : "";
        if (!fsName && psName && psFsLookup[psName]) {
          fsName = psFsLookup[psName];
        }
        const colDate = fsDateLookup[fsName] || "";
        const expDateRaw =
          r.length > expDateColIdx
            ? String(r[expDateColIdx] || "")
                .trim()
                .slice(0, 10)
            : "";
        const prepDateRaw = psDateLookup[psName] || "";
        const runDate = expDateRaw || prepDateRaw;
        if (normDateType === "collected") return dateInRange(colDate);
        if (normDateType === "run") {
          return dateInRange(runDate) || dateInRange(prepDateRaw);
        }
        return (
          dateInRange(colDate) ||
          dateInRange(runDate) ||
          dateInRange(prepDateRaw)
        );
      };

      let publicReleaseRowSet = null;
      const evalPubRel =
        (window &&
          typeof window.evaluatePublicReleaseMembership === "function" &&
          window.evaluatePublicReleaseMembership) ||
        (typeof evaluatePublicReleaseFn !== "undefined"
          ? evaluatePublicReleaseFn
          : null);
      if (
        (ef.public_release_only || ef.publicReleaseOnly) &&
        typeof evalPubRel === "function"
      ) {
        const atIdxPr = strCols.indexOf("analysis_type") + 1;
        const provIdxPr = strCols.indexOf("provider") + 1;
        const expIdxPr = strCols.indexOf("experiment") + 1;
        const rawUnitColIdx = strCols.indexOf("raw_unit") + 1;
        const valIdxPr = strCols.length + 2;
        // Note: In compact dashboard bundles, `origDicts.unit` stores the raw SQL
        // `COALESCE(u.name, '')` string before Page 3 (`visualizer.js`) canonicalizes
        // empty/missing display units on hydrated `ALL_ROWS`. Prefer an explicit
        // `raw_unit` column when present, otherwise use `origDicts.unit` directly as
        // both `unit` and `raw_unit` so Stage 1 ICP `unit === "ppm"` checks match Page 3.
        const decodedForPubRel = (baseBundle.rows || []).map((r) => {
          const bundleU =
            unitColIdx > 0
              ? String((origDicts.unit || [])[r[unitColIdx]] ?? "")
              : "";
          const rawU =
            rawUnitColIdx > 0
              ? String((origDicts.raw_unit || [])[r[rawUnitColIdx]] ?? "")
              : bundleU;
          return {
            resource_name:
              resColIdx > 0
                ? String((origDicts.resource_name || [])[r[resColIdx]] || "")
                : "",
            analysis_type:
              atIdxPr > 0
                ? String((origDicts.analysis_type || [])[r[atIdxPr]] || "")
                : "",
            prepared_sample:
              psColIdx > 0
                ? String((origDicts.prepared_sample || [])[r[psColIdx]] || "")
                : "",
            provider:
              provIdxPr > 0
                ? String((origDicts.provider || [])[r[provIdxPr]] || "")
                : "",
            experiment:
              expIdxPr > 0
                ? String((origDicts.experiment || [])[r[expIdxPr]] || "")
                : "",
            qc_status:
              qcColIdx > 0
                ? String((origDicts.qc_status || [])[r[qcColIdx]] || "")
                : "",
            parameter:
              paramColIdx > 0
                ? String((origDicts.parameter || [])[r[paramColIdx]] || "")
                : "",
            unit: bundleU,
            raw_unit: rawU,
            value: r.length > valIdxPr ? r[valIdxPr] : null,
          };
        });
        const pubEval = evalPubRel(
          decodedForPubRel,
          baseBundle.public_release || null,
        );
        publicReleaseRowSet = new Set();
        (baseBundle.rows || []).forEach((rowRef, rIdx) => {
          if (pubEval && pubEval.includedIndices.has(rIdx)) {
            publicReleaseRowSet.add(rowRef);
          }
        });
      }

      let filteredRows = (baseBundle.rows || []).filter((r) => {
        if (publicReleaseRowSet && !publicReleaseRowSet.has(r)) return false;
        if (resColIdx > 0 && !matchingResIdx.has(r[resColIdx])) return false;
        if (qcColIdx > 0 && !matchingQcIdx.has(r[qcColIdx])) return false;
        if (
          psFilterSet.size > 0 &&
          psColIdx > 0 &&
          !matchingPsIdx.has(r[psColIdx])
        ) {
          return false;
        }
        if (
          fsFilterSet.size > 0 &&
          fsColIdx > 0 &&
          !matchingFsIdx.has(r[fsColIdx])
        ) {
          return false;
        }
        if (!rowMatchesParam(r)) return false;
        if (!rowMatchesMethod(r)) return false;
        if (!rowMatchesDate(r)) return false;
        return true;
      });

      if (ef.exclude_high_rsd) {
        const suppressTraceSlice = ef.suppress_trace !== false;
        const atColIdx = strCols.indexOf("analysis_type") + 1;
        const expColIdx = strCols.indexOf("experiment") + 1;
        const pmColIdx = strCols.indexOf("prep_method") + 1;
        const ptColIdx = strCols.indexOf("pt_method") + 1;
        const ehColIdx = strCols.indexOf("eh_method") + 1;
        const stColIdx = strCols.indexOf("strain") + 1;
        const vesColIdx = strCols.indexOf("vessel") + 1;
        const valColIdx = strCols.length + 2;
        const timeHColIdx = strCols.length + 4;
        const grpValsMap = {};
        const grpMetaMap = {};
        const normGroupKeyFn =
          (window && typeof window.normalizeReplicateGroupKey === "function"
            ? window.normalizeReplicateGroupKey
            : null) || fallbackNormalizeReplicateGroupKey;
        const rowGrpKeys = filteredRows.map((r) => {
          const resV =
            resColIdx > 0
              ? String((origDicts.resource_name || [])[r[resColIdx]] || "")
              : "";
          const psV =
            psColIdx > 0
              ? String((origDicts.prepared_sample || [])[r[psColIdx]] || "")
              : "";
          const atV =
            atColIdx > 0
              ? String((origDicts.analysis_type || [])[r[atColIdx]] || "")
              : "";
          const paV =
            paramColIdx > 0
              ? String((origDicts.parameter || [])[r[paramColIdx]] || "")
              : "";
          const uV =
            unitColIdx > 0
              ? String((origDicts.unit || [])[r[unitColIdx]] || "")
              : "";
          const exV =
            expColIdx > 0
              ? String((origDicts.experiment || [])[r[expColIdx]] || "")
              : "";
          const pmV =
            pmColIdx > 0
              ? String((origDicts.prep_method || [])[r[pmColIdx]] || "")
              : "";
          const ptV =
            ptColIdx > 0
              ? String((origDicts.pt_method || [])[r[ptColIdx]] || "")
              : "";
          const ehV =
            ehColIdx > 0
              ? String((origDicts.eh_method || [])[r[ehColIdx]] || "")
              : "";
          const stV =
            stColIdx > 0
              ? String((origDicts.strain || [])[r[stColIdx]] || "")
              : "";
          const vesV =
            vesColIdx > 0
              ? String((origDicts.vessel || [])[r[vesColIdx]] || "")
              : "";
          const thV = r.length > timeHColIdx ? r[timeHColIdx] : null;
          const rowObj = {
            resource_name: resV,
            prepared_sample: psV,
            analysis_type: atV,
            parameter: paV,
            unit: uV,
            experiment: exV,
            prep_method: pmV,
            pt_method: ptV,
            eh_method: ehV,
            strain: stV,
            vessel: vesV,
            time_h: thV,
          };
          const gKey =
            typeof normGroupKeyFn === "function"
              ? normGroupKeyFn(rowObj, resV)
              : `${resV}::${psV}::${atV}::${paV}::${ptV}|${ehV}|${stV}|${vesV}|${pmV}|${thV ?? ""}::${exV}`;
          const rawVal = r.length > valColIdx ? r[valColIdx] : null;
          const numVal =
            rawVal === null || rawVal === undefined || rawVal === ""
              ? NaN
              : Number(rawVal);
          if (!Number.isNaN(numVal)) {
            if (!grpValsMap[gKey]) grpValsMap[gKey] = [];
            grpValsMap[gKey].push(numVal);
            if (!grpMetaMap[gKey]) {
              grpMetaMap[gKey] = { atype: atV, param: paV, unit: uV };
            }
          }
          return gKey;
        });
        const highRsdKeySet = new Set();
        Object.keys(grpValsMap).forEach((gKey) => {
          const vals = grpValsMap[gKey];
          if (vals.length < 2) return;
          const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
          if (Math.abs(mean) <= 1e-12) return;
          const sd = Math.sqrt(
            vals.reduce((a, v) => a + Math.pow(v - mean, 2), 0) /
              (vals.length - 1),
          );
          const rsd = Math.abs(sd / mean) * 100.0;
          if (rsd <= 20.0) return;
          if (suppressTraceSlice) {
            const meta = grpMetaMap[gKey] || {};
            const atL = String(meta.atype || "")
              .trim()
              .toLowerCase();
            const uL = String(meta.unit || "")
              .trim()
              .toLowerCase();
            const pL = String(meta.param || "")
              .trim()
              .toLowerCase();
            const absM = Math.abs(mean);
            const isPctUnit = uL.includes("%") || uL === "pc" || uL === "pct";
            const isPpmUnit =
              uL === "ppm" || uL === "mg/kg" || uL === "ug/g" || uL === "µg/g";
            if (atL.includes("icp") || atL.includes("xrf") || isPpmUnit) {
              if (isPctUnit ? absM < 0.5 : absM < 100.0) return;
            } else if (atL.includes("compositional")) {
              if (absM < 0.5) return;
            } else if (atL.includes("fermentation")) {
              if (
                pL.includes("conc") ||
                pL.includes("titer") ||
                pL.includes("sugar") ||
                pL.includes("od600")
                  ? absM < 0.5
                  : pL.includes("yield") && absM < 1.0
              ) {
                return;
              }
            } else if (absM < 0.25) {
              return;
            }
          }
          highRsdKeySet.add(gKey);
        });
        filteredRows = filteredRows.filter(
          (_, idx) => !highRsdKeySet.has(rowGrpKeys[idx]),
        );
      }

      const newDicts = {};
      const colIndexMaps = [];
      strCols.forEach((colName, colIdx) => {
        const oldList = origDicts[colName] || [];
        const usedSet = new Set(filteredRows.map((r) => r[colIdx + 1]));
        const usedOld = Array.from(usedSet).sort((a, b) => a - b);
        const newList = usedOld.map((oldI) => oldList[oldI]);
        if (colName === "resource_name" && targetResources.length > 0) {
          const existingLower = new Set(
            newList.map((n) =>
              String(n || "")
                .trim()
                .toLowerCase(),
            ),
          );
          const oldByLower = {};
          oldList.forEach((n) => {
            oldByLower[
              String(n || "")
                .trim()
                .toLowerCase()
            ] = n;
          });
          targetResources.forEach((tr) => {
            const trLow = String(tr || "")
              .trim()
              .toLowerCase();
            if (trLow && !existingLower.has(trLow)) {
              newList.push(oldByLower[trLow] || tr);
              existingLower.add(trLow);
            }
          });
        }
        newDicts[colName] = newList;
        const idxMap = {};
        usedOld.forEach((oldI, newI) => {
          idxMap[oldI] = newI;
        });
        colIndexMaps.push(idxMap);
      });

      const remappedRows = filteredRows.map((r) => {
        const nr = [r[0]];
        for (let i = 0; i < strCols.length; i++) {
          nr.push(colIndexMaps[i][r[i + 1]]);
        }
        for (let j = strCols.length + 1; j < r.length; j++) {
          nr.push(r[j]);
        }
        return nr;
      });

      const survivingResSet =
        targetResSet.size > 0
          ? targetResSet
          : new Set(
              (newDicts.resource_name || []).map((n) =>
                String(n).trim().toLowerCase(),
              ),
            );

      const survivingPsByDate = hasDateFilter
        ? new Set(
            (newDicts.prepared_sample || [])
              .map((n) =>
                String(n || "")
                  .trim()
                  .toLowerCase(),
              )
              .filter(Boolean),
          )
        : null;

      const preparedSamples = JSON.parse(
        JSON.stringify(
          (baseBundle.prepared_samples || []).filter((ps) => {
            const rName = String(ps.resource_name || ps.resource || "")
              .trim()
              .toLowerCase();
            if (survivingResSet.size > 0 && !survivingResSet.has(rName)) {
              return false;
            }
            const psName = String(ps.name || "")
              .trim()
              .toLowerCase();
            if (psFilterSet.size > 0 && !psFilterSet.has(psName)) return false;
            if (survivingPsByDate && !survivingPsByDate.has(psName)) {
              return false;
            }
            return true;
          }),
        ),
      );
      if (maskAnalyst) {
        preparedSamples.forEach((ps) => {
          ps.preparer = "—";
        });
      }

      const linkedFsNames = new Set();
      if ((psFilterSet.size > 0 || hasDateFilter) && fsFilterSet.size === 0) {
        preparedSamples.forEach((ps) => {
          const fn = String(ps.field_sample_name || ps.field_sample || "")
            .trim()
            .toLowerCase();
          if (fn) linkedFsNames.add(fn);
        });
        (newDicts.field_sample || []).forEach((fn) => {
          const normFn = String(fn || "")
            .trim()
            .toLowerCase();
          if (normFn) linkedFsNames.add(normFn);
        });
      }

      const fieldSamples = JSON.parse(
        JSON.stringify(
          (baseBundle.field_samples || []).filter((fs) => {
            const rName = String(fs.resource_name || fs.resource || "")
              .trim()
              .toLowerCase();
            if (survivingResSet.size > 0 && !survivingResSet.has(rName)) {
              return false;
            }
            const fsName = String(fs.name || "")
              .trim()
              .toLowerCase();
            if (fsFilterSet.size > 0 && !fsFilterSet.has(fsName)) return false;
            if (
              (psFilterSet.size > 0 || hasDateFilter) &&
              fsFilterSet.size === 0 &&
              linkedFsNames.size > 0 &&
              !linkedFsNames.has(fsName)
            ) {
              return false;
            }
            return true;
          }),
        ),
      );

      const resources = JSON.parse(
        JSON.stringify(
          (baseBundle.resources || []).filter((r) => {
            const rName = String(
              (r && typeof r === "object" ? r.name : r) || "",
            )
              .trim()
              .toLowerCase();
            return survivingResSet.size === 0 || survivingResSet.has(rName);
          }),
        ),
      );
      const excludedResources = (baseBundle.excluded_resources || []).filter(
        (er) => {
          const rName = String(er || "")
            .trim()
            .toLowerCase();
          return survivingResSet.size === 0 || survivingResSet.has(rName);
        },
      );
      const survivingProvSet = new Set(
        (newDicts.provider || [])
          .map((p) =>
            String(p || "")
              .trim()
              .toLowerCase(),
          )
          .filter(Boolean),
      );
      const excludedProviders = (baseBundle.excluded_providers || []).filter(
        (ep) =>
          survivingProvSet.has(
            String(ep || "")
              .trim()
              .toLowerCase(),
          ),
      );
      const nonResourceInsightKeys = new Set([
        "schema_version",
        "generated_at",
        "generated_utc",
        "model_metadata",
        "catalog_medians",
      ]);
      const filteredInsights = {};
      if (baseBundle.insights && typeof baseBundle.insights === "object") {
        Object.keys(baseBundle.insights).forEach((k) => {
          const val = baseBundle.insights[k];
          if (
            k === "resources" &&
            val &&
            typeof val === "object" &&
            !Array.isArray(val)
          ) {
            const subRes = {};
            Object.keys(val).forEach((rk) => {
              if (
                survivingResSet.size === 0 ||
                survivingResSet.has(rk.trim().toLowerCase())
              ) {
                subRes[rk] = JSON.parse(JSON.stringify(val[rk]));
              }
            });
            filteredInsights.resources = subRes;
          } else if (nonResourceInsightKeys.has(k)) {
            filteredInsights[k] = JSON.parse(JSON.stringify(val));
          } else if (
            survivingResSet.size === 0 ||
            survivingResSet.has(k.trim().toLowerCase())
          ) {
            filteredInsights[k] = JSON.parse(JSON.stringify(val));
          }
        });
      }

      const finalResList =
        targetResources.length > 0
          ? targetResources
          : (newDicts.resource_name || []).map((n) =>
              String(n).trim().toLowerCase(),
            );

      let scopedPublicRelease = null;
      if (
        baseBundle.public_release &&
        typeof baseBundle.public_release === "object"
      ) {
        const rawPr = baseBundle.public_release;
        const keepResSet = new Set(
          finalResList.map((r) =>
            String(r || "")
              .trim()
              .toLowerCase(),
          ),
        );
        const allowedSliceRes = Array.isArray(rawPr.allowed_resources)
          ? rawPr.allowed_resources.filter((r) =>
              keepResSet.has(
                String(r || "")
                  .trim()
                  .toLowerCase(),
              ),
            )
          : [];
        const keepProvSet = new Set(
          (newDicts.provider || [])
            .map((p) =>
              String(p || "")
                .trim()
                .toLowerCase(),
            )
            .filter(Boolean),
        );
        const keepExpSet = new Set(
          (newDicts.experiment || [])
            .map((e) =>
              String(e || "")
                .trim()
                .toLowerCase(),
            )
            .filter(Boolean),
        );
        const scopedExcludedProviders = Array.isArray(rawPr.excluded_providers)
          ? rawPr.excluded_providers.filter((p) =>
              keepProvSet.has(
                String(p || "")
                  .trim()
                  .toLowerCase(),
              ),
            )
          : [];
        const scopedExcludedExperiments = Array.isArray(
          rawPr.excluded_experiments,
        )
          ? rawPr.excluded_experiments.filter((ex) =>
              keepExpSet.has(
                String(ex || "")
                  .trim()
                  .toLowerCase(),
              ),
            )
          : [];
        scopedPublicRelease = Object.assign({}, rawPr, {
          allowed_resources: allowedSliceRes,
          excluded_resources: [],
          excluded_providers: scopedExcludedProviders,
          excluded_experiments: scopedExcludedExperiments,
        });
      }

      const slicedPayload = {
        generated_utc: baseBundle.generated_utc || "",
        excluded_resources: excludedResources,
        excluded_providers: excludedProviders,
        exclude_analyst_default: Boolean(maskAnalyst),
        single_resource: finalResList.length === 1 ? finalResList[0] : null,
        slice_resources: finalResList,
        slice_pages: effectivePages,
        slice_date_type: normDateType,
        slice_from_date: normFromDate,
        slice_to_date: normToDate,
        slice_filters: {
          resources: finalResList,
          prepared_samples: psFilterList,
          field_samples: fsFilterList,
          parameters: paramFilterList,
          methods: methodFilterList,
          domain: ef.domain || null,
          date_type: normDateType,
          from_date: normFromDate,
          to_date: normToDate,
        },
        slice_qc_statuses: Array.from(allowedSet).filter(Boolean).sort(),
        collaborator_slice_mode: true,
        str_cols: strCols,
        dicts: newDicts,
        rows: remappedRows,
        resources: resources,
        field_samples: fieldSamples,
        prepared_samples: preparedSamples,
        county_lookup: baseBundle.county_lookup || baseBundle.ca_counties || {},
        catalog_medians: baseBundle.catalog_medians || {},
        insights: filteredInsights,
      };
      if (scopedPublicRelease) {
        slicedPayload.public_release = scopedPublicRelease;
      }
      return slicedPayload;
    }
    window.buildClientSideSlicedBundle = buildClientSideSlicedBundle;

    function getBundledSlicePagesMap() {
      if (
        window &&
        window.__BIOCIRV_BUNDLED_SLICE_PAGES__ &&
        typeof window.__BIOCIRV_BUNDLED_SLICE_PAGES__ === "object"
      ) {
        return window.__BIOCIRV_BUNDLED_SLICE_PAGES__;
      }
      const doc = resolveDoc();
      const scriptEl = doc
        ? doc.getElementById("biocirv-bundled-slice-pages")
        : null;
      if (scriptEl && scriptEl.textContent) {
        try {
          const parsed = JSON.parse(scriptEl.textContent);
          if (window) {
            window.__BIOCIRV_BUNDLED_SLICE_PAGES__ = parsed;
          }
          return parsed;
        } catch (_e) {}
      }
      return null;
    }

    function appendBundledPagesScript(htmlDoc, pagesMap) {
      const safePagesJson = escapeJsonForHtmlScript(pagesMap);
      const closeBody = "<" + "/body>";
      const closeScript = "<" + "/script>";
      const openScript =
        "<" +
        'script id="biocirv-bundled-slice-pages" type="application/json">';
      const stripRe = new RegExp(
        "<" +
          'script id="biocirv-bundled-slice-pages" type="application/json">[\\s\\S]*?<' +
          "/script>",
        "gi",
      );
      const cleaned = htmlDoc.replace(stripRe, "");
      const idx = cleaned.toLowerCase().lastIndexOf(closeBody);
      if (idx !== -1) {
        return (
          cleaned.slice(0, idx) +
          openScript +
          safePagesJson +
          closeScript +
          "\n" +
          cleaned.slice(idx)
        );
      }
      return cleaned + openScript + safePagesJson + closeScript;
    }
    window.appendBundledPagesScript = appendBundledPagesScript;

    function injectSlicedBundleIntoHtml(rawHtmlStr, slicedBundle, defaultRes) {
      const safeJson = escapeJsonForHtmlScript(slicedBundle);
      const safeDefaultRes = escapeJsonForHtmlScript(
        defaultRes !== undefined ? defaultRes : null,
      );
      const stripBundledPagesRe = new RegExp(
        "<" +
          'script id="biocirv-bundled-slice-pages" type="application/json">[\\s\\S]*?<' +
          "/script>",
        "gi",
      );
      let out = String(rawHtmlStr || "").replace(stripBundledPagesRe, "");

      // Strip html[data-bundle-url] attribute so offline file:// slice never fetches external JSON
      const bundleAttrName = "data-bundle-url";
      const stripBundleAttrRe = new RegExp(
        "\\s+" + bundleAttrName + "\\s*=\\s*(?:\"[^\"]*\"|'[^']*')",
        "gi",
      );
      const htmlOpenTagRe = new RegExp("<" + "html\\b[^>]*>", "i");
      out = out.replace(htmlOpenTagRe, (htmlTag) =>
        htmlTag.replace(stripBundleAttrRe, ""),
      );

      let matchedBundleSlot = false;

      // 1. Legacy Page 1 & Page 2: const BUNDLE = ...; const DEFAULT_RESOURCE = ...;
      const legacyBundlePrefix = "const " + "BUNDLE = ";
      const legacyDefaultPrefix = "const " + "DEFAULT_RESOURCE = ";
      const bundleReplacement = `${legacyBundlePrefix}${safeJson};\n    ${legacyDefaultPrefix}${safeDefaultRes};`;
      const legacyBundleSingleRe = new RegExp(
        legacyBundlePrefix +
          "\\{[^\\r\\n]*\\};\\s*" +
          legacyDefaultPrefix +
          "[^;]+;",
      );
      const legacyBundleMultiRe = new RegExp(
        legacyBundlePrefix +
          "\\{[\\s\\S]*?\\};\\n\\s*" +
          legacyDefaultPrefix +
          "[^;]+;",
      );
      if (legacyBundleSingleRe.test(out)) {
        matchedBundleSlot = true;
        out = out.replace(legacyBundleSingleRe, () => bundleReplacement);
      } else if (legacyBundleMultiRe.test(out)) {
        matchedBundleSlot = true;
        out = out.replace(legacyBundleMultiRe, () => bundleReplacement);
      }

      // 2. Legacy Page 3: const RAW_DATA = ...;
      const legacyRawPrefix = "const " + "RAW_DATA = ";
      const rawDataReplacement = `${legacyRawPrefix}${safeJson};`;
      const legacyRawSingleRe = new RegExp(
        legacyRawPrefix + "\\{[^\\r\\n]*\\};",
      );
      const legacyRawMultiRe = new RegExp(
        legacyRawPrefix + "\\{[\\s\\S]*?\\};",
      );
      if (legacyRawSingleRe.test(out)) {
        matchedBundleSlot = true;
        out = out.replace(legacyRawSingleRe, () => rawDataReplacement);
      } else if (legacyRawMultiRe.test(out)) {
        matchedBundleSlot = true;
        out = out.replace(legacyRawMultiRe, () => rawDataReplacement);
      }

      // 3. Dual-mode standalone/portal inline bundle: #biocirv-inline-bundle tag
      const inlineBundleTag =
        "<" +
        'script id="biocirv-inline-bundle">window.__BIOCIRV_INLINE_BUNDLE__ = ' +
        safeJson +
        ";<" +
        "/script>";
      const inlineBundleRe = new RegExp(
        "<" +
          "script\\b[^>]*\\bid=[\"']biocirv-inline-bundle[\"'][^>]*>[\\s\\S]*?<" +
          "/script>",
        "i",
      );
      if (inlineBundleRe.test(out)) {
        matchedBundleSlot = true;
        out = out.replace(inlineBundleRe, () => inlineBundleTag);
      }

      // 4. Optional dual-mode default resource global
      const defaultResVarName = "__BIOCIRV_DEFAULT_RESOURCE__";
      const defaultResGlobalRe = new RegExp(
        "window\\." + defaultResVarName + "\\s*=\\s*[^;]+;",
      );
      if (defaultResGlobalRe.test(out)) {
        out = out.replace(
          defaultResGlobalRe,
          () => "window." + defaultResVarName + " = " + safeDefaultRes + ";",
        );
      }

      // 5. Portal-mode HTML (had data-bundle-url and no inline bundle yet): inject before first body script tag or closing body
      if (!matchedBundleSlot) {
        const bodyOpenMatch = new RegExp("<" + "body\\b[^>]*>", "i").exec(out);
        const closeBodyToken = "<" + "/body>";
        const closeBodyIdx = out.toLowerCase().lastIndexOf(closeBodyToken);
        if (bodyOpenMatch) {
          const searchStart = bodyOpenMatch.index + bodyOpenMatch[0].length;
          const bodySlice =
            closeBodyIdx !== -1
              ? out.slice(searchStart, closeBodyIdx)
              : out.slice(searchStart);
          const firstBodyScript = new RegExp("<" + "script\\b", "i").exec(
            bodySlice,
          );
          if (firstBodyScript) {
            const insertAt = searchStart + firstBodyScript.index;
            out =
              out.slice(0, insertAt) +
              inlineBundleTag +
              "\n  " +
              out.slice(insertAt);
          } else if (closeBodyIdx !== -1) {
            out =
              out.slice(0, closeBodyIdx) +
              "  " +
              inlineBundleTag +
              "\n" +
              out.slice(closeBodyIdx);
          } else {
            out = out + "\n" + inlineBundleTag;
          }
        } else if (closeBodyIdx !== -1) {
          out =
            out.slice(0, closeBodyIdx) +
            "  " +
            inlineBundleTag +
            "\n" +
            out.slice(closeBodyIdx);
        } else {
          out = out + "\n" + inlineBundleTag;
        }
      }

      return out;
    }
    window.injectSlicedBundleIntoHtml = injectSlicedBundleIntoHtml;

    function isRelativeAssetUrl(rawUrl) {
      const u = String(rawUrl || "").trim();
      if (!u) return false;
      if (/^(?:https?:|\/\/|data:|blob:|javascript:)/i.test(u)) return false;
      return true;
    }

    async function inlineExternalAssetsForStandaloneSlice(
      rawHtmlStr,
      fetchImpl,
    ) {
      const html = String(rawHtmlStr || "");
      const linkMatches = [];
      const linkRe = new RegExp("<" + "link\\b[^>]*>", "gi");
      let m;
      while ((m = linkRe.exec(html)) !== null) {
        const tag = m[0];
        if (!/\brel\s*=\s*["']stylesheet["']/i.test(tag)) continue;
        const hrefMatch = /\bhref\s*=\s*["']([^"']+)["']/i.exec(tag);
        if (!hrefMatch) continue;
        const href = hrefMatch[1].trim();
        if (!isRelativeAssetUrl(href)) continue;
        linkMatches.push({
          start: m.index,
          end: m.index + tag.length,
          url: href,
          kind: "css",
        });
      }

      const scriptRe = new RegExp(
        "<" +
          "script\\b[^>]*\\bsrc\\s*=\\s*[\"']([^\"']+)[\"'][^>]*>\\s*<" +
          "/script>",
        "gi",
      );
      const scriptMatches = [];
      while ((m = scriptRe.exec(html)) !== null) {
        const src = m[1].trim();
        if (!isRelativeAssetUrl(src)) continue;
        scriptMatches.push({
          start: m.index,
          end: m.index + m[0].length,
          url: src,
          kind: "js",
        });
      }

      const allTargets = linkMatches
        .concat(scriptMatches)
        .sort((a, b) => a.start - b.start);
      if (allTargets.length === 0) {
        return html;
      }

      const fetchFn =
        fetchImpl ||
        (root && typeof root.fetch === "function"
          ? root.fetch.bind(root)
          : typeof fetch === "function"
            ? fetch
            : null);
      if (typeof fetchFn !== "function") {
        return html;
      }

      const closeScriptRe = new RegExp("<" + "/script", "gi");
      const fetchedCache = new Map();
      for (let i = 0; i < allTargets.length; i++) {
        const targetUrl = allTargets[i].url;
        if (!fetchedCache.has(targetUrl)) {
          try {
            const resp = await fetchFn(targetUrl, {
              credentials: "same-origin",
            });
            if (resp && resp.ok) {
              const text = await resp.text();
              fetchedCache.set(targetUrl, text);
            } else {
              fetchedCache.set(targetUrl, null);
            }
          } catch (_err) {
            fetchedCache.set(targetUrl, null);
          }
        }
      }

      let cursor = 0;
      const parts = [];
      for (let i = 0; i < allTargets.length; i++) {
        const item = allTargets[i];
        const assetText = fetchedCache.get(item.url);
        parts.push(html.slice(cursor, item.start));
        if (typeof assetText === "string") {
          if (item.kind === "css") {
            parts.push("<" + "style>\n" + assetText + "\n<" + "/style>");
          } else {
            const safeJs = assetText.replace(closeScriptRe, "<\\/script");
            parts.push("<" + "script>\n" + safeJs + "\n<" + "/script>");
          }
        } else {
          parts.push(html.slice(item.start, item.end));
        }
        cursor = item.end;
      }
      parts.push(html.slice(cursor));
      return parts.join("");
    }
    window.inlineExternalAssetsForStandaloneSlice =
      inlineExternalAssetsForStandaloneSlice;

    function switchCollaboratorSlicePage(targetPageKey) {
      const pagesMap = getBundledSlicePagesMap();
      if (!pagesMap || !pagesMap[targetPageKey]) return false;
      const targetHtml = appendBundledPagesScript(
        pagesMap[targetPageKey],
        pagesMap,
      );
      if (window) {
        window.__BIOCIRV_BUNDLED_SLICE_PAGES__ = pagesMap;
      }
      const doc = resolveDoc();
      if (!doc || typeof doc.open !== "function") return false;
      doc.open();
      doc.write(targetHtml);
      doc.close();
      return true;
    }
    window.switchCollaboratorSlicePage = switchCollaboratorSlicePage;

    function buildSliceFilenameSlug(targetResList) {
      if (!targetResList || targetResList.length === 0) return "all_resources";
      if (targetResList.length === 1) {
        return targetResList[0].replace(/\s+/g, "_").toLowerCase();
      }
      if (targetResList.length <= 3) {
        return targetResList
          .map((r) => r.replace(/\s+/g, "_").toLowerCase())
          .join("__");
      }
      const firstSlug = targetResList[0].replace(/\s+/g, "_").toLowerCase();
      return `${firstSlug}_plus_${targetResList.length - 1}_resources`;
    }
    window.buildSliceFilenameSlug = buildSliceFilenameSlug;

    function downloadSlicedBundleAsCsv(slicedBundle, targetResList, qcSt) {
      const countyMap = slicedBundle.county_lookup || {};
      const fsMap = {};
      (slicedBundle.field_samples || []).forEach((fs) => {
        fsMap[fs.name] = fs;
        const rKey = fs.resource_name || fs.resource;
        if (rKey) fsMap[`${rKey}::${fs.name}`] = fs;
      });
      const psMap = {};
      (slicedBundle.prepared_samples || []).forEach((ps) => {
        psMap[ps.name] = ps;
        const rKey = ps.resource_name || ps.resource;
        if (rKey) psMap[`${rKey}::${ps.name}`] = ps;
      });

      const cols = [
        "resource_name",
        "record_id",
        "analysis_type",
        "prepared_sample",
        "field_sample",
        "collected_date",
        "geoid",
        "county_name",
        "prep_date",
        "exp_date",
        "prep_method",
        "experiment",
        "parameter",
        "value",
        "unit",
        "replicate",
        "pt_method",
        "eh_method",
        "strain",
        "vessel",
        "well_or_block",
        "provider",
        "qc_status",
        "note",
      ];
      const rowsObjs = (slicedBundle.rows || []).map((arr) => {
        const obj = { record_id: String(arr[0]) };
        (slicedBundle.str_cols || []).forEach((col, idx) => {
          const dictArr = (slicedBundle.dicts && slicedBundle.dicts[col]) || [];
          obj[col] = dictArr[arr[idx + 1]] ?? "";
        });
        const sLen = (slicedBundle.str_cols || []).length;
        obj.replicate = arr[sLen + 1] ?? "";
        obj.value = arr[sLen + 2] ?? "";
        obj.exp_date = arr.length > sLen + 3 ? (arr[sLen + 3] ?? "") : "";
        const psMeta =
          psMap[`${obj.resource_name}::${obj.prepared_sample}`] ||
          psMap[obj.prepared_sample] ||
          {};
        const fsName =
          obj.field_sample ||
          psMeta.field_sample_name ||
          psMeta.field_sample ||
          "";
        const fsMeta =
          fsMap[`${obj.resource_name}::${fsName}`] || fsMap[fsName] || {};
        obj.collected_date = fsMeta.collected_at
          ? String(fsMeta.collected_at).slice(0, 10)
          : "";
        obj.geoid = fsMeta.geoid ? String(fsMeta.geoid).trim() : "";
        obj.county_name =
          obj.geoid && countyMap[obj.geoid] ? countyMap[obj.geoid] : "";
        obj.prep_date = psMeta.prep_date
          ? String(psMeta.prep_date).slice(0, 10)
          : obj.exp_date
            ? String(obj.exp_date).slice(0, 10)
            : "";
        return obj;
      });

      const csv = [
        cols.join(","),
        ...rowsObjs.map((r) =>
          cols
            .map((c) => `"${String(r[c] ?? "").replace(/"/g, '""')}"`)
            .join(","),
        ),
      ].join("\n");
      const slug = buildSliceFilenameSlug(targetResList);
      const qcSlug = (qcSt && qcSt.length ? qcSt : ["pass"]).join("_");
      const doc = resolveDoc();
      if (!doc || typeof Blob === "undefined" || typeof URL === "undefined") {
        return csv;
      }
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = doc.createElement("a");
      a.href = url;
      a.download = `${slug}_collaborator_slice_${qcSlug}.csv`;
      doc.body.appendChild(a);
      a.click();
      doc.body.removeChild(a);
      URL.revokeObjectURL(url);
      return csv;
    }
    window.downloadSlicedBundleAsCsv = downloadSlicedBundleAsCsv;

    return {
      buildClientSideSlicedBundle: buildClientSideSlicedBundle,
      getBundledSlicePagesMap: getBundledSlicePagesMap,
      appendBundledPagesScript: appendBundledPagesScript,
      injectSlicedBundleIntoHtml: injectSlicedBundleIntoHtml,
      inlineExternalAssetsForStandaloneSlice:
        inlineExternalAssetsForStandaloneSlice,
      switchCollaboratorSlicePage: switchCollaboratorSlicePage,
      buildSliceFilenameSlug: buildSliceFilenameSlug,
      downloadSlicedBundleAsCsv: downloadSlicedBundleAsCsv,
    };
  },
);
