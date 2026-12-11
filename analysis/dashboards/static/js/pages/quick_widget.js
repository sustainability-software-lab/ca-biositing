/* Quick Resource Canvas Widget Controller (Dual-Mode Standalone & Portal) */

let RAW_DATA = {
  generated_utc: "",
  str_cols: [],
  dicts: {},
  rows: [],
  resources: [],
  excluded_resources: [],
  excluded_providers: [],
};
let EXCL_RES = new Set();
let EXCL_PROV = new Set();
let ALL_ROWS = [];

const PALETTE = ["#00B5E2", "#f59e0b", "#10b981", "#ec4899", "#8b5cf6"];
const FERM_CARBON_FLOW_ORDER = [
  "sugar_cons",
  "sugart0",
  "gluconct0",
  "xylconct0",
  "sugarteof",
  "gluconcteof",
  "xylconcteof",
  "od600teof",
  "rel_growth",
  "3hptiter",
  "3hpyield",
  "3hpyield_pct",
  "etohtiter",
  "etohyield",
  "etohyield_pct",
];
const FERM_PARAM_LABELS = {
  "3hpyield": "3hpyield_pct",
  etohyield: "etohyield_pct",
};
const CHEMICAL_SYMBOLS = new Set([
  "H",
  "He",
  "Li",
  "Be",
  "B",
  "C",
  "N",
  "O",
  "F",
  "Ne",
  "Na",
  "Mg",
  "Al",
  "Si",
  "P",
  "S",
  "Cl",
  "Ar",
  "K",
  "Ca",
  "Sc",
  "Ti",
  "V",
  "Cr",
  "Mn",
  "Fe",
  "Co",
  "Ni",
  "Cu",
  "Zn",
  "Ga",
  "Ge",
  "As",
  "Se",
  "Br",
  "Kr",
  "Rb",
  "Sr",
  "Y",
  "Zr",
  "Nb",
  "Mo",
  "Tc",
  "Ru",
  "Rh",
  "Pd",
  "Ag",
  "Cd",
  "In",
  "Sn",
  "Sb",
  "T" + "e",
  "I",
  "Xe",
  "Cs",
  "Ba",
  "La",
  "Ce",
  "Pr",
  "Nd",
  "Pm",
  "Sm",
  "Eu",
  "Gd",
  "Tb",
  "Dy",
  "Ho",
  "Er",
  "Tm",
  "Yb",
  "Lu",
  "Hf",
  "Ta",
  "W",
  "Re",
  "Os",
  "Ir",
  "Pt",
  "Au",
  "Hg",
  "Tl",
  "Pb",
  "Bi",
  "Po",
  "At",
  "Rn",
]);

function formatElementSymbol(sym) {
  if (!sym || sym === "(metadata only)") return sym;
  const trimmed = String(sym).trim();
  if (trimmed.length >= 1 && trimmed.length <= 2) {
    const candidate =
      trimmed.charAt(0).toUpperCase() + trimmed.slice(1).toLowerCase();
    if (CHEMICAL_SYMBOLS.has(candidate)) return candidate;
  }
  return trimmed;
}

function mapDomain(at) {
  if (at === "Proximate Analysis") return "proximate";
  if (at === "Calorimetry") return "calorimetry";
  if (at === "Compositional Analysis") return "compositional";
  if (at === "Ultimate Analysis") return "ultimate";
  if (at === "XRD Crystallinity") return "xrd";
  if (at === "ICP Elemental Analysis") return "icp";
  if (at === "XRF Elemental Analysis") return "xrf";
  if (at === "Pretreatment & Hydrolysis") return "pretreatment";
  if (at === "Fermentation (Bioconversion)") return "fermentation";
  if (at === "Gasification") return "gasification";
  return "pretreatment";
}

