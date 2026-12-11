/* Page 1 Controller: Resource Characterization, Stoichiometric Closure & Executive AI Brief */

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

const QC_PAGE_FILENAME =
  (document.body &&
    document.body.dataset &&
    document.body.dataset.qcPageFilename) ||
  (document.body &&
    typeof document.body.getAttribute === "function" &&
    document.body.getAttribute("data-qc-page-filename")) ||
  "resource_qc_outlier_dashboard.html";

// prettier-ignore
const PAGE1_METHOD_COLS = ["prep_method", "pt_method", "eh_method", "strain", "vessel", "experiment"];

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

let COUNTY_LOOKUP = {};
function normSampleKey(val) {
  return String(val || "")
    .trim()
    .toLowerCase();
}
const FS_LOOKUP = {};
const FS_LOOKUP_NORM = {};
const PS_LOOKUP = {};
const PS_LOOKUP_NORM = {};

function lookupFieldSample(name) {
  if (!name) return null;
  return FS_LOOKUP[name] || FS_LOOKUP_NORM[normSampleKey(name)] || null;
}
function lookupPreparedSample(name) {
  if (!name) return null;
  return PS_LOOKUP[name] || PS_LOOKUP_NORM[normSampleKey(name)] || null;
}
window.lookupFieldSample = lookupFieldSample;
window.lookupPreparedSample = lookupPreparedSample;

function fmtGeoid(geoid) {
  if (!geoid) return "—";
  const g = String(geoid).trim();
  const cName = COUNTY_LOOKUP[g];
  return cName ? `${g} (${cName})` : g;
}

let ALL_RECORDS = [];
let RECORDS_BY_RESOURCE = {};
let ACTIVE_RESOURCES = [];

const urlParams = new URLSearchParams(
  (window.location && window.location.search) || "",
);
const rawTabParam = urlParams.get("tab") || "overview";
const validTabs = [
  "overview",
  "proximate",
  "compositional",
  "elemental",
  "conversion",
];
const initialTabParam = validTabs.includes(rawTabParam)
  ? rawTabParam
  : rawTabParam === "pretreatment" || rawTabParam === "fermentation"
    ? "conversion"
    : "overview";
const rawQcParam = (urlParams.get("qc") || "pass").toLowerCase();
const initialQcParam = ["all", "pass", "fail"].includes(rawQcParam)
  ? rawQcParam
  : "pass";
const initialHideHighRsd =
  urlParams.get("hide_rsd20") === "1" || urlParams.get("hide_rsd20") === "true";
const rawSuppressTraceParam = urlParams.get("suppress_trace");
const initialSuppressTrace = !(
  rawSuppressTraceParam === "0" || rawSuppressTraceParam === "false"
);

const state = {
  resource: "",
  tab: initialTabParam,
  prepared_sample: "all",
  field_sample: "all",
  qc_status: initialQcParam,
  date_type: "any",
  from_date: "",
  to_date: "",
  repMode: "replicates",
  hideHighRsd: initialHideHighRsd,
  suppressTraceFlags: initialSuppressTrace,
  blindMode: false,
  showAiPanel: true,
  overviewLineageExpanded: null,
  proxGroupMode: "exp_method",
  elemSourceMode: "all",
  icpScaleMode: "split",
  convSubTab: "all",
  timelineAlignMode: "collected",
  timelineSortMode: "date",
};
window.state = state;

