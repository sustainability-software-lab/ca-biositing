"use strict";

const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const domainDefs = require("../../analysis/dashboards/static/js/core/domain_defs.js");
const qcClientMod = require("../../analysis/dashboards/static/js/core/qc_client.js");
const bugModalMod = require("../../analysis/dashboards/static/js/components/bug_report_modal.js");
const submitFindingMod = require("../../analysis/dashboards/static/js/components/submit_finding_modal.js");
const liveQcOverlayMod = require("../../analysis/dashboards/static/js/components/live_qc_overlay.js");

const STATIC_JS_ROOT = path.resolve(
  __dirname,
  "../../analysis/dashboards/static/js",
);

const CORE_JS_ORDER = [
  "core/bundle_loader.js",
  "core/domain_defs.js",
  "core/date_and_filters.js",
  "core/replicate_keys.js",
  "core/public_release_filter.js",
  "core/qc_client.js",
  "core/slice_bundler.js",
  "components/live_qc_overlay.js",
  "components/bug_report_modal.js",
  "components/slice_export_modal.js",
  "components/submit_finding_modal.js",
  "components/show_me_popover.js",
];

function createMemoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    getItem(k) {
      return map.has(k) ? map.get(k) : null;
    },
    setItem(k, v) {
      map.set(k, String(v));
    },
    removeItem(k) {
      map.delete(k);
    },
  };
}

