"use strict";

const { describe, it, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const sliceBundler = require("../../analysis/dashboards/static/js/core/slice_bundler.js");
const sliceExportModal = require("../../analysis/dashboards/static/js/components/slice_export_modal.js");

const STATIC_ROOT = path.resolve(__dirname, "../../analysis/dashboards/static");

const CORE_JS_ORDER = [
  "js/core/bundle_loader.js",
  "js/core/domain_defs.js",
  "js/core/date_and_filters.js",
  "js/core/replicate_keys.js",
  "js/core/public_release_filter.js",
  "js/core/qc_client.js",
  "js/core/slice_bundler.js",
  "js/components/live_qc_overlay.js",
  "js/components/bug_report_modal.js",
  "js/components/slice_export_modal.js",
  "js/components/submit_finding_modal.js",
  "js/components/show_me_popover.js",
];

function createMultiResourceFixture() {
  const strCols = [
    "resource_name",
    "analysis_type",
    "prepared_sample",
    "field_sample",
    "provider",
    "prep_method",
    "experiment",
    "analyst",
    "qc_status",
    "parameter",
    "unit",
    "note",
  ];
  const dicts = {
    resource_name: ["rice straw", "corn stover"],
    analysis_type: ["Proximate Analysis"],
    prepared_sample: ["RS-PS-01", "CS-PS-99"],
    field_sample: ["RS-FS-01", "CS-FS-99"],
    provider: ["capstan", "vibrant"],
    prep_method: ["milled_1mm"],
    experiment: ["EXP-RS-1", "EXP-CS-9"],
    analyst: ["scientist.a@lbl.gov", "scientist.b@ucdavis.edu"],
    qc_status: ["pass", "fail"],
    parameter: ["moisture", "ash"],
    unit: ["%"],
    note: [
      "Rice straw normal bench note Cost $100 & $& $1 </script> </body>",
      "Rice straw failed crucible note",
      "Confidential corn stover bench note",
    ],
  };
  const rows = [
    ["REC-RS-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 9.4, "2025-10-10"],
    ["REC-RS-2", 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 1, 2, 41.2, "2025-10-10"],
    ["REC-CS-1", 1, 0, 1, 1, 1, 0, 1, 1, 0, 0, 0, 2, 1, 11.8, "2026-02-15"],
  ];
  return {
    generated_utc: "2026-10-16T00:00:00Z",
    excluded_resources: ["corn stover"],
    excluded_providers: ["jaguar"],
    str_cols: strCols,
    dicts,
    rows,
    resources: [
      { id: 1, name: "rice straw" },
      { id: 2, name: "corn stover" },
    ],
    field_samples: [
      {
        id: 10,
        name: "RS-FS-01",
        resource_name: "rice straw",
        provider_code: "capstan",
        geoid: "06113",
        collected_at: "2025-09-01",
      },
      {
        id: 20,
        name: "CS-FS-99",
        resource_name: "corn stover",
        provider_code: "vibrant",
        geoid: "06099",
        collected_at: "2026-01-20",
      },
    ],
    prepared_samples: [
      {
        id: 100,
        name: "RS-PS-01",
        field_sample_name: "RS-FS-01",
        resource_name: "rice straw",
        preparer: "scientist.a@lbl.gov",
        prep_date: "2025-10-01",
      },
      {
        id: 200,
        name: "CS-PS-99",
        field_sample_name: "CS-FS-99",
        resource_name: "corn stover",
        preparer: "scientist.b@ucdavis.edu",
        prep_date: "2026-02-10",
      },
    ],
    county_lookup: { "06113": "Yolo", "06099": "Stanislaus" },
    insights: {
      schema_version: "1.0.0",
      catalog_medians: { moisture: 10.0 },
      "rice straw": { headline: "Rice straw headline" },
      "corn stover": { headline: "Secret corn stover headline" },
      resources: {
        "rice straw": { summary: "Rice straw summary" },
        "corn stover": { summary: "Secret corn stover summary" },
      },
    },
  };
}

describe("BioCirV slice_bundler leak-free slicing, dual-mode injection, and asset inlining", () => {
  it("produces 100% leak-free collaborator slices with compacted dictionaries and masked analyst emails", () => {
    const baseBundle = createMultiResourceFixture();
    const sliced = sliceBundler.buildClientSideSlicedBundle(
      baseBundle,
      ["rice straw"],
      ["pass"],
      true,
      {},
      ["char", "explorer"],
    );

    assert.equal(sliced.collaborator_slice_mode, true);
    assert.equal(sliced.single_resource, "rice straw");
    assert.deepEqual(sliced.slice_resources, ["rice straw"]);
    assert.equal(sliced.rows.length, 1);
    assert.equal(sliced.rows[0][0], "REC-RS-1");
    assert.deepEqual(sliced.dicts.resource_name, ["rice straw"]);
    assert.deepEqual(sliced.dicts.provider, ["capstan"]);
    assert.deepEqual(sliced.dicts.analyst, ["—"]);
    assert.equal(sliced.prepared_samples[0].preparer, "—");

    const serializedLower = JSON.stringify(sliced).toLowerCase();
    assert.ok(!serializedLower.includes("corn stover"));
    assert.ok(!serializedLower.includes("cs-ps-99"));
    assert.ok(!serializedLower.includes("cs-fs-99"));
    assert.ok(!serializedLower.includes("confidential corn stover"));
    assert.ok(!serializedLower.includes("failed crucible note"));
    assert.ok(!serializedLower.includes("scientist.a@lbl.gov"));
    assert.ok(!serializedLower.includes("scientist.b@ucdavis.edu"));
  });

  it("injects sliced bundles into portal-mode HTML (#biocirv-inline-bundle + strips data-bundle-url), standalone HTML, and legacy BUNDLE/RAW_DATA HTML", () => {
    const baseBundle = createMultiResourceFixture();
    const sliced = sliceBundler.buildClientSideSlicedBundle(
      baseBundle,
      ["rice straw"],
      ["pass"],
      true,
    );

    // 1. Portal-mode shell (has data-bundle-url and NO inline bundle script yet)
    const portalShell = [
      "<!DOCTYPE html>",
      '<html lang="en" data-theme="dark" data-bundle-url="./dashboard_bundle.a1b2c3d4.json">',
      "<head><title>Portal Characterization</title></head>",
      "<body>",
      '  <main id="app"></main>',
      "  <script>window.__BOOT__ = true;</script>",
      "</body>",
      "</html>",
    ].join("\n");

    const injectedPortal = sliceBundler.injectSlicedBundleIntoHtml(
      portalShell,
      sliced,
      "rice straw",
    );
    assert.ok(!injectedPortal.includes("data-bundle-url="));
    const inlineMatch = injectedPortal.match(
      /<script id="biocirv-inline-bundle">window\.__BIOCIRV_INLINE_BUNDLE__\s*=\s*(.*?);<\/script>/,
    );
    assert.ok(inlineMatch, "Expected #biocirv-inline-bundle to be injected");
    const parsedPortalBundle = JSON.parse(inlineMatch[1]);
    assert.equal(parsedPortalBundle.single_resource, "rice straw");
    assert.ok(
      parsedPortalBundle.dicts.note[0].includes(
        "Cost $100 & $& $1 </script> </body>",
      ),
    );
    // Must appear BEFORE body executable <script>
    assert.ok(
      injectedPortal.indexOf('id="biocirv-inline-bundle"') <
        injectedPortal.indexOf("window.__BOOT__ = true;"),
    );

    // 2. Standalone dual-mode shell (already has #biocirv-inline-bundle and window.__BIOCIRV_DEFAULT_RESOURCE__)
    const standaloneShell = [
      "<!DOCTYPE html>",
      '<html lang="en" data-bundle-url="./stale.json">',
      "<body>",
      '  <script id="biocirv-inline-bundle">window.__BIOCIRV_INLINE_BUNDLE__ = {"old":true};</script>',
      '  <script>window.__BIOCIRV_DEFAULT_RESOURCE__ = "old";</script>',
      "</body>",
      "</html>",
    ].join("\n");

    const injectedStandalone = sliceBundler.injectSlicedBundleIntoHtml(
      standaloneShell,
      sliced,
      "rice straw",
    );
    assert.ok(!injectedStandalone.includes("data-bundle-url="));
    assert.ok(!injectedStandalone.includes('"old":true'));
    assert.ok(
      injectedStandalone.includes(
        'window.__BIOCIRV_DEFAULT_RESOURCE__ = "rice straw";',
      ),
    );

    // 3. Legacy const BUNDLE = ...; const DEFAULT_RESOURCE = ...;
    const legacyShell = [
      "<!DOCTYPE html><html><body>",
      "<script>",
      '    const BUNDLE = {"legacy":true};',
      '    const DEFAULT_RESOURCE = "corn stover";',
      "</script>",
      "</body></html>",
    ].join("\n");
    const injectedLegacy = sliceBundler.injectSlicedBundleIntoHtml(
      legacyShell,
      sliced,
      "rice straw",
    );
    assert.ok(!injectedLegacy.includes('"legacy":true'));
    assert.ok(
      injectedLegacy.includes('const DEFAULT_RESOURCE = "rice straw";'),
    );
    assert.equal((injectedLegacy.match(/<\/body>/gi) || []).length, 1);
  });

  it("inlines relative external CSS and JS assets while leaving CDN https:// URLs intact and skipping fetch when none exist", async () => {
    const standaloneAlready = [
      "<!DOCTYPE html><html><head>",
      '<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>',
      "<style>body { margin: 0; }</style>",
      "</head><body><script>const x = 1;</script></body></html>",
    ].join("\n");

    let unexpectedFetchCount = 0;
    const unchanged = await sliceBundler.inlineExternalAssetsForStandaloneSlice(
      standaloneAlready,
      async () => {
        unexpectedFetchCount += 1;
        throw new Error(
          "fetch must not be called when no relative assets exist",
        );
      },
    );
    assert.equal(unexpectedFetchCount, 0);
    assert.equal(unchanged, standaloneAlready);

    const portalHtml = [
      "<!DOCTYPE html>",
      "<html>",
      "<head>",
      '  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>',
      '  <link rel="stylesheet" href="../assets/biocirv-core.11223344.css" />',
      '  <link href="./page.55667788.css" rel="stylesheet">',
      "</head>",
      "<body>",
      '  <script defer src="../assets/biocirv-core.99aabbcc.js"></script>',
      "</body>",
      "</html>",
    ].join("\n");

    const assetFixtures = {
      "../assets/biocirv-core.11223344.css": ":root { --bg-primary: #0f172a; }",
      "./page.55667788.css": "#app { padding: 12px; }",
      "../assets/biocirv-core.99aabbcc.js":
        'const tpl = "replace $1 & $& and </script> safely";',
    };
    const fetchedCalls = [];
    const inlined = await sliceBundler.inlineExternalAssetsForStandaloneSlice(
      portalHtml,
      async (url, opts) => {
        fetchedCalls.push({ url, opts });
        return {
          ok: true,
          status: 200,
          async text() {
            return assetFixtures[url];
          },
        };
      },
    );

    assert.deepEqual(
      fetchedCalls.map((c) => c.url),
      [
        "../assets/biocirv-core.11223344.css",
        "./page.55667788.css",
        "../assets/biocirv-core.99aabbcc.js",
      ],
    );
    fetchedCalls.forEach((call) => {
      assert.deepEqual(call.opts, { credentials: "same-origin" });
    });
    // CDN script preserved
    assert.ok(
      inlined.includes(
        '<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>',
      ),
    );
    // Relative <link> and <script src> replaced with inline <style> and <script>
    assert.ok(!inlined.includes("biocirv-core.11223344.css"));
    assert.ok(!inlined.includes("biocirv-core.99aabbcc.js"));
    assert.ok(
      inlined.includes("<style>\n:root { --bg-primary: #0f172a; }\n</style>"),
    );
    assert.ok(inlined.includes("<style>\n#app { padding: 12px; }\n</style>"));
    assert.ok(
      inlined.includes('const tpl = "replace $1 & $& and <\\/script> safely";'),
    );
  });

  it("includes Gasification vessel in exclude_high_rsd replicate grouping so distinct reactors do not collapse", () => {
    const strCols = [
      "resource_name",
      "analysis_type",
      "prepared_sample",
      "field_sample",
      "provider",
      "prep_method",
      "experiment",
      "analyst",
      "qc_status",
      "parameter",
      "unit",
      "note",
      "vessel",
    ];
    const gasificationBundle = {
      generated_utc: "2026-10-16T00:00:00Z",
      str_cols: strCols,
      dicts: {
        resource_name: ["rice straw"],
        analysis_type: ["Gasification"],
        prepared_sample: ["RS-PS-GAS-01"],
        field_sample: ["RS-FS-01"],
        provider: ["capstan"],
        prep_method: [""],
        experiment: ["EXP-GAS-MULTI"],
        analyst: ["scientist.a@lbl.gov"],
        qc_status: ["pass"],
        parameter: ["H2"],
        unit: ["vol%"],
        note: ["Gasification reactor run"],
        vessel: ["Downdraft", "Fluidized Bed", "Entrained Flow"],
      },
      // Downdraft: [1.00, 1.02] (~1.4% RSD -> keep)
      // Fluidized Bed: [5.00, 5.10] (~1.4% RSD -> keep; would be ~74.5% RSD if collapsed with Downdraft!)
      // Entrained Flow: [1.00, 4.00] (~84.9% RSD -> exclude)
      rows: [
        [
          "GAS-DD-1",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          1,
          1.0,
          "2025-11-01",
          null,
        ],
        [
          "GAS-DD-2",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          2,
          1.02,
          "2025-11-01",
          null,
        ],
        [
          "GAS-FB-1",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          1,
          1,
          5.0,
          "2025-11-01",
          null,
        ],
        [
          "GAS-FB-2",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          1,
          2,
          5.1,
          "2025-11-01",
          null,
        ],
        [
          "GAS-EF-1",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          2,
          1,
          1.0,
          "2025-11-01",
          null,
        ],
        [
          "GAS-EF-2",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          2,
          2,
          4.0,
          "2025-11-01",
          null,
        ],
      ],
      resources: [{ id: 1, name: "rice straw" }],
      field_samples: [
        {
          id: 10,
          name: "RS-FS-01",
          resource_name: "rice straw",
          provider_code: "capstan",
        },
      ],
      prepared_samples: [
        {
          id: 100,
          name: "RS-PS-GAS-01",
          field_sample_name: "RS-FS-01",
          resource_name: "rice straw",
        },
      ],
    };

    const sliced = sliceBundler.buildClientSideSlicedBundle(
      gasificationBundle,
      ["rice straw"],
      ["pass"],
      false,
      { exclude_high_rsd: true },
      ["char"],
    );

    const keptIds = sliced.rows.map((r) => r[0]);
    assert.deepEqual(keptIds, ["GAS-DD-1", "GAS-DD-2", "GAS-FB-1", "GAS-FB-2"]);
    assert.deepEqual(sliced.dicts.vessel, ["Downdraft", "Fluidized Bed"]);
  });

  afterEach(() => {
    delete globalThis.__BIOCIRV_DATA__;
    delete globalThis.__BIOCIRV_INLINE_BUNDLE__;
    delete globalThis.__BIOCIRV_BUNDLED_SLICE_PAGES__;
    delete globalThis.__BIOCIRV_SESSION_ANALYST_EMAIL__;
    delete globalThis.document;
    delete globalThis.location;
  });

  it("exports valid standalone HTML from portal-mode pages with real biocirv-core.js inlined in either order without self-matching truncation", async () => {
    const realCoreCss = ["css/tokens.css", "css/shell.css"]
      .map((rel) => fs.readFileSync(path.join(STATIC_ROOT, rel), "utf8"))
      .join("\n");
    const realCoreJs = CORE_JS_ORDER.map((rel) =>
      fs.readFileSync(path.join(STATIC_ROOT, rel), "utf8"),
    ).join("\n");
    const pageJs =
      "(function () { if (typeof window !== 'undefined') { window.__CHAR_PAGE_READY__ = true; } })();";

    const portalHtml = [
      "<!DOCTYPE html>",
      '<html lang="en" data-theme="dark" data-bundle-url="./dashboard_bundle.11223344.json">',
      "<head>",
      '  <meta charset="UTF-8" />',
      "  <title>BioCirV Portal Mode Page 1</title>",
      '  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>',
      '  <link rel="stylesheet" href="../assets/biocirv-core.11223344.css" />',
      "</head>",
      "<body>",
      '  <main id="app">Portal Shell</main>',
      '  <script defer src="../assets/biocirv-core.55667788.js"></script>',
      '  <script defer src="../assets/characterization.99aabbcc.js"></script>',
      "</body>",
      "</html>",
    ].join("\n");

    const assetMap = {
      "../assets/biocirv-core.11223344.css": realCoreCss,
      "../assets/biocirv-core.55667788.js": realCoreJs,
      "../assets/characterization.99aabbcc.js": pageJs,
    };
    const mockFetch = async (url) => ({
      ok: Object.prototype.hasOwnProperty.call(assetMap, url),
      status: Object.prototype.hasOwnProperty.call(assetMap, url) ? 200 : 404,
      async text() {
        return assetMap[url] || "";
      },
    });

    const baseBundle = createMultiResourceFixture();
    const sliced = sliceBundler.buildClientSideSlicedBundle(
      baseBundle,
      ["rice straw"],
      ["pass"],
      true,
    );

    // Order A: injectSlicedBundleIntoHtml -> inlineExternalAssetsForStandaloneSlice -> appendBundledPagesScript
    const injectedFirst = sliceBundler.injectSlicedBundleIntoHtml(
      portalHtml,
      sliced,
      "rice straw",
    );
    const inlinedAfterInject =
      await sliceBundler.inlineExternalAssetsForStandaloneSlice(
        injectedFirst,
        mockFetch,
      );
    const finalOrderA = sliceBundler.appendBundledPagesScript(
      inlinedAfterInject,
      { char: inlinedAfterInject },
    );

    // Order B: inlineExternalAssetsForStandaloneSlice -> injectSlicedBundleIntoHtml -> appendBundledPagesScript
    // (previously truncated biocirv-core.js on the <script id="biocirv-inline-bundle"> comment!)
    const inlinedFirst =
      await sliceBundler.inlineExternalAssetsForStandaloneSlice(
        portalHtml,
        mockFetch,
      );
    const injectedAfterInline = sliceBundler.injectSlicedBundleIntoHtml(
      inlinedFirst,
      sliced,
      "rice straw",
    );
    const finalOrderB = sliceBundler.appendBundledPagesScript(
      injectedAfterInline,
      { char: injectedAfterInline },
    );

    // Order C: re-slicing an already-exported standalone HTML
    const reSliced = sliceBundler.injectSlicedBundleIntoHtml(
      finalOrderA,
      sliced,
      "rice straw",
    );

    for (const [label, htmlDoc] of [
      ["OrderA(inject->inline)", finalOrderA],
      ["OrderB(inline->inject)", finalOrderB],
      ["OrderC(re-slice)", reSliced],
    ]) {
      assert.ok(
        !htmlDoc.includes("data-bundle-url="),
        `${label} retained data-bundle-url`,
      );
      assert.ok(
        htmlDoc.includes("openFlagShowMePopover"),
        `${label} truncated biocirv-core.js before openFlagShowMePopover`,
      );
      assert.ok(
        htmlDoc.includes("window.__CHAR_PAGE_READY__ = true;"),
        `${label} missing page controller script`,
      );
      assert.equal(
        (htmlDoc.match(/<script id="biocirv-inline-bundle">/g) || []).length,
        1,
        `${label} should have exactly one <script id="biocirv-inline-bundle"> tag`,
      );

      // Parse EVERY executable inline <script> block with Node's V8 vm.Script compiler
      const scriptBlocks = [];
      const scriptTagRe = /<script([^>]*)>([\s\S]*?)<\/script>/gi;
      let m;
      while ((m = scriptTagRe.exec(htmlDoc)) !== null) {
        const attrs = m[1] || "";
        const body = m[2] || "";
        if (/\bsrc\s*=/i.test(attrs)) continue;
        if (/application\/json/i.test(attrs)) {
          JSON.parse(body);
          continue;
        }
        scriptBlocks.push(body);
      }
      assert.ok(
        scriptBlocks.length >= 3,
        `${label} expected >= 3 executable inline scripts, got ${scriptBlocks.length}`,
      );
      scriptBlocks.forEach((src, idx) => {
        assert.doesNotThrow(
          () => new vm.Script(src, { filename: `${label}-script-${idx}.js` }),
          `${label} script #${idx} failed V8 syntax compilation`,
        );
      });
    }
  });

  it("keeps openSliceExportModal and export button handlers synchronized across async portal bundle re-hydration", async () => {
    function makeEl(id, initialChecked = true) {
      const listeners = {};
      const classSet = new Set(id.startsWith("modal-") ? ["hidden"] : []);
      return {
        id,
        value: "",
        checked: initialChecked,
        textContent: "",
        innerHTML: "",
        style: {},
        listeners,
        classList: {
          add(...c) {
            c.forEach((x) => classSet.add(x));
          },
          remove(...c) {
            c.forEach((x) => classSet.delete(x));
          },
          contains(x) {
            return classSet.has(x);
          },
        },
        setAttribute(k, v) {
          this[k] = v;
        },
        getAttribute(k) {
          return this[k] || null;
        },
        querySelectorAll() {
          return [];
        },
        appendChild() {},
        removeChild() {},
        remove() {},
        addEventListener(evt, fn) {
          if (!listeners[evt]) listeners[evt] = [];
          listeners[evt].push(fn);
        },
        async click() {
          for (const fn of listeners.click || []) {
            await fn({
              preventDefault() {},
              stopPropagation() {},
              target: this,
            });
          }
        },
      };
    }

    const elements = {
      "modal-export-slice": makeEl("modal-export-slice"),
      "btn-open-slice-modal": makeEl("btn-open-slice-modal"),
      "btn-download-slice-csv-modal": makeEl("btn-download-slice-csv-modal"),
      "btn-confirm-slice-export": makeEl("btn-confirm-slice-export"),
      "slice-modal-resources-list": makeEl("slice-modal-resources-list"),
      "slice-modal-resource": makeEl("slice-modal-resource"),
      "slice-selected-res-badge": makeEl("slice-selected-res-badge"),
      "slice-preview-count": makeEl("slice-preview-count"),
      "slice-qc-pass": makeEl("slice-qc-pass", true),
      "slice-qc-fail": makeEl("slice-qc-fail", false),
      "slice-qc-unscored": makeEl("slice-qc-unscored", false),
      "slice-page-char": makeEl("slice-page-char", false),
      "slice-page-qc": makeEl("slice-page-qc", true),
      "slice-page-explorer": makeEl("slice-page-explorer", false),
      "slice-mask-analyst": makeEl("slice-mask-analyst", true),
      "slice-apply-active-filters": makeEl("slice-apply-active-filters", false),
    };

    const capturedBlobs = [];
    const origBlob = globalThis.Blob;
    const origURL = globalThis.URL;
    globalThis.Blob = class MockBlob {
      constructor(parts, opts) {
        this.content = parts.join("");
        this.type = opts && opts.type;
        capturedBlobs.push(this);
      }
    };
    globalThis.URL = Object.assign(
      function URL(...args) {
        return new origURL(...args);
      },
      origURL,
      {
        createObjectURL() {
          return "blob:biocirv-test";
        },
        revokeObjectURL() {},
      },
    );

    try {
      globalThis.document = {
        readyState: "complete",
        documentElement: {
          outerHTML:
            '<html lang="en" data-bundle-url="./dashboard_bundle.12345678.json"><body><main id="qc"></main></body></html>',
        },
        body: {
          appendChild() {},
          removeChild() {},
        },
        createElement(tag) {
          return makeEl(tag);
        },
        getElementById(id) {
          return Object.prototype.hasOwnProperty.call(elements, id)
            ? elements[id]
            : null;
        },
        addEventListener() {},
      };

      // Step 1: Call initSliceAndBugModals BEFORE async bundle arrives
      delete globalThis.__BIOCIRV_DATA__;
      sliceExportModal.initSliceAndBugModals("Booting...");
      const firstOpenRef = globalThis.openSliceExportModal;

      // Step 2: Hydrate async portal bundle and call initSliceAndBugModals again with final Page 2 label
      globalThis.__BIOCIRV_DATA__ = createMultiResourceFixture();
      sliceExportModal.initSliceAndBugModals("Page 2 — Statistical QC");

      // Closure identity MUST remain synchronized (no second competing closure!)
      assert.equal(globalThis.openSliceExportModal, firstOpenRef);

      // Step 3: Select ONLY "rice straw" via openSliceExportModal and trigger CSV + HTML export buttons
      globalThis.openSliceExportModal("rice straw");
      await elements["btn-download-slice-csv-modal"].click();
      await elements["btn-confirm-slice-export"].click();

      assert.equal(capturedBlobs.length, 2);
      const csvBlob = capturedBlobs[0].content;
      const htmlBlob = capturedBlobs[1].content;

      assert.ok(csvBlob.includes("rice straw"));
      assert.ok(
        !csvBlob.toLowerCase().includes("corn stover"),
        "CSV export leaked unselected resource due to closure desync!",
      );

      assert.ok(htmlBlob.includes("rice straw"));
      assert.ok(
        !htmlBlob.toLowerCase().includes("corn stover"),
        "HTML export leaked unselected resource due to closure desync!",
      );
      // Verify rehydrated pageLabel ("Page 2") keyed bundled pages under "qc"
      const bundledMatch = htmlBlob.match(
        /<script id="biocirv-bundled-slice-pages" type="application\/json">([\s\S]*?)<\/script>/,
      );
      assert.ok(bundledMatch);
      const bundledPages = JSON.parse(bundledMatch[1]);
      assert.ok(
        Object.prototype.hasOwnProperty.call(bundledPages, "qc"),
        "Expected rehydrated pageLabel 'Page 2 — Statistical QC' to store page under 'qc'",
      );
    } finally {
      globalThis.Blob = origBlob;
      globalThis.URL = origURL;
    }
  });

  it("never leaks signed-in analyst email or currently viewed resource DOM during in-browser Portal (https:) or offline (file:) slice export", async () => {
    function buildDirtyLiveDomHarness(protocol) {
      function makeNode(id, initialChecked = true) {
        const listeners = {};
        const attrs = {};
        const classSet = new Set(id.startsWith("modal-") ? ["hidden"] : []);
        return {
          id,
          value: "",
          checked: initialChecked,
          textContent: "",
          innerHTML: "",
          style: {},
          listeners,
          classList: {
            add(...c) {
              c.forEach((x) => classSet.add(x));
            },
            remove(...c) {
              c.forEach((x) => classSet.delete(x));
            },
            contains(x) {
              return classSet.has(x);
            },
          },
          setAttribute(k, v) {
            attrs[k] = String(v);
            if (k === "value") this.value = String(v);
          },
          getAttribute(k) {
            return Object.prototype.hasOwnProperty.call(attrs, k)
              ? attrs[k]
              : null;
          },
          querySelectorAll() {
            return [];
          },
          appendChild() {},
          removeChild() {},
          remove() {},
          addEventListener(evt, fn) {
            if (!listeners[evt]) listeners[evt] = [];
            listeners[evt].push(fn);
          },
          async click() {
            for (const fn of listeners.click || []) {
              await fn({
                preventDefault() {},
                stopPropagation() {},
                target: this,
              });
            }
          },
        };
      }

      const els = {
        "modal-export-slice": makeNode("modal-export-slice"),
        "btn-open-slice-modal": makeNode("btn-open-slice-modal"),
        "btn-download-slice-csv-modal": makeNode(
          "btn-download-slice-csv-modal",
        ),
        "btn-confirm-slice-export": makeNode("btn-confirm-slice-export"),
        "slice-modal-resources-list": makeNode("slice-modal-resources-list"),
        "slice-modal-resource": makeNode("slice-modal-resource"),
        "slice-selected-res-badge": makeNode("slice-selected-res-badge"),
        "slice-preview-count": makeNode("slice-preview-count"),
        "slice-qc-pass": makeNode("slice-qc-pass", true),
        "slice-qc-fail": makeNode("slice-qc-fail", false),
        "slice-qc-unscored": makeNode("slice-qc-unscored", false),
        "slice-page-char": makeNode("slice-page-char", true),
        "slice-page-qc": makeNode("slice-page-qc", false),
        "slice-page-explorer": makeNode("slice-page-explorer", true),
        "slice-mask-analyst": makeNode("slice-mask-analyst", true),
        "slice-apply-active-filters": makeNode(
          "slice-apply-active-filters",
          false,
        ),
        // Signed-in analyst identity & toast DOM
        "btn-open-signin-modal": makeNode("btn-open-signin-modal"),
        "signin-analyst-email": makeNode("signin-analyst-email"),
        "signin-analyst-name": makeNode("signin-analyst-name"),
        "signin-sync-status": makeNode("signin-sync-status"),
        "biocirv-toast-container": makeNode("biocirv-toast-container"),
        // Currently viewed unselected resource ("corn stover") rendered DOM across Pages 1-3
        "hdr-title": makeNode("hdr-title"),
        "flt-resource": makeNode("flt-resource"),
        "flt-prepared-sample": makeNode("flt-prepared-sample"),
        "flt-experiment": makeNode("flt-experiment"),
        "label-popover-resources": makeNode("label-popover-resources"),
        "ai-insights-panel": makeNode("ai-insights-panel"),
        "kpi-strip": makeNode("kpi-strip"),
        "tab-content": makeNode("tab-content"),
        "qc-content": makeNode("qc-content"),
        "lineage-date-geoid-card": makeNode("lineage-date-geoid-card"),
        "pinned-details": makeNode("pinned-details"),
      };

      // Populate live DOM with signed-in analyst email + currently viewed "corn stover" data
      els["btn-open-signin-modal"].textContent = "🔐 alice.reviewer@lbl.gov";
      els["signin-analyst-email"].setAttribute(
        "value",
        "alice.reviewer@lbl.gov",
      );
      els["signin-analyst-name"].setAttribute("value", "Alice Reviewer");
      els["signin-sync-status"].innerHTML =
        "Authenticated as alice.reviewer@lbl.gov";
      els["biocirv-toast-container"].innerHTML =
        "<div>Signed in as alice.reviewer@lbl.gov viewing corn stover</div>";

      els["hdr-title"].innerHTML =
        "BioCirV — Corn Stover Characterization Brief";
      els["flt-resource"].innerHTML =
        '<option value="corn stover" selected>corn stover</option><option value="rice straw">rice straw</option>';
      els["flt-prepared-sample"].innerHTML =
        '<option value="CS-PS-99">CS-PS-99</option>';
      els["flt-experiment"].innerHTML =
        '<option value="EXP-CS-9">EXP-CS-9</option>';
      els["label-popover-resources"].textContent = "Resources: corn stover";
      els["ai-insights-panel"].innerHTML =
        "<article>Secret corn stover executive AI synthesis</article>";
      els["kpi-strip"].innerHTML =
        "<div>CS-PS-99 Moisture 11.8% (Stanislaus)</div>";
      els["tab-content"].innerHTML =
        "<table><tr><td>CS-FS-99</td><td>EXP-CS-9</td><td>Confidential corn stover bench note</td></tr></table>";
      els["qc-content"].innerHTML =
        "<div>Corn stover Dixon Q audit row scientist.b@ucdavis.edu</div>";
      els["lineage-date-geoid-card"].innerHTML =
        "<div>CS-FS-99 -> CS-PS-99 (06099)</div>";
      els["pinned-details"].innerHTML =
        "<div>Pinned REC-CS-1 corn stover</div>";

      const doc = {
        readyState: "complete",
        documentElement: {
          get outerHTML() {
            const serializedNodes = Object.keys(els)
              .map((id) => {
                const n = els[id];
                const valAttr =
                  n.getAttribute("value") !== null
                    ? ` value="${n.getAttribute("value")}"`
                    : n.value
                      ? ` value="${n.value}"`
                      : "";
                const body = n.innerHTML || n.textContent || "";
                return `<div id="${id}"${valAttr}>${body}</div>`;
              })
              .join("\n");
            return [
              `<html lang="en" data-theme="dark"${protocol === "https:" ? ' data-bundle-url="./dashboard_bundle.11223344.json"' : ""}>`,
              "<head><title>BioCirV — All-Resources Dashboard</title></head>",
              "<body>",
              serializedNodes,
              '<script>window.__BIOCIRV_DEFAULT_RESOURCE__ = "corn stover";</script>',
              protocol !== "https:"
                ? '<script id="biocirv-inline-bundle">window.__BIOCIRV_INLINE_BUNDLE__ = {"stale":"corn stover"};</script>'
                : "",
              "</body>",
              "</html>",
            ].join("\n");
          },
        },
        body: {
          appendChild() {},
          removeChild() {},
        },
        createElement(tag) {
          return makeNode(tag);
        },
        getElementById(id) {
          return Object.prototype.hasOwnProperty.call(els, id) ? els[id] : null;
        },
        addEventListener() {},
      };
      return { doc, els };
    }

    const forbiddenSubstrings = [
      "alice.reviewer@lbl.gov",
      "alice reviewer",
      "scientist.a@lbl.gov",
      "scientist.b@ucdavis.edu",
      "corn stover",
      "cs-ps-99",
      "cs-fs-99",
      "exp-cs-9",
      "rec-cs-1",
      "secret corn stover",
      "confidential corn stover",
    ];

    const origBlob = globalThis.Blob;
    const origURL = globalThis.URL;
    const origFetch = globalThis.fetch;

    try {
      // --- Subtest 1: Portal Mode (https:) fetches pristine unrendered shell for currentPageKey + sibling pages with credentials: "same-origin" ---
      const capturedPortalBlobs = [];
      globalThis.Blob = class MockBlob {
        constructor(parts) {
          this.content = parts.join("");
          capturedPortalBlobs.push(this);
        }
      };
      globalThis.URL = Object.assign(
        function URL(...args) {
          return new origURL(...args);
        },
        origURL,
        {
          createObjectURL() {
            return "blob:biocirv-portal-slice";
          },
          revokeObjectURL() {},
        },
      );

      const portalAssets = {
        "resource_analysis_dashboard.html": [
          "<!DOCTYPE html>",
          '<html lang="en" data-theme="dark" data-bundle-url="./dashboard_bundle.11223344.json">',
          "<head>",
          "  <title>BioCirV — All-Resources Resource Characterization &amp; AI Brief (Page 1)</title>",
          '  <link rel="stylesheet" href="../assets/biocirv-core.11223344.css" />',
          "</head>",
          "<body>",
          '  <section id="ai-insights-panel"></section>',
          '  <section id="kpi-strip"></section>',
          '  <main id="tab-content"></main>',
          '  <script>window.__BIOCIRV_DEFAULT_RESOURCE__ = "corn stover";</script>',
          '  <script id="biocirv-inline-bundle"></script>',
          '  <script defer src="../assets/biocirv-core.55667788.js"></script>',
          "</body>",
          "</html>",
        ].join("\n"),
        "resource_explorer_dashboard.html": [
          "<!DOCTYPE html>",
          '<html lang="en" data-theme="dark" data-bundle-url="./dashboard_bundle.11223344.json">',
          "<head>",
          "  <title>BioCirV Interactive Feedstock Data Visualizer</title>",
          '  <link rel="stylesheet" href="../assets/biocirv-core.11223344.css" />',
          "</head>",
          "<body>",
          '  <div id="summary-kpi-grid"></div>',
          '  <script defer src="../assets/biocirv-core.55667788.js"></script>',
          "</body>",
          "</html>",
        ].join("\n"),
        "../assets/biocirv-core.11223344.css": ":root { --primary: #00b5e2; }",
        "../assets/biocirv-core.55667788.js":
          "window.__CORE_INLINED_OK__ = true;",
      };

      const portalFetchCalls = [];
      globalThis.location = { protocol: "https:" };
      globalThis.fetch = async (url, opts) => {
        portalFetchCalls.push({ url, opts });
        const hit = Object.prototype.hasOwnProperty.call(portalAssets, url);
        return {
          ok: hit,
          status: hit ? 200 : 404,
          async text() {
            return portalAssets[url] || "";
          },
        };
      };

      globalThis.__BIOCIRV_SESSION_ANALYST_EMAIL__ = "alice.reviewer@lbl.gov";
      const portalHarness = buildDirtyLiveDomHarness("https:");
      globalThis.document = portalHarness.doc;
      globalThis.__BIOCIRV_DATA__ = createMultiResourceFixture();
      sliceExportModal.initSliceAndBugModals(
        "Page 1 — Resource Characterization & AI Brief",
      );
      assert.equal(
        portalHarness.els["btn-open-signin-modal"].textContent,
        "🔐 alice.reviewer@lbl.gov",
      );
      globalThis.openSliceExportModal("rice straw");
      await portalHarness.els["btn-confirm-slice-export"].click();

      assert.equal(capturedPortalBlobs.length, 1);
      const portalExportHtml = capturedPortalBlobs[0].content;
      const portalExportLower = portalExportHtml.toLowerCase();

      // Verify pristine shell WAS fetched for currentPageKey ("resource_analysis_dashboard.html") AND sibling ("resource_explorer_dashboard.html") with credentials: "same-origin"
      const charShellCall = portalFetchCalls.find(
        (c) => c.url === "resource_analysis_dashboard.html",
      );
      const explorerShellCall = portalFetchCalls.find(
        (c) => c.url === "resource_explorer_dashboard.html",
      );
      assert.ok(
        charShellCall,
        "Expected Portal mode to fetch pristine HTML shell for currentPageKey",
      );
      assert.deepEqual(charShellCall.opts, {
        cache: "no-store",
        credentials: "same-origin",
      });
      assert.ok(
        explorerShellCall,
        "Expected Portal mode to fetch pristine HTML shell for explorer",
      );
      assert.deepEqual(explorerShellCall.opts, {
        cache: "no-store",
        credentials: "same-origin",
      });
      portalFetchCalls
        .filter((c) => c.url.startsWith("../assets/"))
        .forEach((assetCall) => {
          assert.deepEqual(assetCall.opts, { credentials: "same-origin" });
        });

      assert.ok(portalExportHtml.includes("rice straw"));
      assert.ok(
        portalExportHtml.includes("window.__CORE_INLINED_OK__ = true;"),
      );
      assert.ok(!portalExportHtml.includes("data-bundle-url="));
      for (const token of forbiddenSubstrings) {
        assert.ok(
          !portalExportLower.includes(token),
          `Portal slice HTML leaked forbidden token: "${token}"`,
        );
      }

      // --- Subtest 2: Offline Mode (file:) reversibly scrubs signed-in analyst email + viewed resource DOM and restores parent tab ---
      const capturedOfflineBlobs = [];
      globalThis.Blob = class MockBlob {
        constructor(parts) {
          this.content = parts.join("");
          capturedOfflineBlobs.push(this);
        }
      };
      const offlineExportFetches = [];
      let trackingExportFetches = false;
      globalThis.location = { protocol: "file:" };
      globalThis.fetch = async (url) => {
        if (trackingExportFetches) {
          offlineExportFetches.push(url);
        }
        return { ok: false, status: 0 };
      };

      globalThis.__BIOCIRV_SESSION_ANALYST_EMAIL__ = "alice.reviewer@lbl.gov";
      const offlineHarness = buildDirtyLiveDomHarness("file:");
      globalThis.document = offlineHarness.doc;
      globalThis.__BIOCIRV_DATA__ = createMultiResourceFixture();
      sliceExportModal.initSliceAndBugModals(
        "Page 1 — Resource Characterization & AI Brief",
      );
      assert.equal(
        offlineHarness.els["btn-open-signin-modal"].textContent,
        "🔐 alice.reviewer@lbl.gov",
      );
      globalThis.openSliceExportModal("rice straw");
      trackingExportFetches = true;
      await offlineHarness.els["btn-confirm-slice-export"].click();

      assert.deepEqual(offlineExportFetches, []);
      assert.equal(capturedOfflineBlobs.length, 1);
      const offlineExportHtml = capturedOfflineBlobs[0].content;
      const offlineExportLower = offlineExportHtml.toLowerCase();

      assert.ok(offlineExportHtml.includes("rice straw"));
      for (const token of forbiddenSubstrings) {
        assert.ok(
          !offlineExportLower.includes(token),
          `Offline file: slice HTML leaked forbidden token: "${token}"`,
        );
      }

      // Parent tab live DOM MUST be 100% restored after offline export
      assert.equal(
        offlineHarness.els["btn-open-signin-modal"].textContent,
        "🔐 alice.reviewer@lbl.gov",
      );
      assert.equal(
        offlineHarness.els["signin-analyst-email"].value,
        "alice.reviewer@lbl.gov",
      );
      assert.equal(
        offlineHarness.els["signin-analyst-email"].getAttribute("value"),
        "alice.reviewer@lbl.gov",
      );
      assert.ok(
        offlineHarness.els["ai-insights-panel"].innerHTML.includes(
          "Secret corn stover executive AI synthesis",
        ),
      );
      assert.ok(
        offlineHarness.els["tab-content"].innerHTML.includes(
          "Confidential corn stover bench note",
        ),
      );
      assert.ok(
        offlineHarness.els["flt-prepared-sample"].innerHTML.includes(
          "CS-PS-99",
        ),
      );
      assert.ok(
        offlineHarness.els["flt-experiment"].innerHTML.includes("EXP-CS-9"),
      );
      assert.equal(
        offlineHarness.els["label-popover-resources"].textContent,
        "Resources: corn stover",
      );
      assert.equal(
        offlineHarness.els["hdr-title"].innerHTML,
        "BioCirV — Corn Stover Characterization Brief",
      );
    } finally {
      globalThis.Blob = origBlob;
      globalThis.URL = origURL;
      globalThis.fetch = origFetch;
    }
  });

  it("client-side slice preserves jaguar/icp27kh public_release exclusions only when present in slice", () => {
    const publicReleaseFilter = require(
      path.join(STATIC_ROOT, "js/core/public_release_filter.js"),
    );
    const baseBundle = {
      generated_utc: "2026-04-01T00:00:00Z",
      excluded_resources: [],
      excluded_providers: [],
      public_release: {
        schema: "biocirv_public",
        views: ["mv_analytical_summary", "mv_resources", "mv_parameters"],
        allowed_analysis_types: ["proximate", "compositional", "icp"],
        allowed_resources: ["almond hulls", "walnut shells"],
        excluded_resources: ["sargassum"],
        excluded_providers: ["jaguar"],
        excluded_experiments: ["icp27kh"],
        icp_max_ppm: 500000,
        proximate_sum_min: 95,
        proximate_sum_max: 105,
        compositional_sum_min: 40,
        compositional_sum_max: 105,
        max_replicate_rsd_percent: 20,
        rsd_zero_mean_epsilon: 1e-12,
        rsd_trace_floor_ppm: 100,
        rsd_ppm_units: ["ppm"],
        proximate_root_parameters: ["moisture", "total solids"],
        proximate_furnace_parameters: [
          "ash",
          "ash solids",
          "volatile solids",
          "fixed carbon",
        ],
        compositional_glucan_parameters: ["glucan", "glucose"],
        compositional_xylan_parameters: ["xylan", "xylose"],
      },
      str_cols: [
        "resource_name",
        "field_sample",
        "prepared_sample",
        "domain",
        "parameter",
        "unit",
        "method",
        "qc_status",
        "analyst",
        "provider",
        "experiment",
        "geoid",
        "note",
        "reactor_type",
      ],
      dicts: {
        resource_name: ["walnut shells", "almond hulls"],
        field_sample: ["WS-FS-1", "AH-FS-1"],
        prepared_sample: ["WS-PS-1", "AH-PS-1"],
        domain: ["icp", "proximate"],
        parameter: ["Fe", "moisture"],
        unit: ["ppm", "%"],
        method: ["M1"],
        qc_status: ["pass"],
        analyst: ["a@lbl.gov"],
        provider: ["capstan", "jaguar"],
        experiment: ["EXP-OK", "icp27kh"],
        geoid: ["06113"],
        note: [""],
        reactor_type: [""],
      },
      rows: [
        [
          "WS-OK",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          1,
          120.0,
          "2025-10-01",
          null,
        ],
        [
          "WS-JAG",
          0,
          0,
          0,
          1,
          1,
          1,
          0,
          0,
          0,
          1,
          0,
          0,
          0,
          0,
          1,
          10.0,
          "2025-10-01",
          null,
        ],
        [
          "WS-ICP27",
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          1,
          0,
          0,
          0,
          1,
          140.0,
          "2025-10-01",
          null,
        ],
        [
          "AH-OK",
          1,
          1,
          1,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          0,
          1,
          110.0,
          "2025-10-01",
          null,
        ],
      ],
      resources: [{ name: "walnut shells" }, { name: "almond hulls" }],
      field_samples: [
        { name: "WS-FS-1", resource_name: "walnut shells" },
        { name: "AH-FS-1", resource_name: "almond hulls" },
      ],
      prepared_samples: [
        {
          name: "WS-PS-1",
          resource_name: "walnut shells",
          field_sample_name: "WS-FS-1",
        },
        {
          name: "AH-PS-1",
          resource_name: "almond hulls",
          field_sample_name: "AH-FS-1",
        },
      ],
      insights: { resources: {} },
    };

    const wsSlice = sliceBundler.buildClientSideSlicedBundle(
      baseBundle,
      ["walnut shells"],
      ["pass"],
      true,
      ["explorer"],
    );
    assert.deepEqual(wsSlice.public_release.allowed_resources, [
      "walnut shells",
    ]);
    assert.deepEqual(wsSlice.public_release.excluded_providers, ["jaguar"]);
    assert.deepEqual(wsSlice.public_release.excluded_experiments, ["icp27kh"]);
    assert.deepEqual(wsSlice.public_release.excluded_resources, []);

    const decodedWs = wsSlice.rows.map((r) => {
      const obj = { record_id: r[0], value: r[wsSlice.str_cols.length + 2] };
      wsSlice.str_cols.forEach((c, i) => {
        obj[c] = wsSlice.dicts[c][r[i + 1]];
      });
      return obj;
    });
    publicReleaseFilter.annotatePublicReleaseRows(
      decodedWs,
      wsSlice.public_release,
    );
    const byId = Object.fromEntries(
      decodedWs.map((r) => [r.record_id, r.in_biocirv_public]),
    );
    assert.equal(byId["WS-OK"], true);
    assert.equal(byId["WS-JAG"], false);
    assert.equal(byId["WS-ICP27"], false);

    // Almond hulls slice has NO jaguar / icp27kh rows -> excluded_* must be empty (zero leak)
    const ahSlice = sliceBundler.buildClientSideSlicedBundle(
      baseBundle,
      ["almond hulls"],
      ["pass"],
      true,
      ["explorer"],
    );
    assert.deepEqual(ahSlice.public_release.allowed_resources, [
      "almond hulls",
    ]);
    assert.deepEqual(ahSlice.public_release.excluded_providers, []);
    assert.deepEqual(ahSlice.public_release.excluded_experiments, []);
    assert.ok(!JSON.stringify(ahSlice).toLowerCase().includes("icp27kh"));
    assert.ok(!JSON.stringify(ahSlice).toLowerCase().includes("jaguar"));
  });
});
