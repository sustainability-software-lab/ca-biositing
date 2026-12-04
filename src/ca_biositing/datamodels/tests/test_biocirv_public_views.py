"""Tests for `biocirv_public` materialized view definitions.

Covers:
1. PostgreSQL dialect compilation (`literal_binds=True`) for the 2 Stage 1 views
   (`mv_resources` and `mv_analytical_summary`).
2. Strict privacy & Stage 1 scope assertions on compiled SQL (no PII/fine-location/note
   columns, no Stage 2 analysis tables).
3. Functional SQLite query execution verifying:
   - All `common.py` QC & privacy filters (`get_resource_filter`, `get_provider_filter`,
     `get_qc_status_filter` including `qc_pass IS NULL` exclusion, `get_etl_load_date_filter`,
     `get_icp_filter`, and `get_sum_constraints_subquery`).
   - NULL-safe `coalesce(experiment_id, -1)` sum-constraint join for records with
     `experiment_id IS NULL`.
   - Collision-safe compound-predicate polymorphic outerjoin on `(record_id, record_type)`.
   - `COUNT(DISTINCT ...)` entity counts and deduplicated resource metadata in `mv_resources`.
   - Technical replicate `mean_value` and `std_dev` in `mv_analytical_summary`.
4. Alembic migration `0029` isolation (never drops pre-existing `data_portal` or `ca_biositing` views).
"""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from ca_biositing.datamodels.biocirv_public_views import (
    BIOCIRV_PUBLIC_VIEW_NAMES,
    mv_analytical_summary,
    mv_parameters,
    mv_resources,
    register_sqlite_udfs,
)
from ca_biositing.datamodels.biocirv_public_views.mv_parameters import (
    CURATED_ICP_ELEMENTS_DESCRIPTION,
    CURATED_PARAMETER_DESCRIPTIONS,
)
from ca_biositing.datamodels.models.aim1_records import (
    CalorimetryRecord,
    CompositionalRecord,
    IcpRecord,
    ProximateRecord,
    UltimateRecord,
    XrfRecord,
)
from ca_biositing.datamodels.models.experiment_equipment.experiment import Experiment
from ca_biositing.datamodels.models.field_sampling import (
    AgTreatment,
    CollectionMethod,
    FieldSample,
    FieldSampleCondition,
    FieldStorageMethod,
    HarvestMethod,
    ProcessingMethod,
)
from ca_biositing.datamodels.models.general_analysis.dimension_type import DimensionType
from ca_biositing.datamodels.models.general_analysis.observation import Observation
from ca_biositing.datamodels.models.methods_parameters_units.method import (
    Method,
    MethodAbbrev,
    MethodCategory,
    MethodStandard,
)
from ca_biositing.datamodels.models.methods_parameters_units.parameter import Parameter
from ca_biositing.datamodels.models.methods_parameters_units.unit import Unit
from ca_biositing.datamodels.models.people.contact import Contact
from ca_biositing.datamodels.models.people.provider import Provider
from ca_biositing.datamodels.models.places.location_address import LocationAddress
from ca_biositing.datamodels.models.places.place import Place
from ca_biositing.datamodels.models.resource_information.primary_ag_product import (
    PrimaryAgProduct,
)
from ca_biositing.datamodels.models.resource_information.resource import (
    Resource,
    ResourceClass,
    ResourceSubclass,
)
from ca_biositing.datamodels.models.sample_preparation.preparation_method import (
    PreparationMethod,
    PreparationMethodAbbreviation,
)
from ca_biositing.datamodels.models.sample_preparation.prepared_sample import (
    PreparedSample,
)

ALL_PUBLIC_VIEWS = {
    "mv_resources": mv_resources,
    "mv_analytical_summary": mv_analytical_summary,
    "mv_parameters": mv_parameters,
}


def compile_pg(stmt) -> str:
    """Compile a SQLAlchemy select() statement to PostgreSQL SQL with literal binds."""
    return str(
        stmt.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )


def test_biocirv_public_view_names_order():
    """Verify BIOCIRV_PUBLIC_VIEW_NAMES matches the 2 Stage 1 materialized views."""
    assert set(BIOCIRV_PUBLIC_VIEW_NAMES) == set(ALL_PUBLIC_VIEWS.keys())


@pytest.mark.parametrize("view_name,view_stmt", list(ALL_PUBLIC_VIEWS.items()))
def test_compile_all_biocirv_public_views_to_postgres(view_name, view_stmt):
    """All 5 biocirv_public views must compile cleanly to PostgreSQL SQL."""
    sql = compile_pg(view_stmt).lower()
    assert "select" in sql
    # Common QC filters must be embedded in every view (directly or via subquery)
    assert "sargassum" in sql
    assert "jaguar" in sql
    assert "fail" in sql
    assert "500000" in sql
    assert "95" in sql
    assert "105" in sql
    assert "40" in sql


@pytest.mark.parametrize("view_name,view_stmt", list(ALL_PUBLIC_VIEWS.items()))
def test_no_surrogate_database_id_columns_in_views(view_name, view_stmt):
    """Verify no internal integer surrogate ID columns are exposed in any biocirv_public view."""
    exposed_columns = {col.key for col in view_stmt.selected_columns}
    forbidden_id_columns = {
        "id",
        "observation_id",
        "resource_id",
        "prepared_sample_id",
        "field_sample_id",
        "experiment_id",
        "raw_data_id",
    }
    leaked = exposed_columns & forbidden_id_columns
    assert not leaked, (
        f"Surrogate database ID column(s) {sorted(leaked)} exposed in {view_name}"
    )


@pytest.mark.parametrize("view_name,view_stmt", list(ALL_PUBLIC_VIEWS.items()))
def test_privacy_and_scope_redaction_in_compiled_sql(view_name, view_stmt):
    """Verify no street/coordinate/contact/note columns or Stage 2 tables leak into SQL."""
    sql = compile_pg(view_stmt).lower()

    forbidden_tokens = [
        "address_line1",
        "address_line2",
        "location_address.city",
        "location_address.zip",
        "location_address.lat",
        "location_address.lon",
        ".note",
        "collector_id",
        "preparer_id",
        "analyst_id",
        "xrf_record",
        "calorimetry_record",
        "ultimate_record",
        "xrd_record",
        "ftnir_record",
        "fermentation_record",
        "gasification_record",
        "pretreatment_record",
    ]
    for token in forbidden_tokens:
        assert token not in sql, f"Forbidden token {token!r} found in {view_name} SQL"


def test_biocirv_public_view_columns_match_stage1_contract():
    """Verify each view exposes the exact minimal Stage 1 column list in order."""
    assert [c.key for c in mv_analytical_summary.selected_columns] == [
        "resource_name",
        "analysis_type",
        "parameter_name",
        "unit_name",
        "mean_value",
        "std_dev",
        "min_value",
        "max_value",
        "observation_count",
        "prepared_sample_count",
        "field_sample_count",
        "provider_count",
    ]
    assert [c.key for c in mv_resources.selected_columns] == [
        "resource_name",
        "description",
        "resource_class",
        "primary_ag_product",
        "field_sample_count",
        "prepared_sample_count",
        "provider_count",
        "observation_count",
        "has_proximate",
        "has_compositional",
        "has_icp",
    ]