function makeMockElement(id, initialHidden = false) {
  const classSet = new Set(initialHidden ? ["hidden"] : []);
  const listeners = {};
  return {
    id,
    value: "",
    textContent: "",
    innerHTML: "",
    className: initialHidden ? "hidden" : "",
    style: {},
    listeners,
    classList: {
      add(...cls) {
        cls.forEach((c) => classSet.add(c));
      },
      remove(...cls) {
        cls.forEach((c) => classSet.delete(c));
      },
      contains(c) {
        return classSet.has(c);
      },
      toggle(c, force) {
        const next = force !== undefined ? Boolean(force) : !classSet.has(c);
        if (next) classSet.add(c);
        else classSet.delete(c);
        return next;
      },
    },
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

describe("BioCirV qc_client, route bug fixes, and standalone bug_report_modal (#536)", () => {
  const origFetch = globalThis.fetch;
  const origDoc = globalThis.document;
  const origOpen = globalThis.open;
  const origLoc = globalThis.location;
  let hadOwnStorage = false;
  let savedStorageDesc = null;

  beforeEach(() => {
    savedStorageDesc = Object.getOwnPropertyDescriptor(
      globalThis,
      "localStorage",
    );
    hadOwnStorage = Boolean(savedStorageDesc);
    Object.defineProperty(globalThis, "localStorage", {
      value: createMemoryStorage(),
      configurable: true,
      writable: true,
    });
    delete globalThis.__BIOCIRV_SESSION_ANALYST_EMAIL__;
    delete globalThis.upsertDecisionEntry;
    delete globalThis.__BIOCIRV_DATA__;
  });

  afterEach(() => {
    globalThis.fetch = origFetch;
    if (origDoc === undefined) delete globalThis.document;
    else globalThis.document = origDoc;
    if (origOpen === undefined) delete globalThis.open;
    else globalThis.open = origOpen;
    if (origLoc === undefined) delete globalThis.location;
    else globalThis.location = origLoc;
    if (hadOwnStorage && savedStorageDesc) {
      Object.defineProperty(globalThis, "localStorage", savedStorageDesc);
    } else {
      delete globalThis.localStorage;
    }
    delete globalThis.__BIOCIRV_SESSION_ANALYST_EMAIL__;
    delete globalThis.upsertDecisionEntry;
    delete globalThis.__BIOCIRV_DATA__;
  });

  it("builds GitHub bug issue URLs targeting sustainability-software-lab/ca-biositing", () => {
    const url = domainDefs.buildGitHubBugIssueUrl({
      title: "Dixon Q badge clipping",
      category: "UI / Chart Rendering Bug",
      description: "Wraps at 1280px",
      expectedBehavior: "Stays inline",
      page: "Page 2 — Statistical Snapshot",
      resource: "rice straw",
      domainTab: "proximate",
      qcFilter: "qc_pass",
      queryString: "?resource=rice+straw",
      reporterEmail: "reviewer@lbl.gov",
    });

    assert.ok(
      url.startsWith(
        "https://github.com/sustainability-software-lab/ca-biositing/issues/new?",
      ),
    );
    assert.ok(!url.includes("uw-ssec/ca-biositing"));
    const parsed = new URL(url);
    assert.equal(parsed.searchParams.get("title"), "Dixon Q badge clipping");
    assert.equal(parsed.searchParams.get("labels"), "bug,dashboard-qc");
    const body = parsed.searchParams.get("body");
    assert.ok(body.includes("Page 2 — Statistical Snapshot"));
    assert.ok(body.includes("`rice straw`"));
    assert.ok(body.includes("`reviewer@lbl.gov`"));
  });

  it("concatenated shared core JS uses /v1/qc/auth/config and contains zero missing routes or setInterval", () => {
    const concatenated = CORE_JS_ORDER.map((rel) =>
      fs.readFileSync(path.join(STATIC_JS_ROOT, rel), "utf8"),
    ).join("\n");

    assert.ok(concatenated.includes("/v1/qc/auth/config"));
    assert.ok(!concatenated.includes("/v1/qc/auth-config"));
    assert.ok(!concatenated.includes("/v1/qc/decisions/approve"));
    assert.ok(
      concatenated.includes("sustainability-software-lab/ca-biositing"),
    );
    assert.ok(!concatenated.includes("uw-ssec/ca-biositing"));
    assert.ok(!concatenated.includes("setInterval("));
  });

  it("handles analyst identity, placeholder rejection, POST /v1/qc/decisions approval, and offline fallback", async () => {
    const {
      BioCirvQcClient,
      isPlaceholderAnalystEmail,
      getDefaultAssigneeEmail,
    } = qcClientMod;

    assert.equal(isPlaceholderAnalystEmail(""), true);
    assert.equal(isPlaceholderAnalystEmail("analyst@lbl.gov"), true);
    assert.equal(isPlaceholderAnalystEmail("local.analyst@lbl.gov"), true);
    assert.equal(isPlaceholderAnalystEmail("real.scientist@lbl.gov"), false);

    BioCirvQcClient.setAnalystIdentity({
      email: "Real.Scientist@lbl.gov",
      name: "Real Scientist",
      apiBase: "http://localhost:8000/",
    });
    assert.equal(
      getDefaultAssigneeEmail("local.analyst@lbl.gov"),
      "real.scientist@lbl.gov",
    );
    assert.equal(
      getDefaultAssigneeEmail("pi.override@lbl.gov"),
      "pi.override@lbl.gov",
    );

    // 1. Live API approval must call POST /v1/qc/decisions (never /v1/qc/decisions/approve)
    const requests = [];
    globalThis.fetch = async (url, opts) => {
      requests.push({
        url: String(url),
        method: opts.method,
        body: JSON.parse(opts.body),
      });
      return {
        ok: true,
        status: 200,
        async json() {
          return {
            status: "ok",
            decision: {
              id: 42,
              record_table: "proximate_record",
              record_id: "REC-101",
              decision_status: "resolved",
              new_qc_pass: "fail",
            },
          };
        },
      };
    };

    const approveRes = await BioCirvQcClient.approveDecisions([
      {
        key: "grp::rice straw::rs-01::proximate::ash::milled::e1",
        scope: "replicate_group",
        resource_name: "rice straw",
        analysis_type: "Proximate Analysis",
        parameter: "Ash",
        record_id: "REC-101",
        record_ids: "REC-101|REC-102",
        decision: "exclude_qc_fail",
        note: "Confirmed crucible spill",
      },
    ]);

    assert.equal(approveRes.ok, true);
    assert.equal(approveRes.source, "api");
    assert.equal(requests.length, 1);
    assert.equal(requests[0].url, "http://localhost:8000/v1/qc/decisions");
    assert.equal(requests[0].method, "POST");
    assert.equal(requests[0].body.record_table, "proximate_record");
    assert.equal(requests[0].body.record_id, "REC-101");
    assert.deepEqual(requests[0].body.record_ids, ["REC-101", "REC-102"]);
    assert.equal(requests[0].body.new_qc_pass, "fail");
    assert.equal(requests[0].body.decision_action, "reject_fail");
    assert.equal(approveRes.data.decisions[0].id, 42);

    // 2. Offline fallback when API is unreachable
    globalThis.fetch = async () => {
      throw new Error("offline");
    };
    const offlineFinding = await BioCirvQcClient.submitFinding({
      resource_name: "rice straw",
      analysis_type: "Ultimate Analysis",
      parameter_name: "Carbon",
      record_id: "REC-205",
      audit_note: "Offline review flag",
    });
    assert.equal(offlineFinding.ok, true);
    assert.equal(offlineFinding.source, "local");
    assert.equal(offlineFinding.decision.record_table, "ultimate_record");
    assert.equal(
      offlineFinding.decision.submitted_by_email,
      "real.scientist@lbl.gov",
    );
    assert.ok(BioCirvQcClient.getLocalDecisions().length >= 2);
  });

  it("initializes standalone #modal-report-bug cleanly when #modal-export-slice is absent (Issue #536)", async () => {
    const elements = {
      "btn-open-bug-modal": makeMockElement("btn-open-bug-modal"),
      "modal-report-bug": makeMockElement("modal-report-bug", true),
      "btn-close-bug-modal": makeMockElement("btn-close-bug-modal"),
      "btn-cancel-bug-modal": makeMockElement("btn-cancel-bug-modal"),
      "btn-submit-github-api": makeMockElement("btn-submit-github-api"),
      "btn-submit-github-url": makeMockElement("btn-submit-github-url"),
      "bug-modal-title": makeMockElement("bug-modal-title"),
      "bug-modal-category": makeMockElement("bug-modal-category"),
      "bug-modal-desc": makeMockElement("bug-modal-desc"),
      "bug-modal-expected": makeMockElement("bug-modal-expected"),
      "bug-modal-diagnostics": makeMockElement("bug-modal-diagnostics"),
      "bug-modal-status": makeMockElement("bug-modal-status", true),
    };
    const docListeners = {};
    const mockDoc = {
      title: "Product 5 — DB Drift",
      readyState: "complete",
      getElementById(id) {
        // Explicitly return null for #modal-export-slice to test slice-less pages!
        return Object.prototype.hasOwnProperty.call(elements, id)
          ? elements[id]
          : null;
      },
      addEventListener(evt, fn) {
        if (!docListeners[evt]) docListeners[evt] = [];
        docListeners[evt].push(fn);
      },
    };
    const openedUrls = [];
    globalThis.document = mockDoc;
    globalThis.location = {
      protocol: "http:",
      origin: "http://localhost:8000",
      search: "?env=staging",
    };
    globalThis.open = (url) => {
      openedUrls.push(url);
    };

    bugModalMod.initBugReportModal("Product 5 — DB Environment Drift");
    await elements["btn-open-bug-modal"].click();

    assert.equal(
      elements["modal-report-bug"].classList.contains("hidden"),
      false,
    );
    assert.ok(
      elements["bug-modal-diagnostics"].textContent.includes(
        "Product 5 — DB Environment Drift",
      ),
    );
    assert.ok(
      elements["bug-modal-diagnostics"].textContent.includes("?env=staging"),
    );

    // Escape key closes modal
    for (const fn of docListeners.keydown || []) {
      fn({ key: "Escape" });
    }
    assert.equal(
      elements["modal-report-bug"].classList.contains("hidden"),
      true,
    );

    // Re-open and submit via /v1/qc/github-issue
    await elements["btn-open-bug-modal"].click();
    globalThis.fetch = async (url) => {
      assert.ok(String(url).endsWith("/v1/qc/github-issue"));
      return {
        ok: true,
        status: 200,
        async json() {
          return {
            status: "ok",
            persisted: true,
            decision_id: 77,
            created_via_api: false,
            issue_url:
              "https://github.com/sustainability-software-lab/ca-biositing/issues/new?title=bug",
          };
        },
      };
    };
    await elements["btn-submit-github-api"].click();
    assert.equal(openedUrls.length, 0);
    assert.ok(
      elements["bug-modal-status"].innerHTML.includes(
        "PostgreSQL QC Ledger (ID #77)",
      ),
    );

    // Direct URL submit opens sustainability-software-lab/ca-biositing and closes modal
    await elements["btn-submit-github-url"].click();
    assert.equal(
      elements["modal-report-bug"].classList.contains("hidden"),
      true,
    );
    assert.equal(openedUrls.length, 1);
    assert.ok(
      openedUrls[0].startsWith(
        "https://github.com/sustainability-software-lab/ca-biositing/issues/new?",
      ),
    );
  });

  it("sanitizes server decision IDs (1..2147483647), prevents offline ID clobbering/promotion, and guards assignTask/revertDecision paths", async () => {
    const {
      BioCirvQcClient,
      normalizeServerDecisionId,
      PAGE2_DECISIONS_STORAGE_KEY,
    } = qcClientMod;

    // 1. Exact 32-bit PostgreSQL INTEGER bounds
    assert.equal(normalizeServerDecisionId(1), 1);
    assert.equal(normalizeServerDecisionId(42), 42);
    assert.equal(normalizeServerDecisionId("42"), 42);
    assert.equal(normalizeServerDecisionId(" 2147483647 "), 2147483647);
    assert.equal(normalizeServerDecisionId(2147483648), null);
    assert.equal(normalizeServerDecisionId(1796684605076), null);
    assert.equal(normalizeServerDecisionId(0), null);
    assert.equal(normalizeServerDecisionId(-7), null);
    assert.equal(normalizeServerDecisionId(3.14), null);
    assert.equal(normalizeServerDecisionId("QC-0001"), null);
    assert.equal(normalizeServerDecisionId("local::1796684605076"), null);
    assert.equal(normalizeServerDecisionId(""), null);
    assert.equal(normalizeServerDecisionId("   "), null);
    assert.equal(normalizeServerDecisionId(null), null);
    assert.equal(normalizeServerDecisionId(undefined), null);
    assert.equal(normalizeServerDecisionId(true), null);
    assert.equal(normalizeServerDecisionId({}), null);

    BioCirvQcClient.setAnalystIdentity({
      email: "reviewer@lbl.gov",
      name: "Reviewer",
      apiBase: "http://localhost:8000",
    });

    // 2. Offline submitFinding + upsertLocalDecision must keep a non-null numeric local id
    //    AND must NEVER promote offline 13-digit IDs into Page 2 api_decision_id
    globalThis.fetch = async () => {
      throw new Error("offline");
    };
    const offlineRes = await BioCirvQcClient.submitFinding({
      id: "QC-0001",
      resource_name: "rice straw",
      analysis_type: "Proximate Analysis",
      parameter_name: "Ash",
      record_id: "REC-501",
      audit_note: "Offline local-only finding",
    });
    assert.equal(offlineRes.ok, true);
    assert.equal(offlineRes.source, "local");
    assert.equal(typeof offlineRes.decision.id, "number");
    assert.ok(offlineRes.decision.id > 0);

    const savedList = BioCirvQcClient.upsertLocalDecision({
      id: null,
      sync_status: "local_only",
      decision_key: "QC-0001",
      record_table: "proximate_record",
      record_id: "REC-502",
      resource_name: "rice straw",
      parameter_name: "Moisture",
    });
    const savedNullId = savedList.find((d) => d.record_id === "REC-502");
    assert.ok(savedNullId);
    assert.equal(typeof savedNullId.id, "number");
    assert.ok(savedNullId.id > 0);

    const page2Store = JSON.parse(
      globalThis.localStorage.getItem(PAGE2_DECISIONS_STORAGE_KEY) || "{}",
    );
    for (const entry of Object.values(page2Store)) {
      assert.equal(
        entry.api_decision_id,
        null,
        "Offline decisions must never promote local IDs into api_decision_id",
      );
    }

    // 3. assignTask and revertDecision must NOT hit FastAPI for string or 13-digit offline IDs,
    //    but MUST hit FastAPI for valid 32-bit server IDs
    let httpCalls = [];
    globalThis.fetch = async (url, opts) => {
      httpCalls.push({
        url: String(url),
        method: opts.method,
        body: opts.body ? JSON.parse(opts.body) : null,
      });
      return {
        ok: true,
        status: 200,
        async json() {
          return {
            status: "ok",
            decision: {
              id: 42,
              record_table: "proximate_record",
              record_id: "REC-501",
            },
            decisions: [{ id: 42 }],
          };
        },
      };
    };

    const localAssign1 = await BioCirvQcClient.assignTask(
      "QC-0001",
      "lead@lbl.gov",
      "Local string key",
    );
    const localRevert1 = await BioCirvQcClient.revertDecision(
      "QC-0001",
      "Undo local string key",
    );
    const localAssign2 = await BioCirvQcClient.assignTask(
      offlineRes.decision.id,
      "lead@lbl.gov",
      "Local 13-digit timestamp id",
    );
    const localRevert2 = await BioCirvQcClient.revertDecision(
      offlineRes.decision.id,
      "Undo 13-digit timestamp id",
    );
    assert.equal(localAssign1.source, "local");
    assert.equal(localRevert1.source, "local");
    assert.equal(localAssign2.source, "local");
    assert.equal(localRevert2.source, "local");
    assert.equal(httpCalls.length, 0);

    await BioCirvQcClient.assignTask(42, "lead@lbl.gov", "Valid server id");
    await BioCirvQcClient.revertDecision(42, "Valid server revert");
    assert.equal(httpCalls.length, 2);
    assert.equal(
      httpCalls[0].url,
      "http://localhost:8000/v1/qc/decisions/42/assign",
    );
    assert.equal(httpCalls[0].method, "PATCH");
    assert.equal(
      httpCalls[1].url,
      "http://localhost:8000/v1/qc/decisions/42/revert",
    );
    assert.equal(httpCalls[1].method, "POST");

    // 4. submitDecision, assignBatch, and approveDecisions sanitize non-server IDs to null in POST bodies
    httpCalls = [];
    await BioCirvQcClient.submitDecision({
      id: "QC-0001",
      decision_id: 1796684605076,
      resource_name: "rice straw",
      analysis_type: "Proximate Analysis",
      parameter_name: "Ash",
      record_id: "REC-601",
    });
    await BioCirvQcClient.assignBatch(
      [
        {
          id: 1796684605076,
          decision_id: "QC-0002",
          resource_name: "rice straw",
          analysis_type: "Proximate Analysis",
          parameter_name: "Ash",
          record_id: "REC-602",
        },
        {
          api_decision_id: 42,
          resource_name: "rice straw",
          analysis_type: "Proximate Analysis",
          parameter_name: "Ash",
          record_id: "REC-603",
        },
      ],
      "lead@lbl.gov",
      "Batch check",
    );
    await BioCirvQcClient.approveDecisions([
      {
        id: 55,
        sync_status: "local_only",
        resource_name: "rice straw",
        analysis_type: "Proximate Analysis",
        parameter: "Ash",
        record_id: "REC-604",
        decision: "keep",
      },
    ]);

    assert.equal(httpCalls.length, 3);
    assert.equal(httpCalls[0].body.id, null);
    assert.equal(httpCalls[0].body.decision_id, null);
    assert.equal(httpCalls[1].body.items[0].decision_id, null);
    assert.equal(httpCalls[1].body.items[1].decision_id, 42);
    assert.equal(httpCalls[2].body.id, null);
    assert.equal(httpCalls[2].body.decision_id, null);
  });

  it("preserves provisional and in_review decisions in approveDecisions without corrupting them into reject_fail", async () => {
    const { BioCirvQcClient } = qcClientMod;
    BioCirvQcClient.setAnalystIdentity({
      email: "reviewer@lbl.gov",
      name: "Reviewer",
      apiBase: "http://localhost:8000",
    });

    const postedBodies = [];
    globalThis.fetch = async (_url, opts) => {
      const body = JSON.parse(opts.body);
      postedBodies.push(body);
      return {
        ok: true,
        status: 200,
        async json() {
          return {
            status: "ok",
            decision: {
              id: postedBodies.length,
              record_table: body.record_table,
              record_id: body.record_id,
              decision_action: body.decision_action,
              decision_status: body.decision_status,
              new_qc_pass: body.new_qc_pass,
            },
          };
        },
      };
    };

    const res = await BioCirvQcClient.approveDecisions([
      {
        resource_name: "rice straw",
        analysis_type: "Proximate Analysis",
        parameter: "Ash",
        record_id: "REC-PROV-1",
        decision: "provisional",
      },
      {
        resource_name: "rice straw",
        analysis_type: "Proximate Analysis",
        parameter: "Ash",
        record_id: "REC-PROV-2",
        decision: "pending",
        new_qc_status: "approve_provisional",
      },
      {
        resource_name: "rice straw",
        analysis_type: "Ultimate Analysis",
        parameter: "Carbon",
        record_id: "REC-REV-1",
        decision: "in_review",
      },
      {
        resource_name: "rice straw",
        analysis_type: "Ultimate Analysis",
        parameter: "Carbon",
        record_id: "REC-REV-2",
        decision: "pending",
        decision_action: "defer",
      },
    ]);

    assert.equal(res.ok, true);
    assert.equal(res.source, "api");
    assert.equal(postedBodies.length, 4);

    assert.equal(postedBodies[0].decision_action, "provisional");
    assert.equal(postedBodies[0].decision_status, "resolved");
    assert.equal(postedBodies[0].new_qc_pass, "provisional");

    assert.equal(postedBodies[1].decision_action, "provisional");
    assert.equal(postedBodies[1].decision_status, "resolved");
    assert.equal(postedBodies[1].new_qc_pass, "provisional");

    assert.equal(postedBodies[2].decision_action, "in_review");
    assert.equal(postedBodies[2].decision_status, "in_review");
    assert.equal(postedBodies[2].new_qc_pass, "in_review");

    assert.equal(postedBodies[3].decision_action, "in_review");
    assert.equal(postedBodies[3].decision_status, "in_review");
    assert.equal(postedBodies[3].new_qc_pass, "in_review");
  });

  it("submit_finding_modal only passes verified 32-bit server api_decision_id to upsertDecisionEntry", async () => {
    qcClientMod.BioCirvQcClient.setAnalystIdentity({
      email: "reviewer@lbl.gov",
      name: "Reviewer",
      apiBase: "http://localhost:8000",
    });

    const elements = {
      "modal-submit-finding": makeMockElement("modal-submit-finding", true),
      "btn-confirm-submit-finding": makeMockElement(
        "btn-confirm-submit-finding",
      ),
      "finding-modal-resource": Object.assign(
        makeMockElement("finding-modal-resource"),
        { value: "rice straw" },
      ),
      "finding-modal-scope": Object.assign(
        makeMockElement("finding-modal-scope"),
        { value: "single" },
      ),
      "finding-modal-domain": Object.assign(
        makeMockElement("finding-modal-domain"),
        { value: "proximate" },
      ),
      "finding-modal-parameter": Object.assign(
        makeMockElement("finding-modal-parameter"),
        { value: "Ash" },
      ),
      "finding-modal-record-id": Object.assign(
        makeMockElement("finding-modal-record-id"),
        { value: "REC-701" },
      ),
      "finding-modal-qc-status": Object.assign(
        makeMockElement("finding-modal-qc-status"),
        { value: "provisional" },
      ),
      "finding-modal-note": Object.assign(
        makeMockElement("finding-modal-note"),
        { value: "Verify crucible weight" },
      ),
      "finding-modal-status": makeMockElement("finding-modal-status", true),
    };

    globalThis.document = {
      readyState: "complete",
      getElementById(id) {
        return Object.prototype.hasOwnProperty.call(elements, id)
          ? elements[id]
          : null;
      },
      querySelectorAll() {
        return [];
      },
      addEventListener() {},
    };

    const upsertedEntries = [];
    globalThis.upsertDecisionEntry = (key, payload, meta) => {
      upsertedEntries.push({ key, payload, meta });
    };

    submitFindingMod.initSubmitFindingModal(["rice straw"]);

    // 1. Offline fallback produces a 13-digit Date.now() local id -> api_decision_id must be undefined
    globalThis.fetch = async () => {
      throw new Error("offline");
    };
    await elements["btn-confirm-submit-finding"].click();
    assert.equal(upsertedEntries.length, 1);
    assert.equal(upsertedEntries[0].key, "rec::REC-701");
    assert.equal(upsertedEntries[0].payload.api_decision_id, undefined);

    // 2. Live API response with valid 32-bit server id -> api_decision_id is 88
    globalThis.fetch = async () => ({
      ok: true,
      status: 200,
      async json() {
        return {
          status: "ok",
          decision: {
            id: 88,
            record_table: "proximate_record",
            record_id: "REC-701",
          },
        };
      },
    });
    await elements["btn-confirm-submit-finding"].click();
    assert.equal(upsertedEntries.length, 2);
    assert.equal(upsertedEntries[1].payload.api_decision_id, 88);
  });

  it("patches dictionary-encoded window.__BIOCIRV_DATA__.rows at qc_status dict index without corrupting row[15]/row[16]", () => {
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
      "pt_method",
      "eh_method",
      "well_or_block",
      "strain",
      "vessel",
    ];
    const qcColPos = strCols.indexOf("qc_status") + 1; // index 9
    assert.equal(qcColPos, 9);

    // Row 0 has numeric record_id "2" (row[0] = "2"), row[15] = well_or_block idx 0, row[16] = strain idx 1
    // Row 1 has record_id "REC-999" and analysis_type dict idx 2 at row[2] (which used to false-match record_id "2"!)
    const dictBundle = {
      str_cols: strCols,
      dicts: {
        resource_name: ["rice straw"],
        analysis_type: [
          "Proximate Analysis",
          "Ultimate Analysis",
          "Fermentation",
        ],
        qc_status: ["pass"], // Initially lacks "fail" — overlay must append "fail" dynamically!
        well_or_block: ["A1"],
        strain: ["none", "S. cerevisiae"],
      },
      rows: [
        [
          "2",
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
          0,
          1,
          0,
          1,
          14.2,
          "2025-10-10",
          null,
        ],
        [
          "REC-999",
          0,
          2,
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
          0,
          1,
          31.7,
          "2025-10-10",
          48,
        ],
      ],
    };
    globalThis.__BIOCIRV_DATA__ = dictBundle;

    const stats = liveQcOverlayMod.applyLiveQcDecisionsOverlay([
      {
        record_id: "2",
        new_qc_pass: "fail",
        decision_status: "reject_fail",
      },
    ]);

    assert.equal(stats.overlaidCount, 1);
    assert.equal(stats.failCount, 1);
    assert.deepEqual(dictBundle.dicts.qc_status, ["pass", "fail"]);
    // Row 0 ("2"): qcColPos updated to dict index 1 ("fail"), and row[15]/row[16] untouched!
    assert.equal(dictBundle.rows[0][qcColPos], 1);
    assert.equal(dictBundle.rows[0][15], 0);
    assert.equal(dictBundle.rows[0][16], 1);
    // Row 1 ("REC-999" with row[2] === 2): completely untouched!
    assert.equal(dictBundle.rows[1][qcColPos], 0);
    assert.equal(dictBundle.rows[1][15], 0);
    assert.equal(dictBundle.rows[1][16], 1);

    // Also verify object-row patching remains intact
    globalThis.__BIOCIRV_DATA__ = {
      rows: [
        {
          record_id: "OBJ-42",
          qc_status: "pass",
          qc_pass: "pass",
          portal_compliant: true,
          resource_portal_excluded: false,
        },
      ],
    };
    const objStats = liveQcOverlayMod.applyLiveQcDecisionsOverlay([
      {
        record_id: "OBJ-42",
        new_qc_pass: "fail",
        decision_status: "reject_fail",
      },
    ]);
    assert.equal(objStats.overlaidCount, 1);
    assert.equal(globalThis.__BIOCIRV_DATA__.rows[0].qc_status, "fail");
    assert.equal(globalThis.__BIOCIRV_DATA__.rows[0].qc_pass, "fail");
    assert.equal(globalThis.__BIOCIRV_DATA__.rows[0].portal_compliant, false);
  });
});
