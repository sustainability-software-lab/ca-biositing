"""BioCirV Public Dataset (`biocirv_public`) materialized views package.

This package provides SQLAlchemy `select()` expressions for the 3 materialized
views in the `biocirv_public` PostgreSQL schema supporting the BioCirV Living
Dataset (Stage 1 Zenodo release and `/v1/public` open API):
- `mv_analytical_summary`
- `mv_resources`
- `mv_parameters`

All views are governed by the centralized QC and privacy filter helpers in
`ca_biositing.datamodels.data_portal_views.common`:
- `get_resource_filter`
- `get_provider_filter`
- `get_qc_status_filter`
- `get_etl_load_date_filter`
- `get_icp_filter`
- `get_sum_constraints_subquery`
"""

from __future__ import annotations

import math
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine

BIOCIRV_PUBLIC_SCHEMA = "biocirv_public"

# Stage 1 release scope filters for biocirv_public.
# `BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES` restricts included analysis types.
# `BIOCIRV_PUBLIC_ALLOWED_RESOURCES` is an explicit public-release allowlist
# (currently matching the 7 'full'-profile resources in `FULL_PORTAL_RESOURCES`,
# kept separate so a UI `portal_status` change cannot silently publish new
# resources to Zenodo or `/v1/public`).
BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES: tuple[str, ...] = (
    "proximate",
    "compositional",
    "icp",
)
BIOCIRV_PUBLIC_ALLOWED_RESOURCES: tuple[str, ...] = (
    "almond shells",
    "almond hulls",
    "almond branches",
    "grape pomace",
    "grape stem",
    "walnut shells",
    "walnut tree sticks",
)

# Materialized views in biocirv_public (Stage 1 analytical views).
BIOCIRV_PUBLIC_VIEW_NAMES: tuple[str, ...] = (
    "mv_analytical_summary",
    "mv_resources",
    "mv_parameters",
)

# Geospatial materialized views in biocirv_public (PostGIS-backed).
BIOCIRV_PUBLIC_GEOSPATIAL_VIEW_NAMES: tuple[str, ...] = (
    "mv_infrastructure",
    "mv_landiq_biomass_hex",
)


class _SqliteStddevAggregate:
    """Deterministic sample standard deviation (`STDDEV` / `STDDEV_SAMP`) for SQLite tests."""

    def __init__(self) -> None:
        self.values: list[float] = []

    def step(self, value: Any) -> None:
        if value is not None:
            try:
                self.values.append(float(value))
            except (TypeError, ValueError):
                pass

    def finalize(self) -> float | None:
        n = len(self.values)
        if n < 2:
            return None
        mean = sum(self.values) / n
        variance = sum((x - mean) ** 2 for x in self.values) / (n - 1)
        return math.sqrt(variance)


class _SqliteStringAggAggregate:
    """Deterministic 2-argument `string_agg(value, separator)` for SQLite tests."""

    def __init__(self) -> None:
        self.values: list[str] = []
        self.separator: str = "; "

    def step(self, value: Any, separator: Any = "; ") -> None:
        if separator is not None:
            self.separator = str(separator)
        if value is not None:
            text_val = str(value)
            if text_val not in self.values:
                self.values.append(text_val)

    def finalize(self) -> str | None:
        if not self.values:
            return None
        return self.separator.join(sorted(self.values))


def _register_sqlite_connection_udfs(dbapi_connection: Any) -> None:
    """Register `stddev` and `string_agg` aggregates on a raw SQLite DBAPI connection."""
    create_aggregate = getattr(dbapi_connection, "create_aggregate", None)
    if callable(create_aggregate):
        create_aggregate("stddev", 1, _SqliteStddevAggregate)
        create_aggregate("string_agg", 2, _SqliteStringAggAggregate)


def register_sqlite_udfs(engine_or_conn: Any) -> None:
    """Ensure SQLite connections support `stddev` and `string_agg` aggregates.

    Can be passed a SQLAlchemy `Engine`, `Connection`, or `Session`.
    """
    engine: Engine | None = None
    if isinstance(engine_or_conn, Engine):
        engine = engine_or_conn
    elif hasattr(engine_or_conn, "engine") and isinstance(engine_or_conn.engine, Engine):
        engine = engine_or_conn.engine
    elif hasattr(engine_or_conn, "get_bind"):
        bind = engine_or_conn.get_bind()
        if isinstance(bind, Engine):
            engine = bind
        elif hasattr(bind, "engine") and isinstance(bind.engine, Engine):
            engine = bind.engine

    if engine is not None and engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def _on_connect(dbapi_conn: Any, _connection_record: Any) -> None:
            _register_sqlite_connection_udfs(dbapi_conn)

    # Also register on an already-open raw connection if present
    raw_conn = getattr(engine_or_conn, "connection", None)
    if callable(raw_conn):
        try:
            conn_obj = raw_conn()
            driver_conn = getattr(conn_obj, "driver_connection", None) or getattr(
                conn_obj, "connection", None
            )
            if driver_conn is not None:
                _register_sqlite_connection_udfs(driver_conn)
        except Exception:
            pass


from .mv_analytical_summary import mv_analytical_summary  # noqa: E402
from .mv_infrastructure import (  # noqa: E402
    MV_INFRASTRUCTURE_CREATE_SQL,
    MV_INFRASTRUCTURE_INDEXES,
    MV_INFRASTRUCTURE_SELECT_SQL,
    mv_infrastructure,
)
from .mv_landiq_biomass_hex import (  # noqa: E402
    MV_LANDIQ_BIOMASS_HEX_CREATE_SQL,
    MV_LANDIQ_BIOMASS_HEX_INDEXES,
    MV_LANDIQ_BIOMASS_HEX_SELECT_SQL,
    mv_landiq_biomass_hex,
)
from .mv_parameters import mv_parameters  # noqa: E402
from .mv_resources import mv_resources  # noqa: E402

__all__ = [
    "BIOCIRV_PUBLIC_ALLOWED_ANALYSIS_TYPES",
    "BIOCIRV_PUBLIC_ALLOWED_RESOURCES",
    "BIOCIRV_PUBLIC_GEOSPATIAL_VIEW_NAMES",
    "BIOCIRV_PUBLIC_SCHEMA",
    "BIOCIRV_PUBLIC_VIEW_NAMES",
    "MV_INFRASTRUCTURE_CREATE_SQL",
    "MV_INFRASTRUCTURE_INDEXES",
    "MV_INFRASTRUCTURE_SELECT_SQL",
    "MV_LANDIQ_BIOMASS_HEX_CREATE_SQL",
    "MV_LANDIQ_BIOMASS_HEX_INDEXES",
    "MV_LANDIQ_BIOMASS_HEX_SELECT_SQL",
    "mv_analytical_summary",
    "mv_infrastructure",
    "mv_landiq_biomass_hex",
    "mv_parameters",
    "mv_resources",
    "register_sqlite_udfs",
]
