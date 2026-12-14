"""Dedicated parity, dual-mode compilation, and runtime verification tests for WC-3B.

Verifies the Strangler-Fig extraction of Page 3 (Interactive Feedstock Data Visualizer)
and the Quick Resource Canvas Widget out of `analysis/metadata/resource_explorer_dashboard.py`
into modular Jinja2 templates (`visualizer.html.j2`, `quick_widget.html.j2`) and static
CSS/JS assets (`visualizer.css`, `quick_widget.css`, `visualizer.js`, `quick_widget.js`).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analysis.dashboards.compiler import (  # noqa: E402
    content_sha8,
    get_shared_core_js,
    validate_html_inline_scripts,
    validate_js_syntax,
)
from analysis.metadata.resource_analysis_dashboard import (  # noqa: E402
    prepare_dashboard_payload,
)
from analysis.metadata.resource_explorer_dashboard import (  # noqa: E402
    PAGE_3_SPEC,
    QUICK_WIDGET_SPEC,
    build_full_dashboard_html,
    build_quick_widget_html,
    emit_visualizer_portal_page,
    load_ca_counties_lookup,
    prepare_visualizer_payload,
)
from analysis.metadata.resource_insights_engine import (  # noqa: E402
    build_resource_insights,
)

EXPLORER_PY_PATH = REPO_ROOT / "analysis/metadata/resource_explorer_dashboard.py"
SNAPSHOT_PATH = REPO_ROOT / "tests/fixtures/minimal_dashboard_snapshot.json"


@pytest.fixture(scope="module")
def minimal_snapshot() -> dict:
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def full_dashboard_bundle(minimal_snapshot: dict) -> dict:
    insights = build_resource_insights(minimal_snapshot)
    return prepare_dashboard_payload(minimal_snapshot, insights)


def test_resource_explorer_dashboard_py_is_slim_and_free_of_inline_monoliths() -> None:
    src = EXPLORER_PY_PATH.read_text(encoding="utf-8")
    lines = src.splitlines()
    assert len(lines) < 500, (
        f"Expected resource_explorer_dashboard.py < 500 lines, found {len(lines)}"
    )

    # Decoupled from legacy resource_analysis_dashboard modal string constants
    assert "SHARED_SLICE_AND_BUG_MODALS_HTML" not in src
    assert "SHARED_SLICE_AND_BUG_MODALS_JS" not in src

    tree = ast.parse(src)
    string_literals: list[str] = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]

    forbidden_markup_markers = (
        "<!DOCTYPE html",
        "<style",
        "<script",
        "<canvas",
        "renderCurrentView(",
        "initSliceAndBugModals(",
    )
    for lit in string_literals:
        for marker in forbidden_markup_markers:
            assert marker not in lit, (
                f"Found inline HTML/CSS/JS monolith fragment {marker!r} in resource_explorer_dashboard.py"
            )

    # Only the canonical unified SQL extraction query should remain as a large string literal
    large_strings = [lit for lit in string_literals if len(lit) > 1200]
    assert len(large_strings) == 1
    assert "WITH all_recs AS (" in large_strings[0]

    counties = load_ca_counties_lookup()
    assert counties["06000"] == "California (Statewide)"
    assert counties["06099"] == "Stanislaus"
    assert len(counties) == 59

    assert PAGE_3_SPEC.page_id == "visualizer"
    assert PAGE_3_SPEC.template_name == "pages/visualizer.html.j2"
    assert PAGE_3_SPEC.output_rel_path == "metadata/resource_explorer_dashboard.html"
    assert PAGE_3_SPEC.include_core_assets is True
    assert PAGE_3_SPEC.include_plotly is False
    assert PAGE_3_SPEC.data_bundle_rel_path == "metadata/dashboard_bundle.json"

    assert QUICK_WIDGET_SPEC.page_id == "quick_widget"
    assert QUICK_WIDGET_SPEC.template_name == "pages/quick_widget.html.j2"
    assert QUICK_WIDGET_SPEC.output_rel_path == "metadata/quick_resource_widget.html"
    assert QUICK_WIDGET_SPEC.include_core_assets is False
    assert QUICK_WIDGET_SPEC.include_plotly is False


def test_standalone_visualizer_and_quick_widget_compile_and_pass_node_check(
    minimal_snapshot: dict,
) -> None:
    p3_html = build_full_dashboard_html(minimal_snapshot)
    widget_html = build_quick_widget_html(minimal_snapshot)

    validate_html_inline_scripts(p3_html, label="visualizer:standalone.html")
    validate_html_inline_scripts(widget_html, label="quick_widget:standalone.html")

    for label, doc in [("visualizer", p3_html), ("quick_widget", widget_html)]:
        body_closes = [
            m.start() for m in re.finditer(r"</body>", doc, flags=re.IGNORECASE)
        ]
        assert len(body_closes) == 1, f"{label} must contain exactly one </body> tag"
        assert body_closes[0] > len(doc) - 60, f"{label} </body> must be at EOF"
        assert "setInterval(" not in doc
        assert "uw-ssec/ca-biositing" not in doc
        assert '<script src="https://cdn.tailwindcss.com"></script>' in doc
        assert 'id="biocirv-inline-bundle"' in doc

    assert "<title>BioCirV — Interactive Feedstock Data Visualizer</title>" in p3_html
    assert "<title>BioCirV — Quick Resource Canvas Widget</title>" in widget_html
    assert '<option value="qc_pass" selected>qc_pass: pass</option>' in p3_html
    assert "4. DB Environment Drift" in p3_html
    assert 'id="modal-export-slice"' in p3_html
    assert 'id="modal-report-bug"' in p3_html
    assert 'id="audit-flag-show-me-popover"' in p3_html

    # Page 3's own static assets must not contain legacy paired calorimetry_xrd references
    shared_core_js = get_shared_core_js()
    assert shared_core_js in p3_html
    p3_own_source = p3_html.replace(shared_core_js, "")
    assert "calorimetry_xrd" not in p3_own_source


def test_emit_visualizer_portal_page_shares_hashed_dashboard_bundle_and_cli(
    minimal_snapshot: dict,
    full_dashboard_bundle: dict,
    tmp_path: Path,
) -> None:
    portal_root = tmp_path / "portal"
    metadata_dir = portal_root / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)

    # Simulate Pages 1 & 2 (WC-3A) having already emitted metadata/dashboard_bundle.<sha8>.json
    bundle_json = json.dumps(
        full_dashboard_bundle, separators=(",", ":"), ensure_ascii=False
    )
    bundle_sha8 = content_sha8(bundle_json)
    preexisting_bundle = metadata_dir / f"dashboard_bundle.{bundle_sha8}.json"
    preexisting_bundle.write_text(bundle_json, encoding="utf-8")

    shared_cache: dict[str, Path] = {
        "metadata/dashboard_bundle.json": preexisting_bundle,
    }
    emitted_html_path = emit_visualizer_portal_page(
        minimal_snapshot,
        portal_root=portal_root,
        shared_data_cache=shared_cache,
    )

    assert emitted_html_path == metadata_dir / "resource_explorer_dashboard.html"
    assert emitted_html_path.is_file()

    # Confirm zero duplicate dashboard_bundle.*.json files were written
    emitted_bundles = list(metadata_dir.glob("dashboard_bundle.*.json"))
    assert emitted_bundles == [preexisting_bundle]

    portal_html = emitted_html_path.read_text(encoding="utf-8")
    validate_html_inline_scripts(portal_html, label="visualizer:portal.html")
    assert f'data-bundle-url="./dashboard_bundle.{bundle_sha8}.json"' in portal_html
    assert 'id="biocirv-inline-bundle"' not in portal_html
    assert "../assets/biocirv-core." in portal_html
    assert "../assets/visualizer." in portal_html

    manifest = json.loads(
        (portal_root / "assets/manifest.json").read_text(encoding="utf-8")
    )
    vis_entry = manifest["pages"]["visualizer"]
    assert vis_entry["mode"] == "portal"
    assert vis_entry["output_rel_path"] == "metadata/resource_explorer_dashboard.html"
    assert (
        vis_entry["data_bundle"]["path"]
        == f"metadata/dashboard_bundle.{bundle_sha8}.json"
    )
    assert vis_entry["data_bundle"]["sha8"] == bundle_sha8
    assert len(vis_entry["css"]) == 2
    assert len(vis_entry["js"]) == 2

    for js_meta in vis_entry["js"]:
        js_path = portal_root / js_meta["path"]
        assert js_path.is_file()
        validate_js_syntax(js_path.read_text(encoding="utf-8"), label=js_path.name)

    # Verify CLI --mode portal execution
    cli_portal_root = tmp_path / "cli_portal"
    proc = subprocess.run(
        [
            sys.executable,
            str(EXPLORER_PY_PATH),
            "--from-snapshot",
            str(SNAPSHOT_PATH),
            "--mode",
            "portal",
            "--portal-root",
            str(cli_portal_root),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert (cli_portal_root / "metadata/resource_explorer_dashboard.html").is_file()
    assert len(list((cli_portal_root / "metadata").glob("dashboard_bundle.*.json"))) == 1


def test_visualizer_dual_mode_runtime_highlight_rk_pulse_ring_and_brush_zoom(
    minimal_snapshot: dict,
    full_dashboard_bundle: dict,
    tmp_path: Path,
) -> None:
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node binary not available")

    # 1. Build standalone HTML (uses slim_payload via #biocirv-inline-bundle)
    standalone_html = build_full_dashboard_html(minimal_snapshot)
    inline_scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>",
        standalone_html,
        flags=re.S | re.I,
    )
    assert len(inline_scripts) >= 3

    # 2. Emit portal assets & test both standalone (inline slim_payload) and portal (async fetch of full_dashboard_bundle)
    portal_root = tmp_path / "runtime_portal"
    emit_visualizer_portal_page(
        full_dashboard_bundle,
        portal_root=portal_root,
        shared_data_cache={},
    )
    manifest = json.loads(
        (portal_root / "assets/manifest.json").read_text(encoding="utf-8")
    )
    core_js_path = portal_root / manifest["pages"]["visualizer"]["js"][0]["path"]
    page_js_path = portal_root / manifest["pages"]["visualizer"]["js"][1]["path"]
    bundle_path = portal_root / manifest["pages"]["visualizer"]["data_bundle"]["path"]

    # Compute a real proximate replicate group key from minimal_snapshot for Almond Hulls
    slim_payload = prepare_visualizer_payload(minimal_snapshot)

    harness_code = r"""
