"""End-to-end integration tests for WC-4 Dual-Mode Portal Cutover & Suite Builder.

Verifies:
1. Unified `build_portal_suite` (`mode="portal"` & `mode="standalone"`) and CLI `main()`:
   - Pages 1, 2, and 3 HTML shells are each < 100 KB (~20–85 KB) and reference the EXACT SAME single
     `metadata/dashboard_bundle.<sha8>.json` file on disk.
   - `login.html` is 100% self-contained with zero external local `<link>` or `<script src>`.
   - `audit/drift_payload.<sha8>.json` is strictly under `audit/` (zero drift JSON under
     `assets/` or `metadata/`).
   - Every `assets/*.js` bundle and every inline `<script>` in all 7 HTML files passes
     `node --check`, and every relative `<link href>`, `<script src>`, and `data-bundle-url`
     resolves on disk.
   - `--prune-stale-assets` deletes planted stale hashed files (`assets/biocirv-core.deadbeef.js`,
     etc.) while keeping all active manifest assets and unhashed snapshots.
2. FastAPI `/v1/dashboards/*` immutable asset caching & RBAC enforcement:
   - Unauthenticated `GET /v1/dashboards/login.html` -> `200 OK`, `Cache-Control: private, no-cache`.
   - Authenticated `analyst` `GET` on hashed `.js` / `.json` -> `200 OK`,
     `Cache-Control: private, max-age=31536000, immutable` (never `public`).
   - Authenticated `analyst` `GET` on `.html` / `manifest.json` -> `200 OK`,
     `Cache-Control: private, no-cache`.
   - Authenticated `analyst` `GET /v1/dashboards/audit/drift_payload.<sha8>.json` -> `403 Forbidden`,
     while `admin` gets `200 OK` with `Cache-Control: private, max-age=31536000, immutable`.
3. End-to-end Portal -> Standalone Collaborator `.html` Slice Export in Node:
   - Transforms portal shells + hashed `assets/*.{css,js}` + `dashboard_bundle.<sha8>.json`
     via `buildClientSideSlicedBundle` + `injectSlicedBundleIntoHtml` +
     `inlineExternalAssetsForStandaloneSlice` + `appendBundledPagesScript`, producing a
     leak-free, offline standalone `.html` slice with zero local external asset tags or
     `data-bundle-url` that passes `node --check` and boots cleanly in Node.
4. WC-3C polish items in `audit_workbench.css` and `audit_workbench.js`.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from analysis.dashboards import build_portal_suite, prune_stale_portal_assets
from analysis.dashboards.build_suite import main as build_suite_main
from ca_biositing.datamodels.database import get_session
from ca_biositing.datamodels.models.qc.qc_review_decision import QcReviewDecision
from ca_biositing.webservice.config import config
from ca_biositing.webservice.main import app
from ca_biositing.webservice.services.dashboard_loader import clear_dashboard_cache

REPO_ROOT = Path(__file__).resolve().parents[2]
MINIMAL_SNAPSHOT_PATH = REPO_ROOT / "tests" / "fixtures" / "minimal_dashboard_snapshot.json"
MINIMAL_FINGERPRINT_PATH = REPO_ROOT / "tests" / "fixtures" / "minimal_env_fingerprint.json"


def _is_relative_asset_url(url: str) -> bool:
    u = (url or "").strip()
    if not u:
        return False
    return not bool(re.match(r"^(?:https?:|//|data:|blob:|javascript:|#)", u, re.IGNORECASE))


def _extract_local_html_asset_refs(html_source: str) -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    for link_tag in re.findall(r"<link\b[^>]*>", html_source, flags=re.IGNORECASE):
        if re.search(r"\brel\s*=\s*[\"']stylesheet[\"']", link_tag, flags=re.IGNORECASE):
            m = re.search(r"\bhref\s*=\s*[\"']([^\"']+)[\"']", link_tag, flags=re.IGNORECASE)
            if m and _is_relative_asset_url(m.group(1)):
                refs.append(("stylesheet", m.group(1)))
    for src_val in re.findall(
        r"<script\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"']", html_source, flags=re.IGNORECASE
    ):
        if _is_relative_asset_url(src_val):
            refs.append(("script", src_val))
    for bundle_val in re.findall(
        r"\bdata-bundle-url\s*=\s*[\"']([^\"']+)[\"']", html_source, flags=re.IGNORECASE
    ):
        if _is_relative_asset_url(bundle_val):
            refs.append(("data-bundle-url", bundle_val))
    return refs


def _extract_executable_inline_scripts(html_source: str) -> list[str]:
    out: list[str] = []
    for attrs, block in re.findall(
        r"<script\b([^>]*)>(.*?)</script>",
        html_source,
        flags=re.DOTALL | re.IGNORECASE,
    ):
        if re.search(r"\bsrc\s*=", attrs, flags=re.IGNORECASE):
            continue
        if "application/json" in attrs.lower():
            continue
        if block and block.strip():
            out.append(block)
    return out


def _seed_three_env_fingerprints(target_dir: Path) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    base_fp = json.loads(MINIMAL_FINGERPRINT_PATH.read_text(encoding="utf-8"))
    env_specs = {
        "local": ("Local Dev (:5432)", 5432, "biocirv_db"),
        "staging": ("Staging (Cloud SQL :5434)", 5434, "biocirv-staging"),
        "production": ("Production (Cloud SQL :5435)", 5435, "biocirv-production"),
    }
    for env_name, (label, port, db_name) in env_specs.items():
        fp = json.loads(json.dumps(base_fp))
        fp["environment"] = env_name
        fp["label"] = label
        if isinstance(fp.get("connection"), dict):
            fp["connection"]["port"] = port
            fp["connection"]["database"] = db_name
        (target_dir / f"{env_name}_fingerprint.json").write_text(
            json.dumps(fp, indent=2),
            encoding="utf-8",
        )
    return target_dir


@pytest.fixture(scope="module")
def built_portal_suite(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Compile the full 5-product + gallery + login suite once in portal mode."""
    work_dir = tmp_path_factory.mktemp("wc4_portal_suite")
    plots_dir = work_dir / "plots"
    fp_dir = _seed_three_env_fingerprints(work_dir / "env_fingerprints")
    sidecar_path = work_dir / "insights" / "resource_ai_insights.json"

    summary = build_portal_suite(
        from_snapshot=MINIMAL_SNAPSHOT_PATH,
        sidecar=sidecar_path,
        recompute_sidecar=True,
        write_sidecar=False,
        portal_root=plots_dir,
        mode="portal",
        fingerprints_dir=fp_dir,
        require_drift=True,
        prune_stale_assets=True,
    )
    assert not sidecar_path.exists(), "Sidecar must not be written when write_sidecar=False"
    return {
        "summary": summary,
        "plots_dir": plots_dir,
        "fp_dir": fp_dir,
        "sidecar_path": sidecar_path,
    }