def test_migration_0029_is_scoped_exclusively_to_biocirv_public():
    """Verify migration 0029 does not drop or recreate pre-existing data_portal/ca_biositing views."""
    repo_root = Path(__file__).resolve().parents[4]
    migration_path = (
        repo_root
        / "alembic"
        / "versions"
        / "0029_create_biocirv_public_schema_and_views.py"
    )
    content = migration_path.read_text(encoding="utf-8")

    unrelated_views = [
        "mv_biomass_search",
        "mv_biomass_composition",
        "mv_biomass_volume_estimate",
        "mv_biomass_availability",
        "mv_biomass_sample_stats",
        "mv_biomass_fermentation",
        "mv_biomass_gasification",
        "mv_biomass_pricing",
        "mv_biomass_end_uses",
        "mv_usda_county_production",
        "analysis_data_view",
        "analysis_average_view",
        "usda_census_view",
    ]
    for view_name in unrelated_views:
        assert view_name not in content, (
            f"Migration 0029 must not touch unrelated view {view_name}"
        )
    assert "CREATE SCHEMA IF NOT EXISTS biocirv_public" in content
    assert "DROP SCHEMA IF EXISTS biocirv_public" in content


@pytest.fixture(name="biocirv_engine")
def biocirv_engine_fixture():
    """Create an in-memory SQLite engine with the tables required for biocirv_public views."""
    engine = create_engine("sqlite:///:memory:")
    register_sqlite_udfs(engine)

    tables = [
        Contact.__table__,
        Unit.__table__,
        DimensionType.__table__,
        Parameter.__table__,
        MethodAbbrev.__table__,
        MethodCategory.__table__,
        MethodStandard.__table__,
        Method.__table__,
        Place.__table__,
        LocationAddress.__table__,
        Experiment.__table__,
        Provider.__table__,
        PrimaryAgProduct.__table__,
        ResourceClass.__table__,
        ResourceSubclass.__table__,
        Resource.__table__,
        AgTreatment.__table__,
        ProcessingMethod.__table__,
        HarvestMethod.__table__,
        CollectionMethod.__table__,
        FieldStorageMethod.__table__,
        FieldSample.__table__,
        FieldSampleCondition.__table__,
        PreparationMethodAbbreviation.__table__,
        PreparationMethod.__table__,
        PreparedSample.__table__,
        ProximateRecord.__table__,
        CompositionalRecord.__table__,
        XrfRecord.__table__,
        IcpRecord.__table__,
        CalorimetryRecord.__table__,
        UltimateRecord.__table__,
        Observation.__table__,
    ]
    with engine.begin() as conn:
        for table in tables:
            table.create(conn, checkfirst=True)

    return engine


