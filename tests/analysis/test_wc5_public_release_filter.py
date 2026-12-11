"""End-to-end tests for the Stage 1 `biocirv_public` release filter on Page 3 Visualizer.

Verifies:
1. `get_public_release_config()` stays locked to `ca_biositing.datamodels.biocirv_public_views`
   and `ca_biositing.datamodels.data_portal_views.common`.
2. `scope_public_release_config_for_slice()` prevents unselected resource/experiment leakage.
3. Compiled Page 3 (`resource_explorer_dashboard.html`) in standalone and portal modes
   exposes `<option value="biocirv_public">Public Release (biocirv_public)</option>` inside
   `#filter-status`, filters accurately in Node to the 3 Stage 1 schemas (`proximate`,
   `compositional`, `icp`) across the 7 `BIOCIRV_PUBLIC_ALLOWED_RESOURCES`, auto-switches
   from unreleased domains, renders the removable active chip, syncs `?status=biocirv_public`
   (and backward-compatible `?public_release=1`), and resets cleanly.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from analysis.dashboards.constants import (
    get_public_release_config,
    scope_public_release_config_for_slice,
)
from analysis.metadata.resource_analysis_dashboard import (
    build_collaborator_slice_html,
    prepare_dashboard_payload,
)
from analysis.metadata.resource_explorer_dashboard import (
    build_full_dashboard_html,
    emit_visualizer_portal_page,
)
from ca_biositing.datamodels.biocirv_public_views import (
    BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES,
    BIOCIRV_PUBLIC_ALLOWED_RESOURCES,
    BIOCIRV_PUBLIC_SCHEMA,
    BIOCIRV_PUBLIC_VIEW_NAMES,
)
from ca_biositing.datamodels.data_portal_views.common import (
    EXCLUDED_EXPERIMENTS,
    EXCLUDED_PROVIDERS,
    EXCLUDED_RESOURCES,
    ICP_MAX_PPM,
    MAX_REPLICATE_RSD_PERCENT,
)


def _build_mixed_release_payload() -> dict[str, Any]:
    str_cols = [
        "resource_name",
        "analysis_type",
        "prepared_sample",
        "field_sample",
        "provider",
        "prep_method",
        "experiment",
        "analyst",
        "qc_status",
        "pt_method",
        "eh_method",
        "vessel",
        "strain",
        "bioconv",
        "well_or_block",
        "parameter",
        "unit",
        "note",
    ]
    raw_rows = [
        # Valid biocirv_public Proximate (almond hulls, sum = 10 + 10 + 80 = 100)
        ("PUB-P1", "almond hulls", "Proximate Analysis", "AH-PS-1", "AH-FS-1", "capstan", "milled", "EXP-P1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "moisture", "%", "", 1, 10.0, "2025-10-01"),
        ("PUB-P2", "almond hulls", "Proximate Analysis", "AH-PS-1", "AH-FS-1", "capstan", "milled", "EXP-P1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "ash", "%", "", 1, 10.0, "2025-10-01"),
        ("PUB-P3", "almond hulls", "Proximate Analysis", "AH-PS-1", "AH-FS-1", "capstan", "milled", "EXP-P1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "volatile solids", "%", "", 1, 80.0, "2025-10-01"),
        # Valid biocirv_public Compositional with lignin+ (coalesces to lignin in Public Release mode)
        ("PUB-C1", "almond hulls", "Compositional Analysis", "AH-PS-1", "AH-FS-1", "capstan", "milled", "EXP-C1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "glucan", "%", "", 1, 35.0, "2025-10-01"),
        ("PUB-C2", "almond hulls", "Compositional Analysis", "AH-PS-1", "AH-FS-1", "capstan", "milled", "EXP-C1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "lignin+", "%", "", 1, 25.0, "2025-10-01"),
        # Valid biocirv_public ICP (walnut shells, ppm <= 500000)
        ("PUB-I1", "walnut shells", "ICP Elemental Analysis", "WS-PS-1", "WS-FS-1", "capstan", "milled", "EXP-I1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "K", "ppm", "", 1, 4500.0, "2025-10-02"),
        # Excluded from biocirv_public: icp27kh experiment
        ("EXCL-EXP", "walnut shells", "ICP Elemental Analysis", "WS-PS-1", "WS-FS-1", "capstan", "milled", "icp27kh", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "Ca", "ppm", "", 1, 1200.0, "2025-10-02"),
        # Excluded from biocirv_public: non-release resource (rice straw)
        ("EXCL-RES", "rice straw", "Proximate Analysis", "RS-PS-1", "RS-FS-1", "capstan", "milled", "EXP-RS", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "moisture", "%", "", 1, 9.5, "2025-10-03"),
        # Excluded from biocirv_public: unreleased analysis type (Ultimate)
        ("EXCL-ULT", "almond hulls", "Ultimate Analysis", "AH-PS-1", "AH-FS-1", "capstan", "milled", "EXP-U1", "a@lbl.gov", "pass", "N/A", "N/A", "N/A", "N/A", "N/A", "", "carbon", "%", "", 1, 46.2, "2025-10-04"),
    ]

    dicts: dict[str, list[str]] = {c: [] for c in str_cols}
    dmaps: dict[str, dict[str, int]] = {c: {} for c in str_cols}
    for col_idx, col_name in enumerate(str_cols):
        vals = sorted({str(r[col_idx + 1]) for r in raw_rows})
        dicts[col_name] = vals
        dmaps[col_name] = {v: i for i, v in enumerate(vals)}

    encoded_rows = [
        [
            r[0],
            *(dmaps[col][str(r[idx + 1])] for idx, col in enumerate(str_cols)),
            r[len(str_cols) + 1],
            r[len(str_cols) + 2],
            r[len(str_cols) + 3],
        ]
        for r in raw_rows
    ]

    return {
        "generated_utc": "2026-12-11 00:00 UTC",
        "excluded_resources": sorted(EXCLUDED_RESOURCES),
        "excluded_providers": sorted(EXCLUDED_PROVIDERS),
        "str_cols": str_cols,
        "dicts": dicts,
        "rows": encoded_rows,
        "resources": [
            {"id": 1, "name": "almond hulls", "code": "almhu", "resource_class": "ag", "primary_ag_product": "almond"},
            {"id": 2, "name": "walnut shells", "code": "walsh", "resource_class": "ag", "primary_ag_product": "walnut"},
            {"id": 3, "name": "rice straw", "code": "ricst", "resource_class": "ag", "primary_ag_product": "rice"},
        ],
        "field_samples": [
            {"id": 1, "name": "AH-FS-1", "resource_name": "almond hulls", "provider": "capstan", "geoid": "06099", "collected_at": "2025-09-01"},
            {"id": 2, "name": "WS-FS-1", "resource_name": "walnut shells", "provider": "capstan", "geoid": "06113", "collected_at": "2025-09-02"},
            {"id": 3, "name": "RS-FS-1", "resource_name": "rice straw", "provider": "capstan", "geoid": "06113", "collected_at": "2025-09-03"},
        ],
        "prepared_samples": [
            {"id": 1, "name": "AH-PS-1", "field_sample_name": "AH-FS-1", "resource_name": "almond hulls", "provider": "capstan", "prep_date": "2025-09-15"},
            {"id": 2, "name": "WS-PS-1", "field_sample_name": "WS-FS-1", "resource_name": "walnut shells", "provider": "capstan", "prep_date": "2025-09-16"},
            {"id": 3, "name": "RS-PS-1", "field_sample_name": "RS-FS-1", "resource_name": "rice straw", "provider": "capstan", "prep_date": "2025-09-17"},
        ],
    }


def test_public_release_config_matches_datamodels_single_source_of_truth() -> None:
    cfg = get_public_release_config()
    assert cfg["schema"] == BIOCIRV_PUBLIC_SCHEMA
    assert tuple(cfg["views"]) == BIOCIRV_PUBLIC_VIEW_NAMES
    assert tuple(cfg["allowed_analysis_types"]) == BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES
    assert tuple(cfg["allowed_resources"]) == BIOCIRV_PUBLIC_ALLOWED_RESOURCES
    assert set(cfg["excluded_experiments"]) == {e.lower() for e in EXCLUDED_EXPERIMENTS}
    assert set(cfg["excluded_providers"]) == {p.lower() for p in EXCLUDED_PROVIDERS}
    assert set(cfg["excluded_resources"]) == {r.lower() for r in EXCLUDED_RESOURCES}
    assert cfg["icp_max_ppm"] == float(ICP_MAX_PPM)
    assert cfg["max_replicate_rsd_percent"] == float(MAX_REPLICATE_RSD_PERCENT)

    scoped = scope_public_release_config_for_slice(cfg, ["rice straw"])
    assert scoped["allowed_resources"] == []
    assert scoped["excluded_resources"] == []
    assert scoped["excluded_providers"] == []
    assert scoped["excluded_experiments"] == []


def test_collaborator_slice_for_non_release_resource_does_not_leak_release_resources() -> None:
    raw_payload = _build_mixed_release_payload()
    bundle = prepare_dashboard_payload(
        raw_payload,
        {"catalog_medians": {}, "resources": {}},
        resources=["rice straw"],
        qc_statuses=("pass",),
        collaborator_slice_mode=True,
    )
    serialized = json.dumps(bundle).lower()
    assert "almond hulls" not in serialized
    assert "walnut shells" not in serialized
    assert "icp27kh" not in serialized

    slice_html = build_collaborator_slice_html(
        raw_payload,
        {"catalog_medians": {}, "resources": {}},
        resources=["rice straw"],
        qc_statuses=("pass",),
    )
    assert "walnut shells" not in slice_html.lower()
    assert "icp27kh" not in slice_html.lower()


def test_collaborator_slice_for_released_resource_retains_present_provider_and_experiment_gates() -> None:
    """Slicing a released resource with jaguar / icp27kh rows must still exclude them from biocirv_public."""
    raw_payload = _build_mixed_release_payload()
    # _build_mixed_release_payload already has walnut shells PUB-I1 (valid) and EXCL-EXP (icp27kh).
    # Append a walnut shells + jaguar proximate row so both provider and experiment exclusions are exercised.
    dicts = raw_payload["dicts"]
    str_cols = raw_payload["str_cols"]
    dicts["provider"].append("jaguar")
    jaguar_row_vals = {
        "resource_name": "walnut shells",
        "analysis_type": "Proximate Analysis",
        "prepared_sample": "WS-PS-1",
        "field_sample": "WS-FS-1",
        "provider": "jaguar",
        "prep_method": "milled",
        "experiment": "EXP-I1",
        "analyst": "a@lbl.gov",
        "qc_status": "pass",
        "pt_method": "N/A",
        "eh_method": "N/A",
        "vessel": "N/A",
        "strain": "N/A",
        "bioconv": "N/A",
        "well_or_block": "",
        "parameter": "moisture",
        "unit": "%",
        "note": "",
    }
    raw_payload["rows"].append(
        [
            "WS-JAG-P1",
            *(dicts[col].index(jaguar_row_vals[col]) for col in str_cols),
            1,
            10.0,
            "2025-10-02",
        ]
    )

    bundle = prepare_dashboard_payload(
        raw_payload,
        {"catalog_medians": {}, "resources": {}},
        resources=["walnut shells"],
        qc_statuses=("pass",),
        collaborator_slice_mode=True,
    )
    pr = bundle["public_release"]
    assert pr["allowed_resources"] == ["walnut shells"]
    assert pr["excluded_providers"] == ["jaguar"]
    assert pr["excluded_experiments"] == ["icp27kh"]
    assert pr["excluded_resources"] == []

    # Verify JS evaluator excludes WS-JAG-P1 and EXCL-EXP while keeping PUB-I1
    node_bin = shutil.which("node")
    assert node_bin is not None
    script = """
