"""Structural regression tests for data-quality filters applied by materialized views.

These tests compile each view's SQLAlchemy select() to PostgreSQL SQL and assert
on the compiled WHERE clause text. They do not hit a live database; they pin
down what the SQL *should* contain so the filter-centralization refactor
(common.py restructuring) can be verified to be behavior-preserving at each
phase. See plans/jiggly-crafting-planet.md for the phase-by-phase plan.
"""

from sqlalchemy.dialects import postgresql

from ca_biositing.datamodels import views as ca_views
from ca_biositing.datamodels.data_portal_views import (
    mv_biomass_availability,
    mv_biomass_composition,
    mv_biomass_end_uses,
    mv_biomass_fermentation,
    mv_biomass_gasification,
    mv_biomass_pricing,
    mv_biomass_sample_stats,
    mv_biomass_search,
    mv_biomass_volume_estimate,
    mv_usda_county_production,
)
from ca_biositing.datamodels.data_portal_views.common import (
    EXCLUDED_PROVIDERS,
    EXCLUDED_RESOURCES,
    EXCLUDED_VOLUME_SUBSTREAMS,
)


def compile_sql(select_expr) -> str:
    """Compile a SQLAlchemy select() to literal PostgreSQL SQL text for inspection."""
    return str(
        select_expr.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )


def test_excluded_resources_are_defined():
    """EXCLUDED_RESOURCES should contain the known problematic resource names."""
    assert "sargassum" in EXCLUDED_RESOURCES
    assert "almond woodchips" in EXCLUDED_RESOURCES


def test_excluded_providers_are_defined():
    """EXCLUDED_PROVIDERS should contain the known problematic provider codenames."""
    assert "jaguar" in EXCLUDED_PROVIDERS


def test_analysis_data_view_excludes_resources_and_providers():
    sql = compile_sql(ca_views.ANALYSIS_DATA_VIEW)
    assert "sargassum" in sql
    assert "jaguar" in sql


def test_analysis_data_view_has_proximate_and_compositional_sum_bounds():
    sql = compile_sql(ca_views.ANALYSIS_DATA_VIEW)
    assert "95" in sql
    assert "105" in sql
    assert "40" in sql


def test_analysis_data_view_has_icp_ppm_cap():
    """Issue #476 drift fix (Phase 2): ANALYSIS_DATA_VIEW now applies the same
    ICP >500,000ppm cap as mv_biomass_composition.py, closing the gap where
    views.py previously let these rows through unfiltered."""
    sql = compile_sql(ca_views.ANALYSIS_DATA_VIEW)
    assert "500000" in sql


def test_analysis_data_view_has_qc_pass_fail_check():
    sql = compile_sql(ca_views.ANALYSIS_DATA_VIEW)
    assert "qc_pass" in sql
    assert "'fail'" in sql


def test_analysis_data_view_has_ultimate_whitelist():
    sql = compile_sql(ca_views.ANALYSIS_DATA_VIEW)
    for param in ["carbon", "nitrogen", "oxygen", "sulfur", "hydrogen"]:
        assert param in sql


def test_mv_biomass_composition_excludes_resources():
    sql = compile_sql(mv_biomass_composition)
    assert "sargassum" in sql


def test_mv_biomass_composition_has_sum_bounds_and_icp_cap():
    sql = compile_sql(mv_biomass_composition)
    assert "95" in sql
    assert "105" in sql
    assert "40" in sql
    assert "500000" in sql


def test_mv_biomass_composition_has_qc_pass_fail_check():
    sql = compile_sql(mv_biomass_composition)
    assert "qc_pass" in sql
    assert "'fail'" in sql


def test_mv_biomass_fermentation_excludes_resources_and_providers():
    sql = compile_sql(mv_biomass_fermentation)
    assert "sargassum" in sql
    assert "jaguar" in sql
    assert "qc_pass" in sql
    assert "'fail'" in sql


def test_mv_biomass_gasification_excludes_resources_and_providers():
    sql = compile_sql(mv_biomass_gasification)
    assert "sargassum" in sql
    assert "jaguar" in sql
    assert "qc_pass" in sql
    assert "'fail'" in sql


def test_mv_biomass_sample_stats_excludes_resources_and_providers():
    sql = compile_sql(mv_biomass_sample_stats)
    assert "sargassum" in sql
    assert "jaguar" in sql


def test_mv_usda_county_production_has_min_year_filter():
    sql = compile_sql(mv_usda_county_production)
    assert "2017" in sql


def test_mv_usda_county_production_has_no_resource_or_qc_filter():
    """Documents the deliberate (undocumented-until-Phase-4) absence of
    resource/provider/QC filtering on raw USDA county production data."""
    sql = compile_sql(mv_usda_county_production)
    assert "sargassum" not in sql
    assert "jaguar" not in sql