def test_functional_execution_and_qc_governance(biocirv_engine):
    """Execute all 5 views against seeded SQLite data and verify QC, fan-out, and aggregation."""
    with Session(biocirv_engine) as session:
        # 1. Lookup tables
        u_pct = Unit(id=1, name="%")
        u_mjk = Unit(id=2, name="MJ/kg")
        u_ppm = Unit(id=3, name="ppm")
        u_days = Unit(id=4, name="days")
        session.add_all([u_pct, u_mjk, u_ppm, u_days])

        p_moisture = Parameter(id=1, name="moisture", standard_unit_id=1)
        p_ash = Parameter(id=2, name="ash solids", standard_unit_id=1)
        p_vs = Parameter(id=8, name="volatile solids", standard_unit_id=1)
        p_glucan = Parameter(id=3, name="glucan", standard_unit_id=1)
        p_xylan = Parameter(id=9, name="xylan", standard_unit_id=1)
        p_lignin = Parameter(id=10, name="lignin", standard_unit_id=1)
        p_hhv = Parameter(id=4, name="higher_heating_value", standard_unit_id=2)
        p_ca = Parameter(id=5, name="calcium", standard_unit_id=3)
        p_fe = Parameter(id=6, name="iron", standard_unit_id=3)
        p_carbon = Parameter(id=7, name="carbon", standard_unit_id=1)
        session.add_all(
            [
                p_moisture,
                p_ash,
                p_vs,
                p_glucan,
                p_xylan,
                p_lignin,
                p_hhv,
                p_ca,
                p_fe,
                p_carbon,
            ]
        )

        m_abbr = MethodAbbrev(id=1, name="NREL-TP")
        m_cat = MethodCategory(id=1, name="Proximate")
        m_std = MethodStandard(id=1, name="ASTM E1755")
        method = Method(
            id=1,
            name="NREL Proximate",
            method_abbrev_id=1,
            method_category_id=1,
            method_standard_id=1,
        )
        session.add_all([m_abbr, m_cat, m_std, method])

        place_sj = Place(
            geoid="06077",
            state_name="California",
            state_fips="06",
            county_name="San Joaquin",
            county_fips="077",
        )
        loc_sj = LocationAddress(
            id=1,
            geography_id="06077",
            address_line1="123 Secret Farm Rd",
            city="Stockton",
            zip="95202",
            lat=37.9577,
            lon=-121.2908,
        )
        session.add_all([place_sj, loc_sj])

        prov_valid = Provider(id=1, codename="PROVIDER_ALPHA")
        prov_jaguar = Provider(id=2, codename="Jaguar")
        session.add_all([prov_valid, prov_jaguar])

        rc = ResourceClass(id=1, name="Agricultural Byproduct")
        rsc = ResourceSubclass(id=1, name="Nut Shell/Hull")
        pag = PrimaryAgProduct(id=1, name="Almonds")
        res_almond = Resource(
            id=1,
            name="almond hulls",
            resource_code="ALM-HULL",
            description="Almond hulls",
            resource_class_id=1,
            resource_subclass_id=1,
            primary_ag_product_id=1,
        )
        res_sargassum = Resource(id=2, name="sargassum", resource_code="SARG")
        session.add_all([rc, rsc, pag, res_almond, res_sargassum])

        ag1 = AgTreatment(id=1, name="organic")
        ag2 = AgTreatment(id=2, name="irrigated")
        pm1 = ProcessingMethod(id=1, name="hulled")
        pm2 = ProcessingMethod(id=2, name="screened")
        hm = HarvestMethod(id=1, name="shaker")
        cm = CollectionMethod(id=1, name="hand_grab")
        fsm = FieldStorageMethod(id=1, name="covered_pile")
        session.add_all([ag1, ag2, pm1, pm2, hm, cm, fsm])

        fs_valid = FieldSample(
            id=10,
            name="FS-ALM-001",
            resource_id=1,
            provider_id=1,
            sampling_location_id=1,
            harvest_method_id=1,
            collection_method_id=1,
            field_storage_method_id=1,
            field_storage_duration_value=14,
            field_storage_duration_unit_id=4,
            note="Sensitive grower note",
        )
        fs_jaguar = FieldSample(
            id=11,
            name="FS-JAG-001",
            resource_id=1,
            provider_id=2,
            sampling_location_id=1,
        )
        session.add_all([fs_valid, fs_jaguar])

        # Multiple FieldSampleCondition rows for fs_valid (tests fan-out prevention)
        fsc1 = FieldSampleCondition(
            id=1, field_sample_id=10, ag_treatment_id=1, processing_method_id=1
        )
        fsc2 = FieldSampleCondition(
            id=2, field_sample_id=10, ag_treatment_id=2, processing_method_id=2
        )
        fsc3_dup = FieldSampleCondition(
            id=3, field_sample_id=10, ag_treatment_id=1, processing_method_id=1
        )
        session.add_all([fsc1, fsc2, fsc3_dup])

        pma = PreparationMethodAbbreviation(id=1, name="MILL-2MM")
        prep_method = PreparationMethod(
            id=1,
            name="Knife Mill 2mm",
            prep_method_abbrev_id=1,
            prep_temp_c=45,
            drying_step=True,
        )
        ps_valid = PreparedSample(
            id=100,
            name="PS-ALM-001",
            field_sample_id=10,
            prep_method_id=1,
            note="Sensitive prep note",
        )
        ps_jaguar = PreparedSample(
            id=101,
            name="PS-JAG-001",
            field_sample_id=11,
            prep_method_id=1,
        )
        session.add_all([pma, prep_method, ps_valid, ps_jaguar])

        exp1 = Experiment(id=1, name="EXP-001")
        exp_bad_sum = Experiment(id=2, name="EXP-BAD-SUM")
        session.add_all([exp1, exp_bad_sum])

        # Passing Proximate replicates with experiment_id = NULL (tests coalesce(-1) join!)
        prox_rep1 = ProximateRecord(
            id=1,
            record_id="PROX-REP-1",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=None,
            technical_replicate_no=1,
            technical_replicate_total=2,
            qc_pass="pass",
        )
        prox_rep2 = ProximateRecord(
            id=2,
            record_id="PROX-REP-2",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=None,
            technical_replicate_no=2,
            technical_replicate_total=2,
            qc_pass="pass",
        )
        # Passing Compositional record with experiment_id = 1
        comp_rep1 = CompositionalRecord(
            id=1,
            record_id="COMP-REP-1",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            technical_replicate_no=1,
            technical_replicate_total=1,
            qc_pass="pass",
        )
        # Passing Calorimetry record
        cal_rep1 = CalorimetryRecord(
            id=1,
            record_id="CAL-REP-1",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            technical_replicate_no=1,
            technical_replicate_total=1,
            qc_pass="pass",
        )
        # Passing ICP record
        icp_rep1 = IcpRecord(
            id=1,
            record_id="ICP-REP-1",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            technical_replicate_no=1,
            technical_replicate_total=1,
            qc_pass="pass",
        )
        # Failing QC record (should be excluded)
        prox_fail = ProximateRecord(
            id=3,
            record_id="PROX-FAIL",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            qc_pass="fail",
        )
        # Unreviewed NULL qc_pass record (should be excluded — Blocking Bug #2)
        prox_null_qc = ProximateRecord(
            id=7,
            record_id="PROX-NULL-QC",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            qc_pass=None,
        )
        # Jaguar provider record (should be excluded)
        prox_jaguar = ProximateRecord(
            id=4,
            record_id="PROX-JAGUAR",
            resource_id=1,
            prepared_sample_id=101,
            method_id=1,
            experiment_id=1,
            qc_pass="pass",
        )
        # Sargassum resource record (should be excluded)
        prox_sargassum = ProximateRecord(
            id=5,
            record_id="PROX-SARGASSUM",
            resource_id=2,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            qc_pass="pass",
        )
        # Bad sum experiment (> 105% average sum -> should be excluded by sum constraint)
        prox_bad_sum = ProximateRecord(
            id=6,
            record_id="PROX-BAD-SUM",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=2,
            qc_pass="pass",
        )
        # Stage 1 CompositionalRecord with colliding record_id "PROX-REP-1" and qc_pass="fail"
        # Verifies that compound join on (record_id, record_type) prevents cross-type collision
        comp_colliding = CompositionalRecord(
            id=2,
            record_id="PROX-REP-1",
            resource_id=2,
            prepared_sample_id=101,
            method_id=1,
            experiment_id=1,
            qc_pass="fail",
        )
        # Deferred Stage 2 XrfRecord with colliding record_id "PROX-REP-1" and qc_pass="fail"
        xrf_colliding = XrfRecord(
            id=1,
            record_id="PROX-REP-1",
            resource_id=2,
            prepared_sample_id=101,
            method_id=1,
            experiment_id=1,
            qc_pass="fail",
        )
        # Stage 2 UltimateRecord with colliding record_id "PROX-REP-1"
        ult_colliding = UltimateRecord(
            id=1,
            record_id="PROX-REP-1",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            qc_pass="pass",
        )
        session.add_all(
            [
                prox_rep1,
                prox_rep2,
                comp_rep1,
                cal_rep1,
                icp_rep1,
                prox_fail,
                prox_null_qc,
                prox_jaguar,
                prox_sargassum,
                prox_bad_sum,
                comp_colliding,
                xrf_colliding,
                ult_colliding,
            ]
        )

        # Observations:
        # 1-2: Moisture replicate 1 (8.0%) and replicate 2 (10.0%) -> mean=9.0, std_dev=sqrt(2)
        # 3: Ash solids replicate 1 (5.0%)
        # 16: Volatile solids replicate 1 (86.0%) -> proximate_sum = 9.0 + 5.0 + 86.0 = 100.0 (in [95, 105])
        # 4: Glucan compositional (32.5%)
        # 17: Xylan compositional (15.0%)
        # 18: Lignin compositional (20.0%) -> compositional_sum = 67.5 (in [40, 105])
        # 5: HHV calorimetry (18.4 MJ/kg)
        # 6: Calcium ICP (12500.0 ppm)
        # Excluded observations:
        # 9: Out-of-bounds ICP (> 500,000 ppm) on icp_rep1
        # 10: Observation on prox_fail
        # 11: Observation on prox_jaguar
        # 12: Observation on prox_sargassum
        # 13-14: Observations on prox_bad_sum (60% moisture + 55% ash = 115% > 105%)
        # 15: Observation on UltimateRecord (record_type="ultimate_record", record_id="PROX-REP-1")
        session.add_all(
            [
                Observation(
                    id=1,
                    record_id="PROX-REP-1",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=8.0,
                    unit_id=1,
                ),
                Observation(
                    id=2,
                    record_id="PROX-REP-2",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=10.0,
                    unit_id=1,
                ),
                Observation(
                    id=3,
                    record_id="PROX-REP-1",
                    record_type="proximate_record",
                    parameter_id=2,
                    value=5.0,
                    unit_id=1,
                ),
                Observation(
                    id=16,
                    record_id="PROX-REP-1",
                    record_type="proximate_record",
                    parameter_id=8,
                    value=86.0,
                    unit_id=1,
                ),
                Observation(
                    id=4,
                    record_id="COMP-REP-1",
                    record_type="compositional_record",
                    parameter_id=3,
                    value=32.5,
                    unit_id=1,
                ),
                Observation(
                    id=17,
                    record_id="COMP-REP-1",
                    record_type="compositional_record",
                    parameter_id=9,
                    value=15.0,
                    unit_id=1,
                ),
                Observation(
                    id=18,
                    record_id="COMP-REP-1",
                    record_type="compositional_record",
                    parameter_id=10,
                    value=20.0,
                    unit_id=1,
                ),
                Observation(
                    id=5,
                    record_id="CAL-REP-1",
                    record_type="calorimetry_record",
                    parameter_id=4,
                    value=18.4,
                    unit_id=2,
                ),
                Observation(
                    id=6,
                    record_id="ICP-REP-1",
                    record_type="icp_record",
                    parameter_id=5,
                    value=12500.0,
                    unit_id=3,
                ),
                Observation(
                    id=9,
                    record_id="ICP-REP-1",
                    record_type="icp_record",
                    parameter_id=6,
                    value=600000.0,
                    unit_id=3,
                ),
                Observation(
                    id=10,
                    record_id="PROX-FAIL",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=9.0,
                    unit_id=1,
                ),
                Observation(
                    id=11,
                    record_id="PROX-JAGUAR",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=9.0,
                    unit_id=1,
                ),
                Observation(
                    id=12,
                    record_id="PROX-SARGASSUM",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=9.0,
                    unit_id=1,
                ),
                Observation(
                    id=13,
                    record_id="PROX-BAD-SUM",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=60.0,
                    unit_id=1,
                ),
                Observation(
                    id=14,
                    record_id="PROX-BAD-SUM",
                    record_type="proximate_record",
                    parameter_id=2,
                    value=55.0,
                    unit_id=1,
                ),
                Observation(
                    id=15,
                    record_id="PROX-REP-1",
                    record_type="ultimate_record",
                    parameter_id=7,
                    value=45.0,
                    unit_id=1,
                ),
                Observation(
                    id=19,
                    record_id="PROX-NULL-QC",
                    record_type="proximate_record",
                    parameter_id=1,
                    value=9.5,
                    unit_id=1,
                ),
            ]
        )
        session.commit()

        # --- Assert View 1: mv_resources (COUNT(DISTINCT ...)) ---
        res_rows = session.execute(mv_resources).mappings().all()
        assert len(res_rows) == 1
        r_row = res_rows[0]
        assert r_row["resource_name"] == "almond hulls"
        assert r_row["field_sample_count"] == 1
        assert r_row["prepared_sample_count"] == 1
        assert r_row["provider_count"] == 1
        assert r_row["observation_count"] == 8
        assert r_row["has_proximate"] is True
        assert r_row["has_compositional"] is True
        assert r_row["has_icp"] is True
        assert "has_xrf" not in r_row
        assert "has_calorimetry" not in r_row

        # --- Assert View 2: mv_analytical_summary ---
        as_rows = session.execute(mv_analytical_summary).mappings().all()
        as_by_param = {r["parameter_name"]: r for r in as_rows}
        assert set(as_by_param.keys()) == {
            "moisture",
            "ash solids",
            "volatile solids",
            "glucan",
            "xylan",
            "lignin",
            "calcium",
        }
        assert float(as_by_param["moisture"]["mean_value"]) == pytest.approx(9.0)
        assert float(as_by_param["moisture"]["std_dev"]) == pytest.approx(math.sqrt(2.0))
        assert float(as_by_param["moisture"]["min_value"]) == pytest.approx(8.0)
        assert float(as_by_param["moisture"]["max_value"]) == pytest.approx(10.0)
        assert as_by_param["moisture"]["observation_count"] == 2
        assert as_by_param["moisture"]["prepared_sample_count"] == 1
        assert as_by_param["moisture"]["field_sample_count"] == 1
        assert as_by_param["moisture"]["provider_count"] == 1

        # --- Assert ETL Load Date Cutoff (MAX_ETL_LOAD_DATE = 2026-12-31) ---
        prox_on_cutoff = ProximateRecord(
            id=98,
            record_id="PROX-ON-CUTOFF",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=None,
            technical_replicate_no=3,
            qc_pass="pass",
            created_at=datetime(2026, 12, 31, 12, 0, 0),
        )
        obs_on_cutoff = Observation(
            id=98,
            record_id="PROX-ON-CUTOFF",
            record_type="proximate_record",
            parameter_id=1,
            value=9.0,
            unit_id=1,
        )
        prox_future = ProximateRecord(
            id=99,
            record_id="PROX-FUTURE",
            resource_id=1,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=None,
            technical_replicate_no=4,
            qc_pass="pass",
            created_at=datetime(2027, 1, 1, 12, 0, 0),
        )
        obs_future = Observation(
            id=99,
            record_id="PROX-FUTURE",
            record_type="proximate_record",
            parameter_id=1,
            value=11.0,
            unit_id=1,
        )
        session.add_all([prox_on_cutoff, obs_on_cutoff, prox_future, obs_future])
        session.commit()

        as_after_future = {
            r["parameter_name"]: r
            for r in session.execute(mv_analytical_summary).mappings().all()
        }
        assert as_after_future["moisture"]["observation_count"] == 3

        # --- Assert Duplicate Case/Whitespace Resource Normalization & Non-Frankenstein Metadata ---
        rc_secondary = ResourceClass(id=2, name="ZZZ Secondary Class")
        pag_walnut = PrimaryAgProduct(id=2, name="Walnuts")
        pag_secondary = PrimaryAgProduct(id=3, name="AAA Secondary Product")
        res_walnut_canonical = Resource(
            id=20,
            name=" Walnut Shells ",
            resource_code="WAL-01",
            description="Primary canonical walnut description",
            resource_class_id=1,
            primary_ag_product_id=2,
        )
        res_walnut_dup = Resource(
            id=21,
            name="walnut shells",
            resource_code="WAL-02",
            description="AAA Secondary description that would win independent MIN()",
            resource_class_id=2,
            primary_ag_product_id=3,
        )
        icp_walnut_1 = IcpRecord(
            id=20,
            record_id="ICP-WAL-1",
            resource_id=20,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            technical_replicate_no=1,
            qc_pass="pass",
        )
        icp_walnut_2 = IcpRecord(
            id=21,
            record_id="ICP-WAL-2",
            resource_id=21,
            prepared_sample_id=100,
            method_id=1,
            experiment_id=1,
            technical_replicate_no=2,
            qc_pass="pass",
        )
        obs_walnut_1 = Observation(
            id=120,
            record_id="ICP-WAL-1",
            record_type="icp_record",
            parameter_id=5,
            value=1000.0,
            unit_id=3,
        )
        obs_walnut_2 = Observation(
            id=121,
            record_id="ICP-WAL-2",
            record_type="icp_record",
            parameter_id=5,
            value=2000.0,
            unit_id=3,
        )
        session.add_all(
            [
                rc_secondary,
                pag_walnut,
                pag_secondary,
                res_walnut_canonical,
                res_walnut_dup,
                icp_walnut_1,
                icp_walnut_2,
                obs_walnut_1,
                obs_walnut_2,
            ]
        )
        session.commit()

        res_by_name = {
            r["resource_name"]: r
            for r in session.execute(mv_resources).mappings().all()
        }
        assert set(res_by_name.keys()) == {"almond hulls", "walnut shells"}
        walnut_meta = res_by_name["walnut shells"]
        assert walnut_meta["description"] == "Primary canonical walnut description"
        assert walnut_meta["resource_class"] == "Agricultural Byproduct"
        assert walnut_meta["primary_ag_product"] == "Walnuts"
        assert walnut_meta["observation_count"] == 2

        walnut_summaries = [
            r
            for r in session.execute(mv_analytical_summary).mappings().all()
            if "walnut" in r["resource_name"].lower()
        ]
        assert len(walnut_summaries) == 1
        assert walnut_summaries[0]["resource_name"] == "walnut shells"
        assert walnut_summaries[0]["observation_count"] == 2
        assert float(walnut_summaries[0]["mean_value"]) == pytest.approx(1500.0)


