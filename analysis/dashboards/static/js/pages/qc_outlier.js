/* Page 2 Controller: Statistical Replicate Precision, Candidate Outlier Screening & Lab Notes Audit */

let activeBundle =
  typeof BUNDLE !== "undefined" && BUNDLE
    ? BUNDLE
    : typeof readInlineDashboardBundle === "function"
      ? readInlineDashboardBundle()
      : window.__BIOCIRV_INLINE_BUNDLE__ || window.__BIOCIRV_DATA__ || null;

let activeDefaultResource =
  typeof DEFAULT_RESOURCE !== "undefined" && DEFAULT_RESOURCE !== null
    ? String(DEFAULT_RESOURCE)
    : String(window.__BIOCIRV_DEFAULT_RESOURCE__ || "");

const CHAR_PAGE_FILENAME =
  (document.body &&
    document.body.dataset &&
    document.body.dataset.charPageFilename) ||
  (document.body &&
    typeof document.body.getAttribute === "function" &&
    document.body.getAttribute("data-char-page-filename")) ||
  "resource_analysis_dashboard.html";

function getActiveBundle() {
  if (typeof BUNDLE !== "undefined" && BUNDLE) {
    return BUNDLE;
  }
  return activeBundle || window.BUNDLE || window.__BIOCIRV_DATA__ || {};
}

const ELEM_NAMES = {
  K: "Potassium (K)",
  Ca: "Calcium (Ca)",
  Na: "Sodium (Na)",
  S: "Sulfur (S)",
  Mg: "Magnesium (Mg)",
  P: "Phosphorus (P)",
  Fe: "Iron (Fe)",
  Al: "Aluminum (Al)",
  Si: "Silicon (Si)",
  Mn: "Manganese (Mn)",
  Zn: "Zinc (Zn)",
  Cu: "Copper (Cu)",
  B: "Boron (B)",
  Ti: "Titanium (Ti)",
  Sr: "Strontium (Sr)",
  Ba: "Barium (Ba)",
  Rb: "Rubidium (Rb)",
  Zr: "Zirconium (Zr)",
  Cr: "Chromium (Cr)",
  Ni: "Nickel (Ni)",
  Pb: "Lead (Pb)",
  As: "Arsenic (As)",
  Co: "Cobalt (Co)",
  Mo: "Molybdenum (Mo)",
  Cd: "Cadmium (Cd)",
  Se: "Selenium (Se)",
  Sb: "Antimony (Sb)",
  Sn: "Tin (Sn)",
  V: "Vanadium (V)",
  W: "Tungsten (W)",
  Ag: "Silver (Ag)",
  Hg: "Mercury (Hg)",
  Bi: "Bismuth (Bi)",
  Th: "Thorium (Th)",
  U: "Uranium (U)",
  Y: "Yttrium (Y)",
  La: "Lanthanum (La)",
  Ce: "Cerium (Ce)",
  Pr: "Praseodymium (Pr)",
  Nd: "Neodymium (Nd)",
  Nb: "Niobium (Nb)",
  Cl: "Chlorine (Cl)",
};

const DOMAIN_LABELS = {
  all: "All",
  proximate: "Proximate",
  calorimetry: "Calorimetry",
  compositional: "Compositional",
  ultimate: "Ultimate",
  xrd: "XRD",
  icp: "ICP",
  xrf: "XRF",
  pretreatment: "Pretreatment",
  fermentation: "Fermentation",
  gasification: "Gasification",
};

const DECISION_OPTIONS = [
  {
    value: "pending",
    label: "⏳ Pending Review",
    badgeClass:
      "bg-[var(--background)] text-[var(--muted-foreground)] border border-[var(--border)]",
  },
  {
    value: "keep",
    label: "✅ Keep / Valid Variance",
    badgeClass: "badge-pass",
  },
  {
    value: "exclude_qc_fail",
    label: "🚫 Exclude (Set qc_pass=fail)",
    badgeClass: "badge-fail",
  },
  {
    value: "re_assay",
    label: "🔁 Flag for Re-Assay",
    badgeClass: "badge-warn",
  },
  {
    value: "trace_ignore",
    label: "⚠️ Low-Abundance / Ignore",
    badgeClass: "badge-info",
  },
];

const QUICK_RATIONALE_CHIPS = [
  "Replicate outlier",
  "High assay scatter",
  "Trace detection noise",
  "Oven-dried protocol",
  "Valid biological spread",
];

let COUNTY_LOOKUP = {};
function normSampleKey(val) {
  return String(val || "")
    .trim()
    .toLowerCase();
}
const FS_LOOKUP = {};
const PS_LOOKUP = {};
let ALL_RECORDS = [];
let RECORDS_BY_RESOURCE = {};
let ACTIVE_RESOURCES = [];

const STORAGE_KEY_DECISIONS = "biocirv_qc_decisions_v1";
function loadDecisionsStore() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY_DECISIONS);
    return raw ? JSON.parse(raw) : {};
  } catch (_) {
    return {};
  }
}
function saveDecisionsStore(store) {
  try {
    localStorage.setItem(STORAGE_KEY_DECISIONS, JSON.stringify(store));
  } catch (_) {}
}
let DECISIONS_STORE = loadDecisionsStore();

const urlParams = new URLSearchParams(
  (window.location && window.location.search) || "",
);
const rawDomainParam =
  urlParams.get("domain") || urlParams.get("type") || "all";
const initialDomainParam =
  rawDomainParam === "all" ? "all" : normalizeDomainKey(rawDomainParam);
const initialSubtabParam = urlParams.get("subtab") || "outliers";
const initialPortalQcParam = urlParams.get("portal_qc") || "qc_pass";

const state = {
  resource: "",
  domain: DOMAIN_LABELS[initialDomainParam] ? initialDomainParam : "all",
  subtab: ["outliers", "rsd", "notes", "explorer", "review_queue"].includes(
    initialSubtabParam,
  )
    ? initialSubtabParam
    : "outliers",
  portalQcMode: ["all", "portal_compliant", "qc_pass", "qc_fail"].includes(
    initialPortalQcParam,
  )
    ? initialPortalQcParam
    : "qc_pass",
  prepared_sample: "all",
  experiment: "all",
  date_type: "any",
  from_date: "",
  to_date: "",
  suppressTraceFlags: true,
  outlierFilterMode: urlParams.get("flag") || "flagged",
  explorerFlagFilter: "all",
  search: urlParams.get("q") || "",
  showDecisionQueueTable: false,
  queueStatusFilter: "all",
  queueScopeFilter: "all",
  queueAssigneeFilter: "all",
  queueAssigneeEmail: "",
  queueResourceScope: "all",
  anonymizeAnalyst: false,
};
Object.defineProperties(state, {
  selectedResource: {
    get() {
      return this.resource;
    },
    set(v) {
      this.resource = v;
    },
  },
  selectedDomain: {
    get() {
      return this.domain;
    },
    set(v) {
      this.domain = v;
    },
  },
  activeSubtab: {
    get() {
      return this.subtab;
    },
    set(v) {
      this.subtab = v;
    },
  },
  outliersFilter: {
    get() {
      return this.outlierFilterMode;
    },
    set(v) {
      this.outlierFilterMode = v;
    },
  },
  outliersSearch: {
    get() {
      return this.search;
    },
    set(v) {
      this.search = v;
    },
  },
  blindMode: {
    get() {
      return this.anonymizeAnalyst;
    },
    set(v) {
      this.anonymizeAnalyst = Boolean(v);
    },
  },
});
window.state = state;

function hydratePage2Bundle(bundleInput) {
  const b = bundleInput && typeof bundleInput === "object" ? bundleInput : {};
  activeBundle = b;
  window.BUNDLE = b;
  window.__BIOCIRV_DATA__ = b;
  if (typeof globalThis !== "undefined") {
    globalThis.BUNDLE = b;
    globalThis.state = state;
  }

  COUNTY_LOOKUP = b.county_lookup || b.ca_counties || {};
  Object.keys(FS_LOOKUP).forEach((k) => delete FS_LOOKUP[k]);
  (b.field_samples || []).forEach((fs) => {
    if (!fs || !fs.name) return;
    FS_LOOKUP[`${fs.resource_name}::${fs.name}`] = fs;
    FS_LOOKUP[`${normSampleKey(fs.resource_name)}::${normSampleKey(fs.name)}`] =
      fs;
    if (!FS_LOOKUP[fs.name]) FS_LOOKUP[fs.name] = fs;
    const nk = normSampleKey(fs.name);
    if (nk && !FS_LOOKUP[nk]) FS_LOOKUP[nk] = fs;
  });

  Object.keys(PS_LOOKUP).forEach((k) => delete PS_LOOKUP[k]);
  (b.prepared_samples || []).forEach((ps) => {
    if (!ps || !ps.name) return;
    PS_LOOKUP[`${ps.resource_name}::${ps.name}`] = ps;
    PS_LOOKUP[`${normSampleKey(ps.resource_name)}::${normSampleKey(ps.name)}`] =
      ps;
    if (!PS_LOOKUP[ps.name]) PS_LOOKUP[ps.name] = ps;
    const nk = normSampleKey(ps.name);
    if (nk && !PS_LOOKUP[nk]) PS_LOOKUP[nk] = ps;
  });

  const strCols = Array.isArray(b.str_cols) ? b.str_cols : [];
  const dicts = b.dicts && typeof b.dicts === "object" ? b.dicts : {};
  const rawRows = Array.isArray(b.rows) ? b.rows : [];

  ALL_RECORDS = rawRows.map((arr) => {
    const obj = { record_id: String(arr[0]) };
    strCols.forEach((col, idx) => {
      const colDict = dicts[col] || [];
      obj[col] = colDict[arr[idx + 1]];
    });
    obj.replicate = arr[strCols.length + 1];
    obj.value = arr[strCols.length + 2];
    obj.exp_date =
      arr.length > strCols.length + 3 ? arr[strCols.length + 3] : "";
    obj.time_h =
      arr.length > strCols.length + 4 ? arr[strCols.length + 4] : null;
    if (
      (obj.analysis_type === "ICP Elemental Analysis" ||
        obj.analysis_type === "XRF Elemental Analysis") &&
      obj.parameter &&
      obj.parameter !== "(metadata only)"
    ) {
      obj.parameter =
        obj.parameter.charAt(0).toUpperCase() +
        obj.parameter.slice(1).toLowerCase();
    }
    const fsMeta =
      FS_LOOKUP[`${obj.resource_name}::${obj.field_sample}`] ||
      FS_LOOKUP[
        `${normSampleKey(obj.resource_name)}::${normSampleKey(obj.field_sample)}`
      ] ||
      FS_LOOKUP[obj.field_sample] ||
      FS_LOOKUP[normSampleKey(obj.field_sample)] ||
      null;
    const psMeta =
      PS_LOOKUP[`${obj.resource_name}::${obj.prepared_sample}`] ||
      PS_LOOKUP[
        `${normSampleKey(obj.resource_name)}::${normSampleKey(obj.prepared_sample)}`
      ] ||
      PS_LOOKUP[obj.prepared_sample] ||
      PS_LOOKUP[normSampleKey(obj.prepared_sample)] ||
      null;
    obj.collected_date =
      fsMeta && fsMeta.collected_at ? fsMeta.collected_at : "";
    obj.geoid = fsMeta && fsMeta.geoid ? String(fsMeta.geoid) : "";
    obj.county_name =
      obj.geoid && COUNTY_LOOKUP[obj.geoid] ? COUNTY_LOOKUP[obj.geoid] : "";
    obj.prep_date = psMeta && psMeta.prep_date ? psMeta.prep_date : "";
    const ins = b.insights && b.insights[obj.resource_name];
    obj.portal_excluded = Boolean(ins && ins.portal_excluded);
    obj.portal_compliant = obj.qc_status === "pass" && !obj.portal_excluded;
    return obj;
  });

  RECORDS_BY_RESOURCE = {};
  ALL_RECORDS.forEach((r) => {
    if (!r.resource_name) return;
    if (!RECORDS_BY_RESOURCE[r.resource_name])
      RECORDS_BY_RESOURCE[r.resource_name] = [];
    RECORDS_BY_RESOURCE[r.resource_name].push(r);
  });

  if (
    b.collaborator_slice_mode ||
    (b.slice_resources && b.slice_resources.length > 0)
  ) {
    const sliceResCandidates = [].concat(
      dicts.resource_name ? dicts.resource_name : [],
      b.slice_resources || [],
    );
    const knownByLower = {};
    Object.keys(RECORDS_BY_RESOURCE).forEach((k) => {
      knownByLower[k.trim().toLowerCase()] = k;
    });
    sliceResCandidates.forEach((sr) => {
      const s = String(sr || "").trim();
      if (!s) return;
      const low = s.toLowerCase();
      const canon = knownByLower[low] || s;
      if (!RECORDS_BY_RESOURCE[canon]) RECORDS_BY_RESOURCE[canon] = [];
      knownByLower[low] = canon;
    });
  }

  ACTIVE_RESOURCES = Object.keys(RECORDS_BY_RESOURCE).sort(
    (x, y) => RECORDS_BY_RESOURCE[y].length - RECORDS_BY_RESOURCE[x].length,
  );

  const fallbackRes =
    activeDefaultResource ||
    b.single_resource ||
    (Array.isArray(b.slice_resources) && b.slice_resources[0]) ||
    (Array.isArray(dicts.resource_name) && dicts.resource_name[0]) ||
    ACTIVE_RESOURCES[0] ||
    "";
  activeDefaultResource = String(fallbackRes || "").toLowerCase();

  const initialResParam = (
    urlParams.get("resource") || activeDefaultResource
  ).toLowerCase();
  state.resource =
    ACTIVE_RESOURCES.find((r) => r.toLowerCase() === initialResParam) ||
    ACTIVE_RESOURCES[0] ||
    "";
  state.date_type =
    b.slice_date_type ||
    (b.slice_filters && b.slice_filters.date_type) ||
    state.date_type ||
    "any";
  state.from_date =
    b.slice_from_date ||
    (b.slice_filters && b.slice_filters.from_date) ||
    state.from_date ||
    "";
  state.to_date =
    b.slice_to_date ||
    (b.slice_filters && b.slice_filters.to_date) ||
    state.to_date ||
    "";
  state.anonymizeAnalyst = Boolean(
    b.exclude_analyst_default || state.anonymizeAnalyst,
  );

  const fltDT = document.getElementById("flt-date-type");
  const fltFD = document.getElementById("flt-from-date");
  const fltTD = document.getElementById("flt-to-date");
  if (fltDT) fltDT.value = state.date_type || "any";
  if (fltFD) fltFD.value = state.from_date || "";
  if (fltTD) fltTD.value = state.to_date || "";
  const blindChk = document.getElementById("chk-sidebar-blind-mode");
  if (blindChk) blindChk.checked = Boolean(state.anonymizeAnalyst);

  window.ALL_RECORDS = ALL_RECORDS;
  window.RECORDS_BY_RESOURCE = RECORDS_BY_RESOURCE;
  window.ACTIVE_RESOURCES = ACTIVE_RESOURCES;
  window.FS_LOOKUP = FS_LOOKUP;
  window.PS_LOOKUP = PS_LOOKUP;
  if (typeof globalThis !== "undefined") {
    globalThis.ALL_RECORDS = ALL_RECORDS;
    globalThis.ACTIVE_RESOURCES = ACTIVE_RESOURCES;
    globalThis.FS_LOOKUP = FS_LOOKUP;
    globalThis.PS_LOOKUP = PS_LOOKUP;
  }
}

function stripQcAuditAnnotations(noteStr) {
  return String(noteStr || "")
    .replace(/\s*\|?\s*\[QC_AUDIT\b[^\]]*\]/gi, "")
    .replace(/^\s*\|\s*|\s*\|\s*$/g, "")
    .trim();
}
window.stripQcAuditAnnotations = stripQcAuditAnnotations;

function fmtNum(v, digits = 2) {
  if (v === null || v === undefined || isNaN(v)) return "—";
  return Number(v).toLocaleString(undefined, {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  });
}

function formatParamLabel(analysisType, param) {
  if (
    (analysisType === "ICP Elemental Analysis" ||
      analysisType === "XRF Elemental Analysis") &&
    ELEM_NAMES[param]
  ) {
    return ELEM_NAMES[param];
  }
  return param;
}

function getAnalystLabel(rawAnalyst) {
  if (state.anonymizeAnalyst) {
    return rawAnalyst === "pass" ? "UC Combined Protocol" : "—";
  }
  if (rawAnalyst === "pass") return "UC Combined Protocol (prox50sd)";
  return rawAnalyst || "—";
}

function getResourceRecords() {
  return RECORDS_BY_RESOURCE[state.resource] || [];
}

function getResourceInsights() {
  return (
    (getActiveBundle().insights &&
      getActiveBundle().insights[state.resource]) ||
    null
  );
}

function getSampleLineageSummary(resourceName, preparedSampleName) {
  const psMeta =
    PS_LOOKUP[`${resourceName}::${preparedSampleName}`] ||
    PS_LOOKUP[preparedSampleName] ||
    null;
  const fsName = psMeta && psMeta.field_sample ? psMeta.field_sample : "";
  const fsMeta =
    (fsName &&
      (FS_LOOKUP[`${resourceName}::${fsName}`] || FS_LOOKUP[fsName])) ||
    null;
  const collectedDate =
    fsMeta && fsMeta.collected_at ? fsMeta.collected_at : "";
  const geoid = fsMeta && fsMeta.geoid ? String(fsMeta.geoid) : "";
  const county = geoid && COUNTY_LOOKUP[geoid] ? COUNTY_LOOKUP[geoid] : "";
  const prepDate = psMeta && psMeta.prep_date ? psMeta.prep_date : "";
  return { fsName, collectedDate, geoid, county, prepDate };
}

function makeGroupDecisionKey(resourceName, g) {
  const repKey = window.normalizeReplicateGroupKey
    ? window.normalizeReplicateGroupKey(g, resourceName)
    : `${String(resourceName || "").toLowerCase()}::${g.prepared_sample || ""}::${g.analysis_type || ""}::${g.parameter || ""}::${g.prep_method || ""}::${g.experiment || ""}`;
  return `grp::${repKey}`;
}

function makeRecordDecisionKey(recordId) {
  return `rec::${recordId}`;
}

