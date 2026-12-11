"""Parity, modularization, and RBAC asset-isolation tests for Work Card 3D (Product 5 Drift + Gallery & Login)."""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from analysis.audit import db_environment_drift as drift
from ca_biositing.datamodels.database import get_session
from ca_biositing.datamodels.models.qc.qc_review_decision import QcReviewDecision
from ca_biositing.webservice.config import config
from ca_biositing.webservice.main import app
from ca_biositing.webservice.services.dashboard_loader import clear_dashboard_cache
import scripts.generate_dashboard_gallery as gallery_mod

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_FP_PATH = REPO_ROOT / "tests" / "fixtures" / "minimal_env_fingerprint.json"


def _build_sample_fingerprints_and_comparisons() -> tuple[dict[str, dict], dict[str, dict]]:
    base_fp = json.loads(FIXTURE_FP_PATH.read_text(encoding="utf-8"))
    fingerprints: dict[str, dict] = {}
    for env_key in ("local", "staging", "production"):
        fp = copy.deepcopy(base_fp)
        fp["environment"] = env_key
        fp["is_measured"] = True
        fp["capture_mode"] = "live_db"
        fingerprints[env_key] = fp

    comparisons = {
        "local_vs_staging": drift.compute_pair_comparison(
            fingerprints["local"], fingerprints["staging"]
        ),
        "staging_vs_production": drift.compute_pair_comparison(
            fingerprints["staging"], fingerprints["production"]
        ),
        "local_vs_production": drift.compute_pair_comparison(
            fingerprints["local"], fingerprints["production"]
        ),
    }
    return fingerprints, comparisons


