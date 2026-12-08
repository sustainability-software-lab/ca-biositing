"""Tests for biocirv_public geospatial materialized views (`mv_infrastructure` and `mv_landiq_biomass_hex`)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import text

from ca_biositing.datamodels.biocirv_public_views import (
    BIOCIRV_PUBLIC_GEOSPATIAL_VIEW_NAMES,
    MV_INFRASTRUCTURE_CREATE_SQL,
    MV_INFRASTRUCTURE_INDEXES,
    MV_INFRASTRUCTURE_SELECT_SQL,
    MV_LANDIQ_BIOMASS_HEX_CREATE_SQL,
    MV_LANDIQ_BIOMASS_HEX_INDEXES,
    MV_LANDIQ_BIOMASS_HEX_SELECT_SQL,
)

EXPECTED_INFRASTRUCTURE_TABLES = (
    "infrastructure_biodiesel_plants",
    "infrastructure_biosolids_facilities",
    "infrastructure_cafo_manure_locations",
    "infrastructure_combustion_plants",
    "infrastructure_crude_oil_pipelines",
    "infrastructure_district_energy_systems",
    "infrastructure_ethanol_biorefineries",
    "infrastructure_food_manufacturers_carb",
    "infrastructure_food_manufacturers_epa",
    "infrastructure_food_processing_facilities",
    "infrastructure_landfills",
    "infrastructure_livestock_anaerobic_digesters",
    "infrastructure_msw_to_energy_anaerobic_digesters",
    "infrastructure_petroleum_pipelines",
    "infrastructure_railways",
    "infrastructure_saf_and_renewable_diesel_plants",
    "infrastructure_tomato_processors",
    "infrastructure_wastewater_treatment_plants",
)

FORBIDDEN_PII_FIELDS = (
    "biosolids_contact",
    "biosolids_contact_phone",
    "biosolids_contact_email",
    "'phone'",
    "'owner_name'",
)


def _load_migration_0038():
    repo_root = Path(__file__).resolve().parents[4]
    migration_file = (
        repo_root
        / "alembic"
        / "versions"
        / "0038_add_biocirv_public_infrastructure_and_landiq_hex_views.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0038", migration_file)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _get_live_pg_engine():
    """Return a live Postgres engine if biocirv_public.mv_infrastructure exists, else None."""
    try:
        from ca_biositing.datamodels.database import engine

        with engine.connect() as conn:
            exists = conn.execute(
                text(
                    "SELECT COUNT(*) FROM pg_matviews "
                    "WHERE schemaname = 'biocirv_public' "
                    "AND matviewname IN ('mv_infrastructure', 'mv_landiq_biomass_hex')"
                )
            ).scalar()
            if exists == 2:
                return engine
    except Exception:
        return None
    return None


@pytest.fixture(scope="module")
def pg_engine():
    eng = _get_live_pg_engine()
    if eng is None:
        pytest.skip("Live PostgreSQL with migration 0038 not available")
    return eng


def test_geospatial_view_names_registered():
    assert BIOCIRV_PUBLIC_GEOSPATIAL_VIEW_NAMES == (
        "mv_infrastructure",
        "mv_landiq_biomass_hex",
    )


def test_mv_infrastructure_covers_all_18_tables():
    sql = MV_INFRASTRUCTURE_SELECT_SQL
    for table in EXPECTED_INFRASTRUCTURE_TABLES:
        assert f"public.{table}" in sql, f"Missing source table: {table}"


def test_mv_infrastructure_spatial_and_privacy_invariants():
    sql = MV_INFRASTRUCTURE_SELECT_SQL
    assert "WHEN ST_SRID(t.geom) = 0 THEN ST_SetSRID(t.geom, 4326)" in sql
    assert "ST_IsEmpty(t.geom)" in sql
    assert "ST_IsValid(t.geom)" in sql
    assert "ST_Transform(" in sql
    assert "3310" in sql
    assert "COALESCE(a.is_anonymous, FALSE) IS FALSE" in sql
    assert "p.state_fips = '06'" in sql
    assert "ST_Contains(" in sql
    assert "'source_units'" not in sql
    for pii_field in FORBIDDEN_PII_FIELDS:
        assert pii_field not in sql, f"PII field {pii_field} must not appear in mv_infrastructure"


def test_mv_infrastructure_indexes_support_concurrent_refresh_and_spatial_queries():
    joined = "\n".join(MV_INFRASTRUCTURE_INDEXES)
    assert "CREATE UNIQUE INDEX idx_mv_biocirv_infra_uid" in joined
    assert "USING GIST (geom_3310)" in joined
    assert "USING GIST (geom_4326)" in joined
    assert "gin_trgm_ops" in joined


def test_mv_landiq_biomass_hex_structure_and_indexes():
    sql = MV_LANDIQ_BIOMASS_HEX_SELECT_SQL
    assert "ST_HexagonGrid(2000.0" in sql
    assert "ORDER BY i, j" in sql
    assert "ST_Hexagon(2000.0" in sql
    assert "GREATEST(" in sql
    assert "SELECT DISTINCT" in sql
    assert "public.landiq_record" in sql
    assert "public.landiq_resource_mapping" in sql
    assert "public.residue_factor" in sql
    assert "data_portal.mv_biomass_volume_estimate" in sql
    assert "COALESCE(rf.is_substream, FALSE) IS FALSE" in sql

    joined = "\n".join(MV_LANDIQ_BIOMASS_HEX_INDEXES)
    assert "CREATE UNIQUE INDEX idx_mv_biocirv_landiq_hex_key" in joined
    assert "USING GIST (hex_geom_3310)" in joined
    assert "USING GIST (hex_centroid_3310)" in joined


def test_migration_0038_matches_view_definitions():
    mig = _load_migration_0038()
    assert mig.revision == "0038"
    assert mig.down_revision == "0037"
    assert mig.MV_INFRASTRUCTURE_SQL.strip() == MV_INFRASTRUCTURE_CREATE_SQL.strip()
    assert mig.MV_LANDIQ_BIOMASS_HEX_SQL.strip() == MV_LANDIQ_BIOMASS_HEX_CREATE_SQL.strip()
    expected_indexes = (*MV_INFRASTRUCTURE_INDEXES, *MV_LANDIQ_BIOMASS_HEX_INDEXES)
    assert tuple(mig.CREATE_INDEX_STATEMENTS) == expected_indexes


# ── Live PostgreSQL Integration Tests ────────────────────────────────────────


def test_pg_views_and_indexes_exist_and_uids_unique(pg_engine):
    with pg_engine.connect() as conn:
        indexes = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE schemaname = 'biocirv_public' "
                    "AND tablename IN ('mv_infrastructure', 'mv_landiq_biomass_hex')"
                )
            )
        }
        for expected in (
            "idx_mv_biocirv_infra_uid",
            "idx_mv_biocirv_infra_geom_3310",
            "idx_mv_biocirv_infra_geom_4326",
            "idx_mv_biocirv_infra_type_cat_county",
            "idx_mv_biocirv_infra_name_trgm",
            "idx_mv_biocirv_infra_commodity_trgm",
            "idx_mv_biocirv_landiq_hex_key",
            "idx_mv_biocirv_landiq_hex_geom_3310",
            "idx_mv_biocirv_landiq_hex_centroid_3310",
            "idx_mv_biocirv_landiq_hex_res_county",
        ):
            assert expected in indexes, f"Missing index: {expected}"

        total, distinct_uids = conn.execute(
            text(
                "SELECT COUNT(*), COUNT(DISTINCT infrastructure_uid) "
                "FROM biocirv_public.mv_infrastructure"
            )
        ).first()
        assert total == distinct_uids


def test_pg_mv_infrastructure_excludes_carson_city_nevada(pg_engine):
    with pg_engine.connect() as conn:
        nv_hits = conn.execute(
            text(
                "SELECT COUNT(*) FROM biocirv_public.mv_infrastructure "
                "WHERE name ILIKE '%carson city%'"
            )
        ).scalar()
        assert nv_hits == 0, "Carson City (NV) must be excluded by CA boundary polygon"


def test_pg_mv_landiq_biomass_hex_pct_edge_cases_and_disaggregation(pg_engine):
    """Transactional Postgres integration test exercising synthetic LandIQ polygons."""
    with pg_engine.connect() as conn:
        trans = conn.begin()
        try:
            # Find a mapped crop whose resource exists in mv_biomass_volume_estimate (e.g., almonds -> almond shells)
            mapping_row = conn.execute(
                text(
                    """
                    SELECT lrm.landiq_crop_name AS crop_id,
                           LOWER(TRIM(r.name)) AS resource_name,
                           LOWER(TRIM(v.county)) AS county_name,
                           v.estimated_collectible_volume_mid::double precision AS county_collectible
                    FROM public.landiq_resource_mapping lrm
                    JOIN public.resource r ON r.id = lrm.resource_id
                    JOIN data_portal.mv_biomass_volume_estimate v
                      ON LOWER(TRIM(v.resource_name)) = LOWER(TRIM(r.name))
                    WHERE v.estimated_collectible_volume_mid IS NOT NULL
                      AND v.estimated_collectible_volume_mid > 0
                    ORDER BY LOWER(TRIM(r.name)), LOWER(TRIM(v.county)), v.dataset_year DESC NULLS LAST
                    LIMIT 1
                    """
                )
            ).first()
            if mapping_row is None:
                pytest.skip("No mapped resource with county volume estimate in local DB")

            crop_id, resource_name, county_name, expected_county_collectible = mapping_row

            # Insert 2 synthetic polygons in Merced/Stanislaus (~10 km apart -> 2 distinct hexes)
            p1_id = conn.execute(
                text(
                    "INSERT INTO public.polygon (geoid, geom) VALUES ("
                    "'06099', ST_SetSRID(ST_GeomFromText('POLYGON((-120.90 37.60, -120.89 37.60, -120.89 37.61, -120.90 37.61, -120.90 37.60))'), 4326)"
                    ") RETURNING id"
                )
            ).scalar()
            p2_id = conn.execute(
                text(
                    "INSERT INTO public.polygon (geoid, geom) VALUES ("
                    "'06099', ST_SetSRID(ST_GeomFromText('POLYGON((-120.70 37.60, -120.69 37.60, -120.69 37.61, -120.70 37.61, -120.70 37.60))'), 4326)"
                    ") RETURNING id"
                )
            ).scalar()

            # Parcel 1: 100 acres, pct1=NULL (defaults to 100%), secondary_crop set with pct2=NULL (must be skipped!)
            # Parcel 2: 100 acres, pct1=80, pct2=40 (sum=120% -> normalized to 100 acres total),
            #           plus another parcel with pct1=1 (1% -> 1 acre, NOT 100 acres!)
            conn.execute(
                text(
                    """
                    INSERT INTO public.landiq_record
                        (record_id, polygon_id, main_crop, secondary_crop, pct1, pct2, acres, county)
                    VALUES
                        ('__test_p1__', :p1, :c, :c, NULL, NULL, 100.0, :county),
                        ('__test_p2__', :p2, :c, :c, 80.0, 40.0, 100.0, :county),
                        ('__test_p3__', :p2, :c, NULL, 1.0, NULL, 100.0, :county)
                    """
                ),
                {"p1": p1_id, "p2": p2_id, "c": crop_id, "county": county_name},
            )

            rows = conn.execute(
                text(
                    f"SELECT hex_id, resource_name, county_name, hex_acres, parcel_count, "
                    f"biomass_estimation_method, collectible_dry_tons "
                    f"FROM ({MV_LANDIQ_BIOMASS_HEX_SELECT_SQL}) q "
                    f"WHERE resource_name = :res AND county_name = :county "
                    f"ORDER BY hex_id"
                ),
                {"res": resource_name, "county": county_name},
            ).fetchall()

            assert len(rows) == 2
            # Total acres across the 2 hexes must be:
            # p1: 100.0 (pct2=NULL skipped) + p2: 100.0 (80+40 normalized to 100) + p3: 1.0 (1%) = 201.0
            total_acres = sum(r.hex_acres for r in rows)
            assert total_acres == pytest.approx(201.0, rel=1e-6)
            assert all(r.biomass_estimation_method == "county_volume_disaggregated" for r in rows)
            # Disaggregated hex collectible tons must reconcile back to county total!
            total_collectible = sum(r.collectible_dry_tons for r in rows)
            assert total_collectible == pytest.approx(expected_county_collectible, rel=1e-5)
        finally:
            trans.rollback()
