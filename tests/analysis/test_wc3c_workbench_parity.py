"""WC-3C parity, escaping, dual-mode portal emission, and deduplication tests for Product 4."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

from analysis.dashboards import (
    ANALYSIS_TABLE_MAP as DASH_ANALYSIS_TABLE_MAP,
    PROXIMATE_CLOSURE_PARAMETERS as DASH_PROXIMATE_CLOSURE_PARAMETERS,
    canonical_domain_slug as dash_canonical_domain_slug,
    compute_canonical_method_signature as dash_compute_canonical_method_signature,
    group_context_label as dash_group_context_label,
    matches_replicate_group_key as dash_matches_replicate_group_key,
    normalize_replicate_group_key as dash_normalize_replicate_group_key,
    proximate_component_bucket as dash_proximate_component_bucket,
    resolve_record_table as dash_resolve_record_table,
    validate_js_syntax,
)
from analysis.metadata import resource_audit_workbench as wb_mod

REPO_ROOT = Path(__file__).resolve().parents[2]
MINIMAL_SNAPSHOT = REPO_ROOT / "tests" / "fixtures" / "minimal_dashboard_snapshot.json"
WORKBENCH_PY = REPO_ROOT / "analysis" / "metadata" / "resource_audit_workbench.py"
WORKBENCH_TPL = (
    REPO_ROOT / "analysis" / "dashboards" / "templates" / "pages" / "audit_workbench.html.j2"
)
WORKBENCH_CSS = (
    REPO_ROOT / "analysis" / "dashboards" / "static" / "css" / "pages" / "audit_workbench.css"
)
WORKBENCH_JS = (
    REPO_ROOT / "analysis" / "dashboards" / "static" / "js" / "pages" / "audit_workbench.js"
)


def test_wc3c_workbench_python_source_slimmed_and_deduplicated() -> None:
    """Verify resource_audit_workbench.py is < 750 lines, has zero HTML/CSS/JS monoliths, and re-exports shared helpers."""
    source_text = WORKBENCH_PY.read_text(encoding="utf-8")
    line_count = len(source_text.splitlines())
    assert line_count < 750, f"Expected resource_audit_workbench.py < 750 lines, got {line_count}"

    for forbidden_monolith_token in (
        "<!DOCTYPE html>",
        "<style>",
        "</style>",
        "<script>",
        "</script>",
        "function initDecisionsFromPayload",
        "__WORKBENCH_PAYLOAD_JSON__",
        "uw-ssec/ca-biositing",
        "sustainability-software-lab/ca-biositing",
        "setInterval(",
    ):
        assert forbidden_monolith_token not in source_text

    # Re-exported symbols must be direct imports from analysis.dashboards.{constants,replicate_keys}
    assert wb_mod.PROXIMATE_CLOSURE_PARAMETERS is DASH_PROXIMATE_CLOSURE_PARAMETERS
    assert wb_mod.ANALYSIS_TABLE_MAP is DASH_ANALYSIS_TABLE_MAP
    assert wb_mod.proximate_component_bucket is dash_proximate_component_bucket
    assert wb_mod.canonical_domain_slug is dash_canonical_domain_slug
    assert wb_mod.group_context_label is dash_group_context_label
    assert wb_mod.compute_canonical_method_signature is dash_compute_canonical_method_signature
    assert wb_mod.resolve_record_table is dash_resolve_record_table
    assert wb_mod.normalize_replicate_group_key is dash_normalize_replicate_group_key
    assert wb_mod.matches_replicate_group_key is dash_matches_replicate_group_key

    spec = wb_mod.PRODUCT_4_SPEC
    assert spec.page_id == "audit_workbench"
    assert spec.template_name == "pages/audit_workbench.html.j2"
    assert spec.output_rel_path == "metadata/resource_audit_workbench.html"
    assert spec.css_files == ("css/pages/audit_workbench.css",)
    assert spec.js_files == ("js/pages/audit_workbench.js",)
    assert spec.include_core_assets is True
    assert spec.include_plotly is True
    assert spec.data_bundle_rel_path == "metadata/workbench_payload.json"


def test_wc3c_static_assets_cleanliness_and_syntax() -> None:
    """Verify extracted template, CSS, and JS exist, pass node --check, and avoid forbidden patterns."""
    assert WORKBENCH_TPL.is_file()
    assert WORKBENCH_CSS.is_file()
    assert WORKBENCH_JS.is_file()

    tpl_text = WORKBENCH_TPL.read_text(encoding="utf-8")
    css_text = WORKBENCH_CSS.read_text(encoding="utf-8")
    js_text = WORKBENCH_JS.read_text(encoding="utf-8")

    assert '{% include "partials/modal_bug_report.html.j2" %}' in tpl_text
    assert ".hidden { display: none !important; }" in css_text
    assert "initBugReportModal(" in js_text
    assert "const DOMAIN_DEFS = [" not in js_text
    assert "setInterval(" not in js_text
    assert "uw-ssec/ca-biositing" not in js_text
    assert "uw-ssec/ca-biositing" not in tpl_text
    assert "sustainability-software-lab/ca-biositing" not in js_text
    assert "sustainability-software-lab/ca-biositing" not in tpl_text

    if shutil.which("node") is not None:
        validate_js_syntax(js_text, label="audit_workbench.js")


def test_wc3c_render_workbench_html_escapes_closing_script_in_bench_notes(
    tmp_path: Path,
) -> None:
    """Verify bench notes containing `</script>`, `</SCRIPT>`, `<!--`, and U+2028/U+2029 are escaped and round-trip cleanly."""
    snapshot = wb_mod.load_snapshot(MINIMAL_SNAPSHOT)
    payload = copy.deepcopy(wb_mod.build_workbench_payload(snapshot))

    hazardous_note = (
        'Bench note </script><script>throw new Error("script_breakout")</script> '
        "and </SCRIPT> and <!-- comment -->\u2028line2\u2029para2"
    )
    assert payload["decisions"], "Expected decisions in minimal payload"
    payload["decisions"][0]["lab_lineage_note"] = hazardous_note
    payload["decisions"][0]["review_note"] = hazardous_note

    html = wb_mod.render_workbench_html(payload)
    assert 'throw new Error("script_breakout")</script>' not in html
    assert "<\\/script>" in html

    inline_scripts = re.findall(
        r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>",
        html,
        flags=re.S | re.I,
    )
    assert len(inline_scripts) == 1

    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node binary not available in PATH")

    harness = tmp_path / "verify_escaped_note.js"
    harness.write_text(
        """