function hydratePage1Bundle(bundleInput) {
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
  Object.keys(FS_LOOKUP_NORM).forEach((k) => delete FS_LOOKUP_NORM[k]);
  (b.field_samples || []).forEach((fs) => {
    if (!fs || !fs.name) return;
    FS_LOOKUP[fs.name] = fs;
    const nk = normSampleKey(fs.name);
    if (nk) FS_LOOKUP_NORM[nk] = fs;
  });

  Object.keys(PS_LOOKUP).forEach((k) => delete PS_LOOKUP[k]);
  Object.keys(PS_LOOKUP_NORM).forEach((k) => delete PS_LOOKUP_NORM[k]);
  (b.prepared_samples || []).forEach((ps) => {
    if (!ps || !ps.name) return;
    PS_LOOKUP[ps.name] = ps;
    const nk = normSampleKey(ps.name);
    if (nk) PS_LOOKUP_NORM[nk] = ps;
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
    const fsMeta = lookupFieldSample(obj.field_sample) || {};
    const psMeta = lookupPreparedSample(obj.prepared_sample) || {};
    obj.collected_date = fsMeta.collected_at
      ? String(fsMeta.collected_at).slice(0, 10)
      : "";
    obj.geoid = fsMeta.geoid ? String(fsMeta.geoid).trim() : "";
    obj.county_name = obj.geoid ? COUNTY_LOOKUP[obj.geoid] || "" : "";
    obj.prep_date = psMeta.prep_date
      ? String(psMeta.prep_date).slice(0, 10)
      : obj.exp_date
        ? String(obj.exp_date).slice(0, 10)
        : "";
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

  const fltDT = document.getElementById("flt-date-type");
  const fltFD = document.getElementById("flt-from-date");
  const fltTD = document.getElementById("flt-to-date");
  if (fltDT) fltDT.value = state.date_type || "any";
  if (fltFD) fltFD.value = state.from_date || "";
  if (fltTD) fltTD.value = state.to_date || "";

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

const PROVIDER_STYLE_PALETTE = {
  ucd: {
    label: "UC Davis (UCD)",
    color: "#2563eb",
    bg: "rgba(37, 99, 235, 0.12)",
    border: "rgba(37, 99, 235, 0.45)",
  },
  lbl: {
    label: "Berkeley Lab (LBL)",
    color: "#059669",
    bg: "rgba(5, 150, 105, 0.12)",
    border: "rgba(5, 150, 105, 0.45)",
  },
  nrel: {
    label: "NREL",
    color: "#d97706",
    bg: "rgba(217, 119, 6, 0.12)",
    border: "rgba(217, 119, 6, 0.45)",
  },
  usda: {
    label: "USDA",
    color: "#7c3aed",
    bg: "rgba(124, 58, 237, 0.12)",
    border: "rgba(124, 58, 237, 0.45)",
  },
  usu: {
    label: "Utah State (USU)",
    color: "#db2777",
    bg: "rgba(219, 39, 119, 0.12)",
    border: "rgba(219, 39, 119, 0.45)",
  },
  sandia: {
    label: "Sandia",
    color: "#0891b2",
    bg: "rgba(8, 145, 178, 0.12)",
    border: "rgba(8, 145, 178, 0.45)",
  },
  unassigned: {
    label: "Unassigned / Direct",
    color: "#64748b",
    bg: "rgba(100, 116, 139, 0.10)",
    border: "rgba(100, 116, 139, 0.35)",
  },
};
const DYNAMIC_PROVIDER_COLORS = [
  "#0284c7",
  "#4f46e5",
  "#ea580c",
  "#16a34a",
  "#9333ea",
  "#e11d48",
];

function getProviderStyle(rawCode) {
  const code =
    String(rawCode || "")
      .trim()
      .toLowerCase() || "unassigned";
  if (PROVIDER_STYLE_PALETTE[code]) {
    return { code, ...PROVIDER_STYLE_PALETTE[code] };
  }
  let hash = 0;
  for (let i = 0; i < code.length; i++)
    hash = (hash << 5) - hash + code.charCodeAt(i);
  const hex =
    DYNAMIC_PROVIDER_COLORS[Math.abs(hash) % DYNAMIC_PROVIDER_COLORS.length];
  return {
    code,
    label: code.toUpperCase(),
    color: hex,
    bg: `${hex}1f`,
    border: `${hex}73`,
  };
}

window.showLineageTooltip = function (evt, el) {
  let tip =
    document.getElementById("lineage-hover-tooltip") ||
    document.getElementById("lineage-floating-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.id = "lineage-hover-tooltip";
    tip.setAttribute("data-legacy-id", "lineage-floating-tooltip");
    tip.className =
      "fixed z-50 pointer-events-none max-w-xs rounded-xl p-3 text-xs bg-[var(--card)] text-[var(--foreground)] border border-[var(--primary)] shadow-xl space-y-1 transition-opacity duration-100";
    document.body.appendChild(tip);
  }
  const encoded = el ? el.getAttribute("data-tooltip-b64") : "";
  if (!encoded) return;
  let decoded = "";
  try {
    decoded = decodeURIComponent(escape(window.atob(encoded)));
  } catch (_e) {
    return;
  }
  tip.innerHTML = decoded;
  tip.style.display = "block";
  const legacyTip = document.getElementById("lineage-floating-tooltip");
  if (legacyTip && legacyTip !== tip) {
    legacyTip.innerHTML = decoded;
    legacyTip.style.display = "block";
  }
  const rect = el.getBoundingClientRect();
  const left = Math.min(
    (window.innerWidth || 1024) - 320,
    Math.max(12, rect.left),
  );
  const top =
    rect.bottom + 8 + 200 > (window.innerHeight || 768)
      ? Math.max(12, rect.top - (tip.offsetHeight || 160) - 8)
      : rect.bottom + 8;
  tip.style.left = `${left}px`;
  tip.style.top = `${top}px`;
};

window.hideLineageTooltip = function () {
  const tip = document.getElementById("lineage-hover-tooltip");
  if (tip) tip.style.display = "none";
  const legacyTip = document.getElementById("lineage-floating-tooltip");
  if (legacyTip) legacyTip.style.display = "none";
};

window.renderTimelineSvgConnectors = function () {
  const svg = document.getElementById("lineage-svg-overlay");
  const wrap = document.getElementById("lineage-timeline-tracks-wrap");
  if (!svg || !wrap) return;
  const wrapRect = wrap.getBoundingClientRect();
  if (wrapRect.width <= 0 || wrapRect.height <= 0) {
    svg.innerHTML = "";
    return;
  }
  svg.setAttribute(
    "viewBox",
    `0 0 ${Math.round(wrapRect.width)} ${Math.round(wrapRect.height)}`,
  );
  const fsNodes = {};
  wrap.querySelectorAll("[data-fs-node]").forEach((node) => {
    const name = normSampleKey(node.getAttribute("data-fs-node"));
    if (name) fsNodes[name] = node;
  });
  const paths = [];
  wrap.querySelectorAll("[data-ps-node]").forEach((psNode) => {
    const parentFs = normSampleKey(psNode.getAttribute("data-parent-fs"));
    const fsNode = parentFs ? fsNodes[parentFs] : null;
    if (!fsNode) return;
    const r1 = fsNode.getBoundingClientRect();
    const r2 = psNode.getBoundingClientRect();
    const x1 = r1.left - wrapRect.left + r1.width / 2;
    const y1 = r1.bottom - wrapRect.top;
    const x2 = r2.left - wrapRect.left + r2.width / 2;
    const y2 = r2.top - wrapRect.top;
    if (y2 <= y1) return;
    const ym = y1 + (y2 - y1) * 0.5;
    const strokeColor =
      psNode.getAttribute("data-provider-color") || "var(--primary)";
    const isActive =
      fsNode.getAttribute("data-selected") === "1" ||
      psNode.getAttribute("data-selected") === "1";
    const opacity = isActive ? "0.95" : "0.52";
    const width = isActive ? "2.5" : "1.75";
    paths.push(
      `<path d="M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${x1.toFixed(1)} ${ym.toFixed(1)}, ${x2.toFixed(1)} ${ym.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke="${strokeColor}" stroke-width="${width}" stroke-opacity="${opacity}" stroke-dasharray="${isActive ? "none" : "4 2"}" />` +
        `<circle cx="${x1.toFixed(1)}" cy="${y1.toFixed(1)}" r="3" fill="${strokeColor}" fill-opacity="${opacity}" />` +
        `<circle cx="${x2.toFixed(1)}" cy="${y2.toFixed(1)}" r="3" fill="${strokeColor}" fill-opacity="${opacity}" />`,
    );
  });
  svg.innerHTML = paths.join("");
};

function renderGroupFlagBadges(g) {
  if (!g) return "";
  const badges = [];
  const allowFlags = !g.below_cutoff || !state.suppressTraceFlags;
  if (allowFlags) {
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
      `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono badge-info" title="Low-abundance trace parameter (${g.cutoff_label})">Trace (${g.cutoff_label})</span>`,
    );
  if (badges.length > 0) {
    const resName =
      (typeof state !== "undefined" && state && state.resource) ||
      g.resource_name ||
      "";
    const repKey =
      typeof window !== "undefined" && window.normalizeReplicateGroupKey
        ? window.normalizeReplicateGroupKey(g, resName)
        : [
            resName,
            g.prepared_sample || "",
            g.analysis_type || "",
            g.parameter || "",
            g.prep_method || "",
            g.experiment || "",
          ]
            .map((v) =>
              String(v || "")
                .trim()
                .toLowerCase(),
            )
            .join("::");
    const safeKey = String(repKey).replace(/"/g, "&quot;").replace(/'/g, "\'");
    const safeRes = String(resName).replace(/"/g, "&quot;").replace(/'/g, "\'");
    const safeAt = String(g.analysis_type || "")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "\'");
    const safeParam = String(g.parameter || "")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "\'");
    const safeSample = String(g.prepared_sample || "")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "\'");
    const safeCand = String(
      g.dixon_candidate_id ||
        (g.sd3x_candidate_ids && g.sd3x_candidate_ids[0]) ||
        "",
    )
      .replace(/"/g, "&quot;")
      .replace(/'/g, "\'");
    badges.push(
      `<button type="button" class="btn-show-me-flag px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[var(--card)] text-[var(--primary)] border border-[var(--primary)]/40 hover:bg-[var(--primary)]/10 transition" data-group-key="${safeKey}" onclick="event.stopPropagation(); window.openFlagShowMePopover && window.openFlagShowMePopover({ replicateGroupKey: '${safeKey}', resource: '${safeRes}', analysisType: '${safeAt}', parameter: '${safeParam}', preparedSample: '${safeSample}', outlierRecordId: '${safeCand}' }, this)" title="Show flagged replicate group and outlier in slice context">👁 Show me</button>`,
    );
  }
  return badges.join(" ");
}

function findOutlierGroupForRecords(groupRecs, paramName) {
  if (!groupRecs || !groupRecs.length) return null;
  const ins =
    typeof getResourceInsights === "function" ? getResourceInsights() : null;
  const out = ins && ins.outlier_screening;
  if (!out) return null;
  const allGroups = [];
  if (Array.isArray(out.groups)) allGroups.push(...out.groups);
  if (Array.isArray(out.replicate_groups))
    allGroups.push(...out.replicate_groups);
  if (out.by_tab && typeof out.by_tab === "object") {
    Object.values(out.by_tab).forEach((t) => {
      if (t && Array.isArray(t.replicate_groups))
        allGroups.push(...t.replicate_groups);
      else if (t && Array.isArray(t.groups)) allGroups.push(...t.groups);
    });
  }
  if (!allGroups.length) return null;
  const hasAnyFlag = (g) =>
    Boolean(
      g &&
      (g.raw_dixon ||
        g.raw_rsd20 ||
        g.raw_rsd10 ||
        g.raw_sd3x ||
        g.raw_proximate_sum ||
        g.has_identical_replicates ||
        g.qc_mixed ||
        g.below_cutoff),
    );
  const recIdSet = new Set(
    groupRecs.map((r) => String(r.record_id || "").trim()).filter(Boolean),
  );
  if (recIdSet.size > 0) {
    const idMatches = allGroups.filter((g) => {
      const reps = Array.isArray(g.replicates) ? g.replicates : [];
      return reps.some((rep) =>
        recIdSet.has(String(rep.id || rep.record_id || "").trim()),
      );
    });
    if (idMatches.length > 0) {
      return idMatches.find(hasAnyFlag) || idMatches[0];
    }
  }
  const first = groupRecs[0];
  const rawParam =
    paramName &&
    !String(paramName).startsWith("⚑") &&
    !String(paramName).includes(":")
      ? paramName
      : first.parameter || "";
  const targetParam = String(rawParam).trim().toLowerCase();
  const targetPs = String(first.prepared_sample || "")
    .trim()
    .toLowerCase();
  const targetAt = String(first.analysis_type || "")
    .trim()
    .toLowerCase();
  const propMatches = allGroups.filter(
    (g) =>
      String(g.parameter || "")
        .trim()
        .toLowerCase() === targetParam &&
      (!targetPs ||
        String(g.prepared_sample || "")
          .trim()
          .toLowerCase() === targetPs) &&
      (!targetAt ||
        String(g.analysis_type || "")
          .trim()
          .toLowerCase() === targetAt),
  );
  return propMatches.find(hasAnyFlag) || propMatches[0] || null;
}

function stripQcAuditAnnotations(noteStr) {
  return String(noteStr || "")
    .replace(/\s*\|?\s*\[QC_AUDIT\b[^\]]*\]/gi, "")
    .replace(/^\s*\|\s*|\s*\|\s*$/g, "")
    .trim();
}
window.stripQcAuditAnnotations = stripQcAuditAnnotations;

window.auditPage1PointOrGroup = function (encodedPayload) {
  let pf = {};
  try {
    pf = JSON.parse(decodeURIComponent(encodedPayload));
  } catch (_) {}
  if (typeof window.getDefaultAssigneeEmail === "function") {
    pf.assigned_to_email = window.getDefaultAssigneeEmail(pf.assigned_to_email);
  }
  if (typeof window.openSubmitFindingModal === "function") {
    window.openSubmitFindingModal(pf);
  }
};

let PAGE1_RSD_LOOKUP = {
  byRecordId: {},
  byGroupKey: {},
  activeHighRsdGroupCount: 0,
  suppressedTraceCount: 0,
};

function isPage1TraceBelowCutoff(analysisType, param, unit, meanVal) {
  if (meanVal === null || meanVal === undefined || isNaN(meanVal)) return true;
  const absM = Math.abs(Number(meanVal));
  const atL = String(analysisType || "")
    .trim()
    .toLowerCase();
  const uL = String(unit || "")
    .trim()
    .toLowerCase();
  const pL = String(param || "")
    .trim()
    .toLowerCase();
  const isPctUnit = uL.includes("%") || uL === "pc" || uL === "pct";
  const isPpmUnit =
    uL === "ppm" || uL === "mg/kg" || uL === "ug/g" || uL === "µg/g";
  if (atL.includes("icp") || atL.includes("xrf") || isPpmUnit) {
    return isPctUnit ? absM < 0.5 : absM < 100.0;
  }
  if (atL.includes("compositional")) return absM < 0.5;
  if (atL.includes("fermentation")) {
    if (
      pL.includes("conc") ||
      pL.includes("titer") ||
      pL.includes("sugar") ||
      pL.includes("od600")
    )
      return absM < 0.5;
    if (pL.includes("yield")) return absM < 1.0;
    return false;
  }
  return absM < 0.25;
}

function computePage1HighRsdLookup(records, suppressTrace) {
  const groups = {};
  (records || []).forEach((r) => {
    if (typeof r.value !== "number" || isNaN(r.value)) return;
    const gKey = window.normalizeReplicateGroupKey
      ? window.normalizeReplicateGroupKey(r, r.resource_name || state.resource)
      : `${r.resource_name || state.resource}::${r.prepared_sample}::${r.analysis_type}::${r.parameter}::${r.experiment}`;
    if (!groups[gKey]) groups[gKey] = [];
    groups[gKey].push(r);
  });
  const byRecordId = {};
  const byGroupKey = {};
  let activeHighRsdGroupCount = 0;
  let suppressedTraceCount = 0;
  Object.keys(groups).forEach((gKey) => {
    const gRows = groups[gKey];
    const st = calcStats(gRows.map((x) => x.value));
    if (st.n < 2 || st.mean === null || Math.abs(st.mean) <= 1e-12) return;
    const rsd = Math.abs(st.sd / st.mean) * 100.0;
    const first = gRows[0];
    const belowCutoff = isPage1TraceBelowCutoff(
      first.analysis_type,
      first.parameter,
      first.unit,
      st.mean,
    );
    const rawHighRsd = rsd > 20.0;
    const activeHighRsd = rawHighRsd && (!suppressTrace || !belowCutoff);
    if (rawHighRsd && belowCutoff) suppressedTraceCount += 1;
    if (activeHighRsd) activeHighRsdGroupCount += 1;
    const info = {
      groupKey: gKey,
      n: st.n,
      mean: st.mean,
      sd: st.sd,
      rsd,
      belowCutoff,
      rawHighRsd,
      activeHighRsd,
    };
    byGroupKey[gKey] = info;
    gRows.forEach((r) => {
      byRecordId[String(r.record_id)] = info;
    });
  });
  return {
    byRecordId,
    byGroupKey,
    activeHighRsdGroupCount,
    suppressedTraceCount,
  };
}

function buildAuditChipHtml(rec, groupRecs, labelText, extraClasses) {
  const siblings = (groupRecs || [rec]).map((x) => ({
    id: String(x.record_id),
    rep: x.replicate,
    val: x.value,
    qc: x.qc_status,
    prepared_sample: x.prepared_sample,
    experiment: x.experiment,
  }));
  const payload = encodeURIComponent(
    JSON.stringify({
      scope: "single_record",
      resource_name: rec.resource_name || state.resource,
      analysis_type: rec.analysis_type || "",
      parameter: rec.parameter || "",
      prepared_sample: rec.prepared_sample || "",
      field_sample: rec.field_sample || "",
      experiment: rec.experiment || "",
      record_id: String(rec.record_id || ""),
      value: rec.value,
      unit: rec.unit || "",
      replicates: siblings,
      group_record_ids: siblings.map((s) => s.id),
    }),
  );
  const rsdInfo =
    !state.blindMode && rec && rec.record_id
      ? PAGE1_RSD_LOOKUP.byRecordId[String(rec.record_id)]
      : null;
  const isHighRsd = Boolean(rsdInfo && rsdInfo.activeHighRsd);
  const cls = isHighRsd
    ? "px-1.5 py-0.5 rounded bg-red-500/10 border border-red-500/70 text-red-600 dark:text-red-300 hover:border-red-500 font-mono text-xs cursor-pointer transition font-semibold"
    : extraClasses ||
      "px-1.5 py-0.5 rounded bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-mono text-xs cursor-pointer transition";
  const rsdTitleSuffix = isHighRsd
    ? ` · ⚑ High RSD ${rsdInfo.rsd.toFixed(1)}% (>20%)`
    : "";
  const displayLabel = isHighRsd ? `⚑ ${labelText}` : labelText;
  return `<button type="button" onclick="window.auditPage1PointOrGroup('${payload}')" title="Click to flag/audit Record ${rec.record_id} or its entire replicate group (n=${siblings.length})${rsdTitleSuffix}" class="${cls}">${displayLabel}</button>`;
}

function buildAuditGroupBtnHtml(groupRecs, paramName, unitLabel) {
  if (!groupRecs || !groupRecs.length) return "";
  const first = groupRecs[0];
  let maxHighRsd = null;
  if (!state.blindMode) {
    groupRecs.forEach((r) => {
      const info = PAGE1_RSD_LOOKUP.byRecordId[String(r.record_id)];
      if (
        info &&
        info.activeHighRsd &&
        (maxHighRsd === null || info.rsd > maxHighRsd)
      ) {
        maxHighRsd = info.rsd;
      }
    });
  }
  const rsdWarnBadge =
    maxHighRsd !== null
      ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-red-500/15 text-red-500 border border-red-500/45" title="Contains replicate group with within-group RSD ${maxHighRsd.toFixed(1)}% (> 20%)">⚑ RSD ${maxHighRsd.toFixed(1)}%</span>`
      : "";
  const siblings = groupRecs.map((x) => ({
    id: String(x.record_id),
    rep: x.replicate,
    val: x.value,
    qc: x.qc_status,
    prepared_sample: x.prepared_sample,
    experiment: x.experiment,
  }));
  const resolvedParam =
    paramName &&
    !String(paramName).startsWith("⚑") &&
    !String(paramName).includes(":")
      ? paramName
      : first.parameter || "";
  const payload = encodeURIComponent(
    JSON.stringify({
      scope: "replicate_group",
      resource_name: first.resource_name || state.resource,
      analysis_type: first.analysis_type || "",
      parameter: resolvedParam,
      prepared_sample: first.prepared_sample || "",
      field_sample: first.field_sample || "",
      experiment: first.experiment || "",
      record_id: String(first.record_id || ""),
      unit: unitLabel || first.unit || "",
      replicates: siblings,
      group_record_ids: siblings.map((s) => s.id),
    }),
  );
  const matchedOutlierGroup = findOutlierGroupForRecords(
    groupRecs,
    resolvedParam,
  );
  const flagBadgesHtml = matchedOutlierGroup
    ? renderGroupFlagBadges(matchedOutlierGroup)
    : "";
  const effectiveRsdBadge =
    rsdWarnBadge && !flagBadgesHtml.includes("RSD") ? rsdWarnBadge : "";
  const combinedBadges = [effectiveRsdBadge, flagBadgesHtml]
    .filter(Boolean)
    .join(" ");
  const btnHtml = `<button type="button" onclick="window.auditPage1PointOrGroup('${payload}')" title="Flag/audit this replicate group (n=${siblings.length}) or a single point" class="px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-[var(--secondary)] text-[var(--muted-foreground)] hover:text-[var(--foreground)] border border-[var(--border)] hover:border-[var(--primary)] transition">⚑ Audit (n=${siblings.length})</button>`;
  return combinedBadges
    ? `<span class="inline-flex flex-wrap items-center gap-1">${combinedBadges} ${btnHtml}</span>`
    : btnHtml;
}

function formatMdInline(text) {
  if (!text) return "";
  return String(text)
    .replace(
      /\*\*([^*]+)\*\*/g,
      '<strong class="text-[var(--foreground)] font-semibold">$1</strong>',
    )
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(
      /`([^`]+)`/g,
      '<code class="px-1 py-0.5 rounded bg-[var(--content)] text-[var(--foreground)] font-mono text-xs">$1</code>',
    )
    .replace(
      /\$\\text\{([^}]+)\}\s*\+\s*\\text\{([^}]+)\}\s*\+\s*\\text\{([^}]+)\}\s*=\s*\\mathbf\{([^}]+)\}\$/g,
      '<span class="font-mono font-bold text-[var(--foreground)]">$1 + $2 + $3 = $4</span>',
    )
    .replace(
      /\$\\text\{RSD\}_\{\\text\{within\}\}\$/g,
      '<span class="font-mono font-semibold">RSD<sub>within</sub></span>',
    )
    .replace(
      /\$\\text\{RSD\}_\{\\text\{between\}\}\$/g,
      '<span class="font-mono font-semibold">RSD<sub>between</sub></span>',
    )
    .replace(
      /\$\\alpha\s*=\s*0\.05\$/g,
      '<span class="font-mono">α = 0.05</span>',
    )
    .replace(/\$n\s*\\ge\s*3\$/g, '<span class="font-mono">n ≥ 3</span>')
    .replace(/\\\%/g, "%")
    .replace(
      /\$\\text\{H\}_2\s*=\s*([^$]+)\$/g,
      '<span class="font-mono">H₂ = $1</span>',
    )
    .replace(
      /\$\\text\{CO\}\s*=\s*([^$]+)\$/g,
      '<span class="font-mono">CO = $1</span>',
    );
}

function getResourceRecords() {
  return RECORDS_BY_RESOURCE[state.resource] || [];
}

function getResourcePreparedSamples() {
  return (getActiveBundle().prepared_samples || []).filter(
    (ps) => ps.resource_name === state.resource,
  );
}

function getResourceFieldSamples() {
  return (getActiveBundle().field_samples || []).filter(
    (fs) => fs.resource_name === state.resource,
  );
}

function getResourceInsights() {
  return (
    (getActiveBundle().insights &&
      getActiveBundle().insights[state.resource]) ||
    null
  );
}

function calcStats(values) {
  const nums = values.filter((v) => typeof v === "number" && !isNaN(v));
  if (nums.length === 0)
    return { n: 0, mean: null, sd: null, min: null, max: null, vals: [] };
  const n = nums.length;
  const mean = nums.reduce((a, b) => a + b, 0) / n;
  const variance =
    n > 1 ? nums.reduce((a, b) => a + Math.pow(b - mean, 2), 0) / (n - 1) : 0;
  const sd = Math.sqrt(variance);
  return {
    n,
    mean,
    sd,
    min: Math.min(...nums),
    max: Math.max(...nums),
    vals: nums,
  };
}

function fmtNum(v, digits = 2) {
  if (v === null || v === undefined || isNaN(v)) return "—";
  return Number(v).toLocaleString(undefined, {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  });
}

function qcBadgeHtml(qc) {
  if (qc === "pass") {
    return `<span class="badge-pass px-2 py-0.5 text-xs font-mono font-semibold rounded">PASS</span>`;
  }
  return `<span class="badge-fail px-2 py-0.5 text-xs font-mono font-semibold rounded">FAIL</span>`;
}

function initResourceSwitcher() {
  const sel = document.getElementById("flt-resource");
  sel.innerHTML = ACTIVE_RESOURCES.map((r) => {
    const recs = RECORDS_BY_RESOURCE[r];
    const passCnt = recs.filter((x) => x.qc_status === "pass").length;
    const passPct = recs.length
      ? ((passCnt / recs.length) * 100).toFixed(0)
      : "0";
    return `<option value="${r}">${r.toUpperCase()} — ${recs.length} obs (${passPct}% Pass)</option>`;
  }).join("");
  sel.value = state.resource;
  const wrapEl = document.getElementById("resource-switcher-wrap");
  if (wrapEl) {
    if (getActiveBundle().single_resource || ACTIVE_RESOURCES.length <= 1) {
      wrapEl.classList.add("hidden");
    } else {
      wrapEl.classList.remove("hidden");
    }
  }
}

function initFiltersForResource() {
  const resRecs = getResourceRecords();
  const psList = getResourcePreparedSamples();
  const psCounts = {};
  resRecs.forEach((r) => {
    psCounts[r.prepared_sample] = (psCounts[r.prepared_sample] || 0) + 1;
  });
  const allPsNames = Array.from(
    new Set([...psList.map((p) => p.name), ...Object.keys(psCounts)]),
  ).filter(Boolean);
  const psMetaMap = {};
  psList.forEach((p) => {
    psMetaMap[p.name] = p;
  });
  const selPs = document.getElementById("flt-prepared-sample");
  selPs.innerHTML =
    `<option value="all">All Prepared Samples (${allPsNames.length})</option>` +
    allPsNames
      .map((name) => {
        const c = psCounts[name] || 0;
        const pm = psMetaMap[name] ? psMetaMap[name].prep_method : "";
        return `<option value="${name}">${name}${pm ? " · " + pm : ""} (${c})</option>`;
      })
      .join("");
  selPs.value = allPsNames.includes(state.prepared_sample)
    ? state.prepared_sample
    : "all";
}

function recordMatchesDateFilter(r, dtType, fromDt, toDt) {
  const coreFn =
    (window.BioCirv &&
      window.BioCirv.dateAndFilters &&
      window.BioCirv.dateAndFilters.recordMatchesDateFilter) ||
    (typeof window.recordMatchesDateFilter === "function" &&
    window.recordMatchesDateFilter !== recordMatchesDateFilter
      ? window.recordMatchesDateFilter
      : null);
  if (typeof coreFn === "function" && coreFn !== recordMatchesDateFilter) {
    return coreFn(r, dtType, fromDt, toDt);
  }
  if (!fromDt && !toDt) return true;
  let f = fromDt || "";
  let t = toDt || "";
  if (f && t && f > t) {
    const tmp = f;
    f = t;
    t = tmp;
  }
  const cDate = r.collected_date ? String(r.collected_date).slice(0, 10) : "";
  const rDate = r.exp_date
    ? String(r.exp_date).slice(0, 10)
    : r.prep_date
      ? String(r.prep_date).slice(0, 10)
      : "";
  const inRange = (d) => {
    if (!d || d === "Unrecorded") return false;
    if (f && d < f) return false;
    if (t && d > t) return false;
    return true;
  };
  if (dtType === "collected") return inRange(cDate);
  if (dtType === "run") return inRange(rDate);
  return inRange(cDate) || inRange(rDate);
}

function getFilteredRecords() {
  const resRecs = getResourceRecords();
  const baseFiltered = resRecs.filter((r) => {
    if (
      state.prepared_sample !== "all" &&
      r.prepared_sample !== state.prepared_sample
    )
      return false;
    if (state.field_sample !== "all" && r.field_sample !== state.field_sample)
      return false;
    if (state.qc_status !== "all" && r.qc_status !== state.qc_status)
      return false;
    if (
      !recordMatchesDateFilter(
        r,
        state.date_type,
        state.from_date,
        state.to_date,
      )
    )
      return false;
    return true;
  });
  PAGE1_RSD_LOOKUP = computePage1HighRsdLookup(
    baseFiltered,
    state.suppressTraceFlags !== false,
  );
  const badgeEl = document.getElementById("p1-high-rsd-badge");
  if (badgeEl) {
    badgeEl.textContent = `${PAGE1_RSD_LOOKUP.activeHighRsdGroupCount} flagged`;
  }
  window.__BIOCIRV_ACTIVE_HIDE_HIGH_RSD__ = Boolean(state.hideHighRsd);
  window.__BIOCIRV_ACTIVE_SUPPRESS_TRACE__ = state.suppressTraceFlags !== false;
  if (!state.hideHighRsd) return baseFiltered;
  return baseFiltered.filter((r) => {
    const info = PAGE1_RSD_LOOKUP.byRecordId[String(r.record_id)];
    return !(info && info.activeHighRsd);
  });
}

function updateSuiteNavLinks() {
  const encRes = encodeURIComponent(state.resource);
  document.getElementById("nav-page-char").href =
    `resource_analysis_dashboard.html?resource=${encRes}`;
  document.getElementById("nav-page-qc").href =
    `${QC_PAGE_FILENAME}?resource=${encRes}`;
  document.getElementById("nav-page-explorer").href =
    `resource_explorer_dashboard.html?resource=${encRes}`;

  if (getActiveBundle().collaborator_slice_mode) {
    const slicePages = getActiveBundle().slice_pages || ["char"];
    [
      "nav-page-pretreatment",
      "nav-page-drift",
      "nav-page-monolith",
      "btn-open-slice-modal",
      "btn-open-finding-modal",
    ].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.classList.add("hidden");
    });
    const qcNav = document.getElementById("nav-page-qc");
    if (qcNav && !slicePages.includes("qc")) qcNav.classList.add("hidden");
    const expNav = document.getElementById("nav-page-explorer");
    if (expNav && !slicePages.includes("explorer"))
      expNav.classList.add("hidden");
    const dlCsvBtn = document.getElementById("btn-download-csv");
    if (dlCsvBtn) {
      dlCsvBtn.textContent = "⬇ Download Sliced Data (.csv)";
      dlCsvBtn.className =
        "px-3.5 py-1.5 rounded-lg text-xs font-bold bg-emerald-600 text-white hover:opacity-90 transition";
    }
    const hdrLink = document.getElementById("hdr-qc-deep-link");
    if (hdrLink) {
      const qcScope = (getActiveBundle().slice_qc_statuses || ["pass"])
        .join(", ")
        .toUpperCase();
      const resCount = ACTIVE_RESOURCES.length;
      hdrLink.removeAttribute("href");
      hdrLink.className =
        "px-3 py-1.5 rounded-lg text-xs font-semibold badge-info flex items-center gap-1.5";
      hdrLink.innerHTML = `<span>🔒 Collaborator Slice (${resCount} resource${resCount === 1 ? "" : "s"}) · QC Scope: <strong>${qcScope}</strong></span>`;
    }
    return;
  }

  const ins = getResourceInsights();
  const outSummary = window.getOutlierSummary
    ? window.getOutlierSummary(ins)
    : {};
  const activeFlags = state.suppressTraceFlags
    ? outSummary.flaggedActive || 0
    : (outSummary.flaggedRaw ?? outSummary.flaggedActive ?? 0);
  const tabOut =
    (state.tab &&
      state.tab !== "overview" &&
      ins &&
      ins.outlier_screening &&
      ins.outlier_screening.by_tab &&
      ins.outlier_screening.by_tab[state.tab]) ||
    null;
  const scopedActiveFlags = tabOut
    ? state.suppressTraceFlags
      ? (tabOut.flagged_active ?? 0)
      : (tabOut.flagged_raw ?? tabOut.flagged_active ?? 0)
    : activeFlags;
  const notesCnt = (ins && ins.curated_notes && ins.curated_notes.length) || 0;

  const flagValEl = document.getElementById("p1-flag-count-val");
  if (flagValEl) {
    flagValEl.textContent = `${scopedActiveFlags}`;
  }
  const wRsdEl = document.getElementById("p1-within-rsd-val");
  if (wRsdEl) {
    const wMed = tabOut ? tabOut.within_rsd_median : outSummary.withinRsdMedian;
    const wSd = tabOut ? tabOut.within_sd_median : outSummary.withinSdMedian;
    wRsdEl.textContent =
      wMed !== null && wMed !== undefined
        ? `${fmtNum(wMed, 1)}%${wSd !== null && wSd !== undefined ? ` (±${fmtNum(wSd, 2)})` : ""}`
        : "N/A (n=1)";
  }
  const bRsdEl = document.getElementById("p1-between-rsd-val");
  if (bRsdEl) {
    const bMed = tabOut
      ? tabOut.between_rsd_median
      : outSummary.betweenRsdMedian;
    const bSd = tabOut ? tabOut.between_sd_median : outSummary.betweenSdMedian;
    bRsdEl.textContent =
      bMed !== null && bMed !== undefined
        ? `${fmtNum(bMed, 1)}%${bSd !== null && bSd !== undefined ? ` (±${fmtNum(bSd, 2)})` : ""}`
        : "N/A (n=1 method group)";
  }
  const notesSumEl = document.getElementById("hdr-lab-notes-summary");
  if (notesSumEl) {
    notesSumEl.textContent = `Lab Notes: ${notesCnt} curated group(s)`;
  }

  const navBadge = document.getElementById("nav-qc-badge");
  if (activeFlags > 0) {
    navBadge.className =
      "px-1.5 py-0.5 rounded-full text-[11px] font-mono badge-warn";
    navBadge.textContent = `⚑ ${activeFlags}`;
  } else {
    navBadge.className =
      "px-1.5 py-0.5 rounded-full text-[11px] font-mono badge-pass";
    navBadge.textContent = "✓ 0";
  }

  const hdrLink = document.getElementById("hdr-qc-deep-link");
  hdrLink.href = `${QC_PAGE_FILENAME}?resource=${encRes}`;
  if (activeFlags > 0 || notesCnt > 0) {
    hdrLink.className =
      "px-3 py-1.5 rounded-lg text-xs font-semibold badge-warn hover:opacity-90 transition flex items-center gap-1.5 w-full justify-center";
    hdrLink.innerHTML = `<span>⚑ Statistical Snapshot: <strong>${activeFlags}</strong> Flagged Group(s) · <strong>${notesCnt}</strong> Bench Note(s) &rarr; Audit</span>`;
  } else {
    hdrLink.className =
      "px-3 py-1.5 rounded-lg text-xs font-semibold badge-pass hover:opacity-90 transition flex items-center gap-1.5 w-full justify-center";
    hdrLink.innerHTML = `<span>✓ Statistical Snapshot: 0 Active Flags &rarr; Open Precision Audit</span>`;
  }
}

function updateHeader() {
  const ins = getResourceInsights();
  const resRecs = getResourceRecords();
  const fsList = getResourceFieldSamples();
  const psList = getResourcePreparedSamples();

  const rTitle = state.resource
    ? state.resource.replace(/\b\w/g, (c) => c.toUpperCase())
    : "";
  document.getElementById("hdr-title").textContent = rTitle
    ? `BioCirV · ${rTitle} — Feedstock Characterization & Conversion`
    : "BioCirV — Feedstock Characterization & Conversion";
  document.getElementById("hdr-code-badge").textContent = ins
    ? `#${ins.resource_id || "—"} · ${ins.code}`
    : state.resource.slice(0, 4);
  document.getElementById("hdr-class-badge").textContent = ins
    ? ins.resource_class
    : "Biomass Resource";

  const portalBadge = document.getElementById("hdr-portal-badge");
  if (ins && ins.portal_excluded) {
    portalBadge.className =
      "px-2.5 py-0.5 text-xs font-semibold rounded-full badge-warn font-mono";
    portalBadge.textContent = "Raw DB Only";
  } else {
    portalBadge.className =
      "px-2.5 py-0.5 text-xs font-semibold rounded-full badge-pass font-mono";
    portalBadge.textContent = "Portal Active";
  }

  const provStr =
    ins && ins.providers && ins.providers.length
      ? ins.providers.join(", ")
      : "multi-provider";
  const geoids = Array.from(
    new Set(fsList.map((f) => f.geoid).filter(Boolean)),
  ).map(fmtGeoid);
  const geoSummary = geoids.length
    ? ` · GEOID: <span class="font-mono text-[var(--primary)]">${geoids.join(", ")}</span>`
    : "";
  document.getElementById("hdr-desc").innerHTML = `
    <strong>${fsList.length} field sample(s)</strong> &rarr; <strong>${psList.length} prepared sample(s)</strong> &rarr;
    <strong>${resRecs.length.toLocaleString()} analytical &amp; conversion observations</strong> (Providers: <span class="font-mono">${provStr}</span>)${geoSummary}.
  `;
  updateSuiteNavLinks();
}

function renderAiInsightsPanel() {
  const panel = document.getElementById("ai-insights-panel");
  if (!state.showAiPanel) {
    panel.classList.add("hidden");
    return;
  }
  panel.classList.remove("hidden");

  const ins = getResourceInsights();
  if (!ins) {
    panel.innerHTML = `<div class="text-xs text-[var(--muted-foreground)]">No synthesized AI insights found for ${state.resource}.</div>`;
    return;
  }

  const d = ins.diagnostics || {};
  const p = ins.percentiles || {};
  const out = ins.outlier_screening || {};
  const outSummary = window.getOutlierSummary
    ? window.getOutlierSummary(ins)
    : {};
  // prettier-ignore
  const suppressedTraceInline = outSummary.suppressedTrace ? `(${outSummary.suppressedTrace} trace &lt;100 ppm suppressed)` : "";
  const notes = ins.curated_notes || [];
  const encRes = encodeURIComponent(state.resource);

  const pctBadges = [
    p.glucan_dw_pct
      ? {
          label: "Glucan",
          val: `${d.glucan_dw_pct}% dw`,
          pct: `${p.glucan_dw_pct}th %ile`,
        }
      : null,
    p.ash_pct
      ? { label: "Ash", val: `${d.ash_pct}%`, pct: `${p.ash_pct}th %ile` }
      : null,
    p.best_glucose_yld_pct
      ? {
          label: `PT Glucose (${d.best_glu_pt_method})`,
          val: `${d.best_glucose_yld_pct}%`,
          pct: `${p.best_glucose_yld_pct}th %ile`,
        }
      : null,
    p.titer_3hp_g_l
      ? {
          label: "3-HP Titer",
          val: `${d.titer_3hp_g_l} g/L`,
          pct: `${p.titer_3hp_g_l}th %ile`,
        }
      : null,
  ].filter(Boolean);

  const withinRsdLabel =
    outSummary.withinRsdMedian !== null &&
    outSummary.withinRsdMedian !== undefined
      ? `${outSummary.withinRsdMedian}%${outSummary.withinSdMedian !== null && outSummary.withinSdMedian !== undefined ? ` (±${fmtNum(outSummary.withinSdMedian, 2)})` : ""}`
      : "n=1";

  panel.innerHTML = `
    <div class="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-2.5">
      <div class="flex items-center gap-2">
        <span class="px-2 py-0.5 rounded-md text-xs font-bold bg-[var(--primary)] text-[var(--primary-foreground)]">AI BRIEF</span>
        <h2 class="text-sm font-bold text-[var(--foreground)]">Synthesized Feedstock Meaning &amp; Stoichiometric Summary</h2>
      </div>
      <a href="${QC_PAGE_FILENAME}?resource=${encRes}" class="text-xs font-semibold text-[var(--primary)] hover:underline">
        View Full Statistical Outlier Screen (${outSummary.flaggedActive || 0} flags) &amp; Mined Bench Notes (${notes.length}) &rarr;
      </a>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
      <!-- Card 1: Feedstock Meaning & Conversion Profile -->
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div class="text-xs font-bold uppercase tracking-wider text-[var(--primary)]">1. Feedstock Meaning &amp; Conversion Profile</div>
        <p class="text-xs text-[var(--muted-foreground)] leading-relaxed">${formatMdInline((ins.ai_narratives && ins.ai_narratives.feedstock_profile) || ins.executive_summary || "")}</p>
        ${
          pctBadges.length
            ? `
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-[var(--border)]">
            ${pctBadges
              .map(
                (b) => `
              <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2">
                <div class="text-[11px] text-[var(--muted-foreground)] truncate">${b.label}</div>
                <div class="text-xs font-bold font-mono text-[var(--foreground)]">${b.val} <span class="text-[var(--primary)]">(${b.pct})</span></div>
              </div>
            `,
              )
              .join("")}
          </div>
        `
            : ""
        }
      </div>

      <!-- Card 2: Stoichiometric Closure & Key Diagnostics -->
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div class="flex items-center justify-between">
          <span class="text-xs font-bold uppercase tracking-wider text-[var(--primary)]">2. Stoichiometric Closure &amp; Precision Overview</span>
          <span class="text-[11px] font-mono text-[var(--muted-foreground)]">Within-Rep RSD: ${withinRsdLabel}</span>
        </div>
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-mono">
          <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
            <div class="text-[11px] text-[var(--muted-foreground)] font-sans">Proximate Wet Sum</div>
            <div class="font-bold text-sm text-[var(--foreground)]">${d.proximate_wet_closure_pct !== null ? d.proximate_wet_closure_pct + "%" : "N/A"}</div>
          </div>
          <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
            <div class="text-[11px] text-[var(--muted-foreground)] font-sans">Polymer Sum</div>
            <div class="font-bold text-sm text-[var(--foreground)]">${d.compositional_polymer_sum_dw_pct !== null ? d.compositional_polymer_sum_dw_pct + "% dw" : "N/A"}</div>
          </div>
          <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
            <div class="text-[11px] text-[var(--muted-foreground)] font-sans">Pretreatment Lift</div>
            <div class="font-bold text-sm text-[var(--foreground)]">${d.pretreatment_lift_factor !== null ? d.pretreatment_lift_factor + "×" : "N/A"}</div>
          </div>
          <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
            <div class="text-[11px] text-[var(--muted-foreground)] font-sans">Moisture (As-Is/Dry)</div>
            <div class="font-bold text-sm text-[var(--foreground)]">${d.moisture_as_is_pct !== null ? d.moisture_as_is_pct + "%" : "—"} / ${d.moisture_dried_pct !== null ? d.moisture_dried_pct + "%" : "—"}</div>
          </div>
        </div>
        <div class="p-2.5 rounded-lg bg-[var(--card)] border border-[var(--border)] flex flex-wrap items-center justify-between gap-2 text-xs">
          <span class="text-[var(--muted-foreground)]">
            Statistical Screen: <strong>${outSummary.flaggedActive || 0}</strong> active outlier group(s)
            ${suppressedTraceInline} ·
            <strong>${notes.length}</strong> distinct lab note group(s)
          </span>
          <a href="${QC_PAGE_FILENAME}?resource=${encRes}" class="px-2.5 py-1 rounded bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--border)] font-semibold hover:border-[var(--primary)]">
            Open QC &amp; Outlier Page &rarr;
          </a>
        </div>
      </div>
    </div>
  `;
}

function renderKpiStrip(filtered) {
  const resRecs = getResourceRecords();
  const psList = getResourcePreparedSamples();
  const fsList = getResourceFieldSamples();
  const ins = getResourceInsights();
  const d = (ins && ins.diagnostics) || {};

  const passCount = filtered.filter((r) => r.qc_status === "pass").length;
  const failCount = filtered.filter((r) => r.qc_status === "fail").length;
  const passRate = filtered.length
    ? ((passCount / filtered.length) * 100).toFixed(1)
    : "0.0";
  const activePs = new Set(
    filtered.map((r) => r.prepared_sample).filter(Boolean),
  ).size;
  const activeFs = new Set(filtered.map((r) => r.field_sample).filter(Boolean))
    .size;

  const geoids = Array.from(
    new Set(filtered.map((r) => r.geoid).filter(Boolean)),
  ).map(fmtGeoid);
  const geoStr = geoids.length ? geoids.join(", ") : "Statewide / Unassigned";

  const sliceBadgeSuffix = getActiveBundle().collaborator_slice_mode
    ? ` · Slice [${(getActiveBundle().slice_qc_statuses || ["pass"]).join("+").toUpperCase()}]`
    : "";
  document.getElementById("active-slice-badge").textContent =
    `${filtered.length} / ${resRecs.length} obs (${passRate}% QC Pass)${sliceBadgeSuffix}`;

  const polyStr =
    d.compositional_polymer_sum_dw_pct !== null &&
    d.compositional_polymer_sum_dw_pct !== undefined
      ? `${d.compositional_polymer_sum_dw_pct}% dw polymers`
      : d.glucan_dw_pct
        ? `Glucan ${d.glucan_dw_pct}% dw`
        : "Pending Comp";
  const ashStr =
    d.ash_pct !== null && d.ash_pct !== undefined
      ? `Ash: ${d.ash_pct}% · VS: ${d.volatile_solids_pct ?? "—"}%`
      : "Proximate pending";

  const convMain =
    d.best_glucose_yld_pct !== null && d.best_glucose_yld_pct !== undefined
      ? `${d.best_glucose_yld_pct}% Glu Yield`
      : d.titer_3hp_g_l
        ? `${d.titer_3hp_g_l} g/L 3-HP`
        : d.syngas_comb_pct
          ? `${d.syngas_comb_pct}% Syngas`
          : "Characterization Only";
  const convSub = d.best_glu_pt_method
    ? `Best PT: ${d.best_glu_pt_method}${d.titer_3hp_g_l ? " · 3-HP: " + d.titer_3hp_g_l + " g/L" : ""}`
    : d.syngas_h2_ppm
      ? `H2: ${fmtNum(d.syngas_h2_ppm, 0)} ppm`
      : "Aim 2 Conversion";

  const highRsdSub = state.hideHighRsd
    ? ` · RSD > 20% hidden (${PAGE1_RSD_LOOKUP.activeHighRsdGroupCount} grp)`
    : PAGE1_RSD_LOOKUP.activeHighRsdGroupCount > 0
      ? ` · ${PAGE1_RSD_LOOKUP.activeHighRsdGroupCount} High-RSD (>20%) grp`
      : "";
  const kpis = [
    {
      label: "Filtered Observations",
      value: `${filtered.length.toLocaleString()}`,
      sub: `${passRate}% QC Pass (${passCount}P · ${failCount}F)${highRsdSub}`,
    },
    {
      label: "Sample Lineage & Geography",
      value: `${activeFs} Field → ${activePs} Prep`,
      sub: `GEOID: ${geoStr}`,
    },
    { label: "Biochemical & Ash Signature", value: polyStr, sub: ashStr },
    { label: "Peak Conversion Performance", value: convMain, sub: convSub },
  ];

  document.getElementById("kpi-strip").innerHTML = kpis
    .map(
      (k) => `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-3.5 shadow-sm">
      <div class="text-xs font-medium text-[var(--muted-foreground)]">${k.label}</div>
      <div class="text-base sm:text-lg font-bold text-[var(--foreground)] mt-0.5 font-mono truncate" title="${k.value}">${k.value}</div>
      <div class="text-xs text-[var(--muted-foreground)] mt-0.5 truncate" title="${k.sub}">${k.sub}</div>
    </div>
  `,
    )
    .join("");

  const proxCnt = filtered.filter(
    (r) =>
      r.analysis_type === "Proximate Analysis" ||
      r.analysis_type === "Calorimetry",
  ).length;
  const compCnt = filtered.filter((r) =>
    [
      "Compositional Analysis",
      "Ultimate Analysis",
      "XRD Crystallinity",
    ].includes(r.analysis_type),
  ).length;
  const elemCnt = filtered.filter((r) =>
    ["ICP Elemental Analysis", "XRF Elemental Analysis"].includes(
      r.analysis_type,
    ),
  ).length;
  const convCnt = filtered.filter((r) =>
    [
      "Pretreatment & Hydrolysis",
      "Fermentation (Bioconversion)",
      "Gasification",
    ].includes(r.analysis_type),
  ).length;

  const labels = {
    overview: "1. Overview & Lineage",
    proximate: `2. Proximate & Calorimetry (${proxCnt})`,
    compositional: `3. Compositional, Ultimate & XRD (${compCnt})`,
    elemental: `4. ICP & XRF Elements (${elemCnt})`,
    conversion: `5. Pretreatment, Fermentation & Gasification (${convCnt})`,
  };
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    const t = btn.dataset.tab;
    btn.textContent = labels[t];
    btn.className =
      t === state.tab
        ? "tab-btn px-3.5 py-2 rounded-lg text-xs font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]"
        : "tab-btn px-3.5 py-2 rounded-lg text-xs font-semibold text-[var(--muted-foreground)] hover:text-[var(--foreground)]";
  });
}