const fs = require("fs");
const vm = require("vm");

const input = JSON.parse(fs.readFileSync(0, "utf8"));

function runVisualizerScenario(mode, scriptsToRun, bundleJsonObj) {
  const elements = {};
  const canvasOps = [];

  function makeClassList(initial = []) {
    const set = new Set(initial);
    return {
      add(...cls) { cls.forEach((c) => set.add(c)); },
      remove(...cls) { cls.forEach((c) => set.delete(c)); },
      toggle(c, force) {
        if (force === undefined) {
          if (set.has(c)) { set.delete(c); return false; }
          set.add(c); return true;
        }
        if (force) set.add(c); else set.delete(c);
        return Boolean(force);
      },
      contains(c) { return set.has(c); },
    };
  }

  function makeEl(id) {
    const attrs = {};
    if (id === "html" && mode === "portal") {
      attrs["data-bundle-url"] = "./dashboard_bundle.mock.json";
    }
    if (id === "html" || id === "body") {
      attrs["data-theme"] = "dark";
      attrs["data-user-theme"] = "dark";
    }
    const initialHidden = [
      "modal-report-bug",
      "modal-export-slice",
      "modal-analyst-signin",
      "modal-submit-finding",
      "audit-flag-show-me-popover",
      "hover-tooltip",
      "click-audit-popover",
      "btn-reset-zoom",
      "inline-checklist-drawer",
    ].includes(id)
      ? ["hidden"]
      : [];
    return {
      id,
      value: id === "filter-status" ? "qc_pass" : id === "rep-mode-select" ? "individual" : "",
      textContent: "",
      innerHTML: "",
      className: initialHidden.join(" "),
      style: { display: "none" },
      dataset: {},
      checked: id === "chk-explorer-suppress-trace",
      disabled: false,
      offsetLeft: 0,
      offsetTop: 0,
      width: 760,
      height: 420,
      options: Array.from({ length: 8 }, () => ({ textContent: "" })),
      listeners: {},
      classList: makeClassList(initialHidden),
      addEventListener(evt, fn) {
        if (!this.listeners[evt]) this.listeners[evt] = [];
        this.listeners[evt].push(fn);
      },
      dispatch(evt, payload) {
        (this.listeners[evt] || []).forEach((fn) => fn(payload));
      },
      setAttribute(k, v) { attrs[k] = String(v); },
      getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
      appendChild() {},
      removeChild() {},
      insertBefore() {},
      querySelector() { return makeEl("qs"); },
      querySelectorAll() { return []; },
      closest() { return null; },
      parentElement: {
        clientWidth: 760,
        clientHeight: 420,
        removeChild() {},
        insertBefore() {},
        getBoundingClientRect() { return { width: 760, height: 420, top: 0, left: 0 }; },
      },
      getContext() {
        const ctxState = { strokeStyle: "", fillStyle: "", lineWidth: 1, lineDash: [] };
        return new Proxy(ctxState, {
          get(target, prop) {
            if (prop in target) return target[prop];
            if (prop === "measureText") return (txt) => ({ width: String(txt || "").length * 6 });
            if (prop === "createLinearGradient") return () => ({ addColorStop() {} });
            if (prop === "setLineDash") return (d) => { target.lineDash = Array.isArray(d) ? d.slice() : []; };
            if (prop === "arc") {
              return (x, y, r) => {
                canvasOps.push({
                  op: "arc",
                  x,
                  y,
                  r,
                  strokeStyle: target.strokeStyle,
                  lineWidth: target.lineWidth,
                  lineDash: target.lineDash.slice(),
                });
              };
            }
            return () => {};
          },
          set(target, prop, val) {
            target[prop] = val;
            return true;
          },
        });
      },
      getBoundingClientRect() { return { width: 760, height: 420, top: 0, left: 0 }; },
    };
  }

  const storage = {};
  const winListeners = {};
  const sandbox = {
    console,
    setTimeout: (fn) => { fn(); return 1; },
    clearTimeout: () => {},
    URLSearchParams,
    Blob: class {},
    BroadcastChannel: class { postMessage() {} close() {} },
    CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } },
    devicePixelRatio: 1,
    requestAnimationFrame: (cb) => cb(),
    localStorage: {
      getItem(k) { return Object.prototype.hasOwnProperty.call(storage, k) ? storage[k] : null; },
      setItem(k, v) { storage[k] = String(v); },
      removeItem(k) { delete storage[k]; },
    },
    location: {
      protocol: "http:",
      origin: "http://localhost:8000",
      pathname: "/v1/dashboards/metadata/resource_explorer_dashboard.html",
      search: input.initialSearch,
      href: "http://localhost:8000/v1/dashboards/metadata/resource_explorer_dashboard.html" + input.initialSearch,
    },
    history: { replaceState() {}, pushState() {} },
    navigator: { clipboard: { writeText: async () => {} } },
    URL: { createObjectURL: () => "blob:mock", revokeObjectURL: () => {} },
    addEventListener(evt, fn) {
      if (!winListeners[evt]) winListeners[evt] = [];
      winListeners[evt].push(fn);
    },
    dispatchEvent() {},
    fetch: async (url) => {
      if (String(url).includes("dashboard_bundle")) {
        return {
          ok: true,
          status: 200,
          json: async () => bundleJsonObj,
        };
      }
      return { ok: false, status: 503, json: async () => ({}) };
    },
  };
  sandbox.document = {
    title: "BioCirV — Interactive Feedstock Data Visualizer",
    readyState: "complete",
    documentElement: makeEl("html"),
    body: makeEl("body"),
    head: makeEl("head"),
    getElementById(id) {
      if (!elements[id]) elements[id] = makeEl(id);
      return elements[id];
    },
    querySelector() { return makeEl("qs"); },
    querySelectorAll() { return []; },
    createElement(tag) { return makeEl(tag); },
    addEventListener() {},
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  sandbox.self = sandbox;

  const ctx = vm.createContext(sandbox);
  for (const code of scriptsToRun) {
    vm.runInContext(code, ctx);
  }
  return { ctx, elements, canvasOps, storage };
}