def test_mv_biomass_volume_estimate_uses_name_joins_for_units_and_parameters():
    """Sub-Issue #1 (#506): mv_biomass_volume_estimate must join Unit and Parameter
    by name (never hardcoded primary key IDs like unit_id = 18) and include
    'area bearing' in Path D's acreage fallback."""
    sql = compile_sql(mv_biomass_volume_estimate)
    assert "lower(obs_unit.name) = 'acres'" in sql
    assert "lower(obs_unit.name) = 'tons'" in sql
    assert "yield_unit.name" in sql
    assert "'area bearing & non-bearing'" in sql
    assert "'area bearing'" in sql
    assert "'area harvested'" in sql
    assert "in ('area harvested', 'harvested acres')" not in sql.lower()
    assert "unit_id = 18" not in sql
    assert "parameter_id = 5" not in sql
    assert "parameter_id = 7" not in sql
    assert "parameter_id = 3" not in sql


def test_mv_biomass_search_exposes_portal_status():
    sql = compile_sql(mv_biomass_search).lower()
    assert "portal_status" in sql
    assert "'full'" in sql
    assert "'no profile'" in sql
    assert "almond hulls" in sql


def test_max_etl_load_date_cutoff_not_expired():
    """Guard against MAX_ETL_LOAD_DATE silently expiring (see issue #566)."""
    from datetime import date
    from ca_biositing.datamodels.data_portal_views.common import MAX_ETL_LOAD_DATE

    assert MAX_ETL_LOAD_DATE >= date.today(), (
        f"MAX_ETL_LOAD_DATE ({MAX_ETL_LOAD_DATE}) has passed; bump it or replace "
        "with an analysis-date / QC-batch filter (issue #566)."
    )


def test_data_portal_analytical_views_apply_etl_load_date_filter():
    for view_expr in (
        mv_biomass_composition,
        mv_biomass_sample_stats,
        mv_biomass_fermentation,
        mv_biomass_gasification,
    ):
        sql = compile_sql(view_expr).lower()
        assert "created_at" in sql
        assert "2026-12-31" in sql


def test_mv_biomass_volume_estimate_excludes_corn_stover_substreams():
    """Issue #507: corn stover substreams must be excluded from mv_biomass_volume_estimate
    to prevent 1.826x double-counting, while remaining visible in mv_biomass_composition."""
    vol_sql = compile_sql(mv_biomass_volume_estimate).lower()
    comp_sql = compile_sql(mv_biomass_composition).lower()
    for substream in ["corn stover stalks", "corn stover cobs", "corn stover husks"]:
        assert substream in EXCLUDED_VOLUME_SUBSTREAMS
        assert substream in vol_sql
        assert substream not in comp_sql


def test_mv_biomass_volume_estimate_path_e_converts_corn_bushels_not_silage_tons():
    """Issue #507: Path E must convert corn grain bushels ('bu'/'bushels') at 0.028 tons/bu
    and never apply residue factors to USDA Census corn 'tons' (silage)."""
    import re

    sql = " ".join(compile_sql(mv_biomass_volume_estimate).lower().split())
    # Corn branch: gated on usda_commodity.name LIKE '%%corn%%' AND unit IN ('bu', 'bushels') -> * 0.028
    assert re.search(
        r"when \(lower\(parameter\.name\) = 'production' and "
        r"lower\(usda_commodity\.name\) like '%%corn%%' and "
        r"lower\(obs_unit\.name\) in \('bu', 'bushels'\)\)\s+then observation\.value \* 0\.028",
        sql,
    )
    # Non-corn branch: 'tons' is explicitly negated for '%%corn%%' so silage tons are excluded
    assert re.search(
        r"when \(lower\(parameter\.name\) = 'production' and "
        r"lower\(usda_commodity\.name\) not like '%%corn%%' and "
        r"lower\(obs_unit\.name\) = 'tons'\)\s+then observation\.value",
        sql,
    )


def test_mv_biomass_volume_estimate_exposes_collectible_wet_and_substream_filter():
    """Issue #511: mv_biomass_volume_estimate exposes gross + sustainably collectible
    dry volumes, wet mid volume, metadata columns, and filters is_substream across all 5 paths."""
    sql = " ".join(compile_sql(mv_biomass_volume_estimate).lower().split())
    for col in [
        "estimated_collectible_volume_min",
        "estimated_collectible_volume_mid",
        "estimated_collectible_volume_max",
        "estimated_wet_volume_mid",
        "moisture_content",
        "processing_share",
        "collectible_fraction",
    ]:
        assert col in sql
    assert sql.count("coalesce(residue_factor.is_substream, false) is false") == 5
    assert "coalesce(residue_factor.processing_share, 1.0) * coalesce(residue_factor.collectible_fraction, 1.0)" in sql
    assert "nullif(1.0 - coalesce(residue_factor.moisture_content, 0.0), 0.0)" in sql