function tabInsightBannerHtml(tabKey) {
  const ins = getResourceInsights();
  const text =
    ins &&
    ins.ai_narratives &&
    ins.ai_narratives.tab_insights &&
    ins.ai_narratives.tab_insights[tabKey];
  if (!text) return "";
  const out =
    (ins &&
      ins.outlier_screening &&
      ins.outlier_screening.by_tab &&
      ins.outlier_screening.by_tab[tabKey]) ||
    null;
  const activeFlags = out
    ? state.suppressTraceFlags
      ? (out.flagged_active ?? 0)
      : (out.flagged_raw ?? out.flagged_active ?? 0)
    : 0;
  const encRes = encodeURIComponent(state.resource);
  return `
    <div class="bg-[var(--card)] border border-[var(--primary)]/40 rounded-xl p-3.5 shadow-sm flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-start gap-2.5 flex-1 min-w-[260px]">
        <span class="px-2 py-0.5 rounded bg-[var(--primary)] text-[var(--primary-foreground)] font-mono text-xs font-bold shrink-0 mt-0.5">AI INSIGHT</span>
        <div class="text-xs text-[var(--muted-foreground)] leading-relaxed">${formatMdInline(text)}</div>
      </div>
      ${
        out && out.total_groups > 0
          ? `
        <a href="${QC_PAGE_FILENAME}?resource=${encRes}&domain=${tabKey}" class="px-2.5 py-1 rounded-lg text-xs font-mono font-semibold shrink-0 ${activeFlags > 0 ? "badge-warn" : "badge-pass"} hover:opacity-90">
          ${activeFlags > 0 ? `⚑ ${activeFlags} Outlier Flag(s)` : "✓ 0 Active Flags"} · Within-RSD ${out.within_rsd_median !== null ? fmtNum(out.within_rsd_median, 1) + "%" : "n=1"} &rarr;
        </a>
      `
          : ""
      }
    </div>
  `;
}

function emptyStateHtml(domainName) {
  return `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-8 text-center space-y-2">
      <div class="text-sm font-bold text-[var(--foreground)]">No ${domainName} Records in Current Filter Slice</div>
      <p class="text-xs text-[var(--muted-foreground)]">Try clicking <strong>Reset</strong> or switching to another biomass resource.</p>
    </div>
  `;
}

