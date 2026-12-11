"""WC-3A Parity, Dual-Mode Compilation & Adversarial Regression Tests for Pages 1 & 2.

Verifies:
1. `analysis/metadata/resource_analysis_dashboard.py` is slimmed (< 600 lines) with zero inline HTML/CSS/JS monolith strings.
2. Standalone mode (`build_analysis_dashboard_html`, `build_qc_outlier_dashboard_html`, `build_collaborator_slice_html`) preserves all public contracts, omits `#biocirv-inline-bundle` duplication, passes `node --check` on all `<script>` blocks, and renders an honest empty state with clean header titles and zero synthetic fallback data.
3. Byte-identical `DOMAIN_DEFS` + `normalizeDomainKey` across Page 1, Page 2, and Page 3.
4. Portal mode (`emit_analysis_portal_pages` and CLI `--mode portal`) emits content-hashed core/page CSS & JS assets, shares a single `metadata/dashboard_bundle.<sha8>.json`, boots asynchronously via `loadDashboardBundle()`, and populates `#finding-modal-resource` after hydration.
5. All 5 Page 1 tabs and all 5 Page 2 sub-tabs (including `state.subtab = "rsd"` with `flagCnt > 0` calling `escapeHtml`) render across all resources in Node without throwing.
6. Standalone and portal slice exports (`inlineExternalAssetsForStandaloneSlice` + `injectSlicedBundleIntoHtml`) have zero unselected-resource leakage (no `data-default-resource`), embed `slicedBundle` once (not twice), and pass `node --check`.
7. `load_ca_counties_lookup()` supports lowercase GeoJSON properties and resolves `'06099'` -> `'Stanislaus'`.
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
SNAPSHOT_PATH = REPO_ROOT / "tests" / "fixtures" / "minimal_dashboard_snapshot.json"
GENERATOR_PATH = REPO_ROOT / "analysis" / "metadata" / "resource_analysis_dashboard.py"

from analysis.dashboards import get_shared_core_js
from analysis.dashboards.constants import PLOTLY_CDN_URL, TAILWIND_CDN_URL
from analysis.metadata import resource_analysis_dashboard as rad
from analysis.metadata.resource_explorer_dashboard import build_full_dashboard_html
from analysis.metadata.resource_insights_engine import build_resource_insights


@pytest.fixture(scope="module")
def sample_bundle() -> dict:
    raw = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    insights = build_resource_insights(raw)
    return rad.prepare_dashboard_payload(raw, insights)


def _node_dom_preamble(extra_globals: str = "") -> str:
    return (
        """
