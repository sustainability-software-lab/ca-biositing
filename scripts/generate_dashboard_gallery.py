#!/usr/bin/env python3
"""Generate the 5-product BioCirV dashboard gallery (index.html) and login portal (login.html)."""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analysis.dashboards import (  # noqa: E402
    PageBuildSpec,
    emit_portal_page,
    render_standalone_html,
)

DESCRIPTIONS: dict[str, str] = {
    "resource_analysis_dashboard.html": (
        "Product 1 (Characterization & AI Brief): Streamlined single-resource analytical & bioconversion dashboard "
        "with compact 2-card Executive AI Brief, 4 KPI cards, and 5 focused domain tabs across all active resources."
    ),
    "resource_qc_outlier_dashboard.html": (
        "Product 2 (Statistical QC & Lab Notes Audit): Dedicated replicate precision (RSD_within vs. RSD_between), "
        "3-test candidate outlier screening (Dixon's Q, RSD > 20%, >3×SD_pooled with <100 ppm / <0.5% trace cutoffs), "
        "mined bench notes audit trail, and anonymized CSV export."
    ),
    "resource_explorer_dashboard.html": (
        "Product 3 (Interactive Data Visualizer): High-DPI HTML5 Canvas visualizer with always-accessible "
        "Multi-Select Checklists (Resources, Parameters & Units, Samples, Methods/Preps), Compare By grouping selector, "
        "rectangular brush zoom, and filtered CSV/JSON/HTML slice export."
    ),
    "resource_audit_workbench.html": (
        "Product 4 (Resource QC & Data Audit Workbench): Interactive two-stage QC review workbench with Queue & Task "
        "Assignment Bar, side-by-side multi-view diagnostic plotter, replicate-level scope toggle, PostgreSQL Stage 1 "
        "ledger commits, BroadcastChannel cross-tab sync, and Admin-only Stage 2 Google Sheets write-back."
    ),
    "db_environment_drift_dashboard.html": (
        "Product 5 (Admin-Only Local vs. Staging vs. Production Database Drift Dashboard): 4-layer parity scorecard, "
        "data_portal & ca_biositing View Schema Guard, table & materialized view row deltas, Resource × Analysis-Type "
        "drift heatmap, lineage set-difference explorer, and parameter value shift (>5%) detector."
    ),
}

CANONICAL_CATEGORY_ORDER: tuple[str, ...] = (
    "metadata",
    "audit",
    "conversion",
    "composition",
    "geospatial",
    "lineage",
)

EXCLUDED_INTERNAL_SUBSTRINGS: tuple[str, ...] = (
    "monolith",
    "pretreatment_variance",
    "resource_quick_widget",
)

LOGIN_PAGE_SPEC = PageBuildSpec(
    page_id="login",
    template_name="pages/login.html.j2",
    output_rel_path="login.html",
    css_files=("css/pages/login.css",),
    js_files=("js/pages/login.js",),
    include_core_assets=False,
    include_plotly=False,
    data_bundle_rel_path=None,
)

GALLERY_PAGE_SPEC = PageBuildSpec(
    page_id="gallery",
    template_name="pages/gallery_index.html.j2",
    output_rel_path="index.html",
    css_files=("css/pages/gallery.css",),
    js_files=("js/pages/gallery.js",),
    include_core_assets=True,
    include_plotly=False,
    data_bundle_rel_path=None,
)

LOGIN_PAGE_TITLE = "BioCirV Portal Login — Google OAuth & Role Session Manager"
GALLERY_PAGE_TITLE = "BioCirV — 5-Product Modular Analytics, QC Audit & Drift Suite"


def _is_excluded_gallery_artifact(file_name: str) -> bool:
    if file_name.startswith((".", "_")):
        return True
    lowered = file_name.lower()
    return any(token in lowered for token in EXCLUDED_INTERNAL_SUBSTRINGS)