@pytest.fixture
def portal_test_client(
    built_portal_suite: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient pointing BIOSITING_DASHBOARDS_LOCAL_DIR at the compiled portal suite."""
    plots_dir: Path = built_portal_suite["plots_dir"]
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine, tables=[QcReviewDecision.__table__])

    monkeypatch.setenv("BIOSITING_QC_SEED_CSV_PATH", str(tmp_path / "qc_seed.csv"))
    monkeypatch.setenv("BIOSITING_DASHBOARDS_LOCAL_DIR", str(plots_dir))
    monkeypatch.setattr(config, "require_dashboard_auth", True)
    monkeypatch.setattr(
        config,
        "dashboard_allowed_domains",
        ["lbl.gov", "ucdavis.edu", "beamcircular.org"],
    )
    monkeypatch.setattr(config, "dashboard_allowed_emails", [])
    monkeypatch.setattr(
        config,
        "dashboard_admin_emails",
        ["admin.lead@lbl.gov", "petersmith@lbl.gov"],
    )
    monkeypatch.setattr(config, "dashboards_bucket_name", "")
    clear_dashboard_cache()

    def _override_session() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    clear_dashboard_cache()


def test_portal_suite_shared_single_bundle_rbac_isolation_and_node_syntax(
    built_portal_suite: dict[str, Any],
) -> None:
    """Verify all 7 HTML shells, single shared Pages 1-3 data bundle, RBAC drift layout, and JS syntax."""
    plots_dir: Path = built_portal_suite["plots_dir"]
    summary: dict[str, Any] = built_portal_suite["summary"]
    node_bin = shutil.which("node")
    assert node_bin is not None, "Node.js is required for JS syntax checks"

    expected_pages = {
        "gallery": plots_dir / "index.html",
        "login": plots_dir / "login.html",
        "characterization": plots_dir / "metadata" / "resource_analysis_dashboard.html",
        "qc_outlier": plots_dir / "metadata" / "resource_qc_outlier_dashboard.html",
        "visualizer": plots_dir / "metadata" / "resource_explorer_dashboard.html",
        "audit_workbench": plots_dir / "metadata" / "resource_audit_workbench.html",
        "db_drift": plots_dir / "audit" / "db_environment_drift_dashboard.html",
    }
    for key, path in expected_pages.items():
        assert path.is_file(), f"Missing expected HTML page {key}: {path}"
        assert summary["pages"][key] == path.resolve()

    # Pages 1, 2, and 3 shells must each be < 100 KB (~20–85 KB) and share the exact same single dashboard_bundle.<sha8>.json
    dashboard_bundles = list((plots_dir / "metadata").glob("dashboard_bundle.*.json"))
    assert len(dashboard_bundles) == 1, f"Expected exactly 1 shared dashboard_bundle, found {dashboard_bundles}"
    shared_bundle_path = dashboard_bundles[0]
    expected_bundle_url = f"./{shared_bundle_path.name}"

    for page_key in ("characterization", "qc_outlier", "visualizer"):
        page_path = expected_pages[page_key]
        size_kb = page_path.stat().st_size / 1024.0
        assert size_kb < 100.0, (
            f"{page_path.name} shell should be lightweight (< 100 KB) in portal mode, got {size_kb:.1f} KB"
        )
        html_text = page_path.read_text(encoding="utf-8")
        assert "<style>" not in html_text, f"{page_path.name} must not inline CSS in portal mode"
        assert "window.__BIOCIRV_INLINE_BUNDLE__ =" not in html_text
        bundle_urls = re.findall(r'\bdata-bundle-url="([^"]+)"', html_text)
        assert bundle_urls == [expected_bundle_url], (
            f"{page_path.name} expected data-bundle-url={expected_bundle_url!r}, got {bundle_urls!r}"
        )

    # login.html must be 100% self-contained (zero local <link> or <script src> or data-bundle-url)
    login_html = expected_pages["login"].read_text(encoding="utf-8")
    assert _extract_local_html_asset_refs(login_html) == []
    assert "data-bundle-url" not in login_html

    # Drift JSON payload must live strictly under audit/ (never under assets/ or metadata/)
    drift_bundles = list((plots_dir / "audit").glob("drift_payload.*.json"))
    assert len(drift_bundles) == 1
    assert list((plots_dir / "assets").glob("*drift*.json")) == []
    assert list((plots_dir / "metadata").glob("*drift*.json")) == []

    # Manifest must list all 7 pages and match the shared bundle sha8 across Pages 1-3
    manifest_path = plots_dir / "assets" / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert set(manifest["pages"].keys()) == set(expected_pages.keys())
    assert (
        manifest["pages"]["characterization"]["data_bundle"]
        == manifest["pages"]["qc_outlier"]["data_bundle"]
        == manifest["pages"]["visualizer"]["data_bundle"]
    )
    assert manifest["pages"]["login"]["mode"] == "standalone"

    # Every assets/*.js file must pass node --check (and biocirv-core.*.js > 20 KB)
    js_assets = sorted((plots_dir / "assets").glob("*.js"))
    assert len(js_assets) >= 6
    core_js = [p for p in js_assets if p.name.startswith("biocirv-core.")]
    assert len(core_js) == 1 and (core_js[0].stat().st_size / 1024.0) > 20.0
    for js_file in js_assets:
        proc = subprocess.run(
            [node_bin, "--check", str(js_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"{js_file.name} failed node --check:\n{proc.stderr}"

    # Every inline executable <script> and every local asset link in all 7 HTML files must pass validation
    for html_path in expected_pages.values():
        html_text = html_path.read_text(encoding="utf-8")
        for idx, script_body in enumerate(_extract_executable_inline_scripts(html_text)):
            with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8"
            ) as tmp_js:
                tmp_js.write(script_body)
                tmp_js_path = Path(tmp_js.name)
            try:
                proc = subprocess.run(
                    [node_bin, "--check", str(tmp_js_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                assert proc.returncode == 0, (
                    f"{html_path.name} inline script #{idx} failed node --check:\n{proc.stderr}"
                )
            finally:
                tmp_js_path.unlink(missing_ok=True)

        for ref_kind, rel_ref in _extract_local_html_asset_refs(html_text):
            clean_rel = rel_ref.split("?", 1)[0].split("#", 1)[0]
            resolved = (html_path.parent / clean_rel).resolve()
            assert resolved.is_file() and resolved.stat().st_size > 0, (
                f"{html_path.name} broken {ref_kind} reference {rel_ref!r} -> {resolved}"
            )


def test_prune_stale_assets_cli_and_require_drift_guard(tmp_path: Path) -> None:
    """Verify --prune-stale-assets removes stale hashed files while preserving active assets & snapshots."""
    plots_dir = tmp_path / "plots"
    fp_dir = _seed_three_env_fingerprints(tmp_path / "fps")
    sidecar_out = tmp_path / "sidecar" / "resource_ai_insights.json"

    # First build via CLI with --write-sidecar
    rc = build_suite_main(
        [
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT_PATH),
            "--sidecar",
            str(sidecar_out),
            "--recompute-sidecar",
            "--write-sidecar",
            "--portal-root",
            str(plots_dir),
            "--mode",
            "portal",
            "--fingerprints-dir",
            str(fp_dir),
            "--require-drift",
        ]
    )
    assert rc == 0
    assert sidecar_out.is_file()

    # Plant stale content-hashed files across assets/, metadata/, and audit/, plus an unhashed snapshot
    stale_core_js = plots_dir / "assets" / "biocirv-core.deadbeef.js"
    stale_meta_json = plots_dir / "metadata" / "dashboard_bundle.deadbeef.json"
    stale_drift_json = plots_dir / "audit" / "drift_payload.deadbeef.json"
    unhashed_snapshot = plots_dir / "metadata" / "dashboard_data_snapshot.json"

    stale_core_js.write_text("/* stale */", encoding="utf-8")
    stale_meta_json.write_text("{}", encoding="utf-8")
    stale_drift_json.write_text("{}", encoding="utf-8")
    unhashed_snapshot.write_text('{"rows":[]}', encoding="utf-8")

    # Re-run CLI with --prune-stale-assets
    rc2 = build_suite_main(
        [
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT_PATH),
            "--sidecar",
            str(sidecar_out),
            "--portal-root",
            str(plots_dir),
            "--mode",
            "portal",
            "--fingerprints-dir",
            str(fp_dir),
            "--prune-stale-assets",
        ]
    )
    assert rc2 == 0
    assert not stale_core_js.exists()
    assert not stale_meta_json.exists()
    assert not stale_drift_json.exists()
    assert unhashed_snapshot.is_file(), "Unhashed dashboard_data_snapshot.json must never be pruned"

    # Verify all current manifest assets remain intact
    manifest = json.loads((plots_dir / "assets" / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["pages"].values():
        for key in ("css", "js"):
            for asset in entry.get(key, []):
                assert (plots_dir / asset["path"]).is_file()
        if entry.get("data_bundle"):
            assert (plots_dir / entry["data_bundle"]["path"]).is_file()

    # Verify --require-drift raises FileNotFoundError when fingerprints are missing
    empty_fp_dir = tmp_path / "missing_fps"
    empty_fp_dir.mkdir(parents=True, exist_ok=True)
    with pytest.raises(FileNotFoundError):
        build_portal_suite(
            from_snapshot=MINIMAL_SNAPSHOT_PATH,
            sidecar=sidecar_out,
            portal_root=tmp_path / "plots_fail",
            mode="portal",
            fingerprints_dir=empty_fp_dir,
            require_drift=True,
        )
    assert prune_stale_portal_assets(tmp_path / "nonexistent_dir") == []


def test_fastapi_portal_immutable_cache_headers_and_audit_rbac(
    built_portal_suite: dict[str, Any],
    portal_test_client: TestClient,
) -> None:
    """Verify private immutable Cache-Control on hashed assets, no-cache on HTML/manifest, and 403/200 RBAC on audit/*."""
    plots_dir: Path = built_portal_suite["plots_dir"]
    core_js_name = next((plots_dir / "assets").glob("biocirv-core.*.js")).name
    shared_bundle_name = next((plots_dir / "metadata").glob("dashboard_bundle.*.json")).name
    drift_bundle_name = next((plots_dir / "audit").glob("drift_payload.*.json")).name

    # 1. Unauthenticated login.html -> 200 OK, Cache-Control: private, no-cache
    login_resp = portal_test_client.get("/v1/dashboards/login.html", follow_redirects=False)
    assert login_resp.status_code == 200
    assert login_resp.headers.get("cache-control") == "private, no-cache"
    assert "public" not in login_resp.headers.get("cache-control", "").lower()

    # Unauthenticated request to hashed JS or HTML redirects 302 to login.html
    unauth_asset = portal_test_client.get(
        f"/v1/dashboards/assets/{core_js_name}", follow_redirects=False
    )
    assert unauth_asset.status_code == 302

    # 2. Log in as analyst
    login_analyst = portal_test_client.post(
        "/v1/qc/auth/dev-login",
        json={"email": "analyst@ucdavis.edu"},
    )
    assert login_analyst.status_code == 200
    assert login_analyst.json()["role"] == "analyst"

    for immutable_subpath in (
        f"assets/{core_js_name}",
        f"metadata/{shared_bundle_name}",
    ):
        resp = portal_test_client.get(f"/v1/dashboards/{immutable_subpath}")
        assert resp.status_code == 200, immutable_subpath
        cc = resp.headers.get("cache-control", "")
        assert cc == "private, max-age=31536000, immutable"
        assert "public" not in cc.lower()

    for nocache_subpath in (
        "metadata/resource_analysis_dashboard.html",
        "assets/manifest.json",
        "index.html",
    ):
        resp = portal_test_client.get(f"/v1/dashboards/{nocache_subpath}")
        assert resp.status_code == 200, nocache_subpath
        assert resp.headers.get("cache-control") == "private, no-cache"

    # Analyst MUST receive 403 Forbidden on audit/drift_payload.<sha8>.json and drift HTML
    analyst_drift_json = portal_test_client.get(
        f"/v1/dashboards/audit/{drift_bundle_name}"
    )
    assert analyst_drift_json.status_code == 403
    analyst_drift_html = portal_test_client.get(
        "/v1/dashboards/audit/db_environment_drift_dashboard.html"
    )
    assert analyst_drift_html.status_code == 403

    # 3. Log in as admin -> 200 OK with private immutable caching on audit/drift_payload.<sha8>.json
    login_admin = portal_test_client.post(
        "/v1/qc/auth/dev-login",
        json={"email": "admin.lead@lbl.gov"},
    )
    assert login_admin.status_code == 200
    assert login_admin.json()["role"] == "admin"

    admin_drift_json = portal_test_client.get(
        f"/v1/dashboards/audit/{drift_bundle_name}"
    )
    assert admin_drift_json.status_code == 200
    admin_cc = admin_drift_json.headers.get("cache-control", "")
    assert admin_cc == "private, max-age=31536000, immutable"
    assert "public" not in admin_cc.lower()
    assert "fingerprints" in admin_drift_json.json()


def test_portal_to_standalone_collaborator_slice_export_roundtrip_in_node(
    built_portal_suite: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Transform real portal HTML shells + hashed assets + shared JSON into a standalone .html slice and boot in Node."""
    plots_dir: Path = built_portal_suite["plots_dir"]
    node_bin = shutil.which("node")
    assert node_bin is not None

    shared_bundle_path = next((plots_dir / "metadata").glob("dashboard_bundle.*.json"))
    slice_script = tmp_path / "run_portal_slice_roundtrip.js"
    exported_slice_path = tmp_path / "corn_stover_standalone_slice.html"

    slice_script.write_text(
        r"""
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const repoRoot = process.argv[2];
const plotsDir = process.argv[3];
const sharedBundlePath = process.argv[4];
const exportedSlicePath = process.argv[5];

const sliceBundler = require(path.join(
  repoRoot,
  "analysis/dashboards/static/js/core/slice_bundler.js"
));

const fullBundle = JSON.parse(fs.readFileSync(sharedBundlePath, "utf8"));
const targetResource = "corn stover";
const slicedBundle = sliceBundler.buildClientSideSlicedBundle(
  fullBundle,
  [targetResource],
  ["pass"],
  true,
  {},
  ["char", "explorer", "qc"]
);

assert.strictEqual(slicedBundle.collaborator_slice_mode, true);
assert.deepStrictEqual(
  (slicedBundle.dicts.resource_name || []).map((s) => s.toLowerCase()),
  ["corn stover"]
);
assert.ok(slicedBundle.rows.length > 0, "Expected Corn Stover rows in sliced bundle");
const insightKeys = Object.keys(slicedBundle.insights || {}).map((k) => k.toLowerCase());
assert.ok(!insightKeys.includes("almond hulls"), "Unselected resource leaked into insights");
assert.ok(!insightKeys.includes("walnut shells"), "Unselected resource leaked into insights");

const metadataDir = path.join(plotsDir, "metadata");
const localFetch = async (relUrl) => {
  const cleanRel = String(relUrl).split("?")[0].split("#")[0];
  const diskPath = path.resolve(metadataDir, cleanRel);
  if (fs.existsSync(diskPath) && fs.statSync(diskPath).isFile()) {
    const content = fs.readFileSync(diskPath, "utf8");
    return { ok: true, status: 200, text: async () => content };
  }
  return { ok: false, status: 404, text: async () => "" };
};

(async () => {
  const pageFiles = {
    char: path.join(metadataDir, "resource_analysis_dashboard.html"),
    qc: path.join(metadataDir, "resource_qc_outlier_dashboard.html"),
    explorer: path.join(metadataDir, "resource_explorer_dashboard.html"),
  };
  const standalonePages = {};
  for (const [pageKey, filePath] of Object.entries(pageFiles)) {
    const portalHtml = fs.readFileSync(filePath, "utf8");
    const withBundle = sliceBundler.injectSlicedBundleIntoHtml(
      portalHtml,
      slicedBundle,
      targetResource
    );
    standalonePages[pageKey] = await sliceBundler.inlineExternalAssetsForStandaloneSlice(
      withBundle,
      localFetch
    );
  }

  const finalHtml = sliceBundler.appendBundledPagesScript(
    standalonePages.char,
    standalonePages
  );
  fs.writeFileSync(exportedSlicePath, finalHtml, "utf8");

  // Boot all 3 exported standalone page HTMLs inside isolated Node VM contexts with zero network fetch
  for (const [pageKey, htmlDoc] of Object.entries({
    ...standalonePages,
    bundled_char: finalHtml,
  })) {
    const scripts = [];
    const re = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi;
    let m;
    while ((m = re.exec(htmlDoc)) !== null) {
      const attrs = m[1] || "";
      if (/\bsrc\s*=/i.test(attrs) || /application\/json/i.test(attrs)) continue;
      if (m[2] && m[2].trim()) scripts.push(m[2]);
    }
    assert.ok(scripts.length >= 3, `${pageKey}: expected inline bundle + core + page scripts`);

    const elements = {};
    const makeCanvasCtx = () =>
      new Proxy(
        {
          measureText: () => ({ width: 24 }),
          createLinearGradient: () => ({ addColorStop() {} }),
        },
        {
          get(target, prop) {
            return prop in target ? target[prop] : () => {};
          },
        }
      );
    const makeEl = (id) => {
      const cls = new Set(
        id === "modal-report-bug" || id === "modal-export-slice" ? ["hidden"] : []
      );
      const attrs = {};
      return {
        id, value: "", textContent: "", innerHTML: "", className: "", style: {},
        dataset: {}, checked: true, width: 800, height: 480,
        options: Array.from({ length: 8 }, () => ({ value: "pass", textContent: "" })),
        listeners: {},
        parentElement: { insertBefore() {}, appendChild() {}, removeChild() {} },
        classList: {
          add(...c) { c.forEach((x) => cls.add(x)); },
          remove(...c) { c.forEach((x) => cls.delete(x)); },
          toggle(c, f) {
            if (f === undefined) { if (cls.has(c)) cls.delete(c); else cls.add(c); }
            else if (f) cls.add(c); else cls.delete(c);
          },
          contains(c) { return cls.has(c); },
        },
        addEventListener(e, fn) { (this.listeners[e] = this.listeners[e] || []).push(fn); },
        removeEventListener() {},
        setAttribute(k, v) { attrs[k] = String(v); },
        getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
        removeAttribute(k) { delete attrs[k]; },
        appendChild() {}, removeChild() {}, insertBefore() {},
        querySelector() { return makeEl("qs"); },
        querySelectorAll() { return []; },
        getContext() { return makeCanvasCtx(); },
        getBoundingClientRect() { return { left: 0, top: 0, width: 800, height: 480 }; },
      };
    };

    let externalBundleFetchCount = 0;
    const sandbox = {
      console,
      URLSearchParams,
      URL,
      Blob: typeof Blob !== "undefined" ? Blob : undefined,
      TextEncoder,
      TextDecoder,
      setTimeout: () => 0,
      clearTimeout: () => {},
      setInterval: () => 0,
      clearInterval: () => {},
      requestAnimationFrame: () => 0,
      devicePixelRatio: 1,
      CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } },
      BroadcastChannel: class { postMessage() {} close() {} unref() {} },
      Plotly: { newPlot() {}, react() {}, purge() {}, Plots: { resize() {} } },
      localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
      location: {
        search: "",
        href: "file:///tmp/corn_stover_standalone_slice.html",
        origin: "null",
        pathname: "/tmp/corn_stover_standalone_slice.html",
        protocol: "file:",
      },
      history: { replaceState() {}, pushState() {} },
      addEventListener() {},
      dispatchEvent() {},
      matchMedia: () => ({ matches: true, addEventListener() {} }),
      fetch: async (url) => {
        if (String(url).includes("dashboard_bundle")) {
          externalBundleFetchCount += 1;
        }
        return { ok: false, status: 404, json: async () => ({}) };
      },
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    sandbox.self = sandbox;
    sandbox.document = {
      title: "Standalone Collaborator Slice",
      readyState: "complete",
      documentElement: makeEl("html"),
      body: makeEl("body"),
      getElementById(id) {
        if (!elements[id]) elements[id] = makeEl(id);
        return elements[id];
      },
      querySelector() { return makeEl("qs"); },
      querySelectorAll() { return []; },
      createElement(t) { return makeEl(t); },
      addEventListener() {},
    };

    const ctx = vm.createContext(sandbox);
    scripts.forEach((code, idx) => {
      vm.runInContext(code, ctx, { filename: `${pageKey}_inline_${idx}.js` });
    });

    assert.strictEqual(externalBundleFetchCount, 0, `${pageKey} must not fetch external bundle`);
    assert.ok(
      sandbox.__BIOCIRV_INLINE_BUNDLE__ &&
        sandbox.__BIOCIRV_INLINE_BUNDLE__.collaborator_slice_mode === true,
      `${pageKey} missing inline collaborator slice bundle`
    );
  }
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
""",
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            node_bin,
            str(slice_script),
            str(REPO_ROOT),
            str(plots_dir),
            str(shared_bundle_path),
            str(exported_slice_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node slice roundtrip failed:\n{proc.stderr}\n{proc.stdout}"
    assert exported_slice_path.is_file()

    exported_html = exported_slice_path.read_text(encoding="utf-8")
    assert _extract_local_html_asset_refs(exported_html) == []
    assert re.search(r"<html\b[^>]*\bdata-bundle-url\s*=", exported_html, re.IGNORECASE) is None
    assert 'id="biocirv-inline-bundle"' in exported_html
    assert 'id="biocirv-bundled-slice-pages"' in exported_html

    for idx, block in enumerate(_extract_executable_inline_scripts(exported_html)):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8"
        ) as tmp_js:
            tmp_js.write(block)
            tmp_js_path = Path(tmp_js.name)
        try:
            chk = subprocess.run(
                [node_bin, "--check", str(tmp_js_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            assert chk.returncode == 0, (
                f"Exported slice inline script #{idx} failed node --check:\n{chk.stderr}"
            )
        finally:
            tmp_js_path.unlink(missing_ok=True)


def test_wc3c_audit_workbench_css_and_portal_fetch_failure_empty_state(
    tmp_path: Path,
) -> None:
    """Verify WC-3C #modal-report-bug / .field-group CSS rules and portal bundle failure empty state + toast."""
    css_text = (
        REPO_ROOT / "analysis/dashboards/static/css/pages/audit_workbench.css"
    ).read_text(encoding="utf-8")
    assert "background-color: var(--bg-subtle) !important;" in css_text
    assert "#modal-report-bug #btn-submit-github-api" in css_text
    assert "#modal-report-bug #btn-submit-github-url" in css_text
    assert "#modal-report-bug > div > div:first-child" in css_text
    assert "#modal-report-bug > div > div:last-child" in css_text

    node_bin = shutil.which("node")
    assert node_bin is not None
    harness = tmp_path / "workbench_fetch_fail.js"
    harness.write_text(
        r"""
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const repoRoot = process.argv[2];
const wbCode = fs.readFileSync(
  path.join(repoRoot, "analysis/dashboards/static/js/pages/audit_workbench.js"),
  "utf8"
);

const elements = {};
function makeEl(id) {
  const cls = new Set(["hidden"]);
  const attrs = id === "html" ? { "data-bundle-url": "./workbench_payload.missing.json" } : {};
  return {
    id, value: "", textContent: "", innerHTML: "", className: "", style: {},
    dataset: {}, checked: false, disabled: false, options: [], children: [], listeners: {},
    classList: {
      add(...c) { c.forEach((x) => cls.add(x)); },
      remove(...c) { c.forEach((x) => cls.delete(x)); },
      toggle(c, f) { if (f === undefined) { if (cls.has(c)) cls.delete(c); else cls.add(c); } else if (f) cls.add(c); else cls.delete(c); },
      contains(c) { return cls.has(c); },
    },
    addEventListener(e, fn) { (this.listeners[e] = this.listeners[e] || []).push(fn); },
    removeEventListener() {},
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    appendChild(ch) { this.children.push(ch); return ch; },
    removeChild() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
}

let qcToastCalls = [];
const sandbox = {
  console: { log() {}, warn() {}, error() {} },
  setTimeout: () => 0,
  clearTimeout: () => {},
  BroadcastChannel: class { postMessage() {} close() {} unref() {} },
  Plotly: { newPlot() {}, react() {}, purge() {}, Plots: { resize() {} } },
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
  location: { search: "", href: "http://localhost:8000/v1/dashboards/metadata/resource_audit_workbench.html", origin: "http://localhost:8000", protocol: "http:" },
  history: { replaceState() {} },
  fetch: async () => ({ ok: false, status: 500, json: async () => ({}) }),
  loadDashboardBundle: () => Promise.reject(new Error("HTTP 503 Unavailable")),
  showQcToast: (msg, variant) => { qcToastCalls.push({ msg, variant }); },
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
sandbox.document = {
  title: "Product 4",
  readyState: "complete",
  documentElement: makeEl("html"),
  body: makeEl("body"),
  getElementById(id) { if (!elements[id]) elements[id] = makeEl(id); return elements[id]; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement(t) { return makeEl(t); },
  addEventListener() {},
};

vm.runInNewContext(wbCode, sandbox, { filename: "audit_workbench.js" });

setImmediate(() => {
  const tbody = elements["qc-queue-tbody"];
  const toast = elements["decision-toast"];
  assert.ok(
    tbody &&
      tbody.children.length === 1 &&
      tbody.children[0].children.length === 1 &&
      tbody.children[0].children[0].textContent.includes("No QC items match"),
    "Expected non-blank empty state row in #qc-queue-tbody"
  );
  assert.ok(toast && toast.textContent.includes("Failed to load QC Audit Workbench payload"), "Expected error toast text");
  assert.strictEqual(qcToastCalls.length, 1);
});
""",
        encoding="utf-8",
    )

    proc = subprocess.run(
        [node_bin, str(harness), str(REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Workbench fetch failure test failed:\n{proc.stderr}\n{proc.stdout}"


def test_standalone_suite_mode_and_gh_pages_public_subset_staging(
    built_portal_suite: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Verify build_portal_suite(mode='standalone') and gh-pages.yml public gallery subset staging."""
    standalone_dir = tmp_path / "standalone_plots"
    fp_dir: Path = built_portal_suite["fp_dir"]
    summary = build_portal_suite(
        from_snapshot=MINIMAL_SNAPSHOT_PATH,
        sidecar=tmp_path / "unused_sidecar.json",
        portal_root=standalone_dir,
        mode="standalone",
        fingerprints_dir=fp_dir,
        require_drift=True,
    )
    assert summary["mode"] == "standalone"
    assert summary["manifest_path"] is None
    assert not (standalone_dir / "assets").exists()

    for page_key, html_path in summary["pages"].items():
        assert html_path is not None and html_path.is_file(), page_key
        html_doc = html_path.read_text(encoding="utf-8")
        assert _extract_local_html_asset_refs(html_doc) == []
        assert re.search(r"<html\b[^>]*\bdata-bundle-url\s*=", html_doc, re.IGNORECASE) is None

    # Verify gh-pages.yml opt-in privacy gate (empty default glob + unconditional denylist)
    import yaml

    gh_pages = yaml.safe_load(
        (REPO_ROOT / ".github/workflows/gh-pages.yml").read_text(encoding="utf-8")
    )
    gallery_glob = gh_pages["env"]["GH_PAGES_GALLERY_GLOB"]
    assert gallery_glob == "", "GH_PAGES_GALLERY_GLOB must default to opt-in empty string"
    deploy_steps = gh_pages["jobs"]["build-and-deploy"]["steps"]
    pull_step = next(
        s for s in deploy_steps if "pull public gallery subset" in s.get("name", "").lower()
    )
    case_match = re.search(
        r'case\s+"\$rel_path"\s+in\s+([^\n)]+)\)',
        pull_step["run"],
    )
    assert case_match is not None, "Could not extract case exclusion pattern from gh-pages.yml"
    case_pattern = case_match.group(1).strip()
    assert "assets/manifest.json" in case_pattern
    assert "metadata/dashboard_bundle*.json" in case_pattern

    portal_plots = built_portal_suite["plots_dir"]
    # Plant an explicit public slice artifact to verify opt-in staging works while denylist blocks all internal files
    (portal_plots / "slices").mkdir(parents=True, exist_ok=True)
    (portal_plots / "slices" / "almond_public_slice.html").write_text(
        "<!DOCTYPE html><html><body>Public Opt-In Slice</body></html>",
        encoding="utf-8",
    )

    # 1. Default empty glob stages 0 files from GCS bundle
    default_staged_dir = tmp_path / "gh_pages_default_empty"
    default_staged_dir.mkdir(parents=True, exist_ok=True)
    # 2. Even with a broad opt-in glob, the unconditional denylist blocks all 5 internal products & raw JSON bundles
    optin_staged_dir = tmp_path / "gh_pages_optin_filtered"
    optin_staged_dir.mkdir(parents=True, exist_ok=True)

    for target_glob, target_dst in (
        (gallery_glob, default_staged_dir),
        ("index.html login.html assets/* metadata/* audit/* slices/*_public_slice.html", optin_staged_dir),
    ):
        stage_cmd = f"""
        set -euo pipefail
        GALLERY_GLOB={json.dumps(target_glob)}
        SRC_DIR={json.dumps(str(portal_plots))}
        DST_DIR={json.dumps(str(target_dst))}
        for rel_pattern in $GALLERY_GLOB; do
          for src_file in $SRC_DIR/$rel_pattern; do
            if [ -f "$src_file" ]; then
              rel_path="${{src_file#$SRC_DIR/}}"
              case "$rel_path" in
                {case_pattern})
                  continue
                  ;;
              esac
              mkdir -p "$DST_DIR/$(dirname "$rel_path")"
              cp "$src_file" "$DST_DIR/$rel_path"
            fi
          done
        done
        """
        subprocess.run(["bash", "-c", stage_cmd], check=True)

    assert list(default_staged_dir.rglob("*")) == []

    assert (optin_staged_dir / "slices" / "almond_public_slice.html").is_file()
    # Internal-only dashboards, manifest.json, raw JSON payloads, and internal page bundles must NEVER be staged
    assert not (optin_staged_dir / "index.html").exists()
    assert not (optin_staged_dir / "login.html").exists()
    assert not (optin_staged_dir / "assets" / "manifest.json").exists()
    assert not (optin_staged_dir / "metadata" / "resource_analysis_dashboard.html").exists()
    assert not (optin_staged_dir / "metadata" / "resource_qc_outlier_dashboard.html").exists()
    assert not (optin_staged_dir / "metadata" / "resource_explorer_dashboard.html").exists()
    assert not (optin_staged_dir / "metadata" / "resource_audit_workbench.html").exists()
    assert list((optin_staged_dir / "metadata").glob("dashboard_bundle*.json")) == []
    assert list((optin_staged_dir / "metadata").glob("workbench_payload*.json")) == []
    assert not (optin_staged_dir / "audit").exists()
    for forbidden_prefix in ("characterization.", "gallery.", "audit_workbench.", "db_drift.", "qc_outlier.", "visualizer."):
        assert list((optin_staged_dir / "assets").glob(f"{forbidden_prefix}*")) == []


def test_dashboard_artifacts_workflow_validation_script_compiles_and_executes(
    built_portal_suite: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Compile and execute the exact bash + python -c validation block from dashboard-artifacts.yml."""
    import sys
    import textwrap
    import yaml

    wf = yaml.safe_load(
        (REPO_ROOT / ".github/workflows/dashboard-artifacts.yml").read_text(encoding="utf-8")
    )
    steps = wf["jobs"]["build-dashboards-and-drift"]["steps"]
    validate_step = next(
        s
        for s in steps
        if "Validate Generated HTML Dashboards" in s.get("name", "")
    )
    run_script: str = validate_step["run"]
    assert "pixi run test-dashboard-js" in run_script

    py_c_match = re.search(r"pixi run python -c '([\s\S]*)'\s*$", run_script)
    assert py_c_match is not None, "Expected single-quoted `pixi run python -c '...'` block"
    raw_py_block = textwrap.dedent(py_c_match.group(1))
    assert r'\"' not in raw_py_block, "Do not use backslash-escaped quotes inside single-quoted bash python -c"

    # 1. Verify Python AST / bytecode compilation directly
    compile(raw_py_block, "<dashboard-artifacts.yml#validate>", "exec")

    # 2. Execute the actual bash `python -c '...'` command against a workspace symlinked to built_portal_suite
    ci_workspace = tmp_path / "ci_workspace"
    (ci_workspace / "exports").mkdir(parents=True, exist_ok=True)
    (ci_workspace / "exports" / "plots").symlink_to(built_portal_suite["plots_dir"])

    bash_python_cmd = run_script.replace("pixi run test-dashboard-js", "true").replace(
        "pixi run python", json.dumps(sys.executable)
    )
    proc = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", bash_python_cmd],
        cwd=ci_workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (
        f"dashboard-artifacts.yml validation step failed under bash:\n{proc.stderr}\n{proc.stdout}"
    )
    assert "Verified exports/plots/metadata/resource_analysis_dashboard.html" in proc.stdout


def test_skip_drift_preserves_existing_on_disk_portal_drift_assets_until_overwritten(
    tmp_path: Path,
) -> None:
    """Verify --skip-drift preserves on-disk portal db_drift assets, while pruning superseded/standalone orphans."""
    plots_dir = tmp_path / "plots_skip_drift"
    fp_dir = _seed_three_env_fingerprints(tmp_path / "fps")
    sidecar_path = tmp_path / "sidecar.json"

    # 1. Initial full portal build WITH drift enabled
    rc1 = build_suite_main(
        [
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT_PATH),
            "--sidecar",
            str(sidecar_path),
            "--portal-root",
            str(plots_dir),
            "--mode",
            "portal",
            "--fingerprints-dir",
            str(fp_dir),
            "--require-drift",
        ]
    )
    assert rc1 == 0

    drift_html = plots_dir / "audit" / "db_environment_drift_dashboard.html"
    drift_json = next((plots_dir / "audit").glob("drift_payload.*.json"))
    drift_css = next((plots_dir / "assets").glob("db_drift.*.css"))
    drift_js = next((plots_dir / "assets").glob("db_drift.*.js"))
    assert drift_html.is_file() and drift_json.is_file() and drift_css.is_file() and drift_js.is_file()

    # Plant genuinely stale unreferenced hash files
    stale_char_js = plots_dir / "assets" / "characterization.deadbeef.js"
    stale_drift_json = plots_dir / "audit" / "drift_payload.deadbeef.json"
    stale_char_js.write_text("/* stale */", encoding="utf-8")
    stale_drift_json.write_text("{}", encoding="utf-8")

    # 2. Rebuild with --skip-drift and --prune-stale-assets: live on-disk portal drift HTML must keep its assets!
    rc2 = build_suite_main(
        [
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT_PATH),
            "--sidecar",
            str(sidecar_path),
            "--portal-root",
            str(plots_dir),
            "--mode",
            "portal",
            "--skip-drift",
            "--prune-stale-assets",
        ]
    )
    assert rc2 == 0

    manifest_after_skip = json.loads(
        (plots_dir / "assets" / "manifest.json").read_text(encoding="utf-8")
    )
    assert "db_drift" in manifest_after_skip["pages"]
    assert drift_html.is_file()
    assert drift_json.is_file(), "Live portal drift_payload.<sha8>.json must not be deleted on --skip-drift"
    assert drift_css.is_file(), "Live portal db_drift.<sha8>.css must not be deleted on --skip-drift"
    assert drift_js.is_file(), "Live portal db_drift.<sha8>.js must not be deleted on --skip-drift"
    assert not stale_char_js.exists(), "Superseded characterization.deadbeef.js must be pruned"
    assert not stale_drift_json.exists(), "Superseded drift_payload.deadbeef.json must be pruned"

    # 3. If drift_html is overwritten with a standalone single-file HTML (no portal asset refs),
    #    a subsequent --skip-drift prune cleans up the now-orphaned portal drift assets.
    drift_html.write_text("<!DOCTYPE html><html><body>Standalone Drift</body></html>", encoding="utf-8")
    rc3 = build_suite_main(
        [
            "--from-snapshot",
            str(MINIMAL_SNAPSHOT_PATH),
            "--sidecar",
            str(sidecar_path),
            "--portal-root",
            str(plots_dir),
            "--mode",
            "portal",
            "--skip-drift",
            "--prune-stale-assets",
        ]
    )
    assert rc3 == 0
    manifest_after_standalone = json.loads(
        (plots_dir / "assets" / "manifest.json").read_text(encoding="utf-8")
    )
    assert "db_drift" not in manifest_after_standalone["pages"]
    assert not drift_json.exists()
    assert not drift_css.exists()
    assert not drift_js.exists()