const elements = {};
function makeEl(id) {
  const cls = new Set(id === "modal-report-bug" || id === "modal-export-slice" ? ["hidden"] : []);
  const attrs = {};
  return {
    id, value: "", textContent: "", innerHTML: "", className: "", style: {},
    dataset: {},
    checked: true, options: [{ value: "pass" }], listeners: {},
    classList: {
      add(...c) { c.forEach(x => cls.add(x)); },
      remove(...c) { c.forEach(x => cls.delete(x)); },
      toggle(c, f) { if (f === undefined) { if (cls.has(c)) cls.delete(c); else cls.add(c); } else if (f) cls.add(c); else cls.delete(c); },
      contains(c) { return cls.has(c); }
    },
    addEventListener(e, fn) { (this.listeners[e] = this.listeners[e] || []).push(fn); },
    removeEventListener() {},
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    appendChild() {}, removeChild() {}, insertBefore() {},
    querySelector() { return makeEl("qs"); },
    querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 120, height: 36 }; },
    click() { (this.listeners["click"] || []).forEach(fn => fn({ preventDefault(){}, stopPropagation(){}, target: this })); }
  };
}
global.window = global;
window.location = { search: "", href: "http://localhost:8000/v1/dashboards/metadata/test.html", origin: "http://localhost:8000", pathname: "/v1/dashboards/metadata/test.html", protocol: "http:" };
window.history = { replaceState() {}, pushState() {} };
window.addEventListener = () => {};
window.dispatchEvent = () => {};
window.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
global.CustomEvent = class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } };
global.BroadcastChannel = class { postMessage() {} close() {} };
global.Plotly = { newPlot() {}, react() {}, purge() {}, Plots: { resize() {} } };
global.document = {
  title: "Test Dashboard",
  readyState: "complete",
  documentElement: makeEl("html"),
  body: makeEl("body"),
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  querySelector() { return makeEl("qs"); },
  querySelectorAll() { return []; },
  createElement(t) { return makeEl(t); },
  addEventListener() {}
};
global.fetch = async () => ({ ok: false, status: 404, json: async () => ({}) });
"""
        + extra_globals
    )


def test_generator_line_count_and_zero_inline_html_js_monoliths() -> None:
    """Verify `resource_analysis_dashboard.py` is < 600 lines with zero large HTML/CSS/JS string literals."""
    source = GENERATOR_PATH.read_text(encoding="utf-8")
    lines = source.splitlines()
    assert len(lines) < 600, (
        f"Expected resource_analysis_dashboard.py < 600 lines, got {len(lines)}"
    )

    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value
            line_span = len(val.splitlines())
            assert line_span < 40, (
                f"Found multi-dozen-line string literal ({line_span} lines) at L{node.lineno}"
            )
            lowered = val.lower()
            assert "<!doctype html" not in lowered
            assert "<script" not in lowered
            assert "<style" not in lowered

    for required_symbol in (
        "REPO_ROOT",
        "DEFAULT_OUTPUT_DIR",
        "GITHUB_ISSUES_NEW_URL",
        "SHARED_CSS",
        "SHARED_SLICE_AND_BUG_MODALS_HTML",
        "SHARED_SLICE_AND_BUG_MODALS_JS",
        "PAGE_1_SPEC",
        "PAGE_2_SPEC",
        "build_github_bug_issue_url",
        "_normalize_qc_statuses",
        "load_ca_counties_lookup",
        "_normalize_filter_list",
        "prepare_dashboard_payload",
        "build_analysis_dashboard_html",
        "build_qc_outlier_dashboard_html",
        "emit_analysis_portal_pages",
        "build_collaborator_slice_html",
        "main",
    ):
        assert hasattr(rad, required_symbol), f"Missing public symbol: {required_symbol}"


def test_standalone_pages_1_2_render_pass_node_check_and_domain_defs_parity(
    sample_bundle: dict, tmp_path: Path
) -> None:
    """Verify standalone rendering, `node --check` on every `<script>`, and Page 1/2/3 DOMAIN_DEFS parity."""
    p1_html = rad.build_analysis_dashboard_html(sample_bundle)
    p2_html = rad.build_qc_outlier_dashboard_html(sample_bundle)
    raw = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    p3_html = build_full_dashboard_html(raw)

    node_bin = shutil.which("node")
    assert node_bin is not None, "node executable required"

    for label, html_doc in (("page1", p1_html), ("page2", p2_html)):
        assert "<!DOCTYPE html>" in html_doc
        assert TAILWIND_CDN_URL in html_doc
        assert PLOTLY_CDN_URL in html_doc
        assert "data-bundle-url=" not in html_doc
        assert "data-default-resource=" not in html_doc
        assert '<script id="biocirv-inline-bundle"' not in html_doc
        assert '<link rel="stylesheet"' not in html_doc
        assert "<script defer src=" not in html_doc
        assert "setInterval(" not in html_doc
        assert "uw-ssec/ca-biositing" not in html_doc

        body_closes = [m.start() for m in re.finditer(r"</body>", html_doc, flags=re.I)]
        assert len(body_closes) == 1
        assert body_closes[0] > len(html_doc) - 60

        inline_scripts = [
            s
            for s in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html_doc, flags=re.S | re.I)
            if s.strip()
        ]
        assert len(inline_scripts) == 2
        for idx, script_code in enumerate(inline_scripts):
            js_path = tmp_path / f"{label}_inline_{idx}.js"
            js_path.write_text(script_code, encoding="utf-8")
            proc = subprocess.run(
                [node_bin, "--check", str(js_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, f"{label} script #{idx} failed node --check:\n{proc.stderr}"

    domain_defs_pattern = re.compile(
        r"(const DOMAIN_DEFS = \[.*?\];\s*window\.DOMAIN_DEFS = DOMAIN_DEFS;\s*function normalizeDomainKey\(raw\) \{.*?\}\s*window\.normalizeDomainKey = normalizeDomainKey;)",
        re.S,
    )
    m_p1 = domain_defs_pattern.search(p1_html)
    m_p2 = domain_defs_pattern.search(p2_html)
    m_p3 = domain_defs_pattern.search(p3_html)
    assert m_p1 and m_p2 and m_p3
    assert m_p1.group(1) == m_p2.group(1) == m_p3.group(1)


def test_empty_bundle_renders_honest_empty_state_with_clean_header_titles(
    tmp_path: Path,
) -> None:
    """Verify zero hardcoded demo resources ('almond hulls') leak and header titles omit empty '·  —'."""
    node_bin = shutil.which("node")
    assert node_bin is not None

    empty_bundle = {
        "str_cols": ["resource_name", "analysis_type", "parameter", "unit", "qc_status"],
        "dicts": {
            "resource_name": [],
            "analysis_type": [],
            "parameter": [],
            "unit": [],
            "qc_status": [],
        },
        "rows": [],
        "resources": [],
        "field_samples": [],
        "prepared_samples": [],
        "insights": {},
        "catalog_medians": {},
        "county_lookup": {},
    }
    p1_empty = rad.build_analysis_dashboard_html(empty_bundle)
    p2_empty = rad.build_qc_outlier_dashboard_html(empty_bundle)

    for label, html_doc, expected_title in (
        ("p1", p1_empty, "BioCirV — Feedstock Characterization & Conversion"),
        ("p2", p2_empty, "BioCirV — Statistical QC, Precision & Lab Notes Audit"),
    ):
        assert "almond hulls" not in html_doc.lower()
        assert "data-default-resource=" not in html_doc
        assert 'const DEFAULT_RESOURCE = "";' in html_doc
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        proc = subprocess.run(
            [node_bin, "-"],
            input=_node_dom_preamble()
            + "\n"
            + scripts[-1]
            + '\nprocess.stdout.write(JSON.stringify({ hdr: document.getElementById("hdr-title").textContent }));\n',
            text=True,
            capture_output=True,
            check=False,
            timeout=15,
        )
        assert proc.returncode == 0, f"Empty {label} failed in Node:\n{proc.stderr}"
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        assert out["hdr"] == expected_title
        assert "·  —" not in out["hdr"]


def test_portal_mode_shares_single_hashed_bundle_and_boots_async_in_node(
    sample_bundle: dict, tmp_path: Path
) -> None:
    """Verify `emit_analysis_portal_pages` and CLI `--mode portal` share a single hashed JSON bundle and boot via fetch."""
    portal_root = tmp_path / "portal"
    shared_cache: dict[str, Path] = {}

    char_path, qc_path = rad.emit_analysis_portal_pages(
        sample_bundle,
        portal_root=portal_root,
        shared_data_cache=shared_cache,
    )

    assert char_path == (portal_root / "metadata" / "resource_analysis_dashboard.html").resolve()
    assert qc_path == (portal_root / "metadata" / "resource_qc_outlier_dashboard.html").resolve()
    assert char_path.is_file() and qc_path.is_file()

    bundle_files = list((portal_root / "metadata").glob("dashboard_bundle.*.json"))
    assert len(bundle_files) == 1
    shared_bundle_file = bundle_files[0]
    assert shared_cache.get("metadata/dashboard_bundle.json") == shared_bundle_file
    assert json.loads(shared_bundle_file.read_text(encoding="utf-8")) == sample_bundle

    char_html = char_path.read_text(encoding="utf-8")
    qc_html = qc_path.read_text(encoding="utf-8")
    expected_bundle_attr = f'data-bundle-url="./{shared_bundle_file.name}"'
    for html_doc in (char_html, qc_html):
        assert expected_bundle_attr in html_doc
        assert "data-default-resource=" not in html_doc
        assert "const BUNDLE =" not in html_doc
        assert 'window.__BIOCIRV_DEFAULT_RESOURCE__ = "almond hulls";' in html_doc
        assert '<script id="biocirv-inline-bundle"></script>' in html_doc
        # Empty #biocirv-inline-bundle tag must appear BEFORE <script defer src="...">
        assert html_doc.index('<script id="biocirv-inline-bundle"></script>') < html_doc.index(
            "<script defer src="
        )

    manifest_path = portal_root / "assets" / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert set(manifest["pages"].keys()) == {"characterization", "qc_outlier"}
    assert (
        manifest["pages"]["characterization"]["data_bundle"]
        == manifest["pages"]["qc_outlier"]["data_bundle"]
    )

    node_bin = shutil.which("node")
    assert node_bin is not None

    for page_path, html_doc in ((char_path, char_html), (qc_path, qc_html)):
        asset_refs = re.findall(
            r'(?:<link[^>]+href|<script[^>]+src|data-bundle-url)="(\.[^"]+)"',
            html_doc,
        )
        assert len(asset_refs) >= 5
        for rel_ref in asset_refs:
            resolved = (page_path.parent / rel_ref).resolve()
            assert resolved.is_file(), f"Broken relative asset URL '{rel_ref}' in {page_path.name}"

    for js_asset in (portal_root / "assets").glob("*.js"):
        proc = subprocess.run(
            [node_bin, "--check", str(js_asset)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"{js_asset.name} failed node --check:\n{proc.stderr}"

    core_js_file = next((portal_root / "assets").glob("biocirv-core.*.js"))
    char_js_file = next((portal_root / "assets").glob("characterization.*.js"))
    qc_js_file = next((portal_root / "assets").glob("qc_outlier.*.js"))

    for label, page_js_file in (("page1", char_js_file), ("page2", qc_js_file)):
        harness = tmp_path / f"portal_boot_{label}.js"
        harness.write_text(
            _node_dom_preamble(
                f"""
