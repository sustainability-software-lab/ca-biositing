/* BioCirV Dual-Mode Dashboard Bundle Loader (UMD: Browser script tag & Node.js require) */

(function (root, factory) {
  var api = factory(root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.bundleLoader = api;
  root.BioCirv.readInlineDashboardBundle = api.readInlineDashboardBundle;
  root.BioCirv.loadDashboardBundle = api.loadDashboardBundle;
  root.BioCirv.resetDashboardBundleCache = api.resetDashboardBundleCache;
  root.readInlineDashboardBundle = api.readInlineDashboardBundle;
  root.loadDashboardBundle = api.loadDashboardBundle;
  root.resetDashboardBundleCache = api.resetDashboardBundleCache;
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
})(
  typeof globalThis !== "undefined"
    ? globalThis
    : typeof self !== "undefined"
      ? self
      : this,
  function (root) {
    "use strict";

    var INLINE_BUNDLE_ELEMENT_ID = "biocirv-inline-bundle";
    var DATA_BUNDLE_URL_ATTR = "data-bundle-url";
    var inflightRequests = new Map();
    var urlBundleCache = new Map();

    function resolveDocument(doc) {
      if (doc) {
        return doc;
      }
      if (root && root.document) {
        return root.document;
      }
      if (typeof document !== "undefined") {
        return document;
      }
      return null;
    }

    var INLINE_ASSIGNMENT_PREFIX_RE =
      /^(?:window|globalThis|self)\.__BIOCIRV_INLINE_BUNDLE__\s*=\s*/;

    function extractInlineJsonCandidate(rawText) {
      var trimmed = rawText.trim();
      if (INLINE_ASSIGNMENT_PREFIX_RE.test(trimmed)) {
        return trimmed
          .replace(INLINE_ASSIGNMENT_PREFIX_RE, "")
          .replace(/;\s*$/, "")
          .trim();
      }
      return trimmed;
    }

    function parseInlineJsonText(rawText) {
      var candidate = extractInlineJsonCandidate(rawText);
      try {
        return JSON.parse(candidate);
      } catch (firstErr) {
        if (candidate.indexOf("<\\!--") !== -1) {
          return JSON.parse(candidate.replace(/<\\!--/g, "<!--"));
        }
        throw new Error(
          "Failed to parse inline #" +
            INLINE_BUNDLE_ELEMENT_ID +
            " JSON: " +
            (firstErr && firstErr.message
              ? firstErr.message
              : String(firstErr)),
        );
      }
    }

    /**
     * Synchronously read cached bundle from root.__BIOCIRV_DATA__,
     * pre-evaluated root.__BIOCIRV_INLINE_BUNDLE__, or by parsing
     * #biocirv-inline-bundle element textContent (either executable
     * `window.__BIOCIRV_INLINE_BUNDLE__ = ...;` or raw JSON).
     * Returns null when no inline bundle is present.
     */
    function readInlineDashboardBundle(doc) {
      if (
        root &&
        root.__BIOCIRV_DATA__ !== undefined &&
        root.__BIOCIRV_DATA__ !== null
      ) {
        return root.__BIOCIRV_DATA__;
      }
      if (
        root &&
        root.__BIOCIRV_INLINE_BUNDLE__ !== undefined &&
        root.__BIOCIRV_INLINE_BUNDLE__ !== null
      ) {
        root.__BIOCIRV_DATA__ = root.__BIOCIRV_INLINE_BUNDLE__;
        return root.__BIOCIRV_DATA__;
      }
      var targetDoc = resolveDocument(doc);
      if (!targetDoc || typeof targetDoc.getElementById !== "function") {
        return null;
      }
      var scriptEl = targetDoc.getElementById(INLINE_BUNDLE_ELEMENT_ID);
      if (!scriptEl) {
        return null;
      }
      var raw =
        typeof scriptEl.textContent === "string"
          ? scriptEl.textContent
          : typeof scriptEl.innerHTML === "string"
            ? scriptEl.innerHTML
            : "";
      var trimmed = raw.trim();
      if (!trimmed) {
        return null;
      }
      var parsed = parseInlineJsonText(trimmed);
      if (root) {
        root.__BIOCIRV_DATA__ = parsed;
      }
      return parsed;
    }

    /**
     * Load the dashboard data bundle from inline JSON (standalone mode) or via
     * deduplicated HTTP fetch of html[data-bundle-url] (portal mode).
     * Never returns synthetic or fabricated fallback data.
     */
    function loadDashboardBundle(opts) {
      var options = opts && typeof opts === "object" ? opts : {};
      var targetDoc = resolveDocument(options.doc || options.document);
      var explicitUrl = String(options.bundleUrl || "").trim();

      if (options.forceReload) {
        if (explicitUrl) {
          urlBundleCache.delete(explicitUrl);
          inflightRequests.delete(explicitUrl);
        } else {
          resetDashboardBundleCache();
        }
      }

      if (!explicitUrl) {
        try {
          var inlineBundle = readInlineDashboardBundle(targetDoc);
          if (inlineBundle !== null) {
            return Promise.resolve(inlineBundle);
          }
        } catch (parseErr) {
          return Promise.reject(parseErr);
        }
      }

      var attrUrl =
        targetDoc &&
        targetDoc.documentElement &&
        typeof targetDoc.documentElement.getAttribute === "function"
          ? targetDoc.documentElement.getAttribute(DATA_BUNDLE_URL_ATTR)
          : null;
      var bundleUrl = explicitUrl || String(attrUrl || "").trim();

      if (!bundleUrl) {
        return Promise.reject(
          new Error(
            "BioCirV dashboard bundle source not configured: neither #" +
              INLINE_BUNDLE_ELEMENT_ID +
              " nor html[" +
              DATA_BUNDLE_URL_ATTR +
              "] is present.",
          ),
        );
      }

      if (!options.forceReload && urlBundleCache.has(bundleUrl)) {
        return Promise.resolve(urlBundleCache.get(bundleUrl));
      }

      if (!options.forceReload && inflightRequests.has(bundleUrl)) {
        return inflightRequests.get(bundleUrl);
      }

      var fetchFn =
        options.fetch ||
        options.fetchImpl ||
        (root && typeof root.fetch === "function"
          ? root.fetch.bind(root)
          : typeof fetch === "function"
            ? fetch
            : null);

      if (typeof fetchFn !== "function") {
        return Promise.reject(
          new Error(
            "BioCirV dashboard bundle fetch unavailable: global fetch() is not defined.",
          ),
        );
      }

      var requestPromise = Promise.resolve()
        .then(function () {
          return fetchFn(bundleUrl, {
            credentials: "same-origin",
            headers: { Accept: "application/json" },
          });
        })
        .then(function (response) {
          if (!response || !response.ok) {
            var statusLabel =
              response && response.status !== undefined
                ? String(response.status)
                : "network_error";
            throw new Error(
              "Failed to load BioCirV dashboard bundle from '" +
                bundleUrl +
                "' (HTTP " +
                statusLabel +
                ").",
            );
          }
          return response.json();
        })
        .then(function (payload) {
          if (payload === null || payload === undefined) {
            throw new Error(
              "BioCirV dashboard bundle from '" +
                bundleUrl +
                "' returned an empty payload.",
            );
          }
          urlBundleCache.set(bundleUrl, payload);
          if (
            root &&
            (!explicitUrl ||
              root.__BIOCIRV_DATA__ === undefined ||
              root.__BIOCIRV_DATA__ === null)
          ) {
            root.__BIOCIRV_DATA__ = payload;
          }
          return payload;
        })
        .finally(function () {
          inflightRequests.delete(bundleUrl);
        });

      inflightRequests.set(bundleUrl, requestPromise);
      return requestPromise;
    }

    /**
     * Clear cached bundle state and inflight request map (for unit tests and slice reloads).
     */
    function resetDashboardBundleCache() {
      inflightRequests.clear();
      urlBundleCache.clear();
      if (root) {
        if ("__BIOCIRV_DATA__" in root) {
          try {
            delete root.__BIOCIRV_DATA__;
          } catch (_err) {
            root.__BIOCIRV_DATA__ = undefined;
          }
        }
        if ("__BIOCIRV_INLINE_BUNDLE__" in root) {
          try {
            delete root.__BIOCIRV_INLINE_BUNDLE__;
          } catch (_err2) {
            root.__BIOCIRV_INLINE_BUNDLE__ = undefined;
          }
        }
      }
    }

    return {
      INLINE_BUNDLE_ELEMENT_ID: INLINE_BUNDLE_ELEMENT_ID,
      DATA_BUNDLE_URL_ATTR: DATA_BUNDLE_URL_ATTR,
      readInlineDashboardBundle: readInlineDashboardBundle,
      loadDashboardBundle: loadDashboardBundle,
      resetDashboardBundleCache: resetDashboardBundleCache,
    };
  },
);