def _assert_all_inline_scripts_valid_js(html_doc: str, tmp_path: Path, prefix: str) -> None:
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node executable not available in PATH")
    scripts = [
        body
        for body in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html_doc, flags=re.S | re.I)
        if body.strip()
    ]
    assert scripts, f"Expected inline scripts in {prefix}"
    for idx, script_body in enumerate(scripts):
        js_file = tmp_path / f"{prefix}_inline_{idx}.js"
        js_file.write_text(script_body, encoding="utf-8")
        proc = subprocess.run(
            [node_bin, "--check", str(js_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"{prefix} script #{idx} failed node --check:\n{proc.stderr}"


def test_python_sources_contain_zero_monolithic_html_or_js_strings() -> None:
    """Verify db_environment_drift.py and generate_dashboard_gallery.py contain zero embedded HTML/JS monoliths."""
    drift_path = REPO_ROOT / "analysis" / "audit" / "db_environment_drift.py"
    gallery_path = REPO_ROOT / "scripts" / "generate_dashboard_gallery.py"

    drift_src = drift_path.read_text(encoding="utf-8")
    gallery_src = gallery_path.read_text(encoding="utf-8")

    assert len(drift_src.splitlines()) <= 2600
    assert len(gallery_src.splitlines()) <= 300

    forbidden_html_js_markers = (
        "<!DOCTYPE html>",
        "<script>",
        "</script>",
        "<style>",
        "</style>",
        "function renderHeaderAndScorecard",
        "initGoogleSignInButton",
        "applyGalleryRoleUI",
    )
    for src_name, src_text in (
        ("db_environment_drift.py", drift_src),
        ("generate_dashboard_gallery.py", gallery_src),
    ):
        for marker in forbidden_html_js_markers:
            assert marker not in src_text, f"{src_name} still embeds monolithic HTML/JS marker: {marker}"

        tree = ast.parse(src_text, filename=src_name)
        docstring_nodes = {
            scope.body[0].value
            for scope in ast.walk(tree)
            if isinstance(scope, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and scope.body
            and isinstance(scope.body[0], ast.Expr)
            and isinstance(scope.body[0].value, ast.Constant)
            and isinstance(scope.body[0].value.value, str)
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node not in docstring_nodes
            ):
                assert len(node.value) < 1200, (
                    f"{src_name} contains an oversized string literal ({len(node.value)} chars) at line {node.lineno}"
                )


def test_product5_drift_standalone_and_dom_harness_execution(tmp_path: Path) -> None:
    """Verify Product 5 standalone build, bug report modal deduplication, and headless DOM execution."""
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node executable not available in PATH")

    fingerprints, comparisons = _build_sample_fingerprints_and_comparisons()
    out_html_path = tmp_path / "audit" / "db_environment_drift_dashboard.html"
    written = drift.build_drift_dashboard_html(fingerprints, comparisons, out_html_path)
    assert written == out_html_path
    assert out_html_path.is_file()

    html_doc = out_html_path.read_text(encoding="utf-8")
    assert 'id="biocirv-inline-bundle"' in html_doc
    assert "data-bundle-url=" not in html_doc
    assert 'id="btn-open-bug-modal"' in html_doc
    assert 'id="modal-report-bug"' in html_doc
    assert "Submit Issue" in html_doc
    assert ".hidden { display: none !important; }" in html_doc
    assert "uw-ssec/ca-biositing" not in html_doc
    assert "setInterval(" not in html_doc
    assert "https://cdn.tailwindcss.com" in html_doc

    _assert_all_inline_scripts_valid_js(html_doc, tmp_path, "product5_standalone")

    scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
    assert len(scripts) >= 3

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
    options: Array.from({ length: 4 }, () => ({ textContent: "" })),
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
window.location = { search: "?pair=local_vs_production", href: "http://localhost:8000/v1/dashboards/audit/db_environment_drift_dashboard.html", pathname: "/v1/dashboards/audit/db_environment_drift_dashboard.html", origin: "http://localhost:8000" };
window.history = { replaceState() {}, pushState() {} };
window.open = (url) => { openedUrls.push(url); };
window.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
global.Plotly = { newPlot() {}, react() {}, purge() {}, Plots: { resize() {} } };
global.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
global.document = {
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
  addEventListener() {}
};
"""
    verify_tail = """
(async () => {
  const openBtn = document.getElementById("btn-open-bug-modal");
  const bugModal = document.getElementById("modal-report-bug");
  const submitUrlBtn = document.getElementById("btn-submit-github-url");
  openBtn.click();
  const openedModal = !bugModal.classList.contains("hidden");
  const diagText = document.getElementById("bug-modal-diagnostics").textContent;
  const emptyScorecard = document.getElementById("executive-scorecard").innerHTML;
  submitUrlBtn.click();
  const closedModal = bugModal.classList.contains("hidden");
  process.stdout.write(JSON.stringify({
    openedModal,
    closedModal,
    diagText,
    emptyScorecard,
    openedUrl: openedUrls[0] || ""
  }));
  process.exit(0);
})();
"""
    # 1. Execute ONLY scripts[-1] in headless mock DOM (no inline bundle evaluated)
    proc_headless = subprocess.run(
        [node_bin, "-"],
        input=dom_harness + "\n" + scripts[-1] + "\n" + verify_tail,
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert proc_headless.returncode == 0, f"Product 5 headless JS crashed:\n{proc_headless.stderr}"
    out_headless = json.loads(proc_headless.stdout.strip().splitlines()[-1])
    assert out_headless["openedModal"] is True
    assert out_headless["closedModal"] is True
    assert "Product 5 — Multi-Environment DB Drift" in out_headless["diagText"]
    assert "No measured environment fingerprints loaded" in out_headless["emptyScorecard"]
    assert "https://github.com/sustainability-software-lab/ca-biositing/issues/new?" in out_headless["openedUrl"]

    # 2. Execute inline bundle script + scripts[-1] together to verify full scorecard rendering
    proc_bundled = subprocess.run(
        [node_bin, "-"],
        input=dom_harness + "\n" + scripts[-2] + "\n" + scripts[-1] + "\n" + verify_tail,
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert proc_bundled.returncode == 0, f"Product 5 bundled JS crashed:\n{proc_bundled.stderr}"
    out_bundled = json.loads(proc_bundled.stdout.strip().splitlines()[-1])
    assert "Overall Sync Score" in out_bundled["emptyScorecard"]


@pytest.fixture
def rbac_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, Path], None, None]:
    """FastAPI TestClient wired to a temporary portal_root to verify RBAC 403 on audit/drift_payload.<sha8>.json."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine, tables=[QcReviewDecision.__table__])

    portal_root = tmp_path / "portal_exports"
    portal_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("BIOSITING_QC_SEED_CSV_PATH", str(tmp_path / "qc_seed.csv"))
    monkeypatch.setenv("BIOSITING_DASHBOARDS_LOCAL_DIR", str(portal_root))
    monkeypatch.setattr(config, "require_dashboard_auth", True)
    monkeypatch.setattr(
        config, "dashboard_allowed_domains", ["lbl.gov", "ucdavis.edu", "beamcircular.org"]
    )
    monkeypatch.setattr(config, "dashboard_admin_emails", ["admin.lead@lbl.gov"])
    monkeypatch.setattr(config, "dashboards_bucket_name", "")
    clear_dashboard_cache()

    def _override_session() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    with TestClient(app) as client:
        yield client, portal_root
    app.dependency_overrides.clear()
    clear_dashboard_cache()


def test_portal_mode_drift_audit_rbac_isolation_and_self_contained_login(
    rbac_client: tuple[TestClient, Path],
) -> None:
    """Verify portal mode places drift_payload.<sha8>.json strictly under audit/ (HTTP 403 for analysts), links ./assets/* in index.html, and emits 100% self-contained login.html."""
    client, portal_root = rbac_client
    fingerprints, comparisons = _build_sample_fingerprints_and_comparisons()
    payload = drift.build_drift_payload(fingerprints, comparisons)

    assert drift.PRODUCT_5_SPEC.data_bundle_rel_path == "audit/drift_payload.json"

    # Seed sample category artifacts (Products 1-4, a PNG, and excluded legacy artifacts)
    (portal_root / "metadata").mkdir(parents=True, exist_ok=True)
    (portal_root / "geospatial").mkdir(parents=True, exist_ok=True)
    for prod_name in (
        "resource_analysis_dashboard.html",
        "resource_qc_outlier_dashboard.html",
        "resource_explorer_dashboard.html",
        "resource_audit_workbench.html",
    ):
        (portal_root / "metadata" / prod_name).write_text(
            f"<html>{prod_name}</html>", encoding="utf-8"
        )
    (portal_root / "metadata" / "legacy_monolith_v1.html").write_text(
        "<html>Excluded</html>", encoding="utf-8"
    )
    (portal_root / "geospatial" / "nsjv_choropleth.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    drift_html_path = drift.emit_drift_portal_page(payload, portal_root=portal_root)
    index_str, login_str = gallery_mod.generate_gallery(
        output_dir=str(portal_root),
        mode="portal",
    )
    index_path = Path(index_str)
    login_path = Path(login_str)

    # 1. Verify drift JSON payload lives ONLY under audit/drift_payload.<sha8>.json
    audit_bundles = list((portal_root / "audit").glob("drift_payload.*.json"))
    assert len(audit_bundles) == 1
    assert not list((portal_root / "assets").glob("drift_payload*.json"))
    assert not list((portal_root / "metadata").glob("drift_payload*.json"))

    drift_html = drift_html_path.read_text(encoding="utf-8")
    assert f'data-bundle-url="./{audit_bundles[0].name}"' in drift_html
    assert "biocirv-inline-bundle" not in drift_html
    assert "../assets/biocirv-core." in drift_html
    assert "../assets/db_drift." in drift_html
    for rel_ref in re.findall(r'(?:href|src|data-bundle-url)="(\.[^"]+)"', drift_html):
        assert (drift_html_path.parent / rel_ref).resolve().is_file(), f"Broken drift asset ref: {rel_ref}"

    # 2. Verify index.html in portal mode references ./assets/*, includes category HTML & PNG cards, and excludes monolith
    index_html = index_path.read_text(encoding="utf-8")
    assert "./assets/biocirv-core." in index_html
    assert "./assets/gallery." in index_html
    assert "geospatial/nsjv_choropleth.png" in index_html
    assert "legacy_monolith_v1.html" not in index_html
    assert 'id="product-card-5-drift"' in index_html
    assert 'data-admin-only="true"' in index_html
    assert 'id="modal-report-bug"' in index_html
    assert ".hidden { display: none !important; }" in index_html
    assert "uw-ssec/ca-biositing" not in index_html
    assert "setInterval(" not in index_html

    # 3. Verify login.html is 100% self-contained even in portal mode (zero external CSS/asset links or defer scripts)
    login_html = login_path.read_text(encoding="utf-8")
    assert '<link rel="stylesheet"' not in login_html
    assert '<link rel="stylesheet" href=' not in login_html
    assert "<link " not in login_html
    assert "<script defer src=" not in login_html
    assert "./assets/" not in login_html
    assert "data-bundle-url=" not in login_html
    assert login_html.count("window.location.replace(nextUrl);") >= 2
    assert "window.location.href =" not in login_html
    assert "setInterval(" not in login_html
    _assert_all_inline_scripts_valid_js(login_html, portal_root, "login_portal")

    # 4. Verify FastAPI RBAC enforces HTTP 403 for analyst and HTTP 200 for admin on audit/drift_payload.<sha8>.json
    unauth_login = client.get("/v1/dashboards/login.html", follow_redirects=False)
    assert unauth_login.status_code == 200

    client.post("/v1/qc/auth/dev-login", json={"email": "scientist@lbl.gov"})
    assert client.get("/v1/dashboards/index.html").status_code == 200
    assert (
        client.get(f"/v1/dashboards/audit/{audit_bundles[0].name}").status_code == 403
    )
    assert (
        client.get("/v1/dashboards/audit/db_environment_drift_dashboard.html").status_code
        == 403
    )

    client.post("/v1/qc/auth/dev-login", json={"email": "admin.lead@lbl.gov"})
    admin_bundle_resp = client.get(f"/v1/dashboards/audit/{audit_bundles[0].name}")
    assert admin_bundle_resp.status_code == 200
    assert admin_bundle_resp.json()["analysis_types"] == payload["analysis_types"]


def test_drift_and_gallery_cli_portal_mode(tmp_path: Path) -> None:
    """Verify CLI `--mode portal` and `--portal-root` flags on db_environment_drift.py and generate_dashboard_gallery.py."""
    fingerprints, _ = _build_sample_fingerprints_and_comparisons()
    fp_dir = tmp_path / "audit" / "output" / "env_fingerprints"
    fp_dir.mkdir(parents=True, exist_ok=True)
    for env_key, fp_data in fingerprints.items():
        (fp_dir / f"{env_key}_fingerprint.json").write_text(
            json.dumps(fp_data), encoding="utf-8"
        )

    portal_root = tmp_path / "custom_portal_out"
    drift.main(
        [
            "--compare",
            "--mode",
            "portal",
            "--base-dir",
            str(tmp_path),
            "--portal-root",
            str(portal_root),
        ]
    )
    rc = gallery_mod.main(
        [
            "--output-dir",
            str(portal_root),
            "--mode",
            "portal",
        ]
    )
    assert rc == 0
    assert (portal_root / "audit" / "db_environment_drift_dashboard.html").is_file()
    assert len(list((portal_root / "audit").glob("drift_payload.*.json"))) == 1
    assert (portal_root / "index.html").is_file()
    assert (portal_root / "login.html").is_file()
    manifest = json.loads(
        (portal_root / "assets" / "manifest.json").read_text(encoding="utf-8")
    )
    assert {"db_drift", "gallery", "login"}.issubset(manifest["pages"].keys())
    assert manifest["pages"]["login"]["mode"] == "standalone"
    assert manifest["pages"]["db_drift"]["data_bundle"]["path"].startswith(
        "audit/drift_payload."
    )


def test_css_specificity_and_theme_token_contracts() -> None:
    """Verify Bootstrap 5.3 cascade override in gallery.css (MAJOR #1) and dark-default/:root + light --bg-primary in db_drift.css (MINOR #4)."""
    gallery_css = (
        REPO_ROOT / "analysis" / "dashboards" / "static" / "css" / "pages" / "gallery.css"
    ).read_text(encoding="utf-8")
    for expected_token in (
        "body .card",
        "body .card:hover",
        "body .btn-primary",
        "body .btn-primary:hover",
        "--bs-card-bg: #111827;",
        "--bs-card-color: #f8fafc;",
        "--bs-card-border-color: #1e293b;",
        "--bs-btn-bg: #00b5e2;",
        "--bs-btn-border-color: #00b5e2;",
        "--bs-btn-color: #0f172a;",
        "--bs-btn-hover-bg: #0094b8;",
        "--bs-btn-hover-border-color: #0094b8;",
        "--bs-btn-hover-color: #0f172a;",
        "--bs-btn-font-weight: 600;",
    ):
        assert expected_token in gallery_css, f"Missing {expected_token} in gallery.css"

    drift_css = (
        REPO_ROOT / "analysis" / "dashboards" / "static" / "css" / "pages" / "db_drift.css"
    ).read_text(encoding="utf-8")
    dark_block = drift_css.split('[data-theme="light"]')[0]
    light_block = drift_css.split('[data-theme="light"]')[1]
    assert ":root," in dark_block
    assert '[data-theme="dark"]' in dark_block
    assert "--bg-primary: #0f172a;" in dark_block
    assert "--bg-primary: #f1f5f9;" in light_block
    assert "--content: #f8fafc;" in light_block


def test_gallery_admin_category_hiding_deferred_img_src_and_broadcast_unref(
    tmp_path: Path,
) -> None:
    """Verify non-admin category card hiding, deferred data-admin-src on audit images (MAJOR #2), and bc.unref() (MINOR #6)."""
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node executable not available in PATH")

    (tmp_path / "audit").mkdir(parents=True, exist_ok=True)
    (tmp_path / "geospatial").mkdir(parents=True, exist_ok=True)
    (tmp_path / "audit" / "db_environment_drift_dashboard.html").write_text(
        "<html>Drift</html>", encoding="utf-8"
    )
    (tmp_path / "audit" / "drift_summary.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "geospatial" / "nsjv_map.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    index_str, _ = gallery_mod.generate_gallery(
        output_dir=str(tmp_path), mode="standalone"
    )
    index_html = Path(index_str).read_text(encoding="utf-8")

    # Admin image uses deferred data-admin-src without eager src, whereas non-admin image keeps eager src
    assert 'data-admin-src="audit/drift_summary.png"' in index_html
    assert not re.search(r'(?<![a-zA-Z-])src="audit/drift_summary\.png"', index_html)
    assert ' src="geospatial/nsjv_map.png"' in index_html

    gallery_js = (
        REPO_ROOT / "analysis" / "dashboards" / "static" / "js" / "pages" / "gallery.js"
    ).read_text(encoding="utf-8")
    harness = """
const elements = {};
function makeNode(id, attrs = {}, childrenCols = []) {
  const attrMap = { ...attrs };
  return {
    id,
    src: attrMap.src || "",
    textContent: "",
    className: "",
    style: { display: "" },
    listeners: {},
    addEventListener(evt, fn) {
      if (!this.listeners[evt]) this.listeners[evt] = [];
      this.listeners[evt].push(fn);
    },
    click() {
      (this.listeners["click"] || []).forEach(fn => fn({ preventDefault() {} }));
    },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(attrMap, k) ? attrMap[k] : null;
    },
    setAttribute(k, v) {
      attrMap[k] = String(v);
      if (k === "src") this.src = String(v);
    },
    removeAttribute(k) {
      delete attrMap[k];
      if (k === "src") this.src = "";
    },
    querySelectorAll(sel) {
      if (sel === ".col") return childrenCols;
      return [];
    }
  };
}

const adminCol = makeNode("audit-col", { "data-admin-only": "true" });
const publicCol = makeNode("geo-col", {});
const auditSection = makeNode("sec-audit", {}, [adminCol]);
const geoSection = makeNode("sec-geo", {}, [publicCol]);
const adminImg = makeNode("audit-img", { "data-admin-src": "audit/drift_summary.png" });

let unrefCalled = false;
global.window = global;
global.BroadcastChannel = class {
  constructor() {}
  unref() { unrefCalled = true; }
};
global.fetch = () => new Promise(() => {});
global.document = {
  getElementById(id) {
    if (!elements[id]) elements[id] = makeNode(id);
    return elements[id];
  },
  querySelectorAll(sel) {
    if (sel === '.category-section [data-admin-only="true"]') return [adminCol];
    if (sel === "img[data-admin-src]") return [adminImg];
    if (sel === ".category-section") return [auditSection, geoSection];
    return [];
  }
};
"""
    tail = """
const analystInitial = {
  adminColDisplay: adminCol.style.display,
  auditSectionDisplay: auditSection.style.display,
  geoSectionDisplay: geoSection.style.display,
  adminImgSrcAttr: adminImg.getAttribute("src"),
  adminImgSrcProp: adminImg.src,
  unrefCalled
};
document.getElementById("btn-gallery-toggle-role").click();
const afterAdminToggle = {
  adminColDisplay: adminCol.style.display,
  auditSectionDisplay: auditSection.style.display,
  geoSectionDisplay: geoSection.style.display,
  adminImgSrcAttr: adminImg.getAttribute("src"),
  adminImgSrcProp: adminImg.src
};
document.getElementById("btn-gallery-toggle-role").click();
const afterBackToAnalyst = {
  adminColDisplay: adminCol.style.display,
  auditSectionDisplay: auditSection.style.display,
  adminImgSrcAttr: adminImg.getAttribute("src"),
  adminImgSrcProp: adminImg.src
};
process.stdout.write(JSON.stringify({ analystInitial, afterAdminToggle, afterBackToAnalyst }));
process.exit(0);
"""
    proc = subprocess.run(
        [node_bin, "-"],
        input=harness + "\n" + gallery_js + "\n" + tail,
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert proc.returncode == 0, f"gallery.js harness failed:\n{proc.stderr}"
    res = json.loads(proc.stdout.strip().splitlines()[-1])

    assert res["analystInitial"]["unrefCalled"] is True
    assert res["analystInitial"]["adminColDisplay"] == "none"
    assert res["analystInitial"]["auditSectionDisplay"] == "none"
    assert res["analystInitial"]["geoSectionDisplay"] == ""
    assert res["analystInitial"]["adminImgSrcAttr"] is None
    assert res["analystInitial"]["adminImgSrcProp"] == ""

    assert res["afterAdminToggle"]["adminColDisplay"] == ""
    assert res["afterAdminToggle"]["auditSectionDisplay"] == ""
    assert res["afterAdminToggle"]["adminImgSrcAttr"] == "audit/drift_summary.png"
    assert res["afterAdminToggle"]["adminImgSrcProp"] == "audit/drift_summary.png"

    assert res["afterBackToAnalyst"]["adminColDisplay"] == "none"
    assert res["afterBackToAnalyst"]["auditSectionDisplay"] == "none"
    assert res["afterBackToAnalyst"]["adminImgSrcAttr"] is None
    assert res["afterBackToAnalyst"]["adminImgSrcProp"] == ""


def test_vsg_filters_update_state_and_login_rejects_backslash_redirect() -> None:
    """Verify View Schema Guard controls update state in db_drift.js (MAJOR #3) and login.js blocks ?next=/\\evil.com (MINOR #5)."""
    node_bin = shutil.which("node")
    if node_bin is None:
        pytest.skip("node executable not available in PATH")

    fingerprints, comparisons = _build_sample_fingerprints_and_comparisons()
    payload = drift.build_drift_payload(fingerprints, comparisons)
    drift_js = (
        REPO_ROOT / "analysis" / "dashboards" / "static" / "js" / "pages" / "db_drift.js"
    ).read_text(encoding="utf-8")

    vsg_harness = f"""
const elements = {{}};
function makeEl(id) {{
  return {{
    id,
    value: "all",
    textContent: "",
    innerHTML: "",
    className: "",
    style: {{}},
    dataset: {{}},
    options: [{{ value: "all", textContent: "All" }}],
    listeners: {{}},
    classList: {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }},
    addEventListener(evt, fn) {{
      if (!this.listeners[evt]) this.listeners[evt] = [];
      this.listeners[evt].push(fn);
    }},
    dispatch(evt, val) {{
      this.value = val;
      (this.listeners[evt] || []).forEach(fn => fn({{ target: this }}));
    }},
    setAttribute() {{}},
    getAttribute() {{ return null; }},
    appendChild(opt) {{ this.options.push(opt); }},
    querySelectorAll() {{ return []; }}
  }};
}}
global.window = global;
global.readInlineDashboardBundle = () => ({json.dumps(payload)});
global.Plotly = {{ react() {{}}, newPlot() {{}} }};
global.document = {{
  documentElement: makeEl("html"),
  getElementById(id) {{
    if (!elements[id]) elements[id] = makeEl(id);
    return elements[id];
  }},
  querySelectorAll() {{ return []; }},
  createElement(tag) {{ return makeEl(tag); }}
}};
"""
    vsg_tail = """
const allHtml = document.getElementById("tbody-vsg-columns").innerHTML;
document.getElementById("sel-vsg-schema").dispatch("change", "data_portal");
const schemaAfter = window.state.vsgSchema;
const dataPortalHtml = document.getElementById("tbody-vsg-columns").innerHTML;

document.getElementById("sel-vsg-view").dispatch("change", "data_portal.mv_biomass_composition");
const viewAfter = window.state.vsgView;
const singleViewHtml = document.getElementById("tbody-vsg-columns").innerHTML;

document.getElementById("inp-vsg-search").dispatch("input", "nonexistent_column_xyz");
const searchAfter = window.state.vsgSearch;
const emptySearchHtml = document.getElementById("tbody-vsg-columns").innerHTML;

document.getElementById("sel-vsg-schema").dispatch("change", "ca_biositing");
const resetViewOnSchemaChange = window.state.vsgView;

process.stdout.write(JSON.stringify({
  schemaAfter,
  viewAfter,
  searchAfter,
  resetViewOnSchemaChange,
  hasCaBiositingInitially: allHtml.includes("ca_biositing"),
  hasCaBiositingInDataPortalOnly: dataPortalHtml.includes(">ca_biositing<"),
  singleViewHasBiomassComp: singleViewHtml.includes("mv_biomass_composition"),
  emptySearchMessage: emptySearchHtml.includes("No view columns match")
}));
process.exit(0);
"""
    proc_vsg = subprocess.run(
        [node_bin, "-"],
        input=vsg_harness + "\n" + drift_js + "\n" + vsg_tail,
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert proc_vsg.returncode == 0, f"db_drift.js VSG test failed:\n{proc_vsg.stderr}"
    vsg_out = json.loads(proc_vsg.stdout.strip().splitlines()[-1])
    assert vsg_out["schemaAfter"] == "data_portal"
    assert vsg_out["viewAfter"] == "data_portal.mv_biomass_composition"
    assert vsg_out["searchAfter"] == "nonexistent_column_xyz"
    assert vsg_out["resetViewOnSchemaChange"] == "all"
    assert vsg_out["hasCaBiositingInitially"] is True
    assert vsg_out["hasCaBiositingInDataPortalOnly"] is False
    assert vsg_out["singleViewHasBiomassComp"] is True
    assert vsg_out["emptySearchMessage"] is True

    # Verify login.js rejects backslash open-redirect (?next=/\evil.com) while allowing safe internal paths
    login_js = (
        REPO_ROOT / "analysis" / "dashboards" / "static" / "js" / "pages" / "login.js"
    ).read_text(encoding="utf-8")
    for query_search, expected_redirect in (
        ("?next=/%5Cevil.com", "/v1/dashboards/index.html"),
        ("?next=//evil.com", "/v1/dashboards/index.html"),
        (
            "?next=/v1/dashboards/metadata/resource_audit_workbench.html",
            "/v1/dashboards/metadata/resource_audit_workbench.html",
        ),
    ):
        login_harness = f"""
const elements = {{}};
function makeEl(id) {{
  return {{
    id,
    value: id === "input-dev-email" ? "analyst@lbl.gov" : "Analyst",
    textContent: "",
    className: "",
    style: {{}},
    listeners: {{}},
    addEventListener(evt, fn) {{
      if (!this.listeners[evt]) this.listeners[evt] = [];
      this.listeners[evt].push(fn);
    }}
  }};
}}
let replacedWith = null;
global.window = global;
window.location = {{
  search: {json.dumps(query_search)},
  replace(url) {{ replacedWith = url; }}
}};
global.setTimeout = (fn) => {{ fn(); return 0; }};
global.fetch = async (url) => ({{
  ok: true,
  json: async () => ({{ authenticated: true, email: "analyst@lbl.gov", role: "analyst" }})
}});
global.document = {{
  getElementById(id) {{
    if (!elements[id]) elements[id] = makeEl(id);
    return elements[id];
  }},
  querySelectorAll() {{ return []; }}
}};
"""
        login_tail = """
(async () => {
  const form = document.getElementById("dev-login-form");
  for (const fn of (form.listeners["submit"] || [])) {
    fn({ preventDefault() {} });
  }
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  process.stdout.write(JSON.stringify({ replacedWith }));
  process.exit(0);
})();
"""
        proc_login = subprocess.run(
            [node_bin, "-"],
            input=login_harness + "\n" + login_js + "\n" + login_tail,
            text=True,
            capture_output=True,
            check=False,
            timeout=15,
        )
        assert proc_login.returncode == 0, f"login.js redirect test failed:\n{proc_login.stderr}"
        login_out = json.loads(proc_login.stdout.strip().splitlines()[-1])
        assert login_out["replacedWith"] == expected_redirect