def test_refresh_all_views_warns_on_zero_rows_when_log_summary_is_false(
    capsys: pytest.CaptureFixture[str],
):
    """Verify refresh_all_views() emits the 0-row drop warning even when log_summary=False."""
    from ca_biositing.datamodels.views import refresh_all_views

    counts = {
        "biocirv_public.mv_resources": [36, 0],
        "biocirv_public.mv_analytical_summary": [451, 451],
    }

    class _FakeResult:
        def __init__(self, scalar_val=None, scalars_list=None):
            self._scalar_val = scalar_val
            self._scalars_list = scalars_list or []

        def scalar(self):
            return self._scalar_val

        def scalars(self):
            return self

        def all(self):
            return self._scalars_list

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, stmt):
            sql = str(stmt)
            if "FROM pg_matviews" in sql:
                return _FakeResult(scalars_list=[])
            for table_key, seq in counts.items():
                if f"SELECT COUNT(*) FROM {table_key}" in sql:
                    return _FakeResult(scalar_val=seq.pop(0))
            return _FakeResult(scalar_val=10)

        def commit(self):
            pass

    class _FakeEngine:
        def connect(self):
            return _FakeConn()

    # Call with default log_summary=False (matches production ETL callers)
    refresh_all_views(_FakeEngine())
    captured = capsys.readouterr().out
    assert (
        "[WARNING] biocirv_public.mv_resources dropped from 36 to 0 rows"
        in captured
    )
    assert "mv_analytical_summary dropped" not in captured