function hydrateQuickWidgetDataset(incomingData) {
  RAW_DATA =
    incomingData && typeof incomingData === "object"
      ? incomingData
      : {
          dicts: {},
          str_cols: [],
          rows: [],
          resources: [],
          excluded_resources: [],
          excluded_providers: [],
        };
  EXCL_RES = new Set(
    (RAW_DATA.excluded_resources || []).map((x) =>
      String(x || "").toLowerCase(),
    ),
  );
  EXCL_PROV = new Set(
    (RAW_DATA.excluded_providers || []).map((x) =>
      String(x || "").toLowerCase(),
    ),
  );
  const strCols = Array.isArray(RAW_DATA.str_cols) ? RAW_DATA.str_cols : [];
  const dicts =
    RAW_DATA.dicts && typeof RAW_DATA.dicts === "object" ? RAW_DATA.dicts : {};
  const rawRows = Array.isArray(RAW_DATA.rows) ? RAW_DATA.rows : [];

  ALL_ROWS = rawRows.map((arr, idx) => {
    const obj = { record_id: arr[0] };
    strCols.forEach((col, cIdx) => {
      const colDict = dicts[col] || [];
      obj[col] = colDict[arr[cIdx + 1]];
    });
    obj.value = arr[strCols.length + 2];
    obj.domain = mapDomain(obj.analysis_type);
    if (
      (obj.domain === "icp" || obj.domain === "xrf") &&
      obj.parameter &&
      obj.parameter !== "(metadata only)"
    ) {
      obj.parameter = formatElementSymbol(obj.parameter);
    }
    const isCompliant =
      obj.qc_status !== "fail" &&
      !EXCL_RES.has(String(obj.resource_name || "").toLowerCase()) &&
      !EXCL_PROV.has(
        String(obj.provider_code || obj.provider || "").toLowerCase(),
      );
    obj.data_status = isCompliant ? "Portal Compliant" : "Raw";
    obj.jitter = Math.sin(idx * 19 + 5) * 1.4;
    return obj;
  });
}

let wTab = "scatter";
let wTheme = "dark";
let wFiltered = [];
let wPoints = [];
let wPinned = null;

function initWidget() {
  const resCounts = {};
  ALL_ROWS.forEach((r) => {
    if (r.resource_name && r.resource_name !== "Unassigned") {
      resCounts[r.resource_name] = (resCounts[r.resource_name] || 0) + 1;
    }
  });
  const activeRes = Object.entries(resCounts).sort((a, b) => b[1] - a[1]);
  const sel = document.getElementById("w-resource");
  sel.innerHTML =
    `<option value="ALL">All Resources (${activeRes.length})</option>` +
    activeRes
      .map(([n, c]) => `<option value="${n}">${n} (${c})</option>`)
      .join("");
  onWidgetDomainOrResourceChange();
}

function setWidgetTab(t) {
  wTab = t;
  document.getElementById("w-tab-scatter").className =
    t === "scatter"
      ? "text-xs px-2 py-0.5 rounded font-medium bg-[var(--primary)] text-[var(--primary-foreground)]"
      : "text-xs px-2 py-0.5 rounded font-medium text-[var(--muted-foreground)]";
  document.getElementById("w-tab-strip").className =
    t === "strip"
      ? "text-xs px-2 py-0.5 rounded font-medium bg-[var(--primary)] text-[var(--primary-foreground)]"
      : "text-xs px-2 py-0.5 rounded font-medium text-[var(--muted-foreground)]";
  renderWidgetCanvas();
}

function onWidgetDomainOrResourceChange() {
  const dom = document.getElementById("w-domain").value;
  const res = document.getElementById("w-resource").value;
  const scoped = ALL_ROWS.filter(
    (r) => r.domain === dom && (res === "ALL" || r.resource_name === res),
  );
  const samCounts = {};
  scoped.forEach((r) => {
    samCounts[r.prepared_sample] = (samCounts[r.prepared_sample] || 0) + 1;
  });
  const sams = Object.entries(samCounts).sort((a, b) => b[1] - a[1]);
  document.getElementById("w-sample").innerHTML =
    `<option value="ALL">All Samples (${sams.length})</option>` +
    sams.map(([s, c]) => `<option value="${s}">${s} (${c})</option>`).join("");
  applyWidgetFilters();
}