(async () => {
  // First run standalone to discover an exact proximate replicate_group_key
  const preRun = runVisualizerScenario("standalone", input.standaloneScripts, input.slimPayload);
  const proxRow = preRun.ctx.ALL_ROWS.find((r) => r.domain === "proximate" && typeof r.value === "number");
  const targetRk = preRun.ctx.normalizeReplicateGroupKey(proxRow, proxRow.resource_name);

  input.initialSearch =
    "?resource=" +
    encodeURIComponent(proxRow.resource_name) +
    "&type=proximate&highlight_rk=" +
    encodeURIComponent(targetRk);

  // Run standalone with ?highlight_rk=
  const standaloneRes = runVisualizerScenario("standalone", input.standaloneScripts, input.slimPayload);

  // Run portal with ?highlight_rk= (async fetch of full_dashboard_bundle)
  const portalRes = runVisualizerScenario("portal", input.portalScripts, input.fullBundle);
  await new Promise((resolve) => setTimeout(resolve, 30));

  function inspectScenario(res) {
    const bluePulseRings = res.canvasOps.filter(
      (op) => op.op === "arc" && Math.abs(op.r - 8.5) < 1e-6 && op.strokeStyle === "#2563eb"
    );
    const redDashedRings = res.canvasOps.filter(
      (op) => op.op === "arc" && op.strokeStyle === "#dc2626" && op.lineDash.length > 0
    );

    // Simulate 2D rectangular brush zoom on #plot-canvas
    const canvas = res.elements["plot-canvas"];
    canvas.dispatch("mousedown", { button: 0, clientX: 120, clientY: 90 });
    canvas.dispatch("mousemove", { clientX: 320, clientY: 240 });
    canvas.dispatch("mouseup", { clientX: 320, clientY: 240 });
    const zoomAfterBrush = res.ctx.state.zoomBounds
      ? JSON.parse(JSON.stringify(res.ctx.state.zoomBounds))
      : null;
    const resetBtnVisible = res.elements["btn-reset-zoom"].style.display === "inline-flex";

    // Double-click resets zoomBounds to null and hides #btn-reset-zoom
    canvas.dispatch("dblclick", {});
    const zoomAfterReset = res.ctx.state.zoomBounds;
    const resetBtnHiddenAfterReset = res.elements["btn-reset-zoom"].style.display === "none";

    // Toggle theme dark -> light
    res.ctx.toggleTheme();
    const themeAfterToggle = res.ctx.document.documentElement.getAttribute("data-user-theme");

    return {
      rowCount: res.ctx.ALL_ROWS.length,
      activeResources: res.ctx.ACTIVE_RESOURCES,
      highlightRk: res.ctx.__HIGHLIGHT_RK__,
      bluePulseRingCount: bluePulseRings.length,
      redDashedRingCount: redDashedRings.length,
      zoomAfterBrush,
      resetBtnVisible,
      zoomAfterReset,
      resetBtnHiddenAfterReset,
      themeAfterToggle,
      storedTheme: res.storage.biocirv_theme,
    };
  }

  const out = {
    targetRk,
    standalone: inspectScenario(standaloneRes),
    portal: inspectScenario(portalRes),
  };
  process.stdout.write(JSON.stringify(out));
})();
"""
    proc = subprocess.run(
        [node_bin, "-e", harness_code],
        input=json.dumps(
            {
                "initialSearch": "?type=proximate",
                "standaloneScripts": inline_scripts,
                "portalScripts": [
                    core_js_path.read_text(encoding="utf-8"),
                    page_js_path.read_text(encoding="utf-8"),
                ],
                "slimPayload": slim_payload,
                "fullBundle": json.loads(bundle_path.read_text(encoding="utf-8")),
            }
        ),
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert proc.returncode == 0, f"Dual-mode Node runtime failed:\n{proc.stderr}"
    result = json.loads(proc.stdout.strip())

    # Standalone (slim_payload) and Portal (full dashboard_bundle) must hydrate identical rows & resources
    assert result["standalone"]["rowCount"] == len(minimal_snapshot["rows"])
    assert result["portal"]["rowCount"] == len(minimal_snapshot["rows"])
    assert (
        result["standalone"]["activeResources"] == result["portal"]["activeResources"]
    )

    for mode_key in ("standalone", "portal"):
        mode_res = result[mode_key]
        assert mode_res["highlightRk"] == result["targetRk"]
        assert mode_res["bluePulseRingCount"] >= 1, (
            f"{mode_key} did not render ?highlight_rk= outer pulse ring"
        )
        assert mode_res["redDashedRingCount"] >= 1, (
            f"{mode_key} did not render ?highlight_rk= inner dashed ring"
        )
        zb = mode_res["zoomAfterBrush"]
        assert zb is not None, f"{mode_key} 2D brush drag did not update state.zoomBounds"
        assert zb["xMax"] > zb["xMin"]
        assert zb["yMax"] > zb["yMin"]
        assert mode_res["resetBtnVisible"] is True
        assert mode_res["zoomAfterReset"] is None
        assert mode_res["resetBtnHiddenAfterReset"] is True
        assert mode_res["themeAfterToggle"] == "light"
        assert mode_res["storedTheme"] == "light"


def test_quick_widget_runtime_execution_and_theme_toggle(
    minimal_snapshot: dict,
) -> None:
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node binary not available")

    widget_html = build_quick_widget_html(minimal_snapshot)
    inline_scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>",
        widget_html,
        flags=re.S | re.I,
    )
    assert len(inline_scripts) >= 3

    harness = r"""
