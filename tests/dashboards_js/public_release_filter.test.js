"use strict";

const { describe, it } = require("node:test");
const assert = require("node:assert/strict");

const publicRelease = require("../../analysis/dashboards/static/js/core/public_release_filter.js");
const sliceBundler = require("../../analysis/dashboards/static/js/core/slice_bundler.js");

const STAGE1_TEST_CONFIG = Object.assign(
  {},
  publicRelease.DEFAULT_PUBLIC_RELEASE_CONFIG,
  {
    allowed_resources: [
      "almond shells",
      "almond hulls",
      "almond branches",
      "grape pomace",
      "grape stem",
      "walnut shells",
      "walnut tree sticks",
    ],
    excluded_resources: ["sargassum", "alfalfa"],
    excluded_providers: ["jaguar"],
    excluded_experiments: ["icp27kh"],
  },
);

function makeRow(overrides) {
  return Object.assign(
    {
      record_id: "REC-1",
      domain: "proximate",
      analysis_type: "Proximate Analysis",
      resource_name: "almond hulls",
      prepared_sample_name: "AH-PS-01",
      experiment: "EXP-PROX-1",
      provider: "capstan",
      qc_status: "pass",
      parameter: "moisture",
      unit: "%",
      value: 10.0,
    },
    overrides,
  );
}