function applyWidgetFilters() {
  const dom = document.getElementById("w-domain").value;
  const res = document.getElementById("w-resource").value;
  const sam = document.getElementById("w-sample").value;
  const qc = document.getElementById("w-qc").value;

  wFiltered = ALL_ROWS.filter((r) => {
    if (r.domain !== dom) return false;
    if (res !== "ALL" && r.resource_name !== res) return false;
    if (sam !== "ALL" && r.prepared_sample !== sam) return false;
    if (qc === "Portal Compliant" && r.data_status !== "Portal Compliant")
      return false;
    if (qc === "Raw" && r.data_status !== "Raw") return false;
    if ((qc === "pass" || qc === "fail") && r.qc_status !== qc) return false;
    return true;
  });
  document.getElementById("w-badge-count").textContent =
    `${wFiltered.length} obs`;

  const nums = wFiltered
    .map((r) => r.value)
    .filter((v) => typeof v === "number" && !isNaN(v));
  const mean = nums.length
    ? nums.reduce((a, b) => a + b, 0) / nums.length
    : null;
  const passCnt = wFiltered.filter((r) => r.qc_status === "pass").length;
  document.getElementById("w-kpis").innerHTML = `
    <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg p-2 flex justify-between items-center text-xs">
      <span class="text-[var(--muted-foreground)]">Slice Mean:</span>
      <span class="font-mono font-semibold">${mean !== null ? mean.toFixed(1) : "—"} (n=${nums.length})</span>
    </div>
    <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg p-2 flex justify-between items-center text-xs">
      <span class="text-[var(--muted-foreground)]">qc_pass:</span>
      <span class="font-mono font-semibold text-[#10b981]">${passCnt} / ${wFiltered.length}</span>
    </div>
  `;
  renderWidgetCanvas();
}

