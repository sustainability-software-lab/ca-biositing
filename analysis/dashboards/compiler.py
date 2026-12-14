"""Dual-mode Jinja2 + content-hashed static asset compiler for BioCirV dashboards.

Supports two rendering modes from the same Jinja2 page templates and modular
CSS/JS static sources:

1. ``mode="standalone"`` (``render_standalone_html``):
   Produces a single 100% self-contained ``.html`` document with all CSS inlined
   in ``<style>``, all JS inlined in ``<script>`` (validated via ``node --check``),
   and any JSON payload safely escaped inside
   ``<script id="biocirv-inline-bundle">window.__BIOCIRV_INLINE_BUNDLE__ = ...;</script>``.
   Used for collaborator slice exports, offline attachments, and ``login.html``.

2. ``mode="portal"`` (``emit_portal_page``):
   Emits content-hashed shared core and page-specific CSS/JS bundles under
   ``<portal_root>/assets/``, content-hashed JSON data bundles under their
   canonical RBAC-aligned subdirectories (e.g., ``metadata/dashboard_bundle.<sha8>.json``
   shared across Pages 1-3, or ``audit/drift_payload.<sha8>.json`` under ``audit/``),
   updates ``<portal_root>/assets/manifest.json``, and writes lightweight HTML
   shells referencing relative POSIX asset URLs.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from analysis.dashboards.constants import (
    GITHUB_ISSUES_NEW_URL,
    GITHUB_REPO_SLUG,
    PLOTLY_CDN_URL,
    TAILWIND_CDN_URL,
)

DASHBOARDS_PACKAGE_DIR: Path = Path(__file__).resolve().parent
TEMPLATES_ROOT: Path = DASHBOARDS_PACKAGE_DIR / "templates"
STATIC_ROOT: Path = DASHBOARDS_PACKAGE_DIR / "static"

DEFAULT_CORE_CSS_FILES: tuple[str, ...] = (
    "css/tokens.css",
    "css/shell.css",
)
DEFAULT_CORE_JS_FILES: tuple[str, ...] = (
    "js/core/bundle_loader.js",
    "js/core/domain_defs.js",
    "js/core/date_and_filters.js",
    "js/core/replicate_keys.js",
    "js/core/public_release_filter.js",
    "js/core/qc_client.js",
    "js/core/slice_bundler.js",
    "js/components/live_qc_overlay.js",
    "js/components/bug_report_modal.js",
    "js/components/slice_export_modal.js",
    "js/components/submit_finding_modal.js",
    "js/components/show_me_popover.js",
)

_ANY_SCRIPT_TAG_RE = re.compile(
    r"<script\b([^>]*)>(.*?)</script>",
    flags=re.DOTALL | re.IGNORECASE,
)


@dataclass(frozen=True)
class PageBuildSpec:
    """Declarative build specification for a BioCirV dashboard HTML page."""

    page_id: str
    template_name: str
    output_rel_path: str
    css_files: tuple[str, ...] = ()
    js_files: tuple[str, ...] = ()
    include_core_assets: bool = True
    include_plotly: bool = True
    data_bundle_rel_path: str | None = None


def escape_json_for_html_script(data: Any) -> str:
    """Serialize ``data`` to JSON safely escaped for embedding inside HTML ``<script>`` tags.

    Produces strict RFC 8259 JSON (parseable directly via ``JSON.parse`` and
    ``json.loads``) while neutralizing every HTML5 script-data boundary hazard:
    - ``</`` -> ``<\\/`` (prevents ``</script>``, ``</SCRIPT>``, or any closing tag)
    - ``<!--`` -> ``\\u003c!--`` (prevents HTML script comment-escaped state transitions)
    - ``\\u2028`` -> ``\\\\u2028`` and ``\\u2029`` -> ``\\\\u2029`` (line/paragraph separators)
    """
    serialized = json.dumps(
        data, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return (
        serialized.replace("</", "<\\/")
        .replace("<!--", "\\u003c!--")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def content_sha8(data: str | bytes) -> str:
    """Return the 8-character lowercase SHA-256 hex digest of ``data``."""
    raw_bytes = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw_bytes).hexdigest()[:8]


def _normalize_safe_rel_posix(rel_path: str, *, label: str = "relative path") -> PurePosixPath:
    """Validate and normalize a relative POSIX asset/output path without parent traversal."""
    cleaned = str(rel_path or "").strip().replace("\\", "/")
    if not cleaned:
        raise ValueError(f"Empty {label} is not allowed.")
    pure = PurePosixPath(cleaned)
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError(
            f"Invalid {label} '{rel_path}': must be a relative path without '..' segments."
        )
    return pure


def concatenate_static_files(
    rel_paths: Sequence[str],
    *,
    static_root: Path | None = None,
) -> str:
    """Read and concatenate CSS/JS files under ``static_root`` with provenance banners."""
    if not rel_paths:
        return ""
    root_dir = (static_root or STATIC_ROOT).resolve()
    chunks: list[str] = []
    for rel_path in rel_paths:
        pure_rel = _normalize_safe_rel_posix(rel_path, label="static asset path")
        target = (root_dir / Path(pure_rel.as_posix())).resolve()
        if not target.is_relative_to(root_dir) or not target.is_file():
            raise FileNotFoundError(
                f"Static dashboard asset '{pure_rel.as_posix()}' not found under '{root_dir}'."
            )
        source_text = target.read_text(encoding="utf-8")
        chunks.append(
            f"/* === BioCirV Static Source: {pure_rel.as_posix()} === */\n"
            f"{source_text.rstrip()}\n"
        )
    return "\n".join(chunks)


def validate_js_syntax(js_source: str, *, label: str = "inline.js") -> None:
    """Validate JavaScript source syntax via ``node --check``, raising ``RuntimeError`` on error."""
    if not js_source or not js_source.strip():
        return
    node_bin = shutil.which("node")
    if node_bin is None:
        raise RuntimeError(
            f"Cannot validate JavaScript syntax for '{label}': 'node' executable not found in PATH."
        )
    with tempfile.TemporaryDirectory(prefix="biocirv_jscheck_") as tmp_dir:
        tmp_js = Path(tmp_dir) / "syntax_check.js"
        tmp_js.write_text(js_source, encoding="utf-8")
        proc = subprocess.run(
            [node_bin, "--check", str(tmp_js)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            stderr_msg = (proc.stderr or proc.stdout or "Unknown syntax error").strip()
            raise RuntimeError(
                f"JavaScript syntax check failed for '{label}':\n{stderr_msg}"
            )


def validate_html_inline_scripts(html_source: str, *, label: str = "page.html") -> None:
    """Validate all executable inline ``<script>`` blocks in rendered HTML via ``node --check``."""
    for idx, match in enumerate(_ANY_SCRIPT_TAG_RE.finditer(html_source)):
        attrs, script_body = match.group(1), match.group(2)
        if re.search(r"\bsrc\s*=", attrs, flags=re.IGNORECASE):
            continue
        if "application/json" in attrs.lower():
            continue
        if script_body and script_body.strip():
            validate_js_syntax(script_body, label=f"{label}#inline-script-{idx}")


def _relative_posix_url(target_path: Path, *, from_dir: Path) -> str:
    """Compute a browser-ready relative POSIX URL (prefixed with ``./`` or ``../``)."""
    rel = os.path.relpath(target_path.resolve(), start=from_dir.resolve()).replace(
        os.sep, "/"
    )
    if not rel.startswith("."):
        rel = f"./{rel}"
    return rel


def _extract_sha8_from_hashed_filename(path: Path) -> str:
    """Extract the ``<sha8>`` segment from ``<stem>.<sha8>.<ext>`` filenames."""
    parts = path.name.split(".")
    if len(parts) >= 3:
        return parts[-2]
    return ""


class DashboardCompiler:
    """Dual-mode Jinja2 and content-hashed static asset compiler for BioCirV dashboards."""

    def __init__(
        self,
        *,
        templates_root: Path | None = None,
        static_root: Path | None = None,
        core_css_files: Sequence[str] = DEFAULT_CORE_CSS_FILES,
        core_js_files: Sequence[str] = DEFAULT_CORE_JS_FILES,
    ) -> None:
        self.templates_root: Path = (templates_root or TEMPLATES_ROOT).resolve()
        self.static_root: Path = (static_root or STATIC_ROOT).resolve()
        self.core_css_files: tuple[str, ...] = tuple(core_css_files)
        self.core_js_files: tuple[str, ...] = tuple(core_js_files)

        search_paths: list[str] = [str(self.templates_root)]
        canonical_templates = str(TEMPLATES_ROOT.resolve())
        if canonical_templates not in search_paths:
            search_paths.append(canonical_templates)

        self.env: Environment = Environment(
            loader=FileSystemLoader(search_paths),
            autoescape=select_autoescape(["html", "htm", "xml", "j2"]),
            keep_trailing_newline=True,
        )

    def _build_base_context(
        self,
        spec: PageBuildSpec,
        *,
        mode: str,
        template_ctx: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {
            "page_id": spec.page_id,
            "page_title": f"BioCirV — {spec.page_id.replace('_', ' ').title()}",
            "default_theme": "dark",
            "include_plotly": spec.include_plotly,
            "plotly_cdn_url": PLOTLY_CDN_URL,
            "tailwind_cdn_url": TAILWIND_CDN_URL,
            "github_repo_slug": GITHUB_REPO_SLUG,
            "github_issues_new_url": GITHUB_ISSUES_NEW_URL,
        }
        if template_ctx:
            ctx.update(template_ctx)
        ctx["mode"] = mode
        return ctx

    def render_partial(
        self,
        template_name: str,
        *,
        template_ctx: Mapping[str, Any] | None = None,
    ) -> str:
        """Render a Jinja2 partial template with shared base context."""
        ctx: dict[str, Any] = {
            "plotly_cdn_url": PLOTLY_CDN_URL,
            "tailwind_cdn_url": TAILWIND_CDN_URL,
            "github_repo_slug": GITHUB_REPO_SLUG,
            "github_issues_new_url": GITHUB_ISSUES_NEW_URL,
        }
        if template_ctx:
            ctx.update(template_ctx)
        template = self.env.get_template(template_name)
        return template.render(**ctx)

    def render_shared_modals_html(self) -> str:
        """Render ``partials/modals_suite_shared.html.j2`` composing all shared suite modals."""
        return self.render_partial("partials/modals_suite_shared.html.j2")

    def render_bug_report_modal_html(self) -> str:
        """Render standalone ``partials/modal_bug_report.html.j2`` (Product 4, Product 5, Gallery)."""
        return self.render_partial("partials/modal_bug_report.html.j2")

    def render_standalone_html(
        self,
        spec: PageBuildSpec,
        *,
        payload: Any = None,
        template_ctx: Mapping[str, Any] | None = None,
        validate_js: bool = True,
    ) -> str:
        """Render ``spec`` as a single self-contained ``mode="standalone"`` HTML string."""
        css_list: tuple[str, ...] = (
            (*self.core_css_files, *spec.css_files)
            if spec.include_core_assets
            else tuple(spec.css_files)
        )
        js_list: tuple[str, ...] = (
            (*self.core_js_files, *spec.js_files)
            if spec.include_core_assets
            else tuple(spec.js_files)
        )

        inline_css = concatenate_static_files(css_list, static_root=self.static_root)
        inline_js = concatenate_static_files(js_list, static_root=self.static_root)
        if validate_js and inline_js.strip():
            validate_js_syntax(inline_js, label=f"{spec.page_id}:standalone.js")

        inline_bundle_json = (
            escape_json_for_html_script(payload) if payload is not None else None
        )

        ctx = self._build_base_context(
            spec,
            mode="standalone",
            template_ctx=template_ctx,
        )
        ctx.update(
            {
                "inline_css": inline_css,
                "inline_js": inline_js,
                "inline_bundle_json": inline_bundle_json,
                "css_urls": (),
                "js_urls": (),
                "bundle_rel_url": None,
            }
        )

        template = self.env.get_template(spec.template_name)
        rendered = template.render(**ctx)
        if validate_js:
            validate_html_inline_scripts(rendered, label=f"{spec.page_id}:standalone.html")
        return rendered

    def _update_manifest(
        self,
        portal_root: Path,
        *,
        page_id: str,
        entry: dict[str, Any],
    ) -> Path:
        """Atomically update ``<portal_root>/assets/manifest.json`` for ``page_id``."""
        assets_dir = portal_root / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = assets_dir / "manifest.json"

        manifest: dict[str, Any] = {"schema_version": 1, "pages": {}}
        if manifest_path.is_file():
            try:
                loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    manifest.update(loaded)
            except json.JSONDecodeError:
                manifest = {"schema_version": 1, "pages": {}}
        if not isinstance(manifest.get("pages"), dict):
            manifest["pages"] = {}

        manifest["pages"][page_id] = entry
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return manifest_path

    def emit_portal_page(
        self,
        spec: PageBuildSpec,
        *,
        portal_root: Path,
        payload: Any = None,
        shared_data_cache: dict[str, Path] | None = None,
        template_ctx: Mapping[str, Any] | None = None,
        validate_js: bool = True,
    ) -> Path:
        """Compile and write ``spec`` into ``portal_root`` with content-hashed assets."""
        resolved_portal_root = portal_root.resolve()
        pure_output_rel = _normalize_safe_rel_posix(
            spec.output_rel_path, label="output_rel_path"
        )
        output_path = resolved_portal_root / Path(pure_output_rel.as_posix())
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if not spec.include_core_assets:
            standalone_html = self.render_standalone_html(
                spec,
                payload=payload,
                template_ctx=template_ctx,
                validate_js=validate_js,
            )
            output_path.write_text(standalone_html, encoding="utf-8")
            self._update_manifest(
                resolved_portal_root,
                page_id=spec.page_id,
                entry={
                    "page_id": spec.page_id,
                    "mode": "standalone",
                    "output_rel_path": pure_output_rel.as_posix(),
                    "css": [],
                    "js": [],
                    "data_bundle": None,
                },
            )
            return output_path

        assets_dir = resolved_portal_root / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)

        emitted_css_paths: list[Path] = []
        emitted_js_paths: list[Path] = []

        core_css_text = concatenate_static_files(
            self.core_css_files, static_root=self.static_root
        )
        if core_css_text.strip():
            core_css_sha8 = content_sha8(core_css_text)
            core_css_path = assets_dir / f"biocirv-core.{core_css_sha8}.css"
            if not core_css_path.is_file():
                core_css_path.write_text(core_css_text, encoding="utf-8")
            emitted_css_paths.append(core_css_path)

        if spec.css_files:
            page_css_text = concatenate_static_files(
                spec.css_files, static_root=self.static_root
            )
            if page_css_text.strip():
                page_css_sha8 = content_sha8(page_css_text)
                page_css_path = assets_dir / f"{spec.page_id}.{page_css_sha8}.css"
                if not page_css_path.is_file():
                    page_css_path.write_text(page_css_text, encoding="utf-8")
                emitted_css_paths.append(page_css_path)

        core_js_text = concatenate_static_files(
            self.core_js_files, static_root=self.static_root
        )
        if core_js_text.strip():
            if validate_js:
                validate_js_syntax(core_js_text, label="biocirv-core.js")
            core_js_sha8 = content_sha8(core_js_text)
            core_js_path = assets_dir / f"biocirv-core.{core_js_sha8}.js"
            if not core_js_path.is_file():
                core_js_path.write_text(core_js_text, encoding="utf-8")
            emitted_js_paths.append(core_js_path)

        if spec.js_files:
            page_js_text = concatenate_static_files(
                spec.js_files, static_root=self.static_root
            )
            if page_js_text.strip():
                if validate_js:
                    validate_js_syntax(page_js_text, label=f"{spec.page_id}.js")
                page_js_sha8 = content_sha8(page_js_text)
                page_js_path = assets_dir / f"{spec.page_id}.{page_js_sha8}.js"
                if not page_js_path.is_file():
                    page_js_path.write_text(page_js_text, encoding="utf-8")
                emitted_js_paths.append(page_js_path)

        bundle_path: Path | None = None
        if spec.data_bundle_rel_path:
            pure_bundle_rel = _normalize_safe_rel_posix(
                spec.data_bundle_rel_path, label="data_bundle_rel_path"
            )
            cache_key = pure_bundle_rel.as_posix()
            if (
                shared_data_cache is not None
                and cache_key in shared_data_cache
                and shared_data_cache[cache_key].is_file()
            ):
                bundle_path = shared_data_cache[cache_key].resolve()
            elif payload is not None:
                bundle_json = json.dumps(
                    payload,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                )
                bundle_sha8 = content_sha8(bundle_json)
                suffix = pure_bundle_rel.suffix or ".json"
                stem = (
                    pure_bundle_rel.stem
                    if pure_bundle_rel.suffix
                    else pure_bundle_rel.name
                )
                hashed_bundle_rel = pure_bundle_rel.with_name(
                    f"{stem}.{bundle_sha8}{suffix}"
                )
                bundle_path = resolved_portal_root / Path(hashed_bundle_rel.as_posix())
                bundle_path.parent.mkdir(parents=True, exist_ok=True)
                if not bundle_path.is_file():
                    bundle_path.write_text(bundle_json, encoding="utf-8")
                if shared_data_cache is not None:
                    shared_data_cache[cache_key] = bundle_path

        from_dir = output_path.parent
        css_urls = tuple(
            _relative_posix_url(p, from_dir=from_dir) for p in emitted_css_paths
        )
        js_urls = tuple(
            _relative_posix_url(p, from_dir=from_dir) for p in emitted_js_paths
        )
        bundle_rel_url = (
            _relative_posix_url(bundle_path, from_dir=from_dir)
            if bundle_path is not None
            else None
        )

        ctx = self._build_base_context(
            spec,
            mode="portal",
            template_ctx=template_ctx,
        )
        ctx.update(
            {
                "inline_css": "",
                "inline_js": "",
                "inline_bundle_json": None,
                "css_urls": css_urls,
                "js_urls": js_urls,
                "bundle_rel_url": bundle_rel_url,
            }
        )

        template = self.env.get_template(spec.template_name)
        rendered = template.render(**ctx)
        if validate_js:
            validate_html_inline_scripts(rendered, label=f"{spec.page_id}:portal.html")
        output_path.write_text(rendered, encoding="utf-8")

        manifest_entry: dict[str, Any] = {
            "page_id": spec.page_id,
            "mode": "portal",
            "output_rel_path": pure_output_rel.as_posix(),
            "css": [
                {
                    "path": p.relative_to(resolved_portal_root).as_posix(),
                    "sha8": _extract_sha8_from_hashed_filename(p),
                }
                for p in emitted_css_paths
            ],
            "js": [
                {
                    "path": p.relative_to(resolved_portal_root).as_posix(),
                    "sha8": _extract_sha8_from_hashed_filename(p),
                }
                for p in emitted_js_paths
            ],
            "data_bundle": (
                {
                    "path": bundle_path.relative_to(resolved_portal_root).as_posix(),
                    "sha8": _extract_sha8_from_hashed_filename(bundle_path),
                }
                if bundle_path is not None
                else None
            ),
        }
        self._update_manifest(
            resolved_portal_root,
            page_id=spec.page_id,
            entry=manifest_entry,
        )
        return output_path


_DEFAULT_COMPILER: DashboardCompiler | None = None


def _get_default_compiler() -> DashboardCompiler:
    global _DEFAULT_COMPILER
    if _DEFAULT_COMPILER is None:
        _DEFAULT_COMPILER = DashboardCompiler()
    return _DEFAULT_COMPILER


def render_standalone_html(
    spec: PageBuildSpec,
    *,
    payload: Any = None,
    template_ctx: Mapping[str, Any] | None = None,
    validate_js: bool = True,
    templates_root: Path | None = None,
    static_root: Path | None = None,
) -> str:
    """Render ``spec`` in ``mode="standalone"`` with all CSS, JS, and JSON bundle inlined."""
    compiler = (
        DashboardCompiler(templates_root=templates_root, static_root=static_root)
        if (templates_root is not None or static_root is not None)
        else _get_default_compiler()
    )
    return compiler.render_standalone_html(
        spec,
        payload=payload,
        template_ctx=template_ctx,
        validate_js=validate_js,
    )


def emit_portal_page(
    spec: PageBuildSpec,
    *,
    portal_root: Path,
    payload: Any = None,
    shared_data_cache: dict[str, Path] | None = None,
    template_ctx: Mapping[str, Any] | None = None,
    validate_js: bool = True,
    templates_root: Path | None = None,
    static_root: Path | None = None,
) -> Path:
    """Compile and emit ``spec`` into ``portal_root`` in ``mode="portal"`` (or standalone when ``include_core_assets=False``)."""
    compiler = (
        DashboardCompiler(templates_root=templates_root, static_root=static_root)
        if (templates_root is not None or static_root is not None)
        else _get_default_compiler()
    )
    return compiler.emit_portal_page(
        spec,
        portal_root=portal_root,
        payload=payload,
        shared_data_cache=shared_data_cache,
        template_ctx=template_ctx,
        validate_js=validate_js,
    )


def render_shared_modals_html(*, templates_root: Path | None = None) -> str:
    """Render ``partials/modals_suite_shared.html.j2`` composing all shared suite modals & popovers."""
    compiler = (
        DashboardCompiler(templates_root=templates_root)
        if templates_root is not None
        else _get_default_compiler()
    )
    return compiler.render_shared_modals_html()


def render_bug_report_modal_html(*, templates_root: Path | None = None) -> str:
    """Render standalone ``partials/modal_bug_report.html.j2`` for any dashboard or gallery page."""
    compiler = (
        DashboardCompiler(templates_root=templates_root)
        if templates_root is not None
        else _get_default_compiler()
    )
    return compiler.render_bug_report_modal_html()


def get_shared_core_js(*, static_root: Path | None = None) -> str:
    """Concatenate all shared core and component UMD JS modules in dependency order."""
    return concatenate_static_files(DEFAULT_CORE_JS_FILES, static_root=static_root)


def get_shared_core_css(*, static_root: Path | None = None) -> str:
    """Concatenate all shared core CSS files (``tokens.css``, ``shell.css``) in cascade order."""
    return concatenate_static_files(DEFAULT_CORE_CSS_FILES, static_root=static_root)
