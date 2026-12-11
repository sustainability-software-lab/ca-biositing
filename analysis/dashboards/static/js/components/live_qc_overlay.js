/* BioCirV Component: Live Stage 1 QC Decisions Overlay, BroadcastChannel Sync & Analyst Sign-In Bar (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.liveQcOverlay = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.liveQcOverlay = api;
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

    var qcClientMod =
      root && root.BioCirvQcClient
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/qc_client.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    function getQcClient() {
      return (
        (window && window.BioCirvQcClient) ||
        (root && root.BioCirvQcClient) ||
        qcClientMod.BioCirvQcClient ||
        null
      );
    }

    function resolveDoc() {
      if (typeof document !== "undefined" && document) return document;
      if (root && root.document) return root.document;
      return null;
    }

    function resolveActiveBundle() {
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
      return null;
    }

    function resolveEffectiveStage1QcStatus(d) {
      if (!d || typeof d !== "object") return null;
      const revStatus = String(d.review_status || d.status || "").toLowerCase();
      const decStatus = String(
        d.decision_status || d.decision_action || "",
      ).toLowerCase();
      const decCode = String(d.decision || "").toLowerCase();
      const newQc = String(
        d.new_qc_pass || d.new_qc_status || "",
      ).toLowerCase();
      if (
        revStatus === "reverted" ||
        decStatus === "revert" ||
        decStatus === "approve_pass" ||
        decCode === "keep" ||
        newQc === "pass"
      ) {
        return "pass";
      }
      if (
        newQc === "fail" ||
        decStatus === "reject_fail" ||
        decCode === "exclude_qc_fail"
      ) {
        return "fail";
      }
      return null;
    }

    function extractDecisionTargetIds(d) {
      const out = [];
      if (!d || typeof d !== "object") return out;
      if (Array.isArray(d.target_record_ids)) {
        d.target_record_ids.forEach((id) => {
          const clean = String(id || "").trim();
          if (clean) out.push(clean);
        });
      }
      if (Array.isArray(d.record_ids)) {
        d.record_ids.forEach((id) => {
          const clean = String(id || "").trim();
          if (clean) out.push(clean);
        });
      } else if (d.record_ids) {
        String(d.record_ids)
          .split(/[|,]/g)
          .forEach((id) => {
            const clean = String(id || "").trim();
            if (clean) out.push(clean);
          });
      }
      if (d.record_id) {
        String(d.record_id)
          .split(/[|,]/g)
          .forEach((id) => {
            const clean = String(id || "").trim();
            if (clean) out.push(clean);
          });
      }
      return Array.from(new Set(out));
    }

    function applyLiveQcDecisionsOverlay(decisionsInput) {
      let decisions = [];
      if (Array.isArray(decisionsInput)) {
        decisions = decisionsInput;
      } else if (decisionsInput && typeof decisionsInput === "object") {
        decisions = Object.entries(decisionsInput).map(([rid, val]) => {
          if (val && typeof val === "object") {
            return { ...val, record_id: val.record_id || rid };
          }
          return { record_id: rid, new_qc_pass: String(val || "") };
        });
      } else {
        return { overlaidCount: 0, failCount: 0, totalDecisions: 0 };
      }

      const sorted = [...decisions].sort((a, b) => {
        const ta = String(
          (a && (a.updated_at || a.reviewed_at || a.created_at)) || "",
        );
        const tb = String(
          (b && (b.updated_at || b.reviewed_at || b.created_at)) || "",
        );
        return ta.localeCompare(tb);
      });

      const recordQcOverlay = new Map();
      sorted.forEach((d) => {
        const effQc = resolveEffectiveStage1QcStatus(d);
        if (!effQc) return;
        const recIds = extractDecisionTargetIds(d);
        recIds.forEach((rid) => {
          recordQcOverlay.set(rid, effQc);
        });
      });

      let overlaidCount = 0;
      let failCount = 0;

      const allRecordsRef =
        typeof ALL_RECORDS !== "undefined" && Array.isArray(ALL_RECORDS)
          ? ALL_RECORDS
          : root && Array.isArray(root.ALL_RECORDS)
            ? root.ALL_RECORDS
            : null;
      if (allRecordsRef) {
        allRecordsRef.forEach((r) => {
          if (!r || !r.record_id) return;
          if (!r._baseline_qc_status) {
            r._baseline_qc_status = r.qc_status || "pass";
          }
          const overQc = recordQcOverlay.get(String(r.record_id));
          if (!overQc) return;
          overlaidCount += 1;
          if (overQc === "fail") failCount += 1;
          r.qc_status = overQc;
          r.qc_pass = overQc;
          r.portal_compliant = overQc === "pass" && !r.resource_portal_excluded;
        });
      }

      const allRowsRef =
        typeof ALL_ROWS !== "undefined" && Array.isArray(ALL_ROWS)
          ? ALL_ROWS
          : root && Array.isArray(root.ALL_ROWS)
            ? root.ALL_ROWS
            : null;
      if (allRowsRef) {
        let explorerChanged = 0;
        allRowsRef.forEach((r) => {
          if (!r || !r.record_id) return;
          if (!r._baseline_qc_status) {
            r._baseline_qc_status = r.qc_pass || r.qc_status || "pass";
          }
          if (!r._baseline_data_status) {
            r._baseline_data_status = r.data_status || "Portal Compliant";
          }
          const overQc = recordQcOverlay.get(String(r.record_id));
          if (!overQc) return;
          overlaidCount += 1;
          if (overQc === "fail") failCount += 1;
          const nextDataStatus =
            overQc === "fail"
              ? "Raw"
              : overQc === "pass"
                ? "Portal Compliant"
                : r._baseline_data_status;
          if (
            r.qc_pass !== overQc ||
            r.qc_status !== overQc ||
            r.data_status !== nextDataStatus
          ) {
            r.qc_pass = overQc;
            r.qc_status = overQc;
            r.data_status = nextDataStatus;
            explorerChanged += 1;
          }
        });
        let refreshedPublicAnnotations = false;
        if (
          explorerChanged > 0 &&
          window &&
          typeof window.refreshPublicReleaseAnnotations === "function"
        ) {
          try {
            window.refreshPublicReleaseAnnotations();
            refreshedPublicAnnotations = true;
          } catch (_e) {}
        }
        const applyFiltersFn =
          typeof applyFilters === "function"
            ? applyFilters
            : root && typeof root.applyFilters === "function"
              ? root.applyFilters
              : null;
        if (explorerChanged > 0 && applyFiltersFn) {
          try {
            applyFiltersFn();
          } catch (_e) {}
        }
        if (refreshedPublicAnnotations) {
          root._biocirvRefreshedPubRelInOverlay = true;
        }
      }

      const activeBundle = resolveActiveBundle();
      if (activeBundle && Array.isArray(activeBundle.rows)) {
        const countFromBundleRows = !allRecordsRef && !allRowsRef;
        const hasDictQc =
          Array.isArray(activeBundle.str_cols) &&
          activeBundle.dicts &&
          Array.isArray(activeBundle.dicts.qc_status);
        const qcColPos = hasDictQc
          ? activeBundle.str_cols.indexOf("qc_status") + 1
          : 0;
        activeBundle.rows.forEach((row) => {
          if (!row) return;
          if (typeof row === "object" && !Array.isArray(row)) {
            const rid = String(row.record_id ?? row.id ?? "");
            if (!rid) return;
            if (!row._baseline_qc_status) {
              row._baseline_qc_status = row.qc_status || row.qc_pass || "pass";
            }
            const overQc = recordQcOverlay.get(rid);
            if (!overQc) return;
            if (countFromBundleRows) {
              overlaidCount += 1;
              if (overQc === "fail") failCount += 1;
            }
            row.qc_status = overQc;
            row.qc_pass = overQc;
            if ("portal_compliant" in row) {
              row.portal_compliant =
                overQc === "pass" && !row.resource_portal_excluded;
            }
            return;
          }
          if (!Array.isArray(row)) return;
          if (hasDictQc && qcColPos > 0) {
            if (row.length <= qcColPos) return;
            const rid = String(row[0] ?? "");
            if (!rid) return;
            const overQc = recordQcOverlay.get(rid);
            if (!overQc) return;
            if (countFromBundleRows) {
              overlaidCount += 1;
              if (overQc === "fail") failCount += 1;
            }
            let dictIdx = activeBundle.dicts.qc_status.indexOf(overQc);
            if (dictIdx === -1) {
              activeBundle.dicts.qc_status.push(overQc);
              dictIdx = activeBundle.dicts.qc_status.length - 1;
            }
            row[qcColPos] = dictIdx;
          }
        });
      }

      if (
        activeBundle &&
        activeBundle.insights &&
        typeof activeBundle.insights === "object"
      ) {
        Object.values(activeBundle.insights).forEach((ins) => {
          const byTab =
            ins && ins.outlier_screening && ins.outlier_screening.by_tab;
          if (!byTab || typeof byTab !== "object") return;
          let totalFlaggedActive = 0;
          let anyResourceOverlaid = false;
          Object.values(byTab).forEach((tabObj) => {
            const groups =
              (tabObj && (tabObj.replicate_groups || tabObj.groups)) || null;
            if (!Array.isArray(groups)) return;
            let tabFlaggedActive = 0;
            let anyTabOverlaid = false;
            groups.forEach((g) => {
              if (!Array.isArray(g.replicates)) return;
              let passCnt = 0;
              let failCnt = 0;
              let anyOverlaid = false;
              const passVals = [];
              const allVals = [];
              g.replicates.forEach((rep) => {
                if (!rep._baseline_qc) rep._baseline_qc = rep.qc || "pass";
                const overQc = recordQcOverlay.get(String(rep.id || ""));
                if (overQc) {
                  anyOverlaid = true;
                  anyTabOverlaid = true;
                  anyResourceOverlaid = true;
                }
                rep.qc = overQc || rep._baseline_qc;
                if (rep.qc === "fail") {
                  failCnt += 1;
                } else {
                  passCnt += 1;
                  if (typeof rep.val === "number" && !Number.isNaN(rep.val)) {
                    passVals.push(rep.val);
                  }
                }
                if (typeof rep.val === "number" && !Number.isNaN(rep.val)) {
                  allVals.push(rep.val);
                }
              });
              g.qc_pass_count = passCnt;
              g.qc_fail_count = failCnt;
              g.qc_mixed = passCnt > 0 && failCnt > 0;
              const activeVals = passVals.length > 0 ? passVals : allVals;
              if (activeVals.length > 0) {
                const meanVal =
                  activeVals.reduce((s, v) => s + v, 0) / activeVals.length;
                g.mean = meanVal;
                if (activeVals.length > 1) {
                  const variance =
                    activeVals.reduce(
                      (s, v) => s + Math.pow(v - meanVal, 2),
                      0,
                    ) /
                    (activeVals.length - 1);
                  g.sd = Math.sqrt(variance);
                  g.within_sd = g.sd;
                  g.rsd_within_pct =
                    Math.abs(meanVal) > 1e-9
                      ? (g.sd / Math.abs(meanVal)) * 100.0
                      : 0.0;
                } else {
                  g.sd = 0.0;
                  g.within_sd = 0.0;
                  g.rsd_within_pct = 0.0;
                }
              }
              if (g._baseline_raw_dixon === undefined) {
                g._baseline_raw_dixon = Boolean(g.raw_dixon);
              }
              if (anyOverlaid) {
                const rsdNow = g.rsd_within_pct || 0;
                g.raw_rsd20 = rsdNow > 20.0;
                g.raw_rsd10 = rsdNow > 10.0;
                const dixonStillPassing =
                  g._baseline_raw_dixon &&
                  rsdNow >= 10.0 &&
                  (g.dixon_candidate_id
                    ? g.replicates.some(
                        (r) =>
                          String(r.id) === String(g.dixon_candidate_id) &&
                          r.qc !== "fail",
                      )
                    : passCnt > 0);
                g.raw_dixon = Boolean(dixonStillPassing);
                if (passCnt === 0) {
                  g.raw_dixon = false;
                  g.raw_proximate_sum = false;
                  g.active_proximate_sum = false;
                  g.active_flagged = false;
                  g.flagged_active = false;
                } else if (!g.below_cutoff) {
                  g.active_proximate_sum = Boolean(g.raw_proximate_sum);
                  g.active_flagged = Boolean(
                    g.raw_dixon ||
                    g.raw_rsd20 ||
                    g.raw_sd3x ||
                    g.raw_proximate_sum,
                  );
                  g.flagged_active = g.active_flagged;
                }
              }
              if (g.active_flagged || g.flagged_active) {
                tabFlaggedActive += 1;
                totalFlaggedActive += 1;
              }
            });
            if (anyTabOverlaid) {
              tabObj.flagged_active = tabFlaggedActive;
              tabObj.flagged_active_groups = tabFlaggedActive;
              tabObj.flagged_replicate_groups = tabFlaggedActive;
            }
          });
          if (anyResourceOverlaid && ins && ins.outlier_screening) {
            ins.outlier_screening.flagged_active = totalFlaggedActive;
            ins.outlier_screening.flagged_active_groups = totalFlaggedActive;
            ins.outlier_screening.flagged_replicate_groups = totalFlaggedActive;
            if (
              ins.outlier_screening.summary &&
              typeof ins.outlier_screening.summary === "object"
            ) {
              ins.outlier_screening.summary.flagged_active = totalFlaggedActive;
              ins.outlier_screening.summary.flagged_active_groups =
                totalFlaggedActive;
              ins.outlier_screening.summary.flagged_replicate_groups =
                totalFlaggedActive;
            }
          }
        });
      }

      const doc = resolveDoc();
      const badgeEl = doc ? doc.getElementById("live-qc-overlay-badge") : null;
      if (badgeEl) {
        if (recordQcOverlay.size > 0) {
          badgeEl.classList.remove("hidden");
          badgeEl.textContent = `⚡ Stage 1 Live Overlay: ${recordQcOverlay.size} rec(s) (${failCount} fail)`;
        } else {
          badgeEl.classList.add("hidden");
        }
      }

      if (
        !(root && root._biocirvRefreshedPubRelInOverlay) &&
        window &&
        typeof window.refreshPublicReleaseAnnotations === "function"
      ) {
        try {
          window.refreshPublicReleaseAnnotations();
        } catch (_e) {}
      }
      if (root && root._biocirvRefreshedPubRelInOverlay) {
        delete root._biocirvRefreshedPubRelInOverlay;
      }

      const renderFn =
        typeof render === "function"
          ? render
          : root && typeof root.render === "function"
            ? root.render
            : null;
      if (renderFn) {
        try {
          renderFn();
        } catch (_e) {}
      }
      return {
        overlaidCount,
        failCount,
        totalDecisions: recordQcOverlay.size,
      };
    }
    window.applyLiveQcDecisionsOverlay = applyLiveQcDecisionsOverlay;

    async function refreshLiveQcOverlay(showFeedback) {
      const activeBundle = resolveActiveBundle();
      const isSliceMode = Boolean(
        activeBundle && activeBundle.collaborator_slice_mode,
      );
      const isFileProtocol = Boolean(
        window && window.location && window.location.protocol === "file:",
      );
      const doc = resolveDoc();
      const client = getQcClient();

      if (isSliceMode) {
        if (doc) {
          [
            "btn-refresh-qc-state",
            "btn-tray-to-workbench",
            "btn-finding-export-workbench",
            "nav-page-workbench",
          ].forEach((id) => {
            const el = doc.getElementById(id);
            if (el && el.classList) el.classList.add("hidden");
          });
        }
        return { ok: false, skipped: "collaborator_slice_mode" };
      }
      if (isFileProtocol) {
        try {
          const localDecisions = client ? client.getLocalDecisions() : [];
          if (localDecisions && localDecisions.length) {
            applyLiveQcDecisionsOverlay(localDecisions);
          }
        } catch (_e) {}
        return { ok: false, skipped: "file_protocol" };
      }

      const refreshBtn = doc
        ? doc.getElementById("btn-refresh-qc-state")
        : null;
      if (refreshBtn && showFeedback) {
        refreshBtn.textContent = "↻ Syncing QC...";
      }

      const id = client ? client.getAnalystIdentity() : { apiBase: "" };
      const candidateUrls = ["/v1/qc/decisions?limit=500"];
      if (id.apiBase) {
        candidateUrls.push(`${id.apiBase}/v1/qc/decisions?limit=500`);
      }

      const fetchFn =
        typeof fetch === "function"
          ? fetch
          : root && typeof root.fetch === "function"
            ? root.fetch.bind(root)
            : null;

      if (fetchFn && client) {
        for (const url of candidateUrls) {
          try {
            const resp = await fetchFn(url, {
              method: "GET",
              headers: client.getHeaders(),
              credentials: "include",
            });
            if (resp && resp.ok) {
              const data = await resp.json();
              const apiDecisions = Array.isArray(data.decisions)
                ? data.decisions
                : [];
              apiDecisions.forEach((d) => client.upsertLocalDecision(d));
              const merged = client.getLocalDecisions();
              const stats = applyLiveQcDecisionsOverlay(
                merged.length ? merged : apiDecisions,
              );
              if (refreshBtn) {
                refreshBtn.textContent = showFeedback
                  ? `✓ QC Synced (${stats.totalDecisions})`
                  : "↻ Refresh QC State";
                if (showFeedback) {
                  setTimeout(() => {
                    refreshBtn.textContent = "↻ Refresh QC State";
                  }, 2000);
                }
              }
              return { ok: true, source: "api", ...stats };
            }
          } catch (_e) {}
        }
      }

      try {
        const localDecisions = client ? client.getLocalDecisions() : [];
        const stats = applyLiveQcDecisionsOverlay(localDecisions);
        if (refreshBtn) refreshBtn.textContent = "↻ Refresh QC State";
        return { ok: true, source: "local", ...stats };
      } catch (_e) {
        if (refreshBtn) refreshBtn.textContent = "↻ Refresh QC State";
        return { ok: false, source: "none" };
      }
    }
    window.refreshLiveQcOverlay = refreshLiveQcOverlay;

    try {
      if (typeof BroadcastChannel !== "undefined") {
        const qcDecisionChannel = new BroadcastChannel("biocirv_qc_decisions");
        qcDecisionChannel.onmessage = (evt) => {
          if (evt && evt.data && evt.data.type === "qc_decision_saved") {
            window.refreshLiveQcOverlay(false);
          }
        };
        if (typeof qcDecisionChannel.unref === "function") {
          qcDecisionChannel.unref();
        }
      }
    } catch (_e) {}

    function renderAnalystBadge() {
      const doc = resolveDoc();
      const btn = doc ? doc.getElementById("btn-open-signin-modal") : null;
      const client = getQcClient();
      if (!btn || !client) return;
      const id = client.getAnalystIdentity();
      const confirmed = client.hasConfirmedIdentity();
      const labelEmail = id.email || "guest";
      btn.textContent = confirmed
        ? `🔐 ${id.email}`
        : `🔐 Sign In (${labelEmail})`;
    }
    window.renderAnalystBadge = renderAnalystBadge;

    function initAnalystSignInBar() {
      const doc = resolveDoc();
      const client = getQcClient();
      if (!doc || !client) return;

      const bugBtn = doc.getElementById("btn-open-bug-modal");
      const signinModal = doc.getElementById("modal-analyst-signin");
      if (
        bugBtn &&
        bugBtn.parentElement &&
        !doc.getElementById("btn-open-signin-modal")
      ) {
        const signInBtn = doc.createElement("button");
        signInBtn.id = "btn-open-signin-modal";
        signInBtn.className =
          "px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:border-[var(--primary)] transition-colors";
        signInBtn.title =
          "Analyst Identity & Google Sign-In for QC Review Queue";
        bugBtn.parentElement.insertBefore(signInBtn, bugBtn.nextSibling);
      }

      renderAnalystBadge();
      if (window && typeof window.addEventListener === "function") {
        window.addEventListener("biocirv:analyst-changed", renderAnalystBadge);
      }
      if (typeof client.hydrateSessionIdentity === "function") {
        client.hydrateSessionIdentity();
      }

      const openSigninBtn = doc.getElementById("btn-open-signin-modal");
      if (openSigninBtn && signinModal && !openSigninBtn._biocirvSigninBound) {
        openSigninBtn._biocirvSigninBound = true;
        openSigninBtn.addEventListener("click", async () => {
          const id = client.getAnalystIdentity();
          const emailInput = doc.getElementById("signin-analyst-email");
          const nameInput = doc.getElementById("signin-analyst-name");
          const apiInput = doc.getElementById("signin-api-base");
          const statusEl = doc.getElementById("signin-sync-status");
          if (emailInput) emailInput.value = id.email;
          if (nameInput) nameInput.value = id.name;
          if (apiInput) apiInput.value = id.apiBase;
          if (statusEl && !client._pendingSignInCallback) {
            statusEl.textContent =
              "Checking connection to /v1/qc/auth/config...";
          }
          signinModal.classList.remove("hidden");

          const fetchFn =
            typeof fetch === "function"
              ? fetch
              : root && typeof root.fetch === "function"
                ? root.fetch.bind(root)
                : null;
          const candidateUrls = [];
          if (
            window &&
            window.location &&
            (window.location.protocol === "http:" ||
              window.location.protocol === "https:")
          ) {
            candidateUrls.push("/v1/qc/auth/config");
          }
          if (id.apiBase) {
            candidateUrls.push(`${id.apiBase}/v1/qc/auth/config`);
          }
          if (fetchFn) {
            for (const cfgUrl of candidateUrls) {
              try {
                const resp = await fetchFn(cfgUrl, {
                  headers: client.getHeaders(),
                });
                if (resp && resp.ok) {
                  const cfg = await resp.json();
                  if (statusEl && !client._pendingSignInCallback) {
                    const signedEmail =
                      (cfg &&
                        cfg.current_analyst &&
                        cfg.current_analyst.email) ||
                      id.email ||
                      "guest";
                    statusEl.textContent = `🟢 Live API connected (${id.apiBase}) · Signed in as ${signedEmail}`;
                  }
                  return;
                }
              } catch (_e) {}
            }
          }
          if (statusEl && !client._pendingSignInCallback) {
            statusEl.textContent = `🟡 Offline / Standalone HTML Mode — decisions & assignments are cached locally in browser storage until connected to ${id.apiBase}.`;
          }
        });
      }

      ["btn-close-signin-modal", "btn-cancel-signin-modal"].forEach((id) => {
        const el = doc.getElementById(id);
        if (el && signinModal && !el._biocirvSigninCloseBound) {
          el._biocirvSigninCloseBound = true;
          el.addEventListener("click", () => {
            client._pendingSignInCallback = null;
            signinModal.classList.add("hidden");
          });
        }
      });

      const saveSigninBtn = doc.getElementById("btn-save-signin-modal");
      if (
        saveSigninBtn &&
        signinModal &&
        !saveSigninBtn._biocirvSigninSaveBound
      ) {
        saveSigninBtn._biocirvSigninSaveBound = true;
        saveSigninBtn.addEventListener("click", () => {
          const emailVal = (
            (doc.getElementById("signin-analyst-email") || {}).value || ""
          )
            .trim()
            .toLowerCase();
          const nameVal = (
            (doc.getElementById("signin-analyst-name") || {}).value || ""
          ).trim();
          const apiVal =
            (doc.getElementById("signin-api-base") || {}).value ||
            "http://localhost:8000";
          const saved = client.setAnalystIdentity({
            email: emailVal,
            name: nameVal,
            apiBase: apiVal,
          });
          signinModal.classList.add("hidden");
          if (window && typeof window.showQcToast === "function") {
            window.showQcToast(`Signed in as ${saved.email}`, "pass");
          }
          if (typeof client._pendingSignInCallback === "function") {
            const cb = client._pendingSignInCallback;
            client._pendingSignInCallback = null;
            cb(saved);
          }
        });
      }
    }
    window.initAnalystSignInBar = initAnalystSignInBar;

    return {
      resolveEffectiveStage1QcStatus: resolveEffectiveStage1QcStatus,
      extractDecisionTargetIds: extractDecisionTargetIds,
      applyLiveQcDecisionsOverlay: applyLiveQcDecisionsOverlay,
      refreshLiveQcOverlay: refreshLiveQcOverlay,
      renderAnalystBadge: renderAnalystBadge,
      initAnalystSignInBar: initAnalystSignInBar,
    };
  },
);