const fs = require("fs");
const vm = require("vm");
const scripts = JSON.parse(fs.readFileSync(0, "utf8"));

const elements = {};
function makeEl(id) {
  const attrs = { "data-theme": "dark", "data-user-theme": "dark" };
  const classes = new Set();
  return {
    id,
    value: id === "w-domain" ? "proximate" : id === "w-qc" ? "pass" : "ALL",
    textContent: "",
    innerHTML: "",
    className: "",
    style: {},
    width: 460,
    height: 265,
    listeners: {},
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, f) {
        if (f === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); return; }
        if (f) classes.add(c); else classes.delete(c);
      },
      contains(c) { return classes.has(c); },
    },
    addEventListener(e, fn) { (this.listeners[e] = this.listeners[e] || []).push(fn); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] || null; },
    getBoundingClientRect() { return { width: 460, height: 265, left: 0, top: 0 }; },
    getContext() {
      return new Proxy({}, { get: () => () => {} });
    },
  };
}

const sandbox = {
  console,
  devicePixelRatio: 1,
  localStorage: { getItem: () => null, setItem() {} },
  addEventListener() {},
};
sandbox.document = {
  documentElement: makeEl("html"),
  body: makeEl("body"),
  getElementById(id) {
    if (!elements[id]) elements[id] = makeEl(id);
    return elements[id];
  },
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
sandbox.self = sandbox;

const ctx = vm.createContext(sandbox);
for (const s of scripts) {
  vm.runInContext(s, ctx);
}

const badgeBefore = elements["w-badge-count"].textContent;
ctx.setWidgetTab("strip");
ctx.toggleWidgetTheme();
const themeNow = sandbox.document.documentElement.getAttribute("data-user-theme");

process.stdout.write(JSON.stringify({
  badgeBefore,
  resourceOptionsHtml: elements["w-resource"].innerHTML,
  kpisHtml: elements["w-kpis"].innerHTML,
  themeNow,
}));
"""
    proc = subprocess.run(
        [node_bin, "-e", harness],
        input=json.dumps(inline_scripts),
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert proc.returncode == 0, f"Quick widget Node runtime failed:\n{proc.stderr}"
    out = json.loads(proc.stdout.strip())
    assert "obs" in out["badgeBefore"]
    assert "All Resources (" in out["resourceOptionsHtml"]
    assert "Slice Mean:" in out["kpisHtml"]
    assert out["themeNow"] == "light"


def test_slice_modal_single_closure_no_resource_leak_and_ca_county_merge(
    minimal_snapshot: dict,
    full_dashboard_bundle: dict,
    tmp_path: Path,
) -> None:
    """Regression test for WC-3B review fixes:
    1. openSliceExportModal('Walnut Shells') + #btn-download-slice-csv-modal click exports
       ONLY Walnut Shells with zero leaked Almond Hulls / Corn Stover rows.
    2. ALL_ROWS county_name resolves 'Stanislaus' for '06099' even when RAW_DATA.county_lookup
       only contains {'06000': 'California (Statewide)'}.
    3. <body> carries no hardcoded data-user-theme='dark' attribute (preventing light-theme FOUC).
    """
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node binary not available")

    # Python payload county_lookup merge check
    partial_county_input = {
        **minimal_snapshot,
        "county_lookup": {"06000": "California (Statewide)"},
    }
    prepared = prepare_visualizer_payload(partial_county_input)
    assert prepared["county_lookup"]["06000"] == "California (Statewide)"
    assert prepared["county_lookup"]["06099"] == "Stanislaus"
    assert prepared["county_lookup"]["06007"] == "Butte"
    assert len(prepared["county_lookup"]) == 59

    # Verify <body> has no hardcoded data-user-theme="dark" in standalone or portal HTML
    p3_html = build_full_dashboard_html(minimal_snapshot)
    qw_html = build_quick_widget_html(minimal_snapshot)
    portal_root = tmp_path / "review_fixes_portal"
    portal_html_path = emit_visualizer_portal_page(
        full_dashboard_bundle,
        portal_root=portal_root,
        shared_data_cache={},
    )
    portal_html = portal_html_path.read_text(encoding="utf-8")

    for doc_label, doc in [
        ("visualizer_standalone", p3_html),
        ("quick_widget_standalone", qw_html),
        ("visualizer_portal", portal_html),
    ]:
        body_tag_match = re.search(r"<body\b[^>]*>", doc, flags=re.I)
        assert body_tag_match is not None, f"{doc_label} missing <body> tag"
        assert "data-user-theme=" not in body_tag_match.group(0), (
            f"{doc_label} <body> must not hardcode data-user-theme: {body_tag_match.group(0)}"
        )

    assert '[data-theme="dark"]' in p3_html
    assert '[data-theme="light"]' in p3_html
    assert '[data-theme="dark"]' in qw_html
    assert '[data-theme="light"]' in qw_html

    manifest = json.loads(
        (portal_root / "assets/manifest.json").read_text(encoding="utf-8")
    )
    core_js_code = (
        portal_root / manifest["pages"]["visualizer"]["js"][0]["path"]
    ).read_text(encoding="utf-8")
    page_js_code = (
        portal_root / manifest["pages"]["visualizer"]["js"][1]["path"]
    ).read_text(encoding="utf-8")

    # Force portal bundle to have ONLY {"06000": "California (Statewide)"} in county_lookup
    sparse_county_bundle = {
        **full_dashboard_bundle,
        "county_lookup": {"06000": "California (Statewide)"},
    }

    harness = r"""
const fs = require("fs");
const vm = require("vm");
const input = JSON.parse(fs.readFileSync(0, "utf8"));

const elements = {};
const capturedBlobs = [];
const capturedDownloads = [];

function makeClassList(initial = []) {
  const set = new Set(initial);
  return {
    add(...cls) { cls.forEach((c) => set.add(c)); },
    remove(...cls) { cls.forEach((c) => set.delete(c)); },
    toggle(c, force) {
      if (force === undefined) {
        if (set.has(c)) { set.delete(c); return false; }
        set.add(c); return true;
      }
      if (force) set.add(c); else set.delete(c);
      return Boolean(force);
    },
    contains(c) { return set.has(c); },
  };
}

function makeEl(id) {
  const attrs = id === "html"
    ? { "data-bundle-url": "./dashboard_bundle.sparse.json", "data-theme": "dark", "data-user-theme": "dark" }
    : {};
  const initialHidden = ["modal-report-bug", "modal-export-slice", "inline-checklist-drawer"].includes(id)
    ? ["hidden"]
    : [];
  const defaultChecked = [
    "slice-qc-pass",
    "slice-mask-analyst",
    "slice-page-char",
    "slice-page-explorer",
    "chk-explorer-suppress-trace",
  ].includes(id);
  return {
    id,
    value: id === "filter-status" ? "qc_pass" : id === "slice-date-type" ? "any" : "",
    href: "",
    download: "",
    textContent: "",
    innerHTML: "",
    className: initialHidden.join(" "),
    style: {},
    dataset: {},
    checked: defaultChecked,
    disabled: false,
    width: 760,
    height: 420,
    options: Array.from({ length: 8 }, () => ({ textContent: "" })),
    listeners: {},
    classList: makeClassList(initialHidden),
    addEventListener(evt, fn) {
      if (!this.listeners[evt]) this.listeners[evt] = [];
      this.listeners[evt].push(fn);
    },
    click() {
      if (this.download) {
        capturedDownloads.push(this.download);
      }
      (this.listeners.click || []).forEach((fn) =>
        fn({ preventDefault() {}, stopPropagation() {}, target: this })
      );
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    appendChild() {},
    removeChild() {},
    insertBefore() {},
    querySelector() { return makeEl("qs"); },
    querySelectorAll() { return []; },
    closest() { return null; },
    parentElement: {
      clientWidth: 760,
      clientHeight: 420,
      removeChild() {},
      insertBefore() {},
      getBoundingClientRect() { return { width: 760, height: 420, top: 0, left: 0 }; },
    },
    getContext() {
      return new Proxy({}, {
        get(_t, prop) {
          if (prop === "measureText") return () => ({ width: 40 });
          if (prop === "createLinearGradient") return () => ({ addColorStop() {} });
          return () => {};
        },
      });
    },
    getBoundingClientRect() { return { width: 760, height: 420, top: 0, left: 0 }; },
  };
}

let resolveBundleFetch = null;
const sandbox = {
  console,
  setTimeout,
  clearTimeout,
  URLSearchParams,
  Blob: class {
    constructor(parts, opts) {
      this.text = (parts || []).join("");
      this.type = opts && opts.type;
      capturedBlobs.push(this.text);
    }
  },
  BroadcastChannel: class { postMessage() {} close() {} },
  CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } },
  devicePixelRatio: 1,
  requestAnimationFrame: (cb) => cb(),
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: {
    protocol: "http:",
    origin: "http://localhost:8000",
    pathname: "/v1/dashboards/metadata/resource_explorer_dashboard.html",
    search: "?type=proximate",
    href: "http://localhost:8000/v1/dashboards/metadata/resource_explorer_dashboard.html?type=proximate",
  },
  history: { replaceState() {}, pushState() {} },
  navigator: { clipboard: { writeText: async () => {} } },
  URL: { createObjectURL: () => "blob:slice", revokeObjectURL: () => {} },
  addEventListener() {},
  dispatchEvent() {},
  fetch: (url) => {
    if (String(url).includes("dashboard_bundle")) {
      return new Promise((resolve) => {
        resolveBundleFetch = () =>
          resolve({
            ok: true,
            status: 200,
            json: async () => input.sparseBundle,
          });
      });
    }
    return Promise.resolve({ ok: false, status: 503, json: async () => ({}) });
  },
};
sandbox.document = {
  title: "BioCirV — Interactive Feedstock Data Visualizer",
  readyState: "complete",
  documentElement: makeEl("html"),
  body: makeEl("body"),
  head: makeEl("head"),
  getElementById(id) {
    if (!elements[id]) elements[id] = makeEl(id);
    return elements[id];
  },
  querySelector() { return makeEl("qs"); },
  querySelectorAll() { return []; },
  createElement(tag) { return makeEl(tag); },
  addEventListener() {},
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
sandbox.self = sandbox;

(async () => {
  const ctx = vm.createContext(sandbox);
  vm.runInContext(input.coreJs, ctx);
  vm.runInContext(input.pageJs, ctx);

  // Before bundle fetch resolves, #btn-open-bug-modal must already work!
  sandbox.document.getElementById("btn-open-bug-modal").click();
  const bugOpenedBeforeFetch = !sandbox.document
    .getElementById("modal-report-bug")
    .classList.contains("hidden");
  ctx.closeBugReportModal();

  // Now let loadDashboardBundle()'s microtask invoke fetch(), then resolve the bundle response
  await Promise.resolve();
  resolveBundleFetch();
  await new Promise((r) => setTimeout(r, 30));

  // Verify GEOID 06099 resolves to "Stanislaus" despite sparse county_lookup
  const stanislausRows = ctx.ALL_ROWS.filter((r) => r.geoid === "06099");
  const stanislausCountyNames = Array.from(new Set(stanislausRows.map((r) => r.county_name)));

  // Open slice export modal explicitly scoped to "Walnut Shells" and click CSV download
  ctx.openSliceExportModal("Walnut Shells");
  const previewText = sandbox.document.getElementById("slice-preview-count").textContent;
  sandbox.document.getElementById("btn-download-slice-csv-modal").click();

  process.stdout.write(JSON.stringify({
    bugOpenedBeforeFetch,
    stanislausRowCount: stanislausRows.length,
    stanislausCountyNames,
    previewText,
    csvText: capturedBlobs[0] || "",
    downloadFilename: capturedDownloads[0] || "",
  }));
})();
"""
    proc = subprocess.run(
        [node_bin, "-e", harness],
        input=json.dumps(
            {
                "coreJs": core_js_code,
                "pageJs": page_js_code,
                "sparseBundle": sparse_county_bundle,
            }
        ),
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert proc.returncode == 0, f"Regression harness failed:\n{proc.stderr}"
    out = json.loads(proc.stdout.strip())

    assert out["bugOpenedBeforeFetch"] is True
    assert out["stanislausRowCount"] > 0
    assert out["stanislausCountyNames"] == ["Stanislaus"]

    assert '"Walnut Shells"' in out["previewText"]
    assert out["downloadFilename"] == "walnut_shells_collaborator_slice_pass.csv"
    csv_lines = [ln for ln in out["csvText"].splitlines() if ln.strip()]
    assert len(csv_lines) >= 2, "Expected header + Walnut Shells rows in exported CSV"
    assert "Walnut Shells" in out["csvText"]
    assert "Almond Hulls" not in out["csvText"]
    assert "Corn Stover" not in out["csvText"]

    # Also verify standalone HTML mode openSliceExportModal('Walnut Shells') -> CSV download has zero leaked rows
    standalone_scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>",
        p3_html,
        flags=re.S | re.I,
    )
    standalone_proc = subprocess.run(
        [
            node_bin,
            "-e",
            harness.replace(
                'vm.runInContext(input.coreJs, ctx);\n  vm.runInContext(input.pageJs, ctx);',
                'for (const s of input.standaloneScripts) { vm.runInContext(s, ctx); }',
            ).replace(
                "await Promise.resolve();\n  resolveBundleFetch();\n  await new Promise((r) => setTimeout(r, 30));",
                "",
            ),
        ],
        input=json.dumps({"standaloneScripts": standalone_scripts}),
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert standalone_proc.returncode == 0, standalone_proc.stderr
    standalone_out = json.loads(standalone_proc.stdout.strip())
    assert standalone_out["stanislausCountyNames"] == ["Stanislaus"]
    assert standalone_out["downloadFilename"] == "walnut_shells_collaborator_slice_pass.csv"
    assert "Walnut Shells" in standalone_out["csvText"]
    assert "Almond Hulls" not in standalone_out["csvText"]
    assert "Corn Stover" not in standalone_out["csvText"]