def test_biocirv_public_restricted_to_full_portal_resources(biocirv_engine):
    """Verify biocirv_public only includes resources in its Stage 1 allowlist."""
    with Session(biocirv_engine) as session:
        u_pct = Unit(id=1, name="%")
        p_moisture = Parameter(id=1, name="moisture", standard_unit_id=1)
        rc = ResourceClass(id=1, name="Agricultural Byproduct")
        pag = PrimaryAgProduct(id=1, name="Almonds")
        res_full = Resource(
            id=1,
            name="Almond Shells",
            resource_class_id=1,
            primary_ag_product_id=1,
        )
        res_no_profile = Resource(
            id=2,
            name="Rice Straw",
            resource_class_id=1,
            primary_ag_product_id=1,
        )
        prov = Provider(id=1, codename="PROVIDER_ALPHA")
        fs_full = FieldSample(id=1, name="FS-FULL", resource_id=1, provider_id=1)
        fs_no_profile = FieldSample(id=2, name="FS-NO-PROF", resource_id=2, provider_id=1)
        ps_full = PreparedSample(id=1, name="PS-FULL", field_sample_id=1)
        ps_no_profile = PreparedSample(id=2, name="PS-NO-PROF", field_sample_id=2)
        prox_full = ProximateRecord(
            id=1,
            record_id="PROX-FULL",
            resource_id=1,
            prepared_sample_id=1,
            qc_pass="pass",
            created_at=datetime(2026, 6, 1),
        )
        prox_no_profile = ProximateRecord(
            id=2,
            record_id="PROX-NO-PROF",
            resource_id=2,
            prepared_sample_id=2,
            qc_pass="pass",
            created_at=datetime(2026, 6, 1),
        )
        obs_full = Observation(
            id=1,
            record_id="PROX-FULL",
            record_type="proximate_record",
            parameter_id=1,
            value=2.0,
            unit_id=1,
        )
        obs_no_profile = Observation(
            id=2,
            record_id="PROX-NO-PROF",
            record_type="proximate_record",
            parameter_id=1,
            value=2.0,
            unit_id=1,
        )
        session.add_all(
            [
                u_pct,
                p_moisture,
                rc,
                pag,
                res_full,
                res_no_profile,
                prov,
                fs_full,
                fs_no_profile,
                ps_full,
                ps_no_profile,
                prox_full,
                prox_no_profile,
                obs_full,
                obs_no_profile,
            ]
        )
        session.commit()

        res_rows = session.execute(mv_resources).mappings().all()
        assert [r["resource_name"] for r in res_rows] == ["almond shells"]

        summary_rows = session.execute(mv_analytical_summary).mappings().all()
        assert {r["resource_name"] for r in summary_rows} == {"almond shells"}

        param_rows = session.execute(mv_parameters).mappings().all()
        assert len(param_rows) == 1
        assert param_rows[0]["resource_count"] == 1
        assert param_rows[0]["observation_count"] == 1