function renderWidgetCanvas() {
  const canvas = document.getElementById("w-canvas");
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  const width = rect.width || 460;
  const height = 265;
  canvas.style.height = height + "px";
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);

  const isLight = wTheme !== "dark";
  ctx.fillStyle = isLight ? "#f8fafc" : "#0f172a";
  ctx.fillRect(0, 0, width, height);

  const gridColor = isLight ? "rgba(15,23,42,0.1)" : "rgba(248,250,252,0.1)";
  const textColor = isLight ? "#475569" : "#94a3b8";
  const titleColor = isLight ? "#0f172a" : "#f8fafc";

  const numeric = wFiltered.filter(
    (r) => typeof r.value === "number" && !isNaN(r.value),
  );
  wPoints = [];
  if (!numeric.length) return;

  const dom = document.getElementById("w-domain").value;
  const pCounts = {};
  numeric.forEach((r) => {
    pCounts[r.parameter] = (pCounts[r.parameter] || 0) + 1;
  });
  const params =
    dom === "fermentation"
      ? Object.keys(pCounts).sort((a, b) => {
          const ia = FERM_CARBON_FLOW_ORDER.indexOf(a);
          const ib = FERM_CARBON_FLOW_ORDER.indexOf(b);
          return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib);
        })
      : Object.entries(pCounts)
          .sort((a, b) => b[1] - a[1])
          .slice(0, 8)
          .map((e) => e[0]);

  const displayLabels = params.map((p) =>
    dom === "fermentation" && FERM_PARAM_LABELS[p]
      ? FERM_PARAM_LABELS[p]
      : dom === "icp" || dom === "xrf"
        ? formatElementSymbol(p)
        : String(p),
  );
  const rotateLabels =
    wTab === "scatter" &&
    (params.length > 2 || displayLabels.some((l) => l.length > 8));
  const pad = {
    top: 14,
    right: 16,
    bottom: rotateLabels ? 78 : 42,
    left: wTab === "strip" ? 120 : 42,
  };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const yMax = Math.max(
    10,
    Math.ceil(Math.max(...numeric.map((r) => r.value)) * 1.08),
  );

  ctx.font = "10px system-ui, sans-serif";
  if (wTab === "scatter") {
    const pMap = {};
    params.forEach((p, i) => {
      pMap[p] = i;
    });

    for (let i = 0; i <= 4; i++) {
      const y = pad.top + plotH - (i / 4) * plotH;
      ctx.strokeStyle = gridColor;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + plotW, y);
      ctx.stroke();
      ctx.fillStyle = textColor;
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      ctx.fillText(`${Math.round((yMax / 4) * i)}`, pad.left - 5, y);
    }

    // X-axis baseline
    ctx.strokeStyle = textColor;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, pad.top + plotH);
    ctx.lineTo(pad.left + plotW, pad.top + plotH);
    ctx.stroke();

    params.forEach((p, i) => {
      const cx = pad.left + ((i + 0.5) / params.length) * plotW;
      const lbl = displayLabels[i];

      ctx.strokeStyle = textColor;
      ctx.beginPath();
      ctx.moveTo(cx, pad.top + plotH);
      ctx.lineTo(cx, pad.top + plotH + 3.5);
      ctx.stroke();

      ctx.fillStyle = titleColor;
      ctx.font = "600 10px system-ui, sans-serif";
      if (rotateLabels) {
        ctx.save();
        ctx.translate(cx + 2, pad.top + plotH + 6);
        ctx.rotate(-Math.PI / 5.1);
        ctx.textAlign = "right";
        ctx.textBaseline = "top";
        ctx.fillText(lbl, 0, 0);
        ctx.restore();
      } else {
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText(lbl, cx, pad.top + plotH + 6);
      }
    });

    ctx.fillStyle = textColor;
    ctx.font = "600 9.5px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText(
      dom === "fermentation" ? "Carbon-Flow Parameter" : "Analytical Parameter",
      pad.left + plotW / 2,
      height - 2,
    );

    numeric.forEach((r, idx) => {
      const pIdx = pMap[r.parameter];
      if (pIdx === undefined) return;
      const x =
        pad.left +
        ((pIdx + 0.5) / params.length) * plotW +
        r.jitter * (params.length > 8 ? 2.5 : 5);
      const y =
        pad.top + plotH - Math.max(0, Math.min(1, r.value / yMax)) * plotH;
      ctx.fillStyle = PALETTE[pIdx % PALETTE.length];
      ctx.beginPath();
      ctx.arc(x, y, 3.8, 0, Math.PI * 2);
      ctx.fill();
      wPoints.push({ x, y, r });
    });
  } else {
    // X-axis baseline & ticks for strip plot
    ctx.strokeStyle = textColor;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, pad.top + plotH);
    ctx.lineTo(pad.left + plotW, pad.top + plotH);
    ctx.stroke();

    ctx.font = "600 9.5px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let i = 0; i <= 4; i++) {
      const val = (yMax / 4) * i;
      const x = pad.left + (i / 4) * plotW;
      ctx.strokeStyle = gridColor;
      ctx.beginPath();
      ctx.moveTo(x, pad.top);
      ctx.lineTo(x, pad.top + plotH);
      ctx.stroke();
      ctx.strokeStyle = textColor;
      ctx.beginPath();
      ctx.moveTo(x, pad.top + plotH);
      ctx.lineTo(x, pad.top + plotH + 3.5);
      ctx.stroke();
      ctx.fillStyle = titleColor;
      ctx.fillText(`${Math.round(val)}`, x, pad.top + plotH + 5);
    }

    ctx.fillStyle = textColor;
    ctx.textBaseline = "bottom";
    ctx.fillText("Measured Value", pad.left + plotW / 2, height - 2);

    const groups = {};
    numeric.forEach((r) => {
      const k = r.prepared_sample;
      if (!groups[k]) groups[k] = [];
      groups[k].push(r);
    });
    const top = Object.entries(groups).slice(0, 10);
    const step = plotH / Math.max(1, top.length);
    top.forEach(([sam, rows], i) => {
      const y = pad.top + (i + 0.5) * step;
      ctx.fillStyle = textColor;
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      ctx.fillText(sam.slice(0, 16), pad.left - 6, y);
      rows.forEach((r, j) => {
        const x =
          pad.left + (Math.max(0, Math.min(yMax, r.value)) / yMax) * plotW;
        ctx.fillStyle = PALETTE[j % PALETTE.length];
        ctx.beginPath();
        ctx.arc(x, y, 3.8, 0, Math.PI * 2);
        ctx.fill();
        wPoints.push({ x, y, r });
      });
    });
  }
}

const wCanvas = document.getElementById("w-canvas");
if (wCanvas)
  wCanvas.addEventListener("click", (evt) => {
    const rect = wCanvas.getBoundingClientRect();
    const mx = evt.clientX - rect.left;
    const my = evt.clientY - rect.top;
    let best = null,
      bestD = 100;
    for (const pt of wPoints) {
      const d = (pt.x - mx) ** 2 + (pt.y - my) ** 2;
      if (d < bestD) {
        bestD = d;
        best = pt;
      }
    }
    if (best) {
      const r = best.r;
      document.getElementById("w-pinned").innerHTML = `
      <div class="font-mono text-[#00B5E2] font-semibold">${r.record_id}</div>
      <div>${r.prepared_sample} (${r.resource_name})</div>
      <div class="font-mono font-semibold">${r.parameter}: ${r.value} ${r.unit}</div>
      <div>QC: ${r.qc_status} · ${r.data_status}</div>
    `;
    }
  });

