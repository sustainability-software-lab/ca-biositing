/* BioCirV Component: Submit Audit Finding Modal & Replicate-Group vs. Single-Point Scope Selector (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.submitFindingModal = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.submitFindingModal = api;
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
      root && root.normalizeDomainKey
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

    var repKeysMod =
      root && root.normalizeReplicateGroupKey
        ? root
        : (function () {
            if (typeof require === "function") {
              try {
                return require("../core/replicate_keys.js");
              } catch (_e) {
                return {};
              }
            }
            return {};
          })();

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

    var normalizeDomainKey =
      domainDefsMod.normalizeDomainKey ||
      function (raw) {
        return (
          String(raw || "")
            .trim()
            .toLowerCase() || "proximate"
        );
      };
    var buildGitHubBugIssueUrl =
      domainDefsMod.buildGitHubBugIssueUrl ||
      function () {
        return "https://github.com/sustainability-software-lab/ca-biositing/issues/new";
      };
    var normalizeReplicateGroupKey =
      repKeysMod.normalizeReplicateGroupKey ||
      function () {
        return "";
      };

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

    const selectedFindingChips = new Set();
    let activeFindingResourcesList = [];
    let currentFindingContext = {
      choice: "group",
      singleRecordId: "",
      groupRecordIds: [],
      replicates: [],
      resource_name: "",
      prepared_sample: "",
      field_sample: "",
      experiment: "",
      parameter_name: "",
      analysis_type: "",
      unit: "",
      lab_lineage_note: "",
    };

    function discoverSiblingReplicates(pfInput, fallbackRes) {
      const pf = pfInput || {};
      const allPool =
        typeof ALL_RECORDS !== "undefined" && Array.isArray(ALL_RECORDS)
          ? ALL_RECORDS
          : root && Array.isArray(root.ALL_RECORDS)
            ? root.ALL_RECORDS
            : typeof RAW_RECORDS !== "undefined" && Array.isArray(RAW_RECORDS)
              ? RAW_RECORDS
              : root && Array.isArray(root.RAW_RECORDS)
                ? root.RAW_RECORDS
                : [];
      const recById = {};
      allPool.forEach((r) => {
        if (r && r.record_id) recById[String(r.record_id)] = r;
      });

      const clickedId = String(pf.record_id || "")
        .split("|")[0]
        .trim();
      const seedRec =
        clickedId && recById[clickedId] ? recById[clickedId] : null;

      const resName =
        pf.resource_name ||
        (seedRec && seedRec.resource_name) ||
        fallbackRes ||
        "";
      const prepSample =
        pf.prepared_sample || (seedRec && seedRec.prepared_sample) || "";
      const fieldSample =
        pf.field_sample || (seedRec && seedRec.field_sample) || "";
      const expName =
        pf.experiment ||
        (seedRec && (seedRec.experiment || seedRec.method)) ||
        "";
      const paramName =
        pf.parameter_name ||
        pf.parameter ||
        (seedRec && seedRec.parameter) ||
        "";
      const analysisType =
        pf.analysis_type || (seedRec && seedRec.analysis_type) || "";
      const unit = pf.unit || (seedRec && seedRec.unit) || "";

      let reps = [];
      if (Array.isArray(pf.replicates) && pf.replicates.length > 0) {
        reps = pf.replicates.map((rep, idx) => {
          const rid = String(rep.record_id || rep.id || "").trim();
          const full = rid && recById[rid] ? recById[rid] : {};
          return {
            record_id: rid || `rep-${idx + 1}`,
            replicate: rep.replicate ?? rep.rep ?? full.replicate ?? idx + 1,
            value: rep.value ?? rep.val ?? full.value ?? null,
            unit: rep.unit || full.unit || unit || "",
            qc_status: rep.qc_status || rep.qc || full.qc_status || "pass",
          };
        });
      } else if (allPool.length > 0 && resName && paramName) {
        const siblings = allPool.filter((r) => {
          if (
            String(r.resource_name || "").toLowerCase() !==
            String(resName).toLowerCase()
          ) {
            return false;
          }
          if (
            String(r.parameter || "").toLowerCase() !==
            String(paramName).toLowerCase()
          ) {
            return false;
          }
          if (
            prepSample &&
            r.prepared_sample &&
            String(r.prepared_sample) !== String(prepSample)
          ) {
            return false;
          }
          if (
            expName &&
            (r.experiment || r.method) &&
            String(r.experiment || r.method) !== String(expName)
          ) {
            return false;
          }
          return true;
        });
        reps = siblings.map((r, idx) => ({
          record_id: String(r.record_id),
          replicate: r.replicate ?? idx + 1,
          value: r.value,
          unit: r.unit || unit || "",
          qc_status: r.qc_status || "pass",
        }));
      }

      const rawGroupIds =
        pf.group_record_ids || pf.all_group_record_ids || pf.record_ids || "";
      const explicitIds = Array.isArray(rawGroupIds)
        ? rawGroupIds.map((x) => String(x).trim()).filter(Boolean)
        : String(rawGroupIds)
            .split("|")
            .map((x) => x.trim())
            .filter(Boolean);

      if (reps.length === 0 && explicitIds.length > 0) {
        reps = explicitIds.map((rid, idx) => {
          const full = recById[rid] || {};
          return {
            record_id: rid,
            replicate: full.replicate ?? idx + 1,
            value: full.value ?? (rid === clickedId ? pf.value : null),
            unit: full.unit || unit || "",
            qc_status: full.qc_status || "pass",
          };
        });
      }
      if (reps.length === 0 && clickedId) {
        reps = [
          {
            record_id: clickedId,
            replicate: (seedRec && seedRec.replicate) || 1,
            value: pf.value ?? (seedRec && seedRec.value) ?? null,
            unit: unit,
            qc_status: (seedRec && seedRec.qc_status) || "pass",
          },
        ];
      }

      const groupIds = Array.from(
        new Set([
          ...reps.map((r) => r.record_id).filter(Boolean),
          ...explicitIds,
        ]),
      );
      const primarySingleId = clickedId || groupIds[0] || "";
      const psLookup =
        typeof PS_LOOKUP !== "undefined" && PS_LOOKUP
          ? PS_LOOKUP
          : root && root.PS_LOOKUP
            ? root.PS_LOOKUP
            : null;
      const fsLookup =
        typeof FS_LOOKUP !== "undefined" && FS_LOOKUP
          ? FS_LOOKUP
          : root && root.FS_LOOKUP
            ? root.FS_LOOKUP
            : null;
      const labLineageNote =
        pf.lab_lineage_note ||
        (seedRec && (seedRec.note || seedRec.lab_lineage_note)) ||
        (psLookup && psLookup[prepSample] && psLookup[prepSample].note) ||
        (fsLookup && fsLookup[fieldSample] && fsLookup[fieldSample].note) ||
        "";

      return {
        singleRecordId: primarySingleId,
        groupRecordIds: groupIds,
        replicates: reps,
        resource_name: resName,
        prepared_sample: prepSample,
        field_sample: fieldSample,
        experiment: expName,
        parameter_name: paramName,
        analysis_type: analysisType,
        unit: unit,
        lab_lineage_note: labLineageNote,
      };
    }
    window.discoverSiblingReplicates = discoverSiblingReplicates;

    function renderFindingScopePromptUI() {
      const doc = resolveDoc();
      if (!doc) return;
      const btnGroup = doc.getElementById("finding-scope-btn-group");
      const btnSingle = doc.getElementById("finding-scope-btn-single");
      const grpBadge = doc.getElementById("finding-scope-group-badge");
      const sglBadge = doc.getElementById("finding-scope-single-badge");
      const grpSum = doc.getElementById("finding-scope-group-summary");
      const sglSum = doc.getElementById("finding-scope-single-summary");
      const ctxPill = doc.getElementById("finding-scope-context-pill");
      const repWrap = doc.getElementById("finding-scope-replicates-wrap");
      const repList = doc.getElementById("finding-scope-replicates-list");
      const tgtCount = doc.getElementById("finding-scope-target-count");
      const scopeSel = doc.getElementById("finding-modal-scope");
      const recInput = doc.getElementById("finding-modal-record-id");

      const nGrp = currentFindingContext.groupRecordIds.length;
      const sId =
        currentFindingContext.singleRecordId ||
        currentFindingContext.groupRecordIds[0] ||
        "";
      const choice = currentFindingContext.choice;

      const isGroupActive = choice === "group";
      const isSingleActive = choice === "single";

      if (btnGroup) {
        btnGroup.className = isGroupActive
          ? "text-left p-2.5 rounded-lg border-2 border-[var(--primary)] bg-[var(--primary)]/10 shadow-sm transition-all"
          : "text-left p-2.5 rounded-lg border border-[var(--border)] bg-[var(--card)] opacity-80 hover:opacity-100 hover:border-[var(--primary)] transition-all";
      }
      if (btnSingle) {
        btnSingle.className = isSingleActive
          ? "text-left p-2.5 rounded-lg border-2 border-[var(--primary)] bg-[var(--primary)]/10 shadow-sm transition-all"
          : "text-left p-2.5 rounded-lg border border-[var(--border)] bg-[var(--card)] opacity-80 hover:opacity-100 hover:border-[var(--primary)] transition-all";
      }
      if (grpBadge) {
        grpBadge.textContent =
          nGrp > 0
            ? `All ${nGrp} Replicate${nGrp === 1 ? "" : "s"}`
            : "All Replicates";
        grpBadge.className = isGroupActive
          ? "px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-[var(--primary)] text-[var(--primary-foreground)]"
          : "px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)]";
      }
      if (sglBadge) {
        sglBadge.textContent = sId ? `1 Pt (${sId.slice(0, 14)})` : "1 Record";
        sglBadge.className = isSingleActive
          ? "px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-[var(--primary)] text-[var(--primary-foreground)]"
          : "px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)]";
      }
      if (grpSum) {
        const sampleLabel =
          currentFindingContext.prepared_sample ||
          currentFindingContext.field_sample ||
          "current sample";
        const expLabel = currentFindingContext.experiment
          ? ` · ${currentFindingContext.experiment}`
          : "";
        grpSum.textContent =
          nGrp > 0
            ? `Flags all ${nGrp} replicates in ${sampleLabel}${expLabel}`
            : "Flags all sibling replicates for this sample, experiment & parameter.";
      }
      if (sglSum) {
        const matchedRep = currentFindingContext.replicates.find(
          (r) => r.record_id === sId,
        );
        const valStr =
          matchedRep &&
          matchedRep.value !== null &&
          matchedRep.value !== undefined
            ? ` (val=${Number(matchedRep.value).toLocaleString(undefined, { maximumFractionDigits: 3 })}${matchedRep.unit ? " " + matchedRep.unit : ""})`
            : "";
        sglSum.textContent = sId
          ? `Flags only record ${sId}${valStr}`
          : "Flags only the selected observation record_id.";
      }
      if (ctxPill) {
        const parts = [
          currentFindingContext.prepared_sample ||
            currentFindingContext.field_sample,
          currentFindingContext.experiment,
          currentFindingContext.parameter_name,
        ].filter(Boolean);
        ctxPill.textContent = parts.length
          ? parts.join(" · ")
          : "Choose Entire Group vs Single Point";
      }

      if (scopeSel && scopeSel.value !== choice) {
        scopeSel.value = choice;
      }
      if (recInput) {
        if (choice === "group") {
          recInput.value = currentFindingContext.groupRecordIds.join("|");
        } else if (choice === "single") {
          recInput.value = sId;
        }
      }
      if (tgtCount) {
        tgtCount.textContent =
          choice === "group"
            ? `Targeting all ${nGrp} replicate(s)`
            : sId
              ? `Targeting 1 replicate (${sId})`
              : "Ad-hoc resource finding";
      }

      if (repWrap && repList) {
        if (currentFindingContext.replicates.length > 0) {
          if (repWrap.classList) repWrap.classList.remove("hidden");
          repList.innerHTML = currentFindingContext.replicates
            .map((rep, idx) => {
              const isSelectedSingle =
                choice === "single" && rep.record_id === sId;
              const isSelectedGroup = choice === "group";
              const activeCls =
                isSelectedSingle || isSelectedGroup
                  ? "bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)] font-bold"
                  : "bg-[var(--card)] text-[var(--foreground)] border-[var(--border)] hover:border-[var(--primary)]";
              const valFormatted =
                rep.value !== null &&
                rep.value !== undefined &&
                !isNaN(Number(rep.value))
                  ? Number(rep.value).toLocaleString(undefined, {
                      maximumFractionDigits: 3,
                    })
                  : "—";
              return `<button type="button" data-rep-id="${rep.record_id}" class="finding-rep-chip px-2 py-0.5 rounded border text-[11px] font-mono transition ${activeCls}" title="Click to focus ${rep.record_id} (Single Point)">Rep ${rep.replicate ?? idx + 1}: ${valFormatted}${rep.unit ? " " + rep.unit : ""} (${rep.record_id})</button>`;
            })
            .join("");
          repList.querySelectorAll(".finding-rep-chip").forEach((btn) => {
            btn.addEventListener("click", () => {
              const rid = btn.getAttribute("data-rep-id");
              if (rid) {
                currentFindingContext.singleRecordId = rid;
                currentFindingContext.choice = "single";
                renderFindingScopePromptUI();
              }
            });
          });
        } else {
          if (repWrap.classList) repWrap.classList.add("hidden");
          repList.innerHTML = "";
        }
      }
    }
    window.renderFindingScopePromptUI = renderFindingScopePromptUI;

    function openSubmitFindingModal(prefill) {
      const doc = resolveDoc();
      if (!doc) return;
      const findingModal = doc.getElementById("modal-submit-finding");
      if (!findingModal) return;

      if (!findingModal._biocirvFindingBound) {
        initSubmitFindingModal(activeFindingResourcesList);
      }

      const pf = prefill || {};
      const pageState =
        typeof state !== "undefined" && state
          ? state
          : root && root.state
            ? root.state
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
            : "proximate";

      const defaultRes =
        pf.resource_name ||
        (pageState && (pageState.resource || pageState.primaryResource)) ||
        (chkSet && chkSet.resources && chkSet.resources.size
          ? Array.from(chkSet.resources)[0]
          : null) ||
        (activeFindingResourcesList && activeFindingResourcesList[0]) ||
        "";

      const discovered = discoverSiblingReplicates(pf, defaultRes);
      const rawScope = String(pf.scope || pf.triage_scope || "").toLowerCase();
      let initialChoice = "group";
      if (
        rawScope === "single" ||
        rawScope === "single_record" ||
        pf.prefer_single === true
      ) {
        initialChoice = "single";
      } else {
        initialChoice = "group";
      }

      currentFindingContext = {
        ...discovered,
        choice: initialChoice,
      };

      const resSel = doc.getElementById("finding-modal-resource");
      if (resSel) {
        const resOptions = Array.from(
          new Set(
            [
              ...(activeFindingResourcesList || []),
              discovered.resource_name,
            ].filter(Boolean),
          ),
        );
        resSel.innerHTML = resOptions
          .map(
            (r) => `<option value="${r}">${String(r).toUpperCase()}</option>`,
          )
          .join("");
        resSel.value = discovered.resource_name || defaultRes;
      }
      const domSel = doc.getElementById("finding-modal-domain");
      if (domSel) {
        const normDom = normalizeDomainKey(
          discovered.analysis_type ||
            (pageState && (pageState.domain || pageState.tab)) ||
            curDom,
        );
        if (
          domSel.options &&
          Array.from(domSel.options).some((o) => o.value === normDom)
        ) {
          domSel.value = normDom;
        }
      }
      const paramInput = doc.getElementById("finding-modal-parameter");
      if (paramInput) {
        paramInput.value =
          discovered.parameter_name || pf.parameter_name || pf.parameter || "";
      }
      const qcSel = doc.getElementById("finding-modal-qc-status");
      if (qcSel) {
        qcSel.value = pf.default_qc_status || pf.new_qc_status || "provisional";
      }
      const client = getQcClient();
      const getDefAssignee =
        (window && window.getDefaultAssigneeEmail) ||
        (client && client.getDefaultAssigneeEmail) ||
        function (e) {
          return e || "";
        };
      const isPlaceholder =
        (window && window.isPlaceholderAnalystEmail) ||
        (client && client.isPlaceholderAnalystEmail) ||
        function (e) {
          return !e;
        };
      const assignInput = doc.getElementById("finding-modal-assigned-email");
      if (assignInput) {
        assignInput.value = getDefAssignee(pf.assigned_to_email);
      }
      if (client && typeof client.hydrateSessionIdentity === "function") {
        client.hydrateSessionIdentity().then(() => {
          if (
            assignInput &&
            (!assignInput.value || isPlaceholder(assignInput.value))
          ) {
            assignInput.value = getDefAssignee(pf.assigned_to_email);
          }
        });
      }
      const noteInput = doc.getElementById("finding-modal-note");
      if (noteInput) noteInput.value = pf.audit_note || pf.note || "";
      const statusEl = doc.getElementById("finding-modal-status");
      if (statusEl && statusEl.classList) statusEl.classList.add("hidden");

      renderFindingScopePromptUI();
      if (findingModal.classList) findingModal.classList.remove("hidden");
    }
    window.openSubmitFindingModal = openSubmitFindingModal;

    function initSubmitFindingModal(activeResourcesList) {
      if (Array.isArray(activeResourcesList) && activeResourcesList.length) {
        activeFindingResourcesList = activeResourcesList.slice();
      }
      const doc = resolveDoc();
      if (!doc) return;

      const findingModal = doc.getElementById("modal-submit-finding");
      const sliceBtn = doc.getElementById("btn-open-slice-modal");
      const bugBtn = doc.getElementById("btn-open-bug-modal");
      const anchorBtn = sliceBtn || bugBtn;

      if (
        findingModal &&
        anchorBtn &&
        anchorBtn.parentElement &&
        !doc.getElementById("btn-open-finding-modal")
      ) {
        const findingBtn = doc.createElement("button");
        findingBtn.id = "btn-open-finding-modal";
        findingBtn.className =
          "px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)] hover:border-[var(--primary)] transition-colors";
        findingBtn.title =
          "Submit an ad-hoc audit finding or flag a record/group in the QC Review Queue";
        findingBtn.textContent = "📝 + Submit Audit Finding";
        anchorBtn.parentElement.insertBefore(findingBtn, anchorBtn);
      }

      const refreshQcBtn = doc.getElementById("btn-refresh-qc-state");
      if (refreshQcBtn && !refreshQcBtn._biocirvRefreshBound) {
        refreshQcBtn._biocirvRefreshBound = true;
        refreshQcBtn.addEventListener("click", () => {
          if (window && typeof window.refreshLiveQcOverlay === "function") {
            window.refreshLiveQcOverlay(true);
          }
        });
      }

      if (!findingModal || findingModal._biocirvFindingBound) {
        return;
      }
      findingModal._biocirvFindingBound = true;

      if (typeof doc.querySelectorAll === "function") {
        doc.querySelectorAll(".finding-rationale-chip").forEach((chipBtn) => {
          chipBtn.addEventListener("click", () => {
            const tag = chipBtn.getAttribute("data-chip");
            if (!tag) return;
            if (selectedFindingChips.has(tag)) {
              selectedFindingChips.delete(tag);
              chipBtn.className =
                "finding-rationale-chip px-2 py-1 rounded-md text-[11px] font-semibold bg-[var(--secondary)] text-[var(--secondary-foreground)] border border-[var(--border)]";
            } else {
              selectedFindingChips.add(tag);
              chipBtn.className =
                "finding-rationale-chip px-2 py-1 rounded-md text-[11px] font-semibold bg-[var(--primary)] text-[var(--primary-foreground)] border border-[var(--primary)]";
            }
          });
        });
      }

      const btnScopeGroup = doc.getElementById("finding-scope-btn-group");
      const btnScopeSingle = doc.getElementById("finding-scope-btn-single");
      const scopeSelectEl = doc.getElementById("finding-modal-scope");
      if (btnScopeGroup) {
        btnScopeGroup.addEventListener("click", () => {
          currentFindingContext.choice = "group";
          renderFindingScopePromptUI();
        });
      }
      if (btnScopeSingle) {
        btnScopeSingle.addEventListener("click", () => {
          currentFindingContext.choice = "single";
          renderFindingScopePromptUI();
        });
      }
      if (scopeSelectEl) {
        scopeSelectEl.addEventListener("change", () => {
          currentFindingContext.choice = scopeSelectEl.value || "group";
          renderFindingScopePromptUI();
        });
      }

      const openFindingBtn = doc.getElementById("btn-open-finding-modal");
      if (openFindingBtn) {
        openFindingBtn.addEventListener("click", () =>
          openSubmitFindingModal({}),
        );
      }

      const openGitHubFromFindingBtn = doc.getElementById(
        "btn-finding-open-github",
      );
      if (openGitHubFromFindingBtn) {
        openGitHubFromFindingBtn.addEventListener("click", () => {
          const resVal =
            (doc.getElementById("finding-modal-resource") || {}).value ||
            currentFindingContext.resource_name ||
            "all";
          const scopeVal =
            (doc.getElementById("finding-modal-scope") || {}).value ||
            currentFindingContext.choice ||
            "group";
          const domVal =
            (doc.getElementById("finding-modal-domain") || {}).value ||
            "proximate";
          const paramVal =
            (
              (doc.getElementById("finding-modal-parameter") || {}).value || ""
            ).trim() || "Observation";
          const recVal =
            (
              (doc.getElementById("finding-modal-record-id") || {}).value || ""
            ).trim() || "(unspecified)";
          const qcVal =
            (doc.getElementById("finding-modal-qc-status") || {}).value ||
            "provisional";
          const noteVal = (
            (doc.getElementById("finding-modal-note") || {}).value || ""
          ).trim();
          const scopeLabel =
            scopeVal === "group"
              ? `Entire Replicate Group (${currentFindingContext.groupRecordIds.length || 1} replicates)`
              : scopeVal === "single"
                ? `Single Data Point (${currentFindingContext.singleRecordId || recVal})`
                : "Resource-Level Finding";
          const urlBuilder =
            (window && window.buildGitHubBugIssueUrl) || buildGitHubBugIssueUrl;
          const url = urlBuilder({
            category: `Data / QC Audit Finding — ${scopeLabel}`,
            resource: resVal,
            domainTab: domVal,
            qcFilter: qcVal,
            title: `[QC Audit] ${resVal} · ${paramVal} (${scopeVal === "group" ? "Replicate Group" : "Single Point"})`,
            description: [
              "**Audit Scope:** " + scopeLabel,
              "**Resource:** `" + resVal + "`",
              "**Sample / Experiment:** `" +
                (currentFindingContext.prepared_sample ||
                  currentFindingContext.field_sample ||
                  "—") +
                "` / `" +
                (currentFindingContext.experiment || "—") +
                "`",
              "**Parameter:** `" + paramVal + "`",
              "**Target Record ID(s):** `" + recVal + "`",
              "**Recommended QC Action:** `" + qcVal + "`",
              "**Rationale Tags:** " +
                (Array.from(selectedFindingChips).join(", ") || "(none)"),
              "",
              "**Analyst Observation / Note:**",
              noteVal ||
                "_Please review this replicate group / data point against raw lab notebooks._",
            ].join("\n"),
            expectedBehavior:
              "Verify bench notebook values and apply QC status `" +
              qcVal +
              "` to " +
              scopeLabel +
              ".",
          });
          if (window && typeof window.open === "function") {
            window.open(url, "_blank", "noopener");
          }
        });
      }

      const exportFindingWorkbenchBtn = doc.getElementById(
        "btn-finding-export-workbench",
      );
      if (exportFindingWorkbenchBtn && findingModal) {
        exportFindingWorkbenchBtn.addEventListener("click", async () => {
          const client = getQcClient();
          if (!client) return;
          const resVal =
            (doc.getElementById("finding-modal-resource") || {}).value ||
            (activeFindingResourcesList && activeFindingResourcesList[0]) ||
            "unknown";
          const scopeVal =
            (doc.getElementById("finding-modal-scope") || {}).value ||
            currentFindingContext.choice ||
            "group";
          const domVal =
            (doc.getElementById("finding-modal-domain") || {}).value ||
            "proximate";
          const paramVal =
            (
              (doc.getElementById("finding-modal-parameter") || {}).value || ""
            ).trim() || "Observation";
          const recVal =
            (
              (doc.getElementById("finding-modal-record-id") || {}).value || ""
            ).trim() || null;
          const qcVal =
            (doc.getElementById("finding-modal-qc-status") || {}).value ||
            "provisional";
          const assignVal =
            (
              (doc.getElementById("finding-modal-assigned-email") || {})
                .value || ""
            ).trim() || null;
          const noteVal = (
            (doc.getElementById("finding-modal-note") || {}).value || ""
          ).trim();

          const rawIdsFromInput = recVal
            ? recVal
                .split("|")
                .map((s) => s.trim())
                .filter(Boolean)
            : [];
          const targetIds =
            scopeVal === "group"
              ? currentFindingContext.groupRecordIds.length
                ? currentFindingContext.groupRecordIds
                : rawIdsFromInput
              : rawIdsFromInput.length
                ? [rawIdsFromInput[0]]
                : currentFindingContext.singleRecordId
                  ? [currentFindingContext.singleRecordId]
                  : [];
          const primaryRecId =
            scopeVal === "single"
              ? targetIds[0] || recVal
              : currentFindingContext.singleRecordId || targetIds[0] || recVal;

          const nowIso = new Date().toISOString();
          const currentAnalystEmail =
            (client.getAnalystIdentity() || {}).email || "";
          const sourceLabel =
            typeof DOMAINS !== "undefined" &&
            typeof currentDomain !== "undefined"
              ? "Page 3 Explorer"
              : "Page 1/2 Visualizer";
          const openWb = Boolean(
            window &&
            window.location &&
            (window.location.protocol === "http:" ||
              window.location.protocol === "https:"),
          );
          const res = await client.exportTrayToWorkbench({
            selection_scope:
              scopeVal === "single" ? "single_record" : "replicate_group",
            resource_name: resVal,
            analysis_type: domVal,
            parameter_name: paramVal,
            prepared_sample: currentFindingContext.prepared_sample || "",
            field_sample: currentFindingContext.field_sample || "",
            experiment: currentFindingContext.experiment || "",
            record_id: primaryRecId,
            target_record_ids: targetIds,
            recommended_qc_status: qcVal,
            assigned_to_email: assignVal,
            note: noteVal || Array.from(selectedFindingChips).join("; "),
            lab_lineage_note: currentFindingContext.lab_lineage_note || "",
            submitted_at: nowIso,
            submitted_by_email: currentAnalystEmail,
            source_label: sourceLabel,
            open_workbench: openWb,
          });
          const statusEl = doc.getElementById("finding-modal-status");
          if (statusEl) {
            const wbUrl =
              res.workbench_url ||
              "/v1/dashboards/metadata/resource_audit_workbench.html";
            statusEl.className =
              "p-2.5 rounded-lg text-xs font-mono badge-pass";
            statusEl.innerHTML = `✓ Exported to <a href="${wbUrl}" class="underline font-bold">⚖️ QC Audit Workbench</a> (${scopeVal === "single" ? "Single Point Only" : "Entire Replicate Group"}).`;
            if (statusEl.classList) statusEl.classList.remove("hidden");
          }
          if (window && typeof window.refreshLiveQcOverlay === "function") {
            window.refreshLiveQcOverlay(false);
          }
        });
      }

      ["btn-close-finding-modal", "btn-cancel-finding-modal"].forEach((id) => {
        const el = doc.getElementById(id);
        if (el && findingModal) {
          el.addEventListener("click", () =>
            findingModal.classList.add("hidden"),
          );
        }
      });

      const confirmFindingBtn = doc.getElementById(
        "btn-confirm-submit-finding",
      );
      if (confirmFindingBtn && findingModal) {
        confirmFindingBtn.addEventListener("click", async () => {
          const client = getQcClient();
          if (!client) return;
          const resVal =
            (doc.getElementById("finding-modal-resource") || {}).value ||
            (activeFindingResourcesList && activeFindingResourcesList[0]) ||
            "unknown";
          const scopeVal =
            (doc.getElementById("finding-modal-scope") || {}).value || "group";
          const domVal =
            (doc.getElementById("finding-modal-domain") || {}).value ||
            "proximate";
          const paramVal =
            (
              (doc.getElementById("finding-modal-parameter") || {}).value || ""
            ).trim() || "Resource-Level Observation";
          const recVal =
            (
              (doc.getElementById("finding-modal-record-id") || {}).value || ""
            ).trim() || null;
          const qcVal =
            (doc.getElementById("finding-modal-qc-status") || {}).value ||
            "provisional";
          const assignVal =
            (
              (doc.getElementById("finding-modal-assigned-email") || {})
                .value || ""
            ).trim() || null;
          const noteVal = (
            (doc.getElementById("finding-modal-note") || {}).value || ""
          ).trim();
          const gsheetSync = Boolean(
            (doc.getElementById("finding-modal-gsheet-sync") || {}).checked,
          );

          const rawIdsFromInput = recVal
            ? recVal
                .split("|")
                .map((s) => s.trim())
                .filter(Boolean)
            : [];
          const targetIds =
            scopeVal === "group"
              ? currentFindingContext.groupRecordIds.length
                ? currentFindingContext.groupRecordIds
                : rawIdsFromInput
              : rawIdsFromInput.length
                ? [rawIdsFromInput[0]]
                : currentFindingContext.singleRecordId
                  ? [currentFindingContext.singleRecordId]
                  : [];
          const primaryRecId =
            scopeVal === "single"
              ? targetIds[0] || recVal
              : currentFindingContext.singleRecordId || targetIds[0] || recVal;

          const nowIso = new Date().toISOString();
          const currentAnalystEmail =
            (client.getAnalystIdentity() || {}).email || "";
          const sourceLabel =
            typeof DOMAINS !== "undefined" &&
            typeof currentDomain !== "undefined"
              ? "Page 3 Explorer"
              : "Page 1/2 Visualizer";
          const result = await client.submitFinding({
            scope:
              scopeVal === "group"
                ? "replicate_group"
                : scopeVal === "single"
                  ? "single_record"
                  : "finding",
            triage_scope: scopeVal,
            resource_name: resVal,
            analysis_type: domVal,
            parameter_name: paramVal,
            prepared_sample: currentFindingContext.prepared_sample || "",
            field_sample: currentFindingContext.field_sample || "",
            experiment: currentFindingContext.experiment || "",
            record_id: primaryRecId,
            target_record_ids: targetIds,
            previous_qc_status: "pass",
            new_qc_status: qcVal,
            rationale_tags: Array.from(selectedFindingChips),
            audit_note:
              noteVal ||
              `Audit finding logged for ${resVal} (${paramVal}, scope=${scopeVal === "group" ? "Entire Replicate Group" : "Single Point"})`,
            lab_lineage_note: currentFindingContext.lab_lineage_note || "",
            submitted_at: nowIso,
            submitted_by_email: currentAnalystEmail,
            source_label: sourceLabel,
            assigned_to_email: assignVal,
            gsheet_writeback_requested: gsheetSync,
          });
          client.broadcastQcUpdate(result.decision);
          if (window && typeof window.refreshLiveQcOverlay === "function") {
            window.refreshLiveQcOverlay(false);
          }

          const upsertDecFn =
            typeof upsertDecisionEntry === "function"
              ? upsertDecisionEntry
              : root && typeof root.upsertDecisionEntry === "function"
                ? root.upsertDecisionEntry
                : null;
          if (upsertDecFn) {
            const repGroupKey = normalizeReplicateGroupKey(
              {
                ...currentFindingContext,
                resource_name: resVal,
                analysis_type: currentFindingContext.analysis_type || domVal,
                parameter: paramVal,
              },
              resVal,
            );
            const localKey =
              scopeVal === "single" && primaryRecId
                ? `rec::${primaryRecId}`
                : `grp::${repGroupKey}`;
            const normServerIdFn =
              (client && client.normalizeServerDecisionId) ||
              (window && window.normalizeServerDecisionId) ||
              qcClientMod.normalizeServerDecisionId ||
              function (v) {
                const n = Number(v);
                return Number.isInteger(n) && n > 0 && n <= 2147483647
                  ? n
                  : null;
              };
            const verifiedApiDecisionId =
              result && result.source === "api" && result.decision
                ? normServerIdFn(result.decision.id)
                : null;
            upsertDecFn(
              localKey,
              {
                decision:
                  qcVal === "pass"
                    ? "keep"
                    : qcVal === "provisional" || qcVal === "in_review"
                      ? "accept_with_note"
                      : qcVal === "re_assay"
                        ? "re_assay"
                        : "exclude_qc_fail",
                api_decision_id:
                  verifiedApiDecisionId !== null
                    ? verifiedApiDecisionId
                    : undefined,
                triage_scope: scopeVal === "single" ? "single" : "group",
                assigned_to_email: assignVal || "",
                note: noteVal || Array.from(selectedFindingChips).join("; "),
                lab_lineage_note: currentFindingContext.lab_lineage_note || "",
                submitted_at: nowIso,
                submitted_by_email: currentAnalystEmail,
                source_label: sourceLabel,
              },
              {
                scope:
                  scopeVal === "single" ? "single_record" : "replicate_group",
                replicate_group_key: repGroupKey,
                resource_name: resVal,
                analysis_type: currentFindingContext.analysis_type || domVal,
                prepared_sample: currentFindingContext.prepared_sample || "",
                field_sample: currentFindingContext.field_sample || "",
                prep_method: currentFindingContext.prep_method || "",
                experiment: currentFindingContext.experiment || "",
                parameter: paramVal,
                record_id: primaryRecId || "",
                record_ids: targetIds.join("|"),
              },
            );
            const renderFn =
              typeof render === "function"
                ? render
                : root && typeof root.render === "function"
                  ? root.render
                  : null;
            if (renderFn) renderFn();
          }

          const statusEl = doc.getElementById("finding-modal-status");
          if (statusEl) {
            const assignMsg = assignVal ? ` · Assigned to ${assignVal}` : "";
            const scopeMsg =
              scopeVal === "group"
                ? `Entire Replicate Group (${targetIds.length || 1} recs)`
                : `Single Point (${primaryRecId || "1 rec"})`;
            const targetFlagParam =
              typeof DOMAINS !== "undefined" &&
              typeof currentDomain !== "undefined"
                ? "?flag_type=visualizer_flagged"
                : "?flag_type=stat_snapshot_flagged";
            statusEl.className =
              "p-2.5 rounded-lg text-xs font-mono badge-pass";
            statusEl.innerHTML = `✓ Queued <strong>${scopeMsg}</strong> (${result.source === "api" ? "API + Seed CSV" : "Browser Local Queue"})${assignMsg}. View &amp; triage in <a href="resource_qc_outlier_dashboard.html?subtab=review_queue" class="underline font-bold">Page 2 Review Queue</a> or <a href="/v1/dashboards/metadata/resource_audit_workbench.html${targetFlagParam}" class="underline font-bold">QC Audit Workbench →</a>.`;
            if (statusEl.classList) statusEl.classList.remove("hidden");
          }
          setTimeout(() => {
            if (findingModal && findingModal.classList) {
              findingModal.classList.add("hidden");
            }
          }, 2500);
        });
      }
    }
    window.initSubmitFindingModal = initSubmitFindingModal;

    return {
      initSubmitFindingModal: initSubmitFindingModal,
      discoverSiblingReplicates: discoverSiblingReplicates,
      renderFindingScopePromptUI: renderFindingScopePromptUI,
      openSubmitFindingModal: openSubmitFindingModal,
    };
  },
);
