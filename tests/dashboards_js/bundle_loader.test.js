"use strict";

const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");

const bundleLoader = require("../../analysis/dashboards/static/js/core/bundle_loader.js");

function createMockDocument({ inlineText = null, bundleUrl = null } = {}) {
  return {
    documentElement: {
      getAttribute(attrName) {
        if (attrName === "data-bundle-url") {
          return bundleUrl;
        }
        return null;
      },
    },
    getElementById(id) {
      if (id === "biocirv-inline-bundle" && inlineText !== null) {
        return { textContent: inlineText };
      }
      return null;
    },
  };
}

describe("BioCirV bundle_loader UMD module", () => {
  const originalDocument = globalThis.document;
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    bundleLoader.resetDashboardBundleCache();
    delete globalThis.document;
    globalThis.fetch = originalFetch;
  });

  afterEach(() => {
    bundleLoader.resetDashboardBundleCache();
    if (originalDocument === undefined) {
      delete globalThis.document;
    } else {
      globalThis.document = originalDocument;
    }
    globalThis.fetch = originalFetch;
  });

  it("exposes UMD exports on module.exports, globalThis.BioCirv, and root helpers", () => {
    assert.equal(typeof bundleLoader.readInlineDashboardBundle, "function");
    assert.equal(typeof bundleLoader.loadDashboardBundle, "function");
    assert.equal(typeof bundleLoader.resetDashboardBundleCache, "function");
    assert.ok(globalThis.BioCirv);
    assert.equal(
      globalThis.BioCirv.loadDashboardBundle,
      bundleLoader.loadDashboardBundle,
    );
    assert.equal(
      globalThis.BioCirv.readInlineDashboardBundle,
      bundleLoader.readInlineDashboardBundle,
    );
    assert.equal(
      globalThis.loadDashboardBundle,
      bundleLoader.loadDashboardBundle,
    );
    assert.equal(
      globalThis.readInlineDashboardBundle,
      bundleLoader.readInlineDashboardBundle,
    );
  });

  it("synchronously reads root.__BIOCIRV_INLINE_BUNDLE__, JS assignment text, and raw JSON including </script> notes", async () => {
    const preEvaluated = { total_records: 5, source: "window_global" };
    globalThis.__BIOCIRV_INLINE_BUNDLE__ = preEvaluated;
    assert.equal(bundleLoader.readInlineDashboardBundle(), preEvaluated);
    assert.equal(globalThis.__BIOCIRV_DATA__, preEvaluated);

    bundleLoader.resetDashboardBundleCache();
    assert.equal(globalThis.__BIOCIRV_INLINE_BUNDLE__, undefined);
    assert.equal(globalThis.__BIOCIRV_DATA__, undefined);

    const inlineJsAssignment =
      'window.__BIOCIRV_INLINE_BUNDLE__ = {"total_records":12,"note":"Bench check; <\\/script> \\u003c!-- tare --> 105°C · µg/g · S. cerevisiae \\u2028 line2 \\u2029 para2"};';
    globalThis.document = createMockDocument({
      inlineText: inlineJsAssignment,
    });

    let fetchCount = 0;
    globalThis.fetch = async () => {
      fetchCount += 1;
      throw new Error("fetch must not be called when inline bundle exists");
    };

    const parsed = bundleLoader.readInlineDashboardBundle();
    assert.ok(parsed);
    assert.equal(parsed.total_records, 12);
    assert.ok(parsed.note.includes("Bench check; </script>"));
    assert.ok(parsed.note.includes("<!-- tare -->"));
    assert.ok(parsed.note.includes("105°C · µg/g · S. cerevisiae"));
    assert.ok(parsed.note.includes("\u2028"));
    assert.ok(parsed.note.includes("\u2029"));
    assert.equal(globalThis.__BIOCIRV_DATA__, parsed);

    const asyncResolved = await bundleLoader.loadDashboardBundle();
    assert.equal(asyncResolved, parsed);
    assert.equal(fetchCount, 0);

    // Also verify raw JSON fallback inside #biocirv-inline-bundle
    bundleLoader.resetDashboardBundleCache();
    const rawJsonDoc = createMockDocument({
      inlineText: '{"total_records":3,"raw":true}',
    });
    const rawParsed = bundleLoader.readInlineDashboardBundle(rawJsonDoc);
    assert.deepEqual(rawParsed, { total_records: 3, raw: true });
  });

  it("returns null from readInlineDashboardBundle when inline script element is absent", () => {
    const doc = createMockDocument({ inlineText: null });
    assert.equal(bundleLoader.readInlineDashboardBundle(doc), null);
    assert.equal(globalThis.__BIOCIRV_DATA__, undefined);
  });

  it("fetches html[data-bundle-url] asynchronously and deduplicates concurrent callers", async () => {
    const expectedPayload = {
      schema_version: 2,
      total_records: 37,
      domains: ["proximate", "fermentation"],
    };
    globalThis.document = createMockDocument({
      inlineText: null,
      bundleUrl: "./dashboard_bundle.a1b2c3d4.json",
    });

    let fetchCalls = 0;
    const requestedUrls = [];
    globalThis.fetch = (url) => {
      fetchCalls += 1;
      requestedUrls.push(url);
      return new Promise((resolve) => {
        setTimeout(() => {
          resolve({
            ok: true,
            status: 200,
            async json() {
              return expectedPayload;
            },
          });
        }, 25);
      });
    };

    const [first, second] = await Promise.all([
      bundleLoader.loadDashboardBundle(),
      bundleLoader.loadDashboardBundle(),
    ]);

    assert.equal(fetchCalls, 1);
    assert.deepEqual(requestedUrls, ["./dashboard_bundle.a1b2c3d4.json"]);
    assert.deepEqual(first, expectedPayload);
    assert.equal(first, second);
    assert.equal(globalThis.__BIOCIRV_DATA__, first);

    const third = await bundleLoader.loadDashboardBundle();
    assert.equal(third, first);
    assert.equal(fetchCalls, 1);
  });

  it("rejects with descriptive Error when neither inline bundle nor data-bundle-url exists", async () => {
    globalThis.document = createMockDocument({
      inlineText: null,
      bundleUrl: null,
    });

    await assert.rejects(
      () => bundleLoader.loadDashboardBundle(),
      /bundle source not configured/i,
    );
    assert.equal(globalThis.__BIOCIRV_DATA__, undefined);
  });

  it("rejects with descriptive Error on HTTP 404 without returning synthetic fallback data", async () => {
    globalThis.document = createMockDocument({
      inlineText: null,
      bundleUrl: "./dashboard_bundle.missing0.json",
    });
    globalThis.fetch = async () => ({
      ok: false,
      status: 404,
      async json() {
        return {};
      },
    });

    await assert.rejects(() => bundleLoader.loadDashboardBundle(), /HTTP 404/);
    assert.equal(globalThis.__BIOCIRV_DATA__, undefined);
  });

  it("fetches and caches explicit options.bundleUrl even when an inline bundle is already loaded", async () => {
    globalThis.document = createMockDocument({
      inlineText:
        'window.__BIOCIRV_INLINE_BUNDLE__ = {"source":"inline","total_records":5};',
      bundleUrl: null,
    });

    const inlineLoaded = await bundleLoader.loadDashboardBundle();
    assert.deepEqual(inlineLoaded, { source: "inline", total_records: 5 });
    assert.equal(globalThis.__BIOCIRV_DATA__, inlineLoaded);

    let fetchCalls = 0;
    const explicitPayload = { source: "explicit_remote", total_records: 99 };
    globalThis.fetch = async (url) => {
      fetchCalls += 1;
      assert.equal(url, "./secondary_bundle.12345678.json");
      return {
        ok: true,
        status: 200,
        async json() {
          return explicitPayload;
        },
      };
    };

    const explicitFirst = await bundleLoader.loadDashboardBundle({
      bundleUrl: "./secondary_bundle.12345678.json",
    });
    assert.equal(fetchCalls, 1);
    assert.deepEqual(explicitFirst, explicitPayload);
    // Primary inline bundle on root.__BIOCIRV_DATA__ must not be overwritten by secondary explicit URL fetch
    assert.equal(globalThis.__BIOCIRV_DATA__, inlineLoaded);

    const explicitCached = await bundleLoader.loadDashboardBundle({
      bundleUrl: "./secondary_bundle.12345678.json",
    });
    assert.equal(explicitCached, explicitFirst);
    assert.equal(fetchCalls, 1);

    // Omitting bundleUrl continues to return the page's primary inline bundle
    const defaultAgain = await bundleLoader.loadDashboardBundle();
    assert.equal(defaultAgain, inlineLoaded);
  });

  it("re-reads updated #biocirv-inline-bundle on standalone pages when forceReload is true", async () => {
    let currentInlineScript =
      'window.__BIOCIRV_INLINE_BUNDLE__ = {"version":1,"total_records":10};';
    globalThis.document = {
      documentElement: {
        getAttribute() {
          return null;
        },
      },
      getElementById(id) {
        if (id === "biocirv-inline-bundle") {
          return { textContent: currentInlineScript };
        }
        return null;
      },
    };

    const v1 = await bundleLoader.loadDashboardBundle();
    assert.deepEqual(v1, { version: 1, total_records: 10 });

    currentInlineScript =
      'window.__BIOCIRV_INLINE_BUNDLE__ = {"version":2,"total_records":14};';
    const cachedStillV1 = await bundleLoader.loadDashboardBundle();
    assert.deepEqual(cachedStillV1, { version: 1, total_records: 10 });

    const reloadedV2 = await bundleLoader.loadDashboardBundle({
      forceReload: true,
    });
    assert.deepEqual(reloadedV2, { version: 2, total_records: 14 });
    assert.deepEqual(globalThis.__BIOCIRV_DATA__, {
      version: 2,
      total_records: 14,
    });
  });
});