def test_excluded_experiments_and_global_rsd_filters_in_all_analytical_views():
    """Verify icp27kh exclusion, RSD > 20% guard, ICP/XRF 100 ppm trace floor, and lignin+ coalescing."""
    from ca_biositing.datamodels.data_portal_views.common import (
        EXCLUDED_EXPERIMENTS,
        MAX_REPLICATE_RSD_PERCENT,
        RSD_TRACE_FLOOR_PPM,
    )

    assert "icp27kh" in EXCLUDED_EXPERIMENTS
    assert MAX_REPLICATE_RSD_PERCENT == 20.0
    assert RSD_TRACE_FLOOR_PPM == 100.0

    # All analytical views must exclude icp27kh via Experiment filter
    for view_expr in (
        ca_views.ANALYSIS_DATA_VIEW,
        ca_views.ANALYSIS_AVERAGE_VIEW,
        mv_biomass_composition,
        mv_biomass_search,
        mv_biomass_sample_stats,
        mv_biomass_fermentation,
        mv_biomass_gasification,
    ):
        sql = compile_sql(view_expr).lower()
        assert "icp27kh" in sql

    # All observation-bearing analytical views must enforce RSD > 20% with NULLIF division guard
    for view_expr in (
        ca_views.ANALYSIS_DATA_VIEW,
        mv_biomass_composition,
        mv_biomass_fermentation,
        mv_biomass_gasification,
    ):
        sql = compile_sql(view_expr).lower()
        assert "rsd_fail" in sql
        assert "nullif" in sql
        assert "20.0" in sql

    # Proximate/compositional views must coalesce lignin+ -> lignin and include linked-parameter cascade
    for view_expr in (
        ca_views.ANALYSIS_DATA_VIEW,
        mv_biomass_composition,
    ):
        sql = compile_sql(view_expr).lower()
        assert "lignin+" in sql
        assert "prox_root_fail" in sql
        assert "prox_furnace_fail" in sql
        assert "comp_glucan_fail" in sql
        assert "comp_xylan_fail" in sql


def test_data_portal_views_exclude_ultimate_records():
    """Verify ultimate_record is excluded from all data_portal views."""
    for view_expr in (
        mv_biomass_availability,
        mv_biomass_composition,
        mv_biomass_end_uses,
        mv_biomass_fermentation,
        mv_biomass_gasification,
        mv_biomass_pricing,
        mv_biomass_sample_stats,
        mv_biomass_search,
        mv_biomass_volume_estimate,
        mv_usda_county_production,
    ):
        sql = compile_sql(view_expr).lower()
        assert "ultimate_record" not in sql


def _load_compile_mv_fixes(monkeypatch):
    """Load scripts/compile_mv_fixes.py without leaking sys.path mutations."""
    import importlib.util
    import sys
    from pathlib import Path

    monkeypatch.setattr(sys, "path", list(sys.path))
    repo_root = Path(__file__).resolve().parents[4]
    script_path = repo_root / "scripts" / "compile_mv_fixes.py"
    spec = importlib.util.spec_from_file_location("compile_mv_fixes", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_compile_mv_fixes_recreates_cross_schema_dependents(monkeypatch):
    """Guard against --schema data_portal CASCADE-dropping biocirv_public.mv_landiq_biomass_hex."""
    mod = _load_compile_mv_fixes(monkeypatch)

    content = mod.generate_migration_content(
        revision_id="0099",
        down_revision="0098",
        message="test cascade guard",
        schema_filter="data_portal",
    )
    assert "CREATE MATERIALIZED VIEW biocirv_public.mv_landiq_biomass_hex AS" in content
    assert (
        content.index("CREATE MATERIALIZED VIEW data_portal.mv_biomass_volume_estimate AS")
        < content.index("CREATE MATERIALIZED VIEW biocirv_public.mv_landiq_biomass_hex AS")
    )
    assert (
        content.index("DROP MATERIALIZED VIEW IF EXISTS biocirv_public.mv_landiq_biomass_hex CASCADE")
        < content.index("DROP MATERIALIZED VIEW IF EXISTS data_portal.mv_biomass_volume_estimate CASCADE")
    )


def test_compile_mv_fixes_declares_all_view_on_view_dependencies(monkeypatch):
    """Fail if any view in compile_mv_fixes.VIEWS references another view without declaring depends_on."""
    import re

    mod = _load_compile_mv_fixes(monkeypatch)
    all_keys = {(v["schema"], v["name"]) for v in mod.VIEWS}

    missing = []
    for v in mod.VIEWS:
        self_key = (v["schema"], v["name"])
        declared = set(v.get("depends_on", []))
        sql = mod.compile_view(v["expr"]).lower()
        for other_schema, other_name in all_keys:
            if (other_schema, other_name) == self_key:
                continue
            pattern = rf"\b{re.escape(other_schema)}\.{re.escape(other_name)}\b"
            if re.search(pattern, sql) and (other_schema, other_name) not in declared:
                missing.append((self_key, (other_schema, other_name)))

    assert not missing, (
        "Views reference other materialized views without declaring depends_on in "
        f"scripts/compile_mv_fixes.py: {missing}"
    )