function getDecisionEntry(key) {
  if (DECISIONS_STORE[key]) return DECISIONS_STORE[key];
  if (
    String(key || "").startsWith("grp::") &&
    window.matchesReplicateGroupKey
  ) {
    const rawTargetKey = String(key).slice(5);
    const matched = Object.values(DECISIONS_STORE).find((e) => {
      const eKey =
        e &&
        (e.replicate_group_key ||
          (String(e.key || "").startsWith("grp::")
            ? String(e.key).slice(5)
            : ""));
      return eKey && window.matchesReplicateGroupKey(rawTargetKey, eKey);
    });
    if (matched) return matched;
  }
  return {
    decision: "pending",
    note: "",
    assigned_to_email: window.getDefaultAssigneeEmail
      ? window.getDefaultAssigneeEmail("")
      : "",
    updated_at: "",
  };
}

function upsertDecisionEntry(key, patch, meta) {
  const existing = DECISIONS_STORE[key] || {
    decision: "pending",
    note: "",
    assigned_to_email: window.getDefaultAssigneeEmail
      ? window.getDefaultAssigneeEmail("")
      : "",
    updated_at: "",
  };
  const merged = {
    ...existing,
    ...meta,
    ...patch,
    key,
    updated_at: new Date().toISOString().slice(0, 19).replace("T", " "),
  };
  if (
    (merged.decision === "pending" || !merged.decision) &&
    (!merged.note || !merged.note.trim())
  ) {
    delete DECISIONS_STORE[key];
  } else {
    DECISIONS_STORE[key] = merged;
  }
  saveDecisionsStore(DECISIONS_STORE);
}

function isRecordMatchingPortalQc(r, mode) {
  if (mode === "portal_compliant") return Boolean(r.portal_compliant);
  if (mode === "qc_pass") return r.qc_status === "pass";
  if (mode === "qc_fail") return r.qc_status !== "pass";
  return true;
}

function isGroupMatchingPortalQc(g, mode, resourcePortalExcluded) {
  if (mode === "portal_compliant") {
    return !resourcePortalExcluded && (g.qc_pass_count || 0) > 0;
  }
  if (mode === "qc_pass") {
    return (g.qc_pass_count || 0) > 0;
  }
  if (mode === "qc_fail") {
    return (g.qc_fail_count || 0) > 0;
  }
  return true;
}

function initResourceSwitcher() {
  const sel = document.getElementById("flt-resource");
  sel.innerHTML = ACTIVE_RESOURCES.map((r) => {
    const ins = getActiveBundle().insights && getActiveBundle().insights[r];
    const outSum = window.getOutlierSummary
      ? window.getOutlierSummary(ins)
      : {};
    const flg = outSum.flaggedActive || 0;
    const recs = RECORDS_BY_RESOURCE[r];
    const pTag = ins && ins.portal_excluded ? " [Portal Excluded]" : "";
    return `<option value="${r}">${r.toUpperCase()} — ${flg} Active Flag(s) (${recs.length} obs)${pTag}</option>`;
  }).join("");
  sel.value = state.resource;
  const wrap = document.getElementById("resource-switcher-wrap");
  if (wrap) {
    if (getActiveBundle().single_resource || ACTIVE_RESOURCES.length <= 1) {
      wrap.classList.add("hidden");
    } else {
      wrap.classList.remove("hidden");
    }
  }
  const pqcSel = document.getElementById("flt-portal-qc");
  if (pqcSel) pqcSel.value = state.portalQcMode;
}

function initFiltersForResource() {
  const resRecs = getResourceRecords();
  const psCounts = {};
  const expCounts = {};
  resRecs.forEach((r) => {
    if (r.prepared_sample)
      psCounts[r.prepared_sample] = (psCounts[r.prepared_sample] || 0) + 1;
    if (r.experiment)
      expCounts[r.experiment] = (expCounts[r.experiment] || 0) + 1;
  });

  const psNames = Object.keys(psCounts).sort();
  const selPs = document.getElementById("flt-prepared-sample");
  selPs.innerHTML =
    `<option value="all">All Prepared Samples (${psNames.length})</option>` +
    psNames
      .map((n) => `<option value="${n}">${n} (${psCounts[n]})</option>`)
      .join("");
  selPs.value = psNames.includes(state.prepared_sample)
    ? state.prepared_sample
    : "all";

  const expNames = Object.keys(expCounts).sort();
  const selExp = document.getElementById("flt-experiment");
  selExp.innerHTML =
    `<option value="all">All Experiments (${expNames.length})</option>` +
    expNames
      .map((n) => `<option value="${n}">${n} (${expCounts[n]})</option>`)
      .join("");
  selExp.value = expNames.includes(state.experiment) ? state.experiment : "all";
}

function matchesActiveDomain(rowOrGroup, tabKey, domainFilter) {
  if (!domainFilter || domainFilter === "all") return true;
  const target = normalizeDomainKey(domainFilter);
  if (rowOrGroup && rowOrGroup.analysis_type) {
    return normalizeDomainKey(rowOrGroup.analysis_type) === target;
  }
  return tabKey === target;
}

function getAllDomainOutlierGroups() {
  const ins = getResourceInsights();
  const resourcePortalExcluded = Boolean(ins && ins.portal_excluded);
  const byTab =
    (ins && ins.outlier_screening && ins.outlier_screening.by_tab) || {};
  const keys = Object.keys(byTab);
  const groups = [];
  const normRange = window.normalizeDateRange
    ? window.normalizeDateRange(state.from_date, state.to_date)
    : { from: state.from_date || "", to: state.to_date || "" };
  keys.forEach((k) => {
    const t = byTab[k];
    if (!t) return;
    (t.replicate_groups || []).forEach((g) => {
      if (!matchesActiveDomain(g, k, state.domain)) return;
      if (
        state.prepared_sample !== "all" &&
        g.prepared_sample !== state.prepared_sample
      )
        return;
      if (state.experiment !== "all" && g.experiment !== state.experiment)
        return;
      if (
        !isGroupMatchingPortalQc(g, state.portalQcMode, resourcePortalExcluded)
      )
        return;
      if (normRange.from || normRange.to) {
        const lin = getSampleLineageSummary(state.resource, g.prepared_sample);
        const dtType = state.date_type || "any";
        const colD = lin.collectedDate
          ? String(lin.collectedDate).slice(0, 10)
          : "";
        const runD = lin.prepDate ? String(lin.prepDate).slice(0, 10) : "";
        const candidates =
          dtType === "collected"
            ? colD
              ? [colD]
              : []
            : dtType === "run"
              ? runD
                ? [runD]
                : []
              : [colD, runD].filter(Boolean);
        if (!candidates.length) return;
        const ok = candidates.some(
          (d) =>
            (!normRange.from || d >= normRange.from) &&
            (!normRange.to || d <= normRange.to),
        );
        if (!ok) return;
      }
      const resolvedDomKey =
        g && g.analysis_type ? normalizeDomainKey(g.analysis_type) : k;
      groups.push({ ...g, domainKey: resolvedDomKey });
    });
  });
  return groups;
}

function getAllDomainParamRsdRows() {
  const ins = getResourceInsights();
  const resourcePortalExcluded = Boolean(ins && ins.portal_excluded);
  if (state.portalQcMode === "portal_compliant" && resourcePortalExcluded)
    return [];
  const byTab =
    (ins && ins.outlier_screening && ins.outlier_screening.by_tab) || {};
  const keys = Object.keys(byTab);
  const rows = [];
  keys.forEach((k) => {
    const t = byTab[k];
    if (!t) return;
    (t.param_rsd_table || []).forEach((p) => {
      if (!matchesActiveDomain(p, k, state.domain)) return;
      const resolvedDomKey =
        p && p.analysis_type ? normalizeDomainKey(p.analysis_type) : k;
      rows.push({ ...p, domainKey: resolvedDomKey });
    });
  });
  return rows;
}

function isGroupMatchingFilter(g, mode, suppress) {
  if (mode === "rsd_le_20") {
    return (suppress && g.below_cutoff) || !g.raw_rsd20;
  }
  if (suppress && g.below_cutoff) return false;
  // prettier-ignore
  if (mode === "identical") return Boolean(g.has_identical_replicates || g.identical_replicates);
  const isPrimary = suppress ? g.active_flagged : g.raw_flagged;
  const isMod = suppress
    ? g.active_flagged || g.active_rsd10
    : g.raw_flagged || g.raw_rsd10;
  if (mode === "flagged" || mode === "active") return isPrimary;
  if (mode === "moderate") return isMod;
  if (mode === "dixon") return g.raw_dixon;
  if (mode === "rsd20" || mode === "rsd") return g.raw_rsd20;
  if (mode === "sd3x" || mode === "sd3") return g.raw_sd3x;
  if (mode === "proximate_sum") return Boolean(g.raw_proximate_sum);
  if (mode === "unquarantined") return isPrimary && g.qc_pass_count > 0;
  if (mode === "reviewed") {
    const dKey = makeGroupDecisionKey(state.resource, g);
    const entry = DECISIONS_STORE[dKey];
    return Boolean(
      entry &&
      (entry.decision !== "pending" || (entry.note && entry.note.trim())),
    );
  }
  if (mode === "all_groups" || mode === "all") return true;
  return isPrimary;
}

function renderDomainPills() {
  const ins = getResourceInsights();
  const resourcePortalExcluded = Boolean(ins && ins.portal_excluded);
  const byTab =
    (ins && ins.outlier_screening && ins.outlier_screening.by_tab) || {};
  const suppress = state.suppressTraceFlags;

  const domains = ["all", ...DOMAIN_DEFS.map((d) => d.key)];
  const tabKeys = Object.keys(byTab);
  document.getElementById("domain-pills").innerHTML = domains
    .map((d) => {
      let flgCnt = 0;
      let grpCnt = 0;
      tabKeys.forEach((k) => {
        const t = byTab[k];
        if (!t) return;
        (t.replicate_groups || []).forEach((g) => {
          if (!matchesActiveDomain(g, k, d)) return;
          if (
            !isGroupMatchingPortalQc(
              g,
              state.portalQcMode,
              resourcePortalExcluded,
            )
          )
            return;
          grpCnt += 1;
          if (isGroupMatchingFilter(g, "flagged", suppress)) flgCnt += 1;
        });
      });
      const active = state.domain === d;
      const label = DOMAIN_LABELS[d] || d;
      return `
      <button onclick="setDomain('${d}')" class="px-3 py-1.5 rounded-lg text-xs font-semibold border transition flex items-center gap-1.5 ${active ? "bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)]" : "bg-[var(--background)] text-[var(--muted-foreground)] border-[var(--border)] hover:text-[var(--foreground)]"}">
        <span>${label}</span>
        <span class="px-1.5 py-0.2 rounded-full text-[11px] font-mono ${flgCnt > 0 ? (active ? "bg-white/25 text-white" : "badge-warn") : "opacity-75"}">${flgCnt} flag / ${grpCnt} grp</span>
      </button>
    `;
    })
    .join("");
}

function renderDecisionBanner() {
  const allEntries = Object.values(DECISIONS_STORE);
  const resEntries = allEntries.filter(
    (e) => e.resource_name === state.resource,
  );
  const keepCnt = allEntries.filter((e) => e.decision === "keep").length;
  const exclCnt = allEntries.filter(
    (e) => e.decision === "exclude_qc_fail",
  ).length;
  const reassayCnt = allEntries.filter((e) => e.decision === "re_assay").length;
  const traceCnt = allEntries.filter(
    (e) => e.decision === "trace_ignore",
  ).length;

  const bannerEl = document.getElementById("qc-decision-banner");
  if (!bannerEl) return;

  const currentAnalystEmail =
    window.BioCirvQcClient &&
    window.BioCirvQcClient.getUser() &&
    window.BioCirvQcClient.getUser().email
      ? String(window.BioCirvQcClient.getUser().email).toLowerCase()
      : "";
  const assignedToMeCnt = currentAnalystEmail
    ? allEntries.filter(
        (e) =>
          String(e.assigned_to_email || "").toLowerCase() ===
          currentAnalystEmail,
      ).length
    : 0;

  const queueRowsHtml =
    allEntries.length === 0
      ? `<div class="p-3 text-center text-xs text-[var(--muted-foreground)]">No analyst review decisions recorded yet. Select a decision or type a review note on any replicate group (Subtab 1), individual record (Subtab 4), or submit an ad-hoc finding.</div>`
      : `
      <div class="overflow-x-auto max-h-56 overflow-y-auto border border-[var(--border)] rounded-lg mt-2.5">
        <table class="w-full text-left border-collapse text-xs">
          <thead class="sticky top-0 bg-[var(--card)] border-b border-[var(--border)] text-[11px] text-[var(--muted-foreground)]">
            <tr>
              <th class="py-1.5 px-2.5">Scope</th>
              <th class="py-1.5 px-2.5">Resource</th>
              <th class="py-1.5 px-2.5">Sample / Record</th>
              <th class="py-1.5 px-2.5">Domain &amp; Parameter</th>
              <th class="py-1.5 px-2.5">Decision</th>
              <th class="py-1.5 px-2.5">Assigned To</th>
              <th class="py-1.5 px-2.5">Analyst Review Note</th>
              <th class="py-1.5 px-2.5">Updated</th>
              <th class="py-1.5 px-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody>
            ${allEntries
              .map((e) => {
                const opt =
                  DECISION_OPTIONS.find((o) => o.value === e.decision) ||
                  DECISION_OPTIONS[0];
                return `
                <tr class="border-t border-[var(--border)] hover:bg-[var(--background)]">
                  <td class="py-1.5 px-2.5 font-mono text-[11px]">${e.triage_scope || e.scope || "group"}</td>
                  <td class="py-1.5 px-2.5 font-semibold">${e.resource_name || "—"}</td>
                  <td class="py-1.5 px-2.5 font-mono">${e.target_label || e.prepared_sample || e.record_id || "—"}</td>
                  <td class="py-1.5 px-2.5">${e.analysis_type || ""} · <strong class="font-mono">${e.parameter || "—"}</strong></td>
                  <td class="py-1.5 px-2.5"><span class="px-2 py-0.5 rounded text-[11px] font-semibold ${opt.badgeClass}">${opt.label}</span></td>
                  <td class="py-1.5 px-2.5 font-mono text-[11px] text-[var(--primary)]">${e.assigned_to_email || '<span class="text-[var(--muted-foreground)]">Unassigned</span>'}</td>
                  <td class="py-1.5 px-2.5 font-mono text-[var(--foreground)]">${e.note || "—"}</td>
                  <td class="py-1.5 px-2.5 font-mono text-[11px] text-[var(--muted-foreground)]">${e.updated_at || ""}</td>
                  <td class="py-1.5 px-2.5 text-right">
                    <button onclick="removeDecisionEntry('${e.key.replace(/'/g, "\'")}')" class="px-2 py-0.5 rounded text-[11px] badge-fail hover:opacity-80">Remove</button>
                  </td>
                </tr>
              `;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    `;

  bannerEl.innerHTML = `
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-2.5">
        <span class="px-2.5 py-1 rounded-lg text-xs font-bold bg-[var(--primary)] text-[var(--primary-foreground)]">
          ⚖️ Analyst QC Decision Workbench
        </span>
        <span class="text-xs font-semibold text-[var(--foreground)]">
          ${allEntries.length} total decision(s) logged (${resEntries.length} on ${state.resource.toUpperCase()})
        </span>
        <span class="px-2 py-0.5 rounded text-[11px] font-mono badge-pass">Keep: ${keepCnt}</span>
        <span class="px-2 py-0.5 rounded text-[11px] font-mono badge-fail">Exclude (qc_pass=fail): ${exclCnt}</span>
        <span class="px-2 py-0.5 rounded text-[11px] font-mono badge-warn">Re-Assay: ${reassayCnt}</span>
        <span class="px-2 py-0.5 rounded text-[11px] font-mono badge-info">Trace/Ignore: ${traceCnt}</span>
        ${currentAnalystEmail ? `<span class="px-2 py-0.5 rounded text-[11px] font-mono bg-[var(--secondary)] text-[var(--primary)] border border-[var(--border)]">👤 Assigned to Me: ${assignedToMeCnt}</span>` : ""}
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <button onclick="openReviewQueueSubtab()" class="px-2.5 py-1 rounded-lg text-xs font-semibold bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90">
          📋 Open Review Queue Tab (${allEntries.length})
        </button>
        <button onclick="toggleDecisionQueueTable()" class="px-2.5 py-1 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:border-[var(--primary)]">
          ${state.showDecisionQueueTable ? "▲ Hide Quick Preview" : `▼ Quick Preview (${allEntries.length})`}
        </button>
        <button onclick="exportDecisionsCsv()" class="px-3 py-1 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:opacity-90">
          ⬇ CSV (${allEntries.length})
        </button>
        <button onclick="exportDecisionsJson()" class="px-2.5 py-1 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:opacity-90">
          ⬇ JSON
        </button>
        ${allEntries.length > 0 ? `<button onclick="clearAllDecisions()" class="px-2.5 py-1 rounded-lg text-xs font-semibold badge-fail hover:opacity-90">Clear All</button>` : ""}
      </div>
    </div>
    ${state.showDecisionQueueTable ? queueRowsHtml : ""}
  `;
}