def test_mv_parameters_curated_descriptions_and_fallback(biocirv_engine):
    """Verify curated parameter definitions take precedence and fall back to Parameter.description."""
    with Session(biocirv_engine) as session:
        u_pct = Unit(id=1, name="%")
        u_ppm = Unit(id=2, name="ppm")
        session.add_all([u_pct, u_ppm])

        params = [
            Parameter(
                id=1,
                name="moisture",
                standard_unit_id=1,
                description="DB moisture text that curated text should override",
            ),
            Parameter(id=2, name="total solids", standard_unit_id=1),
            Parameter(id=3, name="ash", standard_unit_id=1),
            Parameter(id=4, name="volatile solids", standard_unit_id=1),
            Parameter(id=5, name="glucose", standard_unit_id=1),
            Parameter(id=6, name="glucan", standard_unit_id=1),
            Parameter(id=7, name="xylose", standard_unit_id=1),
            Parameter(id=8, name="xylan", standard_unit_id=1),
            Parameter(id=9, name="lignin+", standard_unit_id=1),
            Parameter(
                id=10,
                name="extractives",
                standard_unit_id=1,
                description="Solvent-extractable non-structural components.",
            ),
            Parameter(id=11, name="calcium", standard_unit_id=2),
        ]
        session.add_all(params)

        res = Resource(id=1, name="Walnut Shells")
        prov = Provider(id=1, codename="PROVIDER_ALPHA")
        fs = FieldSample(id=1, name="FS-1", resource_id=1, provider_id=1)
        ps = PreparedSample(id=1, name="PS-1", field_sample_id=1)
        prox = ProximateRecord(
            id=1,
            record_id="PROX-1",
            resource_id=1,
            prepared_sample_id=1,
            qc_pass="pass",
            created_at=datetime(2026, 6, 1),
        )
        comp = CompositionalRecord(
            id=1,
            record_id="COMP-1",
            resource_id=1,
            prepared_sample_id=1,
            qc_pass="pass",
            created_at=datetime(2026, 6, 1),
        )
        icp = IcpRecord(
            id=1,
            record_id="ICP-1",
            resource_id=1,
            prepared_sample_id=1,
            qc_pass="pass",
            created_at=datetime(2026, 6, 1),
        )
        session.add_all([res, prov, fs, ps, prox, comp, icp])

        obs = [
            # Proximate (moisture 10 + ash 5 + volatile solids 85 = 100, within 95-105;
            # total solids 90 is excluded from proximate_sum)
            Observation(id=1, record_id="PROX-1", record_type="proximate_record", parameter_id=1, value=10.0, unit_id=1),
            Observation(id=2, record_id="PROX-1", record_type="proximate_record", parameter_id=2, value=90.0, unit_id=1),
            Observation(id=3, record_id="PROX-1", record_type="proximate_record", parameter_id=3, value=5.0, unit_id=1),
            Observation(id=4, record_id="PROX-1", record_type="proximate_record", parameter_id=4, value=85.0, unit_id=1),
            # Compositional (glucan 40 + xylan 20 + lignin+ 25 = 85, within 40-105)
            Observation(id=5, record_id="COMP-1", record_type="compositional_record", parameter_id=5, value=44.0, unit_id=1),
            Observation(id=6, record_id="COMP-1", record_type="compositional_record", parameter_id=6, value=40.0, unit_id=1),
            Observation(id=7, record_id="COMP-1", record_type="compositional_record", parameter_id=7, value=22.0, unit_id=1),
            Observation(id=8, record_id="COMP-1", record_type="compositional_record", parameter_id=8, value=20.0, unit_id=1),
            Observation(id=9, record_id="COMP-1", record_type="compositional_record", parameter_id=9, value=25.0, unit_id=1),
            Observation(id=10, record_id="COMP-1", record_type="compositional_record", parameter_id=10, value=3.0, unit_id=1),
            # ICP-OES (ppm <= 500000)
            Observation(id=11, record_id="ICP-1", record_type="icp_record", parameter_id=11, value=1500.0, unit_id=2),
        ]
        session.add_all(obs)
        session.commit()

        rows = session.execute(mv_parameters).mappings().all()
        by_key = {(r["analysis_type"], r["parameter_name"]): r for r in rows}

        # Curated text takes precedence over Parameter.description
        assert (
            by_key[("proximate", "moisture")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["moisture"]
        )
        assert by_key[("proximate", "moisture")]["analysis_label"] == "Proximate"
        assert (
            by_key[("proximate", "total solids")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["total solids"]
        )
        assert (
            by_key[("proximate", "ash")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["ash"]
        )
        assert (
            by_key[("proximate", "volatile solids")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["volatile solids"]
        )
        assert (
            by_key[("compositional", "glucose")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["glucose"]
        )
        assert by_key[("compositional", "glucose")]["analysis_label"] == "Compositional"
        assert (
            by_key[("compositional", "glucan")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["glucan"]
        )
        assert (
            by_key[("compositional", "xylose")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["xylose"]
        )
        assert (
            by_key[("compositional", "xylan")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["xylan"]
        )
        # lignin+ is coalesced to 'lignin' everywhere; 'lignin+' must no longer appear
        assert ("compositional", "lignin+") not in by_key
        assert (
            by_key[("compositional", "lignin")]["parameter_description"]
            == CURATED_PARAMETER_DESCRIPTIONS["lignin"]
        )
        # Fallback to Parameter.description for uncurated parameter
        assert (
            by_key[("compositional", "extractives")]["parameter_description"]
            == "Solvent-extractable non-structural components."
        )
        # ICP-OES element gets curated ICP-OES description
        assert (
            by_key[("icp", "calcium")]["parameter_description"]
            == CURATED_ICP_ELEMENTS_DESCRIPTION
        )
        assert by_key[("icp", "calcium")]["analysis_label"] == "ICP-OES"


def test_migration_0031_is_scoped_exclusively_to_biocirv_public():
    """Verify migration 0031 updates only biocirv_public views and adds mv_parameters."""
    repo_root = Path(__file__).resolve().parents[4]
    migration_path = (
        repo_root
        / "alembic"
        / "versions"
        / "0031_filter_biocirv_public_to_full_profile_resources_and_add_mv_parameters.py"
    )
    content = migration_path.read_text(encoding="utf-8")

    assert "CREATE MATERIALIZED VIEW biocirv_public.mv_parameters AS" in content
    assert "idx_mv_biocirv_parameters_key" in content
    expected_stage1_resources = (
        "almond shells",
        "almond hulls",
        "almond branches",
        "grape pomace",
        "grape stem",
        "walnut shells",
        "walnut tree sticks",
    )
    for resource_name in expected_stage1_resources:
        assert f"'{resource_name}'" in content
    assert "mv_biomass_search" not in content
    assert "analysis_data_view" not in content


def test_icp27kh_excluded_and_rsd_trace_floor_and_singletons_and_zero_mean(biocirv_engine):
    """End-to-end SQLite test for icp27kh exclusion, singletons, zero-mean safety, and ICP 100 ppm floor."""
    from decimal import Decimal

    with Session(biocirv_engine) as session:
        res = Resource(id=1, name="almond shells")
        fs = FieldSample(id=1, name="fs-1", resource_id=1)
        ps = PreparedSample(id=1, name="ps-1", field_sample_id=1)
        exp_keep = Experiment(id=1, name="icp03md")
        exp_drop = Experiment(id=2, name="icp27kh")
        u_ppm = Unit(id=1, name="ppm")
        p_ca = Parameter(id=1, name="calcium")
        p_fe = Parameter(id=2, name="iron")
        p_cu = Parameter(id=3, name="copper")
        p_zn = Parameter(id=4, name="zinc")
        p_mn = Parameter(id=5, name="manganese")
        p_al = Parameter(id=6, name="aluminum")
        session.add_all([res, fs, ps, exp_keep, exp_drop, u_ppm, p_ca, p_fe, p_cu, p_zn, p_mn, p_al])

        now = datetime(2026, 6, 1, 12, 0, 0)
        # 1. icp27kh (excluded experiment) -> must be dropped even though qc_pass='pass' & RSD=0%
        session.add_all([
            IcpRecord(record_id="icp-drop-1", resource_id=1, prepared_sample_id=1, experiment_id=2, qc_pass="pass", created_at=now),
            Observation(record_id="icp-drop-1", record_type="icp analysis", parameter_id=6, value=Decimal("250.0"), unit_id=1),
        ])
        # 2. Singleton (n=1) -> must be retained (no 3-valued NULL drop)
        session.add_all([
            IcpRecord(record_id="icp-single-1", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="icp-single-1", record_type="icp analysis", parameter_id=1, value=Decimal("500.0"), unit_id=1),
        ])
        # 3. Zero-mean replicates ([0.0, 0.0]) -> must be retained without division-by-zero
        session.add_all([
            IcpRecord(record_id="icp-zero-1", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            IcpRecord(record_id="icp-zero-2", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="icp-zero-1", record_type="icp analysis", parameter_id=2, value=Decimal("0.0"), unit_id=1),
            Observation(record_id="icp-zero-2", record_type="icp analysis", parameter_id=2, value=Decimal("0.0"), unit_id=1),
        ])
        # 4. Trace ICP with RSD > 20% and mean < 100 ppm ([10, 50], mean=30, RSD=94.3%) -> RETAINED
        session.add_all([
            IcpRecord(record_id="icp-trace-1", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            IcpRecord(record_id="icp-trace-2", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="icp-trace-1", record_type="icp analysis", parameter_id=3, value=Decimal("10.0"), unit_id=1),
            Observation(record_id="icp-trace-2", record_type="icp analysis", parameter_id=3, value=Decimal("50.0"), unit_id=1),
        ])
        # 5. Non-trace ICP with RSD > 20% and mean >= 100 ppm ([100, 300], mean=200, RSD=70.7%) -> EXCLUDED
        session.add_all([
            IcpRecord(record_id="icp-highrsd-1", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            IcpRecord(record_id="icp-highrsd-2", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="icp-highrsd-1", record_type="icp analysis", parameter_id=4, value=Decimal("100.0"), unit_id=1),
            Observation(record_id="icp-highrsd-2", record_type="icp analysis", parameter_id=4, value=Decimal("300.0"), unit_id=1),
        ])
        # 6. Non-trace ICP with RSD <= 20% ([190, 210], mean=200, RSD=7.1%) -> RETAINED
        session.add_all([
            IcpRecord(record_id="icp-ok-1", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            IcpRecord(record_id="icp-ok-2", resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="icp-ok-1", record_type="icp analysis", parameter_id=5, value=Decimal("190.0"), unit_id=1),
            Observation(record_id="icp-ok-2", record_type="icp analysis", parameter_id=5, value=Decimal("210.0"), unit_id=1),
        ])
        session.commit()

        rows = session.execute(mv_analytical_summary).mappings().all()
        params_present = {r["parameter_name"] for r in rows}

        assert "aluminum" not in params_present  # icp27kh excluded
        assert "zinc" not in params_present  # mean=200 ppm, RSD=70.7% excluded
        assert params_present == {"calcium", "iron", "copper", "manganese"}


def test_proximate_and_compositional_linked_parameter_rsd_cascades(biocirv_engine):
    """Verify proximate furnace vs moisture root cascade, compositional glucan/xylan pair cascade, and lignin+ coalescing."""
    from decimal import Decimal

    with Session(biocirv_engine) as session:
        res_a = Resource(id=1, name="almond shells")
        res_b = Resource(id=2, name="walnut shells")
        fs_a = FieldSample(id=1, name="fs-a", resource_id=1)
        fs_b = FieldSample(id=2, name="fs-b", resource_id=2)
        ps_a = PreparedSample(id=1, name="ps-a", field_sample_id=1)
        ps_b = PreparedSample(id=2, name="ps-b", field_sample_id=2)
        exp1 = Experiment(id=1, name="prox01")
        exp2 = Experiment(id=2, name="prox02")
        exp3 = Experiment(id=3, name="cmp01")
        u_pct = Unit(id=1, name="%")
        params = {
            "moisture": Parameter(id=1, name="moisture"),
            "total solids": Parameter(id=2, name="total solids"),
            "ash": Parameter(id=3, name="ash"),
            "volatile solids": Parameter(id=4, name="volatile solids"),
            "glucan": Parameter(id=5, name="glucan"),
            "glucose": Parameter(id=6, name="glucose"),
            "xylan": Parameter(id=7, name="xylan"),
            "xylose": Parameter(id=8, name="xylose"),
            "lignin+": Parameter(id=9, name="lignin+"),
        }
        session.add_all([res_a, res_b, fs_a, fs_b, ps_a, ps_b, exp1, exp2, exp3, u_pct, *params.values()])

        now = datetime(2026, 6, 1, 12, 0, 0)

        # Panel A (almond shells, prox01): sum = 10 + 10 + 79 = 99 (passes 95-105).
        # Ash fails RSD ([5, 15], RSD=70.7%) -> ash & volatile solids dropped, moisture & total solids KEPT.
        for idx, (m, ts, ash, vs) in enumerate([(10, 90, 5, 79), (10, 90, 15, 79)], start=1):
            rid = f"pa-{idx}"
            session.add(ProximateRecord(record_id=rid, resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now))
            for pname, val in [("moisture", m), ("total solids", ts), ("ash", ash), ("volatile solids", vs)]:
                session.add(Observation(record_id=rid, record_type="proximate analysis", parameter_id=params[pname].id, value=Decimal(str(val)), unit_id=1))

        # Panel B (walnut shells, prox02): sum = 10 + 10 + 79 = 99 (passes 95-105).
        # Moisture fails RSD ([5, 15], RSD=70.7%) -> ALL proximate params dropped.
        for idx, (m, ts, ash, vs) in enumerate([(5, 90, 10, 79), (15, 90, 10, 79)], start=1):
            rid = f"pb-{idx}"
            session.add(ProximateRecord(record_id=rid, resource_id=2, prepared_sample_id=2, experiment_id=2, qc_pass="pass", created_at=now))
            for pname, val in [("moisture", m), ("total solids", ts), ("ash", ash), ("volatile solids", vs)]:
                session.add(Observation(record_id=rid, record_type="proximate analysis", parameter_id=params[pname].id, value=Decimal(str(val)), unit_id=1))

        # Panel C (almond shells, cmp01): sum = 40 + 20 + 25 = 85 (passes 40-105).
        # Glucan fails RSD ([20, 60], RSD=70.7%) -> glucan & glucose dropped; xylan, xylose, lignin (from lignin+) KEPT.
        for idx, (gln, glc, xln, xls, lig) in enumerate([(20, 44, 20, 22, 25), (60, 44, 20, 22, 25)], start=1):
            rid = f"pc-{idx}"
            session.add(CompositionalRecord(record_id=rid, resource_id=1, prepared_sample_id=1, experiment_id=3, qc_pass="pass", created_at=now))
            for pname, val in [("glucan", gln), ("glucose", glc), ("xylan", xln), ("xylose", xls), ("lignin+", lig)]:
                session.add(Observation(record_id=rid, record_type="compositional analysis", parameter_id=params[pname].id, value=Decimal(str(val)), unit_id=1))

        session.commit()

        rows = session.execute(mv_analytical_summary).mappings().all()
        by_res_atype = {}
        for r in rows:
            by_res_atype.setdefault((r["resource_name"], r["analysis_type"]), set()).add(r["parameter_name"])

        # Proximate Panel A: furnace cascade drops ash + volatile solids, keeps moisture + total solids
        assert by_res_atype[("almond shells", "proximate")] == {"moisture", "total solids"}
        # Proximate Panel B: moisture failure drops entire proximate panel
        assert ("walnut shells", "proximate") not in by_res_atype
        # Compositional Panel C: glucan failure drops glucan + glucose; xylan, xylose, and coalesced lignin kept
        assert by_res_atype[("almond shells", "compositional")] == {"xylan", "xylose", "lignin"}
        assert "lignin+" not in by_res_atype[("almond shells", "compositional")]


def test_compositional_reverse_cascades_and_lignin_independence(biocirv_engine):
    """Verify reverse compositional cascades (glucose->glucan, xylan->xylose) and lignin RSD independence."""
    from decimal import Decimal

    with Session(biocirv_engine) as session:
        res_a = Resource(id=1, name="almond shells")
        res_b = Resource(id=2, name="walnut shells")
        res_c = Resource(id=3, name="grape pomace")
        fs_a = FieldSample(id=1, name="fs-a", resource_id=1)
        fs_b = FieldSample(id=2, name="fs-b", resource_id=2)
        fs_c = FieldSample(id=3, name="fs-c", resource_id=3)
        ps_a = PreparedSample(id=1, name="ps-a", field_sample_id=1)
        ps_b = PreparedSample(id=2, name="ps-b", field_sample_id=2)
        ps_c = PreparedSample(id=3, name="ps-c", field_sample_id=3)
        exp1 = Experiment(id=1, name="cmp-rev-glc")
        exp2 = Experiment(id=2, name="cmp-xln")
        exp3 = Experiment(id=3, name="cmp-lig")
        u_pct = Unit(id=1, name="%")
        params = {
            "glucan": Parameter(id=1, name="glucan"),
            "glucose": Parameter(id=2, name="glucose"),
            "xylan": Parameter(id=3, name="xylan"),
            "xylose": Parameter(id=4, name="xylose"),
            "lignin": Parameter(id=5, name="lignin"),
        }
        session.add_all([res_a, res_b, res_c, fs_a, fs_b, fs_c, ps_a, ps_b, ps_c, exp1, exp2, exp3, u_pct, *params.values()])
        now = datetime(2026, 6, 1, 12, 0, 0)

        # Panel 1 (almond shells): glucose fails RSD ([20, 60]) -> drops glucan & glucose; xylan, xylose, lignin kept
        for idx, (gln, glc, xln, xls, lig) in enumerate([(40, 20, 20, 22, 25), (40, 60, 20, 22, 25)], start=1):
            rid = f"c1-{idx}"
            session.add(CompositionalRecord(record_id=rid, resource_id=1, prepared_sample_id=1, experiment_id=1, qc_pass="pass", created_at=now))
            for pname, val in [("glucan", gln), ("glucose", glc), ("xylan", xln), ("xylose", xls), ("lignin", lig)]:
                session.add(Observation(record_id=rid, record_type="compositional analysis", parameter_id=params[pname].id, value=Decimal(str(val)), unit_id=1))

        # Panel 2 (walnut shells): xylan fails RSD ([10, 30]) -> drops xylan & xylose; glucan, glucose, lignin kept
        for idx, (gln, glc, xln, xls, lig) in enumerate([(40, 44, 10, 22, 25), (40, 44, 30, 22, 25)], start=1):
            rid = f"c2-{idx}"
            session.add(CompositionalRecord(record_id=rid, resource_id=2, prepared_sample_id=2, experiment_id=2, qc_pass="pass", created_at=now))
            for pname, val in [("glucan", gln), ("glucose", glc), ("xylan", xln), ("xylose", xls), ("lignin", lig)]:
                session.add(Observation(record_id=rid, record_type="compositional analysis", parameter_id=params[pname].id, value=Decimal(str(val)), unit_id=1))

        # Panel 3 (grape pomace): lignin fails RSD ([10, 40]) -> drops ONLY lignin; glucan, glucose, xylan, xylose kept
        for idx, (gln, glc, xln, xls, lig) in enumerate([(40, 44, 20, 22, 10), (40, 44, 20, 22, 40)], start=1):
            rid = f"c3-{idx}"
            session.add(CompositionalRecord(record_id=rid, resource_id=3, prepared_sample_id=3, experiment_id=3, qc_pass="pass", created_at=now))
            for pname, val in [("glucan", gln), ("glucose", glc), ("xylan", xln), ("xylose", xls), ("lignin", lig)]:
                session.add(Observation(record_id=rid, record_type="compositional analysis", parameter_id=params[pname].id, value=Decimal(str(val)), unit_id=1))

        session.commit()

        rows = session.execute(mv_analytical_summary).mappings().all()
        by_res = {}
        for r in rows:
            by_res.setdefault(r["resource_name"], set()).add(r["parameter_name"])

        assert by_res["almond shells"] == {"xylan", "xylose", "lignin"}
        assert by_res["walnut shells"] == {"glucan", "glucose", "lignin"}
        assert by_res["grape pomace"] == {"glucan", "glucose", "xylan", "xylose"}


def test_aim2_gasification_rsd_and_composition_presence_rows(biocirv_engine):
    """End-to-end SQLite test for Aim 2 gasification RSD grouping by reactor and presence rows in mv_biomass_composition."""
    from decimal import Decimal

    from ca_biositing.datamodels.data_portal_views.mv_biomass_composition import (
        mv_biomass_composition,
    )
    from ca_biositing.datamodels.data_portal_views.mv_biomass_gasification import (
        mv_biomass_gasification,
    )
    from ca_biositing.datamodels.models.aim1_records import FtnirRecord, XrdRecord
    from ca_biositing.datamodels.models.aim2_records import (
        FermentationRecord,
        GasificationRecord,
        PretreatmentRecord,
    )
    from ca_biositing.datamodels.models.experiment_equipment.decon_vessel import DeconVessel

    with biocirv_engine.begin() as conn:
        for tbl in (
            DeconVessel.__table__,
            XrdRecord.__table__,
            FtnirRecord.__table__,
            FermentationRecord.__table__,
            GasificationRecord.__table__,
            PretreatmentRecord.__table__,
        ):
            tbl.create(conn, checkfirst=True)

    with Session(biocirv_engine) as session:
        res_ok = Resource(id=1, name="almond shells")
        res_excl = Resource(id=2, name="walnut shells")
        fs1 = FieldSample(id=1, name="fs-1", resource_id=1)
        ps1 = PreparedSample(id=1, name="ps-1", field_sample_id=1)
        exp_ok = Experiment(id=1, name="th001")
        exp_excl = Experiment(id=2, name="icp27kh")
        vessel_a = DeconVessel(id=1, name="reactor_a")
        vessel_b = DeconVessel(id=2, name="reactor_b")
        u_ppm = Unit(id=1, name="ppm")
        p_h2 = Parameter(id=1, name="h2")
        p_co = Parameter(id=2, name="co")
        session.add_all([res_ok, res_excl, fs1, ps1, exp_ok, exp_excl, vessel_a, vessel_b, u_ppm, p_h2, p_co])
        now = datetime(2026, 6, 1, 12, 0, 0)

        # Reactor A & B singletons with very different h2 values (100 vs 500) -> must NOT pool across reactors
        session.add_all([
            GasificationRecord(record_id="g-ra-1", resource_id=1, prepared_sample_id=1, experiment_id=1, reactor_type_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="g-ra-1", record_type="gasification", parameter_id=1, value=Decimal("100.0"), unit_id=1),
            GasificationRecord(record_id="g-rb-1", resource_id=1, prepared_sample_id=1, experiment_id=1, reactor_type_id=2, qc_pass="pass", created_at=now),
            Observation(record_id="g-rb-1", record_type="gasification", parameter_id=1, value=Decimal("500.0"), unit_id=1),
        ])
        # Reactor A co replicates with RSD > 20% ([10, 50], RSD=94.3%) -> must be EXCLUDED (no trace floor for gasification)
        session.add_all([
            GasificationRecord(record_id="g-ra-co-1", resource_id=1, prepared_sample_id=1, experiment_id=1, reactor_type_id=1, qc_pass="pass", created_at=now),
            GasificationRecord(record_id="g-ra-co-2", resource_id=1, prepared_sample_id=1, experiment_id=1, reactor_type_id=1, qc_pass="pass", created_at=now),
            Observation(record_id="g-ra-co-1", record_type="gasification", parameter_id=2, value=Decimal("10.0"), unit_id=1),
            Observation(record_id="g-ra-co-2", record_type="gasification", parameter_id=2, value=Decimal("50.0"), unit_id=1),
        ])
        # Fermentation presence: one allowed experiment (res_ok), one excluded experiment (res_excl)
        session.add_all([
            FermentationRecord(record_id="f-ok-1", resource_id=1, experiment_id=1, qc_pass="pass", created_at=now),
            FermentationRecord(record_id="f-drop-1", resource_id=2, experiment_id=2, qc_pass="pass", created_at=now),
        ])
        session.commit()

        gas_rows = session.execute(mv_biomass_gasification).mappings().all()
        gas_keys = {(r["reactor_type"], r["parameter_name"]) for r in gas_rows}
        assert gas_keys == {("reactor_a", "h2"), ("reactor_b", "h2")}

        comp_rows = session.execute(mv_biomass_composition).mappings().all()
        presence_keys = {
            (r["resource_name"], r["analysis_type"])
            for r in comp_rows
            if r["analysis_type"] in ("fermentation", "gasification")
        }
        assert ("almond shells", "fermentation") in presence_keys
        assert ("almond shells", "gasification") in presence_keys
        assert ("walnut shells", "fermentation") not in presence_keys


def test_mv_parameters_descriptions_are_self_contained_and_emdash_free():
    """Verify public parameter definitions are standalone and free of em-dashes."""
    all_descriptions = [
        *CURATED_PARAMETER_DESCRIPTIONS.values(),
        CURATED_ICP_ELEMENTS_DESCRIPTION,
    ]
    for desc in all_descriptions:
        assert "\u2014" not in desc, f"Unexpected em-dash in description: {desc}"
        lower = desc.lower()
        assert "cited proximate protocol" not in lower
        assert "in this workflow" not in lower
        assert "that specific method" not in lower


def test_migration_0036_updates_mv_parameters_descriptions():
    """Verify migration 0036 is scoped to biocirv_public with self-contained descriptions."""
    repo_root = Path(__file__).resolve().parents[4]
    migration_path = (
        repo_root
        / "alembic"
        / "versions"
        / "0036_update_biocirv_public_mv_parameters_descriptions_to_be_self_contained.py"
    )
    content = migration_path.read_text(encoding="utf-8")

    assert "CREATE MATERIALIZED VIEW biocirv_public.mv_parameters AS" in content
    assert "cited proximate protocol" not in content
    assert "\u2014" not in content
    assert "high-performance liquid chromatography (HPLC)" in content
    assert "inductively coupled plasma optical emission spectroscopy (ICP-OES)" in content
    assert "mv_biomass_search" not in content
    assert "analysis_data_view" not in content