const assert = require("assert");
const els = {};
function makeEl(id) {
  return {
    id, value: "", textContent: "", innerHTML: "", style: {}, className: "",
    checked: false, disabled: false, children: [],
    classList: { add(){}, remove(){}, toggle(){}, contains(){ return false; } },
    appendChild(c){ this.children.push(c); return c; },
    addEventListener(){}, setAttribute(){}, getAttribute(){ return null; },
    querySelectorAll(){ return []; }
  };
}
global.window = {
  location: { pathname: "/v1/dashboards/metadata/resource_audit_workbench.html", search: "" },
  history: { replaceState(){} },
  open(){}
};
global.document = {
  getElementById(id) { if (!els[id]) els[id] = makeEl(id); return els[id]; },
  querySelectorAll(){ return []; },
  createElement(t){ return makeEl(t); },
  body: makeEl("body")
};
global.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
"""
        + inline_scripts[0]
        + """
const hooks = global.window.__WORKBENCH_TEST_HOOKS__;
assert.ok(hooks, "Expected __WORKBENCH_TEST_HOOKS__");
const qc1 = hooks.state.decisionsById["QC-0001"];
assert.ok(qc1, "Expected QC-0001");
assert.ok(qc1.lab_lineage_note.includes("</script><script>"), "Expected literal </script> round-trip");
assert.ok(qc1.lab_lineage_note.includes("</SCRIPT>"), "Expected literal </SCRIPT> round-trip");
assert.ok(qc1.lab_lineage_note.includes("<!-- comment -->"), "Expected literal <!-- round-trip");
process.exit(0);
""",
        encoding="utf-8",
    )
    proc = subprocess.run([node_bin, str(harness)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Escaped note Node execution failed: {proc.stderr}"


def test_wc3c_emit_workbench_portal_page_and_async_bundle_boot(tmp_path: Path) -> None:
    """Verify portal mode emits hashed CSS/JS + metadata/workbench_payload.<sha8>.json and boots asynchronously via loadDashboardBundle()."""
    snapshot = wb_mod.load_snapshot(MINIMAL_SNAPSHOT)
    payload = wb_mod.build_workbench_payload(snapshot)
    portal_root = tmp_path / "portal"
    shared_cache: dict[str, Path] = {}

    html_path = wb_mod.emit_workbench_portal_page(
        payload,
        portal_root=portal_root,
        shared_data_cache=shared_cache,
    )
    assert html_path == (portal_root / "metadata" / "resource_audit_workbench.html").resolve()
    assert html_path.is_file()

    # Also verify CLI --mode portal --portal-root round-trip
    cli_portal_root = tmp_path / "cli_portal"
    cli_proc = subprocess.run(
        [
            sys.executable,
            str(WORKBENCH_PY),
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT),
            "--mode",
            "portal",
            "--portal-root",
            str(cli_portal_root),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 0, f"Portal CLI failed: {cli_proc.stderr}"
    assert (cli_portal_root / "metadata" / "resource_audit_workbench.html").is_file()

    portal_html = html_path.read_text(encoding="utf-8")
    assert "__BIOCIRV_INLINE_BUNDLE__" not in portal_html

    bundle_url_match = re.search(
        r'data-bundle-url="(\./workbench_payload\.[0-9a-f]{8}\.json)"',
        portal_html,
    )
    assert bundle_url_match, f"Expected hashed data-bundle-url in portal HTML:\n{portal_html[:600]}"
    bundle_rel_url = bundle_url_match.group(1)
    bundle_file = (html_path.parent / bundle_rel_url).resolve()
    assert bundle_file.is_file()
    assert json.loads(bundle_file.read_text(encoding="utf-8")) == payload
    assert shared_cache.get("metadata/workbench_payload.json") == bundle_file

    manifest = json.loads((portal_root / "assets" / "manifest.json").read_text(encoding="utf-8"))
    page_entry = manifest["pages"]["audit_workbench"]
    assert page_entry["mode"] == "portal"
    assert page_entry["output_rel_path"] == "metadata/resource_audit_workbench.html"
    assert page_entry["data_bundle"]["path"].startswith("metadata/workbench_payload.")
    assert len(page_entry["js"]) == 2
    assert len(page_entry["css"]) == 2

    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node binary not available in PATH")

    core_js_path = portal_root / page_entry["js"][0]["path"]
    page_js_path = portal_root / page_entry["js"][1]["path"]
    validate_js_syntax(core_js_path.read_text(encoding="utf-8"), label=core_js_path.name)
    validate_js_syntax(page_js_path.read_text(encoding="utf-8"), label=page_js_path.name)

    harness = tmp_path / "run_portal_boot_check.js"
    harness.write_text(
        f"""