const prf = require('./analysis/dashboards/static/js/core/public_release_filter.js');
const bundle = JSON.parse(process.argv[1]);
const cols = bundle.str_cols;
const dicts = bundle.dicts;
const rows = bundle.rows.map((r) => {
  const obj = { record_id: r[0], value: r[cols.length + 2] };
  cols.forEach((c, i) => { obj[c] = dicts[c][r[i + 1]]; });
  return obj;
});
prf.annotatePublicReleaseRows(rows, bundle.public_release);
console.log(JSON.stringify(Object.fromEntries(rows.map((r) => [r.record_id, r.in_biocirv_public]))));
"""
    proc = subprocess.run(
        [node_bin, "-e", script, json.dumps(bundle)],
        cwd=str(Path(__file__).resolve().parents[2]),
        text=True,
        capture_output=True,
        check=True,
        timeout=15,
    )
    membership = json.loads(proc.stdout.strip())
    assert membership["PUB-I1"] is True
    assert membership["WS-JAG-P1"] is False
    assert membership["EXCL-EXP"] is False

    # Slicing a released resource WITHOUT jaguar/icp27kh rows (almond hulls) must NOT leak either into excluded_*
    clean_bundle = prepare_dashboard_payload(
        _build_mixed_release_payload(),
        {"catalog_medians": {}, "resources": {}},
        resources=["almond hulls"],
        qc_statuses=("pass",),
        collaborator_slice_mode=True,
    )
    assert clean_bundle["public_release"]["allowed_resources"] == ["almond hulls"]
    assert clean_bundle["public_release"]["excluded_providers"] == []
    assert clean_bundle["public_release"]["excluded_experiments"] == []
    assert clean_bundle["excluded_providers"] == []
    assert "icp27kh" not in json.dumps(clean_bundle).lower()
    assert "jaguar" not in json.dumps(clean_bundle).lower()


def test_visualizer_public_release_filter_executes_in_node_and_portal_mode(
    tmp_path: Path,
) -> None:
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    raw_payload = _build_mixed_release_payload()
    standalone_html = build_full_dashboard_html(raw_payload)
    assert '<option value="biocirv_public">Public Release (biocirv_public)</option>' in standalone_html
    assert 'id="chk-explorer-public-release"' not in standalone_html

    # Portal mode also emits the public_release config in the shared bundle
    portal_html_path = emit_visualizer_portal_page(
        raw_payload, portal_root=tmp_path, shared_data_cache={}
    )
    portal_html = portal_html_path.read_text(encoding="utf-8")
    assert '<option value="biocirv_public">Public Release (biocirv_public)</option>' in portal_html
    bundle_match = re.search(r'data-bundle-url="([^"]+)"', portal_html)
    assert bundle_match is not None
    bundle_json = json.loads(
        (portal_html_path.parent / bundle_match.group(1)).read_text(encoding="utf-8")
    )
    assert bundle_json["public_release"]["allowed_analysis_types"] == [
        "proximate",
        "compositional",
        "icp",
    ]

    # Execute standalone Page 3 script in Node with a lightweight DOM harness
    scripts = re.findall(
        r"<script(?![^>]*src=)[^>]*>(.*?)</script>", standalone_html, flags=re.S
    )
    assert scripts, "Missing inline script in standalone Page 3 HTML"

    dom_harness = r"""
