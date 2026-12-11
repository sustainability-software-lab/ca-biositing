/* BioCirV Component: Collaborator Slice Export Modal & Dual-Mode Standalone Asset Inlining (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.sliceExportModal = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.sliceExportModal = api;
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

    var dateFiltersMod =
      root && root.normalizeFilterTokenArray
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/date_and_filters.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var sliceBundlerMod =
      root && root.buildClientSideSlicedBundle
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/slice_bundler.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var bugModalMod =
      root && root.initBugReportModal
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("./bug_report_modal.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var normalizeFilterTokenArray =
      dateFiltersMod.normalizeFilterTokenArray ||
      function (spec) {
        if (!spec) return [];
        const arr = Array.isArray(spec) ? spec : String(spec).split(",");
        return arr
          .map((s) =>
            String(s || "")
              .trim()
              .toLowerCase(),
          )
          .filter((s) => Boolean(s && s !== "all"));
      };

    var buildClientSideSlicedBundle =
      sliceBundlerMod.buildClientSideSlicedBundle;
    var getBundledSlicePagesMap = sliceBundlerMod.getBundledSlicePagesMap;
    var appendBundledPagesScript = sliceBundlerMod.appendBundledPagesScript;
    var injectSlicedBundleIntoHtml = sliceBundlerMod.injectSlicedBundleIntoHtml;
    var inlineExternalAssetsForStandaloneSlice =
      sliceBundlerMod.inlineExternalAssetsForStandaloneSlice ||
      async function (s) {
        return s;
      };
    var switchCollaboratorSlicePage =
      sliceBundlerMod.switchCollaboratorSlicePage;
    var buildSliceFilenameSlug = sliceBundlerMod.buildSliceFilenameSlug;
    var downloadSlicedBundleAsCsv = sliceBundlerMod.downloadSlicedBundleAsCsv;

    function resolveDoc() {
      if (typeof document !== "undefined" && document) return document;
      if (root && root.document) return root.document;
      return null;
    }

    var OFFLINE_EMPTY_HTML_CONTAINER_IDS = [
      "slice-modal-resources-list",
      "slice-modal-resource",
      "slice-active-filters-summary",
      "slice-preview-count",
      "finding-modal-resource",
      "finding-modal-status",
      "finding-scope-replicates-list",
      "finding-scope-target-count",
      "signin-sync-status",
      "gsi-button-container",
      "bug-modal-diagnostics",
      "bug-modal-status",
      "biocirv-toast-container",
      "live-qc-overlay-badge",
      "show-me-popover-subtitle",
      "show-me-flag-pills",
      "show-me-mini-svg",
      "show-me-proximate-bar",
      "show-me-stats-summary",
      "flt-resource",
      "flt-prepared-sample",
      "flt-field-sample",
      "flt-experiment",
      "list-popover-resources",
      "list-popover-params",
      "list-popover-samples",
      "list-popover-methods",
      "inline-list-resources",
      "inline-list-params",
      "inline-list-samples",
      "inline-list-methods",
      "active-chips-bar",
      "active-filter-chips",
      "empty-slice-banner",
      "domain-pills",
      "domain-pill-bar",
      "param-pill-bar",
      "method-legend",
      "ai-insights-panel",
      "kpi-strip",
      "tab-content",
      "hdr-code-badge",
      "hdr-class-badge",
      "hdr-portal-badge",
      "hdr-desc",
      "active-slice-badge",
      "hdr-lab-notes-summary",
      "hdr-qc-deep-link",
      "nav-qc-badge",
      "lineage-floating-tooltip",
      "lineage-hover-tooltip",
      "lineage-svg-overlay",
      "lineage-timeline-tracks-wrap",
      "qc-kpi-strip",
      "qc-decision-banner",
      "qc-content",
      "side-by-side-comparison-card",
      "summary-kpi-grid",
      "lineage-date-geoid-card",
      "stat-screening-drawer",
      "hover-tooltip",
      "click-popover-metrics",
      "click-popover-feedback",
      "pin-audit-feedback",
      "export-tbody",
      "date-filter-active-badge",
    ];

    var OFFLINE_CLEAR_INPUT_VALUE_IDS = [
      "signin-analyst-email",
      "signin-analyst-name",
      "signin-api-base",
      "click-popover-assignee",
      "click-popover-note",
      "pin-assignee",
      "pin-audit-assignee",
      "pin-note",
      "finding-modal-assigned-email",
      "finding-modal-parameter",
      "finding-modal-record-id",
      "finding-modal-note",
      "bug-modal-title",
      "bug-modal-desc",
      "bug-modal-expected",
      "slice-modal-resource-search",
      "sidebar-search-input",
      "flt-search-input",
      "filter-search",
      "search-popover-resources",
      "search-popover-params",
      "search-popover-samples",
      "search-popover-methods",
      "inline-search-resources",
      "inline-search-params",
      "inline-search-samples",
      "inline-search-methods",
    ];

    function buildNeutralTextResets(currentPageKey) {
      return {
        "btn-open-signin-modal": "🔐 Sign In",
        "hdr-title":
          currentPageKey === "qc"
            ? "BioCirV — Statistical Replicate Precision & Candidate Outlier Audit"
            : "BioCirV — Resource Characterization",
        "dashboard-title": "BioCirV Interactive Feedstock Data Visualizer",
        "chart-title": "Side-by-Side Parameter Comparison",
        "badge-count": "0 obs",
        "badge-resource-meta": "",
        "p1-flag-count-val": "0",
        "p1-within-rsd-val": "—",
        "p1-between-rsd-val": "—",
        "p1-high-rsd-badge": "0 flagged",
        "sidebar-suppressed-count-badge": "0 suppressed",
        "explorer-high-rsd-count-badge": "0 high RSD",
        "explorer-suppressed-count-badge": "0 suppressed",
        "label-popover-resources": "Resources: All",
        "label-popover-params": "Params: All",
        "label-popover-samples": "Samples: All",
        "label-popover-methods": "Methods: All",
        "count-popover-resources": "0 checked",
        "count-popover-params": "0 checked",
        "count-popover-samples": "0 checked",
        "count-popover-methods": "0 checked",
        "inline-count-resources": "(All)",
        "inline-count-params": "(All)",
        "inline-count-samples": "(All)",
        "inline-count-methods": "(All)",
        "closure-value": "—",
        "pin-status-badge": "Click a point",
        "pinned-details": "",
        "click-popover-title": "Sample",
        "click-popover-subtitle": "Resource · Parameter",
        "finding-scope-context-pill": "Select target scope below",
        "finding-scope-group-summary":
          "Flags all sibling replicates for this sample, experiment & parameter.",
        "finding-scope-single-summary": "Flags only the selected observation.",
      };
    }

    function captureSanitizedDocumentOuterHtml(doc, currentPageKey) {
      const savedContentList = [];
      const savedInputsList = [];
      const neutralResets = buildNeutralTextResets(currentPageKey);
      const resetIds = Object.keys(neutralResets);

      try {
        OFFLINE_EMPTY_HTML_CONTAINER_IDS.forEach((id) => {
          const el = doc.getElementById(id);
          if (!el) return;
          savedContentList.push({
            el: el,
            innerHTML: el.innerHTML,
            textContent: el.textContent,
          });
          el.innerHTML = "";
          if (el.textContent) el.textContent = "";
        });

        resetIds.forEach((id) => {
          const el = doc.getElementById(id);
          if (!el) return;
          const neutralVal = neutralResets[id];
          savedContentList.push({
            el: el,
            innerHTML: el.innerHTML,
            textContent: el.textContent,
          });
          el.innerHTML = neutralVal;
          el.textContent = neutralVal;
        });

        OFFLINE_CLEAR_INPUT_VALUE_IDS.forEach((id) => {
          const el = doc.getElementById(id);
          if (!el) return;
          const hasAttr =
            typeof el.getAttribute === "function"
              ? el.getAttribute("value")
              : null;
          savedInputsList.push({
            el: el,
            value: el.value,
            attrValue: hasAttr,
            innerHTML: el.innerHTML,
            textContent: el.textContent,
          });
          if ("value" in el) el.value = "";
          if (hasAttr !== null && typeof el.setAttribute === "function") {
            el.setAttribute("value", "");
          }
          if (el.innerHTML) el.innerHTML = "";
          if (el.textContent) el.textContent = "";
        });

        return "<!DOCTYPE html>\n" + doc.documentElement.outerHTML;
      } finally {
        for (let i = savedInputsList.length - 1; i >= 0; i--) {
          const item = savedInputsList[i];
          if ("value" in item.el) item.el.value = item.value;
          if (
            item.attrValue !== null &&
            typeof item.el.setAttribute === "function"
          ) {
            item.el.setAttribute("value", item.attrValue);
          }
          if (item.innerHTML) {
            item.el.innerHTML = item.innerHTML;
          } else if (typeof item.textContent === "string" && item.textContent) {
            item.el.textContent = item.textContent;
          }
        }
        for (let i = savedContentList.length - 1; i >= 0; i--) {
          const item = savedContentList[i];
          if (item.innerHTML) {
            item.el.innerHTML = item.innerHTML;
            if (
              typeof item.textContent === "string" &&
              item.el.textContent !== item.textContent &&
              String(item.innerHTML).indexOf("<") === -1
            ) {
              item.el.textContent = item.textContent;
            }
          } else {
            item.el.innerHTML = "";
            if (typeof item.textContent === "string") {
              item.el.textContent = item.textContent;
            }
          }
        }
      }
    }

    function resolveActivePayload() {
      if (typeof BUNDLE !== "undefined" && BUNDLE) return BUNDLE;
      if (typeof RAW_DATA !== "undefined" && RAW_DATA) return RAW_DATA;
      if (root && root.BUNDLE) return root.BUNDLE;
      if (root && root.RAW_DATA) return root.RAW_DATA;
      if (window && window.__BIOCIRV_DATA__) return window.__BIOCIRV_DATA__;
      if (root && root.__BIOCIRV_DATA__) return root.__BIOCIRV_DATA__;
      if (window && window.__BIOCIRV_INLINE_BUNDLE__) {
        return window.__BIOCIRV_INLINE_BUNDLE__;
      }
      if (root && root.__BIOCIRV_INLINE_BUNDLE__) {
        return root.__BIOCIRV_INLINE_BUNDLE__;
      }
      const readInline =
        (window && window.readInlineDashboardBundle) ||
        (root && root.readInlineDashboardBundle);
      if (typeof readInline === "function") {
        try {
          const parsed = readInline();
          if (parsed) return parsed;
        } catch (_e) {}
      }
      return {};
    }

    function applyCollaboratorSliceModeUi(doc, payload) {
      if (!doc || !payload || !payload.collaborator_slice_mode) return;
      const openSliceBtn = doc.getElementById("btn-open-slice-modal");
      if (openSliceBtn && openSliceBtn.classList) {
        openSliceBtn.classList.add("hidden");
      }
      const allowedPages = new Set(payload.slice_pages || ["char", "explorer"]);
      const pageNavSpecs = [
        { key: "char", ids: ["nav-page-char", "suite-link-1"] },
        { key: "qc", ids: ["nav-page-qc", "suite-link-2"] },
        { key: "explorer", ids: ["nav-page-explorer", "suite-link-3"] },
      ];
      pageNavSpecs.forEach((spec) => {
        spec.ids.forEach((id) => {
          const el = doc.getElementById(id);
          if (!el) return;
          if (!allowedPages.has(spec.key)) {
            if (el.classList) el.classList.add("hidden");
            if (el.style) el.style.display = "none";
          } else {
            if (el.classList) el.classList.remove("hidden");
            if (el.style) el.style.display = "";
            el.setAttribute("href", "javascript:void(0)");
            if (!el._biocirvSliceNavBound) {
              el._biocirvSliceNavBound = true;
              el.addEventListener("click", (evt) => {
                evt.preventDefault();
                switchCollaboratorSlicePage(spec.key);
              });
            }
          }
        });
      });
      [
        "nav-page-pretreatment",
        "nav-page-drift",
        "nav-page-monolith",
        "suite-link-4",
        "suite-link-5",
        "btn-open-finding-modal",
      ].forEach((id) => {
        const el = doc.getElementById(id);
        if (el) {
          if (el.classList) el.classList.add("hidden");
          if (el.style) el.style.display = "none";
        }
      });
    }

    function openSliceExportModal(opts) {
      if (window && typeof window._sliceModalOpenImpl === "function") {
        return window._sliceModalOpenImpl(opts);
      }
      const doc = resolveDoc();
      if (doc && doc.getElementById("modal-export-slice")) {
        initSliceAndBugModals("Dashboard");
        if (window && typeof window._sliceModalOpenImpl === "function") {
          return window._sliceModalOpenImpl(opts);
        }
      }
      const modalEl = doc ? doc.getElementById("modal-export-slice") : null;
      if (modalEl && modalEl.classList) {
        modalEl.classList.remove("hidden");
      }
      return modalEl;
    }
    window.openSliceExportModal = openSliceExportModal;

    function initSliceAndBugModals(pageLabel, opts) {
      const doc = resolveDoc();
      if (!doc || typeof doc.getElementById !== "function") return;

      // Always ensure all modals and popovers start closed (prevents exported slices from opening with a popup)
      [
        "modal-export-slice",
        "modal-report-bug",
        "modal-analyst-signin",
        "modal-submit-finding",
      ].forEach((id) => {
        const m = doc.getElementById(id);
        if (m && m.classList) m.classList.add("hidden");
      });
      [
        "panel-popover-resources",
        "panel-popover-params",
        "panel-popover-samples",
        "panel-popover-methods",
        "audit-flag-show-me-popover",
      ].forEach((id) => {
        const p = doc.getElementById(id);
        if (p && p.classList) p.classList.add("hidden");
      });

      // Always initialize the standalone Report a Bug modal immediately (even when #modal-export-slice is absent!)
      const initBugFn =
        (window && window.initBugReportModal) ||
        bugModalMod.initBugReportModal ||
        null;
      if (typeof initBugFn === "function") {
        initBugFn(pageLabel || "BioCirV Dashboard", opts);
      }

      const sliceModal = doc.getElementById("modal-export-slice");
      if (!sliceModal) {
        if (
          doc.readyState === "loading" &&
          typeof doc.addEventListener === "function"
        ) {
          doc.addEventListener(
            "DOMContentLoaded",
            () => initSliceAndBugModals(pageLabel, opts),
            { once: true },
          );
          return;
        }
        if (window && typeof window.initAnalystSignInBar === "function") {
          window.initAnalystSignInBar();
        }
        if (
          doc.getElementById("modal-submit-finding") &&
          window &&
          typeof window.initSubmitFindingModal === "function"
        ) {
          window.initSubmitFindingModal([]);
        }
        return;
      }

      // Re-hydration guard: if this modal element was already bound before async portal
      // bundle fetch resolved, refresh the EXISTING single closure in place so export
      // button handlers and window.openSliceExportModal never desync across two closures!
      if (sliceModal._biocirvSliceBound && sliceModal._biocirvSliceController) {
        sliceModal._biocirvSliceController.rehydrate(pageLabel, opts);
        return;
      }

      let currentPageLabel = pageLabel || "BioCirV Dashboard";
      const openSliceBtn = doc.getElementById("btn-open-slice-modal");
      const activeResourcesList = [];
      const selectedSliceResources = new Set();
      let userCustomizedResources = false;

      function refreshResourcesFromPayload() {
        const latestPayload = resolveActivePayload();
        const activeResGlobal =
          typeof ACTIVE_RESOURCES !== "undefined" && ACTIVE_RESOURCES.length
            ? ACTIVE_RESOURCES
            : root && root.ACTIVE_RESOURCES && root.ACTIVE_RESOURCES.length
              ? root.ACTIVE_RESOURCES
              : null;
        const candidates = [];
        if (activeResGlobal) {
          activeResGlobal.forEach((r) => {
            if (r) candidates.push(String(r));
          });
        }
        if (
          latestPayload &&
          latestPayload.dicts &&
          Array.isArray(latestPayload.dicts.resource_name)
        ) {
          latestPayload.dicts.resource_name.forEach((r) => {
            if (r) candidates.push(String(r));
          });
        } else if (latestPayload && Array.isArray(latestPayload.resources)) {
          latestPayload.resources.forEach((r) => {
            const name = r && typeof r === "object" ? r.name : r;
            if (name) candidates.push(String(name));
          });
        }
        let addedAny = false;
        candidates.forEach((r) => {
          if (!activeResourcesList.includes(r)) {
            activeResourcesList.push(r);
            addedAny = true;
          }
        });
        if (addedAny && !activeResGlobal) {
          activeResourcesList.sort();
        }
        return latestPayload;
      }

      const initialPayload = refreshResourcesFromPayload();
      applyCollaboratorSliceModeUi(doc, initialPayload);

      function getPageDefaultResources() {
        refreshResourcesFromPayload();
        const selFilters =
          typeof selectedFilters !== "undefined" && selectedFilters
            ? selectedFilters
            : root && root.selectedFilters
              ? root.selectedFilters
              : null;
        if (
          selFilters &&
          selFilters.resources &&
          selFilters.resources.size > 0
        ) {
          return Array.from(selFilters.resources);
        }
        const pageState =
          typeof state !== "undefined" && state
            ? state
            : root && root.state
              ? root.state
              : null;
        if (pageState && pageState.resource) {
          return [pageState.resource];
        }
        const applyEl = doc.getElementById("slice-apply-active-filters");
        const shouldApply = applyEl ? applyEl.checked : true;
        const statusSelEl = doc.getElementById("filter-status");
        const latestBundle = resolveActivePayload();
        if (
          shouldApply &&
          statusSelEl &&
          statusSelEl.value === "biocirv_public" &&
          latestBundle &&
          latestBundle.public_release &&
          Array.isArray(latestBundle.public_release.allowed_resources)
        ) {
          const allowSet = new Set(
            latestBundle.public_release.allowed_resources.map((x) =>
              String(x || "")
                .trim()
                .toLowerCase(),
            ),
          );
          const pubMatches = activeResourcesList.filter((r) =>
            allowSet.has(
              String(r || "")
                .trim()
                .toLowerCase(),
            ),
          );
          if (pubMatches.length > 0) return pubMatches;
        }
        return activeResourcesList.slice();
      }

      function getPageDateInputs() {
        const dtEl =
          doc.getElementById("flt-date-type") ||
          doc.getElementById("filter-date-type");
        const fromEl =
          doc.getElementById("flt-from-date") ||
          doc.getElementById("filter-from-date");
        const toEl =
          doc.getElementById("flt-to-date") ||
          doc.getElementById("filter-to-date");
        const pageState =
          typeof state !== "undefined" && state
            ? state
            : root && root.state
              ? root.state
              : null;
        return {
          date_type:
            (dtEl && dtEl.value) || (pageState && pageState.date_type) || "any",
          from_date:
            (fromEl && fromEl.value) ||
            (pageState && pageState.from_date) ||
            "",
          to_date:
            (toEl && toEl.value) || (pageState && pageState.to_date) || "",
        };
      }

      function getPageActiveExtraFilters() {
        const applyEl = doc.getElementById("slice-apply-active-filters");
        const shouldApply = applyEl ? applyEl.checked : true;
        const dtModal = doc.getElementById("slice-date-type");
        const fromModal = doc.getElementById("slice-from-date");
        const toModal = doc.getElementById("slice-to-date");
        const dateTypeVal = (dtModal && dtModal.value) || "any";
        const fromDateVal = (fromModal && fromModal.value) || "";
        const toDateVal = (toModal && toModal.value) || "";

        if (!shouldApply) {
          return {
            prepared_samples: [],
            field_samples: [],
            parameters: [],
            methods: [],
            domain: null,
            date_type: dateTypeVal,
            from_date: fromDateVal,
            to_date: toDateVal,
            public_release_only: false,
          };
        }
        const ps = [];
        const fs = [];
        const params = [];
        const methods = [];
        let domain = null;

        const selFilters =
          typeof selectedFilters !== "undefined" && selectedFilters
            ? selectedFilters
            : root && root.selectedFilters
              ? root.selectedFilters
              : null;
        const pageState =
          typeof state !== "undefined" && state
            ? state
            : root && root.state
              ? root.state
              : null;
        const curDom =
          typeof currentDomain !== "undefined"
            ? currentDomain
            : root && root.currentDomain !== undefined
              ? root.currentDomain
              : undefined;

        if (selFilters) {
          if (selFilters.samples && selFilters.samples.size > 0) {
            selFilters.samples.forEach((v) => ps.push(v));
          }
          if (selFilters.params && selFilters.params.size > 0) {
            selFilters.params.forEach((v) => params.push(v));
          }
          if (selFilters.methods && selFilters.methods.size > 0) {
            selFilters.methods.forEach((v) => methods.push(v));
          }
          if (curDom) {
            domain = curDom;
          }
        } else if (pageState) {
          if (
            pageState.prepared_sample &&
            pageState.prepared_sample !== "all"
          ) {
            ps.push(pageState.prepared_sample);
          }
          if (pageState.field_sample && pageState.field_sample !== "all") {
            fs.push(pageState.field_sample);
          }
          if (pageState.experiment && pageState.experiment !== "all") {
            methods.push(pageState.experiment);
          }
          if (pageState.tab && pageState.tab !== "overview") {
            domain = pageState.tab;
          } else if (pageState.domain && pageState.domain !== "all") {
            domain = pageState.domain;
          }
        }
        const exRsdChk = doc.getElementById("slice-exclude-high-rsd");
        const excludeHighRsd = Boolean(
          exRsdChk
            ? exRsdChk.checked
            : window && window.__BIOCIRV_ACTIVE_HIDE_HIGH_RSD__,
        );
        const suppressTraceVal =
          window && window.__BIOCIRV_ACTIVE_SUPPRESS_TRACE__ !== undefined
            ? Boolean(window.__BIOCIRV_ACTIVE_SUPPRESS_TRACE__)
            : true;
        const statusSelEl = doc.getElementById("filter-status");
        const publicReleaseOnly = Boolean(
          statusSelEl && statusSelEl.value === "biocirv_public",
        );
        return {
          prepared_samples: ps,
          field_samples: fs,
          parameters: params,
          methods: methods,
          domain: domain,
          date_type: dateTypeVal,
          from_date: fromDateVal,
          to_date: toDateVal,
          exclude_high_rsd: excludeHighRsd,
          suppress_trace: suppressTraceVal,
          public_release_only: publicReleaseOnly,
        };
      }

      function getSelectedSlicePages() {
        const pages = [];
        const cChar = doc.getElementById("slice-page-char");
        const cExp = doc.getElementById("slice-page-explorer");
        const cQc = doc.getElementById("slice-page-qc");
        if (cChar && cChar.checked) pages.push("char");
        if (cExp && cExp.checked) pages.push("explorer");
        if (cQc && cQc.checked) pages.push("qc");
        return pages.length ? pages : ["char"];
      }

      function getSelectedSliceResourcesList() {
        refreshResourcesFromPayload();
        if (selectedSliceResources.size > 0) {
          return Array.from(selectedSliceResources);
        }
        const resSel = doc.getElementById("slice-modal-resource");
        if (resSel && resSel.value) {
          return normalizeFilterTokenArray(resSel.value);
        }
        return activeResourcesList.slice();
      }

      function syncHiddenResourceSelect() {
        const resSel = doc.getElementById("slice-modal-resource");
        if (!resSel) return;
        const list = getSelectedSliceResourcesList();
        const joined = list.join(",");
        resSel.innerHTML =
          `<option value="${joined}" selected>${joined}</option>` +
          activeResourcesList
            .map((r) => `<option value="${r}">${r.toUpperCase()}</option>`)
            .join("");
        resSel.value = joined;
      }

      function renderSliceModalResourceCheckboxes() {
        refreshResourcesFromPayload();
        const listEl = doc.getElementById("slice-modal-resources-list");
        const searchEl = doc.getElementById("slice-modal-resource-search");
        const badgeEl = doc.getElementById("slice-selected-res-badge");
        if (badgeEl) {
          badgeEl.textContent =
            selectedSliceResources.size === 0 ||
            selectedSliceResources.size === activeResourcesList.length
              ? `(All ${activeResourcesList.length} selected)`
              : `(${selectedSliceResources.size} of ${activeResourcesList.length} selected)`;
        }
        if (!listEl) return;
        const q = (searchEl ? searchEl.value : "").trim().toLowerCase();
        const visible = activeResourcesList.filter(
          (r) => !q || r.toLowerCase().includes(q),
        );
        if (!visible.length) {
          listEl.innerHTML = `<div class="col-span-2 py-2 text-center text-[var(--muted-foreground)]">No matching resources</div>`;
          return;
        }
        listEl.innerHTML = visible
          .map((r) => {
            const isChecked = selectedSliceResources.has(r);
            const safeVal = r.replace(/"/g, "&quot;");
            return `
            <label class="flex items-center gap-1.5 px-2 py-1 rounded cursor-pointer border ${isChecked ? "border-[var(--primary)] bg-[var(--primary)]/10 font-semibold text-[var(--foreground)]" : "border-transparent hover:bg-[var(--secondary)]/50 text-[var(--muted-foreground)]"}">
              <input type="checkbox" data-slice-res="${safeVal}" ${isChecked ? "checked" : ""} class="slice-res-cb rounded" />
              <span class="truncate">${r.toUpperCase()}</span>
            </label>
          `;
          })
          .join("");
        listEl.querySelectorAll(".slice-res-cb").forEach((cb) => {
          cb.addEventListener("change", () => {
            userCustomizedResources = true;
            const rName = cb.getAttribute("data-slice-res");
            if (cb.checked) selectedSliceResources.add(rName);
            else selectedSliceResources.delete(rName);
            syncHiddenResourceSelect();
            renderSliceModalResourceCheckboxes();
            updateSlicePreviewCount();
          });
        });
      }

      function updateActiveFilterSummaryBanner() {
        const sumEl = doc.getElementById("slice-active-filters-summary");
        if (!sumEl) return;
        const ef = getPageActiveExtraFilters();
        const dateSummary =
          ef.from_date || ef.to_date
            ? `${ef.date_type === "collected" ? "Collected" : ef.date_type === "run" ? "Run/Prep" : "Any Date"}: ${ef.from_date || "*"} → ${ef.to_date || "*"}`
            : "All Dates";
        const parts = [];
        if (ef.public_release_only) {
          parts.push("Release: BioCirV Public (Stage 1)");
        }
        parts.push(
          `Parameters: ${ef.parameters.length ? ef.parameters.slice(0, 4).join(", ") + (ef.parameters.length > 4 ? ` (+${ef.parameters.length - 4})` : "") : "All"}`,
          `Prepared Samples: ${ef.prepared_samples.length ? ef.prepared_samples.slice(0, 3).join(", ") + (ef.prepared_samples.length > 3 ? ` (+${ef.prepared_samples.length - 3})` : "") : "All"}`,
          `Field Samples: ${ef.field_samples.length ? ef.field_samples.slice(0, 3).join(", ") + (ef.field_samples.length > 3 ? ` (+${ef.field_samples.length - 3})` : "") : "All"}`,
          `Methods: ${ef.methods.length ? ef.methods.slice(0, 3).join(", ") + (ef.methods.length > 3 ? ` (+${ef.methods.length - 3})` : "") : "All"}`,
          `Dates: ${dateSummary}`,
        );
        sumEl.textContent = parts.join(" · ");
      }

      function getSelectedSliceQcStatuses() {
        const st = [];
        const cPass = doc.getElementById("slice-qc-pass");
        const cFail = doc.getElementById("slice-qc-fail");
        const cUnscored = doc.getElementById("slice-qc-unscored");
        if (cPass && cPass.checked) st.push("pass");
        if (cFail && cFail.checked) st.push("fail");
        if (cUnscored && cUnscored.checked) st.push("unscored");
        return st.length ? st : ["pass"];
      }

      function updateSlicePreviewCount() {
        const previewEl = doc.getElementById("slice-preview-count");
        if (!previewEl) return;
        const latestPayload = refreshResourcesFromPayload();
        updateActiveFilterSummaryBanner();
        const targetResList = getSelectedSliceResourcesList();
        const qcSt = getSelectedSliceQcStatuses();
        const ef = getPageActiveExtraFilters();
        const pages = getSelectedSlicePages();
        const sliced = buildClientSideSlicedBundle(
          latestPayload,
          targetResList,
          qcSt,
          true,
          ef,
          pages,
        );
        const resLabel =
          targetResList.length === 1
            ? `"${targetResList[0]}"`
            : `${targetResList.length} selected resources`;
        const pageNames = pages
          .map((p) =>
            p === "char"
              ? "Page 1 (Characterization)"
              : p === "explorer"
                ? "Page 3 (Multi-Resource)"
                : "Page 2 (QC)",
          )
          .join(" + ");
        previewEl.textContent = `Slice preview: ${sliced.rows.length.toLocaleString()} observation(s) across ${resLabel} · Pages: [${pageNames}] · QC: [${qcSt.join(", ").toUpperCase()}] · 0 non-selected resources included.`;
      }

      function openSliceExportModalImpl(openOpts) {
        refreshResourcesFromPayload();
        selectedSliceResources.clear();
        let explicitResources = [];
        if (typeof openOpts === "string" && openOpts.trim()) {
          explicitResources = normalizeFilterTokenArray(openOpts);
        } else if (Array.isArray(openOpts)) {
          explicitResources = normalizeFilterTokenArray(openOpts);
        } else if (openOpts && typeof openOpts === "object") {
          explicitResources = normalizeFilterTokenArray(
            openOpts.resources ||
              openOpts.selectedResources ||
              openOpts.resource ||
              "",
          );
        }
        if (explicitResources.length > 0) {
          userCustomizedResources = true;
          const knownByLower = {};
          activeResourcesList.forEach((r) => {
            knownByLower[
              String(r || "")
                .trim()
                .toLowerCase()
            ] = r;
          });
          explicitResources.forEach((er) => {
            const norm = String(er || "")
              .trim()
              .toLowerCase();
            if (!norm) return;
            const matched = knownByLower[norm] || er;
            if (!activeResourcesList.includes(matched)) {
              activeResourcesList.push(matched);
            }
            selectedSliceResources.add(matched);
          });
        } else {
          userCustomizedResources = false;
          getPageDefaultResources().forEach((r) =>
            selectedSliceResources.add(r),
          );
        }
        const pageDates = getPageDateInputs();
        const dtModal = doc.getElementById("slice-date-type");
        const fromModal = doc.getElementById("slice-from-date");
        const toModal = doc.getElementById("slice-to-date");
        const exRsdModal = doc.getElementById("slice-exclude-high-rsd");
        if (dtModal && pageDates.date_type) dtModal.value = pageDates.date_type;
        if (fromModal) fromModal.value = pageDates.from_date || "";
        if (toModal) toModal.value = pageDates.to_date || "";
        if (exRsdModal) {
          exRsdModal.checked = Boolean(
            window && window.__BIOCIRV_ACTIVE_HIDE_HIGH_RSD__,
          );
        }
        syncHiddenResourceSelect();
        renderSliceModalResourceCheckboxes();
        updateSlicePreviewCount();
        const modalEl = sliceModal || doc.getElementById("modal-export-slice");
        if (modalEl && modalEl.classList) {
          modalEl.classList.remove("hidden");
        }
        return modalEl;
      }

      function bindOpenSliceGlobals() {
        window._sliceModalOpenImpl = openSliceExportModalImpl;
        window.openSliceExportModal = openSliceExportModalImpl;
        if (root && root.BioCirv) {
          root.BioCirv.openSliceExportModal = openSliceExportModalImpl;
        }
        if (window && window.BioCirvQcClient) {
          window.BioCirvQcClient.openSliceExportModal =
            openSliceExportModalImpl;
        }
      }

      function rehydrateSliceController(nextPageLabel) {
        if (nextPageLabel) {
          currentPageLabel = nextPageLabel;
        }
        const latestPayload = refreshResourcesFromPayload();
        applyCollaboratorSliceModeUi(doc, latestPayload);
        bindOpenSliceGlobals();
        if (
          selectedSliceResources.size === 0 &&
          activeResourcesList.length > 0
        ) {
          getPageDefaultResources().forEach((r) =>
            selectedSliceResources.add(r),
          );
        }
        syncHiddenResourceSelect();
        renderSliceModalResourceCheckboxes();
        updateSlicePreviewCount();
        if (window && typeof window.initAnalystSignInBar === "function") {
          window.initAnalystSignInBar();
        }
        if (window && typeof window.initSubmitFindingModal === "function") {
          window.initSubmitFindingModal(activeResourcesList);
        }
      }

      bindOpenSliceGlobals();
      sliceModal._biocirvSliceBound = true;
      sliceModal._biocirvSliceController = {
        rehydrate: rehydrateSliceController,
        open: openSliceExportModalImpl,
      };

      if (openSliceBtn && sliceModal) {
        openSliceBtn.addEventListener("click", () => {
          openSliceExportModalImpl();
        });
      }

      const btnClearDates = doc.getElementById("btn-slice-clear-dates");
      if (window && typeof window.initDateFilterInputs === "function") {
        window.initDateFilterInputs(
          doc.getElementById("slice-from-date"),
          doc.getElementById("slice-to-date"),
          doc.getElementById("slice-date-type"),
          btnClearDates,
          () => updateSlicePreviewCount(),
        );
      }

      const btnResActive = doc.getElementById("btn-slice-res-active");
      if (btnResActive) {
        btnResActive.addEventListener("click", () => {
          userCustomizedResources = false;
          selectedSliceResources.clear();
          getPageDefaultResources().forEach((r) =>
            selectedSliceResources.add(r),
          );
          syncHiddenResourceSelect();
          renderSliceModalResourceCheckboxes();
          updateSlicePreviewCount();
        });
      }
      const btnResAll = doc.getElementById("btn-slice-res-all");
      if (btnResAll) {
        btnResAll.addEventListener("click", () => {
          userCustomizedResources = true;
          refreshResourcesFromPayload();
          selectedSliceResources.clear();
          activeResourcesList.forEach((r) => selectedSliceResources.add(r));
          syncHiddenResourceSelect();
          renderSliceModalResourceCheckboxes();
          updateSlicePreviewCount();
        });
      }
      const btnResClear = doc.getElementById("btn-slice-res-clear");
      if (btnResClear) {
        btnResClear.addEventListener("click", () => {
          userCustomizedResources = true;
          selectedSliceResources.clear();
          syncHiddenResourceSelect();
          renderSliceModalResourceCheckboxes();
          updateSlicePreviewCount();
        });
      }
      const resSearchInput = doc.getElementById("slice-modal-resource-search");
      if (resSearchInput) {
        resSearchInput.addEventListener(
          "input",
          renderSliceModalResourceCheckboxes,
        );
      }

      const hiddenResSel = doc.getElementById("slice-modal-resource");
      if (hiddenResSel) {
        hiddenResSel.addEventListener("change", () => {
          userCustomizedResources = true;
          selectedSliceResources.clear();
          normalizeFilterTokenArray(hiddenResSel.value).forEach((r) =>
            selectedSliceResources.add(r),
          );
          renderSliceModalResourceCheckboxes();
          updateSlicePreviewCount();
        });
      }

      [
        "slice-qc-pass",
        "slice-qc-fail",
        "slice-qc-unscored",
        "slice-exclude-high-rsd",
        "slice-page-char",
        "slice-page-explorer",
        "slice-page-qc",
      ].forEach((id) => {
        const el = doc.getElementById(id);
        if (el) el.addEventListener("change", updateSlicePreviewCount);
      });

      const applyActiveFiltersEl = doc.getElementById(
        "slice-apply-active-filters",
      );
      if (applyActiveFiltersEl) {
        applyActiveFiltersEl.addEventListener("change", () => {
          if (!userCustomizedResources) {
            selectedSliceResources.clear();
            getPageDefaultResources().forEach((r) =>
              selectedSliceResources.add(r),
            );
            syncHiddenResourceSelect();
            renderSliceModalResourceCheckboxes();
          }
          updateSlicePreviewCount();
        });
      }

      ["btn-close-slice-modal", "btn-cancel-slice-modal"].forEach((id) => {
        const el = doc.getElementById(id);
        if (el && sliceModal) {
          el.addEventListener("click", () =>
            sliceModal.classList.add("hidden"),
          );
        }
      });

      const downloadSliceCsvModalBtn = doc.getElementById(
        "btn-download-slice-csv-modal",
      );
      if (downloadSliceCsvModalBtn && sliceModal) {
        downloadSliceCsvModalBtn.addEventListener("click", () => {
          const latestPayload = refreshResourcesFromPayload();
          const targetResList = getSelectedSliceResourcesList();
          const qcSt = getSelectedSliceQcStatuses();
          const maskEl = doc.getElementById("slice-mask-analyst");
          const maskAnalyst = maskEl ? maskEl.checked : true;
          const ef = getPageActiveExtraFilters();
          const pages = getSelectedSlicePages();
          const slicedBundle = buildClientSideSlicedBundle(
            latestPayload,
            targetResList,
            qcSt,
            maskAnalyst,
            ef,
            pages,
          );
          downloadSlicedBundleAsCsv(
            slicedBundle,
            slicedBundle.slice_resources,
            qcSt,
          );
          if (window && typeof window.showQcToast === "function") {
            window.showQcToast(
              `Downloaded ${slicedBundle.rows.length} sliced records (.csv) across ${slicedBundle.slice_resources.length} resource(s)`,
              "pass",
            );
          }
        });
      }

      const confirmSliceBtn = doc.getElementById("btn-confirm-slice-export");
      if (confirmSliceBtn && sliceModal) {
        confirmSliceBtn.addEventListener("click", async () => {
          const latestPayload = refreshResourcesFromPayload();
          const targetResList = getSelectedSliceResourcesList();
          const qcSt = getSelectedSliceQcStatuses();
          const maskEl = doc.getElementById("slice-mask-analyst");
          const maskAnalyst = maskEl ? maskEl.checked : true;
          const ef = getPageActiveExtraFilters();
          const selectedPages = getSelectedSlicePages();
          const slicedBundle = buildClientSideSlicedBundle(
            latestPayload,
            targetResList,
            qcSt,
            maskAnalyst,
            ef,
            selectedPages,
          );
          const defaultRes =
            slicedBundle.slice_resources[0] || activeResourcesList[0] || "";

          // Close all modals & popovers so the active tab dismisses the modal and offline outerHTML never opens with a popup
          [
            "modal-export-slice",
            "modal-report-bug",
            "modal-analyst-signin",
            "modal-submit-finding",
          ].forEach((id) => {
            const m = doc.getElementById(id);
            if (m && m.classList) m.classList.add("hidden");
          });
          [
            "panel-popover-resources",
            "panel-popover-params",
            "panel-popover-samples",
            "panel-popover-methods",
            "audit-flag-show-me-popover",
            "click-audit-popover",
            "hover-tooltip",
          ].forEach((id) => {
            const p = doc.getElementById(id);
            if (p && p.classList) p.classList.add("hidden");
          });

          const labelStr = String(currentPageLabel || "");
          const currentPageKey = labelStr.includes("Page 3")
            ? "explorer"
            : labelStr.includes("Page 2")
              ? "qc"
              : "char";
          const pageFileMap = {
            char: "resource_analysis_dashboard.html",
            qc: "resource_qc_outlier_dashboard.html",
            explorer: "resource_explorer_dashboard.html",
          };
          const existingBundled = getBundledSlicePagesMap() || {};
          const fetchFn =
            window && typeof window.fetch === "function"
              ? window.fetch.bind(window)
              : root && typeof root.fetch === "function"
                ? root.fetch.bind(root)
                : typeof fetch === "function"
                  ? fetch
                  : null;
          const activeLocation =
            (window && window.location) ||
            (root && root.location) ||
            (typeof location !== "undefined" ? location : null);
          const isHttpOrigin = Boolean(
            fetchFn &&
            activeLocation &&
            (activeLocation.protocol === "http:" ||
              activeLocation.protocol === "https:"),
          );
          const assetFetchImpl = isHttpOrigin
            ? fetchFn
            : activeLocation && activeLocation.protocol === "file:"
              ? async function () {
                  return { ok: false, status: 0 };
                }
              : undefined;

          async function buildCleanStandalonePageHtml(pKey) {
            if (!pageFileMap[pKey]) return null;
            let rawShellHtml = null;

            // 1. Portal / HTTP(S) mode: fetch pristine unrendered HTML shell (including currentPageKey!)
            if (isHttpOrigin) {
              try {
                const resp = await fetchFn(pageFileMap[pKey], {
                  cache: "no-store",
                  credentials: "same-origin",
                });
                if (resp && resp.ok) {
                  rawShellHtml = await resp.text();
                }
              } catch (_e) {}
            }

            // 2. Pre-bundled clean standalone page template
            if (typeof rawShellHtml !== "string" && existingBundled[pKey]) {
              rawShellHtml = existingBundled[pKey];
            }

            // 3. Offline file:// (or fetch-failure) fallback for currentPageKey with reversible DOM sanitization
            if (typeof rawShellHtml !== "string" && pKey === currentPageKey) {
              rawShellHtml = captureSanitizedDocumentOuterHtml(
                doc,
                currentPageKey,
              );
            }

            if (typeof rawShellHtml !== "string" || rawShellHtml.length === 0) {
              return null;
            }
            const injectedPageHtml = injectSlicedBundleIntoHtml(
              rawShellHtml,
              slicedBundle,
              defaultRes,
            );
            return await inlineExternalAssetsForStandaloneSlice(
              injectedPageHtml,
              assetFetchImpl,
            );
          }

          const pagesMap = {};
          for (let i = 0; i < selectedPages.length; i++) {
            const pKey = selectedPages[i];
            const builtHtml = await buildCleanStandalonePageHtml(pKey);
            if (typeof builtHtml === "string" && builtHtml.length > 0) {
              pagesMap[pKey] = builtHtml;
            }
          }
          if (Object.keys(pagesMap).length === 0) {
            const fallbackHtml =
              await buildCleanStandalonePageHtml(currentPageKey);
            if (typeof fallbackHtml === "string" && fallbackHtml.length > 0) {
              pagesMap[currentPageKey] = fallbackHtml;
            }
          }

          const entryPageKey =
            selectedPages.includes(currentPageKey) && pagesMap[currentPageKey]
              ? currentPageKey
              : pagesMap[selectedPages[0]]
                ? selectedPages[0]
                : Object.keys(pagesMap)[0] || currentPageKey;
          const finalDoc = appendBundledPagesScript(
            pagesMap[entryPageKey] || "",
            pagesMap,
          );

          const slug = buildSliceFilenameSlug(slicedBundle.slice_resources);
          const qcSlug = qcSt.join("_");
          const blob = new Blob([finalDoc], {
            type: "text/html;charset=utf-8;",
          });
          const url = URL.createObjectURL(blob);
          const a = doc.createElement("a");
          a.href = url;
          a.download = `${slug}_collaborator_slice_${qcSlug}.html`;
          doc.body.appendChild(a);
          a.click();
          doc.body.removeChild(a);
          URL.revokeObjectURL(url);
          if (window && typeof window.showQcToast === "function") {
            window.showQcToast(
              `Downloaded standalone collaborator slice (.html) across ${slicedBundle.slice_resources.length} resource(s) (${slicedBundle.rows.length} obs)`,
              "pass",
            );
          }
        });
      }

      if (window && typeof window.initAnalystSignInBar === "function") {
        window.initAnalystSignInBar();
      }
      if (window && typeof window.initSubmitFindingModal === "function") {
        window.initSubmitFindingModal(activeResourcesList);
      }
    }
    window.initSliceAndBugModals = initSliceAndBugModals;

    return {
      openSliceExportModal: openSliceExportModal,
      initSliceAndBugModals: initSliceAndBugModals,
    };
  },
);
