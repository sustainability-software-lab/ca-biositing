/* BioCirV Core Canonical 6-Part & 4-Part Replicate Group Keys & Outlier Summary Helpers (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.replicateKeys = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.replicateKeys = api;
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

    var canonicalDomainSlug =
      (root && root.canonicalDomainSlug) ||
      (function () {
        if (typeof require === "function") {
          try {
            return require("./domain_defs.js").canonicalDomainSlug;
          } catch (_e) {
            return null;
          }
        }
        return null;
      })() ||
      function (raw) {
        return (
          String(raw || "")
            .trim()
            .toLowerCase() || "unknown"
        );
      };

    function groupContextLabel(obj) {
      if (!obj || typeof obj !== "object") return "unassigned";
      if (
        typeof obj.group_context_label === "string" &&
        obj.group_context_label.trim() !== ""
      ) {
        return obj.group_context_label.trim();
      }
      const domSlug = canonicalDomainSlug(
        obj.analysis_type || obj.domain || "",
      );
      const hasPtKey = Object.prototype.hasOwnProperty.call(obj, "pt_method");
      const hasStrainKey = Object.prototype.hasOwnProperty.call(obj, "strain");
      const prep = String(obj.prep_method || "").trim();
      const ptRaw = String(obj.pt_method || "").trim();
      if (domSlug === "pretreatment") {
        const pt = ptRaw || (!hasPtKey ? prep : "") || "none";
        const eh = String(obj.eh_method || "").trim() || "none";
        return eh && eh !== "none" ? `${pt} · ${eh}` : pt;
      }
      if (domSlug === "fermentation") {
        const fermPt = ptRaw;
        const strain =
          String(obj.strain || "").trim() ||
          (!hasStrainKey ? prep : "") ||
          "no-strain";
        const base =
          fermPt && fermPt !== "none" ? `${fermPt} · ${strain}` : strain;
        const th = obj.time_h;
        if (th !== null && th !== undefined && String(th).trim() !== "") {
          const numTh = Number(th);
          const thFmt = Number.isFinite(numTh)
            ? String(numTh)
            : String(th).trim();
          return `${base} @ ${thFmt}h`;
        }
        return base;
      }
      if (domSlug === "gasification") {
        const v = String(obj.vessel || obj.reactor_type || prep || "").trim();
        if (v && !["none", "n/a", "unassigned"].includes(v.toLowerCase())) {
          return v.toLowerCase().startsWith("reactor:") ? v : `Reactor: ${v}`;
        }
        return "Reactor: Unassigned";
      }
      return prep || "unassigned";
    }

    function computeCanonicalMethodSignature(rowOrGroup) {
      return groupContextLabel(rowOrGroup);
    }
    window.groupContextLabel = groupContextLabel;
    window.computeCanonicalMethodSignature = computeCanonicalMethodSignature;

    function normalizeReplicateGroupKey(
      rawKeyOrResource,
      preparedSample,
      analysisType,
      parameter,
      prepMethod,
      experiment,
    ) {
      if (
        (rawKeyOrResource === null ||
          rawKeyOrResource === undefined ||
          (typeof rawKeyOrResource === "string" &&
            rawKeyOrResource.trim() === "")) &&
        preparedSample === undefined &&
        analysisType === undefined &&
        parameter === undefined &&
        prepMethod === undefined &&
        experiment === undefined
      ) {
        return "";
      }
      if (
        typeof rawKeyOrResource === "string" &&
        rawKeyOrResource.indexOf("::") !== -1 &&
        preparedSample === undefined &&
        analysisType === undefined &&
        parameter === undefined
      ) {
        let s = rawKeyOrResource.trim();
        const isLegacyGrp = s.toLowerCase().indexOf("grp::") === 0;
        if (isLegacyGrp) {
          s = s.slice(5);
        }
        const parts = s.split("::").map((p) =>
          String(p || "")
            .trim()
            .toLowerCase(),
        );
        if (isLegacyGrp && parts.length === 5) {
          // Legacy grp::{resource}::{analysis_type}::{prepared_sample}::{experiment}::{parameter}
          return [
            parts[0],
            parts[2],
            canonicalDomainSlug(parts[1]),
            parts[4],
            "unassigned",
            parts[3],
          ].join("::");
        }
        if (parts.length >= 3) {
          parts[2] = canonicalDomainSlug(parts[2]);
        }
        if (parts.length === 4 || parts.length === 6) {
          return parts.join("::");
        }
        if (parts.length === 5) {
          parts.push("");
          return parts.join("::");
        }
        if (parts.length > 6) {
          return parts.slice(0, 6).join("::");
        }
        return parts.join("::");
      }
      if (rawKeyOrResource && typeof rawKeyOrResource === "object") {
        const obj = rawKeyOrResource;
        if (
          typeof obj.replicate_group_key === "string" &&
          obj.replicate_group_key.indexOf("::") !== -1 &&
          !obj.resource_name &&
          !obj.resource
        ) {
          return normalizeReplicateGroupKey(obj.replicate_group_key);
        }
        const resFallback =
          typeof preparedSample === "string" ? preparedSample : "";
        return [
          String(obj.resource_name || obj.resource || resFallback || "")
            .trim()
            .toLowerCase(),
          String(obj.prepared_sample || obj.prepared_sample_name || "")
            .trim()
            .toLowerCase(),
          canonicalDomainSlug(obj.analysis_type || obj.domain || ""),
          String(obj.parameter_name || obj.parameter || "")
            .trim()
            .toLowerCase(),
          String(groupContextLabel(obj) || "")
            .trim()
            .toLowerCase(),
          String(obj.experiment || obj.experiment_name || "")
            .trim()
            .toLowerCase(),
        ].join("::");
      }
      return [
        String(rawKeyOrResource || "")
          .trim()
          .toLowerCase(),
        String(preparedSample || "")
          .trim()
          .toLowerCase(),
        canonicalDomainSlug(analysisType || ""),
        String(parameter || "")
          .trim()
          .toLowerCase(),
        String(prepMethod || "unassigned")
          .trim()
          .toLowerCase(),
        String(experiment || "")
          .trim()
          .toLowerCase(),
      ].join("::");
    }
    window.normalizeReplicateGroupKey = normalizeReplicateGroupKey;

    function matchesReplicateGroupKey(a, b) {
      if (!a || !b) return false;
      const na = normalizeReplicateGroupKey(String(a));
      const nb = normalizeReplicateGroupKey(String(b));
      if (!na || !nb) return false;
      if (na === nb) return true;
      const pa = na.split("::");
      const pb = nb.split("::");
      if (pa.length >= 4 && pb.length >= 4) {
        const samePrefix =
          pa.slice(0, 4).join("::") === pb.slice(0, 4).join("::");
        if (!samePrefix) return false;
        if (pa.length === 4 || pb.length === 4) return true;
        if (
          (pa[4] === "unassigned" || pb[4] === "unassigned") &&
          pa[5] === pb[5]
        ) {
          return true;
        }
      }
      return false;
    }
    window.matchesReplicateGroupKey = matchesReplicateGroupKey;

    function computeMedianNumeric(vals) {
      const clean = (vals || [])
        .filter((v) => typeof v === "number" && Number.isFinite(v))
        .slice()
        .sort((a, b) => a - b);
      if (!clean.length) return null;
      const mid = Math.floor(clean.length / 2);
      return clean.length % 2 === 1
        ? clean[mid]
        : (clean[mid - 1] + clean[mid]) / 2.0;
    }
    window.computeMedianNumeric = computeMedianNumeric;

    function getOutlierSummary(insOrOut) {
      const out =
        insOrOut && insOrOut.outlier_screening
          ? insOrOut.outlier_screening
          : insOrOut || {};
      const s =
        out && out.summary && typeof out.summary === "object"
          ? out.summary
          : out;
      const firstNum = (...cands) => {
        for (const c of cands) {
          if (typeof c === "number" && Number.isFinite(c)) return c;
        }
        return null;
      };
      const allGroups = [];
      const allParams = [];
      if (out && out.by_tab && typeof out.by_tab === "object") {
        Object.values(out.by_tab).forEach((t) => {
          const grps = (t && (t.replicate_groups || t.groups)) || [];
          if (Array.isArray(grps)) allGroups.push(...grps);
          const prms = (t && (t.param_rsd_table || t.parameters)) || [];
          if (Array.isArray(prms)) allParams.push(...prms);
        });
      }
      const multiRepGroups = allGroups.filter(
        (g) =>
          g &&
          (g.n || 0) >= 2 &&
          typeof g.rsd_within_pct === "number" &&
          Number.isFinite(g.rsd_within_pct),
      );
      const flaggedActive =
        firstNum(
          s && s.flagged_active,
          s && s.flagged_active_groups,
          s && s.flagged_replicate_groups,
          out && out.flagged_active,
          out && out.flagged_active_groups,
          out && out.flagged_replicate_groups,
        ) ??
        (allGroups.length
          ? allGroups.filter((g) =>
              Boolean(g && (g.active_flagged ?? g.flagged_active)),
            ).length
          : 0);
      const flaggedRaw =
        firstNum(
          s && s.flagged_raw,
          s && s.flagged_raw_groups,
          out && out.flagged_raw,
          out && out.flagged_raw_groups,
        ) ??
        (allGroups.length
          ? allGroups.filter((g) => Boolean(g && g.raw_flagged)).length
          : 0);
      const suppressedTrace =
        firstNum(
          s && s.suppressed_trace,
          s && s.suppressed_low_abundance_groups,
          s && s.suppressed_below_cutoff_groups,
          out && out.suppressed_trace,
          out && out.suppressed_low_abundance_groups,
          out && out.suppressed_below_cutoff_groups,
        ) ?? Math.max(0, flaggedRaw - flaggedActive);
      const totalGroups =
        firstNum(
          s && s.total_groups,
          s && s.total_replicate_groups,
          out && out.total_groups,
          out && out.total_replicate_groups,
        ) ?? allGroups.length;
      const rsdDefinedGroups =
        firstNum(
          s && s.rsd_defined_groups,
          s && s.multi_rep_groups,
          out && out.rsd_defined_groups,
        ) ?? multiRepGroups.length;
      const withinRsdMedian =
        firstNum(
          s && s.overall_within_rsd_median,
          s && s.within_rsd_median,
          s && s.median_within_rsd_pct,
          out && out.overall_within_rsd_median,
          out && out.within_rsd_median,
          out && out.median_within_rsd_pct,
        ) ?? computeMedianNumeric(multiRepGroups.map((g) => g.rsd_within_pct));
      const withinSdMedian =
        firstNum(
          s && s.overall_within_sd_median,
          s && s.within_sd_median,
          out && out.overall_within_sd_median,
          out && out.within_sd_median,
        ) ??
        computeMedianNumeric(
          multiRepGroups.map((g) =>
            typeof g.within_sd === "number" ? g.within_sd : g.sd,
          ),
        );
      const betweenRsdMedian =
        firstNum(
          s && s.overall_between_rsd_median,
          s && s.between_rsd_median,
          s && s.median_between_rsd_pct,
          out && out.overall_between_rsd_median,
          out && out.between_rsd_median,
          out && out.median_between_rsd_pct,
        ) ??
        computeMedianNumeric(
          (allParams.length ? allParams : multiRepGroups).map((x) =>
            typeof x.between_rsd_pct === "number"
              ? x.between_rsd_pct
              : x.rsd_between_pct,
          ),
        );
      const betweenSdMedian =
        firstNum(
          s && s.overall_between_sd_median,
          s && s.between_sd_median,
          out && out.overall_between_sd_median,
          out && out.between_sd_median,
        ) ??
        computeMedianNumeric(
          (allParams.length ? allParams : multiRepGroups).map((x) =>
            typeof x.between_sd === "number" ? x.between_sd : x.pooled_sd,
          ),
        );
      const dixonActive =
        firstNum(
          s && s.dixon_flagged,
          s && s.dixon_active,
          s && s.dixon_q_groups_active,
          out && out.dixon_flagged,
          out && out.dixon_active,
          out && out.dixon_q_groups_active,
        ) ??
        allGroups.filter((g) => Boolean(g && g.raw_dixon && !g.below_cutoff))
          .length;
      const dixonRaw =
        firstNum(
          s && s.dixon_raw,
          s && s.dixon_q_groups_raw,
          out && out.dixon_raw,
          out && out.dixon_q_groups_raw,
        ) ?? allGroups.filter((g) => Boolean(g && g.raw_dixon)).length;
      return {
        flaggedActive,
        flaggedRaw,
        suppressedTrace,
        totalGroups,
        rsdDefinedGroups,
        withinRsdMedian,
        withinSdMedian,
        betweenRsdMedian,
        betweenSdMedian,
        dixonActive,
        dixonRaw,
      };
    }
    window.getOutlierSummary = getOutlierSummary;

    return {
      groupContextLabel: groupContextLabel,
      computeCanonicalMethodSignature: computeCanonicalMethodSignature,
      normalizeReplicateGroupKey: normalizeReplicateGroupKey,
      matchesReplicateGroupKey: matchesReplicateGroupKey,
      computeMedianNumeric: computeMedianNumeric,
      getOutlierSummary: getOutlierSummary,
    };
  },
);