function renderOverviewTab(filtered) {
  const resRecs = getResourceRecords();
  const psList = getResourcePreparedSamples();
  const fsList = getResourceFieldSamples();
  const ins = getResourceInsights();
  const med = getActiveBundle().catalog_medians || {};
  const d = (ins && ins.diagnostics) || {};
  const p = (ins && ins.percentiles) || {};
  const encRes = encodeURIComponent(state.resource);

  const benchMetrics = [
    {
      label: "Glucan (% dw)",
      val: d.glucan_dw_pct,
      med: med.glucan_dw_pct,
      pct: p.glucan_dw_pct,
      max: 50,
      unit: "%",
    },
    {
      label: "Xylan (% dw)",
      val: d.xylan_dw_pct,
      med: med.xylan_dw_pct,
      pct: p.xylan_dw_pct,
      max: 30,
      unit: "%",
    },
    {
      label: "Lignin (% dw)",
      val: d.lignin_dw_pct,
      med: med.lignin_dw_pct,
      pct: p.lignin_dw_pct,
      max: 45,
      unit: "%",
    },
    {
      label: "Ash (% total)",
      val: d.ash_pct,
      med: med.ash_pct,
      pct: p.ash_pct,
      max: 40,
      unit: "%",
    },
    {
      label: "Peak PT Glucose Yield",
      val: d.best_glucose_yld_pct,
      med: med.best_glucose_yld_pct,
      pct: p.best_glucose_yld_pct,
      max: 100,
      unit: "%",
    },
    {
      label: "3-HP Titer (g/L)",
      val: d.titer_3hp_g_l,
      med: med.titer_3hp_g_l,
      pct: p.titer_3hp_g_l,
      max: 10,
      unit: " g/L",
    },
  ].filter((b) => b.val !== null && b.val !== undefined);

  const benchHtml = benchMetrics.length
    ? `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 class="text-base font-bold text-[var(--foreground)]">Statewide Biomass Catalog Benchmark Standing</h2>
          <p class="text-xs text-[var(--muted-foreground)]">Compares <strong>${state.resource}</strong> against the California biomass catalog median (vertical marker line).</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <div class="inline-flex flex-wrap items-center gap-2 px-2.5 py-1 rounded-lg bg-[var(--background)] border border-[var(--border)] text-[11px] font-mono text-[var(--muted-foreground)]">
            <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--primary)] inline-block"></span>Resource Mean</span>
            <span class="inline-flex items-center gap-1.5"><span class="w-0.5 h-3 bg-[var(--foreground)] inline-block"></span>CA Catalog Median</span>
            ${
              d.moisture_pct !== null || d.glucan_dw_pct !== null
                ? `
              <span class="text-[var(--border)]">|</span>
              <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--primary)] inline-block"></span>Moisture / Lignin</span>
              <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--secondary)] border border-[var(--border)] inline-block"></span>VS / Glucan</span>
              <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--accent)] inline-block"></span>Ash / Hemicellulose</span>
            `
                : ""
            }
          </div>
          <a href="resource_explorer_dashboard.html?resource=${encRes}" class="px-3 py-1 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--border)] hover:border-[var(--primary)]">
            Compare Side-by-Side with Other Resources &rarr;
          </a>
        </div>
      </div>
      ${
        d.moisture_pct !== null ||
        d.volatile_solids_pct !== null ||
        d.ash_pct !== null ||
        d.glucan_dw_pct !== null
          ? (() => {
              const mPct = d.moisture_pct || 0;
              const vsPct = d.volatile_solids_pct || 0;
              const aPct = d.ash_pct || 0;
              const proxTot = Math.max(100, mPct + vsPct + aPct || 100);
              const gPct = d.glucan_dw_pct || 0;
              const xPct = (d.xylan_dw_pct || 0) + (d.arabinan_dw_pct || 0);
              const lPct = d.lignin_dw_pct || 0;
              const remPct = Math.max(0, 100 - (gPct + xPct + lPct));
              return `
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
            ${
              mPct || vsPct || aPct
                ? `
            <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3 space-y-1.5">
              <div class="flex flex-wrap items-center justify-between gap-1 text-xs">
                <span class="font-semibold text-[var(--foreground)]">Overview Proximate Mass-Balance Mini-Bar</span>
                <span class="font-mono text-[11px] text-[var(--muted-foreground)]">Closure: <strong>${fmtNum(mPct + vsPct + aPct, 1)}%</strong></span>
              </div>
              <div class="w-full h-3.5 rounded-full bg-[var(--content)] overflow-hidden flex border border-[var(--border)]">
                <div style="width: ${Math.min(100, (mPct / proxTot) * 100)}%" class="bg-[var(--primary)] h-full" title="Moisture: ${fmtNum(mPct)}%"></div>
                <div style="width: ${Math.min(100, (vsPct / proxTot) * 100)}%" class="bg-[var(--secondary)] h-full border-l border-[var(--border)]" title="Volatile Solids: ${fmtNum(vsPct)}%"></div>
                <div style="width: ${Math.min(100, (aPct / proxTot) * 100)}%" class="bg-[var(--accent)] h-full border-l border-[var(--border)]" title="Ash: ${fmtNum(aPct)}%"></div>
              </div>
              <div class="flex flex-wrap items-center gap-3 text-[11px] font-mono text-[var(--muted-foreground)] pt-0.5">
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--primary)] inline-block"></span>Moisture ${fmtNum(mPct, 1)}%</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--secondary)] border border-[var(--border)] inline-block"></span>Volatile Solids ${fmtNum(vsPct, 1)}%</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--accent)] inline-block"></span>Ash ${fmtNum(aPct, 1)}%</span>
              </div>
            </div>`
                : ""
            }
            ${
              gPct || xPct || lPct
                ? `
            <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3 space-y-1.5">
              <div class="flex flex-wrap items-center justify-between gap-1 text-xs">
                <span class="font-semibold text-[var(--foreground)]">Overview Structural Polymer Mass-Balance Mini-Bar</span>
                <span class="font-mono text-[11px] text-[var(--muted-foreground)]">Polymers: <strong>${fmtNum(gPct + xPct + lPct, 1)}% dw</strong></span>
              </div>
              <div class="w-full h-3.5 rounded-full bg-[var(--content)] overflow-hidden flex border border-[var(--border)]">
                <div style="width: ${Math.min(100, lPct)}%" class="bg-[var(--primary)] h-full" title="Lignin: ${fmtNum(lPct)}%"></div>
                <div style="width: ${Math.min(100, gPct)}%" class="bg-[var(--secondary)] h-full border-l border-[var(--border)]" title="Glucan: ${fmtNum(gPct)}%"></div>
                <div style="width: ${Math.min(100, xPct)}%" class="bg-[var(--accent)] h-full border-l border-[var(--border)]" title="Hemicellulose (Xylan+Arabinan): ${fmtNum(xPct)}%"></div>
                <div style="width: ${Math.min(100, remPct)}%" class="bg-[var(--card)] h-full border-l border-[var(--border)]" title="Remainder (Ash + Extractives): ${fmtNum(remPct)}%"></div>
              </div>
              <div class="flex flex-wrap items-center gap-3 text-[11px] font-mono text-[var(--muted-foreground)] pt-0.5">
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--primary)] inline-block"></span>Lignin ${fmtNum(lPct, 1)}%</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--secondary)] border border-[var(--border)] inline-block"></span>Glucan ${fmtNum(gPct, 1)}%</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--accent)] inline-block"></span>Hemicellulose ${fmtNum(xPct, 1)}%</span>
                <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--card)] border border-[var(--border)] inline-block"></span>Other ${fmtNum(remPct, 1)}%</span>
              </div>
            </div>`
                : ""
            }
          </div>
        `;
            })()
          : ""
      }
      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        ${benchMetrics
          .map((b) => {
            const wVal = Math.min(100, Math.max(3, (b.val / b.max) * 100));
            const wMed = b.med
              ? Math.min(100, Math.max(2, (b.med / b.max) * 100))
              : 0;
            return `
            <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3.5 space-y-1.5">
              <div class="flex items-center justify-between text-xs">
                <span class="font-semibold text-[var(--foreground)]">${b.label}</span>
                <span class="font-mono font-bold text-[var(--foreground)]">${fmtNum(b.val)}${b.unit} ${b.pct ? `<span class="text-[var(--primary)]">(${b.pct}th %ile)</span>` : ""}</span>
              </div>
              <div class="relative w-full h-3 rounded-full bg-[var(--content)] overflow-hidden">
                <div class="h-full rounded-full bg-[var(--primary)]" style="width: ${wVal}%"></div>
                ${wMed ? `<div class="absolute top-0 bottom-0 w-0.5 bg-[var(--foreground)]" style="left: ${wMed}%" title="Catalog Median: ${b.med}${b.unit}"></div>` : ""}
              </div>
              <div class="flex justify-between text-[11px] font-mono text-[var(--muted-foreground)]">
                <span>Resource: ${fmtNum(b.val)}${b.unit}</span>
                <span>CA Median: ${b.med !== null ? fmtNum(b.med) + b.unit : "—"}</span>
              </div>
            </div>
          `;
          })
          .join("")}
      </div>
    </div>
  `
    : "";

  const rawAlignMode = state.timelineAlignMode || "collected";
  const alignMode =
    rawAlignMode === "collected" && fsList.length === 0 && psList.length > 0
      ? "prep"
      : rawAlignMode;
  const sortMode = state.timelineSortMode || "date";
  const encodeTooltip = (htmlStr) => {
    try {
      return window.btoa(unescape(encodeURIComponent(htmlStr)));
    } catch (_e) {
      return "";
    }
  };

  const resolvePsDateKey = (ps) => {
    if (ps && ps.prep_date) {
      const d = String(ps.prep_date).trim().slice(0, 10);
      if (d) return d;
    }
    const recs = resRecs.filter(
      (r) => normSampleKey(r.prepared_sample) === normSampleKey(ps && ps.name),
    );
    const recDates = recs
      .map((r) =>
        String(r.prep_date || r.exp_date || "")
          .trim()
          .slice(0, 10),
      )
      .filter((d) => d && d !== "Unrecorded")
      .sort();
    return recDates[0] || "";
  };

  const sortedFsList = [...fsList].sort((a, b) => {
    if (sortMode === "order") {
      return String(a.name || "").localeCompare(
        String(b.name || ""),
        undefined,
        { numeric: true, sensitivity: "base" },
      );
    }
    const da = a.collected_at
      ? String(a.collected_at).trim().slice(0, 10)
      : "9999-99-99";
    const db = b.collected_at
      ? String(b.collected_at).trim().slice(0, 10)
      : "9999-99-99";
    if (da !== db) return da.localeCompare(db);
    const pa = String(a.provider_code || a.provider || "").toLowerCase();
    const pb = String(b.provider_code || b.provider || "").toLowerCase();
    if (pa !== pb) return pa.localeCompare(pb);
    return String(a.name || "").localeCompare(String(b.name || ""), undefined, {
      numeric: true,
      sensitivity: "base",
    });
  });

  const fsOrderIndex = {};
  sortedFsList.forEach((fs, idx) => {
    fsOrderIndex[fs.name] = idx;
    const nk = normSampleKey(fs.name);
    if (nk) fsOrderIndex[nk] = idx;
  });

  const sortedPsList = [...psList].sort((a, b) => {
    if (sortMode === "order") {
      return String(a.name || "").localeCompare(
        String(b.name || ""),
        undefined,
        { numeric: true, sensitivity: "base" },
      );
    }
    const fsA = lookupFieldSample(a.field_sample_name) || {};
    const fsB = lookupFieldSample(b.field_sample_name) || {};
    const colA = fsA.collected_at
      ? String(fsA.collected_at).trim().slice(0, 10)
      : "9999-99-99";
    const colB = fsB.collected_at
      ? String(fsB.collected_at).trim().slice(0, 10)
      : "9999-99-99";
    const prepA = resolvePsDateKey(a) || "9999-99-99";
    const prepB = resolvePsDateKey(b) || "9999-99-99";
    if (prepA !== prepB) return prepA.localeCompare(prepB);
    if (colA !== colB) return colA.localeCompare(colB);
    const pa = String(
      a.provider_code || a.provider || fsA.provider_code || fsA.provider || "",
    ).toLowerCase();
    const pb = String(
      b.provider_code || b.provider || fsB.provider_code || fsB.provider || "",
    ).toLowerCase();
    if (pa !== pb) return pa.localeCompare(pb);
    return String(a.name || "").localeCompare(String(b.name || ""), undefined, {
      numeric: true,
      sensitivity: "base",
    });
  });

  const providerCodesPresent = Array.from(
    new Set(
      [
        ...sortedFsList.map((fs) =>
          (fs.provider_code || fs.provider || "unassigned").toLowerCase(),
        ),
        ...sortedPsList.map((ps) => {
          const parentFs = lookupFieldSample(ps.field_sample_name) || {};
          return (
            ps.provider_code ||
            ps.provider ||
            parentFs.provider_code ||
            parentFs.provider ||
            "unassigned"
          ).toLowerCase();
        }),
      ].filter(Boolean),
    ),
  );

  const providerLegendHtml = providerCodesPresent.length
    ? `
    <div id="lineage-provider-legend" class="flex flex-wrap items-center gap-2 text-[11px] font-mono">
      <span class="text-[var(--muted-foreground)] font-semibold uppercase tracking-wider">Provider Color Legend:</span>
      ${providerCodesPresent
        .map((code) => {
          const st = getProviderStyle(code);
          return `<span class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border font-semibold" style="background:${st.bg}; border-color:${st.border}; color:${st.color}"><span class="w-2 h-2 rounded-full" style="background:${st.color}"></span>${escapeHtml(st.label)} <span class="font-normal opacity-80">[${escapeHtml(st.code.toUpperCase())}]</span></span>`;
        })
        .join("")}
    </div>
  `
    : `<div id="lineage-provider-legend" class="hidden"></div>`;

  const buildFsNodeCard = (fs, compactOnAxis = true) => {
    const isSelected =
      normSampleKey(state.field_sample) === normSampleKey(fs.name) &&
      state.field_sample !== "all";
    const recs = filtered.filter(
      (r) => normSampleKey(r.field_sample) === normSampleKey(fs.name),
    );
    const colDate = fs.collected_at
      ? String(fs.collected_at).slice(0, 10)
      : "Date unrecorded";
    const geoLabel = fmtGeoid(fs.geoid);
    const childPreps = psList.filter(
      (p) => normSampleKey(p.field_sample_name) === normSampleKey(fs.name),
    ).length;
    const provStyle = getProviderStyle(fs.provider_code || fs.provider);
    const tooltipHtml = [
      `<div class="font-mono font-bold text-xs border-b border-[var(--border)] pb-1 mb-1 flex items-center justify-between gap-2"><span>🌱 Field Sample: ${escapeHtml(fs.name)}</span><span class="px-1.5 py-0.5 rounded text-[10px]" style="background:${provStyle.bg};color:${provStyle.color};border:1px solid ${provStyle.border}">${escapeHtml(provStyle.label)}</span></div>`,
      `<div><strong>Provider:</strong> <span class="font-semibold" style="color:${provStyle.color}">${escapeHtml(provStyle.label)} (${escapeHtml(provStyle.code.toUpperCase())})</span></div>`,
      `<div><strong>Collected Date:</strong> <span class="font-mono">${escapeHtml(colDate)}</span></div>`,
      `<div><strong>GEOID · County:</strong> <span class="font-mono text-[var(--primary)]">${escapeHtml(geoLabel)}</span></div>`,
      `<div><strong>Sampling Site:</strong> ${escapeHtml(fs.sampling_site || "—")}</div>`,
      `<div><strong>Sample Source:</strong> ${escapeHtml(fs.sample_source || "—")}</div>`,
      `<div><strong>Storage / Particle:</strong> ${escapeHtml(fs.field_storage || "—")} / ${escapeHtml(fs.particle_size || "—")}</div>`,
      fs.note
        ? `<div><strong>Field Note:</strong> ${escapeHtml(fs.note)}</div>`
        : "",
      `<div class="pt-1 border-t border-[var(--border)] font-mono text-[11px] text-[var(--primary)]">${childPreps} linked prepared sample(s) · ${recs.length} observation(s) (click card to filter)</div>`,
    ]
      .filter(Boolean)
      .join("");
    const safeFsNameJs = String(fs.name || "")
      .replace(/\\/g, "\\\\")
      .replace(/'/g, "\\'");
    return {
      dateKey: fs.collected_at
        ? String(fs.collected_at).slice(0, 10)
        : "Unrecorded",
      provStyle,
      name: fs.name,
      kind: "field",
      cardHtml: `
        <div data-fs-node="${escapeHtml(fs.name)}" data-provider-color="${provStyle.color}" data-selected="${isSelected ? "1" : "0"}" data-tooltip-b64="${encodeTooltip(tooltipHtml)}" onmouseenter="window.showLineageTooltip(event, this)" onmouseleave="window.hideLineageTooltip()" onclick="window.hideLineageTooltip(); setQuickFilter('field_sample', '${safeFsNameJs}')" class="cursor-pointer rounded-xl px-3 py-2 border transition relative shadow-sm hover:shadow-md ${compactOnAxis ? "w-48 shrink-0" : ""} ${isSelected ? "ring-2 ring-[var(--primary)]" : ""}" style="background:${provStyle.bg}; border-color:${isSelected ? "var(--primary)" : provStyle.border}; border-left: 4px solid ${provStyle.color}">
          <div class="flex items-center justify-between gap-1.5">
            <span class="inline-flex items-center gap-1.5 font-bold text-xs truncate" style="color:${provStyle.color}" title="Provider: ${escapeHtml(provStyle.label)}">
              <span class="w-2 h-2 rounded-full shrink-0" style="background:${provStyle.color}"></span>
              ${escapeHtml(provStyle.label)}
            </span>
            <span class="px-1.5 py-0.5 text-[9px] rounded font-mono font-bold shrink-0" style="background:var(--card); color:${provStyle.color}; border:1px solid ${provStyle.border}">FIELD</span>
          </div>
          <div class="mt-1 font-mono font-semibold text-[11px] text-[var(--foreground)] truncate" title="Field Sample: ${escapeHtml(fs.name)}">
            🌱 ${escapeHtml(fs.name)}
          </div>
          <div class="mt-1 flex items-center justify-between gap-1 text-[10px] font-mono text-[var(--muted-foreground)]">
            <span class="truncate" title="County: ${escapeHtml(geoLabel)}">📍 ${escapeHtml(geoLabel)}</span>
            <span class="shrink-0">${childPreps} prep · ${recs.length} obs</span>
          </div>
        </div>
      `,
    };
  };

  const buildPsNodeCard = (ps, compactOnAxis = true) => {
    const recs = filtered.filter(
      (r) => normSampleKey(r.prepared_sample) === normSampleKey(ps.name),
    );
    const totalAll = resRecs.filter(
      (r) => normSampleKey(r.prepared_sample) === normSampleKey(ps.name),
    ).length;
    const passCnt = recs.filter((r) => r.qc_status === "pass").length;
    const failCnt = recs.filter((r) => r.qc_status === "fail").length;
    const types =
      Array.from(new Set(recs.map((r) => r.analysis_type.split(" ")[0]))).join(
        ", ",
      ) || "None in slice";
    const isSelected =
      normSampleKey(state.prepared_sample) === normSampleKey(ps.name) &&
      state.prepared_sample !== "all";
    const parentFsObj = lookupFieldSample(ps.field_sample_name);
    const hasParentFs = Boolean(parentFsObj);
    const fsMeta = parentFsObj || {};
    const colDate = fsMeta.collected_at
      ? String(fsMeta.collected_at).slice(0, 10)
      : "—";
    const geoLabel = fmtGeoid(fsMeta.geoid);
    const resolvedPrepDate = resolvePsDateKey(ps);
    const prepDate = resolvedPrepDate || "Date unrecorded";
    const provCode =
      ps.provider_code ||
      ps.provider ||
      fsMeta.provider_code ||
      fsMeta.provider ||
      "unassigned";
    const provStyle = getProviderStyle(provCode);
    const tooltipHtml = [
      `<div class="font-mono font-bold text-xs border-b border-[var(--border)] pb-1 mb-1 flex items-center justify-between gap-2"><span>🧪 Prepared Sample: ${escapeHtml(ps.name)}</span><span class="px-1.5 py-0.5 rounded text-[10px]" style="background:${provStyle.bg};color:${provStyle.color};border:1px solid ${provStyle.border}">${escapeHtml(provStyle.label)}</span></div>`,
      `<div><strong>Provider:</strong> <span class="font-semibold" style="color:${provStyle.color}">${escapeHtml(provStyle.label)} (${escapeHtml(provStyle.code.toUpperCase())})</span></div>`,
      `<div><strong>Prepared / Run Date:</strong> <span class="font-mono">${escapeHtml(prepDate)}</span></div>`,
      `<div><strong>Prep Method:</strong> ${escapeHtml(ps.prep_method || "—")}</div>`,
      `<div><strong>Parent Field Sample:</strong> <span class="font-mono">${escapeHtml(ps.field_sample_name || "Unlinked / Direct")}</span> (Collected: ${escapeHtml(colDate)} · GEOID: ${escapeHtml(geoLabel)})</div>`,
      `<div><strong>Analytical Domains:</strong> ${escapeHtml(types)}</div>`,
      `<div><strong>Observations:</strong> <span class="font-mono">${recs.length} / ${totalAll} (${passCnt}P / ${failCnt}F)</span></div>`,
      ps.note
        ? `<div><strong>Prep Note:</strong> ${escapeHtml(ps.note)}</div>`
        : "",
    ]
      .filter(Boolean)
      .join("");
    const safePsNameJs = String(ps.name || "")
      .replace(/\\/g, "\\\\")
      .replace(/'/g, "\\'");
    const parentFsAttr = hasParentFs ? escapeHtml(parentFsObj.name) : "";
    return {
      dateKey: resolvedPrepDate || "Unrecorded",
      colDateKey: fsMeta.collected_at
        ? String(fsMeta.collected_at).slice(0, 10)
        : "Unrecorded",
      provStyle,
      name: ps.name,
      hasParentFs,
      kind: "prep",
      cardHtml: `
        <div data-ps-node="${escapeHtml(ps.name)}" data-parent-fs="${parentFsAttr}" data-provider-color="${provStyle.color}" data-selected="${isSelected ? "1" : "0"}" data-tooltip-b64="${encodeTooltip(tooltipHtml)}" onmouseenter="window.showLineageTooltip(event, this)" onmouseleave="window.hideLineageTooltip()" onclick="window.hideLineageTooltip(); setQuickFilter('prepared_sample', '${safePsNameJs}')" class="cursor-pointer rounded-xl px-3 py-2 border transition relative shadow-sm hover:shadow-md ${compactOnAxis ? "w-48 shrink-0" : ""} ${isSelected ? "ring-2 ring-[var(--primary)]" : ""}" style="background:${provStyle.bg}; border-color:${isSelected ? "var(--primary)" : provStyle.border}; border-left: 4px solid ${provStyle.color}">
          <div class="flex items-center justify-between gap-1.5">
            <span class="inline-flex items-center gap-1.5 font-bold text-xs truncate" style="color:${provStyle.color}" title="Provider: ${escapeHtml(provStyle.label)}">
              <span class="w-2 h-2 rounded-full shrink-0" style="background:${provStyle.color}"></span>
              ${escapeHtml(provStyle.label)}
            </span>
            <span class="px-1.5 py-0.5 text-[9px] rounded font-mono font-bold shrink-0" style="background:var(--card); color:${provStyle.color}; border:1px solid ${provStyle.border}">PREP</span>
          </div>
          <div class="mt-1 font-mono font-semibold text-[11px] text-[var(--foreground)] truncate" title="Prepared Sample: ${escapeHtml(ps.name)}">
            🧪 ${escapeHtml(ps.name)}
          </div>
          <div class="mt-1 flex items-center justify-between gap-1 text-[10px] font-mono text-[var(--muted-foreground)]">
            <span class="truncate" title="Method: ${escapeHtml(ps.prep_method || "Standard")}">${escapeHtml(ps.prep_method || "Standard")}</span>
            <span class="shrink-0">${recs.length} obs (${passCnt}P/${failCnt}F)</span>
          </div>
        </div>
      `,
    };
  };

  const fsBuiltNodes = sortedFsList.map((fs) => buildFsNodeCard(fs, true));
  const psBuiltNodes = sortedPsList.map((ps) => buildPsNodeCard(ps, true));
  const linkedPsList = sortedPsList.filter(
    (ps) => ps.field_sample_name && lookupFieldSample(ps.field_sample_name),
  );
  const orphanPsList = sortedPsList.filter(
    (ps) => !ps.field_sample_name || !lookupFieldSample(ps.field_sample_name),
  );
  const orphanPsCards = orphanPsList.length
    ? orphanPsList.map((ps) => buildPsNodeCard(ps, false).cardHtml).join("")
    : "";

  // Group sample nodes by unique calendar date so same-date samples share a single point on the timeline with stacked cards
  const groupTimelineNodesByDate = (nodes) => {
    const groups = [];
    const byDate = {};
    nodes.forEach((item) => {
      const dk = item.dateKey || "Unrecorded";
      if (!byDate[dk]) {
        byDate[dk] = { dateKey: dk, items: [] };
        groups.push(byDate[dk]);
      }
      byDate[dk].items.push(item);
    });
    if (sortMode !== "order") {
      groups.sort((a, b) => {
        const da = a.dateKey === "Unrecorded" ? "9999-99-99" : a.dateKey;
        const db = b.dateKey === "Unrecorded" ? "9999-99-99" : b.dateKey;
        return da.localeCompare(db);
      });
    }
    return groups;
  };

  // Build literal horizontal timeline columns (time on X-axis, one point per unique date, same-date provider cards stacked vertically)
  const renderSingleAxisBranchTimeline = (nodes, axisLabel) => {
    if (!nodes.length) {
      return `<div class="py-6 text-center text-xs text-[var(--muted-foreground)]">No samples cataloged for ${escapeHtml(axisLabel)}.</div>`;
    }
    const dateGroups = groupTimelineNodesByDate(nodes);
    const colsHtml = dateGroups
      .map((group) => {
        const stemColor = group.items[group.items.length - 1].provStyle.color;
        const stackedCardsHtml = group.items
          .map((item) => item.cardHtml)
          .join("");
        const countBadgeHtml =
          group.items.length > 1
            ? `<span class="ml-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-[var(--secondary)] text-[var(--primary)]">${group.items.length}×</span>`
            : "";
        return `
        <div data-timeline-date="${escapeHtml(group.dateKey)}" data-date-stack-count="${group.items.length}" class="flex flex-col justify-end items-center shrink-0 px-2.5 min-w-[12.5rem] relative">
          <div data-date-stack="${escapeHtml(group.dateKey)}" class="flex flex-col justify-end items-center gap-1.5 w-full">
            ${stackedCardsHtml}
          </div>
          <div class="w-0.5 h-5 shrink-0" style="background:${stemColor}"></div>
          <div class="relative z-10 flex flex-col items-center">
            <div class="w-3.5 h-3.5 rounded-full border-2 bg-[var(--card)] shadow-sm" style="border-color:${stemColor}; background:${stemColor}"></div>
            <span class="mt-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-[var(--card)] text-[var(--foreground)] border border-[var(--border)] shadow-xs whitespace-nowrap inline-flex items-center">
              📅 ${escapeHtml(group.dateKey)}${countBadgeHtml}
            </span>
          </div>
        </div>
      `;
      })
      .join("");

    return `
      <div id="lineage-horizontal-timeline" class="relative overflow-x-auto pb-3 pt-2">
        <div class="inline-flex items-end min-w-full relative px-4">
          <div class="absolute left-4 right-4 bottom-[26px] h-0.5 bg-[var(--border)] pointer-events-none" style="z-index: 1;"></div>
          <div class="sticky left-0 z-20 flex items-center pr-3 pb-1.5">
            <span class="px-2 py-1 rounded-md text-[10px] font-mono font-bold uppercase tracking-wider bg-[var(--secondary)] text-[var(--primary)] border border-[var(--border)] shadow-xs whitespace-nowrap">
              ⏱ ${escapeHtml(axisLabel)} &rarr;
            </span>
          </div>
          ${colsHtml}
        </div>
      </div>
    `;
  };

  // Dual-track horizontal timeline for 'auto' mode (Track 1 · Field Samples above spine, Track 2 · Prepared Samples below spine, stacked by date)
  const renderDualTrackHorizontalTimeline = () => {
    const fsGroups = groupTimelineNodesByDate(fsBuiltNodes);
    const psGroups = groupTimelineNodesByDate(psBuiltNodes);

    const fsRowHtml = fsGroups.length
      ? fsGroups
          .map((group) => {
            const stemColor =
              group.items[group.items.length - 1].provStyle.color;
            const countBadgeHtml =
              group.items.length > 1
                ? `<span class="ml-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-[var(--secondary)] text-[var(--primary)]">${group.items.length}×</span>`
                : "";
            return `
        <div data-timeline-date="${escapeHtml(group.dateKey)}" data-date-stack-count="${group.items.length}" class="flex flex-col justify-end items-center shrink-0 px-2">
          <div data-date-stack="${escapeHtml(group.dateKey)}" class="flex flex-col justify-end items-center gap-1.5">
            ${group.items.map((item) => item.cardHtml).join("")}
          </div>
          <div class="w-0.5 h-4" style="background:${stemColor}"></div>
          <span class="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-[var(--card)] text-[var(--foreground)] border border-[var(--border)] whitespace-nowrap inline-flex items-center">📅 ${escapeHtml(group.dateKey)}${countBadgeHtml}</span>
        </div>
      `;
          })
          .join("")
      : `<div class="text-xs text-[var(--muted-foreground)] py-2">No field samples cataloged.</div>`;

    const psRowHtml = psGroups.length
      ? psGroups
          .map((group) => {
            const stemColor = group.items[0].provStyle.color;
            const countBadgeHtml =
              group.items.length > 1
                ? `<span class="ml-1 px-1.5 py-0.2 rounded-full text-[9px] font-mono font-semibold bg-[var(--secondary)] text-[var(--primary)]">${group.items.length}×</span>`
                : "";
            return `
        <div data-timeline-date="${escapeHtml(group.dateKey)}" data-date-stack-count="${group.items.length}" class="flex flex-col justify-start items-center shrink-0 px-2">
          <span class="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-[var(--card)] text-[var(--foreground)] border border-[var(--border)] whitespace-nowrap inline-flex items-center">📅 ${escapeHtml(group.dateKey)}${countBadgeHtml}</span>
          <div class="w-0.5 h-4" style="background:${stemColor}"></div>
          <div data-date-stack="${escapeHtml(group.dateKey)}" class="flex flex-col justify-start items-center gap-1.5">
            ${group.items.map((item) => item.cardHtml).join("")}
          </div>
        </div>
      `;
          })
          .join("")
      : `<div class="text-xs text-[var(--muted-foreground)] py-2">No prepared samples cataloged.</div>`;

    return `
      <div id="lineage-horizontal-timeline" class="space-y-2 relative overflow-x-auto pb-2">
        <div class="space-y-1 relative z-10">
          <div class="text-[11px] font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Track 1 · Field Samples (Collection Date &amp; Provider)</div>
          <div id="lineage-track-field" class="flex items-end gap-2 pb-2">${fsRowHtml}</div>
        </div>
        <div class="relative w-full h-6 flex items-center">
          <div class="w-full h-0.5 bg-[var(--border)]"></div>
          <span class="absolute right-2 px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--card)] text-[var(--muted-foreground)] border border-[var(--border)]">TIME (X-AXIS) &rarr;</span>
        </div>
        <div class="space-y-1 relative z-10">
          <div class="text-[11px] font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Track 2 · Prepared Samples (Prep / Run Date &amp; Provider)</div>
          <div id="lineage-track-prep" class="flex items-start gap-2 pt-2">${psRowHtml}</div>
        </div>
      </div>
    `;
  };

  const activeTimelineHtml =
    alignMode === "collected"
      ? `<div class="text-[11px] font-bold uppercase tracking-wider text-[var(--muted-foreground)] mb-1">Track 1 · Field Samples — Horizontal Timeline by Field Collection Date</div>` +
        renderSingleAxisBranchTimeline(
          fsBuiltNodes,
          "Field Sample Collection Date (X-Axis)",
        )
      : alignMode === "prep"
        ? `<div class="text-[11px] font-bold uppercase tracking-wider text-[var(--muted-foreground)] mb-1">Track 2 · Prepared Samples — Horizontal Timeline by Prepared Sample Run Date</div>` +
          renderSingleAxisBranchTimeline(
            psBuiltNodes,
            "Prepared Sample Run Date (X-Axis)",
          )
        : renderDualTrackHorizontalTimeline();

  const byType = [
    {
      name: "Proximate Analysis",
      tbl: "proximate_record",
      tab: "proximate",
      qcDomain: "proximate",
      desc: "Moisture, Total Solids, Volatile Solids, Ash (% total weight)",
    },
    {
      name: "Calorimetry",
      tbl: "calorimetry_record",
      tab: "proximate",
      qcDomain: "proximate",
      desc: "Bomb calorimetry HHV runs & metadata",
    },
    {
      name: "Compositional Analysis",
      tbl: "compositional_record",
      tab: "compositional",
      qcDomain: "compositional",
      desc: "Glucan, Xylan, Lignin, Arabinan, Monomeric Sugars (% dw)",
    },
    {
      name: "Ultimate Analysis",
      tbl: "ultimate_record",
      tab: "compositional",
      qcDomain: "compositional",
      desc: "CHNSO combustion & ADF/Crude Fiber metrics",
    },
    {
      name: "XRD Crystallinity",
      tbl: "xrd_record",
      tab: "compositional",
      qcDomain: "compositional",
      desc: "Cellulose crystallinity index (%)",
    },
    {
      name: "ICP Elemental Analysis",
      tbl: "icp_record",
      tab: "elemental",
      qcDomain: "elemental",
      desc: "Inductively Coupled Plasma minerals (ppm)",
    },
    {
      name: "XRF Elemental Analysis",
      tbl: "xrf_record",
      tab: "elemental",
      qcDomain: "elemental",
      desc: "X-Ray Fluorescence multi-element profile (ppm)",
    },
    {
      name: "Pretreatment & Hydrolysis",
      tbl: "pretreatment_record",
      tab: "conversion",
      qcDomain: "pretreatment",
      desc: "Monomeric Glucose & Xylose yields across pretreatment chemistries",
    },
    {
      name: "Fermentation (Bioconversion)",
      tbl: "fermentation_record",
      tab: "conversion",
      qcDomain: "fermentation",
      desc: "3-HP & Ethanol titer/yield, sugar consumption (t0 -> tEOF), OD600",
    },
    {
      name: "Gasification",
      tbl: "gasification_record",
      tab: "conversion",
      qcDomain: "fermentation",
      desc: "Syngas H2/CO/CH4/CO2, combustible gas fraction vs. LFL, char & tar",
    },
  ].filter((t) => resRecs.some((r) => r.analysis_type === t.name));

  const typeRows = byType
    .map((t) => {
      const recs = filtered.filter((r) => r.analysis_type === t.name);
      const passCnt = recs.filter((r) => r.qc_status === "pass").length;
      const failCnt = recs.filter((r) => r.qc_status === "fail").length;
      const tabOut =
        ins &&
        ins.outlier_screening &&
        ins.outlier_screening.by_tab &&
        ins.outlier_screening.by_tab[t.qcDomain];
      const flagCnt = tabOut
        ? state.suppressTraceFlags
          ? (tabOut.flagged_active ?? 0)
          : (tabOut.flagged_raw ?? tabOut.flagged_active ?? 0)
        : 0;
      const wMed = tabOut ? tabOut.within_rsd_median : null;
      return `
      <tr class="border-t border-[var(--border)] hover:bg-[var(--background)] transition text-xs">
        <td class="py-2.5 px-3 font-semibold text-[var(--foreground)]">${t.name} <span class="font-mono font-normal text-[var(--muted-foreground)]">(${t.tbl})</span></td>
        <td class="py-2.5 px-3 text-[var(--muted-foreground)]">${t.desc}</td>
        <td class="py-2.5 px-3 font-mono text-right font-semibold">${recs.length}</td>
        <td class="py-2.5 px-3 font-mono text-right">${passCnt}P / ${failCnt}F</td>
        <td class="py-2.5 px-3 font-mono text-right">
          <span>Within-RSD: <strong>${wMed !== null && wMed !== undefined ? fmtNum(wMed, 1) + "%" : "n=1"}</strong></span>
          ${flagCnt > 0 ? `<a href="${QC_PAGE_FILENAME}?resource=${encRes}&domain=${t.qcDomain}" class="ml-2 px-1.5 py-0.5 rounded badge-warn text-[11px] font-bold hover:underline">⚑ ${flagCnt}</a>` : ""}
        </td>
        <td class="py-2.5 px-3 text-right">
          <button onclick="switchTab('${t.tab}')" class="px-2.5 py-1 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:border-[var(--primary)]">View Tab</button>
        </td>
      </tr>
    `;
    })
    .join("");

  const isLineageOpen =
    state.overviewLineageExpanded !== null
      ? Boolean(state.overviewLineageExpanded)
      : fsList.length <= 4;

  return `
    ${benchHtml}

    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-bold text-[var(--foreground)]">Sample Timeline (Time on X-Axis · Provider Cards Branching by Date)</h2>
          <p class="text-xs text-[var(--muted-foreground)]">${fsList.length} Field Sample(s) &amp; ${psList.length} Prepared Sample(s). Toggle between Field Collection Date and Prepared Sample Run Date; hover any provider card on the timeline for full sample details or click to filter${fsList.length > 4 ? " · Auto-collapsed for high-sample resources" : ""}.</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <button id="btn-toggle-overview-lineage" type="button" onclick="toggleOverviewLineage()" class="px-3 py-1 rounded-lg text-xs font-semibold bg-[var(--background)] text-[var(--foreground)] border border-[var(--border)] hover:border-[var(--primary)] transition">
            ${isLineageOpen ? "▾ Collapse Lineage Cards" : `▸ Expand Field Sample & Experiment Lineage (${fsList.length} samples · ${psList.length} preps)`}
          </button>
          <div class="inline-flex items-center rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5 text-xs" role="group" aria-label="Timeline Date Axis Mode">
            <button type="button" onclick="setSubMode('timelineAlignMode', 'collected')" class="px-2.5 py-1 rounded-md font-semibold transition ${alignMode === "collected" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"}" title="Show Field Samples on horizontal timeline by collection date">🌱 Align by Field Collection Date (${fsList.length})</button>
            <button type="button" onclick="setSubMode('timelineAlignMode', 'prep')" class="px-2.5 py-1 rounded-md font-semibold transition ${alignMode === "prep" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"}" title="Show Prepared Samples on horizontal timeline by run/prep date">🧪 Align by Prep / Run Date (${psList.length})</button>
            <button type="button" onclick="setSubMode('timelineAlignMode', 'auto')" class="px-2.5 py-1 rounded-md font-semibold transition ${alignMode === "auto" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"}" title="Show both Field and Prepared tracks with parent-child connectors">🔗 Both Tracks (Field &rarr; Prep)</button>
          </div>
          <div class="inline-flex items-center rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5 text-xs" role="group" aria-label="Timeline Sort Order">
            <button type="button" onclick="setSubMode('timelineSortMode', 'date')" class="px-2 py-1 rounded-md font-semibold transition ${sortMode === "date" ? "bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--primary)]/40" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"}">By Date</button>
            <button type="button" onclick="setSubMode('timelineSortMode', 'order')" class="px-2 py-1 rounded-md font-semibold transition ${sortMode === "order" ? "bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--primary)]/40" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"}">By Sample Order</button>
          </div>
          <a href="resource_explorer_dashboard.html?resource=${encRes}" class="px-2.5 py-1 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--foreground)] border border-[var(--border)] hover:border-[var(--primary)]">
            Compare in Explorer &rarr;
          </a>
        </div>
      </div>
      <div id="overview-lineage-container" class="${isLineageOpen ? "space-y-4" : "hidden space-y-4"}">
        ${providerLegendHtml}
        <div id="lineage-hover-tooltip" class="hidden fixed z-50 pointer-events-none max-w-xs rounded-xl p-3 text-xs bg-[var(--card)] text-[var(--foreground)] border border-[var(--primary)] shadow-xl space-y-1"></div>
        <div id="lineage-timeline-tracks-wrap" class="relative space-y-2">
          ${activeTimelineHtml}
          ${
            orphanPsCards
              ? `
            <div id="lineage-unlinked-prep-group" class="space-y-1.5 pt-3 border-t border-[var(--border)] relative z-10">
              <div class="text-xs font-bold uppercase tracking-wider text-[var(--muted-foreground)]">Unlinked Prepared Samples (No Field Sample Record · ${orphanPsList.length})</div>
              <div class="flex flex-wrap gap-2.5">${orphanPsCards}</div>
            </div>
          `
              : ""
          }
          <svg id="lineage-svg-overlay" class="absolute inset-0 w-full h-full pointer-events-none hidden md:block" style="z-index: 1;"></svg>
        </div>
      </div>
    </div>

    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm overflow-x-auto">
      <h2 class="text-base font-bold text-[var(--foreground)] mb-3">Analytical &amp; Conversion Domain Coverage</h2>
      <table class="w-full text-left border-collapse">
        <thead>
          <tr class="text-xs font-semibold text-[var(--muted-foreground)] border-b border-[var(--border)]">
            <th class="py-2 px-3">Domain / Table</th>
            <th class="py-2 px-3">Measured Parameters</th>
            <th class="py-2 px-3 text-right">Observations</th>
            <th class="py-2 px-3 text-right">QC Split</th>
            <th class="py-2 px-3 text-right">Tech Repeatability</th>
            <th class="py-2 px-3 text-right">Explore</th>
          </tr>
        </thead>
        <tbody>${typeRows}</tbody>
      </table>
    </div>
  `;
}

function renderProximateTab(filtered) {
  const recs = filtered.filter(
    (r) => r.analysis_type === "Proximate Analysis" && r.value !== null,
  );
  const calRecs = filtered.filter((r) => r.analysis_type === "Calorimetry");
  if (recs.length === 0 && calRecs.length === 0) {
    return emptyStateHtml("Proximate Analysis & Calorimetry");
  }

  const groupKeyFn = (r) => {
    if (state.repMode === "field_exp_mean_sd")
      return `Field: ${r.field_sample || r.prepared_sample} · ${r.experiment}`;
    if (state.proxGroupMode === "exp_method")
      return `${r.experiment || "unassigned"} · ${r.prep_method || "unassigned"}`;
    if (state.proxGroupMode === "ps_exp")
      return `${r.prepared_sample} · ${r.experiment}`;
    if (state.proxGroupMode === "by_date")
      return `Col: ${r.collected_date || "—"} · Prep: ${r.prep_date || "—"} (${r.prepared_sample})`;
    return r.prepared_sample;
  };

  const groups = Array.from(new Set(recs.map(groupKeyFn)));
  const params = ["moisture", "total solids", "volatile solids", "ash"];

  const massBalanceHtml = groups
    .map((g) => {
      const gRecs = recs.filter(
        (r) =>
          groupKeyFn(r) === g &&
          String(r.qc_status || "pass").toLowerCase() !== "fail",
      );
      const mStat = calcStats(
        gRecs
          .filter((r) => String(r.parameter || "").toLowerCase() === "moisture")
          .map((r) => r.value),
      );
      const tsStat = calcStats(
        gRecs
          .filter(
            (r) => String(r.parameter || "").toLowerCase() === "total solids",
          )
          .map((r) => r.value),
      );
      const vsStat = calcStats(
        gRecs
          .filter((r) =>
            ["volatile solids", "volatile matter"].includes(
              String(r.parameter || "").toLowerCase(),
            ),
          )
          .map((r) => r.value),
      );
      const fcStat = calcStats(
        gRecs
          .filter(
            (r) => String(r.parameter || "").toLowerCase() === "fixed carbon",
          )
          .map((r) => r.value),
      );
      const ashStat = calcStats(
        gRecs
          .filter((r) =>
            ["ash", "ash solids"].includes(
              String(r.parameter || "").toLowerCase(),
            ),
          )
          .map((r) => r.value),
      );

      const m =
        mStat.mean !== null && mStat.mean !== undefined ? mStat.mean : 0;
      const vs =
        vsStat.mean !== null && vsStat.mean !== undefined
          ? vsStat.mean
          : fcStat.mean !== null && fcStat.mean !== undefined
            ? 100 - fcStat.mean
            : 0;
      const ash =
        ashStat.mean !== null && ashStat.mean !== undefined ? ashStat.mean : 0;
      const sumWet = Number((m + vs + ash).toFixed(2));
      const outOfBounds = sumWet > 0 && (sumWet < 95.0 || sumWet > 105.0);
      const proxBadge = outOfBounds
        ? `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold badge-warn" title="Data Portal proximate_sum = ${fmtNum(sumWet, 1)}% (outside 95–105%)">⚑ Proximate Sum (${fmtNum(sumWet, 1)}%)</span>`
        : `<span class="px-1.5 py-0.5 rounded text-[11px] font-mono badge-pass" title="Data Portal proximate_sum within 95–105%">✓ 95–105% OK</span>`;

      return `
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3.5">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
          <span class="font-mono font-semibold text-xs text-[var(--foreground)]">${g}</span>
          <span class="text-xs font-mono text-[var(--muted-foreground)] flex items-center gap-2">
            <span>Moisture (${fmtNum(m)}%) + VS (${fmtNum(vs)}%) + Ash (${fmtNum(ash)}%) = <strong class="text-[var(--foreground)]">${fmtNum(sumWet)}%</strong> | Total Solids = <strong class="text-[var(--foreground)]">${fmtNum(tsStat.mean)}%</strong></span>
            ${proxBadge}
          </span>
        </div>
        <div class="w-full h-5 rounded-lg bg-[var(--content)] overflow-hidden flex border border-[var(--border)]">
          <div style="width: ${Math.min(100, (m / Math.max(100, sumWet || 1)) * 100)}%" class="bg-[var(--primary)] h-full flex items-center justify-center text-xs text-[var(--primary-foreground)] font-mono truncate" title="Moisture: ${fmtNum(m)}%">${m > 8 ? "M " + fmtNum(m, 1) + "%" : ""}</div>
          <div style="width: ${Math.min(100, (vs / Math.max(100, sumWet || 1)) * 100)}%" class="bg-[var(--secondary)] h-full flex items-center justify-center text-xs text-[var(--secondary-foreground)] font-mono truncate border-l border-[var(--border)]" title="Volatile Solids: ${fmtNum(vs)}%">${vs > 8 ? "VS " + fmtNum(vs, 1) + "%" : ""}</div>
          <div style="width: ${Math.min(100, (ash / Math.max(100, sumWet || 1)) * 100)}%" class="bg-[var(--accent)] h-full flex items-center justify-center text-xs text-[var(--foreground)] font-mono truncate border-l border-[var(--border)]" title="Ash: ${fmtNum(ash)}%">${ash > 8 ? "Ash " + fmtNum(ash, 1) + "%" : ""}</div>
        </div>
      </div>
    `;
    })
    .join("");

  const paramCards = params
    .map((param) => {
      const pRecs = recs.filter((r) => r.parameter === param);
      if (pRecs.length === 0) return "";
      const rowsHtml = groups
        .map((g) => {
          const gRecs = pRecs.filter((r) => groupKeyFn(r) === g);
          if (gRecs.length === 0) return "";
          const st = calcStats(gRecs.map((r) => r.value));
          const pct = Math.min(100, Math.max(2, st.mean || 0));
          const dots =
            state.repMode === "replicates"
              ? gRecs
                  .map((r) =>
                    buildAuditChipHtml(r, gRecs, `${fmtNum(r.value)}%`),
                  )
                  .join(" ")
              : `<span class="font-mono text-xs text-[var(--foreground)] font-semibold">Mean ± SD: ${fmtNum(st.mean)}% ± ${fmtNum(st.sd)}% (n=${st.n})</span>`;
          return `
        <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg p-3 space-y-1.5">
          <div class="flex items-center justify-between text-xs gap-2">
            <span class="font-mono font-semibold text-[var(--foreground)]">${g}</span>
            <div class="flex items-center gap-1.5">
              <span class="font-mono font-bold text-[var(--foreground)]">${fmtNum(st.mean)}% <span class="font-normal text-[var(--muted-foreground)]">± ${fmtNum(st.sd)} (n=${st.n})</span></span>
              ${buildAuditGroupBtnHtml(gRecs, "⚑ Audit")}
            </div>
          </div>
          <div class="w-full h-2.5 rounded-full bg-[var(--content)] overflow-hidden">
            <div class="h-full rounded-full bg-[var(--primary)]" style="width: ${pct}%"></div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-1 pt-0.5 text-xs text-[var(--muted-foreground)]">
            <span class="flex flex-wrap items-center gap-1">${state.repMode === "replicates" ? "Replicates (click to audit):" : "Summary:"} ${dots}</span>
            <span class="font-mono">Range: ${fmtNum(st.min)}–${fmtNum(st.max)}%</span>
          </div>
        </div>
      `;
        })
        .join("");

      return `
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm space-y-3">
        <div class="flex items-center justify-between border-b border-[var(--border)] pb-2">
          <h3 class="text-sm font-bold uppercase tracking-wide text-[var(--foreground)]">${param}</h3>
          <span class="text-xs font-mono text-[var(--muted-foreground)]">Unit: % total weight · ${pRecs.length} obs</span>
        </div>
        <div class="space-y-2.5">${rowsHtml}</div>
      </div>
    `;
    })
    .join("");

  const calHtml = calRecs.length
    ? `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-3">
      <h3 class="text-base font-bold text-[var(--foreground)]">Bomb Calorimetry Runs (${calRecs.length} calorimetry_record entries)</h3>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        ${calRecs
          .map((r) => {
            const sibs = calRecs.filter(
              (x) =>
                x.prepared_sample === r.prepared_sample &&
                x.experiment === r.experiment,
            );
            const cleanCalNote = stripQcAuditAnnotations(r.note);
            return `
          <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3.5 space-y-1 text-xs">
            <div class="flex items-center justify-between font-mono">
              <span class="font-bold text-[var(--foreground)]">Record: ${r.record_id}</span>
              <span class="flex items-center gap-1.5">${qcBadgeHtml(r.qc_status)} ${buildAuditChipHtml(r, sibs, "⚑ Audit")}</span>
            </div>
            <div class="text-[var(--muted-foreground)]">Sample: <span class="font-mono text-[var(--foreground)]">${r.prepared_sample}</span> · Exp: <span class="font-mono">${r.experiment}</span></div>
            ${cleanCalNote ? `<div class="mt-1 p-2 rounded bg-[var(--card)] border border-[var(--border)] font-mono text-[var(--foreground)]">Note: "${cleanCalNote}"</div>` : ""}
          </div>
        `;
          })
          .join("")}
      </div>
    </div>
  `
    : "";

  return `
    ${tabInsightBannerHtml("proximate")}
    ${
      recs.length
        ? `
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 class="text-base font-bold text-[var(--foreground)]">Wet-Basis Proximate Mass Balance Closure (${recs.length} Observations)</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Moisture + Volatile Solids + Ash closure across prepared samples, drying protocols, and collection/prep dates.</p>
            <div class="flex flex-wrap items-center gap-3 text-[11px] font-mono text-[var(--muted-foreground)] pt-1.5">
              <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--primary)] inline-block"></span>Moisture (M)</span>
              <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--secondary)] border border-[var(--border)] inline-block"></span>Volatile Solids (VS)</span>
              <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--accent)] inline-block"></span>Ash</span>
            </div>
          </div>
          <div class="inline-flex rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5">
            <button onclick="setSubMode('proxGroupMode', 'exp_method')" class="px-3 py-1 rounded-md text-xs font-semibold ${state.proxGroupMode === "exp_method" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">By Experiment × Method</button>
            <button onclick="setSubMode('proxGroupMode', 'ps_exp')" class="px-3 py-1 rounded-md text-xs font-semibold ${state.proxGroupMode === "ps_exp" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">By Sample × Experiment</button>
            <button onclick="setSubMode('proxGroupMode', 'ps')" class="px-3 py-1 rounded-md text-xs font-semibold ${state.proxGroupMode === "ps" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">By Prepared Sample</button>
            <button onclick="setSubMode('proxGroupMode', 'by_date')" class="px-3 py-1 rounded-md text-xs font-semibold ${state.proxGroupMode === "by_date" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">By Collection / Prep Date</button>
          </div>
        </div>
        <div class="space-y-2.5">${massBalanceHtml}</div>
      </div>
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">${paramCards}</div>
    `
        : ""
    }
    ${calHtml}
  `;
}

