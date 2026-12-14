/* BioCirV Core Two-Stage QC Review API Client, Analyst Identity & Offline Ledger Fallback (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.qcClient = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.qcClient = api;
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
      root && root.canonicalDomainSlug
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("./domain_defs.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var repKeysMod =
      root && root.normalizeReplicateGroupKey
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("./replicate_keys.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

    var canonicalDomainSlug =
      domainDefsMod.canonicalDomainSlug ||
      function (s) {
        return (
          String(s || "")
            .trim()
            .toLowerCase() || "unknown"
        );
      };
    var groupContextLabel =
      repKeysMod.groupContextLabel ||
      function () {
        return "unassigned";
      };
    var computeCanonicalMethodSignature =
      repKeysMod.computeCanonicalMethodSignature || groupContextLabel;
    var normalizeReplicateGroupKey =
      repKeysMod.normalizeReplicateGroupKey ||
      function () {
        return "";
      };
    var matchesReplicateGroupKey =
      repKeysMod.matchesReplicateGroupKey ||
      function (a, b) {
        return Boolean(a && b && a === b);
      };
    var getOutlierSummary =
      repKeysMod.getOutlierSummary ||
      function () {
        return {};
      };

    const ANALYST_IDENTITY_STORAGE_KEY = "biocirv_analyst_identity_v1";
    const LOCAL_DECISIONS_STORAGE_KEY = "biocirv_qc_decisions_ledger_v1";
    const PAGE2_DECISIONS_STORAGE_KEY = "biocirv_qc_decisions_v1";

    const PLACEHOLDER_ANALYST_EMAILS = [
      "unassigned",
      "none",
      "null",
      "anonymous",
      "guest",
      "local.analyst@lbl.gov",
      "analyst@lbl.gov",
      "explorer interactive reviewer",
      "local analyst",
    ];

    function resolveDoc() {
      if (typeof document !== "undefined" && document) return document;
      if (root && root.document) return root.document;
      return null;
    }

    function getStorage() {
      try {
        if (window && window.localStorage) return window.localStorage;
      } catch (_e) {}
      try {
        if (typeof localStorage !== "undefined" && localStorage) {
          return localStorage;
        }
      } catch (_e2) {}
      try {
        if (root && root.localStorage) return root.localStorage;
      } catch (_e3) {}
      return null;
    }

    function dispatchWindowEvent(eventName, detail) {
      if (!window || typeof window.dispatchEvent !== "function") return;
      try {
        const EvtCtor =
          typeof CustomEvent === "function"
            ? CustomEvent
            : window.CustomEvent || null;
        if (EvtCtor) {
          window.dispatchEvent(new EvtCtor(eventName, { detail: detail }));
        }
      } catch (_e) {}
    }

    function showQcToast(message, variant) {
      const doc = resolveDoc();
      if (!doc || !doc.body) return;
      let container = doc.getElementById("biocirv-toast-container");
      if (!container) {
        container = doc.createElement("div");
        container.id = "biocirv-toast-container";
        container.className =
          "fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-md";
        doc.body.appendChild(container);
      }
      const toast = doc.createElement("div");
      const badgeCls =
        variant === "fail"
          ? "badge-fail"
          : variant === "warn"
            ? "badge-warn"
            : variant === "info"
              ? "badge-info"
              : "badge-pass";
      toast.className = `px-3.5 py-2.5 rounded-xl shadow-xl border border-[var(--border)] text-xs font-mono ${badgeCls} transition-opacity duration-300`;
      toast.innerHTML = message;
      container.appendChild(toast);
      setTimeout(() => {
        if (toast.style) toast.style.opacity = "0";
        setTimeout(() => {
          if (toast.parentElement) toast.parentElement.removeChild(toast);
        }, 300);
      }, 4500);
    }
    window.showQcToast = showQcToast;

    function isPlaceholderAnalystEmail(raw) {
      const s = String(raw || "")
        .trim()
        .toLowerCase();
      return !s || PLACEHOLDER_ANALYST_EMAILS.includes(s);
    }
    window.isPlaceholderAnalystEmail = isPlaceholderAnalystEmail;

    function getDefaultAssigneeEmail(existingEmail) {
      const cleanExisting = String(existingEmail || "").trim();
      if (!isPlaceholderAnalystEmail(cleanExisting)) {
        return cleanExisting;
      }
      if (
        window &&
        !isPlaceholderAnalystEmail(window.__BIOCIRV_SESSION_ANALYST_EMAIL__)
      ) {
        return String(window.__BIOCIRV_SESSION_ANALYST_EMAIL__).trim();
      }
      try {
        if (
          typeof BioCirvQcClient !== "undefined" &&
          typeof BioCirvQcClient.getAnalystIdentity === "function"
        ) {
          const id = BioCirvQcClient.getAnalystIdentity();
          const email = String((id && id.email) || "").trim();
          if (!isPlaceholderAnalystEmail(email)) {
            return email;
          }
        }
      } catch (_e) {}
      const storage = getStorage();
      if (storage) {
        try {
          const rawId = storage.getItem(ANALYST_IDENTITY_STORAGE_KEY);
          if (rawId) {
            const parsedId = JSON.parse(rawId);
            const storedIdEmail = String(
              (parsedId && parsedId.email) || "",
            ).trim();
            if (!isPlaceholderAnalystEmail(storedIdEmail)) {
              return storedIdEmail;
            }
          }
        } catch (_e) {}
        try {
          const stored = String(
            storage.getItem("biocirv_analyst_email") || "",
          ).trim();
          if (!isPlaceholderAnalystEmail(stored)) {
            return stored;
          }
        } catch (_e2) {}
      }
      return "";
    }
    window.getDefaultAssigneeEmail = getDefaultAssigneeEmail;

    const MAX_PG_INT32 = 2147483647;

    function normalizeServerDecisionId(raw) {
      if (raw === null || raw === undefined) return null;
      if (typeof raw !== "number" && typeof raw !== "string") return null;
      const trimmed = String(raw).trim();
      if (!trimmed) return null;
      const n = Number(trimmed);
      if (!Number.isInteger(n) || n <= 0 || n > MAX_PG_INT32) {
        return null;
      }
      return n;
    }
    window.normalizeServerDecisionId = normalizeServerDecisionId;

    const BioCirvQcClient = {
      canonicalDomainSlug,
      groupContextLabel,
      computeCanonicalMethodSignature,
      normalizeReplicateGroupKey,
      matchesReplicateGroupKey,
      getOutlierSummary,
      isPlaceholderAnalystEmail,
      getDefaultAssigneeEmail,
      normalizeServerDecisionId,
      _pendingSignInCallback: null,

      hasConfirmedIdentity() {
        if (
          window &&
          !isPlaceholderAnalystEmail(window.__BIOCIRV_SESSION_ANALYST_EMAIL__)
        ) {
          return true;
        }
        const storage = getStorage();
        if (!storage) return false;
        try {
          const raw = storage.getItem(ANALYST_IDENTITY_STORAGE_KEY);
          if (!raw) return false;
          const parsed = JSON.parse(raw);
          return Boolean(parsed && !isPlaceholderAnalystEmail(parsed.email));
        } catch (_e) {
          return false;
        }
      },

      async hydrateSessionIdentity() {
        const id = this.getAnalystIdentity();
        const urls = [];
        if (
          window &&
          window.location &&
          (window.location.protocol === "http:" ||
            window.location.protocol === "https:")
        ) {
          urls.push("/v1/qc/auth/me");
        }
        if (id && id.apiBase) {
          urls.push(`${id.apiBase}/v1/qc/auth/me`);
        }
        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;
        if (!fetchFn) return "";

        for (const url of urls) {
          try {
            const resp = await fetchFn(url, {
              credentials: "include",
              headers: this.getHeaders(),
            });
            if (resp && resp.ok) {
              const data = await resp.json();
              const sessEmail = String(
                data.email ||
                  (data.analyst && data.analyst.email) ||
                  (data.current_analyst && data.current_analyst.email) ||
                  "",
              )
                .trim()
                .toLowerCase();
              const sessName = String(
                data.name ||
                  (data.analyst && data.analyst.name) ||
                  (data.current_analyst && data.current_analyst.name) ||
                  sessEmail,
              ).trim();
              if (!isPlaceholderAnalystEmail(sessEmail)) {
                if (window) {
                  window.__BIOCIRV_SESSION_ANALYST_EMAIL__ = sessEmail;
                }
                const storage = getStorage();
                if (storage) {
                  try {
                    storage.setItem("biocirv_analyst_email", sessEmail);
                  } catch (_e) {}
                }
                if (isPlaceholderAnalystEmail(id.email)) {
                  this.setAnalystIdentity({
                    email: sessEmail,
                    name: sessName || sessEmail,
                    apiBase: id.apiBase,
                  });
                }
                const doc = resolveDoc();
                if (doc) {
                  [
                    "finding-modal-assigned-email",
                    "click-popover-assignee",
                    "pin-assignee",
                  ].forEach((domId) => {
                    const el = doc.getElementById(domId);
                    if (el && isPlaceholderAnalystEmail(el.value)) {
                      el.value = sessEmail;
                    }
                  });
                }
                return sessEmail;
              }
            }
          } catch (_e) {}
        }
        return "";
      },

      ensureSignedIn(onConfirmedCallback) {
        if (this.hasConfirmedIdentity()) {
          if (typeof onConfirmedCallback === "function") {
            onConfirmedCallback(this.getAnalystIdentity());
          }
          return true;
        }
        this._pendingSignInCallback = onConfirmedCallback || null;
        const doc = resolveDoc();
        const openBtn = doc
          ? doc.getElementById("btn-open-signin-modal")
          : null;
        if (openBtn && typeof openBtn.click === "function") {
          openBtn.click();
          const statusEl = doc.getElementById("signin-sync-status");
          if (statusEl) {
            statusEl.textContent =
              "🔐 Please confirm your Analyst Email Address below to attribute this QC Review approval & Google Sheets write-back.";
          }
          return false;
        }
        if (typeof onConfirmedCallback === "function") {
          onConfirmedCallback(this.getAnalystIdentity());
        }
        return true;
      },

      getAnalystIdentity() {
        const sessionEmail =
          window &&
          !isPlaceholderAnalystEmail(window.__BIOCIRV_SESSION_ANALYST_EMAIL__)
            ? String(window.__BIOCIRV_SESSION_ANALYST_EMAIL__)
                .trim()
                .toLowerCase()
            : "";
        const storage = getStorage();
        if (storage) {
          try {
            const raw = storage.getItem(ANALYST_IDENTITY_STORAGE_KEY);
            if (raw) {
              const parsed = JSON.parse(raw);
              const storedEmail = String(parsed.email || "")
                .trim()
                .toLowerCase();
              const effectiveEmail = !isPlaceholderAnalystEmail(storedEmail)
                ? storedEmail
                : sessionEmail || "";
              return {
                email: effectiveEmail,
                name: (
                  parsed.name || (sessionEmail ? sessionEmail : "")
                ).trim(),
                idToken: parsed.idToken || "",
                apiBase: (
                  parsed.apiBase ||
                  (window && window.BIOCIRV_API_BASE) ||
                  "http://localhost:8000"
                ).replace(/\/+$/, ""),
              };
            }
          } catch (_e) {}
        }
        const storedLegacyEmail = (() => {
          if (!storage) return "";
          try {
            const s = String(storage.getItem("biocirv_analyst_email") || "")
              .trim()
              .toLowerCase();
            return !isPlaceholderAnalystEmail(s) ? s : "";
          } catch (_e) {
            return "";
          }
        })();
        return {
          email: sessionEmail || storedLegacyEmail || "",
          name: sessionEmail || storedLegacyEmail || "",
          idToken: "",
          apiBase: (
            (window && window.BIOCIRV_API_BASE) ||
            "http://localhost:8000"
          ).replace(/\/+$/, ""),
        };
      },

      getUser() {
        return this.getAnalystIdentity();
      },

      setAnalystIdentity(identity) {
        const current = this.getAnalystIdentity();
        const next = {
          email: ((identity && identity.email) || current.email || "")
            .trim()
            .toLowerCase(),
          name: ((identity && identity.name) || current.name || "").trim(),
          idToken:
            identity && identity.idToken !== undefined
              ? identity.idToken
              : current.idToken,
          apiBase: (
            (identity && identity.apiBase) ||
            current.apiBase ||
            "http://localhost:8000"
          ).replace(/\/+$/, ""),
          confirmedAt: new Date().toISOString(),
        };
        if (window) {
          window.BIOCIRV_API_BASE = next.apiBase;
        }
        const storage = getStorage();
        if (storage) {
          try {
            storage.setItem(ANALYST_IDENTITY_STORAGE_KEY, JSON.stringify(next));
          } catch (_e) {}
        }
        dispatchWindowEvent("biocirv:analyst-changed", next);
        dispatchWindowEvent("biocirv-auth-changed", next);
        return next;
      },

      getHeaders() {
        const id = this.getAnalystIdentity();
        const headers = {
          "Content-Type": "application/json",
          "X-Analyst-Email": id.email,
          "X-Analyst-Name": id.name,
        };
        if (id.idToken) {
          headers["Authorization"] = `Bearer ${id.idToken}`;
        }
        return headers;
      },

      getLocalDecisions() {
        const storage = getStorage();
        if (!storage) return [];
        try {
          const raw = storage.getItem(LOCAL_DECISIONS_STORAGE_KEY);
          if (raw) {
            const arr = JSON.parse(raw);
            if (Array.isArray(arr)) return arr;
          }
        } catch (_e) {}
        return [];
      },

      saveLocalDecisions(list) {
        const storage = getStorage();
        if (!storage) return;
        try {
          storage.setItem(
            LOCAL_DECISIONS_STORAGE_KEY,
            JSON.stringify(list || []),
          );
        } catch (_e) {}
      },

      mirrorToPage2DecisionsStore(item) {
        if (!item) return;
        const storage = getStorage();
        if (!storage) return;
        try {
          const raw = storage.getItem(PAGE2_DECISIONS_STORAGE_KEY);
          const store = raw ? JSON.parse(raw) : {};
          const repGroupKey =
            item.replicate_group_key ||
            item.group_key ||
            (item.resource_name ||
            item.prepared_sample_name ||
            item.prepared_sample ||
            item.parameter_name ||
            item.parameter
              ? normalizeReplicateGroupKey(item, item.resource_name)
              : null);
          const key =
            item.decision_key ||
            item.key ||
            ((item.scope === "replicate_group" ||
              item.triage_scope === "group" ||
              (!item.scope && repGroupKey)) &&
            repGroupKey
              ? `grp::${repGroupKey}`
              : item.id
                ? `api::${item.id}`
                : `finding::${Date.now()}`);
          const existing = store[key] || {};
          const normScope =
            item.scope === "finding" || item.scope === "ad_hoc_finding"
              ? "ad_hoc_finding"
              : item.scope === "single" || item.scope === "single_record"
                ? "single_record"
                : "replicate_group";
          const rawAct = String(
            item.decision ||
              item.decision_action ||
              item.new_qc_status ||
              item.new_qc_pass ||
              "",
          )
            .trim()
            .toLowerCase();
          let mappedDecision = existing.decision || "accept_with_note";
          if (
            rawAct === "keep" ||
            rawAct === "approve_pass" ||
            rawAct === "pass" ||
            item.new_qc_pass === "pass" ||
            item.new_qc_status === "pass"
          ) {
            mappedDecision = "keep";
          } else if (rawAct === "trace_ignore") {
            mappedDecision = "trace_ignore";
          } else if (
            rawAct === "re_assay" ||
            rawAct === "needs_retest" ||
            rawAct === "retest"
          ) {
            mappedDecision = "re_assay";
          } else if (
            rawAct === "exclude_qc_fail" ||
            rawAct === "flag_fail" ||
            rawAct === "reject_fail" ||
            rawAct === "fail" ||
            item.new_qc_pass === "fail" ||
            item.new_qc_status === "fail"
          ) {
            mappedDecision = "exclude_qc_fail";
          } else if (
            rawAct === "accept_with_note" ||
            rawAct === "keep_note" ||
            rawAct === "in_review" ||
            rawAct === "provisional"
          ) {
            mappedDecision = "accept_with_note";
          }
          const nextAssignee =
            item.assigned_to_email !== undefined &&
            item.assigned_to_email !== null &&
            String(item.assigned_to_email).trim() !== ""
              ? String(item.assigned_to_email).trim()
              : existing.assigned_to_email || "";
          const resolvedApiDecisionId =
            normalizeServerDecisionId(item.api_decision_id) ||
            (item.sync_status !== "local_only"
              ? normalizeServerDecisionId(item.id)
              : null) ||
            normalizeServerDecisionId(existing.api_decision_id) ||
            null;
          store[key] = {
            ...existing,
            key,
            replicate_group_key:
              repGroupKey || existing.replicate_group_key || "",
            api_decision_id: resolvedApiDecisionId,
            scope: normScope,
            triage_scope: normScope === "single_record" ? "single" : "group",
            resource_name: item.resource_name || existing.resource_name || "",
            analysis_type: item.analysis_type || existing.analysis_type || "",
            prepared_sample:
              item.prepared_sample_name ||
              item.prepared_sample ||
              existing.prepared_sample ||
              "",
            prep_method: item.prep_method || existing.prep_method || "",
            experiment:
              item.experiment_name ||
              item.experiment ||
              existing.experiment ||
              "",
            record_id: item.record_id || existing.record_id || "",
            record_ids: Array.isArray(item.target_record_ids)
              ? item.target_record_ids.join("|")
              : item.target_record_ids ||
                (Array.isArray(item.record_ids)
                  ? item.record_ids.join("|")
                  : item.record_ids) ||
                item.record_id ||
                existing.record_ids ||
                "",
            parameter:
              item.parameter_name ||
              item.parameter ||
              existing.parameter ||
              "Resource-Level Observation",
            decision: mappedDecision,
            status:
              item.status ||
              (item.decision_status === "resolved" ||
              item.review_status === "resolved"
                ? "approved"
                : item.decision_status ||
                  item.review_status ||
                  existing.status ||
                  "open"),
            note:
              item.review_note ||
              item.rationale_note ||
              item.audit_note ||
              item.note ||
              existing.note ||
              "",
            lab_lineage_note:
              item.lab_lineage_note ||
              item.sample_note ||
              item.prep_notes ||
              existing.lab_lineage_note ||
              "",
            source_label: item.source_label || existing.source_label || "",
            submitted_at:
              item.submitted_at ||
              item.created_at ||
              existing.submitted_at ||
              new Date().toISOString(),
            submitted_by_email:
              item.submitted_by_email ||
              item.analyst_email ||
              existing.submitted_by_email ||
              "",
            assigned_to_email: nextAssignee,
            reviewer_email:
              item.resolved_by_email ||
              item.reviewer_email ||
              item.analyst_email ||
              existing.reviewer_email ||
              "",
            synced_to_gsheet: Boolean(
              item.synced_to_gsheet || existing.synced_to_gsheet,
            ),
            updated_at: (
              item.updated_at ||
              item.submitted_at ||
              item.created_at ||
              new Date().toISOString()
            )
              .slice(0, 19)
              .replace("T", " "),
          };
          storage.setItem(PAGE2_DECISIONS_STORAGE_KEY, JSON.stringify(store));
        } catch (_e) {}
      },

      upsertLocalDecision(item) {
        const list = this.getLocalDecisions();
        const idx = list.findIndex(
          (d) =>
            (item.id && d.id === item.id) ||
            (item.decision_key && d.decision_key === item.decision_key) ||
            (item.record_id &&
              d.record_id === item.record_id &&
              d.scope === item.scope),
        );
        let savedItem = item;
        if (idx >= 0) {
          savedItem = {
            ...list[idx],
            ...item,
            id:
              item.id ||
              list[idx].id ||
              Date.now() + Math.floor(Math.random() * 1000),
            updated_at: new Date().toISOString(),
          };
          list[idx] = savedItem;
        } else {
          savedItem = {
            ...item,
            id: item.id || Date.now() + Math.floor(Math.random() * 1000),
            created_at: item.created_at || new Date().toISOString(),
            updated_at: new Date().toISOString(),
          };
          list.unshift(savedItem);
        }
        this.saveLocalDecisions(list);
        this.mirrorToPage2DecisionsStore(savedItem);
        const storage = getStorage();
        if (storage) {
          try {
            const pendingRaw = storage.getItem("biocirv_pending_qc_decisions");
            const pendingArr = pendingRaw ? JSON.parse(pendingRaw) : [];
            if (Array.isArray(pendingArr)) {
              const pIdx = pendingArr.findIndex(
                (p) =>
                  p &&
                  ((savedItem.id && p.id === savedItem.id) ||
                    (savedItem.replicate_group_key &&
                      p.replicate_group_key === savedItem.replicate_group_key &&
                      p.flag_type === savedItem.flag_type) ||
                    (savedItem.record_id &&
                      p.record_id === savedItem.record_id &&
                      p.flag_type === savedItem.flag_type)),
              );
              if (pIdx >= 0) {
                pendingArr[pIdx] = { ...pendingArr[pIdx], ...savedItem };
              } else {
                pendingArr.unshift(savedItem);
              }
              storage.setItem(
                "biocirv_pending_qc_decisions",
                JSON.stringify(pendingArr.slice(0, 500)),
              );
            }
          } catch (_e) {}
        }
        return list;
      },

      async listDecisions(filters) {
        const f = filters || {};
        const id = this.getAnalystIdentity();
        const params = new URLSearchParams();
        if (f.resource_name) params.set("resource_name", f.resource_name);
        if (f.scope) params.set("scope", f.scope);
        if (f.review_status || f.status) {
          params.set("status", f.review_status || f.status);
        }
        if (f.assigned_to || f.assigned_to_email) {
          params.set("assigned_to", f.assigned_to || f.assigned_to_email);
        }

        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn) {
          try {
            const qs = params.toString();
            const url = qs
              ? `${id.apiBase}/v1/qc/decisions?${qs}`
              : `${id.apiBase}/v1/qc/decisions`;
            const resp = await fetchFn(url, {
              method: "GET",
              headers: this.getHeaders(),
            });
            if (resp && resp.ok) {
              const data = await resp.json();
              const items = data.decisions || data.items || [];
              if (
                Array.isArray(items) &&
                !f.resource_name &&
                !f.scope &&
                !f.review_status &&
                !f.assigned_to_email &&
                !f.assigned_to
              ) {
                this.saveLocalDecisions(items);
                items.forEach((d) => this.mirrorToPage2DecisionsStore(d));
              }
              return {
                ok: true,
                source: "api",
                count: data.count || items.length,
                decisions: items,
              };
            }
          } catch (_e) {}
        }

        let local = this.getLocalDecisions();
        if (f.resource_name) {
          const targetRes = f.resource_name.trim().toLowerCase();
          local = local.filter(
            (d) =>
              String(d.resource_name || "")
                .trim()
                .toLowerCase() === targetRes,
          );
        }
        if (f.scope) {
          local = local.filter((d) => d.scope === f.scope);
        }
        if (f.review_status || f.status) {
          const st = f.review_status || f.status;
          local = local.filter(
            (d) => (d.status || d.review_status || d.decision_status) === st,
          );
        }
        if (f.assigned_to_email || f.assigned_to) {
          const targetEmail = String(f.assigned_to_email || f.assigned_to)
            .trim()
            .toLowerCase();
          if (targetEmail === "unassigned") {
            local = local.filter((d) => !d.assigned_to_email);
          } else {
            local = local.filter(
              (d) =>
                String(d.assigned_to_email || "")
                  .trim()
                  .toLowerCase() === targetEmail,
            );
          }
        }
        return {
          ok: true,
          source: "local",
          count: local.length,
          decisions: local,
        };
      },

      async fetchDecisions(filters) {
        return this.listDecisions(filters);
      },

      async submitDecision(payload) {
        const id = this.getAnalystIdentity();
        const repGroupKey =
          payload.replicate_group_key ||
          payload.group_key ||
          (payload.resource_name ||
          payload.prepared_sample_name ||
          payload.prepared_sample ||
          payload.parameter_name ||
          payload.parameter
            ? normalizeReplicateGroupKey(payload, payload.resource_name)
            : null);
        const rawAction = String(
          payload.decision_action ||
            payload.action ||
            payload.decision ||
            payload.new_qc_status ||
            payload.new_qc_pass ||
            "in_review",
        )
          .trim()
          .toLowerCase();
        let canonicalAction = "in_review";
        let canonicalStatus =
          payload.decision_status ||
          payload.review_status ||
          payload.status ||
          "in_review";
        const isStagedSessionFlag =
          String(payload.decision_status || payload.review_status || "")
            .trim()
            .toLowerCase() === "in_review";
        let canonicalNewQcPass = null;
        let legacyNewQcStatus = "provisional";
        let legacyDecision = "accept_with_note";

        if (
          rawAction === "approve_pass" ||
          rawAction === "keep" ||
          rawAction === "pass" ||
          rawAction === "qc_pass" ||
          rawAction === "trace_ignore"
        ) {
          canonicalAction =
            rawAction === "trace_ignore" ? "trace_ignore" : "approve_pass";
          canonicalStatus = isStagedSessionFlag ? "in_review" : "resolved";
          canonicalNewQcPass = isStagedSessionFlag
            ? payload.new_qc_pass !== undefined
              ? payload.new_qc_pass
              : null
            : "pass";
          legacyNewQcStatus = "pass";
          legacyDecision =
            rawAction === "trace_ignore" ? "trace_ignore" : "keep";
        } else if (
          rawAction === "reject_fail" ||
          rawAction === "exclude_qc_fail" ||
          rawAction === "flag_fail" ||
          rawAction === "fail" ||
          rawAction === "qc_fail"
        ) {
          canonicalAction = "reject_fail";
          canonicalStatus = isStagedSessionFlag ? "in_review" : "resolved";
          canonicalNewQcPass = isStagedSessionFlag
            ? payload.new_qc_pass !== undefined
              ? payload.new_qc_pass
              : null
            : "fail";
          legacyNewQcStatus = "fail";
          legacyDecision = "exclude_qc_fail";
        } else if (
          rawAction === "needs_retest" ||
          rawAction === "re_assay" ||
          rawAction === "retest"
        ) {
          canonicalAction = "needs_retest";
          canonicalStatus = "needs_retest";
          canonicalNewQcPass = null;
          legacyNewQcStatus = "re_assay";
          legacyDecision = "re_assay";
        } else {
          canonicalAction = "in_review";
          if (
            !canonicalStatus ||
            canonicalStatus === "pending" ||
            canonicalStatus === "provisional" ||
            canonicalStatus === "open"
          ) {
            canonicalStatus = "in_review";
          }
          canonicalNewQcPass = null;
          legacyNewQcStatus = "provisional";
          legacyDecision = "accept_with_note";
        }

        const targetRecs = Array.isArray(payload.target_record_ids)
          ? payload.target_record_ids
          : Array.isArray(payload.record_ids)
            ? payload.record_ids
            : payload.record_ids
              ? String(payload.record_ids)
                  .split("|")
                  .map((s) => s.trim())
                  .filter(Boolean)
              : payload.record_id
                ? [String(payload.record_id)]
                : [];
        const primaryRecId =
          payload.record_id || targetRecs[0] || repGroupKey || null;
        const rationaleList = Array.isArray(payload.rationale_chips)
          ? payload.rationale_chips
          : Array.isArray(payload.rationale_tags)
            ? payload.rationale_tags
            : [];
        const noteText =
          payload.review_note || payload.audit_note || payload.note || "";
        const submittedAtIso =
          payload.submitted_at ||
          payload.created_at ||
          new Date().toISOString();
        const rawCandidateSubmitter = String(
          payload.submitted_by_email ||
            payload.analyst_email ||
            getDefaultAssigneeEmail() ||
            (id && !isPlaceholderAnalystEmail(id.email) ? id.email : "") ||
            "",
        )
          .trim()
          .toLowerCase();
        const submitterEmail = isPlaceholderAnalystEmail(rawCandidateSubmitter)
          ? ""
          : rawCandidateSubmitter;
        const labLineageNote = String(
          payload.lab_lineage_note ||
            payload.sample_note ||
            payload.prep_notes ||
            "",
        ).trim();
        const doc = resolveDoc();
        const defaultSourceLabel =
          typeof DOMAINS !== "undefined" && typeof currentDomain !== "undefined"
            ? "Page 3 — Interactive Data Visualizer"
            : doc &&
                doc.title &&
                doc.title.toLowerCase().includes("statistical")
              ? "Page 2 — Statistical Snapshot"
              : "Page 1/2 Visualizer";
        const sourceLabelText = String(
          payload.source_label || defaultSourceLabel,
        ).trim();
        let resolvedFlagType = String(payload.flag_type || "").trim();
        if (!resolvedFlagType || resolvedFlagType === "analyst_flagged") {
          const srcLow = sourceLabelText.toLowerCase();
          if (
            srcLow.includes("page 3") ||
            srcLow.includes("visualizer") ||
            srcLow.includes("explorer") ||
            (typeof DOMAINS !== "undefined" &&
              typeof currentDomain !== "undefined")
          ) {
            resolvedFlagType = "visualizer_flagged";
          } else if (
            srcLow.includes("page 2") ||
            srcLow.includes("statistical") ||
            srcLow.includes("outlier") ||
            srcLow.includes("snapshot")
          ) {
            resolvedFlagType = "stat_snapshot_flagged";
          } else {
            resolvedFlagType = resolvedFlagType || "analyst_flagged";
          }
        }

        const serverDecisionId =
          normalizeServerDecisionId(payload.api_decision_id) ||
          normalizeServerDecisionId(payload.decision_id) ||
          (payload.sync_status !== "local_only"
            ? normalizeServerDecisionId(payload.id)
            : null);

        const body = {
          id: serverDecisionId,
          decision_id: serverDecisionId,
          decision_key:
            payload.decision_key ||
            payload.key ||
            (repGroupKey ? `grp::${repGroupKey}` : null),
          replicate_group_key: repGroupKey,
          record_table:
            payload.record_table ||
            this.resolveRecordTable(
              payload.analysis_type || payload.domain || "proximate",
            ),
          scope: payload.scope || "finding",
          triage_scope:
            payload.triage_scope ||
            (payload.scope === "single_record" ? "single" : "group"),
          resource_name: (payload.resource_name || "unknown")
            .trim()
            .toLowerCase(),
          analysis_type: (payload.analysis_type || "proximate")
            .trim()
            .toLowerCase(),
          parameter_name: (
            payload.parameter_name ||
            payload.parameter ||
            "Resource-Level Observation"
          ).trim(),
          flag_type: resolvedFlagType,
          flag_trigger_value: payload.flag_trigger_value || null,
          prepared_sample_name:
            payload.prepared_sample_name || payload.prepared_sample || null,
          field_sample_name:
            payload.field_sample_name || payload.field_sample || null,
          experiment_name:
            payload.experiment_name || payload.experiment || null,
          record_id: primaryRecId,
          record_ids: targetRecs,
          target_record_ids: targetRecs,
          old_qc_pass:
            payload.old_qc_pass || payload.previous_qc_status || "pass",
          previous_qc_status:
            payload.previous_qc_status || payload.old_qc_pass || "pass",
          new_qc_pass: canonicalNewQcPass,
          new_qc_status: legacyNewQcStatus,
          decision_action: canonicalAction,
          decision: payload.decision || legacyDecision,
          decision_status: canonicalStatus,
          status: canonicalStatus,
          rationale_chips: rationaleList,
          rationale_tags: rationaleList,
          review_note: noteText,
          audit_note: noteText,
          lab_lineage_note: labLineageNote || null,
          source_label: sourceLabelText || null,
          submitted_at: submittedAtIso,
          flagged_at: submittedAtIso,
          submitted_by_email: submitterEmail || null,
          flagged_by_email: submitterEmail || null,
          assigned_to_email: payload.assigned_to_email
            ? payload.assigned_to_email.trim().toLowerCase()
            : null,
          gsheet_writeback_requested: Boolean(
            payload.gsheet_writeback_requested,
          ),
        };

        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn) {
          try {
            const resp = await fetchFn(`${id.apiBase}/v1/qc/decisions`, {
              method: "POST",
              headers: this.getHeaders(),
              body: JSON.stringify(body),
            });
            if (resp && resp.ok) {
              const data = await resp.json();
              const mergedDec = data.decision
                ? {
                    ...body,
                    ...data.decision,
                    api_decision_id: normalizeServerDecisionId(
                      data.decision.id,
                    ),
                  }
                : body;
              this.upsertLocalDecision(mergedDec);
              this.broadcastQcUpdate(mergedDec);
              dispatchWindowEvent("biocirv:decisions-updated", mergedDec);
              dispatchWindowEvent("biocirv-decisions-updated", mergedDec);
              return {
                ok: true,
                source: "api",
                ...data,
                decision: mergedDec,
              };
            }
          } catch (_e) {}
        }

        const localEntry = {
          ...body,
          id: body.id || Date.now() + Math.floor(Math.random() * 1000),
          analyst_email: submitterEmail || null,
          submitted_by_email: submitterEmail || null,
          reviewer_email: submitterEmail || null,
          sync_status: "local_only",
          submitted_at: submittedAtIso,
          created_at: submittedAtIso,
          updated_at: new Date().toISOString(),
        };
        this.upsertLocalDecision(localEntry);
        this.broadcastQcUpdate(localEntry);
        dispatchWindowEvent("biocirv:decisions-updated", localEntry);
        dispatchWindowEvent("biocirv-decisions-updated", localEntry);
        return {
          ok: true,
          source: "local",
          status: "saved_offline",
          decision: localEntry,
        };
      },

      async submitFinding(payload) {
        return this.submitDecision({
          ...payload,
          scope: payload.scope || "finding",
          review_status: payload.review_status || "in_review",
          decision_status: payload.decision_status || "in_review",
        });
      },

      async assignTask(decisionId, assignedToEmail, note) {
        const id = this.getAnalystIdentity();
        const cleanEmail = assignedToEmail
          ? assignedToEmail.trim().toLowerCase()
          : null;
        const serverDecisionId = normalizeServerDecisionId(decisionId);
        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn && serverDecisionId !== null) {
          try {
            const resp = await fetchFn(
              `${id.apiBase}/v1/qc/decisions/${encodeURIComponent(String(serverDecisionId))}/assign`,
              {
                method: "PATCH",
                headers: this.getHeaders(),
                body: JSON.stringify({
                  assigned_to_email: cleanEmail,
                  note: note || null,
                }),
              },
            );
            if (resp && resp.ok) {
              const data = await resp.json();
              if (data.decision) this.upsertLocalDecision(data.decision);
              dispatchWindowEvent("biocirv:decisions-updated", data.decision);
              dispatchWindowEvent("biocirv-decisions-updated", data.decision);
              return { ok: true, source: "api", ...data };
            }
          } catch (_e) {}
        }

        const list = this.getLocalDecisions();
        const found = list.find(
          (d) =>
            String(d.id) === String(decisionId) ||
            String(d.decision_key) === String(decisionId),
        );
        if (found) {
          found.assigned_to_email = cleanEmail;
          if (note) {
            found.audit_note =
              `${found.audit_note || ""} | [Assigned to ${cleanEmail || "unassigned"}: ${note}]`.replace(
                /^\s*\|\s*/,
                "",
              );
          }
          found.updated_at = new Date().toISOString();
          this.saveLocalDecisions(list);
          this.mirrorToPage2DecisionsStore(found);
          dispatchWindowEvent("biocirv:decisions-updated", found);
          dispatchWindowEvent("biocirv-decisions-updated", found);
          return {
            ok: true,
            source: "local",
            status: "assigned_offline",
            decision: found,
          };
        }
        return { ok: false, source: "local", status: "not_found" };
      },

      async assignDecision(decisionId, assignedToEmail, note) {
        return this.assignTask(decisionId, assignedToEmail, note);
      },

      async assignBatch(items, assignedToEmail, reviewNote) {
        const id = this.getAnalystIdentity();
        const cleanEmail =
          getDefaultAssigneeEmail(assignedToEmail).toLowerCase();
        const normalizedItems = (Array.isArray(items) ? items : []).map(
          (it) => {
            const repGroupKey =
              it.replicate_group_key ||
              it.group_key ||
              (it.resource_name ||
              it.prepared_sample_name ||
              it.prepared_sample ||
              it.parameter_name ||
              it.parameter
                ? normalizeReplicateGroupKey(it, it.resource_name)
                : null);
            const serverItemId =
              normalizeServerDecisionId(it.api_decision_id) ||
              normalizeServerDecisionId(it.db_id) ||
              normalizeServerDecisionId(it.decision_id) ||
              (it.sync_status !== "local_only"
                ? normalizeServerDecisionId(it.id)
                : null);
            return {
              decision_id: serverItemId,
              record_table:
                it.record_table ||
                `${canonicalDomainSlug(it.analysis_type || "proximate")}_record`,
              record_id: it.record_id ? String(it.record_id) : null,
              record_ids: Array.isArray(it.record_ids)
                ? it.record_ids.map(String)
                : it.record_ids
                  ? String(it.record_ids)
                      .split(/[|,\s]+/)
                      .map((s) => s.trim())
                      .filter(Boolean)
                  : it.record_id
                    ? [String(it.record_id)]
                    : [],
              replicate_group_key: repGroupKey,
              resource_name: it.resource_name || "unknown",
              analysis_type: it.analysis_type || null,
              parameter_name: it.parameter_name || it.parameter || null,
              flag_type: it.flag_type || "statistical_outlier",
              flag_trigger_value: it.flag_trigger_value || null,
              old_qc_pass: it.old_qc_pass || null,
              review_note: it.review_note || reviewNote || null,
            };
          },
        );
        const rawActorEmail = String(
          (id && !isPlaceholderAnalystEmail(id.email) ? id.email : "") ||
            getDefaultAssigneeEmail("") ||
            "",
        )
          .trim()
          .toLowerCase();
        const actorEmail = isPlaceholderAnalystEmail(rawActorEmail)
          ? ""
          : rawActorEmail;
        const nowIso = new Date().toISOString();
        const requestBody = {
          assigned_to_email: cleanEmail,
          assigned_by_email: actorEmail,
          review_note: reviewNote || null,
          items: normalizedItems,
        };
        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn) {
          try {
            const resp = await fetchFn(
              `${id.apiBase}/v1/qc/decisions/assign-batch`,
              {
                method: "POST",
                headers: this.getHeaders(),
                body: JSON.stringify(requestBody),
              },
            );
            if (resp && resp.ok) {
              const data = await resp.json();
              const decisionsList = data.decisions || [];
              decisionsList.forEach((d) => this.upsertLocalDecision(d));
              dispatchWindowEvent("biocirv:decisions-updated", data);
              dispatchWindowEvent("biocirv-decisions-updated", data);
              return { ok: true, source: "api", ...data };
            }
          } catch (_e) {}
        }

        const localAssigned = normalizedItems.map((it) => {
          const localEntry = {
            id: it.decision_id || Date.now() + Math.floor(Math.random() * 1000),
            decision_id: it.decision_id,
            sync_status: it.decision_id ? "synced" : "local_only",
            record_table: it.record_table,
            record_id: it.record_id,
            record_ids: it.record_ids,
            replicate_group_key: it.replicate_group_key,
            resource_name: it.resource_name,
            analysis_type: it.analysis_type,
            parameter_name: it.parameter_name,
            flag_type: it.flag_type,
            assigned_to_email: cleanEmail,
            assigned_by_email: actorEmail,
            decision_status: "in_review",
            status: "in_review",
            review_note: it.review_note || `Bulk-assigned to ${cleanEmail}`,
            audit_history: [
              {
                action: "bulk_assign",
                assigned_to_email: cleanEmail,
                assigned_by_email: actorEmail,
                actor_email: actorEmail,
                timestamp: nowIso,
              },
            ],
            updated_at: nowIso,
          };
          this.upsertLocalDecision(localEntry);
          return localEntry;
        });
        dispatchWindowEvent("biocirv:decisions-updated", localAssigned);
        dispatchWindowEvent("biocirv-decisions-updated", localAssigned);
        return {
          ok: true,
          source: "local",
          status: "assigned",
          assigned_count: localAssigned.length,
          assigned_to_email: cleanEmail,
          decisions: localAssigned,
        };
      },

      async approveDecisions(itemsOrPayload, syncToGsheet = true) {
        const id = this.getAnalystIdentity();
        let rawItems;
        if (Array.isArray(itemsOrPayload)) {
          rawItems = itemsOrPayload;
        } else if (itemsOrPayload && Array.isArray(itemsOrPayload.items)) {
          rawItems = itemsOrPayload.items;
        } else {
          rawItems = [itemsOrPayload || {}];
        }

        const stage1Payloads = rawItems.map((e) => {
          const repGroupKey =
            e.replicate_group_key ||
            normalizeReplicateGroupKey(e, e.resource_name);
          const rawScope = String(
            e.scope || e.triage_scope || "replicate_group",
          ).toLowerCase();
          const isSingle =
            rawScope === "single" ||
            rawScope === "single_record" ||
            rawScope === "row";
          const rawIdsSource =
            e.target_record_ids ||
            e.record_ids ||
            e.all_group_record_ids ||
            e.record_id ||
            (isSingle ? e.dixon_candidate_id || "" : "");
          const targetRecs = Array.isArray(rawIdsSource)
            ? rawIdsSource.map((r) => String(r).trim()).filter(Boolean)
            : String(rawIdsSource || "")
                .split(/[|,]/g)
                .map((s) => s.trim())
                .filter(Boolean);
          const primaryRecId =
            String(
              e.record_id ||
                (isSingle ? e.dixon_candidate_id || "" : "") ||
                targetRecs[0] ||
                repGroupKey ||
                "adhoc",
            ).trim() || "adhoc";
          const effectiveRecs = targetRecs.length ? targetRecs : [primaryRecId];

          const explicitDec = String(e.decision || "")
            .trim()
            .toLowerCase();
          const fallbackCandidate = String(
            e.decision_action || e.new_qc_pass || e.new_qc_status || "",
          )
            .trim()
            .toLowerCase();
          const rawDec =
            explicitDec && explicitDec !== "pending"
              ? explicitDec
              : fallbackCandidate && fallbackCandidate !== "pending"
                ? fallbackCandidate
                : "exclude_qc_fail";

          let decisionAction = "reject_fail";
          let decisionStatus = "resolved";
          let newQcPass = "fail";
          if (
            rawDec === "keep" ||
            rawDec === "keep_pass" ||
            rawDec === "approve_pass" ||
            rawDec === "approve" ||
            rawDec === "accept_pass" ||
            rawDec === "flip_to_pass" ||
            rawDec === "pass" ||
            rawDec === "qc_pass" ||
            rawDec === "trace_ignore"
          ) {
            decisionAction =
              rawDec === "trace_ignore" ? "trace_ignore" : "approve_pass";
            decisionStatus = "resolved";
            newQcPass = "pass";
          } else if (
            rawDec === "provisional" ||
            rawDec === "approve_provisional" ||
            rawDec === "mark_provisional"
          ) {
            decisionAction = "provisional";
            decisionStatus = "resolved";
            newQcPass = "provisional";
          } else if (
            rawDec === "in_review" ||
            rawDec === "mark_in_review" ||
            rawDec === "defer" ||
            rawDec === "flag_for_review"
          ) {
            decisionAction = "in_review";
            decisionStatus = "in_review";
            newQcPass = "in_review";
          } else if (
            rawDec === "re_assay" ||
            rawDec === "needs_retest" ||
            rawDec === "mark_retest" ||
            rawDec === "retest"
          ) {
            decisionAction = "needs_retest";
            decisionStatus = "needs_retest";
            newQcPass = null;
          } else if (rawDec === "accept_with_note" || rawDec === "keep_note") {
            decisionAction = "accept_with_note";
            decisionStatus = "resolved";
            newQcPass = null;
          }

          const noteText =
            e.rationale_note || e.review_note || e.audit_note || e.note || "";
          const serverItemId =
            normalizeServerDecisionId(e.api_decision_id) ||
            normalizeServerDecisionId(e.decision_id) ||
            (e.sync_status !== "local_only"
              ? normalizeServerDecisionId(e.id)
              : null);

          return {
            id: serverItemId,
            decision_id: serverItemId,
            decision_key:
              e.key ||
              e.decision_key ||
              (repGroupKey ? `grp::${repGroupKey}` : null),
            replicate_group_key: repGroupKey || null,
            record_table:
              e.record_table ||
              this.resolveRecordTable(e.analysis_type || "proximate"),
            record_id: primaryRecId,
            record_ids: isSingle ? [primaryRecId] : effectiveRecs,
            target_record_ids: isSingle ? [primaryRecId] : effectiveRecs,
            resource_name:
              String(e.resource_name || "unknown")
                .trim()
                .toLowerCase() || "unknown",
            analysis_type:
              String(e.analysis_type || "proximate")
                .trim()
                .toLowerCase() || "proximate",
            parameter_name:
              String(e.parameter_name || e.parameter || "Observation").trim() ||
              "Observation",
            flag_type: e.flag_type || "statistical_outlier",
            flag_trigger_value: e.dixon_q
              ? JSON.stringify({
                  dixon_q: e.dixon_q,
                  rsd_within_pct: e.rsd_within_pct,
                })
              : e.flag_trigger_value || null,
            old_qc_pass: e.old_qc_pass || e.previous_qc_status || "pass",
            new_qc_pass: newQcPass,
            decision_action: decisionAction,
            decision_status: decisionStatus,
            decision: rawDec,
            review_note: noteText,
            rationale_note: noteText,
            assigned_to_email: e.assigned_to_email || null,
            scope: isSingle ? "row" : "group",
            gsheet_writeback_requested: Boolean(syncToGsheet),
          };
        });

        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn && stage1Payloads.length > 0) {
          const apiDecisions = [];
          let allSucceeded = true;
          for (const body of stage1Payloads) {
            try {
              const resp = await fetchFn(`${id.apiBase}/v1/qc/decisions`, {
                method: "POST",
                headers: this.getHeaders(),
                body: JSON.stringify(body),
              });
              if (resp && resp.ok) {
                const data = await resp.json();
                if (data.decision) {
                  apiDecisions.push({
                    ...body,
                    ...data.decision,
                    api_decision_id: normalizeServerDecisionId(
                      data.decision.id,
                    ),
                  });
                } else if (Array.isArray(data.decisions)) {
                  data.decisions.forEach((d) => apiDecisions.push(d));
                } else {
                  apiDecisions.push(body);
                }
              } else {
                allSucceeded = false;
                break;
              }
            } catch (_e) {
              allSucceeded = false;
              break;
            }
          }

          if (allSucceeded && apiDecisions.length > 0) {
            apiDecisions.forEach((d) => this.upsertLocalDecision(d));
            this.broadcastQcUpdate(apiDecisions);
            const respData = { status: "ok", decisions: apiDecisions };
            dispatchWindowEvent("biocirv:decisions-updated", respData);
            dispatchWindowEvent("biocirv-decisions-updated", respData);
            return {
              ok: true,
              source: "api",
              data: respData,
              decisions: apiDecisions,
              status: "ok",
            };
          }
        }

        const fallbackItems = stage1Payloads.map((it) => {
          const localEntry = {
            id: it.id || Date.now() + Math.floor(Math.random() * 1000),
            sync_status: "local_only",
            decision_key: it.decision_key || `local::${Date.now()}`,
            replicate_group_key: it.replicate_group_key,
            scope: it.scope === "row" ? "single_record" : "replicate_group",
            resource_name: it.resource_name,
            analysis_type: it.analysis_type,
            parameter_name: it.parameter_name,
            record_id: it.record_id || null,
            record_ids: Array.isArray(it.record_ids)
              ? it.record_ids.join("|")
              : it.record_ids || "",
            new_qc_pass: it.new_qc_pass,
            decision_action: it.decision_action,
            decision_status: it.decision_status,
            decision: it.decision || "exclude_qc_fail",
            rationale_note: it.rationale_note || "",
            reviewer_email:
              id && !isPlaceholderAnalystEmail(id.email)
                ? String(id.email).trim().toLowerCase()
                : getDefaultAssigneeEmail("") || null,
            assigned_to_email: it.assigned_to_email || null,
            status: "approved",
            synced_to_gsheet: false,
          };
          this.upsertLocalDecision(localEntry);
          return localEntry;
        });
        this.broadcastQcUpdate(fallbackItems);
        dispatchWindowEvent("biocirv:decisions-updated", fallbackItems);
        dispatchWindowEvent("biocirv-decisions-updated", fallbackItems);
        return {
          ok: true,
          source: "local",
          status: "approved_offline",
          data: { decisions: fallbackItems },
          decisions: fallbackItems,
        };
      },

      async revertDecision(decisionId, reason) {
        const id = this.getAnalystIdentity();
        const serverDecisionId = normalizeServerDecisionId(decisionId);
        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn && serverDecisionId !== null) {
          try {
            const resp = await fetchFn(
              `${id.apiBase}/v1/qc/decisions/${encodeURIComponent(String(serverDecisionId))}/revert`,
              {
                method: "POST",
                headers: this.getHeaders(),
                body: JSON.stringify({
                  reason: reason || "Reverted by analyst",
                  sync_to_gsheet: true,
                }),
              },
            );
            if (resp && resp.ok) {
              const data = await resp.json();
              if (data.decision) this.upsertLocalDecision(data.decision);
              dispatchWindowEvent("biocirv:decisions-updated", data.decision);
              dispatchWindowEvent("biocirv-decisions-updated", data.decision);
              return { ok: true, source: "api", ...data };
            }
          } catch (_e) {}
        }

        const list = this.getLocalDecisions();
        const found = list.find(
          (d) =>
            String(d.id) === String(decisionId) ||
            String(d.decision_key) === String(decisionId),
        );
        if (found) {
          found.review_status = "reverted";
          found.status = "reverted";
          found.new_qc_status = "pass";
          found.updated_at = new Date().toISOString();
          this.saveLocalDecisions(list);
          this.mirrorToPage2DecisionsStore(found);
          this.broadcastQcUpdate(found);
          dispatchWindowEvent("biocirv:decisions-updated", found);
          dispatchWindowEvent("biocirv-decisions-updated", found);
          return {
            ok: true,
            source: "local",
            status: "reverted_offline",
            decision: found,
          };
        }
        return { ok: false, source: "local", status: "not_found" };
      },

      broadcastQcUpdate(detail) {
        try {
          if (typeof BroadcastChannel !== "undefined") {
            const bc = new BroadcastChannel("biocirv_qc_decisions");
            bc.postMessage({
              type: "qc_decision_saved",
              timestamp: Date.now(),
              detail: detail || null,
            });
            bc.close();
          }
        } catch (_e) {}
      },

      resolveRecordTable(analysisTypeOrDomain) {
        const raw = String(analysisTypeOrDomain || "")
          .trim()
          .toLowerCase();
        if (raw.endsWith("_record")) return raw;
        if (raw.includes("ult")) return "ultimate_record";
        if (raw.includes("comp")) return "compositional_record";
        if (raw.includes("icp") || raw.includes("elem")) return "icp_record";
        if (raw.includes("xrd")) return "xrd_record";
        if (raw.includes("xrf") || raw === "ash") return "xrf_record";
        if (raw.includes("calor")) return "calorimetry_record";
        if (raw.includes("ferm")) return "fermentation_record";
        if (
          raw.includes("pretreat") ||
          raw.includes("hydro") ||
          raw.includes("conv")
        ) {
          return "pretreatment_record";
        }
        if (raw.includes("gasif")) return "gasification_record";
        return "proximate_record";
      },

      normalizeTrayWorkbenchItem(item, sourceLabel) {
        const it = item || {};
        const rawScope = String(
          it.selection_scope ||
            it.scope ||
            it.triage_scope ||
            "replicate_group",
        ).toLowerCase();
        const selectionScope =
          rawScope === "single" || rawScope === "single_record"
            ? "single_record"
            : "replicate_group";
        const targetIds = Array.isArray(it.target_record_ids)
          ? it.target_record_ids.map((x) => String(x).trim()).filter(Boolean)
          : Array.isArray(it.record_ids)
            ? it.record_ids.map((x) => String(x).trim()).filter(Boolean)
            : String(it.record_ids || it.record_id || "")
                .split(/[|,]/g)
                .map((x) => x.trim())
                .filter(Boolean);
        const primaryRecordId =
          String(it.record_id || targetIds[0] || "").trim() || null;
        const effectiveIds =
          selectionScope === "single_record" && primaryRecordId
            ? [primaryRecordId]
            : targetIds.length
              ? targetIds
              : primaryRecordId
                ? [primaryRecordId]
                : [];
        const analysisType = String(
          it.analysis_type || it.domain || "proximate",
        )
          .trim()
          .toLowerCase();
        const recordTable = this.resolveRecordTable(
          it.record_table || analysisType,
        );
        const reviewNote = String(
          it.review_note ||
            it.note ||
            it.audit_note ||
            (sourceLabel
              ? `Flagged from ${sourceLabel}`
              : "Flagged from Selection & Export Tray"),
        ).trim();
        const repGroupKey =
          it.resource_name ||
          it.prepared_sample_name ||
          it.prepared_sample ||
          it.parameter_name ||
          it.parameter ||
          it.replicate_group_key ||
          it.group_key
            ? normalizeReplicateGroupKey(it, it.resource_name)
            : null;
        const id = this.getAnalystIdentity();
        const submittedAtIso = String(
          it.submitted_at || it.created_at || new Date().toISOString(),
        ).trim();
        const rawTraySubmitter = String(
          it.submitted_by_email ||
            it.analyst_email ||
            getDefaultAssigneeEmail() ||
            (id && !isPlaceholderAnalystEmail(id.email) ? id.email : "") ||
            "",
        )
          .trim()
          .toLowerCase();
        const submitterEmail = isPlaceholderAnalystEmail(rawTraySubmitter)
          ? ""
          : rawTraySubmitter;
        const labLineageNote = String(
          it.lab_lineage_note || it.sample_note || it.prep_notes || "",
        ).trim();
        const effectiveSourceLabel = String(
          it.source_label || sourceLabel || "Selection & Export Tray",
        ).trim();
        let effectiveFlagType = String(it.flag_type || "").trim();
        if (!effectiveFlagType || effectiveFlagType === "analyst_flagged") {
          const srcLow = effectiveSourceLabel.toLowerCase();
          if (
            srcLow.includes("page 3") ||
            srcLow.includes("visualizer") ||
            srcLow.includes("explorer") ||
            (typeof DOMAINS !== "undefined" &&
              typeof currentDomain !== "undefined")
          ) {
            effectiveFlagType = "visualizer_flagged";
          } else if (
            srcLow.includes("page 2") ||
            srcLow.includes("statistical") ||
            srcLow.includes("outlier") ||
            srcLow.includes("snapshot")
          ) {
            effectiveFlagType = "stat_snapshot_flagged";
          } else {
            effectiveFlagType = effectiveFlagType || "analyst_flagged";
          }
        }
        const effectiveDecisionStatus = String(
          it.decision_status || it.status || "in_review",
        )
          .trim()
          .toLowerCase();
        const effectiveDecisionAction = String(
          it.decision_action || "in_review",
        ).trim();
        return {
          record_table: recordTable,
          record_id: primaryRecordId,
          record_ids: effectiveIds,
          target_record_ids: effectiveIds,
          replicate_group_key: repGroupKey,
          selection_scope: selectionScope,
          scope: selectionScope,
          triage_scope: selectionScope === "single_record" ? "single" : "group",
          resource_name: String(it.resource_name || "unknown")
            .trim()
            .toLowerCase(),
          analysis_type: analysisType,
          parameter_name: String(
            it.parameter_name || it.parameter || "Observation",
          ).trim(),
          prepared_sample:
            it.prepared_sample || it.prepared_sample_name || null,
          field_sample: it.field_sample || it.field_sample_name || null,
          prep_method: it.prep_method || it.group_context_label || null,
          experiment: it.experiment || it.experiment_name || null,
          flag_type: effectiveFlagType,
          flag_trigger_value:
            it.flag_trigger_value != null
              ? String(it.flag_trigger_value)
              : null,
          old_qc_pass: String(
            it.old_qc_pass || it.previous_qc_status || "pass",
          ),
          recommended_qc_status:
            it.recommended_qc_status || it.new_qc_status || "provisional",
          decision_status: effectiveDecisionStatus,
          decision_action: effectiveDecisionAction,
          assigned_to_email: it.assigned_to_email || null,
          submitted_at: submittedAtIso,
          flagged_at: submittedAtIso,
          submitted_by_email: submitterEmail || null,
          flagged_by_email: submitterEmail || null,
          lab_lineage_note: labLineageNote || null,
          source_label: effectiveSourceLabel,
          review_note: reviewNote,
          note: reviewNote,
        };
      },

      async exportTrayToWorkbench(payload, sourceLabel) {
        const id = this.getAnalystIdentity();
        const rawItems = Array.isArray(payload)
          ? payload
          : payload && Array.isArray(payload.items)
            ? payload.items
            : [payload || {}];
        const normalizedItems = rawItems
          .map((it) => this.normalizeTrayWorkbenchItem(it, sourceLabel))
          .filter(
            (it) =>
              it.record_id ||
              (Array.isArray(it.record_ids) && it.record_ids.length > 0),
          );
        const primaryItem =
          normalizedItems[0] ||
          this.normalizeTrayWorkbenchItem(
            Array.isArray(payload) ? payload[0] || {} : payload || {},
            sourceLabel,
          );
        const openWorkbench =
          payload && !Array.isArray(payload) && payload.open_workbench === false
            ? false
            : true;

        const reqBody = {
          ...primaryItem,
          items: normalizedItems.length ? normalizedItems : [primaryItem],
        };

        const candidateUrls = [];
        if (
          window &&
          window.location &&
          (window.location.protocol === "http:" ||
            window.location.protocol === "https:")
        ) {
          candidateUrls.push("/v1/qc/tray-to-workbench");
        }
        if (id.apiBase) {
          candidateUrls.push(`${id.apiBase}/v1/qc/tray-to-workbench`);
        }

        const fetchFn =
          typeof fetch === "function"
            ? fetch
            : root && typeof root.fetch === "function"
              ? root.fetch.bind(root)
              : null;

        if (fetchFn) {
          for (const url of candidateUrls) {
            try {
              const resp = await fetchFn(url, {
                method: "POST",
                headers: this.getHeaders(),
                credentials: "include",
                body: JSON.stringify(reqBody),
              });
              if (resp && resp.ok) {
                const data = await resp.json();
                if (Array.isArray(data.decisions)) {
                  data.decisions.forEach((d, idx) => {
                    const srcNorm = reqBody.items[idx] || primaryItem || {};
                    this.upsertLocalDecision({
                      ...srcNorm,
                      ...d,
                      submitted_at:
                        d.submitted_at ||
                        d.created_at ||
                        srcNorm.submitted_at ||
                        new Date().toISOString(),
                      submitted_by_email:
                        d.submitted_by_email ||
                        d.analyst_email ||
                        srcNorm.submitted_by_email ||
                        null,
                      lab_lineage_note:
                        d.lab_lineage_note || srcNorm.lab_lineage_note || null,
                      source_label:
                        d.source_label || srcNorm.source_label || null,
                    });
                  });
                } else if (data.decision) {
                  this.upsertLocalDecision({
                    ...primaryItem,
                    ...data.decision,
                    submitted_at:
                      data.decision.submitted_at ||
                      data.decision.created_at ||
                      primaryItem.submitted_at ||
                      new Date().toISOString(),
                    submitted_by_email:
                      data.decision.submitted_by_email ||
                      data.decision.analyst_email ||
                      primaryItem.submitted_by_email ||
                      null,
                    lab_lineage_note:
                      data.decision.lab_lineage_note ||
                      primaryItem.lab_lineage_note ||
                      null,
                    source_label:
                      data.decision.source_label ||
                      primaryItem.source_label ||
                      null,
                  });
                }
                const broadcastTarget =
                  data.decisions || data.decision || reqBody;
                this.broadcastQcUpdate(broadcastTarget);
                dispatchWindowEvent(
                  "biocirv:decisions-updated",
                  broadcastTarget,
                );
                if (
                  openWorkbench &&
                  data.workbench_url &&
                  window &&
                  window.location
                ) {
                  window.location.href = data.workbench_url;
                }
                const persistedCount =
                  data.created_count ||
                  (Array.isArray(data.decisions) ? data.decisions.length : 1);
                return {
                  ok: true,
                  source: "api",
                  persisted: persistedCount,
                  ...data,
                };
              }
            } catch (_e) {}
          }
        }

        const fallbackDecisions = [];
        for (const normIt of reqBody.items) {
          const fb = await this.submitFinding({
            scope: normIt.selection_scope,
            triage_scope:
              normIt.selection_scope === "single_record" ? "single" : "group",
            resource_name: normIt.resource_name,
            analysis_type: normIt.analysis_type,
            parameter_name: normIt.parameter_name,
            flag_type: normIt.flag_type,
            flag_trigger_value: normIt.flag_trigger_value,
            decision_status: normIt.decision_status || "in_review",
            decision_action: normIt.decision_action || "in_review",
            prepared_sample: normIt.prepared_sample,
            field_sample: normIt.field_sample,
            experiment: normIt.experiment,
            record_id: normIt.record_id,
            target_record_ids: normIt.target_record_ids,
            new_qc_status: normIt.recommended_qc_status,
            assigned_to_email: normIt.assigned_to_email,
            submitted_at: normIt.submitted_at,
            submitted_by_email: normIt.submitted_by_email,
            lab_lineage_note: normIt.lab_lineage_note,
            source_label: normIt.source_label,
            audit_note: normIt.review_note,
            sync_to_gsheet: false,
          });
          if (fb && fb.decision) fallbackDecisions.push(fb.decision);
        }
        this.broadcastQcUpdate(
          fallbackDecisions.length ? fallbackDecisions : reqBody,
        );
        const fallbackUrl = `/v1/dashboards/metadata/resource_audit_workbench.html?resource=${encodeURIComponent(primaryItem.resource_name)}&scope=${encodeURIComponent(primaryItem.selection_scope)}`;
        return {
          ok: true,
          source: "local",
          persisted: fallbackDecisions.length || reqBody.items.length,
          workbench_url: fallbackUrl,
          decision: fallbackDecisions[0] || null,
          decisions: fallbackDecisions,
        };
      },

      openSliceExportModal(opts) {
        return window && typeof window.openSliceExportModal === "function"
          ? window.openSliceExportModal(opts)
          : null;
      },
    };
    window.BioCirvQcClient = BioCirvQcClient;

    return {
      ANALYST_IDENTITY_STORAGE_KEY: ANALYST_IDENTITY_STORAGE_KEY,
      LOCAL_DECISIONS_STORAGE_KEY: LOCAL_DECISIONS_STORAGE_KEY,
      PAGE2_DECISIONS_STORAGE_KEY: PAGE2_DECISIONS_STORAGE_KEY,
      PLACEHOLDER_ANALYST_EMAILS: PLACEHOLDER_ANALYST_EMAILS,
      MAX_PG_INT32: MAX_PG_INT32,
      showQcToast: showQcToast,
      isPlaceholderAnalystEmail: isPlaceholderAnalystEmail,
      getDefaultAssigneeEmail: getDefaultAssigneeEmail,
      normalizeServerDecisionId: normalizeServerDecisionId,
      BioCirvQcClient: BioCirvQcClient,
    };
  },
);
