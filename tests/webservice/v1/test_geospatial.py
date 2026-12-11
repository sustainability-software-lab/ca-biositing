"""Unit and live PostgreSQL integration tests for `/v1/geospatial` endpoints."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from ca_biositing.datamodels.database import get_session
from ca_biositing.datamodels.models import ApiUser
from ca_biositing.webservice.config import config
from ca_biositing.webservice.dependencies import get_current_user
from ca_biositing.webservice.main import app
from ca_biositing.webservice.services.geospatial_service import (
    MAX_PROXIMITY_ORIGINS,
    GeospatialService,
    clear_geospatial_discovery_cache,
)
from ca_biositing.webservice.v1.geospatial import reset_geospatial_rate_limiter
from ca_biositing.webservice.v1.geospatial.router import _normalize_ip_bucket_key
from ca_biositing.webservice.v1.geospatial.schemas import (
    BiomassWithinDistanceResponse,
    InfrastructureDiscoveryResponse,
    InfrastructureListResponse,
    ProximityStatsResponse,
)


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    reset_geospatial_rate_limiter()
    clear_geospatial_discovery_cache()
    yield
    reset_geospatial_rate_limiter()
    clear_geospatial_discovery_cache()


@pytest.fixture
def mocked_client():
    """TestClient with get_session and get_current_user overridden (no DB required)."""
    mock_session = MagicMock(spec=Session)
    mock_user = ApiUser(id=1, username="test_geospatial_user", hashed_password="x", disabled=False)

    def _override():
        yield mock_session

    app.dependency_overrides[get_session] = _override
    app.dependency_overrides[get_current_user] = lambda: mock_user
    client = TestClient(app)
    yield client
    app.dependency_overrides.pop(get_session, None)
    app.dependency_overrides.pop(get_current_user, None)


def _get_live_pg_engine():
    try:
        from ca_biositing.datamodels.database import engine

        with engine.connect() as conn:
            cnt = conn.execute(
                text(
                    "SELECT COUNT(*) FROM pg_matviews "
                    "WHERE schemaname = 'biocirv_public' "
                    "AND matviewname IN ('mv_infrastructure', 'mv_landiq_biomass_hex')"
                )
            ).scalar()
            if cnt == 2:
                return engine
    except Exception:
        return None
    return None


@pytest.fixture(scope="module")
def live_pg_client():
    engine = _get_live_pg_engine()
    if engine is None:
        pytest.skip("Live PostgreSQL with biocirv_public geospatial views not available")

    mock_user = ApiUser(id=1, username="test_geospatial_user", hashed_password="x", disabled=False)

    def _override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override
    app.dependency_overrides[get_current_user] = lambda: mock_user
    client = TestClient(app)
    yield client
    app.dependency_overrides.pop(get_session, None)
    app.dependency_overrides.pop(get_current_user, None)


# ── Auth & Validation Tests (no DB required) ──────────────────────────────────


@pytest.mark.parametrize(
    "path",
    [
        "/v1/geospatial/discovery/infrastructure",
        "/v1/geospatial/infrastructure?facility_type=tomato_processor",
        "/v1/geospatial/infrastructure/proximity?origin_facility_type=tomato_processor&target_facility_type=railway",
        "/v1/geospatial/biomass/within-distance?resource=almond+shells&near_facility_type=railway",
    ],
)
def test_geospatial_endpoints_require_authentication(path):
    mock_session = MagicMock(spec=Session)
    app.dependency_overrides[get_session] = lambda: mock_session
    app.dependency_overrides.pop(get_current_user, None)
    try:
        client = TestClient(app)
        resp = client.get(path)
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.pop(get_session, None)


def test_list_infrastructure_rejects_partial_bbox(mocked_client):
    resp = mocked_client.get("/v1/geospatial/infrastructure?min_lat=36.0&max_lat=38.0")
    assert resp.status_code == 422
    assert "bounding-box" in resp.json()["detail"].lower()


def test_list_infrastructure_rejects_inverted_bbox(mocked_client):
    resp = mocked_client.get(
        "/v1/geospatial/infrastructure?min_lat=39.0&max_lat=36.0&min_lon=-122.0&max_lon=-119.0"
    )
    assert resp.status_code == 422
    assert "invalid bounding box" in resp.json()["detail"].lower()


def test_list_infrastructure_rejects_partial_point_radius(mocked_client):
    resp = mocked_client.get(
        "/v1/geospatial/infrastructure?center_lat=36.7378&radius_miles=15"
    )
    assert resp.status_code == 422
    assert "point-radius" in resp.json()["detail"].lower()


def test_list_infrastructure_rejects_excessive_limit_with_geometry(mocked_client):
    resp = mocked_client.get("/v1/geospatial/infrastructure?include_geometry=true&limit=100")
    assert resp.status_code == 422
    assert "50" in resp.json()["detail"]


def test_proximity_requires_origin_and_target_filters(mocked_client):
    resp = mocked_client.get(
        "/v1/geospatial/infrastructure/proximity?origin_facility_type=tomato_processor"
    )
    assert resp.status_code == 422
    assert "origin" in resp.json()["detail"].lower()


def test_biomass_within_distance_requires_anchor(mocked_client):
    resp = mocked_client.get("/v1/geospatial/biomass/within-distance?resource=almond+shells")
    assert resp.status_code == 422
    assert "latitude" in resp.json()["detail"].lower()


def test_biomass_within_distance_rejects_partial_lat_lon(mocked_client):
    resp = mocked_client.get(
        "/v1/geospatial/biomass/within-distance?resource=almond+shells&latitude=37.5"
    )
    assert resp.status_code == 422
    assert "both latitude and longitude" in resp.json()["detail"].lower()


def test_biomass_within_distance_rejects_ambiguous_point_and_infra(mocked_client):
    resp = mocked_client.get(
        "/v1/geospatial/biomass/within-distance"
        "?resource=almond+shells&latitude=37.5&longitude=-120.5&near_facility_type=railway"
    )
    assert resp.status_code == 422
    assert "not both" in resp.json()["detail"].lower()


def test_rate_limiter_window_rollover_xff_and_ipv6_prefix(mocked_client):
    fake_payload = {"total_records": 1, "categories": ["processing"], "facility_types": []}
    clock = [100.0]
    with (
        patch.object(GeospatialService, "discover_infrastructure", return_value=fake_payload),
        patch.object(config, "public_rate_limit_per_minute", 2),
        patch.object(config, "public_rate_limit_trust_x_forwarded_for", True),
        patch.object(config, "public_rate_limit_trusted_proxy_hops", 1),
        patch("ca_biositing.webservice.v1.geospatial.router.time.monotonic", side_effect=lambda: clock[0]),
    ):
        # Spoofed leftmost XFF must not bypass rightmost hop bucket
        assert (
            mocked_client.get(
                "/v1/geospatial/discovery/infrastructure",
                headers={"X-Forwarded-For": "1.1.1.1, 9.9.9.9"},
            ).status_code
            == 200
        )
        assert (
            mocked_client.get(
                "/v1/geospatial/discovery/infrastructure",
                headers={"X-Forwarded-For": "2.2.2.2, 9.9.9.9"},
            ).status_code
            == 200
        )
        r3 = mocked_client.get(
            "/v1/geospatial/discovery/infrastructure",
            headers={"X-Forwarded-For": "3.3.3.3, 9.9.9.9"},
        )
        assert r3.status_code == 429
        assert r3.headers.get("Retry-After") == "60"

        # Window rollover resets bucket
        clock[0] = 161.0
        assert (
            mocked_client.get(
                "/v1/geospatial/discovery/infrastructure",
                headers={"X-Forwarded-For": "3.3.3.3, 9.9.9.9"},
            ).status_code
            == 200
        )

    assert _normalize_ip_bucket_key("2001:db8:abcd:0012::1") == _normalize_ip_bucket_key(
        "2001:db8:abcd:0012::9999"
    )


def test_rate_limiter_thread_safety(mocked_client):
    fake_payload = {"total_records": 1, "categories": ["processing"], "facility_types": []}
    with (
        patch.object(GeospatialService, "discover_infrastructure", return_value=fake_payload),
        patch.object(config, "public_rate_limit_per_minute", 5),
    ):
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(
                pool.map(
                    lambda _: mocked_client.get("/v1/geospatial/discovery/infrastructure").status_code,
                    range(20),
                )
            )
        assert statuses.count(200) == 5
        assert statuses.count(429) == 15


def test_geospatial_500_redacts_internal_exception_details():
    mock_session = MagicMock(spec=Session)
    mock_user = ApiUser(id=1, username="test_geospatial_user", hashed_password="x", disabled=False)

    def _override():
        yield mock_session

    app.dependency_overrides[get_session] = _override
    app.dependency_overrides[get_current_user] = lambda: mock_user
    client = TestClient(app, raise_server_exceptions=False)
    try:
        with patch.object(
            GeospatialService,
            "discover_infrastructure",
            side_effect=RuntimeError("secret internal SQL error"),
        ):
            r = client.get("/v1/geospatial/discovery/infrastructure")
            assert r.status_code == 500
            assert r.json() == {"detail": "Internal server error"}
            assert "secret internal SQL error" not in r.text
    finally:
        app.dependency_overrides.pop(get_session, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_discovery_cache_ttl_and_mutation_isolation():
    mock_session = MagicMock(spec=Session)
    mock_session.get_bind.return_value = MagicMock(url="postgresql://host/db1")
    row = MagicMock()
    row._mapping = {
        "facility_type": "tomato_processor",
        "category": "processing",
        "geometry_type": "POINT",
        "record_count": 17,
        "with_capacity_count": 17,
        "counties_covered": 8,
    }
    mock_session.execute.return_value.all.return_value = [row]

    clock = [1000.0]
    with patch("ca_biositing.webservice.services.geospatial_service.time.monotonic", side_effect=lambda: clock[0]):
        res1 = GeospatialService.discover_infrastructure(mock_session)
        res1["categories"].append("mutated")
        res2 = GeospatialService.discover_infrastructure(mock_session)
        assert res2["categories"] == ["processing"]
        assert mock_session.execute.call_count == 1

        clock[0] = 1301.0
        GeospatialService.discover_infrastructure(mock_session)
        assert mock_session.execute.call_count == 2


# ── Live PostgreSQL Integration Tests ────────────────────────────────────────


def test_live_discover_infrastructure(live_pg_client):
    resp = live_pg_client.get("/v1/geospatial/discovery/infrastructure")
    assert resp.status_code == 200
    parsed = InfrastructureDiscoveryResponse(**resp.json())
    assert parsed.total_records > 10_000
    ftypes = {f.facility_type for f in parsed.facility_types}
    assert {"tomato_processor", "railway", "livestock_anaerobic_digester"} <= ftypes
    assert len(ftypes) == 18


def test_live_list_tomato_processors_with_throughput_and_geojson(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure?facility_type=tomato_processor&include_geometry=true&limit=50"
    )
    assert resp.status_code == 200
    parsed = InfrastructureListResponse(**resp.json())
    assert parsed.total == 17
    assert parsed.truncated is False
    assert len(parsed.data) == 17
    top = parsed.data[0]
    assert top.facility_type == "tomato_processor"
    assert top.primary_capacity_metric == "pomace_metric_tons_yr"
    assert top.primary_capacity_value and top.primary_capacity_value > 0
    assert "processing_capacity_for_tomato_paste_tons_hr" in top.properties
    assert top.geometry_geojson is not None and top.geometry_geojson["type"] == "Point"


def test_live_list_railways_with_simplified_geometry_budget(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure?facility_type=railway&include_geometry=true&limit=50"
    )
    assert resp.status_code == 200
    assert len(resp.content) < 512_000
    parsed = InfrastructureListResponse(**resp.json())
    assert len(parsed.data) == 50
    assert parsed.truncated is True


def test_live_hostile_like_wildcards_escaped(live_pg_client):
    resp = live_pg_client.get("/v1/geospatial/infrastructure?search=%25%25%25")
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_live_proximity_almond_processors_to_anaerobic_digesters(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure/proximity"
        "?origin_category=processing"
        "&origin_commodity=almond"
        "&target_facility_type=livestock_anaerobic_digester,msw_anaerobic_digester"
        "&radius_miles=15"
        "&sample_limit=5"
    )
    assert resp.status_code == 200
    parsed = ProximityStatsResponse(**resp.json())
    assert parsed.origin_count >= 100
    assert parsed.matched_count == parsed.origin_count
    assert parsed.min_distance_miles <= parsed.median_distance_miles <= parsed.max_distance_miles
    assert parsed.within_radius_count is not None
    assert len(parsed.sample_pairs) == 5
    assert parsed.truncated is True


def test_live_proximity_zero_targets_fast_empty(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure/proximity"
        "?origin_facility_type=tomato_processor"
        "&target_search=zzzznonexistent999"
    )
    assert resp.status_code == 200
    parsed = ProximityStatsResponse(**resp.json())
    assert parsed.origin_count == 17
    assert parsed.matched_count == 0
    assert parsed.mean_distance_miles is None
    assert parsed.sample_pairs == []


def test_live_list_infrastructure_point_radius_fresno(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure"
        "?facility_type=combustion_plant,landfill"
        "&center_lat=36.7378&center_lon=-119.7871&radius_miles=15"
    )
    assert resp.status_code == 200
    parsed = InfrastructureListResponse(**resp.json())
    assert parsed.total == 1
    hit = parsed.data[0]
    assert hit.name == "rio bravo fresno"
    assert hit.distance_miles == pytest.approx(4.91, abs=0.05)


def test_live_proximity_rejects_overly_broad_origin_fanout(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure/proximity"
        "?origin_category=processing"
        "&target_facility_type=railway"
    )
    assert resp.status_code == 422
    assert f"{MAX_PROXIMITY_ORIGINS:,}" in resp.json()["detail"]


def test_live_statement_timeout_returns_504_without_internals(live_pg_client):
    with patch(
        "ca_biositing.webservice.services.geospatial_service.STATEMENT_TIMEOUT_MS", 50
    ):
        # Trigger real PostgreSQL QueryCanceled (57014) by sleeping 250ms under a 50ms timeout
        from ca_biositing.datamodels.database import engine as pg_engine

        with Session(pg_engine) as s:
            from ca_biositing.webservice.services.geospatial_service import _apply_statement_timeout

            def _sleep_override():
                _apply_statement_timeout(s, 50)
                s.execute(text("SELECT pg_sleep(0.25)"))

            with patch.object(
                GeospatialService, "discover_infrastructure", side_effect=lambda _: _sleep_override()
            ):
                r = live_pg_client.get("/v1/geospatial/discovery/infrastructure")
                assert r.status_code == 504
                assert r.headers.get("Retry-After") == "5"
                assert "pg_sleep" not in r.text


def test_live_biomass_within_distance_honest_empty_state(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/biomass/within-distance"
        "?resource=almond+shells"
        "&radius_miles=10"
        "&near_facility_type=railway"
    )
    assert resp.status_code == 200
    parsed = BiomassWithinDistanceResponse(**resp.json())
    assert parsed.resource_name == "almond shells"
    assert parsed.radius_miles == 10.0
    assert parsed.matching_hex_count >= 0
    assert parsed.total_acres >= 0.0