function renderHeaderAndKpis() {
  const ins = getResourceInsights();
  const out = (ins && ins.outlier_screening) || {};
  const notes = getFilteredCuratedNotes();
  const rTitle = state.resource
    ? state.resource.replace(/\b\w/g, (c) => c.toUpperCase())
    : "";

  document.getElementById("hdr-title").textContent = rTitle
    ? `BioCirV · ${rTitle} — Statistical QC, Precision & Lab Notes Audit`
    : "BioCirV — Statistical QC, Precision & Lab Notes Audit";
  document.getElementById("hdr-code-badge").textContent = ins
    ? `#${ins.resource_id || "—"} · ${ins.code}`
    : state.resource;
  const pBadge = document.getElementById("hdr-portal-badge");
  if (ins && ins.portal_excluded) {
    pBadge.className =
      "px-2.5 py-0.5 text-xs font-semibold rounded-full badge-warn";
    pBadge.textContent = "Excluded from Public Portal Views";
  } else {
    pBadge.className =
      "px-2.5 py-0.5 text-xs font-semibold rounded-full badge-pass";
    pBadge.textContent = "Portal Compliant Resource";
  }
  document.getElementById("btn-anon-analyst").textContent =
    state.anonymizeAnalyst ? "👤 Show Analysts" : "🔒 Hide Analysts";

  const encRes = encodeURIComponent(state.resource);
  const domQueryPage2 =
    state.domain && state.domain !== "all"
      ? `&domain=${encodeURIComponent(state.domain)}`
      : "";
  const domQueryPage3 =
    state.domain && state.domain !== "all"
      ? `&type=${encodeURIComponent(state.domain)}`
      : "";
  document.getElementById("nav-page-char").href =
    `${CHAR_PAGE_FILENAME}?resource=${encRes}`;
  document.getElementById("nav-page-qc").href =
    `resource_qc_outlier_dashboard.html?resource=${encRes}${domQueryPage2}`;
  document.getElementById("nav-page-explorer").href =
    `resource_explorer_dashboard.html?resource=${encRes}${domQueryPage3}`;

  const groups = getAllDomainOutlierGroups();
  const paramRows = getAllDomainParamRsdRows();
  const suppress = state.suppressTraceFlags;
  const primaryGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "flagged", suppress),
  );
  const dixonGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "dixon", suppress),
  );
  const rsd20Groups = groups.filter((g) =>
    isGroupMatchingFilter(g, "rsd20", suppress),
  );
  const sd3xGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "sd3x", suppress),
  );
  const unquarGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "unquarantined", suppress),
  );
  const suppressedCount = groups.filter(
    (g) => g.below_cutoff && g.raw_flagged,
  ).length;

  document.getElementById("nav-qc-badge").textContent =
    `⚑ ${primaryGroups.length}`;
  const suppBadgeEl = document.getElementById("sidebar-suppressed-count-badge");
  if (suppBadgeEl) suppBadgeEl.textContent = `${suppressedCount} suppressed`;
  const chkBlindEl = document.getElementById("chk-sidebar-blind-mode");
  if (chkBlindEl) chkBlindEl.checked = Boolean(state.anonymizeAnalyst);
  const sidebarFlagEl = document.getElementById("flt-sidebar-flag-type");
  if (sidebarFlagEl) {
    const modeMap = {
      all: "all_groups",
      active: "flagged",
      rsd: "rsd20",
      sd3: "sd3x",
    };
    const targetVal =
      modeMap[state.outlierFilterMode] || state.outlierFilterMode;
    if (
      !sidebarFlagEl.options ||
      Array.from(sidebarFlagEl.options).some((o) => o.value === targetVal)
    ) {
      sidebarFlagEl.value = targetVal;
    }
  }
  const sidebarSearchEl = document.getElementById("sidebar-search-input");
  if (sidebarSearchEl && document.activeElement !== sidebarSearchEl) {
    sidebarSearchEl.value = state.search || "";
  }

  const portalModeLabel = {
    all: "All Statuses (Raw + Pass/Fail)",
    portal_compliant: "Portal Compliant Only",
    qc_pass: "qc_pass = pass Only",
    qc_fail: "qc_pass = fail Only",
  }[state.portalQcMode];

  const outSummary = window.getOutlierSummary
    ? window.getOutlierSummary(ins)
    : {};
  const activeEvalGroups = groups.filter((g) => !(suppress && g.below_cutoff));
  const multiRepGroups = activeEvalGroups.filter(
    (g) =>
      (g.n || 0) >= 2 &&
      g.rsd_within_pct !== null &&
      g.rsd_within_pct !== undefined,
  );
  const dynWithinRsdMed = window.computeMedianNumeric
    ? window.computeMedianNumeric(multiRepGroups.map((g) => g.rsd_within_pct))
    : null;
  const dynWithinSdMed = window.computeMedianNumeric
    ? window.computeMedianNumeric(
        multiRepGroups.map((g) =>
          g.within_sd !== undefined && g.within_sd !== null
            ? g.within_sd
            : g.sd,
        ),
      )
    : null;
  const withinRsdVal =
    dynWithinRsdMed !== null
      ? dynWithinRsdMed
      : groups.length === 0
        ? (outSummary.withinRsdMedian ?? null)
        : null;
  const withinSdVal =
    dynWithinSdMed !== null
      ? dynWithinSdMed
      : groups.length === 0
        ? (outSummary.withinSdMedian ?? null)
        : null;
  const multiRepCount =
    groups.length > 0
      ? multiRepGroups.length
      : outSummary.rsdDefinedGroups || 0;
  const withinKpiValue =
    withinRsdVal !== null && withinRsdVal !== undefined
      ? `${fmtNum(withinRsdVal, 1)}%${withinSdVal !== null && withinSdVal !== undefined ? ` (±${fmtNum(withinSdVal, 2)})` : ""}`
      : "N/A (n=1)";

  const activeParamRows = paramRows.filter(
    (p) => !(suppress && p.below_cutoff),
  );
  const dynBetweenRsdMed = window.computeMedianNumeric
    ? window.computeMedianNumeric(
        activeParamRows.length > 0
          ? activeParamRows.map((p) => p.between_rsd_pct)
          : activeEvalGroups.map((g) => g.rsd_between_pct),
      )
    : null;
  const dynBetweenSdMed = window.computeMedianNumeric
    ? window.computeMedianNumeric(
        activeParamRows.length > 0
          ? activeParamRows.map((p) =>
              p.between_sd !== undefined && p.between_sd !== null
                ? p.between_sd
                : p.pooled_sd,
            )
          : activeEvalGroups.map((g) => g.between_sd),
      )
    : null;
  const betweenRsdVal =
    dynBetweenRsdMed !== null
      ? dynBetweenRsdMed
      : groups.length === 0
        ? (outSummary.betweenRsdMedian ?? null)
        : null;
  const betweenSdVal =
    dynBetweenSdMed !== null
      ? dynBetweenSdMed
      : groups.length === 0
        ? (outSummary.betweenSdMedian ?? null)
        : null;
  const multiMethodParamCnt = activeParamRows.filter(
    (p) => p.between_rsd_pct !== null && p.between_rsd_pct !== undefined,
  ).length;
  const betweenKpiValue =
    betweenRsdVal !== null && betweenRsdVal !== undefined
      ? `${fmtNum(betweenRsdVal, 1)}%${betweenSdVal !== null && betweenSdVal !== undefined ? ` (±${fmtNum(betweenSdVal, 2)})` : ""}`
      : "N/A (n=1 method group)";
  const betweenKpiSub =
    betweenRsdVal !== null && betweenRsdVal !== undefined
      ? `Method-stratified across ${multiMethodParamCnt || activeParamRows.length} parameter(s)`
      : "Single method group per parameter (k=1)";

  const kpis = [
    {
      label: `Flag Counts (${portalModeLabel})`,
      value: `${primaryGroups.length} / ${groups.length}`,
      sub: `Dixon Q: ${dixonGroups.length} · RSD>20%: ${rsd20Groups.length} · >3×SD: ${sd3xGroups.length}`,
    },
    {
      label: "Unquarantined (QC Pass) Flags",
      value: `${unquarGroups.length}`,
      sub: unquarGroups.length
        ? "Flagged groups with qc_pass=pass records"
        : "Zero unquarantined flags in current filter",
    },
    {
      label: "Within-Replicate RSD & SD",
      value: withinKpiValue,
      sub: `Across ${multiRepCount} multi-replicate groups`,
    },
    {
      label: "Between-Sample RSD & SD (Method-Stratified)",
      value: betweenKpiValue,
      sub: betweenKpiSub,
    },
    {
      label: "Trace Suppressed & Lab Notes",
      value: `${suppressedCount} trace · ${notes.length} notes`,
      sub: suppress
        ? "Trace floor ON (<100 ppm ICP/XRF, <0.5% wt)"
        : "Trace floor OFF (showing all raw flags)",
    },
  ];

  document.getElementById("qc-kpi-strip").innerHTML = kpis
    .map(
      (k) => `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-3.5 shadow-sm">
      <div class="text-xs font-medium text-[var(--muted-foreground)]">${k.label}</div>
      <div class="text-base sm:text-lg font-bold text-[var(--foreground)] mt-0.5 font-mono truncate">${k.value}</div>
      <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5 truncate" title="${k.sub.replace(/"/g, "&quot;")}">${k.sub}</div>
    </div>
  `,
    )
    .join("");

  const filteredExplorer = getFilteredExplorerRecords();
  const queueEntries = Object.values(DECISIONS_STORE);
  const openQueueCnt = queueEntries.filter(
    (e) => !e.status || e.status === "open" || e.status === "pending",
  ).length;
  const subLabels = {
    outliers: `1. Candidate Outlier Replicate Groups & Decisions (${primaryGroups.length} flagged)`,
    rsd: `2. Within vs. Between-Group RSD Precision (${paramRows.length} params)`,
    notes: `3. Mined Lab & Field Notes Audit (${notes.length})`,
    explorer: `4. Full Record Explorer & Record Decisions (${filteredExplorer.length})`,
    review_queue: `5. Review Queue & Audit Ledger (${openQueueCnt} open / ${queueEntries.length} total)`,
  };
  document.querySelectorAll(".subtab-btn").forEach((btn) => {
    const st = btn.dataset.subtab;
    btn.textContent = subLabels[st] || st;
    btn.className =
      st === state.subtab
        ? "subtab-btn px-3.5 py-2 rounded-lg text-xs font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]"
        : "subtab-btn px-3.5 py-2 rounded-lg text-xs font-semibold text-[var(--muted-foreground)] hover:text-[var(--foreground)]";
  });
}