const assert = require("assert");
const fs = require("fs");
const bundlePayload = JSON.parse(fs.readFileSync({json.dumps(str(bundle_file))}, "utf8"));
const els = {{}};
function makeEl(id) {{
  const classes = new Set(id === "modal-report-bug" ? ["hidden"] : []);
  const attrs = id === "html" ? {{ "data-bundle-url": {json.dumps(bundle_rel_url)} }} : {{}};
  return {{
    id, value: "", textContent: "", innerHTML: "", style: {{}}, className: "",
    checked: false, disabled: false, children: [], listeners: {{}},
    classList: {{
      add(c) {{ classes.add(c); }},
      remove(c) {{ classes.delete(c); }},
      toggle(c) {{ if (classes.has(c)) classes.delete(c); else classes.add(c); }},
      contains(c) {{ return classes.has(c); }}
    }},
    appendChild(c) {{ this.children.push(c); return c; }},
    addEventListener(ev, fn) {{ (this.listeners[ev] = this.listeners[ev] || []).push(fn); }},
    setAttribute(k, v) {{ attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; }},
    querySelectorAll() {{ return []; }},
    click() {{ (this.listeners["click"] || []).forEach(fn => fn({{ preventDefault(){{}}, stopPropagation(){{}}, target: this }})); }}
  }};
}}
global.window = global;
window.location = {{ pathname: "/v1/dashboards/metadata/resource_audit_workbench.html", search: "", protocol: "http:", origin: "http://localhost:8000" }};
window.history = {{ replaceState(){{}} }};
window.open = () => {{}};
global.localStorage = {{ getItem() {{ return null; }}, setItem(){{}}, removeItem(){{}} }};
let fetchedUrls = [];
global.fetch = async (url) => {{
  fetchedUrls.push(String(url));
  if (String(url) === {json.dumps(bundle_rel_url)}) {{
    return {{ ok: true, status: 200, json: async () => bundlePayload }};
  }}
  return {{ ok: false, status: 404, json: async () => ({{}}) }};
}};
global.document = {{
  documentElement: makeEl("html"),
  body: makeEl("body"),
  getElementById(id) {{ if (!els[id]) els[id] = makeEl(id); return els[id]; }},
  querySelectorAll() {{ return []; }},
  createElement(t) {{ return makeEl(t); }},
  addEventListener() {{}}
}};
"""
        + core_js_path.read_text(encoding="utf-8")
        + "\n"
        + page_js_path.read_text(encoding="utf-8")
        + """
