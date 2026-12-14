"""Tests for `analysis.dashboards` compiler, shared constants, replicate keys, and JS harness."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from analysis.dashboards import (
    CHEMICAL_SYMBOLS,
    DEFAULT_CORE_CSS_FILES,
    DEFAULT_CORE_JS_FILES,
    DIXON_MIN_RSD_PCT,
    DOMAIN_DEFS,
    GITHUB_ISSUES_NEW_URL,
    GITHUB_REPO_SLUG,
    HIGH_RSD_THRESHOLD_PCT,
    ICP_TRACE_CUTOFF_PPM,
    PLOTLY_CDN_URL,
    PROXIMATE_CLOSURE_MAX_PCT,
    PROXIMATE_CLOSURE_MIN_PCT,
    PROXIMATE_CLOSURE_PARAMETERS,
    XRF_TRACE_CUTOFF_PCT,
    DashboardCompiler,
    PageBuildSpec,
    canonical_domain_slug,
    compute_canonical_method_signature,
    concatenate_static_files,
    content_sha8,
    emit_portal_page,
    escape_json_for_html_script,
    get_shared_core_css,
    get_shared_core_js,
    group_context_label,
    matches_replicate_group_key,
    normalize_replicate_group_key,
    proximate_component_bucket,
    render_bug_report_modal_html,
    render_shared_modals_html,
    render_standalone_html,
    resolve_record_table,
    validate_js_syntax,
)
from analysis.metadata import resource_audit_workbench as workbench_mod
from analysis.metadata import resource_insights_engine as insights_mod

REPO_ROOT = Path(__file__).resolve().parents[2]
MINIMAL_SNAPSHOT = REPO_ROOT / "tests" / "fixtures" / "minimal_dashboard_snapshot.json"


def test_namespace_layout_and_constants_contract() -> None:
    """Verify `analysis/` stays a namespace directory and canonical constants are complete."""
    assert not (REPO_ROOT / "analysis" / "__init__.py").exists()

    assert GITHUB_REPO_SLUG == "sustainability-software-lab/ca-biositing"
    assert (
        GITHUB_ISSUES_NEW_URL
        == "https://github.com/sustainability-software-lab/ca-biositing/issues/new"
    )
    assert "uw-ssec/ca-biositing" not in GITHUB_ISSUES_NEW_URL
    assert PLOTLY_CDN_URL.startswith("https://cdn.plot.ly/plotly-")
    assert PLOTLY_CDN_URL.endswith(".min.js")

    assert len(DOMAIN_DEFS) == 10
    domain_keys = {d["key"] for d in DOMAIN_DEFS}
    assert domain_keys == {
        "proximate",
        "calorimetry",
        "compositional",
        "ultimate",
        "xrd",
        "icp",
        "xrf",
        "pretreatment",
        "fermentation",
        "gasification",
    }
    for domain in DOMAIN_DEFS:
        assert domain["record_table"].endswith("_record")
        assert domain["slug"] == domain["key"]

    assert len(CHEMICAL_SYMBOLS) == 86
    assert CHEMICAL_SYMBOLS["fe"] == "Fe"
    assert CHEMICAL_SYMBOLS["ca"] == "Ca"
    assert CHEMICAL_SYMBOLS["si"] == "Si"
    assert CHEMICAL_SYMBOLS["k"] == "K"
    assert CHEMICAL_SYMBOLS["rn"] == "Rn"

    assert PROXIMATE_CLOSURE_PARAMETERS == workbench_mod.PROXIMATE_CLOSURE_PARAMETERS
    assert ICP_TRACE_CUTOFF_PPM == 100.0
    assert XRF_TRACE_CUTOFF_PCT == 0.5
    assert DIXON_MIN_RSD_PCT == insights_mod.DIXON_MIN_RSD_PCT == 10.0
    assert HIGH_RSD_THRESHOLD_PCT == 20.0
    assert PROXIMATE_CLOSURE_MIN_PCT == insights_mod.PROXIMATE_CLOSURE_MIN_PCT == 95.0
    assert PROXIMATE_CLOSURE_MAX_PCT == insights_mod.PROXIMATE_CLOSURE_MAX_PCT == 105.0


def test_replicate_keys_1_to_1_parity_across_all_10_domains() -> None:
    """Verify `replicate_keys.py` matches `resource_audit_workbench` and `resource_insights_engine`."""
    domain_inputs = [
        None,
        "",
        "   ",
        "Proximate Analysis",
        "Ultimate Analysis",
        "Compositional Analysis",
        "Calorimetry",
        "Calorimetry Analysis",
        "calorimetry_xrd",
        "XRD",
        "XRD Crystallinity",
        "ICP-OES / ICP-MS",
        "ICP Elemental Analysis",
        "ICP Analysis",
        "XRF",
        "XRF Elemental",
        "XRF Elemental Analysis",
        "Ash",
        "ash_record",
        "Pretreatment",
        "Pretreatment & Hydrolysis",
        "Fermentation",
        "Fermentation (Bioconversion)",
        "Gasification",
        "proximate_record",
        "gasification_record",
    ]
    for raw in domain_inputs:
        assert canonical_domain_slug(raw) == workbench_mod.canonical_domain_slug(raw)
        assert canonical_domain_slug(raw) == insights_mod._canonical_domain_slug(raw)
        assert resolve_record_table(raw) == workbench_mod.resolve_record_table(raw)

    proximate_params = [
        None,
        "",
        "Moisture",
        "Ash",
        "Ash Solids",
        "Volatile Solids",
        "Volatile Matter",
        "Fixed Carbon",
        "Glucan",
    ]
    for param in proximate_params:
        assert proximate_component_bucket(
            param
        ) == workbench_mod.proximate_component_bucket(param)

    sample_rows = [
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Proximate Analysis",
            "parameter": "Ash",
            "prep_method": "Milled 1mm",
            "experiment": "EXP-PROX-1",
        },
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Compositional Analysis",
            "parameter": "Glucan",
            "prep_method": "Wiley Milled",
            "experiment": "EXP-COMP-1",
        },
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Ultimate Analysis",
            "parameter": "Carbon",
            "prep_method": "Vacuum Dried",
            "experiment": "EXP-ULT-1",
        },
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Calorimetry",
            "parameter": "HHV",
            "prep_method": "Pelletized",
            "experiment": "EXP-CAL-1",
        },
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "XRD Crystallinity",
            "parameter": "CrI",
            "prep_method": "Powder 200 mesh",
            "experiment": "EXP-XRD-1",
        },
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "ICP-OES / ICP-MS",
            "parameter": "Fe",
            "prep_method": "Microwave Acid Digest",
            "experiment": "EXP-ICP-1",
        },
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "XRF Elemental",
            "parameter": "Si",
            "prep_method": "Pressed Pellet",
            "experiment": "EXP-XRF-1",
        },
        # Pretreatment with both prep_method and pt_method
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Pretreatment & Hydrolysis",
            "parameter": "Glucose Yield",
            "prep_method": "Wiley Milled",
            "pt_method": "Dilute Acid",
            "eh_method": "Cellic CTec2",
            "experiment": "EXP-PT-1",
        },
        # Pretreatment synthetic fallback without pt_method key
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Pretreatment",
            "parameter": "Xylose Yield",
            "prep_method": "Ionic Liquid",
            "eh_method": "none",
            "experiment": "EXP-PT-2",
        },
        # Fermentation WITH pt_method
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Fermentation (Bioconversion)",
            "parameter": "Ethanol",
            "prep_method": "Wiley Milled",
            "pt_method": "SHF",
            "strain": "S. cerevisiae",
            "time_h": 48,
            "experiment": "EXP-FERM-1",
        },
        # Fermentation WITHOUT pt_method (must NEVER fall back to prep_method for pt!)
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Fermentation (Bioconversion)",
            "parameter": "Ethanol",
            "prep_method": "Wiley Milled",
            "strain": "Z. mobilis",
            "time_h": 72.5,
            "experiment": "EXP-FERM-2",
        },
        # Gasification with vessel
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Gasification",
            "parameter": "H2",
            "vessel": "Fluidized Bed",
            "prep_method": "Pelletized",
            "experiment": "EXP-GAS-1",
        },
        # Gasification unassigned vessel
        {
            "resource_name": "Rice Straw",
            "prepared_sample": "RS-PREP-01",
            "analysis_type": "Gasification",
            "parameter": "CO",
            "vessel": "none",
            "prep_method": "unassigned",
            "experiment": "EXP-GAS-2",
        },
    ]

    for row in sample_rows:
        assert group_context_label(row) == workbench_mod.group_context_label(row)
        assert compute_canonical_method_signature(
            row
        ) == workbench_mod.compute_canonical_method_signature(row)
        assert normalize_replicate_group_key(
            row
        ) == workbench_mod.normalize_replicate_group_key(row)
        if row.get("analysis_type") != "Gasification" or row.get("vessel") != "none":
            assert group_context_label(row) == insights_mod._group_context_label(row)

    # Also verify parity on all unpacked rows of minimal_dashboard_snapshot.json
    unpacked = workbench_mod.unpack_snapshot_records(
        workbench_mod.load_snapshot(MINIMAL_SNAPSHOT)
    )
    assert len(unpacked) == 37
    for rec in unpacked:
        assert group_context_label(rec) == workbench_mod.group_context_label(rec)
        assert normalize_replicate_group_key(
            rec
        ) == workbench_mod.normalize_replicate_group_key(rec)

    # Verify 6-part exact & 4-part prefix matching parity
    key_6 = normalize_replicate_group_key(
        "Rice Straw",
        "RS-PREP-01",
        "Proximate Analysis",
        "Ash",
        "Milled 1mm",
        "EXP-PROX-1",
    )
    key_4 = normalize_replicate_group_key(
        "grp::Rice Straw::RS-PREP-01::Proximate Analysis::Ash"
    )
    key_diff_method = normalize_replicate_group_key(
        "Rice Straw",
        "RS-PREP-01",
        "Proximate Analysis",
        "Ash",
        "Milled 2mm",
        "EXP-PROX-1",
    )
    for pair in [
        (key_6, key_6),
        (key_6, key_4),
        (key_4, key_6),
        (key_6, key_diff_method),
        (None, key_6),
        ("", key_4),
    ]:
        assert matches_replicate_group_key(*pair) == (
            workbench_mod.matches_replicate_group_key(*pair)
        )


def test_escape_json_for_html_script_neutralizes_script_hazards() -> None:
    """Verify `escape_json_for_html_script` neutralizes `</script>`, `</SCRIPT>`, `<!--`, `\\u2028`, `\\u2029`."""
    payload = {
        "note_lower": "Crucible note </script><script>alert(1)</script>",
        "note_upper": "Crucible note </SCRIPT> end",
        "html_comment": "<!-- unclosed comment inside script -->",
        "line_seps": "before\u2028middle\u2029after",
        "unicode": "105°C · µg/g · S. cerevisiae",
    }
    escaped = escape_json_for_html_script(payload)

    assert "</script>" not in escaped
    assert "</SCRIPT>" not in escaped
    assert "</" not in escaped
    assert "<!--" not in escaped
    assert "\u2028" not in escaped
    assert "\u2029" not in escaped

    # Must remain 100% valid RFC 8259 JSON round-tripping back to the original object
    assert json.loads(escaped) == payload


def test_static_concatenation_hashing_and_js_syntax_validation(tmp_path: Path) -> None:
    """Verify `content_sha8`, `concatenate_static_files`, and `validate_js_syntax` error paths."""
    digest = content_sha8("biocirv-compiler-test")
    assert len(digest) == 8
    assert re.fullmatch(r"[0-9a-f]{8}", digest)
    assert digest == content_sha8(b"biocirv-compiler-test")

    concatenated_css = concatenate_static_files(["css/tokens.css", "css/shell.css"])
    assert "/* === BioCirV Static Source: css/tokens.css === */" in concatenated_css
    assert "/* === BioCirV Static Source: css/shell.css === */" in concatenated_css
    assert "--bg-primary:" in concatenated_css

    with pytest.raises(FileNotFoundError):
        concatenate_static_files(["css/does_not_exist.css"])

    with pytest.raises(ValueError, match="without '\\.\\.'"):
        concatenate_static_files(["../templates/base.html.j2"])

    if shutil.which("node") is not None:
        validate_js_syntax("const answer = 40 + 2;\n", label="valid.js")
        with pytest.raises(RuntimeError, match="JavaScript syntax check failed"):
            validate_js_syntax("function broken( { return 1; }", label="broken.js")


def _seed_test_templates_and_static(tmp_path: Path) -> tuple[Path, Path]:
    """Create temporary page templates extending canonical `base.html.j2` and sample static files."""
    tpl_dir = tmp_path / "templates"
    (tpl_dir / "pages").mkdir(parents=True, exist_ok=True)
    (tpl_dir / "pages" / "sample_page.html.j2").write_text(
        '{% extends "base.html.j2" %}\n'
        "{% block top_nav %}<nav id=\"suite-nav\">BioCirV Nav</nav>{% endblock %}\n"
        "{% block content %}<main id=\"page-root\" data-page=\"{{ page_id }}\">{{ heading }}</main>{% endblock %}\n",
        encoding="utf-8",
    )
    (tpl_dir / "pages" / "login.html.j2").write_text(
        '{% extends "base.html.j2" %}\n'
        "{% block content %}<main id=\"login-card\">Sign in to BioCirV Portal</main>{% endblock %}\n"
        "{% block scripts_extra %}<script>window.__LOGIN_READY__ = true;</script>{% endblock %}\n",
        encoding="utf-8",
    )

    static_dir = tmp_path / "static"
    (static_dir / "css").mkdir(parents=True, exist_ok=True)
    (static_dir / "js" / "core").mkdir(parents=True, exist_ok=True)
    (static_dir / "js" / "pages").mkdir(parents=True, exist_ok=True)

    # Copy canonical core assets into temp static root so page-specific assets live alongside them
    canonical_static = REPO_ROOT / "analysis" / "dashboards" / "static"
    for rel_asset in (*DEFAULT_CORE_CSS_FILES, *DEFAULT_CORE_JS_FILES):
        dst_asset = static_dir / rel_asset
        dst_asset.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(canonical_static / rel_asset, dst_asset)

    (static_dir / "css" / "page.css").write_text(
        "#page-root { padding: 16px; }\n", encoding="utf-8"
    )
    (static_dir / "js" / "pages" / "page.js").write_text(
        "(function () { if (typeof window !== 'undefined') { window.__PAGE_BOOTED__ = true; } })();\n",
        encoding="utf-8",
    )
    return tpl_dir, static_dir


def test_render_standalone_html_is_self_contained_and_passes_node_check(
    tmp_path: Path,
) -> None:
    """Verify `render_standalone_html` inlines CSS, JS, and escaped JSON with zero local external refs."""
    tpl_dir, static_dir = _seed_test_templates_and_static(tmp_path)
    compiler = DashboardCompiler(templates_root=tpl_dir, static_root=static_dir)

    spec = PageBuildSpec(
        page_id="characterization",
        template_name="pages/sample_page.html.j2",
        output_rel_path="metadata/resource_analysis_dashboard.html",
        css_files=("css/page.css",),
        js_files=("js/pages/page.js",),
        include_core_assets=True,
        include_plotly=True,
        data_bundle_rel_path="metadata/dashboard_bundle.json",
    )
    payload = {
        "total_records": 37,
        "hazardous_note": "Analyst wrote </script> <!-- comment --> in bench note",
    }

    html = compiler.render_standalone_html(
        spec,
        payload=payload,
        template_ctx={"page_title": "Standalone Characterization", "heading": "Aim 1 Overview"},
        validate_js=True,
    )

    assert "<!DOCTYPE html>" in html
    assert "<title>Standalone Characterization</title>" in html
    assert "data-bundle-url=" not in html
    assert '<link rel="stylesheet"' not in html
    assert f'<script src="{PLOTLY_CDN_URL}"></script>' in html

    # No local <script src="..."> tags allowed (only the single Plotly CDN script)
    script_srcs = re.findall(r'<script[^>]*\bsrc="([^"]+)"', html)
    assert script_srcs == [PLOTLY_CDN_URL]

    # CSS and JS are inlined
    assert "--bg-primary:" in html
    assert "#page-root { padding: 16px; }" in html
    assert "readInlineDashboardBundle" in html
    assert "window.__PAGE_BOOTED__ = true;" in html

    # Inline executable JS bundle assignment is present and safely escaped
    match = re.search(
        r'<script id="biocirv-inline-bundle">window\.__BIOCIRV_INLINE_BUNDLE__\s*=\s*(.*?);</script>',
        html,
        flags=re.DOTALL,
    )
    assert match is not None
    parsed_inline = json.loads(match.group(1))
    assert parsed_inline == payload

    # Every <script> block extracted indiscriminately (matching test_dashboard_high_rsd_controls.py)
    # must pass `node --check` without syntax errors!
    node_bin = shutil.which("node")
    if node_bin is not None:
        all_inline_scripts = [
            s
            for s in re.findall(
                r"<script(?:\s+[^>]*)?>(.*?)</script>",
                html,
                flags=re.S | re.I,
            )
            if s.strip()
        ]
        assert len(all_inline_scripts) >= 3
        for idx, script_src in enumerate(all_inline_scripts):
            script_path = tmp_path / f"extracted_inline_{idx}.js"
            script_path.write_text(script_src, encoding="utf-8")
            proc = subprocess.run(
                [node_bin, "--check", str(script_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            assert proc.returncode == 0, (
                f"Indiscriminate <script> #{idx} failed node --check:\n{proc.stderr}"
            )


def test_emit_portal_page_hashes_assets_shares_bundle_and_keeps_login_and_audit_isolated(
    tmp_path: Path,
) -> None:
    """Verify `emit_portal_page` asset hashing, shared bundle deduplication, RBAC `audit/` path, and self-contained `login.html`."""
    tpl_dir, static_dir = _seed_test_templates_and_static(tmp_path)
    compiler = DashboardCompiler(templates_root=tpl_dir, static_root=static_dir)
    portal_root = tmp_path / "exports" / "plots"
    shared_cache: dict[str, Path] = {}

    shared_payload = {"total_records": 37, "suite": "biocirv"}
    drift_payload = {"environments": ["local", "staging", "production"]}

    spec_char = PageBuildSpec(
        page_id="characterization",
        template_name="pages/sample_page.html.j2",
        output_rel_path="metadata/resource_analysis_dashboard.html",
        css_files=("css/page.css",),
        js_files=("js/pages/page.js",),
        data_bundle_rel_path="metadata/dashboard_bundle.json",
    )
    spec_qc = PageBuildSpec(
        page_id="qc_outlier",
        template_name="pages/sample_page.html.j2",
        output_rel_path="metadata/resource_qc_outlier_dashboard.html",
        js_files=("js/pages/page.js",),
        data_bundle_rel_path="metadata/dashboard_bundle.json",
    )
    spec_drift = PageBuildSpec(
        page_id="db_drift",
        template_name="pages/sample_page.html.j2",
        output_rel_path="audit/db_environment_drift_dashboard.html",
        js_files=("js/pages/page.js",),
        data_bundle_rel_path="audit/drift_payload.json",
    )
    spec_gallery = PageBuildSpec(
        page_id="gallery",
        template_name="pages/sample_page.html.j2",
        output_rel_path="index.html",
        include_plotly=False,
    )
    spec_login = PageBuildSpec(
        page_id="login",
        template_name="pages/login.html.j2",
        output_rel_path="login.html",
        css_files=("css/tokens.css", "css/shell.css"),
        include_core_assets=False,
        include_plotly=False,
    )

    char_path = compiler.emit_portal_page(
        spec_char,
        portal_root=portal_root,
        payload=shared_payload,
        shared_data_cache=shared_cache,
        template_ctx={"heading": "Characterization"},
    )
    qc_path = compiler.emit_portal_page(
        spec_qc,
        portal_root=portal_root,
        payload=shared_payload,
        shared_data_cache=shared_cache,
        template_ctx={"heading": "QC Screening"},
    )
    drift_path = compiler.emit_portal_page(
        spec_drift,
        portal_root=portal_root,
        payload=drift_payload,
        shared_data_cache=shared_cache,
        template_ctx={"heading": "DB Drift"},
    )
    gallery_path = compiler.emit_portal_page(
        spec_gallery,
        portal_root=portal_root,
        shared_data_cache=shared_cache,
        template_ctx={"heading": "Suite Gallery"},
    )
    login_path = compiler.emit_portal_page(
        spec_login,
        portal_root=portal_root,
        shared_data_cache=shared_cache,
    )

    # 1. Pages 1 & 2 share a SINGLE hashed metadata/dashboard_bundle.<sha8>.json
    metadata_bundles = list((portal_root / "metadata").glob("dashboard_bundle.*.json"))
    assert len(metadata_bundles) == 1
    assert json.loads(metadata_bundles[0].read_text(encoding="utf-8")) == shared_payload

    char_html = char_path.read_text(encoding="utf-8")
    qc_html = qc_path.read_text(encoding="utf-8")
    expected_rel_bundle = f"./{metadata_bundles[0].name}"
    assert f'data-bundle-url="{expected_rel_bundle}"' in char_html
    assert f'data-bundle-url="{expected_rel_bundle}"' in qc_html
    assert "biocirv-inline-bundle" not in char_html
    assert "../assets/biocirv-core." in char_html
    assert "../assets/characterization." in char_html

    # Verify every local href/src/data-bundle-url in char_html resolves on disk
    for rel_ref in re.findall(
        r'(?:href|src|data-bundle-url)="(\.[^"]+)"', char_html
    ):
        assert (char_path.parent / rel_ref).resolve().is_file(), f"Broken ref: {rel_ref}"

    # 2. Admin drift payload stays strictly under audit/ for FastAPI RBAC
    audit_bundles = list((portal_root / "audit").glob("drift_payload.*.json"))
    assert len(audit_bundles) == 1
    assert not list((portal_root / "assets").glob("drift_payload*.json"))
    drift_html = drift_path.read_text(encoding="utf-8")
    assert f'data-bundle-url="./{audit_bundles[0].name}"' in drift_html

    # 3. Root gallery index.html uses ./assets/... relative URLs and omits Plotly when include_plotly=False
    gallery_html = gallery_path.read_text(encoding="utf-8")
    assert "./assets/biocirv-core." in gallery_html
    assert PLOTLY_CDN_URL not in gallery_html

    # 4. login.html stays 100% self-contained even in portal mode (include_core_assets=False)
    login_html = login_path.read_text(encoding="utf-8")
    assert '<link rel="stylesheet"' not in login_html
    assert "<script defer src=" not in login_html
    assert "data-bundle-url=" not in login_html
    assert "--bg-primary:" in login_html
    assert "window.__LOGIN_READY__ = true;" in login_html

    # 5. assets/manifest.json records all emitted pages and sha8 hashes
    manifest_path = portal_root / "assets" / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert set(manifest["pages"].keys()) == {
        "characterization",
        "qc_outlier",
        "db_drift",
        "gallery",
        "login",
    }
    assert (
        manifest["pages"]["characterization"]["data_bundle"]["path"]
        == manifest["pages"]["qc_outlier"]["data_bundle"]["path"]
    )
    assert manifest["pages"]["db_drift"]["data_bundle"]["path"].startswith(
        "audit/drift_payload."
    )
    assert manifest["pages"]["login"]["mode"] == "standalone"


def test_nodejs_dashboard_unit_tests_pass() -> None:
    """Run `node --test tests/dashboards_js/` and assert exit code 0."""
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node executable not available in PATH")

    proc = subprocess.run(
        [node_bin, "--test", str(REPO_ROOT / "tests" / "dashboards_js")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (
        f"Node.js test suite failed (exit {proc.returncode}):\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def test_shared_modals_partials_and_shared_core_js_css_helpers() -> None:
    """Verify `render_shared_modals_html`, `render_bug_report_modal_html`, `get_shared_core_js`, and `get_shared_core_css`."""
    from analysis.metadata.resource_analysis_dashboard import (
        SHARED_SLICE_AND_BUG_MODALS_HTML,
    )

    modals_html = render_shared_modals_html()
    for expected_id in (
        'id="modal-export-slice"',
        'id="modal-report-bug"',
        'id="modal-analyst-signin"',
        'id="modal-submit-finding"',
        'id="audit-flag-show-me-popover"',
    ):
        assert expected_id in modals_html

    # Verify 1:1 line-level parity with SHARED_SLICE_AND_BUG_MODALS_HTML and zero double-escaping
    orig_lines = [
        line
        for line in SHARED_SLICE_AND_BUG_MODALS_HTML.strip().splitlines()
        if line.strip()
    ]
    rendered_lines = [
        line for line in modals_html.strip().splitlines() if line.strip()
    ]
    assert rendered_lines == orig_lines
    assert "&amp;amp;" not in modals_html

    bug_only_html = render_bug_report_modal_html()
    assert 'id="modal-report-bug"' in bug_only_html
    assert 'id="btn-submit-github-api"' in bug_only_html
    assert 'id="btn-submit-github-url"' in bug_only_html
    assert 'id="modal-export-slice"' not in bug_only_html

    core_css = get_shared_core_css()
    assert "css/tokens.css" in core_css
    assert "css/shell.css" in core_css
    assert ".hidden" in core_css

    assert len(DEFAULT_CORE_JS_FILES) == 12
    core_js = get_shared_core_js()
    banner_positions = [
        core_js.index(f"/* === BioCirV Static Source: {rel} === */")
        for rel in DEFAULT_CORE_JS_FILES
    ]
    assert banner_positions == sorted(banner_positions)

    # Strict invariants on concatenated core JS
    assert "/v1/qc/auth/config" in core_js
    assert "/v1/qc/auth-config" not in core_js
    assert "/v1/qc/decisions/approve" not in core_js
    assert "setInterval(" not in core_js
    assert "uw-ssec/ca-biositing" not in core_js
    assert "</script" not in core_js.lower()

    if shutil.which("node") is not None:
        validate_js_syntax(core_js, label="shared_core.js")


def test_compiled_jinja2_bug_report_modal_executes_in_dom_harness(
    tmp_path: Path,
) -> None:
    """Execute the bug-modal DOM harness against compiled Jinja2 pages including `partials/modal_bug_report.html.j2` (Issue #536)."""
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node executable not available in PATH")

    tpl_dir, static_dir = _seed_test_templates_and_static(tmp_path)
    (tpl_dir / "pages" / "bug_only_page.html.j2").write_text(
        '{% extends "base.html.j2" %}\n'
        '{% block top_nav %}<nav><button type="button" id="btn-open-bug-modal">Report a Bug</button></nav>{% endblock %}\n'
        '{% block content %}<main id="page-root">Standalone Product Page</main>{% endblock %}\n'
        '{% block modals %}{% include "partials/modal_bug_report.html.j2" %}{% endblock %}\n'
        "{% block scripts_extra %}<script>{{ boot_call | safe }}</script>{% endblock %}\n",
        encoding="utf-8",
    )

    compiler = DashboardCompiler(templates_root=tpl_dir, static_root=static_dir)
    spec = PageBuildSpec(
        page_id="standalone_bug_test",
        template_name="pages/bug_only_page.html.j2",
        output_rel_path="audit/standalone_bug_test.html",
        include_core_assets=True,
        include_plotly=False,
    )

    html_direct = compiler.render_standalone_html(
        spec,
        template_ctx={
            "boot_call": 'window.initBugReportModal("Compiled Jinja2 Standalone Bug Page");'
        },
        validate_js=True,
    )
    html_via_suite_init = compiler.render_standalone_html(
        spec,
        template_ctx={
            "boot_call": 'window.initSliceAndBugModals("Compiled Jinja2 Slice-Less Page");'
        },
        validate_js=True,
    )

    dom_harness = """
const elements = {};
function makeEl(id) {
  return {
    id,
    value: "",
    textContent: "",
    innerHTML: "",
    className: id === "modal-report-bug" ? "hidden" : "",
    style: {},
    dataset: {},
    checked: false,
    disabled: false,
    options: Array.from({ length: 8 }, () => ({ textContent: "" })),
    listeners: {},
    classList: {
      _set: new Set(id === "modal-report-bug" ? ["hidden"] : []),
      add(...cls) { cls.forEach(c => this._set.add(c)); },
      remove(...cls) { cls.forEach(c => this._set.delete(c)); },
      toggle(c, force) {
        if (force === undefined) {
          if (this._set.has(c)) { this._set.delete(c); return false; }
          this._set.add(c); return true;
        }
        if (force) this._set.add(c); else this._set.delete(c);
        return !!force;
      },
      contains(c) { return this._set.has(c); }
    },
    addEventListener(evt, fn) {
      if (!this.listeners[evt]) this.listeners[evt] = [];
      this.listeners[evt].push(fn);
    },
    setAttribute(k, v) { this[k] = v; },
    getAttribute(k) { return this[k] || null; },
    appendChild() {},
    removeChild() {},
    insertBefore() {},
    querySelector() { return makeEl("qs"); },
    querySelectorAll() { return []; },
    closest() { return null; },
    parentElement: { clientWidth: 800, clientHeight: 400, removeChild() {}, insertBefore() {}, getBoundingClientRect() { return { width: 800, height: 400, top: 0, left: 0 }; } },
    getBoundingClientRect() { return { width: 800, height: 400, top: 0, left: 0 }; },
    click() {
      (this.listeners["click"] || []).forEach(fn => fn({ preventDefault(){}, stopPropagation(){}, target: this }));
    }
  };
}
let openedUrls = [];
global.window = global;
window.addEventListener = () => {};
window.dispatchEvent = () => {};
window.CustomEvent = class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } };
window.location = { search: "?resource=Rice+Straw", href: "http://localhost:8000/test", pathname: "/test", origin: "http://localhost:8000", protocol: "http:" };
window.history = { replaceState() {}, pushState() {} };
window.open = (url) => { openedUrls.push(url); };
window.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
global.BroadcastChannel = class { postMessage() {} close() {} };
global.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
global.document = {
  readyState: "complete",
  documentElement: makeEl("html"),
  body: makeEl("body"),
  head: makeEl("head"),
  getElementById(id) {
    if (id === "modal-export-slice") return null;
    if (!elements[id]) elements[id] = makeEl(id);
    return elements[id];
  },
  querySelector() { return makeEl("qs"); },
  querySelectorAll() { return []; },
  createElement(tag) { return makeEl(tag); },
  addEventListener() {}
};
"""
    verify_tail = """
(async () => {
  const openBtn = document.getElementById("btn-open-bug-modal");
  const bugModal = document.getElementById("modal-report-bug");
  const submitApiBtn = document.getElementById("btn-submit-github-api");
  const submitUrlBtn = document.getElementById("btn-submit-github-url");
  const statusEl = document.getElementById("bug-modal-status");
  const hasClickListener = Boolean(openBtn.listeners["click"] && openBtn.listeners["click"].length > 0);
  openBtn.click();
  const openedModal = !bugModal.classList.contains("hidden");
  const diagText = document.getElementById("bug-modal-diagnostics").textContent;

  global.fetch = async (url) => {
    if (String(url).includes("/v1/qc/github-issue")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          status: "ok",
          persisted: true,
          decision_id: 99,
          created_via_api: false,
          issue_url: "https://github.com/sustainability-software-lab/ca-biositing/issues/new?title=test"
        })
      };
    }
    return { ok: false, status: 503, json: async () => ({}) };
  };
  for (const fn of (submitApiBtn.listeners["click"] || [])) {
    await fn({ preventDefault(){}, stopPropagation(){}, target: submitApiBtn });
  }
  const persistedNoPopup = openedUrls.length === 0;
  const statusConfirm = (statusEl.innerHTML || statusEl.textContent || "");

  submitUrlBtn.click();
  const closedModal = bugModal.classList.contains("hidden");
  process.stdout.write(JSON.stringify({
    hasClickListener,
    openedModal,
    closedModal,
    persistedNoPopup,
    statusConfirm,
    diagText,
    openedUrl: openedUrls[0] || ""
  }));
  process.exit(0);
})();
"""

    for expected_label, html_doc in [
        ("Compiled Jinja2 Standalone Bug Page", html_direct),
        ("Compiled Jinja2 Slice-Less Page", html_via_suite_init),
    ]:
        assert 'id="btn-open-bug-modal"' in html_doc
        assert 'id="modal-report-bug"' in html_doc
        assert 'id="modal-export-slice"' not in html_doc
        assert "uw-ssec/ca-biositing" not in html_doc
        inline_scripts = re.findall(
            r"<script(?![^>]*src=)[^>]*>(.*?)</script>",
            html_doc,
            flags=re.S,
        )
        assert len(inline_scripts) >= 2
        combined_page_js = "\n".join(inline_scripts)
        proc = subprocess.run(
            [node_bin, "-"],
            input=dom_harness + "\n" + combined_page_js + "\n" + verify_tail,
            text=True,
            capture_output=True,
            check=False,
            timeout=20,
        )
        assert proc.returncode == 0, (
            f"{expected_label} script crashed in Node:\n{proc.stderr}"
        )
        out = json.loads(proc.stdout.strip().splitlines()[-1])
        assert out["hasClickListener"] is True
        assert out["openedModal"] is True
        assert out["persistedNoPopup"] is True
        assert "PostgreSQL QC Ledger (ID #99)" in out["statusConfirm"]
        assert out["closedModal"] is True
        assert expected_label in out["diagText"]
        assert "https://github.com/sustainability-software-lab/ca-biositing/issues/new?" in out["openedUrl"]


def test_compiler_rejects_nan_and_infinity_in_inline_and_portal_bundles(
    tmp_path: Path,
) -> None:
    """Verify `allow_nan=False` rejects `NaN` and `Infinity` at build time for RFC 8259 compliance."""
    for invalid_payload in (
        {"bad": float("nan")},
        {"bad": float("inf")},
        {"bad": float("-inf")},
    ):
        with pytest.raises(ValueError):
            escape_json_for_html_script(invalid_payload)

    tpl_dir, static_dir = _seed_test_templates_and_static(tmp_path)
    compiler = DashboardCompiler(templates_root=tpl_dir, static_root=static_dir)
    spec = PageBuildSpec(
        page_id="nan_check",
        template_name="pages/sample_page.html.j2",
        output_rel_path="metadata/nan_check.html",
        data_bundle_rel_path="metadata/nan_bundle.json",
    )
    with pytest.raises(ValueError):
        compiler.emit_portal_page(
            spec,
            portal_root=tmp_path / "exports" / "plots",
            payload={"bad": float("nan")},
        )


def test_replicate_keys_widened_domain_and_kwarg_overloads() -> None:
    """Verify `group_context_label` and `compute_canonical_method_signature` accept 2-arg and kwarg forms."""
    assert (
        group_context_label("gasification", vessel="downdraft")
        == "Reactor: downdraft"
    )
    assert (
        group_context_label("gasification", {"vessel": "Fluidized Bed"})
        == "Reactor: Fluidized Bed"
    )
    assert (
        compute_canonical_method_signature(
            "fermentation", {"strain": "S. cerevisiae", "time_h": 48}
        )
        == "S. cerevisiae @ 48h"
    )
    assert (
        compute_canonical_method_signature(
            "pretreatment", pt_method="Dilute Acid", eh_method="Cellic CTec2"
        )
        == "Dilute Acid · Cellic CTec2"
    )
    assert group_context_label("proximate", prep_method="Milled 1mm") == "Milled 1mm"
    assert group_context_label(None) == "unassigned"
    assert compute_canonical_method_signature() == "unassigned"


def test_shared_core_js_contains_zero_raw_html_tags_that_could_self_match_in_slices() -> None:
    """Verify `get_shared_core_js` contains zero literal `<script`, `<style`, `<link`, `<body`, or `<html` substrings."""
    core_js = get_shared_core_js()
    assert re.search(r"<(?:script|style|link|body|html)\b", core_js, flags=re.I) is None
    assert core_js.count("applyLiveQcDecisionsOverlay =") == 1