function toggleWidgetTheme() {
  wTheme = wTheme === "light" ? "dark" : "light";
  const root = document.documentElement;
  root.setAttribute("data-user-theme", wTheme);
  root.setAttribute("data-theme", wTheme);
  if (document.body) {
    document.body.setAttribute("data-user-theme", wTheme);
  }
  root.classList.toggle("light", wTheme === "light");
  root.classList.toggle("dark", wTheme === "dark");
  document.getElementById("w-theme-btn").textContent =
    wTheme === "light" ? "🌙 Dark" : "☀️ Light";
  renderWidgetCanvas();
}

function syncInitialWidgetTheme() {
  const attrTheme =
    (typeof document !== "undefined" &&
      document &&
      document.documentElement &&
      typeof document.documentElement.getAttribute === "function" &&
      (document.documentElement.getAttribute("data-user-theme") ||
        document.documentElement.getAttribute("data-theme"))) ||
    "dark";
  wTheme = attrTheme === "light" ? "light" : "dark";
  if (typeof document !== "undefined" && document) {
    const root = document.documentElement;
    if (root) {
      root.setAttribute("data-user-theme", wTheme);
      root.setAttribute("data-theme", wTheme);
      if (root.classList) {
        root.classList.toggle("light", wTheme === "light");
        root.classList.toggle("dark", wTheme === "dark");
      }
    }
    if (document.body && typeof document.body.setAttribute === "function") {
      document.body.setAttribute("data-user-theme", wTheme);
    }
    const btn = document.getElementById("w-theme-btn");
    if (btn) btn.textContent = wTheme === "light" ? "🌙 Dark" : "☀️ Light";
  }
}

function readQuickWidgetInlineBundle() {
  if (typeof readInlineDashboardBundle === "function") {
    const b = readInlineDashboardBundle();
    if (b) return b;
  }
  if (typeof window !== "undefined") {
    if (window.__BIOCIRV_INLINE_BUNDLE__)
      return window.__BIOCIRV_INLINE_BUNDLE__;
    if (window.__BIOCIRV_DATA__) return window.__BIOCIRV_DATA__;
  }
  if (
    typeof document !== "undefined" &&
    document &&
    typeof document.getElementById === "function"
  ) {
    const el = document.getElementById("biocirv-inline-bundle");
    if (el && el.textContent && el.textContent.trim()) {
      const cleaned = el.textContent
        .trim()
        .replace(
          /^(?:window|globalThis|self)\.__BIOCIRV_INLINE_BUNDLE__\s*=\s*/,
          "",
        )
        .replace(/;\s*$/, "")
        .trim();
      if (cleaned) {
        try {
          return JSON.parse(cleaned);
        } catch (_err) {
          return null;
        }
      }
    }
  }
  return null;
}

let _widgetResizeBound = false;

function bootQuickWidget(incomingData) {
  syncInitialWidgetTheme();
  hydrateQuickWidgetDataset(incomingData);
  if (
    !_widgetResizeBound &&
    typeof window !== "undefined" &&
    typeof window.addEventListener === "function"
  ) {
    _widgetResizeBound = true;
    window.addEventListener("resize", renderWidgetCanvas);
  }
  initWidget();
}
if (typeof window !== "undefined") {
  window.bootQuickWidget = bootQuickWidget;
}

(function bootstrapQuickWidgetPage() {
  const inlineData = readQuickWidgetInlineBundle();
  if (inlineData !== null && inlineData !== undefined) {
    bootQuickWidget(inlineData);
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
      .then((d) => bootQuickWidget(d))
      .catch((err) =>
        console.error("Failed to load quick widget bundle:", err),
      );
    return;
  }
  if (bundleUrl && typeof fetch === "function") {
    fetch(bundleUrl)
      .then((r) => r.json())
      .then((d) => bootQuickWidget(d))
      .catch((err) =>
        console.error("Failed to fetch quick widget bundle:", err),
      );
    return;
  }
  bootQuickWidget({
    dicts: {},
    str_cols: [],
    rows: [],
    resources: [],
    excluded_resources: [],
    excluded_providers: [],
  });
})();