describe("BioCirV public_release_filter (Stage 1 biocirv_public parity)", () => {
  it("enforces Stage 1 analysis types, 7-resource allowlist, provider/experiment/QC/ICP gates", () => {
    const rows = [
      // Valid Proximate (sum = 10 + 10 + 80 = 100 -> inside [95, 105])
      makeRow({ record_id: "P-1", parameter: "moisture", value: 10.0 }),
      makeRow({ record_id: "P-2", parameter: "ash", value: 10.0 }),
      makeRow({ record_id: "P-3", parameter: "volatile solids", value: 80.0 }),
      // Valid Compositional (sum = 30 + 15 + 20 = 65 -> inside [40, 105], lignin+ coalesced)
      makeRow({
        record_id: "C-1",
        domain: "compositional",
        analysis_type: "Compositional Analysis",
        experiment: "EXP-COMP-1",
        parameter: "glucan",
        value: 30.0,
      }),
      makeRow({
        record_id: "C-2",
        domain: "compositional",
        analysis_type: "Compositional Analysis",
        experiment: "EXP-COMP-1",
        parameter: "xylan",
        value: 15.0,
      }),
      makeRow({
        record_id: "C-3",
        domain: "compositional",
        analysis_type: "Compositional Analysis",
        experiment: "EXP-COMP-1",
        parameter: "lignin+",
        value: 20.0,
      }),
      // Valid ICP (ppm, <= 500000)
      makeRow({
        record_id: "I-1",
        domain: "icp",
        analysis_type: "ICP Elemental Analysis",
        experiment: "EXP-ICP-1",
        parameter: "K",
        unit: "ppm",
        value: 12000.0,
      }),
      // Excluded: Ultimate (not in Stage 1)
      makeRow({
        record_id: "U-1",
        domain: "ultimate",
        analysis_type: "Ultimate Analysis",
        experiment: "EXP-ULT-1",
        parameter: "carbon",
        value: 45.0,
      }),
      // Excluded: Fermentation (Aim 2)
      makeRow({
        record_id: "F-1",
        domain: "fermentation",
        analysis_type: "Fermentation (Bioconversion)",
        experiment: "EXP-FERM-1",
        parameter: "ethanol",
        unit: "g/L",
        value: 22.0,
      }),
      // Excluded: Resource not in 7-resource allowlist
      makeRow({
        record_id: "R-1",
        resource_name: "rice straw",
        parameter: "moisture",
        value: 9.0,
      }),
      // Excluded: Provider jaguar
      makeRow({
        record_id: "J-1",
        provider: "jaguar",
        parameter: "moisture",
        value: 9.0,
      }),
      // Excluded: Experiment icp27kh
      makeRow({
        record_id: "E-1",
        domain: "icp",
        analysis_type: "ICP Elemental Analysis",
        experiment: "ICP27KH",
        parameter: "Ca",
        unit: "ppm",
        value: 500.0,
      }),
      // Excluded: qc_status fail & unknown
      makeRow({
        record_id: "Q-FAIL",
        qc_status: "fail",
        parameter: "moisture",
        value: 10.0,
      }),
      makeRow({
        record_id: "Q-UNK",
        qc_status: "unknown",
        parameter: "moisture",
        value: 10.0,
      }),
      // Excluded: ICP > 500,000 ppm & ICP non-ppm unit
      makeRow({
        record_id: "I-CAP",
        domain: "icp",
        analysis_type: "ICP Elemental Analysis",
        experiment: "EXP-ICP-1",
        parameter: "Na",
        unit: "ppm",
        value: 500001.0,
      }),
      makeRow({
        record_id: "I-UNIT",
        domain: "icp",
        analysis_type: "ICP Elemental Analysis",
        experiment: "EXP-ICP-1",
        parameter: "Mg",
        unit: "%",
        value: 1.2,
      }),
    ];

    const res = publicRelease.annotatePublicReleaseRows(
      rows,
      STAGE1_TEST_CONFIG,
    );
    const keptIds = rows
      .filter((r) => r.in_biocirv_public)
      .map((r) => r.record_id);
    assert.deepEqual(keptIds, [
      "P-1",
      "P-2",
      "P-3",
      "C-1",
      "C-2",
      "C-3",
      "I-1",
    ]);
    assert.equal(res.includedCount, 7);
    assert.deepEqual(res.byDomain, { proximate: 3, compositional: 3, icp: 1 });
  });

  it("enforces proximate [95, 105] and compositional [40, 105] sum constraints", () => {
    const rows = [
      // Proximate sum = 10 + 10 + 50 = 70 (< 95 -> drop entire panel)
      makeRow({
        record_id: "PB-1",
        experiment: "EXP-PROX-BAD",
        parameter: "moisture",
        value: 10.0,
      }),
      makeRow({
        record_id: "PB-2",
        experiment: "EXP-PROX-BAD",
        parameter: "ash",
        value: 10.0,
      }),
      makeRow({
        record_id: "PB-3",
        experiment: "EXP-PROX-BAD",
        parameter: "volatile solids",
        value: 50.0,
      }),
      // Compositional sum = 10 + 5 + 5 = 20 (< 40 -> drop entire panel)
      makeRow({
        record_id: "CB-1",
        domain: "compositional",
        experiment: "EXP-COMP-BAD",
        parameter: "glucan",
        value: 10.0,
      }),
      makeRow({
        record_id: "CB-2",
        domain: "compositional",
        experiment: "EXP-COMP-BAD",
        parameter: "xylan",
        value: 5.0,
      }),
      makeRow({
        record_id: "CB-3",
        domain: "compositional",
        experiment: "EXP-COMP-BAD",
        parameter: "lignin",
        value: 5.0,
      }),
    ];

    const res = publicRelease.annotatePublicReleaseRows(
      rows,
      STAGE1_TEST_CONFIG,
    );
    assert.equal(res.includedCount, 0);
  });

  it("enforces global RSD > 20%, ICP < 100 ppm trace floor exemption, and linked-parameter cascades", () => {
    const rows = [
      // 1. Proximate furnace cascade: ash has RSD > 20% -> drops ash & volatile solids, KEEPS moisture
      makeRow({
        record_id: "PF-M1",
        experiment: "EXP-PF",
        parameter: "moisture",
        value: 10.0,
      }),
      makeRow({
        record_id: "PF-M2",
        experiment: "EXP-PF",
        parameter: "moisture",
        value: 10.2,
      }),
      makeRow({
        record_id: "PF-A1",
        experiment: "EXP-PF",
        parameter: "ash",
        value: 5.0,
      }),
      makeRow({
        record_id: "PF-A2",
        experiment: "EXP-PF",
        parameter: "ash",
        value: 15.0,
      }),
      makeRow({
        record_id: "PF-V1",
        experiment: "EXP-PF",
        parameter: "volatile solids",
        value: 80.0,
      }),
      makeRow({
        record_id: "PF-V2",
        experiment: "EXP-PF",
        parameter: "volatile solids",
        value: 80.5,
      }),

      // 2. Proximate root cascade: moisture has RSD > 20% -> drops ALL proximate params
      makeRow({
        record_id: "PR-M1",
        experiment: "EXP-PR",
        prepared_sample_name: "AH-PS-02",
        parameter: "moisture",
        value: 5.0,
      }),
      makeRow({
        record_id: "PR-M2",
        experiment: "EXP-PR",
        prepared_sample_name: "AH-PS-02",
        parameter: "moisture",
        value: 15.0,
      }),
      makeRow({
        record_id: "PR-V1",
        experiment: "EXP-PR",
        prepared_sample_name: "AH-PS-02",
        parameter: "volatile solids",
        value: 90.0,
      }),

      // 3. Compositional linked pair cascade: glucose fails RSD -> drops glucan & glucose, KEEPS lignin
      makeRow({
        record_id: "CG-GLC1",
        domain: "compositional",
        experiment: "EXP-CG",
        parameter: "glucose",
        value: 10.0,
      }),
      makeRow({
        record_id: "CG-GLC2",
        domain: "compositional",
        experiment: "EXP-CG",
        parameter: "glucose",
        value: 40.0,
      }),
      makeRow({
        record_id: "CG-GLN1",
        domain: "compositional",
        experiment: "EXP-CG",
        parameter: "glucan",
        value: 30.0,
      }),
      makeRow({
        record_id: "CG-LIG1",
        domain: "compositional",
        experiment: "EXP-CG",
        parameter: "lignin",
        value: 25.0,
      }),

      // 4. ICP trace floor (< 100 ppm) exempt from RSD > 20%; high-abundance (> 100 ppm) NOT exempt
      makeRow({
        record_id: "ICP-TRACE-1",
        domain: "icp",
        experiment: "EXP-ICP-T",
        parameter: "Zn",
        unit: "ppm",
        value: 10.0,
      }),
      makeRow({
        record_id: "ICP-TRACE-2",
        domain: "icp",
        experiment: "EXP-ICP-T",
        parameter: "Zn",
        unit: "ppm",
        value: 30.0,
      }),
      makeRow({
        record_id: "ICP-HIGH-1",
        domain: "icp",
        experiment: "EXP-ICP-T",
        parameter: "K",
        unit: "ppm",
        value: 1000.0,
      }),
      makeRow({
        record_id: "ICP-HIGH-2",
        domain: "icp",
        experiment: "EXP-ICP-T",
        parameter: "K",
        unit: "ppm",
        value: 3000.0,
      }),
    ];

    publicRelease.annotatePublicReleaseRows(rows, STAGE1_TEST_CONFIG);
    const keptIds = rows
      .filter((r) => r.in_biocirv_public)
      .map((r) => r.record_id);
    assert.deepEqual(keptIds, [
      "PF-M1",
      "PF-M2",
      "CG-LIG1",
      "ICP-TRACE-1",
      "ICP-TRACE-2",
    ]);
  });

  it("scopes public_release metadata in collaborator slices without leaking unselected resources or internal experiments", () => {
    const baseBundle = {
      generated_utc: "2026-12-11T00:00:00Z",
      excluded_resources: ["sargassum"],
      excluded_providers: ["jaguar"],
      public_release: Object.assign({}, STAGE1_TEST_CONFIG),
      str_cols: [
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
      ],
      dicts: {
        resource_name: ["rice straw", "almond hulls"],
        analysis_type: ["Proximate Analysis"],
        prepared_sample: ["RS-PS-1", "AH-PS-1"],
        field_sample: ["RS-FS-1", "AH-FS-1"],
        provider: ["capstan"],
        prep_method: ["milled"],
        experiment: ["EXP-1"],
        analyst: ["a@lbl.gov"],
        qc_status: ["pass"],
        parameter: ["moisture"],
        unit: ["%"],
        note: [""],
      },
      rows: [
        ["RS-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 8.5, "2025-10-10"],
        ["AH-1", 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 10.2, "2025-10-10"],
      ],
      resources: [
        { id: 1, name: "rice straw" },
        { id: 2, name: "almond hulls" },
      ],
      field_samples: [],
      prepared_samples: [],
    };

    const sliced = sliceBundler.buildClientSideSlicedBundle(
      baseBundle,
      ["rice straw"],
      ["pass"],
      true,
    );
    const serialized = JSON.stringify(sliced).toLowerCase();
    assert.ok(!serialized.includes("almond hulls"));
    assert.ok(!serialized.includes("walnut shells"));
    assert.ok(!serialized.includes("icp27kh"));
    assert.ok(!serialized.includes("jaguar"));
    assert.deepEqual(sliced.excluded_providers, []);
    assert.deepEqual(sliced.public_release.allowed_resources, []);
    assert.deepEqual(sliced.public_release.excluded_experiments, []);

    // Also verify public_release_only in buildClientSideSlicedBundle keeps strictly Stage 1 rows
    const pubSliceBundle = {
      ...baseBundle,
      dicts: {
        ...baseBundle.dicts,
        parameter: ["moisture", "ash", "volatile solids"],
      },
      rows: [
        ["RS-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 8.5, "2025-10-10"],
        ["AH-1", 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 10.0, "2025-10-10"],
        ["AH-2", 1, 0, 1, 1, 0, 0, 0, 0, 0, 1, 0, 0, 1, 10.0, "2025-10-10"],
        ["AH-3", 1, 0, 1, 1, 0, 0, 0, 0, 0, 2, 0, 0, 1, 80.0, "2025-10-10"],
      ],
    };
    const pubOnlySliced = sliceBundler.buildClientSideSlicedBundle(
      pubSliceBundle,
      [],
      ["pass"],
      true,
      { public_release_only: true, parameters: ["moisture"] },
    );
    assert.deepEqual(
      pubOnlySliced.rows.map((r) => r[0]),
      ["AH-1"],
    );

    // Also verify buildClientSideSlicedBundle rejects ICP rows with empty raw_unit / unit
    const icpSliceBundle = {
      ...baseBundle,
      str_cols: [...baseBundle.str_cols, "raw_unit"],
      dicts: {
        ...baseBundle.dicts,
        analysis_type: ["ICP Elemental Analysis"],
        parameter: ["K", "Ca", "Mg"],
        unit: ["ppm", ""],
        raw_unit: ["ppm", ""],
      },
      rows: [
        [
          "ICP-VALID",
          1,
          0,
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
          1,
          900,
          "2025-10-10",
        ],
        [
          "ICP-EMPTY-BUNDLE-UNIT",
          1,
          0,
          1,
          1,
          0,
          0,
          0,
          0,
          0,
          1,
          1,
          0,
          1,
          1,
          800,
          "2025-10-10",
        ],
        [
          "ICP-CANON-DISPLAY-EMPTY-RAW",
          1,
          0,
          1,
          1,
          0,
          0,
          0,
          0,
          0,
          2,
          0,
          0,
          1,
          1,
          700,
          "2025-10-10",
        ],
      ],
    };
    const icpPubSliced = sliceBundler.buildClientSideSlicedBundle(
      icpSliceBundle,
      [],
      ["pass"],
      true,
      { public_release_only: true },
    );
    assert.deepEqual(
      icpPubSliced.rows.map((r) => r[0]),
      ["ICP-VALID"],
    );
  });

  it("aligns slice_export_modal default resources and public_release_only with #slice-apply-active-filters", () => {
    const sliceExportModal = require("../../analysis/dashboards/static/js/components/slice_export_modal.js");
    const els = {};
    function makeEl(id, extra = {}) {
      const listeners = {};
      const classSet = new Set();
      const el = Object.assign(
        {
          id,
          value: "",
          checked: false,
          textContent: "",
          innerHTML: "",
          style: {},
          classList: {
            add: (...c) => c.forEach((x) => classSet.add(x)),
            remove: (...c) => c.forEach((x) => classSet.delete(x)),
            contains: (c) => classSet.has(c),
          },
          addEventListener(evt, fn) {
            if (!listeners[evt]) listeners[evt] = [];
            listeners[evt].push(fn);
          },
          dispatch(evt) {
            (listeners[evt] || []).forEach((fn) => fn({ target: el }));
          },
          querySelectorAll() {
            return [];
          },
        },
        extra,
      );
      els[id] = el;
      return el;
    }

    makeEl("modal-export-slice");
    makeEl("btn-open-slice-modal");
    makeEl("filter-status", { value: "biocirv_public" });
    const applyCb = makeEl("slice-apply-active-filters", { checked: true });
    const resHidden = makeEl("slice-modal-resource");
    makeEl("slice-modal-resources-list");
    makeEl("slice-selected-res-badge");
    const summaryEl = makeEl("slice-active-filters-summary");
    const previewEl = makeEl("slice-preview-count");
    makeEl("slice-qc-pass", { checked: true });
    makeEl("slice-qc-fail", { checked: false });
    makeEl("slice-qc-unscored", { checked: false });
    makeEl("slice-page-char", { checked: true });
    makeEl("slice-page-explorer", { checked: true });
    makeEl("slice-page-qc", { checked: false });

    const payload = {
      generated_utc: "2026-12-11T00:00:00Z",
      excluded_resources: [],
      excluded_providers: [],
      public_release: Object.assign({}, STAGE1_TEST_CONFIG),
      str_cols: [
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
      ],
      dicts: {
        resource_name: ["rice straw", "almond hulls"],
        analysis_type: ["Proximate Analysis"],
        prepared_sample: ["RS-PS-1", "AH-PS-1"],
        field_sample: ["RS-FS-1", "AH-FS-1"],
        provider: ["capstan"],
        prep_method: ["milled"],
        experiment: ["EXP-1"],
        analyst: ["a@lbl.gov"],
        qc_status: ["pass"],
        parameter: ["moisture", "ash", "volatile solids"],
        unit: ["%"],
        note: [""],
      },
      rows: [
        ["RS-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 10.0, "2025-10-10"],
        ["AH-1", 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 10.0, "2025-10-10"],
        ["AH-2", 1, 0, 1, 1, 0, 0, 0, 0, 0, 1, 0, 0, 1, 10.0, "2025-10-10"],
        ["AH-3", 1, 0, 1, 1, 0, 0, 0, 0, 0, 2, 0, 0, 1, 80.0, "2025-10-10"],
      ],
      resources: [
        { id: 1, name: "rice straw" },
        { id: 2, name: "almond hulls" },
      ],
      field_samples: [],
      prepared_samples: [],
    };

    const prevDoc = globalThis.document;
    const prevWin = globalThis.window;
    const prevRawData = globalThis.RAW_DATA;
    try {
      globalThis.document = {
        getElementById: (id) => els[id] || null,
      };
      globalThis.window = globalThis;
      globalThis.RAW_DATA = payload;

      sliceExportModal.initSliceAndBugModals("Page 3 — Explorer", {
        payload,
      });
      sliceExportModal.openSliceExportModal();

      assert.equal(resHidden.value, "almond hulls");
      assert.match(summaryEl.textContent, /Release: BioCirV Public/);
      assert.match(previewEl.textContent, /3 observation\(s\)/);

      // Unchecking "Apply my current active page filters" aligns both default resources and public_release_only
      applyCb.checked = false;
      applyCb.dispatch("change");
      assert.equal(resHidden.value, "almond hulls,rice straw");
      assert.ok(!summaryEl.textContent.includes("Release: BioCirV Public"));
      assert.match(previewEl.textContent, /4 observation\(s\)/);

      // Re-checking restores Stage 1 resource narrowing and public_release_only
      applyCb.checked = true;
      applyCb.dispatch("change");
      assert.equal(resHidden.value, "almond hulls");
      assert.match(summaryEl.textContent, /Release: BioCirV Public/);
      assert.match(previewEl.textContent, /3 observation\(s\)/);
    } finally {
      globalThis.document = prevDoc;
      globalThis.window = prevWin;
      globalThis.RAW_DATA = prevRawData;
    }
  });

  it("refreshes biocirv_public annotations before applyFilters in live_qc_overlay and honors raw_unit", () => {
    const overlay = require("../../analysis/dashboards/static/js/components/live_qc_overlay.js");
    const rows = [
      {
        record_id: "P1",
        domain: "proximate",
        resource_name: "almond hulls",
        prepared_sample: "PS-1",
        experiment: "E-1",
        provider: "capstan",
        parameter: "moisture",
        unit: "%",
        raw_unit: "%",
        value: 10,
        qc_status: "pass",
        qc_pass: "pass",
      },
      {
        record_id: "P2",
        domain: "proximate",
        resource_name: "almond hulls",
        prepared_sample: "PS-1",
        experiment: "E-1",
        provider: "capstan",
        parameter: "ash",
        unit: "%",
        raw_unit: "%",
        value: 10,
        qc_status: "pass",
        qc_pass: "pass",
      },
      {
        record_id: "P3",
        domain: "proximate",
        resource_name: "almond hulls",
        prepared_sample: "PS-1",
        experiment: "E-1",
        provider: "capstan",
        parameter: "volatile solids",
        unit: "%",
        raw_unit: "%",
        value: 80,
        qc_status: "pass",
        qc_pass: "pass",
      },
      {
        record_id: "ICP-EMPTY-UNIT",
        domain: "icp",
        resource_name: "almond hulls",
        prepared_sample: "PS-1",
        experiment: "E-ICP",
        provider: "capstan",
        parameter: "K",
        unit: "ppm",
        raw_unit: "",
        value: 1200,
        qc_status: "pass",
        qc_pass: "pass",
      },
      {
        record_id: "ICP-UNDEF-RAW-UNIT",
        domain: "icp",
        resource_name: "almond hulls",
        prepared_sample: "PS-1",
        experiment: "E-ICP2",
        provider: "capstan",
        parameter: "Ca",
        unit: "ppm",
        raw_unit: undefined ?? "",
        value: 900,
        qc_status: "pass",
        qc_pass: "pass",
      },
    ];
    publicRelease.annotatePublicReleaseRows(rows, STAGE1_TEST_CONFIG);
    assert.deepEqual(
      rows.filter((r) => r.in_biocirv_public).map((r) => r.record_id),
      ["P1", "P2", "P3"],
    );

    let renderedPublicIds = null;
    let refreshCallCount = 0;
    const prevAllRows = globalThis.ALL_ROWS;
    const prevApplyFilters = globalThis.applyFilters;
    const prevRefresh = globalThis.refreshPublicReleaseAnnotations;
    const prevWindow = globalThis.window;
    try {
      globalThis.window = globalThis;
      globalThis.ALL_ROWS = rows;
      globalThis.refreshPublicReleaseAnnotations = () => {
        refreshCallCount += 1;
        publicRelease.annotatePublicReleaseRows(rows, STAGE1_TEST_CONFIG);
      };
      let shouldThrowInApplyFilters = true;
      globalThis.applyFilters = () => {
        renderedPublicIds = rows
          .filter((r) => r.in_biocirv_public)
          .map((r) => r.record_id);
        if (shouldThrowInApplyFilters) {
          throw new Error("simulated render error");
        }
      };
      overlay.applyLiveQcDecisionsOverlay([
        {
          record_id: "P1",
          decision_status: "reject_fail",
          new_qc_pass: "fail",
          updated_at: "2026-12-11T00:00:00Z",
        },
      ]);
      assert.deepEqual(renderedPublicIds, []);
      assert.equal(refreshCallCount, 1);
      assert.equal("_biocirvRefreshedPubRelInOverlay" in globalThis, false);

      // Even after applyFilters threw on pass 1, pass 2 still refreshes annotations cleanly
      shouldThrowInApplyFilters = false;
      overlay.applyLiveQcDecisionsOverlay([
        {
          record_id: "P1",
          decision_status: "approve_pass",
          new_qc_pass: "pass",
          updated_at: "2026-12-11T00:01:00Z",
        },
      ]);
      assert.deepEqual(renderedPublicIds, ["P1", "P2", "P3"]);
      assert.equal(refreshCallCount, 2);
    } finally {
      globalThis.ALL_ROWS = prevAllRows;
      globalThis.applyFilters = prevApplyFilters;
      globalThis.refreshPublicReleaseAnnotations = prevRefresh;
      globalThis.window = prevWindow;
    }
  });
});
