/* BioCirV Core Module: Stage 1 Public Release (biocirv_public) Row Eligibility Evaluator (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.publicReleaseFilter = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.publicReleaseFilter = api;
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
  function () {
    "use strict";

    var DEFAULT_PUBLIC_RELEASE_CONFIG = {
      schema: "biocirv_public",
      views: ["mv_analytical_summary", "mv_resources", "mv_parameters"],
      allowed_analysis_types: ["proximate", "compositional", "icp"],
      allowed_resources: null,
      excluded_resources: [],
      excluded_providers: [],
      excluded_experiments: [],
      icp_max_ppm: 500000,
      proximate_sum_min: 95,
      proximate_sum_max: 105,
      compositional_sum_min: 40,
      compositional_sum_max: 105,
      max_replicate_rsd_percent: 20.0,
      rsd_zero_mean_epsilon: 1e-12,
      rsd_trace_floor_ppm: 100.0,
      rsd_ppm_units: ["ppm", "mg/kg", "ug/g", "\u00b5g/g"],
      proximate_root_parameters: ["moisture", "total solids"],
      proximate_furnace_parameters: [
        "ash",
        "ash solids",
        "volatile solids",
        "fixed carbon",
      ],
      compositional_glucan_parameters: ["glucan", "glucose"],
      compositional_xylan_parameters: ["xylan", "xylose"],
      zenodo_concept_doi: "10.5281/zenodo.25077528",
    };

    function normalizePublicAnalysisType(rawTypeOrDomain) {
      var low = String(rawTypeOrDomain || "")
        .trim()
        .toLowerCase();
      if (
        low === "proximate" ||
        low === "proximate analysis" ||
        low === "proximate_analysis" ||
        low === "proximate_record"
      ) {
        return "proximate";
      }
      if (
        low === "compositional" ||
        low === "compositional analysis" ||
        low === "compositional_analysis" ||
        low === "compositional_record"
      ) {
        return "compositional";
      }
      if (
        low === "icp" ||
        low === "icp analysis" ||
        low === "icp_analysis" ||
        low === "icp_record" ||
        low === "icp elemental analysis" ||
        low === "icp-oes / icp-ms" ||
        low === "icp-oes" ||
        low === "icp-ms"
      ) {
        return "icp";
      }
      return low;
    }

    function normalizePublicParameterName(rawParam) {
      var low = String(rawParam || "")
        .trim()
        .toLowerCase();
      if (low === "lignin+" || low === "lignin +") {
        return "lignin";
      }
      return low;
    }

    function toLowerSet(items) {
      var s = new Set();
      if (!Array.isArray(items)) return s;
      for (var i = 0; i < items.length; i++) {
        s.add(
          String(items[i] == null ? "" : items[i])
            .trim()
            .toLowerCase(),
        );
      }
      return s;
    }

    function mergePublicReleaseConfig(rawConfig) {
      var merged = Object.assign({}, DEFAULT_PUBLIC_RELEASE_CONFIG);
      if (rawConfig && typeof rawConfig === "object") {
        var keys = Object.keys(rawConfig);
        for (var i = 0; i < keys.length; i++) {
          var k = keys[i];
          if (rawConfig[k] !== undefined && rawConfig[k] !== null) {
            merged[k] = rawConfig[k];
          }
        }
      }
      return merged;
    }

    function computeAverage(vals) {
      if (!vals || vals.length === 0) return null;
      var sum = 0;
      for (var i = 0; i < vals.length; i++) {
        sum += vals[i];
      }
      return sum / vals.length;
    }

    function computeSampleStddev(vals, mean) {
      if (!vals || vals.length < 2) return null;
      var sq = 0;
      for (var i = 0; i < vals.length; i++) {
        var diff = vals[i] - mean;
        sq += diff * diff;
      }
      return Math.sqrt(sq / (vals.length - 1));
    }

    function evaluatePublicReleaseMembership(rows, rawConfig) {
      var cfg = mergePublicReleaseConfig(rawConfig);
      var allowedTypes = toLowerSet(cfg.allowed_analysis_types);
      var hasResourceAllowlist = Array.isArray(cfg.allowed_resources);
      var allowedResources = toLowerSet(cfg.allowed_resources);
      var excludedResources = toLowerSet(cfg.excluded_resources);
      var excludedProviders = toLowerSet(cfg.excluded_providers);
      var excludedExperiments = toLowerSet(cfg.excluded_experiments);
      var ppmUnits = toLowerSet(cfg.rsd_ppm_units);
      var proxRootParams = toLowerSet(cfg.proximate_root_parameters);
      var proxFurnaceParams = toLowerSet(cfg.proximate_furnace_parameters);
      var compGlucanParams = toLowerSet(cfg.compositional_glucan_parameters);
      var compXylanParams = toLowerSet(cfg.compositional_xylan_parameters);

      var icpMaxPpm = Number(cfg.icp_max_ppm);
      var proxMin = Number(cfg.proximate_sum_min);
      var proxMax = Number(cfg.proximate_sum_max);
      var compMin = Number(cfg.compositional_sum_min);
      var compMax = Number(cfg.compositional_sum_max);
      var maxRsdPct = Number(cfg.max_replicate_rsd_percent);
      var zeroMeanEps = Number(cfg.rsd_zero_mean_epsilon);
      var traceFloorPpm = Number(cfg.rsd_trace_floor_ppm);

      var list = Array.isArray(rows) ? rows : [];

      // Pass 1: Row-level base filters matching biocirv_public._base_observations._obs_base
      var baseEntries = [];
      for (var i = 0; i < list.length; i++) {
        var r = list[i];
        if (!r || typeof r !== "object") continue;

        var aType = normalizePublicAnalysisType(r.domain || r.analysis_type);
        if (!allowedTypes.has(aType)) continue;

        var rawParam = String(
          r.raw_parameter || r.parameter || r.analysis_param || "",
        ).trim();
        if (!rawParam || rawParam === "(metadata only)") continue;

        if (r.value === null || r.value === undefined || r.value === "") {
          continue;
        }
        var numVal = Number(r.value);
        if (!Number.isFinite(numVal)) continue;

        var resNorm = String(r.resource_name || "")
          .trim()
          .toLowerCase();
        if (!resNorm || resNorm === "unassigned") continue;
        if (excludedResources.has(resNorm)) continue;
        if (hasResourceAllowlist && !allowedResources.has(resNorm)) continue;

        var provNorm = String(r.provider || r.provider_code || "")
          .trim()
          .toLowerCase();
        if (provNorm && excludedProviders.has(provNorm)) continue;

        var expNorm = String(r.experiment || r.experiment_name || "")
          .trim()
          .toLowerCase();
        if (
          expNorm &&
          expNorm !== "unassigned" &&
          excludedExperiments.has(expNorm)
        ) {
          continue;
        }
        var expKey = expNorm && expNorm !== "unassigned" ? expNorm : "";

        var qcNorm = String(r.qc_status || r.qc_pass || "")
          .trim()
          .toLowerCase();
        if (qcNorm !== "pass") continue;

        var rawUnitVal =
          r.raw_unit !== undefined ? r.raw_unit : r.unit || r.unit_name || "";
        var unitNorm = String(rawUnitVal == null ? "" : rawUnitVal)
          .trim()
          .toLowerCase();
        if (aType === "icp") {
          if (unitNorm !== "ppm") continue;
          if (Number.isFinite(icpMaxPpm) && numVal > icpMaxPpm) continue;
        }

        var prepNorm = String(r.prepared_sample_name || r.prepared_sample || "")
          .trim()
          .toLowerCase();
        var prepKey = prepNorm && prepNorm !== "unassigned" ? prepNorm : "";
        var paramNorm = normalizePublicParameterName(rawParam);

        baseEntries.push({
          idx: i,
          aType: aType,
          resNorm: resNorm,
          expKey: expKey,
          prepKey: prepKey,
          paramNorm: paramNorm,
          unitNorm: unitNorm,
          value: numVal,
        });
      }

      // Pass 2: Sum constraints grouped by (resource_name, experiment, analysis_type)
      // Matches get_sum_constraints_subquery in data_portal_views/common.py
      var sumBuckets = new Map();
      for (var s = 0; s < baseEntries.length; s++) {
        var e = baseEntries[s];
        if (e.aType !== "proximate" && e.aType !== "compositional") continue;
        var sumKey = e.resNorm + "||" + e.expKey + "||" + e.aType;
        var bucket = sumBuckets.get(sumKey);
        if (!bucket) {
          bucket = {
            moisture: [],
            ashSolids: [],
            volatileSolids: [],
            fixedCarbon: [],
            glucan: [],
            xylan: [],
            lignin: [],
          };
          sumBuckets.set(sumKey, bucket);
        }
        var sumParam = e.paramNorm === "ash" ? "ash solids" : e.paramNorm;
        if (sumParam === "moisture") bucket.moisture.push(e.value);
        else if (sumParam === "ash solids") bucket.ashSolids.push(e.value);
        else if (sumParam === "volatile solids")
          bucket.volatileSolids.push(e.value);
        else if (sumParam === "fixed carbon") bucket.fixedCarbon.push(e.value);
        else if (sumParam === "glucan") bucket.glucan.push(e.value);
        else if (sumParam === "xylan") bucket.xylan.push(e.value);
        else if (sumParam === "lignin") bucket.lignin.push(e.value);
      }

      var sumPassMap = new Map();
      sumBuckets.forEach(function (b, sumKey) {
        var avgMoist = computeAverage(b.moisture);
        var avgAsh = computeAverage(b.ashSolids);
        var avgVol = computeAverage(b.volatileSolids);
        var avgFc = computeAverage(b.fixedCarbon);
        var volTerm =
          avgVol !== null ? avgVol : 100 - (avgFc !== null ? avgFc : 0);
        var proxSum =
          (avgMoist !== null ? avgMoist : 0) +
          (avgAsh !== null ? avgAsh : 0) +
          volTerm;

        var avgGlucan = computeAverage(b.glucan);
        var avgXylan = computeAverage(b.xylan);
        var avgLignin = computeAverage(b.lignin);
        var compSum =
          (avgGlucan !== null ? avgGlucan : 0) +
          (avgXylan !== null ? avgXylan : 0) +
          (avgLignin !== null ? avgLignin : 0);

        sumPassMap.set(sumKey, {
          proximateOk:
            proxSum === 0 || (proxSum >= proxMin && proxSum <= proxMax),
          compositionalOk:
            compSum === 0 || (compSum >= compMin && compSum <= compMax),
        });
      });

      // Pass 3: Replicate-set RSD + linked-parameter panel cascades
      // Matches get_replicate_rsd_stats_subquery + get_linked_parameter_rsd_cascade_subquery
      var rsdGroups = new Map();
      for (var g = 0; g < baseEntries.length; g++) {
        var ge = baseEntries[g];
        var rsdKey =
          ge.resNorm +
          "||" +
          ge.prepKey +
          "||" +
          ge.expKey +
          "||" +
          ge.aType +
          "||" +
          ge.paramNorm +
          "||" +
          ge.unitNorm;
        var grp = rsdGroups.get(rsdKey);
        if (!grp) {
          grp = {
            panelKey:
              ge.resNorm +
              "||" +
              ge.prepKey +
              "||" +
              ge.expKey +
              "||" +
              ge.aType,
            aType: ge.aType,
            paramNorm: ge.paramNorm,
            unitNorm: ge.unitNorm,
            values: [],
          };
          rsdGroups.set(rsdKey, grp);
        }
        grp.values.push(ge.value);
      }

      var rsdFailMap = new Map();
      var panelCascadeMap = new Map();
      rsdGroups.forEach(function (grp, rsdKey) {
        var rsdFail = 0;
        if (grp.values.length >= 2) {
          var mean = computeAverage(grp.values);
          var absMean = mean !== null ? Math.abs(mean) : 0;
          var std =
            mean !== null ? computeSampleStddev(grp.values, mean) : null;
          if (std !== null && absMean > zeroMeanEps) {
            var isTraceExempt =
              grp.aType === "icp" &&
              ppmUnits.has(grp.unitNorm) &&
              absMean < traceFloorPpm;
            if (!isTraceExempt) {
              var rsdPct = (std / absMean) * 100.0;
              if (rsdPct > maxRsdPct) {
                rsdFail = 1;
              }
            }
          }
        }
        rsdFailMap.set(rsdKey, rsdFail);

        if (rsdFail === 1) {
          var cascade = panelCascadeMap.get(grp.panelKey);
          if (!cascade) {
            cascade = {
              proxRootFail: false,
              proxFurnaceFail: false,
              compGlucanFail: false,
              compXylanFail: false,
            };
            panelCascadeMap.set(grp.panelKey, cascade);
          }
          if (grp.aType === "proximate") {
            if (proxRootParams.has(grp.paramNorm)) cascade.proxRootFail = true;
            if (proxFurnaceParams.has(grp.paramNorm))
              cascade.proxFurnaceFail = true;
          } else if (grp.aType === "compositional") {
            if (compGlucanParams.has(grp.paramNorm))
              cascade.compGlucanFail = true;
            if (compXylanParams.has(grp.paramNorm))
              cascade.compXylanFail = true;
          }
        }
      });

      // Final Pass: Combine sum checks + replicate RSD + linked-parameter cascade
      var includedIndices = new Set();
      var byDomain = { proximate: 0, compositional: 0, icp: 0 };
      var byResource = {};

      for (var k = 0; k < baseEntries.length; k++) {
        var item = baseEntries[k];
        var itemRsdKey =
          item.resNorm +
          "||" +
          item.prepKey +
          "||" +
          item.expKey +
          "||" +
          item.aType +
          "||" +
          item.paramNorm +
          "||" +
          item.unitNorm;
        if (rsdFailMap.get(itemRsdKey) === 1) continue;

        var itemPanelKey =
          item.resNorm +
          "||" +
          item.prepKey +
          "||" +
          item.expKey +
          "||" +
          item.aType;
        var panelFail = panelCascadeMap.get(itemPanelKey);
        if (panelFail) {
          if (item.aType === "proximate") {
            if (panelFail.proxRootFail) continue;
            if (
              panelFail.proxFurnaceFail &&
              proxFurnaceParams.has(item.paramNorm)
            ) {
              continue;
            }
          } else if (item.aType === "compositional") {
            if (
              panelFail.compGlucanFail &&
              compGlucanParams.has(item.paramNorm)
            ) {
              continue;
            }
            if (
              panelFail.compXylanFail &&
              compXylanParams.has(item.paramNorm)
            ) {
              continue;
            }
          }
        }

        if (item.aType === "proximate" || item.aType === "compositional") {
          var itemSumKey =
            item.resNorm + "||" + item.expKey + "||" + item.aType;
          var sumOk = sumPassMap.get(itemSumKey);
          if (item.aType === "proximate" && sumOk && !sumOk.proximateOk) {
            continue;
          }
          if (
            item.aType === "compositional" &&
            sumOk &&
            !sumOk.compositionalOk
          ) {
            continue;
          }
        }

        includedIndices.add(item.idx);
        byDomain[item.aType] = (byDomain[item.aType] || 0) + 1;
        byResource[item.resNorm] = (byResource[item.resNorm] || 0) + 1;
      }

      return {
        includedIndices: includedIndices,
        includedCount: includedIndices.size,
        byDomain: byDomain,
        byResource: byResource,
        config: cfg,
      };
    }

    function annotatePublicReleaseRows(rows, rawConfig) {
      var res = evaluatePublicReleaseMembership(rows, rawConfig);
      var list = Array.isArray(rows) ? rows : [];
      for (var i = 0; i < list.length; i++) {
        if (list[i] && typeof list[i] === "object") {
          list[i].in_biocirv_public = res.includedIndices.has(i);
        }
      }
      return res;
    }

    return {
      DEFAULT_PUBLIC_RELEASE_CONFIG: DEFAULT_PUBLIC_RELEASE_CONFIG,
      normalizePublicAnalysisType: normalizePublicAnalysisType,
      normalizePublicParameterName: normalizePublicParameterName,
      evaluatePublicReleaseMembership: evaluatePublicReleaseMembership,
      annotatePublicReleaseRows: annotatePublicReleaseRows,
    };
  },
);
