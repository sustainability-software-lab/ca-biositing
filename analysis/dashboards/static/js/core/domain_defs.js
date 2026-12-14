/* BioCirV Core Domain Definitions, GitHub Bug URL Builder, HTML Escaping & IUPAC Symbols (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.domainDefs = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.domainDefs = api;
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

    var GITHUB_REPO_SLUG = "sustainability-software-lab/ca-biositing";
    var GITHUB_ISSUES_NEW_URL =
      "https://github.com/sustainability-software-lab/ca-biositing/issues/new";

    function buildGitHubBugIssueUrl(opts) {
      const repoNewUrl =
        GITHUB_ISSUES_NEW_URL ||
        "https://github.com/sustainability-software-lab/ca-biositing/issues/new";
      const o = opts || {};
      const cat = o.category || "UI / Chart Rendering Bug";
      const res =
        o.resource ||
        (typeof state !== "undefined" && state && state.resource) ||
        (root && root.state && root.state.resource) ||
        "all resources";
      const cleanTitle =
        (o.title || "").trim() || `[BioCirV Dashboard] ${cat} (${res})`;
      const docTitle =
        typeof document !== "undefined" && document && document.title
          ? document.title
          : root && root.document && root.document.title
            ? root.document.title
            : "BioCirV Dashboard";
      const locSearch =
        (window && window.location && window.location.search) ||
        (root && root.location && root.location.search) ||
        "";
      const bodyLines = [
        "### Bug / Issue Report — BioCirV Resource & QC Dashboard Suite",
        "",
        `**Category:** ${cat}`,
        "",
        "#### Description & Steps to Reproduce",
        (o.description || "").trim() ||
          "_Please describe what happened and the steps to reproduce._",
        "",
        "#### Expected Behavior",
        (o.expectedBehavior || "").trim() ||
          "_Please describe what you expected to see._",
        "",
        "#### Auto-Captured Dashboard Diagnostic State",
        "| Field | Value |",
        "| :--- | :--- |",
        `| **Dashboard Page** | \`${o.page || docTitle}\` |`,
        `| **Active Resource** | \`${res}\` |`,
        `| **Active Domain / Tab** | \`${o.domainTab || "overview"}\` |`,
        `| **Active QC Filter** | \`${o.qcFilter || "pass"}\` |`,
        `| **URL Query String** | \`${o.queryString || locSearch || "(none)"}\` |`,
      ];
      if (o.reporterEmail) {
        bodyLines.push(`| **Reporter** | \`${o.reporterEmail}\` |`);
      }
      const params = new URLSearchParams({
        title: cleanTitle,
        labels: "bug,dashboard-qc",
        body: bodyLines.join("\n"),
      });
      return `${repoNewUrl}?${params.toString()}`;
    }
    window.buildGitHubBugIssueUrl = buildGitHubBugIssueUrl;

    function escapeHtml(s) {
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }
    window.escapeHtml = escapeHtml;

    const DOMAIN_DEFS = [
      {
        key: "proximate",
        label: "Proximate",
        analysisType: "Proximate Analysis",
      },
      { key: "calorimetry", label: "Calorimetry", analysisType: "Calorimetry" },
      {
        key: "compositional",
        label: "Compositional",
        analysisType: "Compositional Analysis",
      },
      {
        key: "ultimate",
        label: "Ultimate",
        analysisType: "Ultimate Analysis",
      },
      { key: "xrd", label: "XRD", analysisType: "XRD Crystallinity" },
      { key: "icp", label: "ICP", analysisType: "ICP-OES / ICP-MS" },
      { key: "xrf", label: "XRF", analysisType: "XRF Elemental" },
      {
        key: "pretreatment",
        label: "Pretreatment",
        analysisType: "Pretreatment",
      },
      {
        key: "fermentation",
        label: "Fermentation",
        analysisType: "Fermentation",
      },
      {
        key: "gasification",
        label: "Gasification",
        analysisType: "Gasification",
      },
    ];
    window.DOMAIN_DEFS = DOMAIN_DEFS;

    function normalizeDomainKey(raw) {
      const s = String(raw || "")
        .trim()
        .toLowerCase();
      if (!s) return "proximate";
      if (s === "all") return "all";
      if (
        s === "calorimetry_xrd" ||
        s.includes("calorim") ||
        s.includes("hhv") ||
        s.includes("lhv")
      ) {
        return "calorimetry";
      }
      if (s.includes("proximate")) return "proximate";
      if (s.includes("ultimate")) return "ultimate";
      if (s.includes("compositional") || s.includes("structural")) {
        return "compositional";
      }
      if (s.includes("xrd") || s.includes("crystallin")) return "xrd";
      if (s === "elemental" || s.includes("icp")) return "icp";
      if (s.includes("xrf") || s === "ash" || s.startsWith("ash ")) {
        return "xrf";
      }
      if (s.includes("pretreatment") || s.includes("hydrolysis")) {
        return "pretreatment";
      }
      if (s.includes("fermentation") || s.includes("bioconversion")) {
        return "fermentation";
      }
      if (s.includes("gasification")) return "gasification";
      return s;
    }
    window.normalizeDomainKey = normalizeDomainKey;

    const CANONICAL_DOMAIN_LOOKUP = {
      "proximate analysis": "proximate",
      proximate: "proximate",
      "ultimate analysis": "ultimate",
      ultimate: "ultimate",
      "compositional analysis": "compositional",
      compositional: "compositional",
      calorimetry: "calorimetry",
      "calorimetry analysis": "calorimetry",
      calorimetry_xrd: "calorimetry",
      xrd: "xrd",
      "xrd analysis": "xrd",
      "xrd crystallinity": "xrd",
      icp: "icp",
      "icp-oes / icp-ms": "icp",
      "icp elemental analysis": "icp",
      "icp analysis": "icp",
      xrf: "xrf",
      "xrf elemental": "xrf",
      "xrf elemental analysis": "xrf",
      "xrf analysis": "xrf",
      ash: "xrf",
      pretreatment: "pretreatment",
      "pretreatment & hydrolysis": "pretreatment",
      fermentation: "fermentation",
      "fermentation (bioconversion)": "fermentation",
      gasification: "gasification",
    };

    const CANONICAL_DOMAIN_SLUGS = [
      "proximate",
      "ultimate",
      "compositional",
      "calorimetry",
      "xrd",
      "icp",
      "xrf",
      "pretreatment",
      "fermentation",
      "gasification",
    ];

    function canonicalDomainSlug(analysisType) {
      let cleaned = String(analysisType || "")
        .trim()
        .toLowerCase();
      if (!cleaned) return "unknown";
      if (cleaned.endsWith("_record")) {
        cleaned = cleaned.slice(0, -"_record".length).trim();
      }
      if (CANONICAL_DOMAIN_LOOKUP[cleaned]) {
        return CANONICAL_DOMAIN_LOOKUP[cleaned];
      }
      for (let i = 0; i < CANONICAL_DOMAIN_SLUGS.length; i++) {
        if (cleaned.indexOf(CANONICAL_DOMAIN_SLUGS[i]) !== -1) {
          return CANONICAL_DOMAIN_SLUGS[i];
        }
      }
      return cleaned;
    }
    window.canonicalDomainSlug = canonicalDomainSlug;

    const IUPAC_ELEMENT_SYMBOLS = [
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
    ];

    const CHEMICAL_SYMBOLS = {};
    for (let idx = 0; idx < IUPAC_ELEMENT_SYMBOLS.length; idx++) {
      const sym = IUPAC_ELEMENT_SYMBOLS[idx];
      CHEMICAL_SYMBOLS[sym.toLowerCase()] = sym;
    }

    function formatElementSymbol(sym) {
      if (!sym || sym === "(metadata only)") return sym;
      const trimmed = String(sym).trim();
      const hit = CHEMICAL_SYMBOLS[trimmed.toLowerCase()];
      return hit || trimmed;
    }

    return {
      GITHUB_REPO_SLUG: GITHUB_REPO_SLUG,
      GITHUB_ISSUES_NEW_URL: GITHUB_ISSUES_NEW_URL,
      buildGitHubBugIssueUrl: buildGitHubBugIssueUrl,
      escapeHtml: escapeHtml,
      DOMAIN_DEFS: DOMAIN_DEFS,
      normalizeDomainKey: normalizeDomainKey,
      CANONICAL_DOMAIN_LOOKUP: CANONICAL_DOMAIN_LOOKUP,
      CANONICAL_DOMAIN_SLUGS: CANONICAL_DOMAIN_SLUGS,
      canonicalDomainSlug: canonicalDomainSlug,
      IUPAC_ELEMENT_SYMBOLS: IUPAC_ELEMENT_SYMBOLS,
      CHEMICAL_SYMBOLS: CHEMICAL_SYMBOLS,
      formatElementSymbol: formatElementSymbol,
    };
  },
);