def scan_gallery_categories(target_dir: str | Path) -> list[dict[str, Any]]:
    """Scan ``<target_dir>/<category>/*.{html,png}`` into structured template card metadata."""
    root = Path(target_dir)
    if not root.is_dir():
        return []

    ordered_slugs: list[str] = list(CANONICAL_CATEGORY_ORDER)
    for child in sorted(root.iterdir(), key=lambda p: p.name):
        if (
            child.is_dir()
            and not child.name.startswith((".", "_"))
            and child.name != "assets"
            and child.name not in ordered_slugs
        ):
            ordered_slugs.append(child.name)

    sections: list[dict[str, Any]] = []
    for category in ordered_slugs:
        cat_dir = root / category
        if not cat_dir.is_dir():
            continue

        candidates = sorted(
            [
                p
                for p in cat_dir.iterdir()
                if p.is_file()
                and p.suffix.lower() in {".html", ".png"}
                and not _is_excluded_gallery_artifact(p.name)
            ],
            key=lambda p: p.name,
        )
        if not candidates:
            continue

        items: list[dict[str, Any]] = []
        for artifact_path in candidates:
            file_name = artifact_path.name
            ext = artifact_path.suffix.lower()
            is_image = ext == ".png"
            items.append(
                {
                    "file_name": file_name,
                    "rel_path": f"{category}/{file_name}",
                    "title": artifact_path.stem.replace("_", " ").title(),
                    "description": DESCRIPTIONS.get(
                        file_name,
                        "Static BioCirV plot export."
                        if is_image
                        else "Interactive BioCirV analysis visualization.",
                    ),
                    "is_admin_only": (
                        category == "audit"
                        or file_name == "db_environment_drift_dashboard.html"
                    ),
                    "is_image": is_image,
                    "cta_label": "View Plot" if is_image else "View Dashboard",
                }
            )

        sections.append(
            {
                "slug": category,
                "title": category.replace("_", " ").title(),
                "items": items,
            }
        )

    return sections


def render_login_html(timestamp_str: str) -> str:
    """Render the self-contained Portal Login & Dev Session Switcher HTML (login.html)."""
    return render_standalone_html(
        LOGIN_PAGE_SPEC,
        template_ctx={
            "page_title": LOGIN_PAGE_TITLE,
            "timestamp_str": timestamp_str,
        },
    )


def render_gallery_html(
    timestamp_str: str,
    categories: list[dict[str, Any]] | None = None,
) -> str:
    """Render the standalone 5-Product Portal Gallery HTML (index.html)."""
    return render_standalone_html(
        GALLERY_PAGE_SPEC,
        template_ctx={
            "page_title": GALLERY_PAGE_TITLE,
            "timestamp_str": timestamp_str,
            "descriptions": DESCRIPTIONS,
            "categories": categories or [],
        },
    )


def generate_gallery(
    base_dir: str = ".",
    output_dir: str | None = None,
    *,
    mode: str = "standalone",
) -> tuple[str, str]:
    """Generate both index.html (5-product gallery) and login.html inside target_dir."""
    target_dir = (
        output_dir if output_dir is not None else os.path.join(base_dir, "exports/plots")
    )
    output_file = os.path.join(target_dir, "index.html")
    login_file = os.path.join(target_dir, "login.html")
    timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    os.makedirs(target_dir, exist_ok=True)
    categories = scan_gallery_categories(target_dir)
    gallery_ctx: dict[str, Any] = {
        "page_title": GALLERY_PAGE_TITLE,
        "timestamp_str": timestamp_str,
        "descriptions": DESCRIPTIONS,
        "categories": categories,
    }
    login_ctx: dict[str, Any] = {
        "page_title": LOGIN_PAGE_TITLE,
        "timestamp_str": timestamp_str,
    }

    if mode == "standalone":
        Path(output_file).write_text(
            render_standalone_html(GALLERY_PAGE_SPEC, template_ctx=gallery_ctx),
            encoding="utf-8",
        )
        Path(login_file).write_text(
            render_login_html(timestamp_str),
            encoding="utf-8",
        )
    elif mode == "portal":
        portal_root = Path(target_dir)
        emit_portal_page(
            GALLERY_PAGE_SPEC,
            portal_root=portal_root,
            template_ctx=gallery_ctx,
        )
        emit_portal_page(
            LOGIN_PAGE_SPEC,
            portal_root=portal_root,
            template_ctx=login_ctx,
        )
    else:
        raise ValueError(f"Unsupported mode={mode!r}; expected 'standalone' or 'portal'.")

    print(f"Gallery generated at {output_file}")
    print(f"Portal login generated at {login_file}")
    return output_file, login_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate BioCirV 5-Product Gallery (index.html) and Login Portal (login.html)."
    )
    parser.add_argument("--base-dir", default=".", help="Base repository directory")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Explicit output directory for index.html and login.html (overrides --base-dir/exports/plots)",
    )
    parser.add_argument(
        "--mode",
        choices=["standalone", "portal"],
        default="standalone",
        help="Output compilation mode: 'standalone' (self-contained HTML) or 'portal' (hashed ./assets/* for gallery, self-contained login.html)",
    )
    args = parser.parse_args(argv)
    generate_gallery(base_dir=args.base_dir, output_dir=args.output_dir, mode=args.mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
