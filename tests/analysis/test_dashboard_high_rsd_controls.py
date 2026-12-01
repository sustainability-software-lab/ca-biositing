"""Tests for RSD > 20% visual flagging, selectable filtering, and unit-aware <100 ppm / <0.5%
trace suppression across the 5-product BioCIRV dashboard suite (Pages 1, 2, 3, and Product 4).

Executes the actual generated JavaScript functions in Node.js (via vm) and the Python
cutoff/workbench builders directly rather than reimplementing filter logic.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MINIMAL_SNAPSHOT = REPO_ROOT / "tests" / "fixtures" / "minimal_dashboard_snapshot.json"

_ANALYSIS_META = str(REPO_ROOT / "analysis" / "metadata")
if _ANALYSIS_META not in sys.path:
    sys.path.insert(0, _ANALYSIS_META)

from resource_audit_workbench import build_workbench_payload  # noqa: E402
from resource_insights_engine import _check_abundance_cutoff  # noqa: E402


def _extract_inline_scripts(html_text: str) -> list[str]:
    scripts = re.findall(
        r"<script(?:\s+[^>]*)?>(.*?)</script>", html_text, flags=re.S | re.I
    )
    return [s for s in scripts if s.strip()]


def _assert_node_check(html_path: Path, tmp_path: Path) -> None:
    scripts = _extract_inline_scripts(html_path.read_text(encoding="utf-8"))
    assert scripts, f"No inline <script> blocks found in {html_path.name}"
    for idx, src in enumerate(scripts):
        js_file = tmp_path / f"{html_path.stem}_{idx}.js"
        js_file.write_text(src, encoding="utf-8")
        proc = subprocess.run(
            ["node", "--check", str(js_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert (
            proc.returncode == 0
        ), f"node --check failed for {html_path.name} script #{idx}:\n{proc.stderr}"


def _extract_js_const(script_src: str, const_name: str) -> str:
    """Extract a `const <const_name> = ...;` declaration from generated JS."""
    m = re.search(rf"\bconst\s+{re.escape(const_name)}\s*=", script_src)
    assert m is not None, f"Could not find const {const_name} in generated JS"
    semi = script_src.index(";", m.end())
    return script_src[m.start() : semi + 1]


def _extract_js_function(script_src: str, func_name: str) -> str:
    """Extract a top-level `function <func_name>(...) { ... }` definition by brace matching."""
    m = re.search(rf"\bfunction\s+{re.escape(func_name)}\s*\(", script_src)
    assert m is not None, f"Could not find function {func_name} in generated JS"
    brace_start = script_src.index("{", m.end())
    depth = 0
    in_single = False
    in_double = False
    in_template = False
    escaped = False
    for idx in range(brace_start, len(script_src)):
        ch = script_src[idx]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if in_single:
            if ch == "'":
                in_single = False
            continue
        if in_double:
            if ch == '"':
                in_double = False
            continue
        if in_template:
            if ch == "`":
                in_template = False
            continue
        if ch == "'":
            in_single = True
        elif ch == '"':
            in_double = True
        elif ch == "`":
            in_template = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return script_src[m.start() : idx + 1]
    raise AssertionError(f"Unclosed braces while extracting function {func_name}")


@pytest.fixture(scope="module")
def built_suite(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out_dir = tmp_path_factory.mktemp("biocirv_rsd_suite")
    sidecar = out_dir / "resource_ai_insights.json"

    subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "analysis/metadata/resource_insights_engine.py"),
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT),
            "--output",
            str(sidecar),
        ],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "analysis/metadata/resource_analysis_dashboard.py"),
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT),
            "--sidecar",
            str(sidecar),
            "--output-dir",
            str(out_dir),
        ],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "analysis/metadata/resource_explorer_dashboard.py"),
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT),
            "--output-dir",
            str(out_dir),
        ],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "analysis/metadata/resource_audit_workbench.py"),
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT),
            "--output",
            str(out_dir / "resource_audit_workbench.html"),
        ],
        check=True,
    )
    return out_dir


def test_all_four_analytical_dashboards_pass_node_check(
    built_suite: Path, tmp_path: Path
) -> None:
    for fname in (
        "resource_analysis_dashboard.html",
        "resource_qc_outlier_dashboard.html",
        "resource_explorer_dashboard.html",
        "resource_audit_workbench.html",
    ):
        html_path = built_suite / fname
        assert html_path.exists(), f"Missing generated HTML: {fname}"
        _assert_node_check(html_path, tmp_path)


def test_python_abundance_cutoff_is_unit_aware_for_xrf_and_icp() -> None:
    # ICP in ppm: <100 ppm is trace, >=100 ppm is not trace
    assert _check_abundance_cutoff("ICP Elemental Analysis", "fe", "ppm", 45.0) == (
        True,
        "<100 ppm",
    )
    assert _check_abundance_cutoff("ICP Elemental Analysis", "ca", "ppm", 250.0) == (
        False,
        None,
    )
    # XRF in wt% / %: major element (15%) must NOT be suppressed as <100 ppm; <0.5% IS trace
    assert _check_abundance_cutoff("XRF Elemental Analysis", "ca", "%", 15.0) == (
        False,
        None,
    )
    assert _check_abundance_cutoff("XRF Elemental Analysis", "ca", "wt%", 15.0) == (
        False,
        None,
    )
    assert _check_abundance_cutoff("XRF Elemental Analysis", "ti", "%", 0.2) == (
        True,
        "<0.5%",
    )
    # XRF in ppm still uses <100 ppm
    assert _check_abundance_cutoff("XRF Elemental Analysis", "zn", "ppm", 50.0) == (
        True,
        "<100 ppm",
    )


def test_export_slice_real_js_preserves_fermentation_timepoints_singletons_and_unit_aware_cutoffs(
    built_suite: Path,
) -> None:
    """Execute the ACTUAL buildClientSideSlicedBundle & normalizeReplicateGroupKey extracted
    from the generated Page 1 HTML in Node.js."""
    p1_html = (built_suite / "resource_analysis_dashboard.html").read_text(
        encoding="utf-8"
    )
    script_src = "\n".join(_extract_inline_scripts(p1_html))

    extracted = "\n\n".join(
        [
            _extract_js_const(script_src, "CANONICAL_DOMAIN_LOOKUP"),
            _extract_js_const(script_src, "CANONICAL_DOMAIN_SLUGS"),
            _extract_js_function(script_src, "canonicalDomainSlug"),
            _extract_js_function(script_src, "groupContextLabel"),
            _extract_js_function(script_src, "normalizeReplicateGroupKey"),
            _extract_js_function(script_src, "normalizeFilterTokenArray"),
            _extract_js_function(script_src, "normalizeDateRange"),
            _extract_js_function(script_src, "buildClientSideSlicedBundle"),
        ]
    )

    harness = f"""
    const window = {{}};
    {extracted}
    window.canonicalDomainSlug = canonicalDomainSlug;
    window.groupContextLabel = groupContextLabel;
    window.normalizeReplicateGroupKey = normalizeReplicateGroupKey;

    const strCols = [
      "resource_name", "analysis_type", "prepared_sample", "field_sample",
      "prep_method", "experiment", "parameter", "unit",
      "pt_method", "eh_method", "strain", "qc_status"
    ];
    const dicts = {{
      resource_name: ["almond hulls"],
      analysis_type: [
        "Fermentation (Bioconversion)",
        "Proximate Analysis",
        "ICP Elemental Analysis",
        "XRF Elemental Analysis"
      ],
      prepared_sample: ["PS-1"],
      field_sample: ["FS-1"],
      prep_method: ["none"],
      experiment: ["EXP-1"],
      parameter: ["gluconct", "ash", "moisture", "fe", "ca", "ti"],
      unit: ["g/L", "%", "ppm"],
      pt_method: ["cho10pc", ""],
      eh_method: ["", ""],
      strain: ["strainA", ""],
      qc_status: ["pass"]
    }};
    // Row layout: [record_id, ...strCols indices, replicate, value, exp_date, time_h]
    const baseBundle = {{
      str_cols: strCols,
      dicts: dicts,
      field_samples: [],
      prepared_samples: [],
      rows: [
        // 1. Fermentation t=0h (RSD ~1.4%) and t=24h (RSD ~1.7%): MUST NOT be merged!
        ["FERM-T0-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 10.0, "2025-01-01", 0],
        ["FERM-T0-2", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 10.2, "2025-01-01", 0],
        ["FERM-T24-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 40.0, "2025-01-01", 24],
        ["FERM-T24-2", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 41.0, "2025-01-01", 24],
        // 2. Proximate ash: genuinely high RSD (~70.7%) -> MUST be excluded
        ["PROX-HI-1", 0, 1, 0, 0, 0, 0, 1, 1, 1, 0, 1, 0, 1, 10.0, "2025-01-01", null],
        ["PROX-HI-2", 0, 1, 0, 0, 0, 0, 1, 1, 1, 0, 1, 0, 2, 30.0, "2025-01-01", null],
        // 3. Proximate moisture singleton (n=1) -> MUST be preserved
        ["PROX-SINGLE-1", 0, 1, 0, 0, 0, 0, 2, 1, 1, 0, 1, 0, 1, 8.5, "2025-01-01", null],
        // 4. ICP trace fe (<100 ppm, mean=40 ppm, RSD=70.7%) -> kept when suppress_trace=true, excluded when false
        ["ICP-TRACE-1", 0, 2, 0, 0, 0, 0, 3, 2, 1, 0, 1, 0, 1, 20.0, "2025-01-01", null],
        ["ICP-TRACE-2", 0, 2, 0, 0, 0, 0, 3, 2, 1, 0, 1, 0, 2, 60.0, "2025-01-01", null],
        // 5. XRF major Ca in % (mean=15%, RSD=47.1%) -> MUST be excluded even when suppress_trace=true
        ["XRF-MAJ-1", 0, 3, 0, 0, 0, 0, 4, 1, 1, 0, 1, 0, 1, 10.0, "2025-01-01", null],
        ["XRF-MAJ-2", 0, 3, 0, 0, 0, 0, 4, 1, 1, 0, 1, 0, 2, 20.0, "2025-01-01", null],
        // 6. XRF trace Ti in % (mean=0.2% < 0.5%, RSD=70.7%) -> kept when suppress_trace=true
        ["XRF-TRC-1", 0, 3, 0, 0, 0, 0, 5, 1, 1, 0, 1, 0, 1, 0.1, "2025-01-01", null],
        ["XRF-TRC-2", 0, 3, 0, 0, 0, 0, 5, 1, 1, 0, 1, 0, 2, 0.3, "2025-01-01", null]
      ]
    }};

    const slicedSuppressed = buildClientSideSlicedBundle(
      baseBundle, ["almond hulls"], ["pass"], true,
      {{ exclude_high_rsd: true, suppress_trace: true }}, ["char"]
    );
    const slicedUnsuppressed = buildClientSideSlicedBundle(
      baseBundle, ["almond hulls"], ["pass"], true,
      {{ exclude_high_rsd: true, suppress_trace: false }}, ["char"]
    );
    console.log(JSON.stringify({{
      suppressedIds: slicedSuppressed.rows.map(r => r[0]),
      unsuppressedIds: slicedUnsuppressed.rows.map(r => r[0])
    }}));
    """
    proc = subprocess.run(
        ["node", "-e", harness], capture_output=True, text=True, check=True
    )
    out = json.loads(proc.stdout.strip())

    assert set(out["suppressedIds"]) == {
        "FERM-T0-1",
        "FERM-T0-2",
        "FERM-T24-1",
        "FERM-T24-2",
        "PROX-SINGLE-1",
        "ICP-TRACE-1",
        "ICP-TRACE-2",
        "XRF-TRC-1",
        "XRF-TRC-2",
    }, f"Unexpected rows with suppress_trace=true: {out['suppressedIds']}"

    assert set(out["unsuppressedIds"]) == {
        "FERM-T0-1",
        "FERM-T0-2",
        "FERM-T24-1",
        "FERM-T24-2",
        "PROX-SINGLE-1",
    }, f"Unexpected rows with suppress_trace=false: {out['unsuppressedIds']}"


def test_page1_and_page3_real_js_rsd_and_trace_logic(built_suite: Path) -> None:
    """Execute the ACTUAL generated Page 1 and Page 3 JS functions in Node.js."""
    p1_src = "\n".join(
        _extract_inline_scripts(
            (built_suite / "resource_analysis_dashboard.html").read_text(
                encoding="utf-8"
            )
        )
    )
    p3_src = "\n".join(
        _extract_inline_scripts(
            (built_suite / "resource_explorer_dashboard.html").read_text(
                encoding="utf-8"
            )
        )
    )

    p1_extracted = "\n\n".join(
        [
            _extract_js_const(p1_src, "CANONICAL_DOMAIN_LOOKUP"),
            _extract_js_const(p1_src, "CANONICAL_DOMAIN_SLUGS"),
            _extract_js_function(p1_src, "canonicalDomainSlug"),
            _extract_js_function(p1_src, "groupContextLabel"),
            _extract_js_function(p1_src, "normalizeReplicateGroupKey"),
            _extract_js_function(p1_src, "calcStats"),
            _extract_js_function(p1_src, "isPage1TraceBelowCutoff"),
            _extract_js_function(p1_src, "computePage1HighRsdLookup"),
        ]
    )
    p3_extracted = "\n\n".join(
        [
            _extract_js_function(p3_src, "getTraceCutoff"),
            _extract_js_function(p3_src, "isExplorerGroupMatchingFlagFilter"),
        ]
    )

    harness = f"""
    const window = {{}};
    const state = {{ resource: "almond hulls" }};
    {p1_extracted}
    window.normalizeReplicateGroupKey = normalizeReplicateGroupKey;

    const p1Recs = [
      {{ record_id: "XRF-1", resource_name: "almond hulls", prepared_sample: "PS-1", analysis_type: "XRF Elemental Analysis", parameter: "ca", unit: "%", experiment: "E1", value: 10.0 }},
      {{ record_id: "XRF-2", resource_name: "almond hulls", prepared_sample: "PS-1", analysis_type: "XRF Elemental Analysis", parameter: "ca", unit: "%", experiment: "E1", value: 20.0 }},
      {{ record_id: "ICP-1", resource_name: "almond hulls", prepared_sample: "PS-1", analysis_type: "ICP Elemental Analysis", parameter: "fe", unit: "ppm", experiment: "E1", value: 20.0 }},
      {{ record_id: "ICP-2", resource_name: "almond hulls", prepared_sample: "PS-1", analysis_type: "ICP Elemental Analysis", parameter: "fe", unit: "ppm", experiment: "E1", value: 60.0 }},
      {{ record_id: "S-1", resource_name: "almond hulls", prepared_sample: "PS-1", analysis_type: "Proximate Analysis", parameter: "moisture", unit: "%", experiment: "E1", value: 7.5 }}
    ];
    const lkSup = computePage1HighRsdLookup(p1Recs, true);
    const lkRaw = computePage1HighRsdLookup(p1Recs, false);

    // Also test Page 3 real getTraceCutoff + isExplorerGroupMatchingFlagFilter
    let suppressTraceFlags = true;
    {p3_extracted}
    const p3XrfPctCutoff = getTraceCutoff("xrf", "%");
    const p3IcpPpmCutoff = getTraceCutoff("icp", "ppm");
    const singletonG = {{ n: 1, rsd_pct: null, below_abundance_cutoff: false, raw_triggered_tests: [] }};
    const highRsdG = {{ n: 3, rsd_pct: 28.5, below_abundance_cutoff: false, raw_triggered_tests: ["RSD_within > 20%"] }};
    const traceG = {{ n: 3, rsd_pct: 42.0, below_abundance_cutoff: true, raw_triggered_tests: ["RSD_within > 20%"] }};

    suppressTraceFlags = true;
    const p3SupTraceKept = isExplorerGroupMatchingFlagFilter(traceG, "rsd_le_20");
    suppressTraceFlags = false;
    const p3UnsupTraceKept = isExplorerGroupMatchingFlagFilter(traceG, "rsd_le_20");

    console.log(JSON.stringify({{
      p1XrfMajorFlaggedWhenSuppressed: Boolean(lkSup.byRecordId["XRF-1"] && lkSup.byRecordId["XRF-1"].activeHighRsd),
      p1IcpTraceSuppressed: Boolean(lkSup.byRecordId["ICP-1"] && !lkSup.byRecordId["ICP-1"].activeHighRsd),
      p1IcpTraceFlaggedWhenUnsuppressed: Boolean(lkRaw.byRecordId["ICP-1"] && lkRaw.byRecordId["ICP-1"].activeHighRsd),
      p1SingletonAbsentFromHighRsd: !lkSup.byRecordId["S-1"],
      p3XrfPctCutoff,
      p3IcpPpmCutoff,
      p3SingletonKept: isExplorerGroupMatchingFlagFilter(singletonG, "rsd_le_20"),
      p3HighRsdExcluded: !isExplorerGroupMatchingFlagFilter(highRsdG, "rsd_le_20"),
      p3SupTraceKept,
      p3UnsupTraceExcluded: !p3UnsupTraceKept
    }}));
    """
    proc = subprocess.run(
        ["node", "-e", harness], capture_output=True, text=True, check=True
    )
    res = json.loads(proc.stdout.strip())
    assert res["p1XrfMajorFlaggedWhenSuppressed"] is True
    assert res["p1IcpTraceSuppressed"] is True
    assert res["p1IcpTraceFlaggedWhenUnsuppressed"] is True
    assert res["p1SingletonAbsentFromHighRsd"] is True
    assert res["p3XrfPctCutoff"] == 0.5
    assert res["p3IcpPpmCutoff"] == 100.0
    assert res["p3SingletonKept"] is True
    assert res["p3HighRsdExcluded"] is True
    assert res["p3SupTraceKept"] is True
    assert res["p3UnsupTraceExcluded"] is True


def test_product4_workbench_payload_and_ui_controls(built_suite: Path) -> None:
    """Verify Product 4 emits unit-aware below_cutoff metadata and exposes the RSD > 20% + trace UI controls."""
    snapshot = {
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
        ],
        "dicts": {
            "resource_name": ["almond hulls"],
            "analysis_type": ["ICP Elemental Analysis", "XRF Elemental Analysis"],
            "prepared_sample": ["PS-1"],
            "field_sample": ["FS-1"],
            "prep_method": ["none"],
            "experiment": ["EXP-1"],
            "parameter": ["fe", "ca"],
            "unit": ["ppm", "%"],
            "qc_status": ["pass"],
        },
        "rows": [
            ["ICP-T-1", 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 20.0, "2025-01-01"],
            ["ICP-T-2", 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 60.0, "2025-01-01"],
            ["XRF-M-1", 0, 1, 0, 0, 0, 0, 1, 1, 0, 1, 10.0, "2025-01-01"],
            ["XRF-M-2", 0, 1, 0, 0, 0, 0, 1, 1, 0, 2, 20.0, "2025-01-01"],
        ],
    }
    payload = build_workbench_payload(snapshot)
    decisions_by_param = {
        str(d["parameter_name"]).lower(): d for d in payload["decisions"]
    }
    assert decisions_by_param["fe"]["below_cutoff"] is True
    assert decisions_by_param["fe"]["cutoff_label"] == "<100 ppm"
    assert decisions_by_param["ca"]["below_cutoff"] is False
    assert decisions_by_param["ca"]["cutoff_label"] is None

    p4_html = (built_suite / "resource_audit_workbench.html").read_text(
        encoding="utf-8"
    )
    assert 'id="btn-quick-filter-rsd20"' in p4_html
    assert 'id="filter-suppress-trace" checked' in p4_html
    assert "toggleWorkbenchSuppressTrace" in p4_html