function renderOutliersSubtab() {
  const ins = getResourceInsights();
  const resourcePortalExcluded = Boolean(ins && ins.portal_excluded);
  const groups = getAllDomainOutlierGroups();
  const suppress = state.suppressTraceFlags;
  const primaryGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "flagged", suppress),
  );
  const modGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "moderate", suppress),
  );
  const dixonGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "dixon", suppress),
  );
  const rsd20Groups = groups.filter((g) =>
    isGroupMatchingFilter(g, "rsd20", suppress),
  );
  const sd3xGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "sd3x", suppress),
  );
  const proxSumGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "proximate_sum", suppress),
  );
  const identicalGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "identical", suppress),
  );
  const unquarGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "unquarantined", suppress),
  );
  const reviewedGroups = groups.filter((g) =>
    isGroupMatchingFilter(g, "reviewed", suppress),
  );
  const qSearch = (state.search || "").trim().toLowerCase();
  const displayedGroups = groups.filter((g) => {
    if (!isGroupMatchingFilter(g, state.outlierFilterMode, suppress))
      return false;
    if (qSearch) {
      const hay =
        `${g.prepared_sample || ""} ${g.parameter || ""} ${g.experiment || ""} ${g.prep_method || ""} ${g.analysis_type || ""} ${g.note || ""} ${(g.replicates || []).map((r) => r.id).join(" ")}`.toLowerCase();
      if (!hay.includes(qSearch)) return false;
    }
    return true;
  });

  const filterBtns = [
    { id: "flagged", label: `Primary Flagged (${primaryGroups.length})` },
    {
      id: "moderate",
      label: `Include Moderate RSD >10% (${modGroups.length})`,
    },
    { id: "dixon", label: `Dixon's Q α=0.05 (${dixonGroups.length})` },
    { id: "rsd20", label: `RSD >20% (${rsd20Groups.length})` },
    { id: "sd3x", label: `>3×SD Pooled (${sd3xGroups.length})` },
    { id: "proximate_sum", label: `Proximate Sum (${proxSumGroups.length})` },
    {
      id: "identical",
      label: `Identical Replicates (${identicalGroups.length})`,
    },
    {
      id: "unquarantined",
      label: `Unquarantined / QC Pass (${unquarGroups.length})`,
    },
    {
      id: "reviewed",
      label: `⚖️ Reviewed / Annotated (${reviewedGroups.length})`,
    },
    { id: "all_groups", label: `All Replicate Groups (${groups.length})` },
  ];

  const portalExcludedNotice =
    state.portalQcMode === "portal_compliant" && resourcePortalExcluded
      ? `<div class="p-4 rounded-xl border border-amber-500/40 badge-warn text-xs">
         <strong>Note:</strong> Resource <span class="font-mono font-bold">${state.resource}</span> is currently in <span class="font-mono">EXCLUDED_RESOURCES</span> for the public data portal. Switch <strong>QC / Portal Filter</strong> to <span class="font-mono">qc_pass = pass Only</span> or <span class="font-mono">All Statuses</span> to inspect its replicate groups.
       </div>`
      : "";

  const rowsHtml =
    displayedGroups.length === 0
      ? `
      <div class="p-8 text-center text-xs text-[var(--muted-foreground)] bg-[var(--background)] rounded-xl border border-[var(--border)]">
        ✓ No replicate groups match the selected screen (<strong>${state.outlierFilterMode}</strong>) and QC/Portal filter (<strong>${state.portalQcMode}</strong>) in ${DOMAIN_LABELS[state.domain]}.
      </div>
    `
      : `
      <div class="overflow-x-auto max-h-[620px] overflow-y-auto border border-[var(--border)] rounded-xl">
        <table class="w-full text-left border-collapse">
          <thead class="sticky top-0 bg-[var(--card)] shadow-sm z-10">
            <tr class="text-[11px] font-semibold text-[var(--muted-foreground)] border-b border-[var(--border)]">
              <th class="py-2.5 px-3">Domain &amp; Method</th>
              <th class="py-2.5 px-3">Sample, Collection Date &amp; GEOID</th>
              <th class="py-2.5 px-3">Parameter</th>
              <th class="py-2.5 px-3">Replicates (n) &amp; Candidate Outlier (★)</th>
              <th class="py-2.5 px-3 text-right">Mean &plusmn; SD</th>
              <th class="py-2.5 px-3 text-right">Within vs. Between RSD</th>
              <th class="py-2.5 px-3">Triggered Screens &amp; QC</th>
              <th class="py-2.5 px-3 min-w-[300px]">⚖️ Triage Scope (Single vs. Group), Decision &amp; Assignee</th>
            </tr>
          </thead>
          <tbody>
            ${displayedGroups
              .map((g) => {
                const sd3Set = new Set(g.sd3x_candidate_ids || []);
                const candRecIds = (g.replicates || [])
                  .map((r) => r.id)
                  .join("|");
                const singleCandId =
                  g.dixon_candidate_id ||
                  (g.sd3x_candidate_ids && g.sd3x_candidate_ids[0]) ||
                  (g.replicates && g.replicates[0] && g.replicates[0].id) ||
                  "";
                const repGroupKey = window.normalizeReplicateGroupKey
                  ? window.normalizeReplicateGroupKey(g, state.resource)
                  : "";
                const repChips = (g.replicates || [])
                  .map((rep) => {
                    const isDixonCand =
                      g.dixon_candidate_id && rep.id === g.dixon_candidate_id;
                    const isSd3Cand = sd3Set.has(rep.id);
                    const isCand = isDixonCand || isSd3Cand;
                    const qcTag = rep.qc === "fail" ? " [FAIL]" : "";
                    const chipAuditPayload = encodeURIComponent(
                      JSON.stringify({
                        resource_name: state.resource,
                        analysis_type: g.analysis_type,
                        prepared_sample: g.prepared_sample,
                        prep_method: g.prep_method || "",
                        group_context_label:
                          g.group_context_label || g.prep_method || "",
                        experiment: g.experiment,
                        parameter: g.parameter,
                        replicate_group_key: repGroupKey,
                        record_id: rep.id,
                        dixon_candidate_id: rep.id,
                        record_ids: candRecIds,
                        all_group_record_ids: candRecIds,
                        n: g.n,
                        scope: "replicate_group",
                        triage_scope: "group",
                        note: `Clicked replicate ${rep.id} (val=${fmtNum(rep.val, 2)} ${g.unit || ""}, n=${g.n}, group mean=${fmtNum(g.mean, 2)} ± ${fmtNum(g.sd, 2)})`,
                      }),
                    );
                    return `<span class="inline-flex items-center gap-0.5"><button type="button" onclick="window.auditPage2PointOrGroup('${chipAuditPayload}')" title="Click to select Entire Replicate Group (n=${g.n}, default) or Single Point Only (${rep.id}) · Rep ${rep.rep}, QC: ${rep.qc}" class="px-1.5 py-0.5 rounded font-mono text-xs transition ${isCand ? "badge-warn ring-1 ring-amber-500 font-bold" : "bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] hover:border-[var(--primary)]"}">⚑ ${isCand ? "★ " : ""}${fmtNum(rep.val, 2)}${qcTag}</button><button type="button" onclick="jumpToRecord('${rep.id}')" title="Jump to Record ${rep.id} in Explorer" class="px-1 py-0.5 rounded text-[10px] text-[var(--muted-foreground)] hover:text-[var(--primary)]">🔍</button></span>`;
                  })
                  .join(" ");

                const badges = [];
                // prettier-ignore
                const showActiveFlags = !g.below_cutoff || !state.suppressTraceFlags;
                if (showActiveFlags) {
                  if (g.raw_dixon)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold badge-fail" title="Dixon Q=${fmtNum(g.dixon_q, 3)}">⚑ Dixon Outlier</span>`,
                    );
                  if (g.raw_rsd20)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold badge-warn" title="Within-group RSD ${fmtNum(g.rsd_within_pct, 1)}% > 20%">⚑ RSD &gt; 20%</span>`,
                    );
                  else if (g.raw_rsd10)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono badge-info" title="Within-group RSD ${fmtNum(g.rsd_within_pct, 1)}%">⚑ RSD 10–20%</span>`,
                    );
                  if (g.raw_sd3x)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold badge-warn" title=">3×SD_pooled candidate">⚑ &gt;3&times;SD_pooled</span>`,
                    );
                  if (g.raw_proximate_sum)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold badge-warn" title="Proximate Mass-Balance Sum = ${fmtNum(g.proximate_sum_pct, 1)}% (Data Portal requires Moisture + Ash + VS [or 100 - FC] within 95–105% per resource/experiment/method)">⚑ Proximate Sum (${fmtNum(g.proximate_sum_pct, 1)}%)</span>`,
                    );
                  if (g.has_identical_replicates)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono badge-info" title="Informational: all replicates in group are identical (within_sd = 0) — Identical Replicates (SD=0)">⚑ Identical Replicates</span>`,
                    );
                  if (g.qc_mixed)
                    badges.push(
                      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold badge-fail" title="Mixed QC (${g.qc_pass_count}P/${g.qc_fail_count}F)">⚑ Mixed QC</span>`,
                    );
                }
                if (g.below_cutoff)
                  badges.push(
                    `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono badge-info">Trace (${g.cutoff_label})</span>`,
                  );
                if (badges.length > 0) {
                  const safeShowKey = String(repGroupKey || "")
                    .replace(/"/g, "&quot;")
                    .replace(/'/g, "\'");
                  const safeShowRes = String(
                    state.resource || g.resource_name || "",
                  )
                    .replace(/"/g, "&quot;")
                    .replace(/'/g, "\'");
                  const safeShowAt = String(g.analysis_type || "")
                    .replace(/"/g, "&quot;")
                    .replace(/'/g, "\'");
                  const safeShowParam = String(g.parameter || "")
                    .replace(/"/g, "&quot;")
                    .replace(/'/g, "\'");
                  const safeShowSample = String(g.prepared_sample || "")
                    .replace(/"/g, "&quot;")
                    .replace(/'/g, "\'");
                  const safeShowCand = String(singleCandId || "")
                    .replace(/"/g, "&quot;")
                    .replace(/'/g, "\'");
                  badges.push(
                    `<button type="button" class="btn-show-me-flag px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[var(--card)] text-[var(--primary)] border border-[var(--primary)]/40 hover:bg-[var(--primary)]/10 transition" data-group-key="${safeShowKey}" onclick="event.stopPropagation(); window.openFlagShowMePopover && window.openFlagShowMePopover({ replicateGroupKey: '${safeShowKey}', resource: '${safeShowRes}', analysisType: '${safeShowAt}', parameter: '${safeShowParam}', preparedSample: '${safeShowSample}', outlierRecordId: '${safeShowCand}' }, this)" title="Show flagged replicate group and outlier in slice context">👁 Show me</button>`,
                  );
                }

                const qcSummary =
                  g.qc_fail_count === 0
                    ? `<span class="badge-pass px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold">Unquarantined (${g.qc_pass_count}P)</span>`
                    : g.qc_pass_count === 0
                      ? `<span class="badge-fail px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold">Quarantined (${g.qc_fail_count}F)</span>`
                      : `<span class="badge-warn px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold">${g.qc_pass_count}P / ${g.qc_fail_count}F</span>`;

                const pLabel = formatParamLabel(g.analysis_type, g.parameter);
                const lin = getSampleLineageSummary(
                  state.resource,
                  g.prepared_sample,
                );
                const dKey = makeGroupDecisionKey(state.resource, g);
                const dEntry = getDecisionEntry(dKey);
                const safeKeyAttr = dKey
                  .replace(/"/g, "&quot;")
                  .replace(/'/g, "\'");
                const defaultTriageScope = "group";
                const currentTriageScope =
                  dEntry.triage_scope || defaultTriageScope;
                const metaPayload = encodeURIComponent(
                  JSON.stringify({
                    scope:
                      currentTriageScope === "single"
                        ? "single_record"
                        : "replicate_group",
                    triage_scope: currentTriageScope,
                    replicate_group_key: repGroupKey,
                    resource_name: state.resource,
                    analysis_type: g.analysis_type,
                    prepared_sample: g.prepared_sample,
                    prep_method: g.prep_method || "",
                    group_context_label:
                      g.group_context_label || g.prep_method || "",
                    field_sample: lin.fsName || "",
                    collected_date: lin.collectedDate || "",
                    geoid: lin.geoid || "",
                    prep_date: lin.prepDate || "",
                    experiment: g.experiment,
                    parameter: g.parameter,
                    unit: g.unit || "",
                    n: g.n,
                    mean: g.mean,
                    sd: g.sd,
                    within_sd: g.within_sd !== undefined ? g.within_sd : g.sd,
                    rsd_within_pct: g.rsd_within_pct,
                    dixon_q: g.dixon_q,
                    dixon_candidate_id: singleCandId,
                    record_id:
                      currentTriageScope === "single"
                        ? singleCandId
                        : singleCandId,
                    record_ids:
                      currentTriageScope === "single"
                        ? singleCandId
                        : candRecIds,
                    all_group_record_ids: candRecIds,
                    target_label: `${g.prepared_sample} (${g.experiment})`,
                  }),
                );

                return `
                <tr class="border-t border-[var(--border)] hover:bg-[var(--background)] text-xs align-top">
                  <td class="py-2.5 px-3">
                    <div class="text-[11px] font-semibold text-[var(--foreground)]">${g.analysis_type}</div>
                    <div class="font-mono text-[11px] text-[var(--muted-foreground)] mt-0.5">${g.prep_method} · <strong class="text-[var(--foreground)]">${g.experiment}</strong></div>
                  </td>
                  <td class="py-2.5 px-3">
                    <div class="font-mono font-semibold text-[var(--primary)]">${g.prepared_sample}</div>
                    <div class="text-[11px] font-mono text-[var(--muted-foreground)] mt-0.5">
                      Col: <span class="text-[var(--foreground)]">${lin.collectedDate || "Unrecorded"}</span>
                      · GEOID: <span class="text-[var(--foreground)]">${lin.geoid ? (lin.county ? `${lin.geoid} (${lin.county})` : lin.geoid) : "—"}</span>
                    </div>
                    <div class="text-[11px] font-mono text-[var(--muted-foreground)]">
                      Prep Date: <span class="text-[var(--foreground)]">${lin.prepDate || "Unrecorded"}</span>
                    </div>
                  </td>
                  <td class="py-2.5 px-3 font-semibold text-[var(--foreground)]">
                    ${pLabel} <span class="font-mono text-[11px] font-normal text-[var(--muted-foreground)]">(${g.unit || "—"})</span>
                    <div class="mt-1 flex flex-wrap gap-1">
                      <button onclick="inspectSampleParam('${g.prepared_sample}', '${g.parameter}')" class="px-2 py-0.5 rounded bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] text-[10px] font-semibold hover:border-[var(--primary)]">Inspect Records &rarr;</button>
                      <button type="button" onclick="window.auditPage2PointOrGroup('${metaPayload}')" class="px-2 py-0.5 rounded badge-warn text-[10px] font-semibold hover:opacity-90">⚑ Audit Modal</button>
                    </div>
                  </td>
                  <td class="py-2.5 px-3"><div class="flex flex-wrap items-center gap-1"><span class="text-[11px] font-mono text-[var(--muted-foreground)]">n=${g.n}:</span> ${repChips}</div></td>
                  <td class="py-2.5 px-3 font-mono text-right whitespace-nowrap"><strong>${fmtNum(g.mean, 2)}</strong> &plusmn; ${fmtNum(g.within_sd !== undefined && g.within_sd !== null ? g.within_sd : g.sd, 2)}</td>
                  <td class="py-2.5 px-3 font-mono text-right whitespace-nowrap">
                    <span class="${(g.rsd_within_pct || 0) > 20 ? "text-red-500 font-bold" : (g.rsd_within_pct || 0) > 10 ? "text-amber-500 font-semibold" : "text-[var(--foreground)]"}">${g.rsd_within_pct !== null && g.rsd_within_pct !== undefined ? `${fmtNum(g.rsd_within_pct, 1)}% (±${fmtNum(g.within_sd !== undefined && g.within_sd !== null ? g.within_sd : g.sd, 2)})` : "—"}</span>
                    <span class="text-[var(--muted-foreground)]"> vs </span>
                    <span class="text-[var(--primary)]">${g.rsd_between_pct !== null && g.rsd_between_pct !== undefined ? `${fmtNum(g.rsd_between_pct, 1)}%${g.between_sd !== null && g.between_sd !== undefined ? ` (±${fmtNum(g.between_sd, 2)})` : ""}` : "N/A (n=1 method group)"}</span>
                  </td>
                  <td class="py-2.5 px-3 space-y-1">
                    <div class="flex flex-wrap gap-1">${badges.join("") || '<span class="text-[var(--muted-foreground)]">Pass</span>'}</div>
                    <div>${qcSummary}</div>
                    ${(() => {
                      const cn = stripQcAuditAnnotations(g.note);
                      return cn
                        ? `<div class="text-[11px] font-mono text-[var(--muted-foreground)] italic truncate max-w-[190px]" title="${cn.replace(/"/g, "&quot;")}">"${cn}"</div>`
                        : "";
                    })()}
                  </td>
                  <td class="py-2.5 px-3 space-y-1.5 min-w-[300px]">
                    <div class="flex items-center gap-1 text-[10px]">
                      <span class="font-semibold text-[var(--muted-foreground)]">Selection Scope:</span>
                      <select onchange="handleDecisionScope('${safeKeyAttr}', this.value, '${metaPayload}')" class="flex-1 rounded px-1.5 py-0.5 text-[11px] font-mono font-semibold border border-[var(--border)] bg-[var(--background)]">
                        <option value="group" ${currentTriageScope === "group" ? "selected" : ""}>Entire Replicate Group (n=${g.n} recs)</option>
                        <option value="single" ${currentTriageScope === "single" ? "selected" : ""}>Single Point Only (${singleCandId || "rec"})</option>
                      </select>
                    </div>
                    <select onchange="handleDecisionChange('${safeKeyAttr}', this.value, '${metaPayload}')" class="w-full rounded px-2 py-1 text-xs font-semibold border border-[var(--border)]">
                      ${DECISION_OPTIONS.map((o) => `<option value="${o.value}" ${dEntry.decision === o.value ? "selected" : ""}>${o.label}</option>`).join("")}
                    </select>
                    <input type="text" value="${(dEntry.note || "").replace(/"/g, "&quot;")}" onchange="handleDecisionNote('${safeKeyAttr}', this.value, '${metaPayload}')" placeholder="Add reviewer rationale / action note..." class="w-full rounded px-2 py-1 text-xs border border-[var(--border)] font-mono" />
                    <div class="flex items-center gap-1">
                      <input type="email" value="${(window.getDefaultAssigneeEmail ? window.getDefaultAssigneeEmail(dEntry.assigned_to_email) : dEntry.assigned_to_email || "").replace(/"/g, "&quot;")}" onchange="handleDecisionAssignee('${safeKeyAttr}', this.value, '${metaPayload}')" placeholder="Assign to email (e.g. reviewer@lbl.gov)..." class="flex-1 rounded px-2 py-1 text-[11px] border border-[var(--border)] font-mono" />
                      <button type="button" onclick="approveAndSyncDecision('${safeKeyAttr}', '${metaPayload}')" title="Approve decision &amp; sync to Google Sheets + Postgres" class="px-2 py-1 rounded text-[10px] font-bold bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90 whitespace-nowrap">⚡ Approve &amp; Sync</button>
                    </div>
                    <div class="flex flex-wrap gap-1">
                      ${QUICK_RATIONALE_CHIPS.map((chip) => `<button type="button" onclick="appendRationaleChip('${safeKeyAttr}', '${chip}', '${metaPayload}')" class="px-1.5 py-0.5 rounded text-[10px] bg-[var(--secondary)] text-[var(--muted-foreground)] hover:text-[var(--foreground)] border border-[var(--border)]">+${chip}</button>`).join("")}
                    </div>
                  </td>
                </tr>
              `;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    `;

  return `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 class="text-base font-bold text-[var(--foreground)]">Candidate Outlier Replicate Groups &amp; Analyst Review Decisions (${displayedGroups.length} shown)</h2>
          <p class="text-xs text-[var(--muted-foreground)]">Replicates marked with <strong>★</strong> are extreme candidate values identified by two-sided Dixon's Q (&alpha;=0.05, n&ge;3) or &gt;3&times;SD<sub>pooled</sub>. Choose whether to flip a <strong>Single Candidate Outlier</strong> or the <strong>Whole Replicate Group</strong>, assign a reviewer by email, or click <strong>⚡ Approve &amp; Sync</strong> to write back to Google Sheets.</p>
        </div>
      </div>
      ${portalExcludedNotice}
      <div class="flex flex-wrap items-center gap-1.5">
        ${filterBtns
          .map(
            (b) => `
          <button onclick="setOutlierFilterMode('${b.id}')" class="px-2.5 py-1.5 rounded-lg text-xs font-semibold transition border ${state.outlierFilterMode === b.id ? "bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)]" : "bg-[var(--background)] text-[var(--muted-foreground)] border-[var(--border)] hover:text-[var(--foreground)]"}">${b.label}</button>
        `,
          )
          .join("")}
      </div>
      ${rowsHtml}
    </div>
  `;
}

function renderRsdSubtab() {
  const paramRows = getAllDomainParamRsdRows();
  const suppress = state.suppressTraceFlags;

  const driverBadgeClass = (tone) => {
    if (tone === "danger") return "badge-fail";
    if (tone === "warning") return "badge-warn";
    if (tone === "success") return "badge-pass";
    return "badge-info";
  };

  const rowsHtml = paramRows
    .map((p) => {
      const wMed = p.within_rsd_median;
      const wMax = p.within_rsd_max;
      const wSdMed =
        p.within_sd_median !== undefined && p.within_sd_median !== null
          ? p.within_sd_median
          : p.pooled_sd;
      const bRsd = p.between_rsd_pct;
      const bSd =
        p.between_sd !== undefined && p.between_sd !== null
          ? p.between_sd
          : null;
      const wBarPct =
        wMed !== null ? Math.min(100, Math.max(3, (wMed / 40) * 100)) : 0;
      const bBarPct =
        bRsd !== null ? Math.min(100, Math.max(3, (bRsd / 40) * 100)) : 0;
      const wBarColor =
        wMed === null
          ? "bg-gray-400"
          : wMed > 20
            ? "bg-red-500"
            : wMed > 10
              ? "bg-amber-500"
              : "bg-emerald-500";
      const flagCnt = suppress
        ? (p.flagged_active ?? p.flagged_replicate_groups ?? 0)
        : p.flagged_raw;
      const label = formatParamLabel(p.analysis_type, p.parameter);

      return `
      <tr class="border-t border-[var(--border)] hover:bg-[var(--background)] text-xs ${p.below_cutoff && suppress ? "opacity-65" : ""}">
        <td class="py-2.5 px-3 text-[11px] text-[var(--muted-foreground)]">${p.analysis_type}</td>
        <td class="py-2.5 px-3 font-semibold text-[var(--foreground)]">
          ${label} <span class="font-mono text-[11px] font-normal text-[var(--muted-foreground)]">(${p.unit || "—"})</span>
          ${p.below_cutoff ? `<span class="ml-1 px-1.5 py-0.5 rounded text-[10px] font-mono badge-info">${p.cutoff_label}</span>` : ""}
        </td>
        <td class="py-2.5 px-3 font-mono text-center">${p.n_groups} grp <span class="text-[var(--muted-foreground)]">(${p.n_obs} obs)</span></td>
        <td class="py-2.5 px-3 font-mono text-right font-semibold">${fmtNum(p.overall_mean, 2)}</td>
        <td class="py-2.5 px-3 font-mono">
          ${
            wMed !== null && wMed !== undefined
              ? `
            <div class="flex items-center justify-between gap-2">
              <span><strong>${fmtNum(wMed, 1)}%</strong>${wSdMed !== null && wSdMed !== undefined ? ` <span class="text-[var(--foreground)]">(±${fmtNum(wSdMed, 2)})</span>` : ""} <span class="text-[var(--muted-foreground)]">(max ${fmtNum(wMax, 1)}%)</span></span>
            </div>
            <div class="w-full h-2 rounded-full bg-[var(--content)] overflow-hidden mt-1">
              <div class="h-full rounded-full ${wBarColor}" style="width: ${wBarPct}%"></div>
            </div>
          `
              : `<span class="text-[var(--muted-foreground)] italic">N/A (n=1)</span>`
          }
        </td>
        <td class="py-2.5 px-3 font-mono">
          ${
            bRsd !== null && bRsd !== undefined
              ? `
            <div class="flex items-center justify-between gap-2">
              <span><strong class="text-[var(--primary)]">${fmtNum(bRsd, 1)}%</strong>${bSd !== null && bSd !== undefined ? ` <span class="text-[var(--foreground)]">(±${fmtNum(bSd, 2)})</span>` : ""}</span>
              <span class="text-[10px] text-[var(--muted-foreground)]">across ${p.between_k_groups || p.n_groups} means</span>
            </div>
            <div class="w-full h-2 rounded-full bg-[var(--content)] overflow-hidden mt-1">
              <div class="h-full rounded-full bg-[var(--primary)]" style="width: ${bBarPct}%"></div>
            </div>
          `
              : `<span class="text-[var(--muted-foreground)] italic">N/A (n=1 method group)</span>`
          }
        </td>
        <td class="py-2.5 px-3 font-mono text-right">${p.pooled_sd !== null && p.pooled_sd !== undefined ? `±${fmtNum(p.pooled_sd, 2)}` : "—"}</td>
        <td class="py-2.5 px-3 font-mono text-center">${flagCnt > 0 ? `<div class="inline-flex items-center gap-1.5"><span class="px-2 py-0.5 rounded font-bold badge-warn">${flagCnt}</span><button type="button" class="btn-show-me-flag btn-audit-show-me px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[var(--content)] text-[var(--primary)] border border-[var(--border)] hover:opacity-80 transition" onclick="event.stopPropagation(); window.openFlagShowMePopover && window.openFlagShowMePopover({ resource: state.resource, analysisType: '${escapeHtml(p.analysis_type || "")}', parameter: '${escapeHtml(p.parameter || "")}' }, this)" title="Show flagged replicate group in slice context">👁 Show me</button></div>` : "0"}</td>
        <td class="py-2.5 px-3"><span class="px-2 py-0.5 rounded text-[11px] font-semibold ${driverBadgeClass(p.driver_tone)}">${p.driver_badge}</span></td>
      </tr>
    `;
    })
    .join("");

  return `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
      <div>
        <h2 class="text-base font-bold text-[var(--foreground)]">Within-Replicate-Group vs. Between-Replicate-Group RSD by Parameter (${paramRows.length} Parameters)</h2>
        <p class="text-xs text-[var(--muted-foreground)]">Compares technical assay repeatability inside replicate groups (<strong>Within-Group RSD</strong>) against sample/batch/method dispersion across replicate group means (<strong>Between-Group RSD</strong>).</p>
      </div>
      <div class="overflow-x-auto max-h-[560px] overflow-y-auto border border-[var(--border)] rounded-xl">
        <table class="w-full text-left border-collapse">
          <thead class="sticky top-0 bg-[var(--card)] shadow-sm z-10">
            <tr class="text-[11px] font-semibold text-[var(--muted-foreground)] border-b border-[var(--border)]">
              <th class="py-2.5 px-3">Domain</th>
              <th class="py-2.5 px-3">Parameter (Unit)</th>
              <th class="py-2.5 px-3 text-center">Replicate Groups</th>
              <th class="py-2.5 px-3 text-right">Overall Mean</th>
              <th class="py-2.5 px-3">Within-Group RSD (Tech Repeatability)</th>
              <th class="py-2.5 px-3">Between-Group RSD (Sample / Method Spread)</th>
              <th class="py-2.5 px-3 text-right">Pooled SD</th>
              <th class="py-2.5 px-3 text-center">Flags</th>
              <th class="py-2.5 px-3">Variance Driver</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>
  `;
}

function getFilteredCuratedNotes() {
  const ins = getResourceInsights();
  const rawNotes = ((ins && ins.curated_notes) || []).filter((n) => {
    if (state.domain !== "all" && n && n.analysis_type) {
      return normalizeDomainKey(n.analysis_type) === state.domain;
    }
    return true;
  });
  if (state.portalQcMode === "all") return rawNotes;
  const matchingRecIds = new Set(
    getResourceRecords()
      .filter((r) => isRecordMatchingPortalQc(r, state.portalQcMode))
      .map((r) => String(r.record_id)),
  );
  return rawNotes.filter((n) => {
    if (!n.record_ids || !n.record_ids.length)
      return state.portalQcMode !== "qc_fail";
    return n.record_ids.some((rid) => matchingRecIds.has(String(rid)));
  });
}

function renderNotesSubtab() {
  const notes = getFilteredCuratedNotes();
  const fsList = (getActiveBundle().field_samples || []).filter(
    (fs) =>
      fs.resource_name === state.resource && stripQcAuditAnnotations(fs.note),
  );
  const psList = (getActiveBundle().prepared_samples || []).filter(
    (ps) =>
      ps.resource_name === state.resource && stripQcAuditAnnotations(ps.note),
  );

  const toneBadgeClass = (tone) => {
    if (tone === "danger") return "badge-fail";
    if (tone === "warning") return "badge-warn";
    if (tone === "success") return "badge-pass";
    return "badge-info";
  };

  const notesGrid =
    notes.length === 0
      ? `<div class="p-6 text-center text-xs text-[var(--muted-foreground)] bg-[var(--background)] rounded-xl border border-[var(--border)]">No observation notes match the active QC/Portal filter (<strong>${state.portalQcMode}</strong>) for ${state.resource}.</div>`
      : `<div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        ${notes
          .map((n) => {
            const sampleChips = (n.sample_names || [])
              .map(
                (s) =>
                  `<button onclick="inspectSampleParam('${s}', '')" class="px-2 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] font-mono text-xs hover:border-[var(--primary)]">${s}</button>`,
              )
              .join(" ");
            const recChips = (n.record_ids || [])
              .slice(0, 6)
              .map(
                (rid) =>
                  `<button onclick="jumpToRecord('${rid}')" class="px-2 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] font-mono text-xs text-[var(--primary)] hover:underline">${rid}</button>`,
              )
              .join(" ");
            return `
            <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-2">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <span class="px-2 py-0.5 rounded text-xs font-semibold ${toneBadgeClass(n.tone)}">${n.category}</span>
                <span class="text-xs font-mono text-[var(--muted-foreground)]">${n.analysis_type} · ${n.count} rec(s)</span>
              </div>
              <div class="text-xs font-mono font-bold text-[var(--foreground)] bg-[var(--card)] p-2.5 rounded-lg border border-[var(--border)] break-words">"${n.note_text}"</div>
              <div class="text-xs text-[var(--muted-foreground)] leading-relaxed"><strong class="text-[var(--foreground)]">AI Interpretation:</strong> ${n.interpretation}</div>
              ${sampleChips || recChips ? `<div class="flex flex-wrap items-center gap-1.5 pt-1">${sampleChips} ${recChips}</div>` : ""}
            </div>
          `;
          })
          .join("")}
      </div>`;

  return `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
      <div>
        <h2 class="text-base font-bold text-[var(--foreground)]">Mined Experimental Bench &amp; Field Notes Audit Trail (${notes.length} Note Groups)</h2>
        <p class="text-xs text-[var(--muted-foreground)]">Automated extraction and domain interpretation of analyst comments from <span class="font-mono">observation.note</span>, <span class="font-mono">prepared_sample.note</span>, and <span class="font-mono">field_sample.note</span>, filtered by QC/Portal mode (<strong>${state.portalQcMode}</strong>).</p>
      </div>
      ${
        fsList.length || psList.length
          ? `
        <div class="space-y-2">
          <h3 class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Field &amp; Preparation Lineage Notes (with Collection / Prep Dates &amp; GEOID)</h3>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            ${fsList.map((f) => `<div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)] text-xs"><strong class="font-mono">Field Sample ${f.name}</strong> <span class="font-mono text-[11px] text-[var(--muted-foreground)]">(Col: ${f.collected_at || "Unrecorded"} · GEOID: ${f.geoid || "—"})</span>: "${stripQcAuditAnnotations(f.note)}"</div>`).join("")}
            ${psList.map((p) => `<div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)] text-xs"><strong class="font-mono">Prepared Sample ${p.name}</strong> <span class="font-mono text-[11px] text-[var(--muted-foreground)]">(Prep: ${p.prep_date || "Unrecorded"})</span>: "${stripQcAuditAnnotations(p.note)}"</div>`).join("")}
          </div>
        </div>
      `
          : ""
      }
      ${notesGrid}
    </div>
  `;
}

function getRecordOutlierLookup() {
  const ins = getResourceInsights();
  const map = {};
  if (!ins || !ins.outlier_screening || !ins.outlier_screening.by_tab)
    return map;
  const suppress = Boolean(state.suppressTraceFlags);
  Object.values(ins.outlier_screening.by_tab).forEach((tabOut) => {
    (tabOut.replicate_groups || []).forEach((g) => {
      const isPrimary = suppress ? g.active_flagged : g.raw_flagged;
      const isSuppressed = g.below_cutoff && g.raw_flagged;
      if (!isPrimary && !isSuppressed) return;
      const sd3Set = new Set(g.sd3x_candidate_ids || []);
      (g.replicates || []).forEach((rep) => {
        const isDixonCand =
          g.dixon_candidate_id && rep.id === g.dixon_candidate_id;
        const isSd3Cand = sd3Set.has(rep.id);
        map[rep.id] = {
          isPrimary,
          isSuppressed,
          isCandidate: isDixonCand || isSd3Cand,
          isDixonCand,
          isSd3Cand,
          rawRsd20: Boolean(g.raw_rsd20),
          rawProximateSum: Boolean(g.raw_proximate_sum),
          proximateSumPct: g.proximate_sum_pct,
          hasIdentical: Boolean(g.has_identical_replicates),
          qcMixed: Boolean(g.qc_mixed),
          dixonQ: g.dixon_q,
          rsdWithin: g.rsd_within_pct,
          cutoffLabel: g.cutoff_label,
        };
      });
    });
  });
  return map;
}

function getFilteredExplorerRecords() {
  const resRecs = getResourceRecords();
  const q = state.search.trim().toLowerCase();
  return resRecs.filter((r) => {
    if (
      state.domain !== "all" &&
      r.analysis_type &&
      normalizeDomainKey(r.analysis_type) !== state.domain
    )
      return false;
    if (!isRecordMatchingPortalQc(r, state.portalQcMode)) return false;
    if (
      state.prepared_sample !== "all" &&
      r.prepared_sample !== state.prepared_sample
    )
      return false;
    if (state.experiment !== "all" && r.experiment !== state.experiment)
      return false;
    if (state.from_date || state.to_date) {
      if (window.recordMatchesDateFilter) {
        if (
          !window.recordMatchesDateFilter(
            r,
            state.date_type || "any",
            state.from_date,
            state.to_date,
          )
        )
          return false;
      } else {
        const norm = window.normalizeDateRange
          ? window.normalizeDateRange(state.from_date, state.to_date)
          : { from: state.from_date || "", to: state.to_date || "" };
        const dtType = state.date_type || "any";
        const colD = r.collected_date
          ? String(r.collected_date).slice(0, 10)
          : "";
        const runD = r.exp_date
          ? String(r.exp_date).slice(0, 10)
          : r.prep_date
            ? String(r.prep_date).slice(0, 10)
            : "";
        const candidates =
          dtType === "collected"
            ? colD
              ? [colD]
              : []
            : dtType === "run"
              ? runD
                ? [runD]
                : []
              : [colD, runD].filter(Boolean);
        if (!candidates.length) return false;
        const ok = candidates.some(
          (d) => (!norm.from || d >= norm.from) && (!norm.to || d <= norm.to),
        );
        if (!ok) return false;
      }
    }
    if (q) {
      const hay =
        `${r.record_id} ${r.analysis_type} ${r.prepared_sample} ${r.field_sample} ${r.experiment} ${r.parameter} ${r.note} ${r.pt_method} ${r.eh_method} ${r.vessel} ${r.well_or_block} ${r.collected_date} ${r.prep_date} ${r.geoid} ${r.county_name}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderExplorerSubtab() {
  const filtered = getFilteredExplorerRecords();
  const outlierMap = getRecordOutlierLookup();
  const flagFiltered = filtered.filter((r) => {
    const info = outlierMap[r.record_id];
    if (state.explorerFlagFilter === "flagged") return info && info.isPrimary;
    if (state.explorerFlagFilter === "candidate")
      return info && info.isPrimary && info.isCandidate;
    if (state.explorerFlagFilter === "suppressed")
      return info && info.isSuppressed;
    if (state.explorerFlagFilter === "has_note")
      return Boolean(stripQcAuditAnnotations(r.note));
    if (state.explorerFlagFilter === "reviewed") {
      const entry = DECISIONS_STORE[makeRecordDecisionKey(r.record_id)];
      return Boolean(
        entry &&
        (entry.decision !== "pending" || (entry.note && entry.note.trim())),
      );
    }
    return true;
  });

  const inFlaggedCnt = filtered.filter(
    (r) => outlierMap[r.record_id] && outlierMap[r.record_id].isPrimary,
  ).length;
  const candCnt = filtered.filter(
    (r) =>
      outlierMap[r.record_id] &&
      outlierMap[r.record_id].isPrimary &&
      outlierMap[r.record_id].isCandidate,
  ).length;
  const suppCnt = filtered.filter(
    (r) => outlierMap[r.record_id] && outlierMap[r.record_id].isSuppressed,
  ).length;
  const noteCnt = filtered.filter((r) =>
    Boolean(stripQcAuditAnnotations(r.note)),
  ).length;
  const revCnt = filtered.filter((r) => {
    const entry = DECISIONS_STORE[makeRecordDecisionKey(r.record_id)];
    return Boolean(
      entry &&
      (entry.decision !== "pending" || (entry.note && entry.note.trim())),
    );
  }).length;

  const expFilterBtns = [
    { id: "all", label: `All Records (${filtered.length})` },
    { id: "flagged", label: `⚑ In Flagged Group (${inFlaggedCnt})` },
    { id: "candidate", label: `★ Extreme Candidate (${candCnt})` },
    { id: "suppressed", label: `Trace Suppressed (${suppCnt})` },
    { id: "has_note", label: `Has Bench Note (${noteCnt})` },
    { id: "reviewed", label: `⚖️ Reviewed (${revCnt})` },
  ];

  const groupSiblingsMap = {};
  getResourceRecords().forEach((rec) => {
    const gKey = `${rec.analysis_type || ""}||${rec.prepared_sample || ""}||${rec.experiment || ""}||${rec.parameter || ""}`;
    if (!groupSiblingsMap[gKey]) groupSiblingsMap[gKey] = [];
    groupSiblingsMap[gKey].push(rec.record_id);
  });

  const rowsHtml = flagFiltered
    .slice(0, 600)
    .map((r) => {
      const info = outlierMap[r.record_id];
      let statCell = '<span class="text-[var(--muted-foreground)]">—</span>';
      if (info) {
        if (info.isSuppressed && state.suppressTraceFlags) {
          statCell = `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-info">Trace (${info.cutoffLabel})</span>`;
        } else if (info.isCandidate) {
          const tags = [];
          if (info.isDixonCand) tags.push(`⚑ Dixon Outlier`);
          if (info.isSd3Cand) tags.push(`⚑ >3×SD_pooled`);
          statCell = `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold badge-warn ring-1 ring-amber-500" title="Dixon Q=${fmtNum(info.dixonQ, 2)} · Within-RSD ${fmtNum(info.rsdWithin, 1)}%">${tags.join(" · ")}</span>`;
        } else if (info.isPrimary) {
          const pillLabel = info.rawRsd20
            ? "⚑ RSD &gt; 20%"
            : info.rawProximateSum
              ? `⚑ Proximate Sum (${fmtNum(info.proximateSumPct, 1)}%)`
              : "⚑ Outlier Flag";
          statCell = `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-warn" title="Within-group RSD ${fmtNum(info.rsdWithin, 1)}%">${pillLabel}</span>`;
        }
      }
      const qcHtml =
        r.qc_status === "pass"
          ? `<span class="badge-pass px-2 py-0.5 text-xs font-mono font-semibold rounded">PASS</span>`
          : `<span class="badge-fail px-2 py-0.5 text-xs font-mono font-semibold rounded">FAIL</span>`;

      const recKey = makeRecordDecisionKey(r.record_id);
      const dEntry = getDecisionEntry(recKey);
      const safeKeyAttr = recKey.replace(/"/g, "&quot;").replace(/'/g, "\'");
      const gKey = `${r.analysis_type || ""}||${r.prepared_sample || ""}||${r.experiment || ""}||${r.parameter || ""}`;
      const groupRecIdsArr = groupSiblingsMap[gKey] || [r.record_id];
      const groupRecIdsStr = groupRecIdsArr.join("|");
      const metaPayload = encodeURIComponent(
        JSON.stringify({
          scope: "replicate_group",
          triage_scope: "group",
          resource_name: r.resource_name,
          record_id: r.record_id,
          dixon_candidate_id: r.record_id,
          record_ids: groupRecIdsStr,
          all_group_record_ids: groupRecIdsStr,
          n: groupRecIdsArr.length,
          analysis_type: r.analysis_type,
          prepared_sample: r.prepared_sample,
          field_sample: r.field_sample || "",
          collected_date: r.collected_date || "",
          geoid: r.geoid || "",
          prep_date: r.prep_date || "",
          exp_date: r.exp_date || "",
          experiment: r.experiment,
          parameter: r.parameter,
          value: r.value,
          unit: r.unit || "",
          qc_status: r.qc_status,
          target_label: `${r.prepared_sample} (${r.experiment})`,
        }),
      );

      return `
      <tr class="border-t border-[var(--border)] hover:bg-[var(--background)] text-xs align-top">
        <td class="py-2 px-2.5 font-mono font-semibold"><div class="flex items-center gap-1"><button type="button" onclick="window.auditPage2PointOrGroup('${metaPayload}')" title="Click to select Entire Replicate Group (default) or Single Point Only (${r.record_id})" class="hover:text-[var(--primary)] underline decoration-dotted">⚑ ${r.record_id}</button></div></td>
        <td class="py-2 px-2.5">${r.analysis_type}</td>
        <td class="py-2 px-2.5 font-mono">
          <div class="font-semibold text-[var(--primary)]">${r.prepared_sample}</div>
          <div class="text-[10px] text-[var(--muted-foreground)]">FS: ${r.field_sample || "—"}</div>
        </td>
        <td class="py-2 px-2.5 font-mono text-[11px]">
          <div>Col: <span class="text-[var(--foreground)]">${r.collected_date || "—"}</span></div>
          <div class="text-[10px] text-[var(--muted-foreground)]">GEOID: ${r.geoid ? (r.county_name ? `${r.geoid} (${r.county_name})` : r.geoid) : "—"}</div>
        </td>
        <td class="py-2 px-2.5 font-mono text-[11px]">
          <div>Prep: <span class="text-[var(--foreground)]">${r.prep_date || "—"}</span></div>
          <div class="text-[10px] text-[var(--muted-foreground)]">Run: ${r.exp_date || "—"}</div>
        </td>
        <td class="py-2 px-2.5 font-mono">${r.experiment}</td>
        <td class="py-2 px-2.5 font-mono font-semibold">${r.parameter || "—"}</td>
        <td class="py-2 px-2.5 font-mono text-right font-bold">${r.value !== null ? fmtNum(r.value, 3) : "—"} <span class="font-normal text-[10px] text-[var(--muted-foreground)]">${r.unit || ""}</span></td>
        <td class="py-2 px-2.5 text-center whitespace-nowrap">${statCell}</td>
        <td class="py-2 px-2.5 text-center">${qcHtml}</td>
        <td class="py-2 px-2.5 text-[var(--muted-foreground)] max-w-[160px] truncate" title="${stripQcAuditAnnotations(r.note).replace(/"/g, "&quot;")}">${stripQcAuditAnnotations(r.note)}</td>
        <td class="py-2 px-2.5 min-w-[250px] space-y-1">
          <select onchange="handleDecisionChange('${safeKeyAttr}', this.value, '${metaPayload}')" class="w-full rounded px-1.5 py-1 text-[11px] font-semibold border border-[var(--border)]">
            ${DECISION_OPTIONS.map((o) => `<option value="${o.value}" ${dEntry.decision === o.value ? "selected" : ""}>${o.label}</option>`).join("")}
          </select>
          <input type="text" value="${(dEntry.note || "").replace(/"/g, "&quot;")}" onchange="handleDecisionNote('${safeKeyAttr}', this.value, '${metaPayload}')" placeholder="Reviewer note..." class="w-full rounded px-1.5 py-1 text-[11px] border border-[var(--border)] font-mono" />
          <div class="flex items-center gap-1">
            <input type="email" value="${(window.getDefaultAssigneeEmail ? window.getDefaultAssigneeEmail(dEntry.assigned_to_email) : dEntry.assigned_to_email || "").replace(/"/g, "&quot;")}" onchange="handleDecisionAssignee('${safeKeyAttr}', this.value, '${metaPayload}')" placeholder="Assign to email..." class="flex-1 rounded px-1.5 py-0.5 text-[10px] border border-[var(--border)] font-mono" />
            <button type="button" onclick="window.auditPage2PointOrGroup('${metaPayload}')" title="Open Audit Finding Modal (Entire Replicate Group default vs Single Point Only)" class="px-1.5 py-0.5 rounded text-[10px] font-bold badge-warn hover:opacity-90">⚑ Audit</button>
            <button type="button" onclick="approveAndSyncDecision('${safeKeyAttr}', '${metaPayload}')" class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90">⚡ Sync</button>
          </div>
        </td>
      </tr>
    `;
    })
    .join("");

  return `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-3.5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-bold text-[var(--foreground)]">Complete ${state.resource.toUpperCase()} Record Explorer (${flagFiltered.length} matching records)</h2>
          <p class="text-xs text-[var(--muted-foreground)]">Includes Collection Date, GEOID, Sample Prep/Run Date, Statistical Snapshot status, and per-record Analyst QC Review decisions &amp; email task assignment.</p>
        </div>
        <input id="flt-search-input" type="text" value="${state.search.replace(/"/g, "&quot;")}" oninput="updateSearch(this.value)" placeholder="Search record ID, parameter, GEOID, date, note..." class="rounded-lg px-3 py-1.5 text-xs border min-w-[260px]" />
      </div>
      <div class="flex flex-wrap items-center gap-1.5">
        ${expFilterBtns
          .map(
            (b) => `
          <button onclick="setExplorerFlagFilter('${b.id}')" class="px-2.5 py-1 rounded-lg text-xs font-semibold transition border ${state.explorerFlagFilter === b.id ? "bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)]" : "bg-[var(--background)] text-[var(--muted-foreground)] border-[var(--border)] hover:text-[var(--foreground)]"}">${b.label}</button>
        `,
          )
          .join("")}
      </div>
      <div class="overflow-x-auto max-h-[560px] overflow-y-auto border border-[var(--border)] rounded-lg">
        <table class="w-full text-left border-collapse">
          <thead class="sticky top-0 bg-[var(--card)] shadow-sm z-10">
            <tr class="text-xs font-semibold text-[var(--muted-foreground)] border-b border-[var(--border)]">
              <th class="py-2 px-2.5">Record ID</th>
              <th class="py-2 px-2.5">Analysis Type</th>
              <th class="py-2 px-2.5">Sample Lineage</th>
              <th class="py-2 px-2.5">Collected &amp; GEOID</th>
              <th class="py-2 px-2.5">Prep &amp; Run Date</th>
              <th class="py-2 px-2.5">Exp</th>
              <th class="py-2 px-2.5">Parameter</th>
              <th class="py-2 px-2.5 text-right">Value</th>
              <th class="py-2 px-2.5 text-center">Statistical Snapshot</th>
              <th class="py-2 px-2.5 text-center">QC</th>
              <th class="py-2 px-2.5">Bench Note</th>
              <th class="py-2 px-2.5">⚖️ Analyst Decision &amp; Assignee</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>
  `;
}