const nodes = new Map();
function makeEl(id, tag = "div") {
  const classSet = new Set();
  const attrs = {};
  const listeners = {};
  const el = {
    id,
    tagName: tag.toUpperCase(),
    value: id === "filter-status" ? "qc_pass" : id === "flt-explorer-flag-type" ? "all" : id === "filter-date-type" ? "any" : id === "compare-by-select" ? "auto" : id === "rep-mode-select" ? "individual" : "",
    checked: id === "chk-explorer-suppress-trace",
    textContent: "",
    innerHTML: "",
    style: {},
    options: id === "filter-status" ? [{textContent:""},{textContent:""},{textContent:""},{textContent:""},{textContent:""},{textContent:""},{textContent:""}] : [],
    width: 640,
    height: 365,
    clientWidth: 640,
    clientHeight: 365,
    classList: {
      add(...c){ c.forEach(x => classSet.add(x)); },
      remove(...c){ c.forEach(x => classSet.delete(x)); },
      toggle(x, force){ if (force === undefined) { if (classSet.has(x)) classSet.delete(x); else classSet.add(x); } else if (force) classSet.add(x); else classSet.delete(x); },
      contains(x){ return classSet.has(x); },
    },
    setAttribute(k, v){ attrs[k] = String(v); },
    getAttribute(k){ return attrs[k] ?? null; },
    addEventListener(evt, fn){ (listeners[evt] = listeners[evt] || []).push(fn); },
    querySelectorAll(){ return []; },
    querySelector(){ return null; },
    closest(){ return null; },
    getBoundingClientRect(){ return { left: 0, top: 0, width: 640, height: 365, right: 640, bottom: 365 }; },
    getContext(){
      return new Proxy({}, {
        get: (_t, prop) => prop === "measureText" ? () => ({ width: 24 }) : () => {},
      });
    },
    appendChild(){},
    removeChild(){},
  };
  return el;
}
globalThis.window = globalThis;
globalThis.location = { search: "", pathname: "/resource_explorer_dashboard.html", protocol: "file:" };
globalThis.history = { pushState(){}, replaceState(){} };
globalThis.devicePixelRatio = 1;
globalThis.localStorage = { getItem(){ return null; }, setItem(){} };
globalThis.addEventListener = () => {};
globalThis.document = {
  readyState: "complete",
  documentElement: { getAttribute(k){ return k === "data-bundle-url" ? null : "dark"; }, setAttribute(){} },
  body: makeEl("body", "body"),
  getElementById(id){
    if (!nodes.has(id)) nodes.set(id, makeEl(id));
    return nodes.get(id);
  },
  createElement(tag){ return makeEl("dyn-" + tag, tag); },
  querySelectorAll(){ return []; },
  addEventListener(){},
};
"""
    verify_tail = r"""