function renderCompositionalTab(filtered) {
  const compRecs = filtered.filter(
    (r) => r.analysis_type === "Compositional Analysis" && r.value !== null,
  );
  const ultRecs = filtered.filter(
    (r) => r.analysis_type === "Ultimate Analysis" && r.value !== null,
  );
  const xrdRecs = filtered.filter(
    (r) => r.analysis_type === "XRD Crystallinity" && r.value !== null,
  );

  if (compRecs.length === 0 && ultRecs.length === 0 && xrdRecs.length === 0) {
    return emptyStateHtml("Compositional, Ultimate & XRD Analysis");
  }

  const order = [
    "glucan",
    "glucose",
    "xylan",
    "xylose",
    "lignin",
    "lignin+",
    "arabinan",
    "arabinose",
  ];
  const cardsHtml = order
    .map((param) => {
      const pRecs = compRecs.filter((r) => r.parameter === param);
      if (pRecs.length === 0) return "";
      const st = calcStats(pRecs.map((r) => r.value));
      const pct = Math.min(100, ((st.mean || 0) / 45) * 100);
      let repsHtml = "";
      if (state.repMode === "replicates") {
        repsHtml = pRecs
          .slice(0, 12)
          .map((r) => {
            const sibs = pRecs.filter(
              (x) =>
                x.prepared_sample === r.prepared_sample &&
                x.experiment === r.experiment,
            );
            return buildAuditChipHtml(
              r,
              sibs,
              `${r.prepared_sample} Rep ${r.replicate}: ${fmtNum(r.value)}%`,
            );
          })
          .join(" ");
      } else {
        const gKeyFn = (r) =>
          state.repMode === "field_exp_mean_sd"
            ? `${r.field_sample || r.prepared_sample} · ${r.experiment}`
            : `${r.prepared_sample} · ${r.experiment}`;
        const gKeys = Array.from(new Set(pRecs.map(gKeyFn)));
        repsHtml = gKeys
          .map((gk) => {
            const grpRecs = pRecs.filter((r) => gKeyFn(r) === gk);
            const gst = calcStats(grpRecs.map((r) => r.value));
            return buildAuditGroupBtnHtml(
              grpRecs,
              `${gk}: ${fmtNum(gst.mean)}±${fmtNum(gst.sd)}% (n=${gst.n})`,
            );
          })
          .join(" ");
      }
      return `
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-2">
        <div class="flex items-center justify-between gap-2">
          <div>
            <span class="text-sm font-bold uppercase text-[var(--foreground)]">${param}</span>
            <span class="ml-2 text-xs text-[var(--muted-foreground)] font-mono">(% dw · n=${st.n})</span>
          </div>
          <div class="flex items-center gap-1.5 text-sm font-mono font-bold text-[var(--foreground)]">
            <span>${fmtNum(st.mean)}% <span class="text-xs font-normal text-[var(--muted-foreground)]">± ${fmtNum(st.sd)}%</span></span>
            ${buildAuditGroupBtnHtml(pRecs, "⚑ Audit")}
          </div>
        </div>
        <div class="w-full h-3 rounded-full bg-[var(--content)] overflow-hidden">
          <div class="h-full rounded-full bg-[var(--primary)]" style="width: ${pct}%"></div>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-[var(--muted-foreground)]">
          <div class="flex flex-wrap gap-1.5">${repsHtml}</div>
          <span class="font-mono">Range: ${fmtNum(st.min)}–${fmtNum(st.max)}%</span>
        </div>
      </div>
    `;
    })
    .join("");

  const gMean =
    calcStats(
      compRecs.filter((r) => r.parameter === "glucan").map((r) => r.value),
    ).mean || 0;
  const xMean =
    calcStats(
      compRecs.filter((r) => r.parameter === "xylan").map((r) => r.value),
    ).mean || 0;
  const lMean =
    calcStats(
      compRecs
        .filter((r) => r.parameter === "lignin" || r.parameter === "lignin+")
        .map((r) => r.value),
    ).mean || 0;
  const aMean =
    calcStats(
      compRecs.filter((r) => r.parameter === "arabinan").map((r) => r.value),
    ).mean || 0;
  const polySum = gMean + xMean + lMean + aMean;
  const remSum = Math.max(0, 100 - polySum);

  const ultHtml = ultRecs.length
    ? `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-3">
      <h3 class="text-base font-bold text-[var(--foreground)]">Ultimate CHNSO &amp; Fiber Analysis (${ultRecs.length} Observations)</h3>
      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        ${Array.from(new Set(ultRecs.map((r) => r.parameter)))
          .map((p) => {
            const pRecs = ultRecs.filter((r) => r.parameter === p);
            const st = calcStats(pRecs.map((r) => r.value));
            const chips =
              state.repMode === "replicates"
                ? `<div class="flex flex-wrap gap-1 pt-1">${pRecs
                    .slice(0, 6)
                    .map((r) =>
                      buildAuditChipHtml(
                        r,
                        pRecs,
                        `${fmtNum(r.value)}${r.unit || "%"}`,
                      ),
                    )
                    .join(" ")}</div>`
                : "";
            return `
            <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3.5 space-y-1">
              <div class="flex justify-between items-center text-xs gap-1">
                <span class="font-bold uppercase text-[var(--foreground)]">${p}</span>
                <span class="flex items-center gap-1 font-mono font-bold">${fmtNum(st.mean)} ${pRecs[0].unit || "%"} (n=${st.n}) ${buildAuditGroupBtnHtml(pRecs, "⚑")}</span>
              </div>
              <div class="text-xs font-mono text-[var(--muted-foreground)]">Range: ${fmtNum(st.min)}–${fmtNum(st.max)}</div>
              ${chips}
            </div>
          `;
          })
          .join("")}
      </div>
    </div>
  `
    : "";

  const xrdHtml = xrdRecs.length
    ? `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-2">
      <h3 class="text-base font-bold text-[var(--foreground)]">XRD Crystallinity (${xrdRecs.length} Observations)</h3>
      <div class="flex flex-wrap gap-2">
        ${xrdRecs
          .map((r) =>
            buildAuditChipHtml(
              r,
              xrdRecs.filter(
                (x) =>
                  x.prepared_sample === r.prepared_sample &&
                  x.experiment === r.experiment,
              ),
              `${r.prepared_sample} Rep ${r.replicate}: ${fmtNum(r.value)}%`,
            ),
          )
          .join("")}
      </div>
    </div>
  `
    : "";

  return `
    ${tabInsightBannerHtml("compositional")}
    ${
      compRecs.length
        ? `
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
        <div>
          <h2 class="text-base font-bold text-[var(--foreground)]">Compositional Cell-Wall Characterization (${compRecs.length} Observations)</h2>
          <p class="text-xs text-[var(--muted-foreground)] mt-0.5">Structural polysaccharides and Klason lignin (% dry weight).</p>
        </div>
        <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-2">
          <div class="flex flex-wrap items-center justify-between text-xs gap-2">
            <span class="font-semibold text-[var(--foreground)]">Dry-Matter Structural Polymer Closure</span>
            <span class="font-mono text-[var(--muted-foreground)]">Glucan (${fmtNum(gMean)}%) + Xylan (${fmtNum(xMean)}%) + Lignin (${fmtNum(lMean)}%)${aMean ? " + Arabinan (" + fmtNum(aMean) + "%)" : ""} = <strong>${fmtNum(polySum)}% dw</strong></span>
          </div>
          <div class="w-full h-6 rounded-lg bg-[var(--content)] overflow-hidden flex border border-[var(--border)] text-xs font-mono">
            <div style="width: ${Math.min(100, lMean)}%" class="bg-[var(--primary)] text-[var(--primary-foreground)] flex items-center justify-center truncate" title="Lignin: ${fmtNum(lMean)}%">${lMean > 6 ? "Lig " + fmtNum(lMean, 1) + "%" : ""}</div>
            <div style="width: ${Math.min(100, gMean)}%" class="bg-[var(--secondary)] text-[var(--secondary-foreground)] flex items-center justify-center border-l border-[var(--border)] truncate" title="Glucan: ${fmtNum(gMean)}%">${gMean > 6 ? "Glu " + fmtNum(gMean, 1) + "%" : ""}</div>
            <div style="width: ${Math.min(100, xMean + aMean)}%" class="bg-[var(--accent)] text-[var(--foreground)] flex items-center justify-center border-l border-[var(--border)] truncate" title="Hemicellulose (Xylan+Arabinan): ${fmtNum(xMean + aMean)}%">${xMean + aMean > 5 ? "Xyl " + fmtNum(xMean + aMean, 1) + "%" : ""}</div>
            <div style="width: ${Math.min(100, remSum)}%" class="bg-[var(--card)] text-[var(--muted-foreground)] flex items-center justify-center border-l border-[var(--border)] truncate">Ash + Extractives / Protein (${fmtNum(remSum, 1)}%)</div>
          </div>
          <div class="flex flex-wrap items-center gap-3 text-[11px] font-mono text-[var(--muted-foreground)] pt-0.5">
            <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--primary)] inline-block"></span>Lignin (${fmtNum(lMean, 1)}%)</span>
            <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--secondary)] border border-[var(--border)] inline-block"></span>Glucan (${fmtNum(gMean, 1)}%)</span>
            <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--accent)] inline-block"></span>Hemicellulose / Xylan+Arabinan (${fmtNum(xMean + aMean, 1)}%)</span>
            <span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm bg-[var(--card)] border border-[var(--border)] inline-block"></span>Ash + Extractives / Protein (${fmtNum(remSum, 1)}%)</span>
          </div>
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">${cardsHtml}</div>
      </div>
    `
        : ""
    }
    ${ultHtml}
    ${xrdHtml}
  `;
}