(async () => {
  // Bug modal button must be bound synchronously even before async bundle resolves
  const openBtn = document.getElementById("btn-open-bug-modal");
  assert.ok(openBtn.listeners["click"] && openBtn.listeners["click"].length > 0);

  await new Promise((r) => setTimeout(r, 30));
  const hooks = window.__WORKBENCH_TEST_HOOKS__;
  assert.ok(hooks, "Expected __WORKBENCH_TEST_HOOKS__");
  assert.ok(fetchedUrls.includes("""
        + json.dumps(bundle_rel_url)
        + """));
  assert.ok(hooks.state.decisionsById["QC-0001"], "Expected async bundle to hydrate QC-0001");
  assert.strictEqual(document.getElementById("kpi-total-records").textContent, "37");
  process.exit(0);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
""",
        encoding="utf-8",
    )
    proc = subprocess.run([node_bin, str(harness)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Portal async boot Node check failed: {proc.stderr}"


def test_wc3c_headless_empty_state_has_zero_synthetic_records(tmp_path: Path) -> None:
    """Verify running Product 4 JS without inline bundle or data-bundle-url renders an honest empty state with zero synthetic data."""
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node binary not available in PATH")

    from analysis.dashboards import get_shared_core_js

    combined_js = get_shared_core_js() + "\n" + WORKBENCH_JS.read_text(encoding="utf-8")
    harness = tmp_path / "run_empty_boot_check.js"
    harness.write_text(
        """
const assert = require("assert");
const els = {};
function makeEl(id) {
  return {
    id, value: "", textContent: "", innerHTML: "", style: {}, className: "",
    checked: false, disabled: false, children: [], listeners: {},
    classList: { add(){}, remove(){}, toggle(){}, contains(){ return false; } },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); },
    setAttribute(){}, getAttribute(){ return null; },
    querySelectorAll(){ return []; }
  };
}
global.window = global;
window.location = { pathname: "/test", search: "" };
window.history = { replaceState(){} };
global.document = {
  documentElement: makeEl("html"),
  body: makeEl("body"),
  getElementById(id) { if (!els[id]) els[id] = makeEl(id); return els[id]; },
  querySelectorAll() { return []; },
  createElement(t) { return makeEl(t); },
  addEventListener() {}
};
global.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
"""
        + combined_js
        + """
const hooks = window.__WORKBENCH_TEST_HOOKS__;
assert.ok(hooks);
assert.strictEqual(hooks.state.decisionsOrder.length, 0);
assert.deepStrictEqual(hooks.state.decisionsById, {});
assert.strictEqual(els["qc-queue-tbody"].children.length, 1);
assert.strictEqual(
  els["qc-queue-tbody"].children[0].children[0].textContent,
  "No QC items match the current queue tab and facet filters."
);
process.exit(0);
""",
        encoding="utf-8",
    )
    proc = subprocess.run([node_bin, str(harness)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Empty state Node check failed: {proc.stderr}"