function getFilteredQueueEntries() {
  const allEntries = Object.values(DECISIONS_STORE);
  const currentAnalystEmail =
    window.BioCirvQcClient &&
    window.BioCirvQcClient.getUser() &&
    window.BioCirvQcClient.getUser().email
      ? String(window.BioCirvQcClient.getUser().email).toLowerCase()
      : "";
  return allEntries.filter((e) => {
    if (
      state.queueResourceScope === "current" &&
      e.resource_name &&
      e.resource_name !== state.resource
    ) {
      return false;
    }
    const entryStatus = e.status || (e.synced_to_gsheet ? "approved" : "open");
    if (
      state.queueStatusFilter !== "all" &&
      entryStatus !== state.queueStatusFilter
    ) {
      return false;
    }
    const entryScope =
      e.scope ||
      (e.triage_scope === "single" ? "single_record" : "replicate_group");
    if (
      state.queueScopeFilter !== "all" &&
      entryScope !== state.queueScopeFilter
    ) {
      return false;
    }
    const assignee = String(e.assigned_to_email || "")
      .trim()
      .toLowerCase();
    if (state.queueAssigneeFilter === "mine") {
      if (!currentAnalystEmail || assignee !== currentAnalystEmail)
        return false;
    } else if (state.queueAssigneeFilter === "unassigned") {
      if (assignee !== "") return false;
    } else if (state.queueAssigneeFilter === "custom_email") {
      const qEmail = String(state.queueAssigneeEmail || "")
        .trim()
        .toLowerCase();
      if (qEmail && !assignee.includes(qEmail)) return false;
    }
    return true;
  });
}