const fs = require("fs");
const bundleJson = JSON.parse(fs.readFileSync({json.dumps(str(shared_bundle_file))}, "utf8"));
let bundleFetchCalls = 0;
document.documentElement.setAttribute("data-theme", "dark");
document.documentElement.setAttribute("data-bundle-url", "./{shared_bundle_file.name}");
window.__BIOCIRV_DEFAULT_RESOURCE__ = "almond hulls";
global.fetch = async (url) => {{
  if (String(url).includes("dashboard_bundle.")) {{
    bundleFetchCalls += 1;
    return {{ ok: true, status: 200, json: async () => bundleJson }};
  }}
  return {{ ok: false, status: 404, json: async () => ({{}}) }};
}};
"""
            )
            + "\n"
            + core_js_file.read_text(encoding="utf-8")
            + "\n"
            + page_js_file.read_text(encoding="utf-8")
            + """
setTimeout(() => {
  document.getElementById("btn-open-bug-modal").click();
  const bugOpened = !document.getElementById("modal-report-bug").classList.contains("hidden");
  window.openSubmitFindingModal({});
  const findingResHtml = document.getElementById("finding-modal-resource").innerHTML;
  process.stdout.write(JSON.stringify({
    bundleFetchCalls,
    activeResource: window.state && window.state.resource,
    recordCount: Array.isArray(window.ALL_RECORDS) ? window.ALL_RECORDS.length : 0,
    resourceCount: Array.isArray(window.ACTIVE_RESOURCES) ? window.ACTIVE_RESOURCES.length : 0,
    bugOpened,
    findingResHtml
  }));
  process.exit(0);
}, 50);
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [node_bin, str(harness)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        assert proc.returncode == 0, f"Portal boot harness failed for {label}:\n{proc.stderr}"
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        assert out["bundleFetchCalls"] == 1
        assert out["activeResource"].lower() == "almond hulls"
        assert out["recordCount"] == 37
        assert out["resourceCount"] == 3
        assert out["bugOpened"] is True
        # Verify #finding-modal-resource populated all 3 active resources after async portal hydration
        for expected_res in ("ALMOND HULLS", "CORN STOVER", "WALNUT SHELLS"):
            assert expected_res in out["findingResHtml"].upper()

    cli_portal_root = tmp_path / "cli_portal"
    cli_proc = subprocess.run(
        [
            sys.executable,
            str(GENERATOR_PATH),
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
    assert cli_proc.returncode == 0, f"CLI --mode portal failed:\n{cli_proc.stderr}"
    assert (cli_portal_root / "metadata" / "resource_analysis_dashboard.html").is_file()
    assert (cli_portal_root / "metadata" / "resource_qc_outlier_dashboard.html").is_file()
    assert len(list((cli_portal_root / "metadata").glob("dashboard_bundle.*.json"))) == 1


def test_all_page1_tabs_and_page2_subtabs_including_rsd_flagcnt_render_in_node(
    sample_bundle: dict,
) -> None:
    """Verify all 5 Page 1 tabs and all 5 Page 2 sub-tabs (including `rsd` with `flagCnt > 0`) render cleanly."""
    node_bin = shutil.which("node")
    assert node_bin is not None

    # Inject a flagged param_rsd_table entry on Page 2 bundle so `flagCnt > 0` exercises `escapeHtml(...)`
    enriched_bundle = json.loads(json.dumps(sample_bundle))
    first_res = next(iter(enriched_bundle["insights"].keys()))
    enriched_bundle["insights"][first_res].setdefault("outlier_screening", {}).setdefault(
        "by_tab", {}
    ).setdefault("proximate", {}).setdefault("param_rsd_table", []).append(
        {
            "analysis_type": "Proximate Analysis",
            "parameter": "Ash & Solids",
            "unit": "%",
            "n_obs": 3,
            "n_groups": 1,
            "within_rsd_pct": 28.4,
            "within_sd": 1.8,
            "between_rsd_pct": None,
            "between_sd": None,
            "pooled_sd": 1.8,
            "flagged_groups": 2,
            "flagged_active": 2,
            "below_cutoff": False,
            "driver_tone": "warn",
            "driver_badge": "Assay Scatter",
        }
    )

    p1_html = rad.build_analysis_dashboard_html(enriched_bundle)
    p2_html = rad.build_qc_outlier_dashboard_html(enriched_bundle)

    p1_script = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", p1_html, flags=re.S)[-1]
    p2_script = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", p2_html, flags=re.S)[-1]

    p1_proc = subprocess.run(
        [node_bin, "-"],
        input=_node_dom_preamble()
        + "\n"
        + p1_script
        + """
const renderedTabs = [];
for (const res of window.ACTIVE_RESOURCES) {
  window.state.resource = res;
  for (const tab of ["overview", "proximate", "compositional", "elemental", "conversion"]) {
    window.state.tab = tab;
    window.render({ push: false });
    renderedTabs.push(`${res}:${tab}:${document.getElementById("tab-content").innerHTML.length}`);
  }
}
process.stdout.write(JSON.stringify({ count: renderedTabs.length }));
""",
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert p1_proc.returncode == 0, f"Page 1 tab sweep failed:\n{p1_proc.stderr}"
    assert json.loads(p1_proc.stdout.strip().splitlines()[-1])["count"] == 15

    p2_proc = subprocess.run(
        [node_bin, "-"],
        input=_node_dom_preamble()
        + "\n"
        + p2_script
        + """
let rsdShowMeFound = false;
let count = 0;
for (const res of window.ACTIVE_RESOURCES) {
  window.state.resource = res;
  for (const sub of ["outliers", "rsd", "notes", "explorer", "review_queue"]) {
    window.state.subtab = sub;
    window.render({ push: false });
    const html = document.getElementById("qc-content").innerHTML;
    if (sub === "rsd" && html.includes("btn-show-me-flag") && html.includes("Ash &amp; Solids")) {
      rsdShowMeFound = true;
    }
    count += 1;
  }
}
process.stdout.write(JSON.stringify({ count, rsdShowMeFound }));
""",
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert p2_proc.returncode == 0, f"Page 2 subtab sweep failed:\n{p2_proc.stderr}"
    p2_out = json.loads(p2_proc.stdout.strip().splitlines()[-1])
    assert p2_out["count"] == 15
    assert p2_out["rsdShowMeFound"] is True


def test_standalone_and_portal_slice_export_zero_leak_single_bundle_and_node_check(
    tmp_path: Path,
) -> None:
    """Verify standalone & portal slice exports leak zero unselected resources, embed bundle once, and pass `node --check`."""
    node_bin = shutil.which("node")
    assert node_bin is not None

    raw = {
        "str_cols": [
            "resource_name",
            "analysis_type",
            "prepared_sample",
            "field_sample",
            "prep_method",
            "experiment",
            "parameter",
            "unit",
            "qc_status",
            "analyst",
            "provider",
            "note",
        ],
        "dicts": {
            "resource_name": ["almond hulls", "wheat straw"],
            "analysis_type": ["Proximate Analysis"],
            "prepared_sample": ["AH-PS-01", "WS-PS-02"],
            "field_sample": ["AH-FS-01", "WS-FS-02"],
            "prep_method": ["Oven 105C"],
            "experiment": ["EXP-01"],
            "parameter": ["moisture"],
            "unit": ["%"],
            "qc_status": ["pass"],
            "analyst": ["a@lbl.gov"],
            "provider": ["capstan"],
            "note": ["UNIQUE_WS_SLICE_MARKER_771"],
        },
        "rows": [
            ["REC-AH-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 8.2, "2025-10-01"],
            ["REC-WS-1", 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 9.4, "2025-10-02"],
        ],
        "resources": [{"name": "almond hulls"}, {"name": "wheat straw"}],
        "field_samples": [
            {"name": "AH-FS-01", "resource_name": "almond hulls", "collected_at": "2025-09-01"},
            {"name": "WS-FS-02", "resource_name": "wheat straw", "collected_at": "2025-09-02"},
        ],
        "prepared_samples": [
            {"name": "AH-PS-01", "resource_name": "almond hulls", "field_sample_name": "AH-FS-01"},
            {"name": "WS-PS-02", "resource_name": "wheat straw", "field_sample_name": "WS-FS-02"},
        ],
    }
    insights = build_resource_insights(raw)
    base_bundle = rad.prepare_dashboard_payload(raw, insights)
    p1_standalone = rad.build_analysis_dashboard_html(base_bundle)
    p2_standalone = rad.build_qc_outlier_dashboard_html(base_bundle)

    portal_root = tmp_path / "slice_portal"
    char_portal_path, qc_portal_path = rad.emit_analysis_portal_pages(
        base_bundle, portal_root=portal_root
    )

    harness = tmp_path / "run_slice_export_checks.js"
    harness.write_text(
        _node_dom_preamble()
        + "\n"
        + get_shared_core_js()
        + f"""
const fs = require("fs");
const path = require("path");
(async () => {{
  const baseBundle = {json.dumps(base_bundle)};
  const p1Standalone = fs.readFileSync({json.dumps(str(tmp_path / "p1_s.html"))}, "utf8");
  const p2Standalone = fs.readFileSync({json.dumps(str(tmp_path / "p2_s.html"))}, "utf8");
  const p1PortalRaw = fs.readFileSync({json.dumps(str(char_portal_path))}, "utf8");
  const p2PortalRaw = fs.readFileSync({json.dumps(str(qc_portal_path))}, "utf8");
  const metaDir = {json.dumps(str(char_portal_path.parent))};

  const sliced = window.buildClientSideSlicedBundle(
    baseBundle, ["wheat straw"], ["pass"], true, {{}}, ["char", "qc"]
  );
  const s1 = window.injectSlicedBundleIntoHtml(p1Standalone, sliced, "wheat straw");
  const s2 = window.injectSlicedBundleIntoHtml(p2Standalone, sliced, "wheat straw");

  const localFetch = async (relUrl) => {{
    const diskPath = path.resolve(metaDir, relUrl);
    return {{ ok: true, status: 200, text: async () => fs.readFileSync(diskPath, "utf8") }};
  }};
  const p1Inlined = await window.inlineExternalAssetsForStandaloneSlice(p1PortalRaw, localFetch);
  const p2Inlined = await window.inlineExternalAssetsForStandaloneSlice(p2PortalRaw, localFetch);
  const ps1 = window.injectSlicedBundleIntoHtml(p1Inlined, sliced, "wheat straw");
  const ps2 = window.injectSlicedBundleIntoHtml(p2Inlined, sliced, "wheat straw");

  fs.writeFileSync({json.dumps(str(tmp_path / "sliced_expected.json"))}, JSON.stringify(sliced));
  fs.writeFileSync({json.dumps(str(tmp_path / "out_s1.html"))}, s1);
  fs.writeFileSync({json.dumps(str(tmp_path / "out_s2.html"))}, s2);
  fs.writeFileSync({json.dumps(str(tmp_path / "out_ps1.html"))}, ps1);
  fs.writeFileSync({json.dumps(str(tmp_path / "out_ps2.html"))}, ps2);
  process.exit(0);
}})();
""",
        encoding="utf-8",
    )
    (tmp_path / "p1_s.html").write_text(p1_standalone, encoding="utf-8")
    (tmp_path / "p2_s.html").write_text(p2_standalone, encoding="utf-8")

    proc = subprocess.run([node_bin, str(harness)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Slice export Node check failed:\n{proc.stderr}"

    sliced_expected_str = (tmp_path / "sliced_expected.json").read_text(encoding="utf-8")
    expected_rec_ws_hits = sliced_expected_str.count('"REC-WS-1"')
    expected_marker_hits = sliced_expected_str.count("UNIQUE_WS_SLICE_MARKER_771")
    assert expected_rec_ws_hits >= 1
    assert expected_marker_hits >= 1
    assert sliced_expected_str.count('"collaborator_slice_mode":true') == 1

    for out_name in ("out_s1.html", "out_s2.html", "out_ps1.html", "out_ps2.html"):
        exported_html = (tmp_path / out_name).read_text(encoding="utf-8")
        assert "almond hulls" not in exported_html.lower(), f"Leaked 'almond hulls' in {out_name}"
        assert "ah-ps-01" not in exported_html.lower(), f"Leaked 'AH-PS-01' in {out_name}"
        assert "rec-ah-1" not in exported_html.lower(), f"Leaked 'REC-AH-1' in {out_name}"
        assert "data-bundle-url=" not in exported_html, f"Unstripped data-bundle-url in {out_name}"
        assert "<script defer src=" not in exported_html, f"Uninlined script src in {out_name}"
        # Verify sliced bundle is embedded ONCE (never duplicated into a second bundle block!)
        assert exported_html.count('"collaborator_slice_mode":true') == 1, (
            f"Expected sliced bundle embedded once in {out_name}"
        )
        rec_ws_hits = exported_html.count('"REC-WS-1"')
        assert rec_ws_hits == expected_rec_ws_hits, (
            f"Expected {expected_rec_ws_hits} REC-WS-1 hits in {out_name}, got {rec_ws_hits}"
        )
        marker_hits = exported_html.count("UNIQUE_WS_SLICE_MARKER_771")
        assert marker_hits == expected_marker_hits, (
            f"Expected {expected_marker_hits} marker hits in {out_name}, got {marker_hits}"
        )

        inline_scripts = [
            s
            for s in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", exported_html, flags=re.S | re.I)
            if s.strip()
        ]
        assert len(inline_scripts) >= 2
        for idx, script_src in enumerate(inline_scripts):
            js_file = tmp_path / f"{out_name}_{idx}.js"
            js_file.write_text(script_src, encoding="utf-8")
            chk = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True, check=False)
            assert chk.returncode == 0, f"{out_name} script #{idx} failed node --check:\n{chk.stderr}"


def test_load_ca_counties_lookup_resolves_lowercase_geojson_properties() -> None:
    """Verify `load_ca_counties_lookup()` resolves all 58 California counties including `'06099'` -> `'Stanislaus'`."""
    lookup = rad.load_ca_counties_lookup()
    assert lookup["06000"] == "California (Statewide)"
    assert lookup.get("06099") == "Stanislaus"
    assert lookup.get("06001") == "Alameda"
    assert lookup.get("06113") == "Yolo"
    assert len(lookup) >= 59