function renderElementalTab(filtered) {
  const allElemRecs = filtered.filter(
    (r) =>
      (r.analysis_type === "ICP Elemental Analysis" ||
        r.analysis_type === "XRF Elemental Analysis") &&
      r.value !== null &&
      r.parameter !== "(metadata only)",
  );
  if (allElemRecs.length === 0)
    return emptyStateHtml("ICP & XRF Elemental Analysis");

  const recs = allElemRecs.filter((r) => {
    if (state.elemSourceMode === "icp")
      return r.analysis_type === "ICP Elemental Analysis";
    if (state.elemSourceMode === "xrf")
      return r.analysis_type === "XRF Elemental Analysis";
    return true;
  });

  const params = Array.from(new Set(recs.map((r) => r.parameter)));
  const statsList = params
    .map((p) => {
      const pRecs = recs.filter((r) => r.parameter === p);
      const st = calcStats(pRecs.map((r) => r.value));
      return {
        param: p,
        label: ELEM_NAMES[p] || `Element ${p}`,
        st,
        recs: pRecs,
      };
    })
    .sort((a, b) => (b.st.mean || 0) - (a.st.mean || 0));

  const maxElemVal = statsList.length
    ? Math.max(1000, statsList[0].st.mean || 1000)
    : 50000;

  const renderElemRow = (item, maxRef, useLog) => {
    const val = item.st.mean || 0;
    let pct = 2;
    if (useLog) {
      pct =
        val > 0
          ? Math.min(
              100,
              (Math.log10(val + 1) / Math.log10(maxElemVal + 10)) * 100,
            )
          : 2;
    } else {
      pct = maxRef > 0 ? Math.min(100, Math.max(2, (val / maxRef) * 100)) : 2;
    }
    const repRowHtml =
      state.repMode === "replicates"
        ? `<div class="flex flex-wrap gap-1 pt-1">${item.recs
            .slice(0, 8)
            .map((r) =>
              buildAuditChipHtml(
                r,
                item.recs.filter(
                  (x) =>
                    x.prepared_sample === r.prepared_sample &&
                    x.experiment === r.experiment,
                ),
                `${r.prepared_sample}#${r.replicate}: ${fmtNum(r.value)}`,
              ),
            )
            .join(" ")}</div>`
        : "";
    return `
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg p-3 space-y-1.5">
        <div class="flex items-center justify-between text-xs gap-2">
          <span class="font-bold text-[var(--foreground)]">${item.label}</span>
          <span class="flex items-center gap-1.5 font-mono font-bold text-[var(--foreground)]">
            <span>${fmtNum(val)} ppm <span class="font-normal text-[var(--muted-foreground)]">(${fmtNum(val / 10000, 3)}% dw · n=${item.st.n})</span></span>
            ${buildAuditGroupBtnHtml(item.recs, "⚑ Audit")}
          </span>
        </div>
        <div class="w-full h-2.5 rounded-full bg-[var(--content)] overflow-hidden">
          <div class="h-full rounded-full bg-[var(--primary)]" style="width: ${pct}%"></div>
        </div>
        <div class="flex items-center justify-between text-[11px] font-mono text-[var(--muted-foreground)]">
          <span>Range: ${fmtNum(item.st.min)}–${fmtNum(item.st.max)} ppm</span>
          <span>SD: ±${fmtNum(item.st.sd)} ppm</span>
        </div>
        ${repRowHtml}
      </div>
    `;
  };

  let bodyHtml = "";
  if (state.icpScaleMode === "split") {
    const macro = statsList.filter((x) => (x.st.mean || 0) >= 500);
    const trace = statsList.filter((x) => (x.st.mean || 0) < 500);
    const maxMacro = macro.length ? macro[0].st.mean || 50000 : 50000;
    const maxTrace = trace.length ? Math.max(50, trace[0].st.mean || 300) : 300;
    bodyHtml = `
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-2.5">
          <h3 class="text-sm font-bold text-[var(--foreground)] border-b border-[var(--border)] pb-2">Macro Elements (&ge; 500 ppm · ${macro.length} elements)</h3>
          ${macro.map((x) => renderElemRow(x, maxMacro, false)).join("") || '<div class="text-xs text-[var(--muted-foreground)]">No elements &ge; 500 ppm.</div>'}
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-2.5">
          <h3 class="text-sm font-bold text-[var(--foreground)] border-b border-[var(--border)] pb-2">Trace &amp; Heavy Metals (&lt; 500 ppm · ${trace.length} elements)</h3>
          ${trace.map((x) => renderElemRow(x, maxTrace, false)).join("") || '<div class="text-xs text-[var(--muted-foreground)]">No elements &lt; 500 ppm.</div>'}
        </div>
      </div>
    `;
  } else {
    const useLog = state.icpScaleMode === "log";
    bodyHtml = `
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
        ${statsList.map((x) => renderElemRow(x, maxElemVal, useLog)).join("")}
      </div>
    `;
  }

  return `
    ${tabInsightBannerHtml("elemental")}
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-base font-bold text-[var(--foreground)]">ICP &amp; XRF Elemental Profile (${recs.length} Observations · ${statsList.length} Elements)</h2>
        <p class="text-xs text-[var(--muted-foreground)] mt-0.5">Standardized IUPAC chemical symbol notation with Macro (&ge;500 ppm) vs. Trace (&lt;500 ppm) split.</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <div class="inline-flex rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5">
          <button onclick="setSubMode('elemSourceMode', 'all')" class="px-2.5 py-1 rounded-md text-xs font-semibold ${state.elemSourceMode === "all" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">All (${allElemRecs.length})</button>
          <button onclick="setSubMode('elemSourceMode', 'icp')" class="px-2.5 py-1 rounded-md text-xs font-semibold ${state.elemSourceMode === "icp" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">ICP Only</button>
          <button onclick="setSubMode('elemSourceMode', 'xrf')" class="px-2.5 py-1 rounded-md text-xs font-semibold ${state.elemSourceMode === "xrf" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">XRF Only</button>
        </div>
        <div class="inline-flex rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5">
          <button onclick="setSubMode('icpScaleMode', 'split')" class="px-2.5 py-1 rounded-md text-xs font-semibold ${state.icpScaleMode === "split" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">Split Macro/Trace</button>
          <button onclick="setSubMode('icpScaleMode', 'log')" class="px-2.5 py-1 rounded-md text-xs font-semibold ${state.icpScaleMode === "log" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">Log10</button>
          <button onclick="setSubMode('icpScaleMode', 'linear')" class="px-2.5 py-1 rounded-md text-xs font-semibold ${state.icpScaleMode === "linear" ? "bg-[var(--primary)] text-[var(--primary-foreground)]" : "text-[var(--muted-foreground)]"}">Linear</button>
        </div>
      </div>
    </div>
    ${bodyHtml}
  `;
}

function renderConversionTab(filtered) {
  const ptRecs = filtered.filter(
    (r) => r.analysis_type === "Pretreatment & Hydrolysis",
  );
  const fermRecs = filtered.filter(
    (r) => r.analysis_type === "Fermentation (Bioconversion)",
  );
  const gasRecs = filtered.filter((r) => r.analysis_type === "Gasification");

  if (ptRecs.length === 0 && fermRecs.length === 0 && gasRecs.length === 0) {
    return emptyStateHtml("Pretreatment, Fermentation & Gasification");
  }

  let ptHtml = "";
  if (
    ptRecs.length > 0 &&
    (state.convSubTab === "all" || state.convSubTab === "pt")
  ) {
    const condKey = (r) =>
      state.repMode === "field_exp_mean_sd"
        ? `${r.field_sample || r.prepared_sample} · ${r.experiment} (${r.pt_method} + ${r.eh_method})`
        : `${r.pt_method} + ${r.eh_method} (${r.vessel})`;
    const conds = Array.from(new Set(ptRecs.map(condKey)));
    const condCards = conds
      .map((c) => {
        const cRecs = ptRecs.filter((r) => condKey(r) === c);
        const gluRecs = cRecs.filter(
          (r) => r.parameter === "glucose_yld" && r.value !== null,
        );
        const xylRecs = cRecs.filter(
          (r) => r.parameter === "xylose_yld" && r.value !== null,
        );
        const gSt = calcStats(gluRecs.map((r) => r.value));
        const xSt = calcStats(xylRecs.map((r) => r.value));
        const gluChips =
          state.repMode === "replicates" && gluRecs.length
            ? `<div class="flex flex-wrap gap-1 pt-1">${gluRecs
                .slice(0, 8)
                .map((r) =>
                  buildAuditChipHtml(r, gluRecs, `${fmtNum(r.value)}%`),
                )
                .join(" ")}</div>`
            : "";
        const xylChips =
          state.repMode === "replicates" && xylRecs.length
            ? `<div class="flex flex-wrap gap-1 pt-1">${xylRecs
                .slice(0, 8)
                .map((r) =>
                  buildAuditChipHtml(r, xylRecs, `${fmtNum(r.value)}%`),
                )
                .join(" ")}</div>`
            : "";
        return `
        <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-2">
            <span class="font-mono font-bold text-sm text-[var(--foreground)]">${c}</span>
            <span class="flex items-center gap-1.5 text-xs font-mono text-[var(--muted-foreground)]">
              <span>${cRecs.length} obs (${cRecs.filter((r) => r.qc_status === "pass").length}P / ${cRecs.filter((r) => r.qc_status === "fail").length}F)</span>
              ${buildAuditGroupBtnHtml(cRecs, "⚑ Audit")}
            </span>
          </div>
          <div class="space-y-1">
            <div class="flex justify-between text-xs">
              <span class="font-semibold text-[var(--foreground)]">Glucose Yield (% of glucan)</span>
              <span class="font-mono font-bold">${fmtNum(gSt.mean)}% <span class="font-normal text-[var(--muted-foreground)]">± ${fmtNum(gSt.sd)}% (n=${gSt.n})</span></span>
            </div>
            <div class="w-full h-3 rounded-full bg-[var(--content)] overflow-hidden">
              <div class="h-full rounded-full bg-[var(--primary)]" style="width: ${Math.min(100, gSt.mean || 0)}%"></div>
            </div>
            ${gluChips}
          </div>
          <div class="space-y-1">
            <div class="flex justify-between text-xs">
              <span class="font-semibold text-[var(--foreground)]">Xylose Yield (% of xylan)</span>
              <span class="font-mono font-bold">${fmtNum(xSt.mean)}% <span class="font-normal text-[var(--muted-foreground)]">± ${fmtNum(xSt.sd)}% (n=${xSt.n})</span></span>
            </div>
            <div class="w-full h-3 rounded-full bg-[var(--content)] overflow-hidden">
              <div class="h-full rounded-full bg-amber-500" style="width: ${Math.min(100, ((xSt.mean || 0) / 110) * 100)}%"></div>
            </div>
            ${xylChips}
          </div>
        </div>
      `;
      })
      .join("");

    ptHtml = `
      ${tabInsightBannerHtml("pretreatment")}
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
        <h2 class="text-base font-bold text-[var(--foreground)]">Pretreatment &amp; Enzymatic Hydrolysis (${ptRecs.length} Observations)</h2>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">${condCards}</div>
      </div>
    `;
  }

  let fermHtml = "";
  if (
    fermRecs.length > 0 &&
    (state.convSubTab === "all" || state.convSubTab === "ferm")
  ) {
    const groupKey = (r) =>
      state.repMode === "field_exp_mean_sd"
        ? `${r.field_sample || r.prepared_sample} · ${r.experiment}`
        : `${r.prepared_sample} · ${r.experiment}`;
    const groups = Array.from(new Set(fermRecs.map(groupKey)));
    const bioconvCards = groups
      .map((g) => {
        const gRecs = fermRecs.filter((r) => groupKey(r) === g);
        const hasEtoh = gRecs.some(
          (r) => r.parameter === "etohtiter" || r.parameter === "etohyield",
        );
        const titerParam = hasEtoh ? "etohtiter" : "3hptiter";
        const yieldParam = hasEtoh ? "etohyield" : "3hpyield";
        const prodLabel = hasEtoh ? "Ethanol" : "3-HP";

        const tSt = calcStats(
          gRecs.filter((r) => r.parameter === titerParam).map((r) => r.value),
        );
        const ySt = calcStats(
          gRecs.filter((r) => r.parameter === yieldParam).map((r) => r.value),
        );
        const scSt = calcStats(
          gRecs.filter((r) => r.parameter === "sugar_cons").map((r) => r.value),
        );
        const glu0 = calcStats(
          gRecs.filter((r) => r.parameter === "gluconct0").map((r) => r.value),
        );
        const gluE = calcStats(
          gRecs
            .filter((r) => r.parameter === "gluconcteof")
            .map((r) => r.value),
        );
        const xyl0 = calcStats(
          gRecs.filter((r) => r.parameter === "xylconct0").map((r) => r.value),
        );
        const xylE = calcStats(
          gRecs
            .filter((r) => r.parameter === "xylconcteof")
            .map((r) => r.value),
        );
        const sug0 = calcStats(
          gRecs.filter((r) => r.parameter === "sugart0").map((r) => r.value),
        );
        const sugE = calcStats(
          gRecs.filter((r) => r.parameter === "sugarteof").map((r) => r.value),
        );
        const strain = gRecs[0].strain || "Engineered Strain";

        return `
        <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-2">
            <span class="font-mono font-bold text-sm text-[var(--foreground)]">${g}</span>
            <span class="flex items-center gap-1.5 text-xs font-mono text-[var(--muted-foreground)]">
              <span>Strain: ${strain}</span>
              ${buildAuditGroupBtnHtml(gRecs, "⚑ Audit")}
            </span>
          </div>
          <div class="grid grid-cols-3 gap-2.5">
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
              <div class="text-xs text-[var(--muted-foreground)]">${prodLabel} Titer</div>
              <div class="text-sm font-bold font-mono text-[var(--foreground)]">${fmtNum(tSt.mean)} g/L <span class="text-xs font-normal">±${fmtNum(tSt.sd)}</span></div>
            </div>
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
              <div class="text-xs text-[var(--muted-foreground)]">${prodLabel} Yield</div>
              <div class="text-sm font-bold font-mono text-[var(--foreground)]">${fmtNum(ySt.mean)}% <span class="text-xs font-normal">±${fmtNum(ySt.sd)}</span></div>
            </div>
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2.5">
              <div class="text-xs text-[var(--muted-foreground)]">Sugar Consumed</div>
              <div class="text-sm font-bold font-mono text-[var(--foreground)]">${fmtNum(scSt.mean)}%</div>
            </div>
          </div>
          <div class="grid grid-cols-3 gap-2 text-xs font-mono">
            <div class="p-2 rounded bg-[var(--card)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Glucose (t0&rarr;tEOF)</div>
              <div class="font-bold text-[var(--foreground)]">${fmtNum(glu0.mean)} &rarr; ${fmtNum(gluE.mean)} g/L</div>
            </div>
            <div class="p-2 rounded bg-[var(--card)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Xylose (t0&rarr;tEOF)</div>
              <div class="font-bold text-[var(--foreground)]">${fmtNum(xyl0.mean)} &rarr; ${fmtNum(xylE.mean)} g/L</div>
            </div>
            <div class="p-2 rounded bg-[var(--card)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Total Sugar</div>
              <div class="font-bold text-[var(--foreground)]">${fmtNum(sug0.mean)} &rarr; ${fmtNum(sugE.mean)} g/L</div>
            </div>
          </div>
        </div>
      `;
      })
      .join("");

    fermHtml = `
      ${tabInsightBannerHtml("fermentation")}
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
        <h2 class="text-base font-bold text-[var(--foreground)]">Fermentation / Bioconversion (${fermRecs.length} Observations)</h2>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">${bioconvCards}</div>
      </div>
    `;
  }

  let gasHtml = "";
  if (
    gasRecs.length > 0 &&
    (state.convSubTab === "all" || state.convSubTab === "gas")
  ) {
    const gasGroups = Array.from(
      new Set(gasRecs.map((r) => `${r.prepared_sample} · ${r.experiment}`)),
    );
    const gasCards = gasGroups
      .map((g) => {
        const gRecs = gasRecs.filter(
          (r) => `${r.prepared_sample} · ${r.experiment}` === g,
        );
        const pStat = (p) =>
          calcStats(gRecs.filter((r) => r.parameter === p).map((r) => r.value));
        const h2 = pStat("h2");
        const co = pStat("co");
        const ch4 = pStat("ch4");
        const co2 = pStat("co2");
        const comb = pStat("comb");
        const lfl = pStat("lfl");
        const ta = pStat("ta");
        return `
        <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-4 space-y-3">
          <div class="flex items-center justify-between border-b border-[var(--border)] pb-2">
            <span class="font-mono font-bold text-sm text-[var(--foreground)]">${g}</span>
            <span class="flex items-center gap-1.5 text-xs font-mono text-[var(--muted-foreground)]">
              <span>Bed Temp: ${fmtNum(ta.mean)}°C</span>
              ${buildAuditGroupBtnHtml(gRecs, "⚑ Audit")}
            </span>
          </div>
          <div class="grid grid-cols-4 gap-2 text-xs font-mono">
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2"><div class="text-[var(--muted-foreground)]">H₂ (ppm)</div><div class="font-bold text-sm">${fmtNum(h2.mean, 0)}</div></div>
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2"><div class="text-[var(--muted-foreground)]">CO (ppm)</div><div class="font-bold text-sm">${fmtNum(co.mean, 0)}</div></div>
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2"><div class="text-[var(--muted-foreground)]">CH₄ (ppm)</div><div class="font-bold text-sm">${fmtNum(ch4.mean, 0)}</div></div>
            <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-2"><div class="text-[var(--muted-foreground)]">CO₂ (ppm)</div><div class="font-bold text-sm">${fmtNum(co2.mean, 0)}</div></div>
          </div>
          <div class="text-xs font-mono text-[var(--muted-foreground)]">
            Combustible Gas: <strong class="text-[var(--foreground)]">${fmtNum(comb.mean)}%</strong> vs LFL <strong class="text-[var(--foreground)]">${fmtNum(lfl.mean)}%</strong>
          </div>
        </div>
      `;
      })
      .join("");

    gasHtml = `
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-5 shadow-sm space-y-4">
        <h2 class="text-base font-bold text-[var(--foreground)]">Thermochemical Gasification (${gasRecs.length} Observations)</h2>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">${gasCards}</div>
      </div>
    `;
  }

  const subBtns = [
    {
      id: "all",
      label: `All Conversion (${ptRecs.length + fermRecs.length + gasRecs.length})`,
    },
    { id: "pt", label: `Pretreatment & EH (${ptRecs.length})` },
    { id: "ferm", label: `Fermentation (${fermRecs.length})` },
    { id: "gas", label: `Gasification (${gasRecs.length})` },
  ];

  return `
    <div class="flex flex-wrap items-center gap-1.5">
      ${subBtns
        .map(
          (b) => `
        <button onclick="setSubMode('convSubTab', '${b.id}')" class="px-3 py-1.5 rounded-lg text-xs font-semibold border ${state.convSubTab === b.id ? "bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)]" : "bg-[var(--card)] text-[var(--muted-foreground)] border-[var(--border)] hover:text-[var(--foreground)]"}">${b.label}</button>
      `,
        )
        .join("")}
    </div>
    ${ptHtml}
    ${fermHtml}
    ${gasHtml}
  `;
}

function syncUrl(opts = { push: false }) {
  try {
    const u = new URL(window.location.href);
    u.searchParams.set("resource", state.resource);
    u.searchParams.set("tab", state.tab);
    u.searchParams.set("qc", state.qc_status);
    if (state.hideHighRsd) u.searchParams.set("hide_rsd20", "1");
    else u.searchParams.delete("hide_rsd20");
    if (state.suppressTraceFlags === false)
      u.searchParams.set("suppress_trace", "0");
    else u.searchParams.delete("suppress_trace");
    const stateSnapshot = {
      resource: state.resource,
      tab: state.tab,
      qc: state.qc_status,
      hideHighRsd: state.hideHighRsd,
    };
    const nextUrl = u.toString();
    if (opts && opts.push === true && u.search !== window.location.search) {
      window.history.pushState(stateSnapshot, "", nextUrl);
    } else {
      window.history.replaceState(stateSnapshot, "", nextUrl);
    }
  } catch (_) {}
}

function render(opts = { push: false }) {
  updateHeader();
  renderAiInsightsPanel();
  const filtered = getFilteredRecords();
  renderKpiStrip(filtered);

  const container = document.getElementById("tab-content");
  if (state.tab === "overview") {
    container.innerHTML = renderOverviewTab(filtered);
    if (typeof window.renderTimelineSvgConnectors === "function") {
      if (typeof window.requestAnimationFrame === "function") {
        window.requestAnimationFrame(() =>
          window.renderTimelineSvgConnectors(),
        );
      }
      setTimeout(() => window.renderTimelineSvgConnectors(), 40);
    }
  } else if (state.tab === "proximate")
    container.innerHTML = renderProximateTab(filtered);
  else if (state.tab === "compositional")
    container.innerHTML = renderCompositionalTab(filtered);
  else if (state.tab === "elemental")
    container.innerHTML = renderElementalTab(filtered);
  else if (state.tab === "conversion")
    container.innerHTML = renderConversionTab(filtered);
  syncUrl(opts);
}
window.addEventListener("resize", () => {
  if (
    state.tab === "overview" &&
    typeof window.renderTimelineSvgConnectors === "function"
  ) {
    window.renderTimelineSvgConnectors();
  }
});

window.selectResource = function (resName) {
  if (!RECORDS_BY_RESOURCE[resName]) return;
  state.resource = resName;
  state.prepared_sample = "all";
  state.field_sample = "all";
  state.overviewLineageExpanded = null;
  initResourceSwitcher();
  initFiltersForResource();
  render({ push: true });
};

window.toggleOverviewLineage = function () {
  const fsList = getResourceFieldSamples();
  const currentlyOpen =
    state.overviewLineageExpanded !== null
      ? Boolean(state.overviewLineageExpanded)
      : fsList.length <= 4;
  state.overviewLineageExpanded = !currentlyOpen;
  render();
};

window.switchTab = function (tabName) {
  state.tab = tabName;
  render({ push: true });
};

window.setSubMode = function (key, val) {
  state[key] = val;
  render();
};

window.setQuickFilter = function (key, val) {
  state[key] = state[key] === val ? "all" : val;
  if (key === "prepared_sample") {
    document.getElementById("flt-prepared-sample").value =
      state.prepared_sample;
  }
  render();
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
document
  .getElementById("flt-prepared-sample")
  .addEventListener("change", (e) => {
    state.prepared_sample = e.target.value;
    render();
  });
const fltRepModeEl = document.getElementById("flt-rep-mode");
if (fltRepModeEl) {
  fltRepModeEl.value = state.repMode || "replicates";
  fltRepModeEl.addEventListener("change", (e) => {
    state.repMode = e.target.value;
    render();
  });
}
const fltDateTypeEl = document.getElementById("flt-date-type");
const fltFromDateEl = document.getElementById("flt-from-date");
const fltToDateEl = document.getElementById("flt-to-date");
if (fltDateTypeEl) {
  fltDateTypeEl.value = state.date_type || "any";
  fltDateTypeEl.addEventListener("change", (e) => {
    state.date_type = e.target.value;
    render();
  });
}
if (fltFromDateEl) fltFromDateEl.value = state.from_date || "";
if (fltToDateEl) fltToDateEl.value = state.to_date || "";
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
}

document.querySelectorAll(".qc-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.qc_status = btn.dataset.qc;
    document.querySelectorAll(".qc-btn").forEach((b) => {
      b.className =
        b.dataset.qc === state.qc_status
          ? "qc-btn px-2.5 py-1 rounded-md text-xs font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]"
          : "qc-btn px-2.5 py-1 rounded-md text-xs font-medium text-[var(--muted-foreground)]";
    });
    render();
  });
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.tab = btn.dataset.tab;
    render({ push: true });
  });
});

const chkP1HideHighRsdEl = document.getElementById("chk-p1-hide-high-rsd");
if (chkP1HideHighRsdEl) {
  chkP1HideHighRsdEl.checked = Boolean(state.hideHighRsd);
  chkP1HideHighRsdEl.addEventListener("change", (e) => {
    state.hideHighRsd = Boolean(e.target.checked);
    render();
  });
}
const chkP1SuppressEl = document.getElementById("chk-p1-suppress-trace");
if (chkP1SuppressEl) {
  chkP1SuppressEl.checked = state.suppressTraceFlags !== false;
  chkP1SuppressEl.addEventListener("change", (e) => {
    state.suppressTraceFlags = Boolean(e.target.checked);
    render();
  });
}
const chkP1BlindEl = document.getElementById("chk-p1-blind-mode");
if (chkP1BlindEl) {
  chkP1BlindEl.checked = Boolean(state.blindMode);
  chkP1BlindEl.addEventListener("change", (e) => {
    state.blindMode = Boolean(e.target.checked);
    document.body.classList.toggle("blind-analyst-mode", state.blindMode);
    render();
  });
}
document.getElementById("btn-toggle-ai").addEventListener("click", () => {
  state.showAiPanel = !state.showAiPanel;
  document.getElementById("btn-toggle-ai").textContent = state.showAiPanel
    ? "✨ Hide AI Brief"
    : "✨ Show AI Brief";
  renderAiInsightsPanel();
});

document.getElementById("btn-reset-filters").addEventListener("click", () => {
  state.prepared_sample = "all";
  state.field_sample = "all";
  state.qc_status = "pass";
  state.repMode = "replicates";
  state.hideHighRsd = false;
  state.suppressTraceFlags = true;
  state.date_type = "any";
  state.from_date = "";
  state.to_date = "";
  if (fltRepModeEl) fltRepModeEl.value = "replicates";
  if (chkP1HideHighRsdEl) chkP1HideHighRsdEl.checked = false;
  if (chkP1SuppressEl) chkP1SuppressEl.checked = true;
  if (fltDateTypeEl) fltDateTypeEl.value = "any";
  if (fltFromDateEl) fltFromDateEl.value = "";
  if (fltToDateEl) fltToDateEl.value = "";
  const clrBtn = document.getElementById("flt-date-clear");
  if (clrBtn) clrBtn.classList.add("hidden");
  document.querySelectorAll(".qc-btn").forEach((b) => {
    b.className =
      b.dataset.qc === "pass"
        ? "qc-btn px-2.5 py-1 rounded-md text-xs font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]"
        : "qc-btn px-2.5 py-1 rounded-md text-xs font-medium text-[var(--muted-foreground)]";
  });
  initFiltersForResource();
  render();
});

document.getElementById("btn-theme-toggle").addEventListener("click", () => {
  const htmlEl = document.documentElement;
  const next = htmlEl.getAttribute("data-theme") === "dark" ? "light" : "dark";
  htmlEl.setAttribute("data-theme", next);
  document.getElementById("btn-theme-toggle").textContent =
    next === "dark" ? "☀️ Light Mode" : "🌙 Dark Mode";
});

document.getElementById("btn-download-csv").addEventListener("click", () => {
  let rowsToExport = getFilteredRecords();
  if (
    getActiveBundle().collaborator_slice_mode &&
    ACTIVE_RESOURCES.length > 1
  ) {
    rowsToExport = ALL_RECORDS.filter((r) => {
      if (state.qc_status !== "all" && r.qc_status !== state.qc_status)
        return false;
      if (
        !recordMatchesDateFilter(
          r,
          state.date_type,
          state.from_date,
          state.to_date,
        )
      )
        return false;
      return true;
    });
  }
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
    "note",
  ];
  const csv = [
    cols.join(","),
    ...rowsToExport.map((r) =>
      cols.map((c) => `"${String(r[c] ?? "").replace(/"/g, '""')}"`).join(","),
    ),
  ].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  const slug =
    getActiveBundle().collaborator_slice_mode && ACTIVE_RESOURCES.length > 1
      ? `multi_resource_${ACTIVE_RESOURCES.length}_resources`
      : state.resource.replace(/\s+/g, "_");
  a.download = `${slug}_characterization.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
});

document.querySelectorAll(".qc-btn").forEach((b) => {
  b.className =
    b.dataset.qc === state.qc_status
      ? "qc-btn px-2.5 py-1 rounded-md text-xs font-semibold bg-[var(--primary)] text-[var(--primary-foreground)]"
      : "qc-btn px-2.5 py-1 rounded-md text-xs font-medium text-[var(--muted-foreground)]";
});

window.getResourceRecords = getResourceRecords;
window.getResourceInsights = getResourceInsights;
window.render = render;

window.addEventListener("popstate", () => {
  const p = new URLSearchParams(window.location.search);
  const resParam = (
    p.get("resource") ||
    p.get("res") ||
    activeDefaultResource
  ).toLowerCase();
  const matched =
    ACTIVE_RESOURCES.find((r) => r.toLowerCase() === resParam) ||
    ACTIVE_RESOURCES[0] ||
    "";
  const resourceChanged = matched !== state.resource;
  state.resource = matched;
  const tabParam =
    p.get("tab") || p.get("domain") || p.get("type") || "overview";
  state.tab = ["overview", ...TABS.map((t) => t.key)].includes(tabParam)
    ? tabParam
    : "overview";
  const qcParam = p.get("qc");
  if (qcParam && ["pass", "all", "fail"].includes(qcParam)) {
    state.qc_status = qcParam;
  }
  initResourceSwitcher();
  if (resourceChanged) {
    state.prepared_sample = "all";
    state.field_sample = "all";
    initFiltersForResource();
  }
  render({ push: false });
});

function bootPage(bundleData) {
  hydratePage1Bundle(bundleData);
  initSliceAndBugModals("Page 1 — Resource Characterization & AI Brief");
  if (typeof window.initSubmitFindingModal === "function") {
    window.initSubmitFindingModal(ACTIVE_RESOURCES);
  }
  initResourceSwitcher();
  initFiltersForResource();
  render();
  if (typeof window.refreshLiveQcOverlay === "function") {
    window.refreshLiveQcOverlay(false);
  }
}

const initialPage1Bundle =
  typeof BUNDLE !== "undefined" && BUNDLE
    ? BUNDLE
    : typeof readInlineDashboardBundle === "function"
      ? readInlineDashboardBundle()
      : window.__BIOCIRV_INLINE_BUNDLE__ || window.__BIOCIRV_DATA__ || null;

if (initialPage1Bundle) {
  bootPage(initialPage1Bundle);
} else if (
  document.documentElement &&
  typeof document.documentElement.getAttribute === "function" &&
  document.documentElement.getAttribute("data-bundle-url") &&
  typeof loadDashboardBundle === "function"
) {
  if (typeof window.initBugReportModal === "function") {
    window.initBugReportModal("Page 1 — Resource Characterization & AI Brief");
  }
  loadDashboardBundle()
    .then((loadedBundle) => {
      bootPage(loadedBundle);
    })
    .catch((err) => {
      console.error("Failed to load BioCirV Page 1 bundle:", err);
      const errMsg =
        "Failed to load BioCirV Characterization data bundle" +
        (err && err.message ? ": " + err.message : "") +
        ". Reload the page to retry.";
      const tabContentEl = document.getElementById("tab-content");
      if (tabContentEl) {
        tabContentEl.textContent = errMsg;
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