function renderReviewQueueSubtab() {
  const allEntries = Object.values(DECISIONS_STORE);
  const filteredEntries = getFilteredQueueEntries();
  const currentAnalystEmail =
    window.BioCirvQcClient &&
    window.BioCirvQcClient.getUser() &&
    window.BioCirvQcClient.getUser().email
      ? String(window.BioCirvQcClient.getUser().email)
      : "";
  const openCnt = allEntries.filter(
    (e) => (e.status || "open") === "open",
  ).length;
  const approvedCnt = allEntries.filter(
    (e) => e.status === "approved" || e.synced_to_gsheet,
  ).length;
  const adhocCnt = allEntries.filter(
    (e) => e.scope === "ad_hoc_finding",
  ).length;
  const assignedToMeCnt = currentAnalystEmail
    ? allEntries.filter(
        (e) =>
          String(e.assigned_to_email || "").toLowerCase() ===
          currentAnalystEmail.toLowerCase(),
      ).length
    : 0;

  const rowsHtml =
    filteredEntries.length === 0
      ? `
      <div class="p-8 text-center text-xs text-[var(--muted-foreground)] bg-[var(--background)] rounded-xl border border-[var(--border)]">
        No review queue entries match the current filters. Submit an ad-hoc finding with <strong>+ Submit Audit Finding</strong> or record a decision on Subtab 1 or Subtab 4.
      </div>
    `
      : `
      <div class="overflow-x-auto max-h-[600px] overflow-y-auto border border-[var(--border)] rounded-xl">
        <table class="w-full text-left border-collapse text-xs">
          <thead class="sticky top-0 bg-[var(--card)] shadow-sm z-10 border-b border-[var(--border)] text-[11px] text-[var(--muted-foreground)]">
            <tr>
              <th class="py-2.5 px-3">Status &amp; Sync</th>
              <th class="py-2.5 px-3">Scope &amp; Source</th>
              <th class="py-2.5 px-3">Resource &amp; Target</th>
              <th class="py-2.5 px-3">Domain &amp; Parameter</th>
              <th class="py-2.5 px-3 min-w-[200px]">Assigned To (Email)</th>
              <th class="py-2.5 px-3 min-w-[250px]">Decision &amp; Rationale Note</th>
              <th class="py-2.5 px-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${filteredEntries
              .map((e) => {
                const safeKeyAttr = (e.key || "")
                  .replace(/"/g, "&quot;")
                  .replace(/'/g, "\'");
                const entryStatus =
                  e.status || (e.synced_to_gsheet ? "approved" : "open");
                const statusBadge =
                  entryStatus === "approved"
                    ? `<span class="px-2 py-0.5 rounded text-[10px] font-mono font-semibold badge-pass">✓ Approved &amp; Synced</span>`
                    : entryStatus === "reverted"
                      ? `<span class="px-2 py-0.5 rounded text-[10px] font-mono font-semibold badge-info">↩ Reverted</span>`
                      : `<span class="px-2 py-0.5 rounded text-[10px] font-mono font-semibold badge-warn">⏳ Open / Needs Triage</span>`;
                const scopeLabel =
                  e.scope === "ad_hoc_finding"
                    ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-warn">Ad-Hoc Finding</span>`
                    : e.triage_scope === "single" || e.scope === "single_record"
                      ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono badge-info">Single Record</span>`
                      : `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--border)]">Whole Group</span>`;
                const metaPayload = encodeURIComponent(JSON.stringify(e));
                return `
                <tr class="border-t border-[var(--border)] hover:bg-[var(--background)] align-top">
                  <td class="py-2.5 px-3 space-y-1">
                    <div>${statusBadge}</div>
                    <div class="text-[10px] font-mono text-[var(--muted-foreground)]">${e.updated_at || ""}</div>
                    ${e.reviewer_email ? `<div class="text-[10px] font-mono text-[var(--muted-foreground)]">By: ${e.reviewer_email}</div>` : ""}
                  </td>
                  <td class="py-2.5 px-3 space-y-1">
                    <div>${scopeLabel}</div>
                    ${e.anomaly_Category ? `<div class="text-[10px] font-mono text-[var(--muted-foreground)]">${e.anomaly_Category}</div>` : ""}
                  </td>
                  <td class="py-2.5 px-3">
                    <div class="font-semibold text-[var(--foreground)]">${e.resource_name || "—"}</div>
                    <div class="font-mono text-[11px] text-[var(--primary)]">${e.target_label || e.prepared_sample || e.record_id || "—"}</div>
                    ${e.record_ids ? `<div class="font-mono text-[10px] text-[var(--muted-foreground)] truncate max-w-[180px]" title="${e.record_ids}">Recs: ${e.record_ids}</div>` : ""}
                  </td>
                  <td class="py-2.5 px-3">
                    <div class="text-[11px] font-semibold">${e.analysis_type || "—"}</div>
                    <div class="font-mono text-[11px] text-[var(--muted-foreground)]">${e.parameter || "—"}</div>
                  </td>
                  <td class="py-2.5 px-3 space-y-1 min-w-[200px]">
                    <input type="email" value="${(window.getDefaultAssigneeEmail ? window.getDefaultAssigneeEmail(e.assigned_to_email) : e.assigned_to_email || "").replace(/"/g, "&quot;")}" onchange="assignQueueEntryEmail('${safeKeyAttr}', this.value)" placeholder="Assign to email..." class="w-full rounded px-2 py-1 text-[11px] border border-[var(--border)] font-mono" />
                    ${currentAnalystEmail ? `<button type="button" onclick="assignQueueEntryEmail('${safeKeyAttr}', '${currentAnalystEmail.replace(/'/g, "\'")}')" class="px-1.5 py-0.5 rounded text-[10px] bg-[var(--secondary)] text-[var(--primary)] border border-[var(--border)] hover:border-[var(--primary)]">👤 Assign to Me</button>` : ""}
                  </td>
                  <td class="py-2.5 px-3 space-y-1 min-w-[250px]">
                    <select onchange="handleDecisionChange('${safeKeyAttr}', this.value, '${metaPayload}')" class="w-full rounded px-2 py-1 text-xs font-semibold border border-[var(--border)]">
                      ${DECISION_OPTIONS.map((o) => `<option value="${o.value}" ${e.decision === o.value ? "selected" : ""}>${o.label}</option>`).join("")}
                    </select>
                    <input type="text" value="${(e.note || "").replace(/"/g, "&quot;")}" onchange="handleDecisionNote('${safeKeyAttr}', this.value, '${metaPayload}')" placeholder="Reviewer note..." class="w-full rounded px-2 py-1 text-xs border border-[var(--border)] font-mono" />
                  </td>
                  <td class="py-2.5 px-3 text-right space-y-1 whitespace-nowrap">
                    <div>
                      <button type="button" onclick="approveAndSyncDecision('${safeKeyAttr}', '${metaPayload}')" class="px-2.5 py-1 rounded text-[11px] font-bold bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90">⚡ Approve &amp; Sync</button>
                    </div>
                    <div class="flex items-center justify-end gap-1">
                      ${e.api_decision_id ? `<button type="button" onclick="revertQueueItemByKey('${safeKeyAttr}')" class="px-2 py-0.5 rounded text-[10px] font-semibold badge-info hover:opacity-80">↩ Revert</button>` : ""}
                      <button type="button" onclick="removeDecisionEntry('${safeKeyAttr}')" class="px-2 py-0.5 rounded text-[10px] font-semibold badge-fail hover:opacity-80">Remove</button>
                    </div>
                  </td>
                </tr>
              `;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    `;

  return `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-bold text-[var(--foreground)]">5. Unified Analyst Review Queue &amp; Audit Ledger (${filteredEntries.length} shown of ${allEntries.length} total)</h2>
          <p class="text-xs text-[var(--muted-foreground)]">Manage statistical outlier flags, whole-replicate-group vs. single-record flips, and ad-hoc audit findings. Assign tasks to team members by email address and approve write-backs to Google Sheets &amp; PostgreSQL.</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" onclick="openSubmitFindingModal({ resource_name: state.resource, analysis_type: (DOMAIN_DEFS.find(d => d.key === state.domain) || {}).analysisType || (state.domain === 'all' ? 'Proximate Analysis' : state.domain) })" class="px-3 py-1.5 rounded-lg text-xs font-semibold badge-warn hover:opacity-90">
            + Submit Audit Finding
          </button>
          <button type="button" onclick="syncReviewQueueWithApi()" class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:border-[var(--primary)]">
            🔄 Sync with /v1/qc API
          </button>
          <button type="button" onclick="batchApproveFilteredQueue()" class="px-3 py-1.5 rounded-lg text-xs font-bold bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90">
            ⚡ Batch Approve Filtered (${filteredEntries.length})
          </button>
        </div>
      </div>

      <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
          <div class="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">Open / Pending Triage</div>
          <div class="text-lg font-bold font-mono text-amber-500 mt-0.5">${openCnt}</div>
        </div>
        <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
          <div class="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">Approved &amp; GSheet Synced</div>
          <div class="text-lg font-bold font-mono text-emerald-500 mt-0.5">${approvedCnt}</div>
        </div>
        <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
          <div class="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">Ad-Hoc Audit Findings</div>
          <div class="text-lg font-bold font-mono text-[var(--primary)] mt-0.5">${adhocCnt}</div>
        </div>
        <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
          <div class="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">👤 Assigned to Me</div>
          <div class="text-lg font-bold font-mono text-[var(--foreground)] mt-0.5">${assignedToMeCnt}</div>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2.5 bg-[var(--background)] p-3 rounded-xl border border-[var(--border)] text-xs">
        <div class="flex items-center gap-1.5">
          <label class="font-semibold text-[var(--muted-foreground)]">Resource:</label>
          <select onchange="setQueueFilter('queueResourceScope', this.value)" class="rounded px-2 py-1 text-xs border border-[var(--border)] font-semibold">
            <option value="all" ${state.queueResourceScope === "all" ? "selected" : ""}>All Resources (${allEntries.length})</option>
            <option value="current" ${state.queueResourceScope === "current" ? "selected" : ""}>Current Resource: ${state.resource.toUpperCase()}</option>
          </select>
        </div>
        <div class="flex items-center gap-1.5">
          <label class="font-semibold text-[var(--muted-foreground)]">Status:</label>
          <select onchange="setQueueFilter('queueStatusFilter', this.value)" class="rounded px-2 py-1 text-xs border border-[var(--border)] font-semibold">
            <option value="all" ${state.queueStatusFilter === "all" ? "selected" : ""}>All Statuses</option>
            <option value="open" ${state.queueStatusFilter === "open" ? "selected" : ""}>⏳ Open / Needs Triage</option>
            <option value="approved" ${state.queueStatusFilter === "approved" ? "selected" : ""}>✓ Approved &amp; Synced</option>
            <option value="reverted" ${state.queueStatusFilter === "reverted" ? "selected" : ""}>↩ Reverted</option>
          </select>
        </div>
        <div class="flex items-center gap-1.5">
          <label class="font-semibold text-[var(--muted-foreground)]">Scope:</label>
          <select onchange="setQueueFilter('queueScopeFilter', this.value)" class="rounded px-2 py-1 text-xs border border-[var(--border)] font-semibold">
            <option value="all" ${state.queueScopeFilter === "all" ? "selected" : ""}>All Scopes</option>
            <option value="ad_hoc_finding" ${state.queueScopeFilter === "ad_hoc_finding" ? "selected" : ""}>Ad-Hoc Findings</option>
            <option value="replicate_group" ${state.queueScopeFilter === "replicate_group" ? "selected" : ""}>Whole Replicate Group</option>
            <option value="single_record" ${state.queueScopeFilter === "single_record" ? "selected" : ""}>Single Record</option>
          </select>
        </div>
        <div class="flex items-center gap-1.5">
          <label class="font-semibold text-[var(--muted-foreground)]">Assigned Email:</label>
          <select onchange="setQueueFilter('queueAssigneeFilter', this.value)" class="rounded px-2 py-1 text-xs border border-[var(--border)] font-semibold">
            <option value="all" ${state.queueAssigneeFilter === "all" ? "selected" : ""}>All Assignees</option>
            <option value="mine" ${state.queueAssigneeFilter === "mine" ? "selected" : ""}>👤 Assigned to Me (${currentAnalystEmail || "Sign In"})</option>
            <option value="unassigned" ${state.queueAssigneeFilter === "unassigned" ? "selected" : ""}>Unassigned Only</option>
            <option value="custom_email" ${state.queueAssigneeFilter === "custom_email" ? "selected" : ""}>Filter by Email Address...</option>
          </select>
          ${
            state.queueAssigneeFilter === "custom_email"
              ? `
            <input type="email" value="${(state.queueAssigneeEmail || "").replace(/"/g, "&quot;")}" oninput="setQueueFilter('queueAssigneeEmail', this.value)" placeholder="Type email..." class="rounded px-2 py-1 text-xs border border-[var(--border)] font-mono" />
          `
              : ""
          }
        </div>
      </div>

      ${rowsHtml}
    </div>
  `;
}

function syncUrl(opts = { push: false }) {
  try {
    const u = new URL(window.location.href);
    if (state.resource) {
      u.searchParams.set("resource", state.resource);
    } else {
      u.searchParams.delete("resource");
    }
    if (state.domain && state.domain !== "all") {
      u.searchParams.set("domain", state.domain);
    } else {
      u.searchParams.delete("domain");
    }
    if (state.subtab && state.subtab !== "outliers") {
      u.searchParams.set("subtab", state.subtab);
    } else {
      u.searchParams.delete("subtab");
    }
    if (state.portalQcMode && state.portalQcMode !== "qc_pass") {
      u.searchParams.set("portal_qc", state.portalQcMode);
    } else {
      u.searchParams.delete("portal_qc");
    }
    if (state.outlierFilterMode && state.outlierFilterMode !== "flagged") {
      u.searchParams.set("flag", state.outlierFilterMode);
    } else {
      u.searchParams.delete("flag");
    }
    if (state.search && state.search.trim()) {
      u.searchParams.set("q", state.search.trim());
    } else {
      u.searchParams.delete("q");
    }
    const stateSnapshot = {
      resource: state.resource,
      selectedResource: state.resource,
      domain: state.domain,
      selectedDomain: state.domain,
      subtab: state.subtab,
      activeSubtab: state.subtab,
      portalQcMode: state.portalQcMode,
      outliersFilter: state.outlierFilterMode,
      outliersSearch: state.search,
    };
    if (opts && opts.push) {
      window.history.pushState(stateSnapshot, "", u.toString());
    } else {
      window.history.replaceState(stateSnapshot, "", u.toString());
    }
  } catch (_) {}
}