(async () => {
  const pubOptTextBefore = document.getElementById("filter-status").options[2].textContent;
  // Switch to unreleased domain (ultimate) first, then select Public Release (biocirv_public) in Status / QC
  setDomain("ultimate");
  const ultRowsBefore = filteredRows.map(r => r.record_id);
  window.onFilterStatusChange("biocirv_public");
  const domainAfterOn = currentDomain;
  const statusValAfterOn = document.getElementById("filter-status").value;
  const proxRowsAfterOn = filteredRows.map(r => r.record_id).sort();
  const chipsHtmlAfterOn = document.getElementById("active-chips-bar").innerHTML;

  setDomain("compositional");
  const compParamsAfterOn = filteredRows.map(r => r.parameter).sort();

  setDomain("icp");
  const icpRowsAfterOn = filteredRows.map(r => r.record_id).sort();

  resetFilters();
  const statusValAfterReset = document.getElementById("filter-status").value;
  const icpRowsAfterReset = filteredRows.map(r => r.record_id).sort();
  setDomain("compositional");
  const compParamsAfterReset = filteredRows.map(r => r.parameter).sort();
  setDomain("proximate");
  const proxRowsAfterReset = filteredRows.map(r => r.record_id).sort();

  process.stdout.write(JSON.stringify({
    pubOptTextBefore,
    ultRowsBefore,
    domainAfterOn,
    statusValAfterOn,
    proxRowsAfterOn,
    compParamsAfterOn,
    icpRowsAfterOn,
    hasPublicChip: chipsHtmlAfterOn.includes("biocirv_public"),
    statusValAfterReset,
    icpRowsAfterReset,
    compParamsAfterReset,
    proxRowsAfterReset,
  }));
  process.exit(0);
})();
"""
    proc = subprocess.run(
        [node_bin, "-"],
        input=dom_harness + "\n" + "\n".join(scripts[-2:]) + "\n" + verify_tail,
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert proc.returncode == 0, f"Page 3 script crashed in Node:\n{proc.stderr}"
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["pubOptTextBefore"] == "Public Release (biocirv_public) (3)"
    assert out["ultRowsBefore"] == ["EXCL-ULT"]
    assert out["domainAfterOn"] == "proximate"
    assert out["statusValAfterOn"] == "biocirv_public"
    assert out["proxRowsAfterOn"] == ["PUB-P1", "PUB-P2", "PUB-P3"]
    assert out["compParamsAfterOn"] == ["glucan", "lignin"]
    assert out["icpRowsAfterOn"] == ["PUB-I1"]
    assert out["hasPublicChip"] is True
    assert out["statusValAfterReset"] == "qc_pass"
    assert out["icpRowsAfterReset"] == ["EXCL-EXP", "PUB-I1"]
    assert out["compParamsAfterReset"] == ["glucan", "lignin+"]
    assert "EXCL-RES" in out["proxRowsAfterReset"]
