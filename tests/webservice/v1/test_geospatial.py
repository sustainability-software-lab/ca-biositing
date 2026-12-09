"""Unit and live PostgreSQL integration tests for `/v1/geospatial` endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from ca_biositing.datamodels.database import get_session
from ca_biositing.webservice.config import config
from ca_biositing.webservice.main import app
from ca_biositing.webservice.services.geospatial_service import (
    GeospatialService,
    clear_geospatial_discovery_cache,
)
from ca_biositing.webservice.v1.geospatial import reset_geospatial_rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    reset_geospatial_rate_limiter()
    clear_geospatial_discovery_cache()
    yield
    reset_geospatial_rate_limiter()
    clear_geospatial_discovery_cache()


@pytest.fixture
def mocked_client():
    """TestClient with get_session overridden to a MagicMock (no DB required)."""
    mock_session = MagicMock(spec=Session)

    def _override():
        yield mock_session

    app.dependency_overrides[get_session] = _override
    client = TestClient(app)
    yield client
    app.dependency_overrides.pop(get_session, None)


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

    def _override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override
    client = TestClient(app)
    yield client
    app.dependency_overrides.pop(get_session, None)


# ── Unit & Validation Tests (no DB required) ─────────────────────────────────


def test_list_infrastructure_rejects_partial_bbox(mocked_client):
    resp = mocked_client.get("/v1/geospatial/infrastructure?min_lat=36.0&max_lat=38.0")
    assert resp.status_code == 422
    assert "bounding-box" in resp.json()["detail"].lower()


def test_list_infrastructure_rejects_partial_point_radius(mocked_client):
    resp = mocked_client.get(
        "/v1/geospatial/infrastructure?center_lat=36.7378&radius_miles=15"
    )
    assert resp.status_code == 422
    assert "point-radius" in resp.json()["detail"].lower()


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


def test_geospatial_endpoints_are_open_and_rate_limited(mocked_client):
    fake_payload = {
        "total_records": 1,
        "categories": ["processing"],
        "facility_types": [
            {
                "facility_type": "tomato_processor",
                "category": "processing",
                "geometry_type": "POINT",
                "record_count": 1,
                "with_capacity_count": 1,
                "counties_covered": 1,
            }
        ],
    }
    with (
        patch.object(GeospatialService, "discover_infrastructure", return_value=fake_payload),
        patch.object(config, "public_rate_limit_per_minute", 3),
    ):
        for _ in range(3):
            r = mocked_client.get("/v1/geospatial/discovery/infrastructure")
            assert r.status_code == 200
        r4 = mocked_client.get("/v1/geospatial/discovery/infrastructure")
        assert r4.status_code == 429
        assert r4.headers.get("Retry-After") == "60"


def test_geospatial_500_redacts_internal_exception_details():
    mock_session = MagicMock(spec=Session)

    def _override():
        yield mock_session

    app.dependency_overrides[get_session] = _override
    client = TestClient(app, raise_server_exceptions=False)
    try:
        with patch.object(
            GeospatialService,
            "discover_infrastructure",
            side_effect=RuntimeError("secret internal SQL error"),
        ):
            r = client.get("/v1/geospatial/discovery/infrastructure")
            assert r.status_code == 500
            body = r.json()
            assert body == {"detail": "Internal server error"}
            assert "secret internal SQL error" not in r.text
    finally:
        app.dependency_overrides.pop(get_session, None)


# ── Live PostgreSQL Integration Tests ────────────────────────────────────────


def test_live_discover_infrastructure(live_pg_client):
    resp = live_pg_client.get("/v1/geospatial/discovery/infrastructure")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_records"] > 10_000
    ftypes = {f["facility_type"] for f in body["facility_types"]}
    assert "tomato_processor" in ftypes
    assert "railway" in ftypes
    assert "livestock_anaerobic_digester" in ftypes
    assert len(ftypes) == 18


def test_live_list_tomato_processors_with_throughput_and_geojson(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure?facility_type=tomato_processor&include_geometry=true&limit=50"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 17
    assert body["truncated"] is False
    assert len(body["data"]) == 17
    top = body["data"][0]
    assert top["facility_type"] == "tomato_processor"
    assert top["primary_capacity_metric"] == "pomace_metric_tons_yr"
    assert top["primary_capacity_value"] > 0
    assert "processing_capacity_for_tomato_paste_tons_hr" in top["properties"]
    assert top["geometry_geojson"]["type"] == "Point"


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
    body = resp.json()
    assert body["origin_count"] >= 100
    assert body["matched_count"] == body["origin_count"]
    assert body["min_distance_miles"] <= body["median_distance_miles"] <= body["max_distance_miles"]
    assert body["within_radius_count"] is not None
    assert len(body["sample_pairs"]) == 5
    assert body["truncated"] is True


def test_live_list_infrastructure_point_radius_fresno(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure"
        "?facility_type=combustion_plant,landfill"
        "&center_lat=36.7378&center_lon=-119.7871&radius_miles=15"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    hit = body["data"][0]
    assert hit["name"] == "rio bravo fresno"
    assert hit["distance_miles"] == pytest.approx(4.91, abs=0.05)


def test_live_proximity_rejects_overly_broad_origin_fanout(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/infrastructure/proximity"
        "?origin_category=processing"
        "&target_facility_type=railway"
    )
    assert resp.status_code == 422
    assert "exceeding the maximum" in resp.json()["detail"].lower()


def test_live_biomass_within_distance_honest_empty_state(live_pg_client):
    resp = live_pg_client.get(
        "/v1/geospatial/biomass/within-distance"
        "?resource=almond+shells"
        "&radius_miles=10"
        "&near_facility_type=railway"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["resource_name"] == "almond shells"
    assert body["radius_miles"] == 10.0
    assert body["matching_hex_count"] >= 0
    assert body["total_acres"] >= 0.0