const SELECTION_TRAY_KEY = "biocirv_qc_selection_tray_v1";
function loadSelectionTray() {
  try {
    const raw = localStorage.getItem(SELECTION_TRAY_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch (_) {
    return [];
  }
}
function saveSelectionTray(items) {
  try {
    localStorage.setItem(SELECTION_TRAY_KEY, JSON.stringify(items));
  } catch (_) {}
}
let SELECTION_TRAY = loadSelectionTray();

window.addSelectionToTray = function (encodedPayload) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedPayload));
  } catch (_) {
    return;
  }
  const repGroupKey = window.normalizeReplicateGroupKey
    ? window.normalizeReplicateGroupKey(
        meta,
        meta.resource_name || state.resource,
      )
    : meta.replicate_group_key || "";
  const itemKey = `${repGroupKey || `${meta.resource_name || state.resource}||${meta.analysis_type || ""}||${meta.prepared_sample || ""}||${meta.experiment || ""}||${meta.parameter || ""}`}||${meta.record_id || ""}`;
  const existingIdx = SELECTION_TRAY.findIndex((x) => x.tray_key === itemKey);
  const item = {
    tray_key: itemKey,
    replicate_group_key: repGroupKey,
    resource_name: meta.resource_name || state.resource,
    analysis_type: meta.analysis_type || "",
    prepared_sample: meta.prepared_sample || "",
    prep_method: meta.prep_method || meta.group_context_label || "",
    experiment: meta.experiment || "",
    parameter: meta.parameter || "",
    record_id: meta.record_id || meta.dixon_candidate_id || "",
    all_group_record_ids:
      meta.all_group_record_ids || meta.record_ids || meta.record_id || "",
    triage_scope: meta.triage_scope === "single" ? "single" : "group",
    scope: meta.triage_scope === "single" ? "single_record" : "replicate_group",
    record_ids:
      meta.triage_scope === "single"
        ? meta.record_id || meta.dixon_candidate_id || ""
        : meta.all_group_record_ids || meta.record_ids || meta.record_id || "",
    flag_type: meta.flag_type || "stat_snapshot_flagged",
    source_label: "Page 2 — Statistical Snapshot",
    decision_status: "in_review",
    submitted_at: new Date().toISOString(),
    note: meta.note || "",
  };
  if (existingIdx >= 0) {
    SELECTION_TRAY[existingIdx] = item;
  } else {
    SELECTION_TRAY.push(item);
  }
  saveSelectionTray(SELECTION_TRAY);
  if (window.showQcToast) {
    window.showQcToast(
      `Staged ${item.prepared_sample || item.record_id} (${item.triage_scope === "group" ? "Entire Replicate Group" : "Single Point Only"}) for Audit Workbench`,
      "info",
    );
  }
};

window.toggleTrayItemScope = function (idx, scopeVal) {
  const item = SELECTION_TRAY[idx];
  if (!item) return;
  item.triage_scope = scopeVal === "single" ? "single" : "group";
  item.scope =
    item.triage_scope === "single" ? "single_record" : "replicate_group";
  item.record_ids =
    item.triage_scope === "single"
      ? item.record_id ||
        String(item.all_group_record_ids || "").split("|")[0] ||
        ""
      : item.all_group_record_ids || item.record_id || "";
  saveSelectionTray(SELECTION_TRAY);
};

window.removeTrayItem = function (idx) {
  SELECTION_TRAY.splice(idx, 1);
  saveSelectionTray(SELECTION_TRAY);
};

window.clearSelectionTray = function () {
  SELECTION_TRAY = [];
  saveSelectionTray(SELECTION_TRAY);
};

window.sendSelectionTrayToWorkbench = async function (defaultDecision) {
  if (!window.BioCirvQcClient) return;
  let sourceItems = SELECTION_TRAY;
  if (!sourceItems.length) {
    const decisionEntries = Object.values(DECISIONS_STORE || {});
    if (decisionEntries.length) {
      sourceItems = decisionEntries;
    } else {
      window.openReviewQueueSubtab();
      return;
    }
  }
  const items = sourceItems.map((it) => ({
    scope:
      it.scope ||
      (it.triage_scope === "single" ? "single_record" : "replicate_group"),
    triage_scope: it.triage_scope === "single" ? "single" : "group",
    replicate_group_key:
      it.replicate_group_key ||
      (window.normalizeReplicateGroupKey
        ? window.normalizeReplicateGroupKey(
            it,
            it.resource_name || state.resource,
          )
        : ""),
    resource_name: it.resource_name || state.resource,
    analysis_type: it.analysis_type || "",
    prepared_sample_name: it.prepared_sample || it.prepared_sample_name || "",
    prep_method: it.prep_method || "",
    experiment_name: it.experiment || it.experiment_name || "",
    parameter_name: it.parameter || it.parameter_name || "",
    flag_type: it.flag_type || "stat_snapshot_flagged",
    source_label: it.source_label || "Page 2 — Statistical Snapshot",
    decision_status: "in_review",
    record_id: it.triage_scope === "single" ? it.record_id || "" : "",
    target_record_ids: String(
      it.record_ids || it.all_group_record_ids || it.record_id || "",
    )
      .split(/[|,\s]+/)
      .map((s) => s.trim())
      .filter(Boolean),
    decision: it.decision || defaultDecision || "in_review",
    review_note: it.note || "Flagged from Page 2 — Statistical Snapshot",
    rationale_note: it.note || "Flagged from Page 2 — Statistical Snapshot",
  }));
  await window.BioCirvQcClient.exportTrayToWorkbench(
    items,
    "Page 2 — Statistical Snapshot",
  );
  await window.syncReviewQueueWithApi();
};

function render(opts = { push: false }) {
  renderDomainPills();
  renderHeaderAndKpis();
  renderDecisionBanner();
  const container = document.getElementById("qc-content");
  if (state.subtab === "outliers") container.innerHTML = renderOutliersSubtab();
  else if (state.subtab === "rsd") container.innerHTML = renderRsdSubtab();
  else if (state.subtab === "notes") container.innerHTML = renderNotesSubtab();
  else if (state.subtab === "explorer")
    container.innerHTML = renderExplorerSubtab();
  else if (state.subtab === "review_queue")
    container.innerHTML = renderReviewQueueSubtab();
  syncUrl(opts);
}

window.openReviewQueueSubtab = function () {
  state.subtab = "review_queue";
  render({ push: true });
};

window.setQueueFilter = function (field, val) {
  state[field] = val;
  render();
};

window.handleDecisionScope = function (key, triageScopeVal, encodedMeta) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedMeta));
  } catch (_) {}
  const nextScope =
    triageScopeVal === "single" ? "single_record" : "replicate_group";
  const nextRecIds =
    triageScopeVal === "single"
      ? meta.dixon_candidate_id || meta.record_id || ""
      : meta.all_group_record_ids || meta.record_ids || "";
  upsertDecisionEntry(
    key,
    {
      triage_scope: triageScopeVal,
      scope: nextScope,
      record_id: triageScopeVal === "single" ? nextRecIds : "",
      record_ids: nextRecIds,
    },
    meta,
  );
  render();
};

window.handleDecisionAssignee = function (key, emailVal, encodedMeta) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedMeta));
  } catch (_) {}
  const cur = getDecisionEntry(key);
  const cleanEmail = (emailVal || "").trim();
  const nextDecision = cur.decision || "pending";
  upsertDecisionEntry(
    key,
    {
      decision: nextDecision,
      assigned_to_email: cleanEmail,
    },
    meta,
  );
  const updated = getDecisionEntry(key);
  if (window.BioCirvQcClient) {
    if (
      updated.api_decision_id &&
      typeof window.BioCirvQcClient.assignDecision === "function"
    ) {
      window.BioCirvQcClient.assignDecision(
        updated.api_decision_id,
        cleanEmail,
      );
    } else if (
      cleanEmail &&
      typeof window.BioCirvQcClient.submitDecision === "function"
    ) {
      window.BioCirvQcClient.submitDecision({
        decision_key: key,
        replicate_group_key:
          updated.replicate_group_key ||
          meta.replicate_group_key ||
          key.replace(/^grp::/, ""),
        scope: updated.scope || "replicate_group",
        resource_name:
          updated.resource_name || meta.resource_name || state.resource,
        analysis_type:
          updated.analysis_type || meta.analysis_type || state.domain,
        parameter_name: updated.parameter || meta.parameter || "",
        prepared_sample: updated.prepared_sample || meta.prepared_sample || "",
        experiment: updated.experiment || meta.experiment || "",
        record_id: updated.record_id || meta.record_id || "",
        record_ids: updated.record_ids || meta.record_ids || "",
        decision:
          nextDecision === "pending" ? "accept_with_note" : nextDecision,
        note: updated.note || "",
        assigned_to_email: cleanEmail,
      })
        .then((res) => {
          if (res && res.decision && res.decision.id && DECISIONS_STORE[key]) {
            DECISIONS_STORE[key].api_decision_id = res.decision.id;
            DECISIONS_STORE[key].assigned_to_email = cleanEmail;
            saveDecisionsStore(DECISIONS_STORE);
          }
        })
        .catch(() => {});
    }
  }
  renderDecisionBanner();
  renderHeaderAndKpis();
};

window.assignQueueEntryEmail = function (key, emailVal) {
  const cur = DECISIONS_STORE[key];
  if (!cur) return;
  cur.assigned_to_email = (emailVal || "").trim();
  cur.updated_at = new Date().toISOString().slice(0, 19).replace("T", " ");
  DECISIONS_STORE[key] = cur;
  saveDecisionsStore(DECISIONS_STORE);
  if (cur.api_decision_id && window.BioCirvQcClient) {
    window.BioCirvQcClient.assignDecision(
      cur.api_decision_id,
      cur.assigned_to_email,
    );
  }
  render();
};

window.approveAndSyncDecision = async function (key, encodedMeta) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedMeta));
  } catch (_) {}
  if (
    window.BioCirvQcClient &&
    !window.BioCirvQcClient.hasConfirmedIdentity()
  ) {
    window.BioCirvQcClient.ensureSignedIn(() =>
      window.approveAndSyncDecision(key, encodedMeta),
    );
    return;
  }
  const cur = getDecisionEntry(key);
  const merged = {
    ...meta,
    ...cur,
    key,
    decision:
      !cur.decision || cur.decision === "pending"
        ? "exclude_qc_fail"
        : cur.decision,
    status: "approved",
    reviewer_email:
      (window.BioCirvQcClient && window.BioCirvQcClient.getUser().email) ||
      cur.reviewer_email ||
      "",
    updated_at: new Date().toISOString().slice(0, 19).replace("T", " "),
  };
  DECISIONS_STORE[key] = merged;
  saveDecisionsStore(DECISIONS_STORE);
  if (window.BioCirvQcClient) {
    const res = await window.BioCirvQcClient.approveDecisions([merged], true);
    if (res && res.ok) {
      const dec0 = res.data && res.data.decisions && res.data.decisions[0];
      const wbStatus =
        (res.data && res.data.gsheet_sync && res.data.gsheet_sync.status) ||
        (dec0 && dec0.gsheet_writeback && dec0.gsheet_writeback.status) ||
        "saved_local";
      merged.synced_to_gsheet = wbStatus === "synced";
      if (dec0 && dec0.id) {
        merged.api_decision_id = dec0.id;
      }
      DECISIONS_STORE[key] = merged;
      saveDecisionsStore(DECISIONS_STORE);
      if (window.showQcToast) {
        if (wbStatus === "synced") {
          window.showQcToast(
            `✓ Decision approved, saved to DB/CSV & synced to Google Sheets (${key})`,
            "success",
          );
        } else {
          const reason =
            (res.data &&
              res.data.gsheet_sync &&
              (res.data.gsheet_sync.reason || res.data.gsheet_sync.message)) ||
            "saved to PostgreSQL & CSV seed";
          window.showQcToast(
            `✓ Decision approved & saved to DB/CSV (GSheet status: ${wbStatus} — ${reason})`,
            "info",
          );
        }
      }
    } else if (window.showQcToast) {
      window.showQcToast(
        `⚠ Saved locally in browser; API sync returned: ${(res && res.error) || "offline"}`,
        "warn",
      );
    }
  }
  render();
};

window.revertQueueItemByKey = async function (key) {
  const cur = DECISIONS_STORE[key];
  if (!cur) return;
  if (cur.api_decision_id && window.BioCirvQcClient) {
    await window.BioCirvQcClient.revertDecision(
      cur.api_decision_id,
      "Reverted from Page 2 Review Queue",
    );
  }
  cur.status = "reverted";
  cur.synced_to_gsheet = false;
  cur.updated_at = new Date().toISOString().slice(0, 19).replace("T", " ");
  DECISIONS_STORE[key] = cur;
  saveDecisionsStore(DECISIONS_STORE);
  if (window.showQcToast) {
    window.showQcToast(`↩ Reverted decision for ${key}`, "info");
  }
  render();
};

window.batchApproveFilteredQueue = async function () {
  const entries = getFilteredQueueEntries();
  if (!entries.length) return;
  if (
    window.BioCirvQcClient &&
    !window.BioCirvQcClient.hasConfirmedIdentity()
  ) {
    window.BioCirvQcClient.ensureSignedIn(() =>
      window.batchApproveFilteredQueue(),
    );
    return;
  }
  entries.forEach((e) => {
    e.status = "approved";
    if (!e.decision || e.decision === "pending") e.decision = "exclude_qc_fail";
    e.updated_at = new Date().toISOString().slice(0, 19).replace("T", " ");
    DECISIONS_STORE[e.key] = e;
  });
  saveDecisionsStore(DECISIONS_STORE);
  if (window.BioCirvQcClient) {
    const res = await window.BioCirvQcClient.approveDecisions(entries, true);
    if (window.showQcToast) {
      if (res && res.ok) {
        window.showQcToast(
          `✓ Batch approved ${entries.length} decision(s) & persisted to DB/CSV + GSheet sync`,
          "success",
        );
      } else {
        window.showQcToast(
          `⚠ Batch approved ${entries.length} decision(s) locally`,
          "warn",
        );
      }
    }
  }
  render();
};

window.syncReviewQueueWithApi = async function () {
  if (!window.BioCirvQcClient) return;
  const res = await window.BioCirvQcClient.fetchDecisions({});
  if (res && res.ok && Array.isArray(res.decisions)) {
    res.decisions.forEach((d) => {
      const repGroupKey =
        d.replicate_group_key ||
        (window.normalizeReplicateGroupKey
          ? window.normalizeReplicateGroupKey(
              d,
              d.resource_name || state.resource,
            )
          : "");
      const k =
        d.decision_key ||
        (d.scope === "replicate_group" && repGroupKey
          ? `grp::${repGroupKey}`
          : `api::${d.id}`);
      DECISIONS_STORE[k] = {
        ...(DECISIONS_STORE[k] || {}),
        key: k,
        replicate_group_key: repGroupKey,
        api_decision_id: d.id,
        scope: d.scope || "replicate_group",
        resource_name: d.resource_name || state.resource,
        analysis_type: d.analysis_type || "",
        prepared_sample: d.prepared_sample_name || d.prepared_sample || "",
        experiment: d.experiment_name || d.experiment || "",
        record_id: d.record_id || "",
        record_ids: Array.isArray(d.target_record_ids)
          ? d.target_record_ids.join("|")
          : d.target_record_ids || "",
        parameter: d.parameter_name || d.parameter || "",
        decision: d.decision || "pending",
        status: d.status || "open",
        note: d.rationale_note || d.audit_note || "",
        assigned_to_email: d.assigned_to_email || "",
        reviewer_email: d.reviewer_email || "",
        synced_to_gsheet: Boolean(d.synced_to_gsheet),
        updated_at: (d.updated_at || d.created_at || "")
          .slice(0, 19)
          .replace("T", " "),
      };
    });
    saveDecisionsStore(DECISIONS_STORE);
    render();
  }
};

window.addEventListener("biocirv-decisions-updated", () => {
  const fromStorage = loadDecisionsStore();
  Object.keys(DECISIONS_STORE || {}).forEach((k) => {
    const mem = DECISIONS_STORE[k];
    if (!fromStorage[k]) {
      fromStorage[k] = mem;
    } else {
      if (mem.assigned_to_email && !fromStorage[k].assigned_to_email) {
        fromStorage[k].assigned_to_email = mem.assigned_to_email;
      }
      if (mem.api_decision_id && !fromStorage[k].api_decision_id) {
        fromStorage[k].api_decision_id = mem.api_decision_id;
      }
    }
  });
  DECISIONS_STORE = fromStorage;
  render();
});

window.addEventListener("biocirv-auth-changed", () => {
  render();
});

window.handleDecisionChange = function (key, decisionVal, encodedMeta) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedMeta));
  } catch (_) {}
  const prev = getDecisionEntry(key);
  const preservedEmail =
    prev && prev.assigned_to_email ? prev.assigned_to_email : "";
  upsertDecisionEntry(
    key,
    {
      decision: decisionVal,
      ...(preservedEmail ? { assigned_to_email: preservedEmail } : {}),
    },
    meta,
  );
  const updated = getDecisionEntry(key);
  if (
    decisionVal &&
    decisionVal !== "pending" &&
    window.BioCirvQcClient &&
    typeof window.BioCirvQcClient.submitDecision === "function"
  ) {
    window.BioCirvQcClient.submitDecision({
      api_decision_id: updated.api_decision_id || null,
      decision_key: key,
      replicate_group_key:
        updated.replicate_group_key ||
        meta.replicate_group_key ||
        key.replace(/^grp::/, ""),
      scope: updated.scope || "replicate_group",
      triage_scope:
        updated.triage_scope ||
        (updated.scope === "single_record" ? "single" : "group"),
      resource_name:
        updated.resource_name || meta.resource_name || state.resource,
      analysis_type:
        updated.analysis_type || meta.analysis_type || state.domain,
      parameter_name: updated.parameter || meta.parameter || "",
      prepared_sample: updated.prepared_sample || meta.prepared_sample || "",
      experiment: updated.experiment || meta.experiment || "",
      record_id: updated.record_id || meta.record_id || "",
      record_ids: updated.record_ids || meta.record_ids || "",
      flag_type: updated.flag_type || meta.flag_type || "stat_snapshot_flagged",
      source_label: "Page 2 — Statistical Snapshot",
      decision_status: "in_review",
      decision: decisionVal,
      note: updated.note || "",
      assigned_to_email: updated.assigned_to_email || preservedEmail || null,
    })
      .then((res) => {
        if (res && res.decision && res.decision.id && DECISIONS_STORE[key]) {
          DECISIONS_STORE[key].api_decision_id = res.decision.id;
          if (preservedEmail && !DECISIONS_STORE[key].assigned_to_email) {
            DECISIONS_STORE[key].assigned_to_email = preservedEmail;
          }
          saveDecisionsStore(DECISIONS_STORE);
        }
      })
      .catch(() => {});
  }
  renderDecisionBanner();
  renderHeaderAndKpis();
};

