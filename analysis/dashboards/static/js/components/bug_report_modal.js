/* BioCirV Component: Standalone & Suite-Wide Report a Bug / GitHub Issue Modal (Resolves #536) (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.bugReportModal = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.bugReportModal = api;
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

    var domainDefsMod =
      root && root.buildGitHubBugIssueUrl
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/domain_defs.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var buildGitHubBugIssueUrl =
      domainDefsMod.buildGitHubBugIssueUrl ||
      function (opts) {
        const o = opts || {};
        const params = new URLSearchParams({
          title: o.title || "BioCirV Dashboard Bug Report",
          labels: "bug,dashboard-qc",
          body: o.description || "",
        });
        return `https://github.com/sustainability-software-lab/ca-biositing/issues/new?${params.toString()}`;
      };

    var escapeHtml =
      domainDefsMod.escapeHtml ||
      function (s) {
        return String(s ?? "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      };

    var activeBugPageLabel = "BioCirV Dashboard";
    var activeBugModalOpts = {};

    function resolveDoc(customDoc) {
      if (customDoc) return customDoc;
      if (typeof document !== "undefined" && document) return document;
      if (root && root.document) return root.document;
      return null;
    }

    function getBugDiagnosticsObject(pageLabelOverride, optsOverride) {
      const doc = resolveDoc();
      const opts = optsOverride || activeBugModalOpts || {};
      const pageLabel =
        pageLabelOverride ||
        activeBugPageLabel ||
        (doc && doc.title) ||
        "BioCirV Dashboard";

      if (typeof opts.getDiagnostics === "function") {
        const customDiag = opts.getDiagnostics(pageLabel) || {};
        return {
          page: customDiag.page || pageLabel,
          resource: customDiag.resource || "all",
          domainTab: customDiag.domainTab || "overview",
          qcFilter: customDiag.qcFilter || "pass",
          queryString:
            customDiag.queryString ||
            (window && window.location && window.location.search) ||
            "(none)",
          ...customDiag,
        };
      }

      const pageState =
        typeof state !== "undefined" && state
          ? state
          : root && root.state
            ? root.state
            : null;
      const selFilters =
        typeof selectedFilters !== "undefined" && selectedFilters
          ? selectedFilters
          : root && root.selectedFilters
            ? root.selectedFilters
            : null;
      const chkSet =
        typeof checkedSet !== "undefined" && checkedSet
          ? checkedSet
          : root && root.checkedSet
            ? root.checkedSet
            : null;
      const curDom =
        typeof currentDomain !== "undefined"
          ? currentDomain
          : root && root.currentDomain !== undefined
            ? root.currentDomain
            : undefined;

      const activeRes =
        (pageState && (pageState.resource || pageState.primaryResource)) ||
        (selFilters && selFilters.resources && selFilters.resources.size
          ? Array.from(selFilters.resources).slice(0, 4).join(", ")
          : "") ||
        (chkSet && chkSet.resources && chkSet.resources.size
          ? Array.from(chkSet.resources).slice(0, 4).join(", ")
          : "all");
      const activeDomain =
        (pageState &&
          (pageState.tab ||
            pageState.domain ||
            pageState.subtab ||
            pageState.activeQueueTab ||
            pageState.activeTab)) ||
        (curDom !== undefined ? curDom : "overview");
      const filterStatusEl = doc ? doc.getElementById("filter-status") : null;
      const activeQc =
        (pageState &&
          (pageState.qc_status ||
            pageState.portalQcFilter ||
            pageState.qcFilter)) ||
        (filterStatusEl && filterStatusEl.value) ||
        "pass";
      return {
        page: pageLabel,
        resource: activeRes,
        domainTab: activeDomain,
        qcFilter: activeQc,
        queryString:
          (window && window.location && window.location.search) || "(none)",
      };
    }
    window.getBugDiagnosticsObject = getBugDiagnosticsObject;

    function openBugReportModal() {
      const doc = resolveDoc();
      if (!doc) return null;
      const modalEl = doc.getElementById("modal-report-bug");
      if (!modalEl) return null;
      const diag = getBugDiagnosticsObject();
      const diagEl = doc.getElementById("bug-modal-diagnostics");
      if (diagEl) {
        if (
          activeBugModalOpts &&
          typeof activeBugModalOpts.formatDiagnostics === "function"
        ) {
          diagEl.textContent = activeBugModalOpts.formatDiagnostics(diag);
        } else {
          diagEl.textContent = `Page: ${diag.page}\nResource: ${diag.resource}\nActive Tab/Domain: ${diag.domainTab}\nActive QC Filter: ${diag.qcFilter}\nQuery: ${diag.queryString}`;
        }
      }
      const statusEl = doc.getElementById("bug-modal-status");
      if (statusEl && statusEl.classList) {
        statusEl.classList.add("hidden");
      }
      if (modalEl.classList) {
        modalEl.classList.remove("hidden");
      }
      return modalEl;
    }
    window.openBugReportModal = openBugReportModal;

    function closeBugReportModal() {
      const doc = resolveDoc();
      const modalEl = doc ? doc.getElementById("modal-report-bug") : null;
      if (modalEl && modalEl.classList) {
        modalEl.classList.add("hidden");
      }
      return modalEl;
    }
    window.closeBugReportModal = closeBugReportModal;

    function resolveBugApiBase() {
      if (window && window.BIOCIRV_API_BASE) {
        return String(window.BIOCIRV_API_BASE).replace(/\/+$/, "");
      }
      if (
        window &&
        window.location &&
        (window.location.protocol === "http:" ||
          window.location.protocol === "https:") &&
        window.location.origin
      ) {
        return String(window.location.origin).replace(/\/+$/, "");
      }
      return "http://localhost:8000";
    }

    function resolveBugRequestHeaders() {
      const client =
        (window && window.BioCirvQcClient) ||
        (root && root.BioCirvQcClient) ||
        null;
      if (client && typeof client.getHeaders === "function") {
        return client.getHeaders();
      }
      return { "Content-Type": "application/json" };
    }

    function initBugReportModal(pageLabel, opts) {
      if (pageLabel) {
        activeBugPageLabel = String(pageLabel);
      }
      if (opts && typeof opts === "object") {
        activeBugModalOpts = opts;
      }

      const doc = resolveDoc(opts && opts.document);
      if (!doc || typeof doc.getElementById !== "function") {
        return null;
      }

      const bugModal = doc.getElementById("modal-report-bug");
      const openBugBtn = doc.getElementById("btn-open-bug-modal");

      if (!bugModal && !openBugBtn) {
        if (
          doc.readyState === "loading" &&
          typeof doc.addEventListener === "function"
        ) {
          doc.addEventListener(
            "DOMContentLoaded",
            () => initBugReportModal(activeBugPageLabel, activeBugModalOpts),
            { once: true },
          );
        }
        return null;
      }

      if (bugModal && bugModal.classList) {
        bugModal.classList.add("hidden");
      }

      if (openBugBtn && !openBugBtn._biocirvBugOpenBound) {
        openBugBtn._biocirvBugOpenBound = true;
        openBugBtn.addEventListener("click", openBugReportModal);
      }

      if (!bugModal) {
        return null;
      }

      if (!bugModal._biocirvBugBackdropBound) {
        bugModal._biocirvBugBackdropBound = true;
        if (typeof bugModal.addEventListener === "function") {
          bugModal.addEventListener("click", (evt) => {
            if (evt && evt.target === bugModal) {
              closeBugReportModal();
            }
          });
        }
      }

      if (
        typeof doc.addEventListener === "function" &&
        !doc._biocirvBugEscapeBound
      ) {
        doc._biocirvBugEscapeBound = true;
        doc.addEventListener("keydown", (evt) => {
          if (evt && evt.key === "Escape") {
            const activeModal = doc.getElementById("modal-report-bug");
            if (
              activeModal &&
              activeModal.classList &&
              !activeModal.classList.contains("hidden")
            ) {
              closeBugReportModal();
            }
          }
        });
      }

      ["btn-close-bug-modal", "btn-cancel-bug-modal"].forEach((id) => {
        const el = doc.getElementById(id);
        if (el && !el._biocirvBugCloseBound) {
          el._biocirvBugCloseBound = true;
          el.addEventListener("click", () => {
            bugModal.classList.add("hidden");
          });
        }
      });

      const urlBtnIds = ["btn-submit-github-url", "btn-open-github-bug-url"];
      urlBtnIds.forEach((btnId) => {
        const submitUrlBtn = doc.getElementById(btnId);
        if (submitUrlBtn && !submitUrlBtn._biocirvBugUrlBound) {
          submitUrlBtn._biocirvBugUrlBound = true;
          submitUrlBtn.addEventListener("click", () => {
            const diag = getBugDiagnosticsObject();
            const urlBuilder =
              (window && window.buildGitHubBugIssueUrl) ||
              buildGitHubBugIssueUrl;
            const issueUrl = urlBuilder({
              title: (doc.getElementById("bug-modal-title") || {}).value || "",
              category:
                (doc.getElementById("bug-modal-category") || {}).value ||
                "UI / Chart Rendering Bug",
              description:
                (doc.getElementById("bug-modal-desc") || {}).value || "",
              expectedBehavior:
                (doc.getElementById("bug-modal-expected") || {}).value || "",
              ...diag,
            });
            if (window && typeof window.open === "function") {
              window.open(issueUrl, "_blank", "noopener");
            }
            bugModal.classList.add("hidden");
          });
        }
      });

      const apiBtnIds = ["btn-submit-github-api", "btn-submit-bug-api"];
      apiBtnIds.forEach((btnId) => {
        const submitApiBtn = doc.getElementById(btnId);
        if (submitApiBtn && !submitApiBtn._biocirvBugApiBound) {
          submitApiBtn._biocirvBugApiBound = true;
          submitApiBtn.addEventListener("click", async () => {
            const diag = getBugDiagnosticsObject();
            const payload = {
              title:
                (doc.getElementById("bug-modal-title") || {}).value ||
                "BioCirV Dashboard Bug Report",
              category:
                (doc.getElementById("bug-modal-category") || {}).value ||
                "UI / Chart Rendering Bug",
              description:
                (doc.getElementById("bug-modal-desc") || {}).value || "",
              expected_behavior:
                (doc.getElementById("bug-modal-expected") || {}).value || "",
              page: diag.page,
              resource: diag.resource,
              domain_tab: diag.domainTab,
              qc_filter: diag.qcFilter,
              query_string: diag.queryString,
              create_via_api: true,
            };
            const statusEl = doc.getElementById("bug-modal-status");
            if (statusEl) {
              statusEl.className =
                "text-xs font-mono p-2 rounded-lg badge-info";
              statusEl.textContent =
                "⏳ Submitting issue via /v1/qc/github-issue...";
              if (statusEl.classList) statusEl.classList.remove("hidden");
            }
            const fetchFn =
              (activeBugModalOpts && activeBugModalOpts.fetch) ||
              (typeof fetch === "function"
                ? fetch
                : root && typeof root.fetch === "function"
                  ? root.fetch.bind(root)
                  : null);
            try {
              if (fetchFn) {
                const apiBase = resolveBugApiBase();
                const resp = await fetchFn(`${apiBase}/v1/qc/github-issue`, {
                  method: "POST",
                  headers: resolveBugRequestHeaders(),
                  credentials: "include",
                  body: JSON.stringify(payload),
                });
                if (resp && resp.ok) {
                  const data = await resp.json();
                  if (data.created_via_api) {
                    if (statusEl) {
                      statusEl.className =
                        "text-xs font-mono p-2.5 rounded-lg badge-pass";
                      statusEl.innerHTML = `✓ GitHub Issue #${escapeHtml(data.issue_number ?? "")} created &amp; recorded in PostgreSQL QC Ledger (ID #${escapeHtml(data.decision_id ?? "")})! <a href="${escapeHtml(data.issue_url ?? "")}" target="_blank" rel="noopener" class="underline font-bold ml-1">View Issue on GitHub &rarr;</a>`;
                      if (statusEl.classList) {
                        statusEl.classList.remove("hidden");
                      }
                    }
                    if (window && typeof window.showQcToast === "function") {
                      window.showQcToast(
                        `Created GitHub Issue #${data.issue_number ?? ""} & saved to PostgreSQL (ID #${data.decision_id ?? ""})`,
                        "pass",
                      );
                    }
                    return;
                  }
                  if (data.persisted) {
                    const ghFallbackHref = escapeHtml(
                      data.issue_url || data.fallback_url || "",
                    );
                    if (statusEl) {
                      statusEl.className =
                        "text-xs font-mono p-2.5 rounded-lg badge-pass";
                      statusEl.innerHTML = `✓ Issue recorded in PostgreSQL QC Ledger (ID #${escapeHtml(data.decision_id ?? "")}).${ghFallbackHref ? ` <a href="${ghFallbackHref}" target="_blank" rel="noopener" class="underline font-bold ml-1">Optional: Open on GitHub &rarr;</a>` : ""}`;
                      if (statusEl.classList) {
                        statusEl.classList.remove("hidden");
                      }
                    }
                    if (window && typeof window.showQcToast === "function") {
                      window.showQcToast(
                        `Issue recorded in PostgreSQL QC Ledger (ID #${data.decision_id ?? ""})`,
                        "pass",
                      );
                    }
                    return;
                  }
                  if (statusEl) {
                    statusEl.className =
                      "text-xs font-mono p-2.5 rounded-lg badge-warn";
                    statusEl.textContent = `ℹ️ No server GITHUB_TOKEN configured (${data.api_error ?? "using pre-filled URL fallback"}). Opened pre-filled GitHub issue form in a new tab.`;
                    if (statusEl.classList) statusEl.classList.remove("hidden");
                  }
                  if (
                    data.issue_url &&
                    window &&
                    typeof window.open === "function"
                  ) {
                    window.open(data.issue_url, "_blank", "noopener");
                  }
                  return;
                }
              }
            } catch (_err) {
              // Fall back to direct pre-populated GitHub issue URL when running offline
            }
            const urlBuilder =
              (window && window.buildGitHubBugIssueUrl) ||
              buildGitHubBugIssueUrl;
            const fallbackUrl = urlBuilder({
              title: payload.title,
              category: payload.category,
              description: payload.description,
              expectedBehavior: payload.expected_behavior,
              ...diag,
            });
            if (window && typeof window.open === "function") {
              window.open(fallbackUrl, "_blank", "noopener");
            }
            bugModal.classList.add("hidden");
          });
        }
      });

      return bugModal;
    }
    window.initBugReportModal = initBugReportModal;

    return {
      getBugDiagnosticsObject: getBugDiagnosticsObject,
      openBugReportModal: openBugReportModal,
      closeBugReportModal: closeBugReportModal,
      initBugReportModal: initBugReportModal,
    };
  },
);
