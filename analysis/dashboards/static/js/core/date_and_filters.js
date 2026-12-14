/* BioCirV Core Date Range Normalization, Record Date Filtering & Filter Token Helpers (UMD) */

(function (root, factory) {
  var api = factory(root, root);
  root.BioCirv = root.BioCirv || {};
  root.BioCirv.dateAndFilters = api;
  var keys = Object.keys(api);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    root.BioCirv[k] = api[k];
    root[k] = api[k];
  }
  if (typeof globalThis !== "undefined" && globalThis !== root) {
    globalThis.BioCirv = globalThis.BioCirv || {};
    globalThis.BioCirv.dateAndFilters = api;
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

    function normalizeFilterTokenArray(spec) {
      if (!spec) return [];
      const arr = Array.isArray(spec)
        ? spec
        : spec instanceof Set
          ? Array.from(spec)
          : String(spec).split(",");
      const out = [];
      const seen = new Set();
      arr.forEach((item) => {
        const tok = String(item || "")
          .trim()
          .toLowerCase();
        if (!tok || tok === "all") return;
        if (!seen.has(tok)) {
          seen.add(tok);
          out.push(tok);
        }
      });
      return out;
    }

    var DEFAULT_FILTER_START_DATE = "2024-01-01";
    var DEFAULT_PICKER_START_DATE = DEFAULT_FILTER_START_DATE;
    window.DEFAULT_FILTER_START_DATE = DEFAULT_FILTER_START_DATE;
    window.DEFAULT_PICKER_START_DATE = DEFAULT_PICKER_START_DATE;

    function normalizeDateRange(fromDt, toDt) {
      let f = String(fromDt || "")
        .trim()
        .slice(0, 10);
      let t = String(toDt || "")
        .trim()
        .slice(0, 10);
      if (f && !/^\d{4}-\d{2}-\d{2}$/.test(f)) f = "";
      if (t && !/^\d{4}-\d{2}-\d{2}$/.test(t)) t = "";
      if (f && t && f > t) {
        const tmp = f;
        f = t;
        t = tmp;
      }
      return { from: f, to: t, hasFilter: Boolean(f || t) };
    }
    window.normalizeDateRange = normalizeDateRange;

    function recordMatchesDateFilter(r, dtType, fromDt, toDt) {
      const range = normalizeDateRange(fromDt, toDt);
      if (!range.hasFilter) return true;
      const mode = ["collected", "run", "any"].includes(
        String(dtType || "any")
          .trim()
          .toLowerCase(),
      )
        ? String(dtType || "any")
            .trim()
            .toLowerCase()
        : "any";
      const isIsoDate = (d) => Boolean(d && /^\d{4}-\d{2}-\d{2}$/.test(d));
      const rawCol =
        r && (r.collected_date || r.collected_at)
          ? String(r.collected_date || r.collected_at)
              .trim()
              .slice(0, 10)
          : "";
      const rawExp =
        r && r.exp_date ? String(r.exp_date).trim().slice(0, 10) : "";
      const rawPrep =
        r && r.prep_date ? String(r.prep_date).trim().slice(0, 10) : "";
      const cDate = isIsoDate(rawCol) ? rawCol : "";
      const rDate = isIsoDate(rawExp)
        ? rawExp
        : isIsoDate(rawPrep)
          ? rawPrep
          : "";
      const inRange = (d) => {
        if (!isIsoDate(d)) return false;
        if (range.from && d < range.from) return false;
        if (range.to && d > range.to) return false;
        return true;
      };
      if (mode === "collected") return inRange(cDate);
      if (mode === "run") return inRange(rDate) || inRange(rawPrep);
      return inRange(cDate) || inRange(rDate) || inRange(rawPrep);
    }
    window.recordMatchesDateFilter = recordMatchesDateFilter;

    function resolveDomElement(el) {
      if (typeof el !== "string") return el || null;
      const doc =
        typeof document !== "undefined" && document
          ? document
          : root && root.document
            ? root.document
            : null;
      return doc && typeof doc.getElementById === "function"
        ? doc.getElementById(el)
        : null;
    }

    function initDateFilterInputs(
      fromEl,
      toEl,
      typeEl,
      clearBtnEl,
      onChangeFn,
    ) {
      if (typeof clearBtnEl === "function" && onChangeFn === undefined) {
        onChangeFn = clearBtnEl;
        clearBtnEl = typeEl;
        typeEl = null;
      }
      fromEl = resolveDomElement(fromEl);
      toEl = resolveDomElement(toEl);
      typeEl = resolveDomElement(typeEl);
      clearBtnEl = resolveDomElement(clearBtnEl);

      let lastClearedAt = 0;
      const syncClearBtnVisibility = () => {
        if (clearBtnEl && clearBtnEl.classList) {
          const hasDate = Boolean(
            (fromEl && fromEl.value) || (toEl && toEl.value),
          );
          clearBtnEl.classList.toggle("hidden", !hasDate);
        }
      };
      const fireChange = () => {
        syncClearBtnVisibility();
        if (typeof onChangeFn === "function") {
          onChangeFn(
            fromEl ? fromEl.value || "" : "",
            toEl ? toEl.value || "" : "",
            typeEl ? typeEl.value || "any" : "any",
          );
        }
      };
      if (fromEl && typeof fromEl.setAttribute === "function") {
        const defaultStartDate = DEFAULT_FILTER_START_DATE || "2024-01-01";
        fromEl.setAttribute("min", "2020-01-01");
        fromEl.setAttribute("placeholder", defaultStartDate);
        const seedDefaultStartDate = () => {
          if (!fromEl.value && Date.now() - lastClearedAt > 350) {
            fromEl.value = defaultStartDate;
            fireChange();
          }
        };
        fromEl.addEventListener("mousedown", seedDefaultStartDate);
        fromEl.addEventListener("focus", seedDefaultStartDate);
        fromEl.addEventListener("input", fireChange);
        fromEl.addEventListener("change", fireChange);
      }
      if (toEl && typeof toEl.setAttribute === "function") {
        toEl.setAttribute("min", "2020-01-01");
        toEl.addEventListener("input", fireChange);
        toEl.addEventListener("change", fireChange);
      }
      if (typeEl && typeof typeEl.addEventListener === "function") {
        typeEl.addEventListener("input", fireChange);
        typeEl.addEventListener("change", fireChange);
      }
      if (clearBtnEl && typeof clearBtnEl.addEventListener === "function") {
        clearBtnEl.addEventListener("click", (e) => {
          e.preventDefault();
          lastClearedAt = Date.now();
          if (fromEl) fromEl.value = "";
          if (toEl) toEl.value = "";
          if (typeEl) typeEl.value = "any";
          fireChange();
        });
      }
      syncClearBtnVisibility();
    }
    window.initDateFilterInputs = initDateFilterInputs;

    return {
      normalizeFilterTokenArray: normalizeFilterTokenArray,
      DEFAULT_FILTER_START_DATE: DEFAULT_FILTER_START_DATE,
      DEFAULT_PICKER_START_DATE: DEFAULT_PICKER_START_DATE,
      normalizeDateRange: normalizeDateRange,
      recordMatchesDateFilter: recordMatchesDateFilter,
      initDateFilterInputs: initDateFilterInputs,
    };
  },
);