window.handleDecisionNote = function (key, noteVal, encodedMeta) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedMeta));
  } catch (_) {}
  const cur = getDecisionEntry(key);
  const nextDecision =
    cur.decision === "pending" && noteVal.trim() ? "keep" : cur.decision;
  upsertDecisionEntry(key, { decision: nextDecision, note: noteVal }, meta);
  renderDecisionBanner();
  renderHeaderAndKpis();
};

window.appendRationaleChip = function (key, chipText, encodedMeta) {
  let meta = {};
  try {
    meta = JSON.parse(decodeURIComponent(encodedMeta));
  } catch (_) {}
  const cur = getDecisionEntry(key);
  const existingNote = (cur.note || "").trim();
  const nextNote = existingNote
    ? existingNote.includes(chipText)
      ? existingNote
      : `${existingNote}; ${chipText}`
    : chipText;
  const nextDecision =
    cur.decision === "pending" ? "exclude_qc_fail" : cur.decision;
  upsertDecisionEntry(key, { decision: nextDecision, note: nextNote }, meta);
  render();
};

window.removeDecisionEntry = function (key) {
  delete DECISIONS_STORE[key];
  saveDecisionsStore(DECISIONS_STORE);
  render();
};

window.toggleDecisionQueueTable = function () {
  state.showDecisionQueueTable = !state.showDecisionQueueTable;
  renderDecisionBanner();
};

window.clearAllDecisions = function () {
  DECISIONS_STORE = {};
  saveDecisionsStore(DECISIONS_STORE);
  render();
};

window.exportDecisionsCsv = function () {
  const entries = Object.values(DECISIONS_STORE);
  const cols = [
    "key",
    "scope",
    "triage_scope",
    "status",
    "resource_name",
    "analysis_type",
    "prepared_sample",
    "field_sample",
    "collected_date",
    "geoid",
    "prep_date",
    "experiment",
    "record_id",
    "parameter",
    "unit",
    "n",
    "mean",
    "sd",
    "rsd_within_pct",
    "dixon_q",
    "dixon_candidate_id",
    "record_ids",
    "decision",
    "assigned_to_email",
    "note",
    "updated_at",
  ];
  const csv = [
    cols.join(","),
    ...entries.map((e) =>
      cols.map((c) => `"${String(e[c] ?? "").replace(/"/g, '""')}"`).join(","),
    ),
  ].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `biocirv_qc_review_decisions_${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
};

window.exportDecisionsJson = function () {
  const entries = Object.values(DECISIONS_STORE);
  const blob = new Blob([JSON.stringify(entries, null, 2)], {
    type: "application/json;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `biocirv_qc_review_decisions_${new Date().toISOString().slice(0, 10)}.json`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
};

window.selectResource = function (resName) {
  if (!RECORDS_BY_RESOURCE[resName]) return;
  state.resource = resName;
  state.prepared_sample = "all";
  state.experiment = "all";
  state.search = "";
  initResourceSwitcher();
  initFiltersForResource();
  render({ push: true });
};

window.setDomain = function (d) {
  const norm = d === "all" ? "all" : normalizeDomainKey(d);
  state.domain = DOMAIN_LABELS[norm] ? norm : "all";
  render({ push: true });
};

window.setOutlierFilterMode = function (mode) {
  state.outlierFilterMode = mode;
  render({ push: false });
};

window.setExplorerFlagFilter = function (mode) {
  state.explorerFlagFilter = mode;
  render({ push: false });
};

window.updateSearch = function (val) {
  state.search = val;
  render({ push: false });
  const inp = document.getElementById("flt-search-input");
  if (inp) {
    inp.focus();
    inp.setSelectionRange(inp.value.length, inp.value.length);
  }
};

window.jumpToRecord = function (recId) {
  if (state.domain !== "all") {
    const targetRec = getResourceRecords().find(
      (r) => String(r.record_id) === String(recId),
    );
    if (
      targetRec &&
      targetRec.analysis_type &&
      normalizeDomainKey(targetRec.analysis_type) !== state.domain
    ) {
      state.domain = "all";
    }
  }
  state.search = recId;
  state.explorerFlagFilter = "all";
  state.subtab = "explorer";
  render({ push: true });
};

window.inspectSampleParam = function (sampleName, paramName) {
  state.prepared_sample = sampleName || "all";
  document.getElementById("flt-prepared-sample").value = state.prepared_sample;
  state.search = paramName || "";
  state.explorerFlagFilter = "all";
  state.subtab = "explorer";
  render({ push: true });
};

window.auditPage2PointOrGroup = function (encodedPayload) {
  if (!window.openSubmitFindingModal) return;
  try {
    const pf = JSON.parse(decodeURIComponent(encodedPayload));
    const rawScope = String(pf.scope || pf.triage_scope || "").toLowerCase();
    // prettier-ignore
    if (rawScope === "single" || rawScope === "single_record" || pf.prefer_single === true) {
      pf.triage_scope = "single";
    } else {
      pf.triage_scope = "group";
    }
    pf.flag_type = pf.flag_type || "stat_snapshot_flagged";
    pf.source_label = pf.source_label || "Page 2 — Statistical Snapshot";
    pf.decision_status = pf.decision_status || "in_review";
    window.openSubmitFindingModal(pf);
  } catch (_) {}
};

document
  .getElementById("flt-resource")
  .addEventListener("change", (e) => window.selectResource(e.target.value));
document.getElementById("btn-prev-res").addEventListener("click", () => {
  const idx = ACTIVE_RESOURCES.indexOf(state.resource);
  window.selectResource(
    ACTIVE_RESOURCES[
      (idx - 1 + ACTIVE_RESOURCES.length) % ACTIVE_RESOURCES.length
    ],
  );
});
document.getElementById("btn-next-res").addEventListener("click", () => {
  const idx = ACTIVE_RESOURCES.indexOf(state.resource);
  window.selectResource(ACTIVE_RESOURCES[(idx + 1) % ACTIVE_RESOURCES.length]);
});
document.getElementById("flt-portal-qc").addEventListener("change", (e) => {
  state.portalQcMode = e.target.value;
  render();
});
document
  .getElementById("flt-prepared-sample")
  .addEventListener("change", (e) => {
    state.prepared_sample = e.target.value;
    render();
  });
document.getElementById("flt-experiment").addEventListener("change", (e) => {
  state.experiment = e.target.value;
  render();
});
const fltDateTypeEl = document.getElementById("flt-date-type");
const fltFromDateEl = document.getElementById("flt-from-date");
const fltToDateEl = document.getElementById("flt-to-date");
if (fltDateTypeEl) {
  fltDateTypeEl.addEventListener("change", (e) => {
    state.date_type = e.target.value;
    render();
  });
}
if (window.initDateFilterInputs) {
  window.initDateFilterInputs(
    "flt-from-date",
    "flt-to-date",
    "flt-date-type",
    "flt-date-clear",
    (fromVal, toVal, typeVal) => {
      state.from_date = fromVal;
      state.to_date = toVal;
      if (typeVal) state.date_type = typeVal;
      render();
    },
  );
} else {
  if (fltFromDateEl) {
    ["change", "input"].forEach((evt) =>
      fltFromDateEl.addEventListener(evt, (e) => {
        state.from_date = e.target.value;
        render();
      }),
    );
  }
  if (fltToDateEl) {
    ["change", "input"].forEach((evt) =>
      fltToDateEl.addEventListener(evt, (e) => {
        state.to_date = e.target.value;
        render();
      }),
    );
  }
}
document
  .getElementById("chk-suppress-trace")
  .addEventListener("change", (e) => {
    state.suppressTraceFlags = e.target.checked;
    render({ push: false });
  });
const sidebarFlagSelectEl = document.getElementById("flt-sidebar-flag-type");
if (sidebarFlagSelectEl) {
  sidebarFlagSelectEl.addEventListener("change", (e) => {
    state.outlierFilterMode = e.target.value;
    render({ push: false });
  });
}
const sidebarBlindChkEl = document.getElementById("chk-sidebar-blind-mode");
if (sidebarBlindChkEl) {
  sidebarBlindChkEl.checked = Boolean(state.anonymizeAnalyst);
  sidebarBlindChkEl.addEventListener("change", (e) => {
    state.anonymizeAnalyst = Boolean(e.target.checked);
    document.body.classList.toggle(
      "blind-analyst-mode",
      state.anonymizeAnalyst,
    );
    render({ push: false });
  });
}
const sidebarSearchInputEl = document.getElementById("sidebar-search-input");
if (sidebarSearchInputEl) {
  sidebarSearchInputEl.value = state.search || "";
  sidebarSearchInputEl.addEventListener("input", (e) => {
    state.search = e.target.value;
    render({ push: false });
  });
}
document.getElementById("btn-reset-filters").addEventListener("click", () => {
  state.domain = "all";
  state.portalQcMode = "qc_pass";
  document.getElementById("flt-portal-qc").value = "qc_pass";
  state.prepared_sample = "all";
  state.experiment = "all";
  state.date_type = "any";
  state.from_date = "";
  state.to_date = "";
  if (fltDateTypeEl) fltDateTypeEl.value = "any";
  if (fltFromDateEl) fltFromDateEl.value = "";
  if (fltToDateEl) fltToDateEl.value = "";
  const fltDateClearEl = document.getElementById("flt-date-clear");
  if (fltDateClearEl) fltDateClearEl.classList.add("hidden");
  state.search = "";
  if (sidebarSearchInputEl) sidebarSearchInputEl.value = "";
  state.outlierFilterMode = "flagged";
  if (sidebarFlagSelectEl) sidebarFlagSelectEl.value = "flagged";
  state.explorerFlagFilter = "all";
  initFiltersForResource();
  render({ push: false });
});
document.getElementById("btn-anon-analyst").addEventListener("click", () => {
  state.anonymizeAnalyst = !state.anonymizeAnalyst;
  document.body.classList.toggle("blind-analyst-mode", state.anonymizeAnalyst);
  if (sidebarBlindChkEl) sidebarBlindChkEl.checked = state.anonymizeAnalyst;
  render({ push: false });
});
document.getElementById("btn-theme-toggle").addEventListener("click", () => {
  const htmlEl = document.documentElement;
  const next = htmlEl.getAttribute("data-theme") === "dark" ? "light" : "dark";
  htmlEl.setAttribute("data-theme", next);
  document.getElementById("btn-theme-toggle").textContent =
    next === "dark" ? "☀️ Light Mode" : "🌙 Dark Mode";
});
document.querySelectorAll(".subtab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.subtab = btn.dataset.subtab;
    render({ push: true });
  });
});

document
  .getElementById("btn-export-flagged-csv")
  .addEventListener("click", () => {
    const groups = getAllDomainOutlierGroups().filter((g) =>
      isGroupMatchingFilter(
        g,
        state.outlierFilterMode,
        state.suppressTraceFlags,
      ),
    );
    const cols = [
      "resource_name",
      "analysis_type",
      "prepared_sample",
      "collected_date",
      "geoid",
      "prep_date",
      "prep_method",
      "experiment",
      "parameter",
      "unit",
      "n",
      "mean",
      "sd",
      "rsd_within_pct",
      "rsd_between_pct",
      "dixon_q",
      "dixon_crit",
      "dixon_candidate_id",
      "max_abs_dev",
      "pooled_sd",
      "below_cutoff",
      "cutoff_label",
      "qc_pass_count",
      "qc_fail_count",
      "replicates_summary",
      "analyst_decision",
      "analyst_review_note",
      "note",
    ];
    const rowsCsv = groups.map((g) => {
      const repStr = (g.replicates || [])
        .map((r) => `${r.id}:${r.val}(${r.qc})`)
        .join(" | ");
      const lin = getSampleLineageSummary(state.resource, g.prepared_sample);
      const dEntry = getDecisionEntry(makeGroupDecisionKey(state.resource, g));
      const rowObj = {
        resource_name: state.resource,
        collected_date: lin.collectedDate,
        geoid: lin.geoid,
        prep_date: lin.prepDate,
        ...g,
        replicates_summary: repStr,
        analyst_decision: dEntry.decision || "pending",
        analyst_review_note: dEntry.note || "",
      };
      return cols
        .map((c) => `"${String(rowObj[c] ?? "").replace(/"/g, '""')}"`)
        .join(",");
    });
    const csv = [cols.join(","), ...rowsCsv].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${state.resource.replace(/\s+/g, "_")}_flagged_outlier_groups.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  });

document
  .getElementById("btn-download-records-csv")
  .addEventListener("click", () => {
    const filtered = getFilteredExplorerRecords();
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
      "vessel",
      "well_or_block",
      "qc_status",
      "portal_compliant",
      "analyst_decision",
      "analyst_review_note",
      "note",
    ];
    if (!state.anonymizeAnalyst) cols.splice(11, 0, "analyst");
    const csv = [
      cols.join(","),
      ...filtered.map((r) => {
        const dEntry = getDecisionEntry(makeRecordDecisionKey(r.record_id));
        const rowObj = {
          ...r,
          analyst_decision: dEntry.decision || "pending",
          analyst_review_note: dEntry.note || "",
        };
        return cols
          .map((c) => `"${String(rowObj[c] ?? "").replace(/"/g, '""')}"`)
          .join(",");
      }),
    ].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${state.resource.replace(/\s+/g, "_")}_qc_records.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  });

const _origApplyOverlayP2 = window.applyLiveQcDecisionsOverlay;
window.applyLiveQcDecisionsOverlay = function (decisions) {
  const count = _origApplyOverlayP2 ? _origApplyOverlayP2(decisions) : 0;
  const byRecord = new Map();
  (decisions || []).forEach((d) => {
    if (!d || d.status === "reverted") return;
    const decVal = String(d.decision || "").toLowerCase();
    if (!decVal || decVal === "pending") return;
    const nextQc =
      decVal === "exclude_qc_fail" || decVal === "fail"
        ? "fail"
        : decVal === "keep" || decVal === "pass"
          ? "pass"
          : null;
    if (!nextQc) return;
    const targets = [];
    if (d.record_id) targets.push(String(d.record_id).trim());
    if (Array.isArray(d.target_record_ids))
      d.target_record_ids.forEach((t) => targets.push(String(t).trim()));
    targets.filter(Boolean).forEach((rid) =>
      byRecord.set(rid, {
        qc: nextQc,
        decision: decVal,
        reviewer: d.reviewer_email || "",
      }),
    );
  });
  if (byRecord.size > 0) {
    Object.values(RECORDS_BY_RESOURCE || {}).forEach((recs) => {
      (recs || []).forEach((r) => {
        const ov = byRecord.get(String(r.record_id));
        if (ov) {
          r.qc_status = ov.qc;
          r.portal_compliant = ov.qc === "pass";
          r.live_qc_decision = ov.decision;
        }
      });
    });
  }
  render();
  return count;
};

window.getResourceInsights = getResourceInsights;
window.render = render;

window.addEventListener("popstate", () => {
  const p = new URLSearchParams(window.location.search);
  const resParam = (
    p.get("resource") ||
    p.get("res") ||
    activeDefaultResource
  ).toLowerCase();
  const matchedRes =
    ACTIVE_RESOURCES.find((r) => r.toLowerCase() === resParam) ||
    ACTIVE_RESOURCES[0] ||
    "";
  const resourceChanged = matchedRes !== state.resource;
  state.resource = matchedRes;
  const domParam = p.get("domain") || p.get("type") || "all";
  const normDom = domParam === "all" ? "all" : normalizeDomainKey(domParam);
  state.domain = DOMAIN_LABELS[normDom] ? normDom : "all";
  const subParam = p.get("subtab") || "outliers";
  state.subtab = [
    "outliers",
    "rsd",
    "notes",
    "explorer",
    "review_queue",
  ].includes(subParam)
    ? subParam
    : "outliers";
  const pqcParam = p.get("portal_qc") || "qc_pass";
  state.portalQcMode = [
    "all",
    "portal_compliant",
    "qc_pass",
    "qc_fail",
  ].includes(pqcParam)
    ? pqcParam
    : "qc_pass";
  state.outlierFilterMode = p.get("flag") || "flagged";
  state.search = p.get("q") || "";
  const pqcEl = document.getElementById("flt-portal-qc");
  if (pqcEl) pqcEl.value = state.portalQcMode;
  const searchEl = document.getElementById("sidebar-search-input");
  if (searchEl) searchEl.value = state.search;
  initResourceSwitcher();
  if (resourceChanged) {
    state.prepared_sample = "all";
    state.experiment = "all";
    initFiltersForResource();
  }
  render({ push: false });
});

function bootPage(bundleData) {
  hydratePage2Bundle(bundleData);
  initSliceAndBugModals("Page 2 — Statistical QC & Lab Notes Audit");
  if (typeof window.initSubmitFindingModal === "function") {
    window.initSubmitFindingModal(ACTIVE_RESOURCES);
  }
  initResourceSwitcher();
  initFiltersForResource();
  render();
  if (typeof window.syncReviewQueueWithApi === "function") {
    window.syncReviewQueueWithApi();
  }
  if (typeof window.refreshLiveQcOverlay === "function") {
    window.refreshLiveQcOverlay(false);
  }
}

const initialPage2Bundle =
  typeof BUNDLE !== "undefined" && BUNDLE
    ? BUNDLE
    : typeof readInlineDashboardBundle === "function"
      ? readInlineDashboardBundle()
      : window.__BIOCIRV_INLINE_BUNDLE__ || window.__BIOCIRV_DATA__ || null;

if (initialPage2Bundle) {
  bootPage(initialPage2Bundle);
} else if (
  document.documentElement &&
  typeof document.documentElement.getAttribute === "function" &&
  document.documentElement.getAttribute("data-bundle-url") &&
  typeof loadDashboardBundle === "function"
) {
  if (typeof window.initBugReportModal === "function") {
    window.initBugReportModal("Page 2 — Statistical QC & Lab Notes Audit");
  }
  loadDashboardBundle()
    .then((loadedBundle) => {
      bootPage(loadedBundle);
    })
    .catch((err) => {
      console.error("Failed to load BioCirV Page 2 bundle:", err);
      const errMsg =
        "Failed to load BioCirV Statistical QC data bundle" +
        (err && err.message ? ": " + err.message : "") +
        ". Reload the page to retry.";
      const qcEl = document.getElementById("qc-content");
      if (qcEl) {
        qcEl.textContent = errMsg;
      }
      if (typeof window.showQcToast === "function") {
        window.showQcToast(errMsg, "fail");
      }
    });
} else {
  bootPage({
    dicts: {},
    str_cols: [],
    rows: [],
    resources: [],
    field_samples: [],
    prepared_samples: [],
    insights: {},
    catalog_medians: {},
    county_lookup: {},
  });
}
