#!/usr/bin/env python3
"""Multi-Environment PostgreSQL Drift Assessment & Interactive Dashboard Generator.

Extracts 4-layer database environment fingerprints directly from live PostgreSQL
instances across `local` (:5432), `staging` (:5434 via Cloud SQL Auth Proxy), and
`production` (:5435 via Cloud SQL Auth Proxy) using connection defaults from
`resources/config/db_reset.yaml` and `.env`. When an environment tunnel is
unreachable, records an explicit `unmeasured_offline` fingerprint (`is_measured:
False`) without fabricating or simulating data. Compares fingerprints across all
4 layers to generate:
  1. `exports/plots/audit/db_environment_drift_dashboard.html`
  2. `audit/output/drift_report.md`

CLI Modes:
  # Extract live fingerprints from running PostgreSQL environments and compare:
  pixi run python analysis/audit/db_environment_drift.py --extract-env local staging production --compare
  pixi run python analysis/audit/db_environment_drift.py --extract-env local
  pixi run python analysis/audit/db_environment_drift.py --extract-env staging --port 5434
  pixi run python analysis/audit/db_environment_drift.py --extract-env production --port 5435

  # Compare existing fingerprints and build HTML dashboard + Markdown drift report:
  pixi run python analysis/audit/db_environment_drift.py --compare
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import sys
from collections.abc import Mapping
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analysis.dashboards import (  # noqa: E402
    PageBuildSpec,
    emit_portal_page,
    render_standalone_html,
)

CORE_TABLE_METADATA: list[tuple[str, str, int, bool]] = [
    # (table_name, category, column_count, has_qc_pass)
    ("resource", "Entity & Lineage", 14, False),
    ("primary_ag_product", "Entity & Lineage", 6, False),
    ("provider", "Entity & Lineage", 9, False),
    ("field_sample", "Entity & Lineage", 16, False),
    ("prepared_sample", "Entity & Lineage", 13, False),
    ("experiment", "Entity & Lineage", 11, False),
    ("observation", "Entity & Lineage", 12, False),
    ("compositional_record", "Aim 1 Analytical", 15, True),
    ("proximate_record", "Aim 1 Analytical", 15, True),
    ("ultimate_record", "Aim 1 Analytical", 15, True),
    ("xrf_record", "Aim 1 Analytical", 15, True),
    ("icp_record", "Aim 1 Analytical", 15, True),
    ("calorimetry_record", "Aim 1 Analytical", 16, True),
    ("xrd_record", "Aim 1 Analytical", 15, True),
    ("ftnir_record", "Aim 1 Analytical", 15, True),
    ("fermentation_record", "Aim 2 Conversion", 21, True),
    ("gasification_record", "Aim 2 Conversion", 18, True),
    ("pretreatment_record", "Aim 2 Conversion", 19, True),
    ("usda_market_record", "USDA & Market", 14, False),
    ("usda_census_record", "USDA & Market", 13, False),
    ("resource_production_record", "USDA & Market", 12, False),
]

AIM1_AIM2_TABLES = [
    "compositional_record",
    "proximate_record",
    "ultimate_record",
    "xrf_record",
    "icp_record",
    "calorimetry_record",
    "xrd_record",
    "ftnir_record",
    "fermentation_record",
    "gasification_record",
    "pretreatment_record",
]

ANALYSIS_TYPE_TO_TABLE = {
    "Compositional Analysis": "compositional_record",
    "Proximate Analysis": "proximate_record",
    "Ultimate Analysis": "ultimate_record",
    "XRF Elemental Analysis": "xrf_record",
    "ICP Elemental Analysis": "icp_record",
    "Calorimetry": "calorimetry_record",
    "XRD Crystallinity": "xrd_record",
    "FT-NIR Spectroscopy": "ftnir_record",
    "Fermentation (Bioconversion)": "fermentation_record",
    "Gasification": "gasification_record",
    "Pretreatment & Hydrolysis": "pretreatment_record",
}

ALL_19_VIEWS: list[tuple[str, str, int]] = [
    # (qualified_view_name, category, index_count)
    ("ca_biositing.analysis_average_view", "ca_biositing Analytical View", 2),
    ("ca_biositing.analysis_data_view", "ca_biositing Analytical View", 4),
    ("ca_biositing.billion_ton_tileset_view", "ca_biositing Geospatial View", 1),
    ("ca_biositing.landiq_record_view", "ca_biositing Geospatial View", 2),
    ("ca_biositing.landiq_tileset_view", "ca_biositing Geospatial View", 1),
    ("ca_biositing.usda_census_view", "ca_biositing USDA View", 3),
    ("ca_biositing.usda_resource_commodity_view", "ca_biositing USDA View", 2),
    ("ca_biositing.usda_survey_view", "ca_biositing USDA View", 3),
    ("data_portal.mv_biomass_availability", "data_portal Materialized View", 1),
    ("data_portal.mv_biomass_composition", "data_portal Materialized View", 8),
    ("data_portal.mv_biomass_county_production", "data_portal Materialized View", 3),
    ("data_portal.mv_biomass_end_uses", "data_portal Materialized View", 2),
    ("data_portal.mv_biomass_fermentation", "data_portal Materialized View", 3),
    ("data_portal.mv_biomass_gasification", "data_portal Materialized View", 3),
    ("data_portal.mv_biomass_pricing", "data_portal Materialized View", 3),
    ("data_portal.mv_biomass_sample_stats", "data_portal Materialized View", 2),
    ("data_portal.mv_biomass_search", "data_portal Materialized View", 3),
    ("data_portal.mv_biomass_volume_estimate", "data_portal Materialized View", 4),
    ("data_portal.mv_usda_county_production", "data_portal Materialized View", 4),
]

CANONICAL_VIEW_SCHEMAS: dict[str, list[tuple[str, str]]] = {
    "ca_biositing.landiq_record_view": [
        ("record_id", "character varying"),
        ("geom", "geometry"),
        ("geoid", "character varying"),
        ("crop_name", "character varying"),
        ("acres", "double precision"),
        ("irrigated", "boolean"),
        ("confidence", "integer"),
        ("dataset_id", "integer"),
    ],
    "ca_biositing.landiq_tileset_view": [
        ("id", "integer"),
        ("geom", "geometry"),
        ("main_crop", "character varying"),
        ("acres", "double precision"),
        ("county", "character varying"),
        ("geoid", "character varying"),
        ("tileset_id", "integer"),
    ],
    "ca_biositing.analysis_data_view": [
        ("id", "integer"),
        ("record_id", "character varying"),
        ("record_type", "character varying"),
        ("resource_id", "integer"),
        ("resource", "text"),
        ("geoid", "character varying"),
        ("parameter", "text"),
        ("value", "numeric"),
        ("unit", "text"),
        ("dimension", "text"),
        ("dimension_value", "numeric"),
        ("dimension_unit", "text"),
    ],
    "ca_biositing.usda_census_view": [
        ("id", "integer"),
        ("usda_crop", "text"),
        ("geoid", "character varying"),
        ("parameter", "text"),
        ("value", "numeric"),
        ("unit", "text"),
        ("dimension", "text"),
        ("dimension_value", "numeric"),
        ("dimension_unit", "text"),
        ("commodity_id", "integer"),
        ("source_record_id", "integer"),
        ("record_year", "integer"),
    ],
    "ca_biositing.usda_survey_view": [
        ("id", "integer"),
        ("usda_crop", "text"),
        ("geoid", "character varying"),
        ("parameter", "text"),
        ("value", "numeric"),
        ("unit", "text"),
        ("dimension", "text"),
        ("dimension_value", "numeric"),
        ("dimension_unit", "text"),
        ("commodity_id", "integer"),
        ("source_record_id", "integer"),
        ("record_year", "integer"),
        ("survey_program_id", "integer"),
        ("survey_period", "character varying"),
        ("reference_month", "character varying"),
        ("seasonal_flag", "boolean"),
    ],
    "ca_biositing.usda_resource_commodity_view": [
        ("resource", "character varying"),
        ("commodity_id", "integer"),
    ],
    "ca_biositing.billion_ton_tileset_view": [
        ("id", "integer"),
        ("resource", "character varying"),
        ("county", "text"),
        ("parameter", "text"),
        ("value", "double precision"),
        ("unit", "text"),
        ("tileset_id", "integer"),
    ],
    "ca_biositing.analysis_average_view": [
        ("resource", "text"),
        ("geoid", "character varying"),
        ("parameter", "text"),
        ("average_value", "numeric"),
        ("standard_deviation", "numeric"),
        ("unit", "text"),
        ("observation_count", "bigint"),
    ],
    "data_portal.mv_biomass_availability": [
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("from_month", "integer"),
        ("to_month", "integer"),
        ("year_round", "boolean"),
        ("dry_tons_per_acre", "double precision"),
        ("wet_tons_per_acre", "double precision"),
    ],
    "data_portal.mv_biomass_composition": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("analysis_type", "text"),
        ("parameter_name", "character varying"),
        ("geoid", "character varying"),
        ("county", "character varying"),
        ("unit", "character varying"),
        ("avg_value", "numeric"),
        ("min_value", "numeric"),
        ("max_value", "numeric"),
        ("std_dev", "numeric"),
        ("observation_count", "bigint"),
    ],
    "data_portal.mv_biomass_county_production": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("resource_class", "character varying"),
        ("geoid", "character varying"),
        ("county", "character varying"),
        ("state", "character varying"),
        ("scenario", "character varying"),
        ("price_offered_usd", "numeric"),
        ("production", "integer"),
        ("production_unit", "character varying"),
        ("energy_content", "bigint"),
        ("energy_unit", "character varying"),
        ("density_dt_per_sqmi", "numeric"),
        ("county_square_miles", "double precision"),
        ("year", "integer"),
    ],
    "data_portal.mv_biomass_sample_stats": [
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("sample_count", "bigint"),
        ("supplier_count", "bigint"),
        ("dataset_count", "bigint"),
        ("total_record_count", "bigint"),
    ],
    "data_portal.mv_biomass_fermentation": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("geoid", "character varying"),
        ("county", "character varying"),
        ("strain_name", "text"),
        ("pretreatment_method", "character varying"),
        ("enzyme_name", "character varying"),
        ("bioconversion_method", "character varying"),
        ("elapsed_time", "double precision"),
        ("product_name", "character varying"),
        ("avg_value", "numeric"),
        ("min_value", "numeric"),
        ("max_value", "numeric"),
        ("std_dev", "numeric"),
        ("observation_count", "bigint"),
        ("unit", "character varying"),
    ],
    "data_portal.mv_biomass_gasification": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("reactor_type", "character varying"),
        ("parameter_name", "text"),
        ("geoid", "character varying"),
        ("avg_value", "numeric"),
        ("min_value", "numeric"),
        ("max_value", "numeric"),
        ("std_dev", "numeric"),
        ("observation_count", "bigint"),
        ("unit", "character varying"),
    ],
    "data_portal.mv_biomass_pricing": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("geoid", "character varying"),
        ("county", "character varying"),
        ("county_fips", "character varying"),
        ("state", "character varying"),
        ("report_date", "timestamp without time zone"),
        ("report_source", "character varying"),
        ("market_type_category", "character varying"),
        ("sale_type", "character varying"),
        ("price_min", "numeric"),
        ("price_max", "numeric"),
        ("price_avg", "numeric"),
        ("price_unit", "character varying"),
    ],
    "data_portal.mv_usda_county_production": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("primary_ag_product", "character varying"),
        ("geoid", "character varying"),
        ("county", "character varying"),
        ("state", "character varying"),
        ("dataset_year", "integer"),
        ("primary_product_volume", "numeric"),
        ("volume_unit", "text"),
        ("production_acres", "numeric"),
        ("known_biomass_volume", "text"),
        ("calculated_estimate_volume", "double precision"),
        ("biomass_unit", "text"),
    ],
    "data_portal.mv_biomass_search": [
        ("id", "integer"),
        ("name", "character varying"),
        ("resource_code", "character varying"),
        ("description", "character varying"),
        ("resource_class", "character varying"),
        ("resource_subclass", "character varying"),
        ("primary_product", "character varying"),
        ("image_url", "character varying"),
        ("literature_uri", "character varying"),
        ("total_annual_volume", "numeric"),
        ("county_count", "bigint"),
        ("volume_unit", "text"),
        ("total_annual_volume_year", "integer"),
        ("moisture_percent", "numeric"),
        ("sugar_content_percent", "numeric"),
        ("glucan_percent", "numeric"),
        ("xylan_percent", "numeric"),
        ("ash_percent", "numeric"),
        ("lignin_percent", "numeric"),
        ("carbon_percent", "numeric"),
        ("hydrogen_percent", "numeric"),
        ("cn_ratio", "numeric"),
        ("transport_notes", "text"),
        ("storage_notes", "text"),
        ("tags", "text[]"),
        ("season_from_month", "integer"),
        ("season_to_month", "integer"),
        ("year_round", "boolean"),
        ("has_proximate", "boolean"),
        ("has_compositional", "boolean"),
        ("has_ultimate", "boolean"),
        ("has_xrf", "boolean"),
        ("has_icp", "boolean"),
        ("has_calorimetry", "boolean"),
        ("has_xrd", "boolean"),
        ("has_ftnir", "boolean"),
        ("has_fermentation", "boolean"),
        ("has_gasification", "boolean"),
        ("has_pretreatment", "boolean"),
        ("has_moisture_data", "boolean"),
        ("has_sugar_data", "boolean"),
        ("has_image", "boolean"),
        ("has_volume_data", "boolean"),
        ("calculated_estimate_volume_min", "numeric"),
        ("calculated_estimate_volume_max", "numeric"),
        ("calculated_estimate_volume_mid", "numeric"),
        ("volume_estimate_year", "integer"),
        ("created_at", "timestamp without time zone"),
        ("updated_at", "timestamp without time zone"),
        ("search_vector", "tsvector"),
    ],
    "data_portal.mv_biomass_end_uses": [
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("use_case", "character varying"),
        ("percentage_low", "double precision"),
        ("percentage_high", "double precision"),
        ("trend", "text"),
        ("value_low_usd", "double precision"),
        ("value_high_usd", "double precision"),
        ("value_multiplier_low", "double precision"),
        ("value_multiplier_high", "double precision"),
        ("value_notes", "text"),
    ],
    "data_portal.mv_biomass_volume_estimate": [
        ("id", "bigint"),
        ("resource_id", "integer"),
        ("resource_name", "character varying"),
        ("geoid", "character varying"),
        ("county", "character varying"),
        ("county_fips", "character varying"),
        ("state", "character varying"),
        ("dataset_year", "integer"),
        ("production_volume", "numeric"),
        ("county_crop_acres", "numeric"),
        ("production_unit", "character varying"),
        ("factor_min", "numeric"),
        ("factor_mid", "numeric"),
        ("factor_max", "numeric"),
        ("estimated_residue_volume_min", "numeric"),
        ("estimated_residue_volume_mid", "numeric"),
        ("estimated_residue_volume_max", "numeric"),
        ("volume_source", "character varying"),
        ("biomass_unit", "character varying"),
    ],
}

DEFAULT_ENV_CONFIGS = {
    "local": {
        "host": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "database": os.environ.get("POSTGRES_DB", "biocirv_db"),
        "user": os.environ.get("POSTGRES_USER", "biocirv_user"),
        "password": os.environ.get("POSTGRES_PASSWORD", "biocirv_dev_password"),
        "label": "Local Dev (Docker :5432)",
    },
    "staging": {
        "host": os.environ.get("DB_HOST_STAGING", "127.0.0.1"),
        "port": int(os.environ.get("DB_PORT_STAGING", "5434")),
        "database": os.environ.get("DB_NAME_STAGING", "biocirv-staging"),
        "user": os.environ.get("DB_USER_STAGING", "biocirv_user"),
        "password": os.environ.get(
            "DB_PASSWORD_STAGING", os.environ.get("BIOCIRV_STAGING_USER_PW", "")
        ),
        "label": "Staging (Cloud SQL :5434)",
    },
    "production": {
        "host": os.environ.get("DB_HOST_PROD", "127.0.0.1"),
        "port": int(os.environ.get("DB_PORT_PROD", "5435")),
        "database": os.environ.get("DB_NAME_PROD", "biocirv-production"),
        "user": os.environ.get("DB_USER_PROD", "biocirv_user"),
        "password": os.environ.get(
            "DB_PASSWORD_PROD",
            os.environ.get(
                "BIOCIRV_PROD_USER_PW",
                os.environ.get("BIOCIRV_PRODUCTION_USER_PW", ""),
            ),
        ),
        "label": "Production (Cloud SQL :5435)",
    },
}

ANALYTICAL_TABLE_LABELS = {
    "public.calorimetry_record": "Calorimetry",
    "public.compositional_record": "Compositional Analysis",
    "public.fermentation_record": "Fermentation (Bioconversion)",
    "public.ftnir_record": "FT-NIR Spectroscopy",
    "public.gasification_record": "Gasification",
    "public.icp_record": "ICP Elemental Analysis",
    "public.pretreatment_record": "Pretreatment & Hydrolysis",
    "public.proximate_record": "Proximate Analysis",
    "public.ultimate_record": "Ultimate Analysis",
    "public.xrd_record": "XRD Crystallinity",
    "public.xrf_record": "XRF Elemental Analysis",
}


def _short_hash(text_val: str) -> str:
    return hashlib.sha256(text_val.encode("utf-8")).hexdigest()[:12]


def _resolve_reference_file(rel_path: str) -> Path:
    """Resolve a reference file relative to REPO_ROOT."""
    return REPO_ROOT / rel_path


def _parse_dotenv() -> dict[str, str]:
    """Read key-value pairs from `.env` at REPO_ROOT without mutating os.environ."""
    env_vals: dict[str, str] = {}
    dotenv_path = REPO_ROOT / ".env"
    if not dotenv_path.exists():
        return env_vals
    try:
        for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if "#" in v and not (v.startswith('"') or v.startswith("'")):
                v = v.split("#", 1)[0].strip()
            v = v.strip('"').strip("'")
            env_vals[k] = v
    except Exception:
        pass
    return env_vals


def load_db_reset_config() -> dict[str, dict[str, Any]]:
    """Parse connection defaults from `resources/config/db_reset.yaml` and `.env`."""
    from sqlalchemy.engine import make_url

    configs = deepcopy(DEFAULT_ENV_CONFIGS)
    dotenv_vals = _parse_dotenv()
    env_map = {**dotenv_vals, **os.environ}

    yaml_path = _resolve_reference_file("resources/config/db_reset.yaml")
    if yaml_path.exists():
        try:
            raw_text = yaml_path.read_text(encoding="utf-8")
            current_env = None
            env_pat = re.compile(r"^\s{2}(local|staging|production):\s*$")
            kv_pat = re.compile(r"^\s{4}([a-z_]+):\s*(.+?)\s*$")
            var_pat = re.compile(r"\$\{([A-Z0-9_]+):-([^}]+)\}")

            for line in raw_text.splitlines():
                m_env = env_pat.match(line)
                if m_env:
                    current_env = m_env.group(1)
                    continue
                if current_env:
                    m_kv = kv_pat.match(line)
                    if m_kv:
                        k, v = m_kv.group(1), m_kv.group(2)
                        m_var = var_pat.search(v)
                        if m_var:
                            env_name, default_val = m_var.group(1), m_var.group(2)
                            resolved = env_map.get(env_name, default_val)
                        else:
                            resolved = v
                        if k == "host":
                            configs[current_env]["host"] = (
                                "127.0.0.1"
                                if resolved in ("db", "localhost", "${POSTGRES_HOST:-db}")
                                else resolved
                            )
                        elif k == "port":
                            try:
                                configs[current_env]["port"] = int(resolved)
                            except ValueError:
                                pass
                        elif k == "database":
                            configs[current_env]["database"] = resolved
                        elif k == "postgres_user":
                            configs[current_env]["user"] = resolved
        except Exception:
            pass

    # Apply .env / environment overrides for local, staging, and production
    configs["local"]["host"] = "127.0.0.1"
    if "POSTGRES_PORT" in env_map:
        try:
            configs["local"]["port"] = int(env_map["POSTGRES_PORT"])
        except ValueError:
            pass
    if "POSTGRES_DB" in env_map:
        configs["local"]["database"] = env_map["POSTGRES_DB"]
    if "POSTGRES_USER" in env_map:
        configs["local"]["user"] = env_map["POSTGRES_USER"]
    if "POSTGRES_PASSWORD" in env_map:
        configs["local"]["password"] = env_map["POSTGRES_PASSWORD"]

    staging_url_str = env_map.get("AUDITOR_STAGING_DATABASE_URL") or env_map.get(
        "STAGING_DATABASE_URL"
    )
    if staging_url_str:
        try:
            u = make_url(staging_url_str)
            configs["staging"]["host"] = (
                "127.0.0.1"
                if (not u.host or u.host in ("localhost", "db"))
                else u.host
            )
            configs["staging"]["port"] = int(u.port or 5434)
            configs["staging"]["database"] = u.database or "biocirv-staging"
            configs["staging"]["user"] = u.username or "biocirv_user"
            configs["staging"]["password"] = u.password or ""
        except Exception:
            pass
    else:
        configs["staging"]["host"] = "127.0.0.1"
        if not configs["staging"].get("user"):
            configs["staging"]["user"] = "biocirv_user"

    if "DB_HOST_STAGING" in env_map and env_map["DB_HOST_STAGING"]:
        raw_stg_host = env_map["DB_HOST_STAGING"]
        configs["staging"]["host"] = (
            "127.0.0.1" if raw_stg_host in ("db", "localhost") else raw_stg_host
        )
    if "DB_PORT_STAGING" in env_map:
        try:
            configs["staging"]["port"] = int(env_map["DB_PORT_STAGING"])
        except ValueError:
            pass
    if "DB_NAME_STAGING" in env_map and env_map["DB_NAME_STAGING"]:
        configs["staging"]["database"] = env_map["DB_NAME_STAGING"]
    if "DB_USER_STAGING" in env_map and env_map["DB_USER_STAGING"]:
        configs["staging"]["user"] = env_map["DB_USER_STAGING"]
    if "DB_PASSWORD_STAGING" in env_map and env_map["DB_PASSWORD_STAGING"] != "":
        configs["staging"]["password"] = env_map["DB_PASSWORD_STAGING"]
    elif "BIOCIRV_STAGING_USER_PW" in env_map and env_map["BIOCIRV_STAGING_USER_PW"] != "":
        configs["staging"]["password"] = env_map["BIOCIRV_STAGING_USER_PW"]

    prod_url_str = env_map.get("AUDITOR_PRODUCTION_DATABASE_URL") or env_map.get(
        "AUDITOR_PROD_DATABASE_URL"
    )
    if prod_url_str:
        try:
            u = make_url(prod_url_str)
            configs["production"]["host"] = (
                "127.0.0.1"
                if (not u.host or u.host in ("localhost", "db"))
                else u.host
            )
            configs["production"]["port"] = int(u.port or 5435)
            configs["production"]["database"] = u.database or "biocirv-production"
            configs["production"]["user"] = u.username or "biocirv_user"
            configs["production"]["password"] = u.password or ""
        except Exception:
            pass
    else:
        configs["production"]["host"] = "127.0.0.1"
        if not configs["production"].get("user"):
            configs["production"]["user"] = "biocirv_user"

    if "DB_HOST_PROD" in env_map and env_map["DB_HOST_PROD"]:
        raw_prod_host = env_map["DB_HOST_PROD"]
        configs["production"]["host"] = (
            "127.0.0.1" if raw_prod_host in ("db", "localhost") else raw_prod_host
        )
    if "DB_PORT_PROD" in env_map:
        try:
            configs["production"]["port"] = int(env_map["DB_PORT_PROD"])
        except ValueError:
            pass
    if "DB_NAME_PROD" in env_map and env_map["DB_NAME_PROD"]:
        configs["production"]["database"] = env_map["DB_NAME_PROD"]
    if "DB_USER_PROD" in env_map and env_map["DB_USER_PROD"]:
        configs["production"]["user"] = env_map["DB_USER_PROD"]
    if "DB_PASSWORD_PROD" in env_map and env_map["DB_PASSWORD_PROD"] != "":
        configs["production"]["password"] = env_map["DB_PASSWORD_PROD"]
    elif "BIOCIRV_PROD_USER_PW" in env_map and env_map["BIOCIRV_PROD_USER_PW"] != "":
        configs["production"]["password"] = env_map["BIOCIRV_PROD_USER_PW"]
    elif "BIOCIRV_PRODUCTION_USER_PW" in env_map and env_map["BIOCIRV_PRODUCTION_USER_PW"] != "":
        configs["production"]["password"] = env_map["BIOCIRV_PRODUCTION_USER_PW"]

    return configs


def _compute_stats_from_values(vals: list[float]) -> dict[str, Any]:
    if not vals:
        return {"n": 0, "mean": 0.0, "sd": 0.0, "median": 0.0, "min": 0.0, "max": 0.0}
    n = len(vals)
    mean_v = statistics.mean(vals)
    sd_v = statistics.stdev(vals) if n >= 2 else 0.0
    med_v = statistics.median(vals)
    return {
        "n": n,
        "mean": round(mean_v, 4),
        "sd": round(sd_v, 4),
        "median": round(med_v, 4),
        "min": round(min(vals), 4),
        "max": round(max(vals), 4),
    }


def _normalize_pg_type(raw_type: str) -> str:
    """Normalize pg_catalog.format_type output to canonical SQL type strings."""
    t = str(raw_type).strip().lower()
    if t.startswith("character varying"):
        return "character varying"
    if t.startswith("numeric"):
        return "numeric"
    if t.endswith("geometry") or "geometry(" in t:
        return "geometry"
    if t.startswith("timestamp with time zone"):
        return "timestamp with time zone"
    if t.startswith("timestamp without time zone"):
        return "timestamp without time zone"
    return t


def _alembic_migration_index(rev_id: str) -> tuple[int, str]:
    """Resolve Alembic revision index and migration filename from alembic/versions."""
    versions_dir = REPO_ROOT / "alembic" / "versions"
    if not versions_dir.exists() or not rev_id or rev_id == "unknown":
        return (0, "unknown")
    files = sorted(versions_dir.glob("*.py"))
    for idx, fpath in enumerate(files, start=1):
        try:
            txt = fpath.read_text(encoding="utf-8")
            if f'revision: str = "{rev_id}"' in txt or f"revision = '{rev_id}'" in txt or f'revision = "{rev_id}"' in txt:
                m_num = re.match(r"^(\d{4})_", fpath.stem)
                mig_num = int(m_num.group(1)) if m_num else idx
                return (mig_num, fpath.stem)
        except Exception:
            continue
    m_rev = re.match(r"^(\d+)", str(rev_id).strip())
    if m_rev:
        return (int(m_rev.group(1)), rev_id)
    return (len(files), rev_id)


def _build_unmeasured_fingerprint(
    env_key: str, cfg: dict[str, Any], reason: str
) -> dict[str, Any]:
    """Return an honest, unmeasured fingerprint placeholder when an environment DB is unreachable."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tables_schema = {
        t_name: {
            "category": cat,
            "column_count": 0,
            "columns": [],
            "has_qc_pass": has_qc,
            "schema_hash": "unmeasured",
        }
        for t_name, cat, _, has_qc in CORE_TABLE_METADATA
    }
    mvs_schema = {}
    for v_name, v_cat, idx_cnt in ALL_19_VIEWS:
        schema_part, short_v = v_name.split(".", 1)
        mvs_schema[v_name] = {
            "schema": schema_part,
            "view_name": short_v,
            "category": v_cat,
            "definition_hash": "unmeasured",
            "column_count": 0,
            "columns": [],
            "column_schema_hash": "unmeasured",
            "is_populated": False,
            "is_stale": False,
            "stale_reason": f"Unmeasured ({reason})",
            "last_refreshed_utc": "unmeasured",
            "index_count": idx_cnt,
        }

    return {
        "environment": env_key,
        "label": cfg.get("label", env_key),
        "is_measured": False,
        "query_errors": [],
        "capture_mode": "unmeasured_offline",
        "capture_badge": f"Unmeasured — Proxy/DB Offline ({cfg['host']}:{cfg['port']}/{cfg['database']})",
        "unmeasured_reason": reason,
        "captured_at": now_iso,
        "connection": {
            "host": cfg["host"],
            "port": cfg["port"],
            "database": cfg["database"],
            "user": cfg["user"],
            "schemas": ["public", "ca_biositing", "data_portal"],
        },
        "layer1_schema": {
            "alembic_head": "unmeasured (offline)",
            "alembic_revision_id": "unmeasured",
            "alembic_migration_name": "unmeasured",
            "migration_index": 0,
            "table_count": 0,
            "total_columns": 0,
            "tables": tables_schema,
            "materialized_views": mvs_schema,
            "mv_freshness_summary": {
                "total_views": len(ALL_19_VIEWS),
                "populated_views": 0,
                "stale_views": 0,
                "stale_view_names": [],
                "definition_drifted_views": [],
                "last_mv_refresh_utc": "unmeasured",
                "refresh_lag_hours": 0.0,
                "needs_refresh_views": False,
            },
        },
        "layer2_row_counts": {
            "core_tables": {t_name: 0 for t_name, _, _, _ in CORE_TABLE_METADATA},
            "views": {v_name: 0 for v_name, _, _ in ALL_19_VIEWS},
            "totals": {
                "aim1_aim2_records": 0,
                "aim1_aim2_joined_observations": 0,
                "active_analytical_tables": 0,
                "core_entities": 0,
                "observations": 0,
                "all_core_tables": 0,
                "all_views": 0,
            },
        },
        "layer3_coverage_and_lineage": {
            "resource_analysis_matrix": {},
            "qc_pass_distribution": {
                t_name: {"pass": 0, "fail": 0, "other": 0, "total": 0, "pass_rate_pct": 0.0}
                for t_name in AIM1_AIM2_TABLES
            },
            "lineage_sets": {
                "resources": [],
                "active_analytical_resources": [],
                "field_samples": [],
                "prepared_samples": [],
                "experiments": [],
            },
        },
        "layer4_parameters_and_funnels": {
            "parameter_stats": {},
            "analysis_data_view_funnel": {
                "candidate_pool": 0,
                "removed_by_qc_fail": 0,
                "removed_by_resource_blacklist": 0,
                "removed_by_provider_blacklist": 0,
                "removed_by_ultimate_whitelist": 0,
                "removed_by_ultimate_value_gt_100": 0,
                "removed_by_icp_non_ppm_unit": 0,
                "unmapped_resource": 0,
                "final_row_count": 0,
                "expected_live_row_count": 0,
                "retention_ratio": 0.0,
            },
            "mv_biomass_composition_funnel": {
                "candidate_pool_all_record_rows": 0,
                "final_row_count": 0,
                "expected_live_row_count": 0,
                "retention_ratio": 0.0,
            },
        },
    }



def extract_live_fingerprint(
    env_key: str,
    base_dir: Path,
    host: str | None = None,
    port: int | None = None,
    dbname: str | None = None,
    user: str | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """Connect to a live PostgreSQL environment and extract its 4-layer fingerprint directly from SQL."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL

    configs = load_db_reset_config()
    cfg = deepcopy(configs.get(env_key, DEFAULT_ENV_CONFIGS.get(env_key, DEFAULT_ENV_CONFIGS["local"])))
    if host:
        cfg["host"] = host
    if port:
        cfg["port"] = int(port)
    if dbname:
        cfg["database"] = dbname
    if user:
        cfg["user"] = user
    if password is not None:
        cfg["password"] = password

    fp_dir = base_dir / "audit" / "output" / "env_fingerprints"
    fp_dir.mkdir(parents=True, exist_ok=True)
    out_path = fp_dir / f"{env_key}_fingerprint.json"

    url_obj = URL.create(
        drivername="postgresql+psycopg2",
        username=str(cfg.get("user") or "biocirv_user"),
        password=str(cfg.get("password") or ""),
        host=str(cfg.get("host") or "127.0.0.1"),
        port=int(cfg.get("port") or 5432),
        database=str(cfg.get("database") or "biocirv_db"),
    )
    print(f"[extract-env] Connecting to {env_key} ({cfg['host']}:{cfg['port']}/{cfg['database']})...")

    try:
        engine = create_engine(url_obj, pool_pre_ping=True, connect_args={"connect_timeout": 10})
        with engine.connect() as conn:
            query_errors: list[str] = []
            try:
                alembic_ver = (
                    conn.execute(text("SELECT version_num FROM public.alembic_version LIMIT 1")).scalar()
                    or "unknown"
                )
            except Exception:
                conn.rollback()
                alembic_ver = "unknown"

            try:
                table_count = (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.tables "
                            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
                        )
                    ).scalar()
                    or 0
                )
            except Exception as exc:
                conn.rollback()
                table_count = 0
                query_errors.append(f"layer1:information_schema.tables: {exc}")

            try:
                total_cols = (
                    conn.execute(
                        text("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = 'public'")
                    ).scalar()
                    or 0
                )
            except Exception as exc:
                conn.rollback()
                total_cols = 0
                query_errors.append(f"layer1:information_schema.columns: {exc}")

            tables_schema: dict[str, Any] = {}
            core_counts: dict[str, int] = {}
            table_columns_map: dict[str, set[str]] = {}
            for t_name, cat, default_cols, has_qc in CORE_TABLE_METADATA:
                try:
                    cols = conn.execute(
                        text(
                            "SELECT column_name, data_type FROM information_schema.columns "
                            "WHERE table_schema = 'public' AND table_name = :t ORDER BY ordinal_position"
                        ),
                        {"t": t_name},
                    ).all()
                except Exception as exc:
                    conn.rollback()
                    cols = []
                    query_errors.append(f"layer1:columns:{t_name}: {exc}")
                col_names = [str(c[0]) for c in cols]
                table_columns_map[t_name] = set(col_names)
                col_sig = ",".join(f"{c[0]}:{c[1]}" for c in cols)
                tables_schema[t_name] = {
                    "category": cat,
                    "column_count": len(cols) or default_cols,
                    "columns": col_names,
                    "has_qc_pass": "qc_pass" in table_columns_map[t_name] if cols else has_qc,
                    "schema_hash": _short_hash(f"{t_name}:{col_sig}"),
                }
                try:
                    raw_cnt = conn.execute(text(f"SELECT COUNT(*) FROM public.{t_name}")).scalar()
                    cnt = int(raw_cnt) if raw_cnt is not None else 0
                except Exception as exc:
                    conn.rollback()
                    cnt = -1
                    query_errors.append(f"table:{t_name}: {exc}")
                    tables_schema[t_name]["query_error"] = str(exc)
                core_counts[t_name] = int(cnt)

            # Views & Materialized Views + Column Schema Guard Introspection
            try:
                view_cols_rows = conn.execute(
                    text(
                        "SELECT n.nspname AS schema_name, c.relname AS view_name, "
                        "a.attnum AS ordinal_position, a.attname AS column_name, "
                        "pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type "
                        "FROM pg_catalog.pg_attribute a "
                        "JOIN pg_catalog.pg_class c ON a.attrelid = c.oid "
                        "JOIN pg_catalog.pg_namespace n ON c.relnamespace = n.oid "
                        "WHERE n.nspname IN ('ca_biositing', 'data_portal') "
                        "AND c.relkind IN ('v', 'm') "
                        "AND a.attnum > 0 AND NOT a.attisdropped "
                        "ORDER BY n.nspname, c.relname, a.attnum"
                    )
                ).all()
            except Exception as exc:
                conn.rollback()
                view_cols_rows = []
                query_errors.append(f"layer1:view_columns: {exc}")
            live_view_cols: dict[str, list[dict[str, Any]]] = {}
            for sch_n, vw_n, _, col_n, dtype in view_cols_rows:
                qk = f"{sch_n}.{vw_n}"
                lst = live_view_cols.setdefault(qk, [])
                lst.append(
                    {
                        "ordinal_position": len(lst) + 1,
                        "column_name": str(col_n),
                        "data_type": _normalize_pg_type(str(dtype)),
                    }
                )

            try:
                mvs_rows = conn.execute(
                    text(
                        "SELECT schemaname, matviewname, ispopulated, definition "
                        "FROM pg_matviews WHERE schemaname IN ('ca_biositing', 'data_portal') "
                        "ORDER BY schemaname, matviewname"
                    )
                ).all()
            except Exception as exc:
                conn.rollback()
                mvs_rows = []
                query_errors.append(f"layer1:pg_matviews: {exc}")
            mvs_by_qname = {f"{r[0]}.{r[1]}": (r[0], r[1], bool(r[2]), str(r[3] or "")) for r in mvs_rows}

            mvs_schema: dict[str, Any] = {}
            view_counts: dict[str, int] = {}
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

            for v_name, v_cat, _ in ALL_19_VIEWS:
                sch_part, vw_part = v_name.split(".", 1)
                mv_meta = mvs_by_qname.get(v_name)
                is_pop = mv_meta[2] if mv_meta else False
                defn = mv_meta[3] if mv_meta else ""
                view_err: str | None = None
                try:
                    raw_v_cnt = conn.execute(text(f"SELECT COUNT(*) FROM {v_name}")).scalar()
                    cnt = int(raw_v_cnt) if raw_v_cnt is not None else 0
                except Exception as exc:
                    conn.rollback()
                    cnt = -1
                    view_err = str(exc)
                    query_errors.append(f"view:{v_name}: {exc}")
                view_counts[v_name] = int(cnt)
                col_objs = live_view_cols.get(v_name, [])
                col_sig = "|".join(f"{c['column_name']}:{c['data_type']}" for c in col_objs)
                col_hash = _short_hash(f"{v_name}:cols:{col_sig}") if col_objs else "missing"
                mv_entry: dict[str, Any] = {
                    "schema": sch_part,
                    "view_name": vw_part,
                    "category": v_cat,
                    "definition_hash": _short_hash(defn) if defn else "missing",
                    "column_count": len(col_objs),
                    "columns": col_objs,
                    "column_schema_hash": col_hash,
                    "col_schema_hash": col_hash,
                    "is_populated": bool(is_pop),
                    "is_stale": False,
                    "stale_reason": "",
                    "last_refreshed_utc": now_iso,
                    "index_count": 1,
                }
                if view_err is not None:
                    mv_entry["query_error"] = view_err
                mvs_schema[v_name] = mv_entry

            # Layer 3: QC distribution across AIM1_AIM2_TABLES
            qc_enriched: dict[str, Any] = {}
            for t_name in AIM1_AIM2_TABLES:
                t_cols = table_columns_map.get(t_name, set())
                dist = {"pass": 0, "fail": 0, "other": 0}
                if "qc_pass" in t_cols:
                    try:
                        rows_qc = conn.execute(
                            text(
                                f"SELECT LOWER(COALESCE(CAST(qc_pass AS TEXT), 'other')), COUNT(*) "
                                f"FROM public.{t_name} GROUP BY 1"
                            )
                        ).all()
                        for k_qc, c_qc in rows_qc:
                            k_str = str(k_qc or "other").lower()
                            if k_str in ("pass", "true", "t", "1"):
                                dist["pass"] += int(c_qc)
                            elif k_str in ("fail", "false", "f", "0"):
                                dist["fail"] += int(c_qc)
                            else:
                                dist["other"] += int(c_qc)
                    except Exception as exc:
                        conn.rollback()
                        query_errors.append(f"layer3:qc_pass:{t_name}: {exc}")
                else:
                    dist["other"] = max(core_counts.get(t_name, 0), 0)
                tot = dist["pass"] + dist["fail"] + dist["other"]
                qc_enriched[t_name] = {
                    **dist,
                    "total": tot,
                    "pass_rate_pct": round((dist["pass"] / tot) * 100.0, 2) if tot > 0 else 0.0,
                }

            # Lineage sets
            try:
                res_names = [
                    str(r[0])
                    for r in conn.execute(
                        text("SELECT name FROM public.resource WHERE name IS NOT NULL ORDER BY name")
                    ).all()
                    if r[0]
                ]
            except Exception as exc:
                conn.rollback()
                res_names = []
                query_errors.append(f"layer3:lineage:resource: {exc}")

            try:
                fs_list = [
                    dict(r)
                    for r in conn.execute(
                        text(
                            "SELECT fs.name, COALESCE(r.name, 'Unassigned') AS resource_name, "
                            "COALESCE(p.codename, 'unknown') AS provider "
                            "FROM public.field_sample fs "
                            "LEFT JOIN public.resource r ON fs.resource_id = r.id "
                            "LEFT JOIN public.provider p ON fs.provider_id = p.id "
                            "WHERE fs.name IS NOT NULL ORDER BY fs.name"
                        )
                    )
                    .mappings()
                    .all()
                ]
            except Exception as exc:
                conn.rollback()
                fs_list = []
                query_errors.append(f"layer3:lineage:field_sample: {exc}")

            try:
                ps_list = [
                    dict(r)
                    for r in conn.execute(
                        text(
                            "SELECT ps.name, COALESCE(r.name, 'Unassigned') AS resource_name, "
                            "COALESCE(fs.name, 'Unassigned') AS field_sample, "
                            "COALESCE(pm.name, 'N/A') AS prep_method, "
                            "COALESCE(p.codename, 'unknown') AS provider "
                            "FROM public.prepared_sample ps "
                            "LEFT JOIN public.field_sample fs ON ps.field_sample_id = fs.id "
                            "LEFT JOIN public.resource r ON fs.resource_id = r.id "
                            "LEFT JOIN public.provider p ON fs.provider_id = p.id "
                            "LEFT JOIN public.preparation_method pm ON ps.prep_method_id = pm.id "
                            "WHERE ps.name IS NOT NULL ORDER BY ps.name"
                        )
                    )
                    .mappings()
                    .all()
                ]
            except Exception as exc:
                conn.rollback()
                ps_list = []
                query_errors.append(f"layer3:lineage:prepared_sample: {exc}")

            try:
                exp_list = [
                    str(r[0])
                    for r in conn.execute(
                        text("SELECT name FROM public.experiment WHERE name IS NOT NULL ORDER BY name")
                    ).all()
                    if r[0]
                ]
            except Exception as exc:
                conn.rollback()
                exp_list = []
                query_errors.append(f"layer3:lineage:experiment: {exc}")

            # Layer 3 Resource x Analysis Matrix & Layer 4 Parameter Stats from live analytical tables
            resource_matrix: dict[str, dict[str, Any]] = {}
            param_buckets: dict[tuple[str, str], dict[str, Any]] = {}
            total_joined_obs = 0
            cand_pool = 0
            rem_qc_fail = 0
            rem_res_bl = 0
            rem_prov_bl = 0
            rem_ult_wl = 0
            rem_ult_gt100 = 0
            rem_icp_unit = 0
            unmapped_res = 0

            excluded_resources = {
                "#n/a",
                "alfalfa",
                "sargassum",
                "lab media",
                "blend",
                "control",
                "blank",
            }
            excluded_providers = {"jaguar", "usda"}
            ultimate_whitelist = {"c", "h", "o", "n", "s", "carbon", "hydrogen", "oxygen", "nitrogen", "sulfur"}

            for tbl_name, at_label in ANALYTICAL_TABLE_LABELS.items():
                short_tbl = tbl_name.split(".")[-1]
                t_cols = table_columns_map.get(short_tbl, set())
                if not t_cols:
                    continue

                has_res_id = "resource_id" in t_cols
                has_ps_id = "prepared_sample_id" in t_cols
                has_qc_col = "qc_pass" in t_cols
                has_upd = "updated_at" in t_cols
                has_cre = "created_at" in t_cols
                has_rec_id = "record_id" in t_cols

                if has_res_id and has_ps_id:
                    res_join = (
                        "LEFT JOIN public.prepared_sample ps ON rec.prepared_sample_id = ps.id "
                        "LEFT JOIN public.field_sample fs ON ps.field_sample_id = fs.id "
                        "LEFT JOIN public.resource r ON COALESCE(rec.resource_id, fs.resource_id) = r.id "
                        "LEFT JOIN public.provider prov ON fs.provider_id = prov.id "
                    )
                elif has_ps_id:
                    res_join = (
                        "LEFT JOIN public.prepared_sample ps ON rec.prepared_sample_id = ps.id "
                        "LEFT JOIN public.field_sample fs ON ps.field_sample_id = fs.id "
                        "LEFT JOIN public.resource r ON fs.resource_id = r.id "
                        "LEFT JOIN public.provider prov ON fs.provider_id = prov.id "
                    )
                elif has_res_id:
                    res_join = "LEFT JOIN public.resource r ON rec.resource_id = r.id "
                else:
                    res_join = ""

                ps_name_expr = "ps.name" if has_ps_id else "NULL"
                prov_expr = "LOWER(COALESCE(prov.codename, ''))" if has_ps_id else "''"
                res_name_expr = "COALESCE(r.name, 'Unassigned')" if (has_res_id or has_ps_id) else "'Unassigned'"
                qc_expr = "LOWER(COALESCE(CAST(rec.qc_pass AS TEXT), 'other'))" if has_qc_col else "'other'"
                rec_id_expr = "CAST(rec.record_id AS TEXT)" if has_rec_id else "CAST(rec.id AS TEXT)"
                if has_upd and has_cre:
                    ts_expr = "CAST(COALESCE(rec.updated_at, rec.created_at) AS TEXT)"
                elif has_upd:
                    ts_expr = "CAST(rec.updated_at AS TEXT)"
                elif has_cre:
                    ts_expr = "CAST(rec.created_at AS TEXT)"
                else:
                    ts_expr = "NULL"

                # 1) Query record-level lineage & QC per resource for this table
                rec_sql = (
                    f"SELECT {res_name_expr} AS resource_name, "
                    f"{rec_id_expr} AS rec_key, "
                    f"{qc_expr} AS qc_val, "
                    f"{ps_name_expr} AS ps_name, "
                    f"{ts_expr} AS ts_val "
                    f"FROM public.{short_tbl} rec "
                    f"{res_join}"
                )
                try:
                    rec_rows = conn.execute(text(rec_sql)).all()
                except Exception as exc:
                    conn.rollback()
                    rec_rows = []
                    query_errors.append(f"record_lineage:{short_tbl}: {exc}")
                by_res: dict[str, dict[str, Any]] = {}
                for r_name, rec_key, qc_val, ps_name, ts_val in rec_rows:
                    r_str = str(r_name or "Unassigned")
                    bucket = by_res.setdefault(
                        r_str,
                        {
                            "count": 0,
                            "rec_keys": set(),
                            "qc_pass": 0,
                            "qc_fail": 0,
                            "qc_other": 0,
                            "ps_names": set(),
                            "max_ts": None,
                        },
                    )
                    bucket["count"] += 1
                    if rec_key:
                        bucket["rec_keys"].add(str(rec_key))
                    q_s = str(qc_val or "other").lower()
                    if q_s in ("pass", "true", "t", "1"):
                        bucket["qc_pass"] += 1
                    elif q_s in ("fail", "false", "f", "0"):
                        bucket["qc_fail"] += 1
                    else:
                        bucket["qc_other"] += 1
                    if ps_name:
                        bucket["ps_names"].add(str(ps_name))
                    if ts_val and (bucket["max_ts"] is None or str(ts_val) > str(bucket["max_ts"])):
                        bucket["max_ts"] = str(ts_val)

                # 2) Query joined observations for parameter_stats & funnel
                obs_sql = (
                    f"SELECT {res_name_expr} AS resource_name, "
                    f"{prov_expr} AS provider_code, "
                    f"{qc_expr} AS qc_val, "
                    f"COALESCE(p.name, 'unknown') AS param_name, "
                    f"COALESCE(u.name, 'dimensionless') AS unit_name, "
                    f"o.value AS val_num "
                    f"FROM public.{short_tbl} rec "
                    f"{res_join} "
                    f"JOIN public.observation o ON CAST(o.record_id AS TEXT) = {rec_id_expr} "
                    f"LEFT JOIN public.parameter p ON o.parameter_id = p.id "
                    f"LEFT JOIN public.unit u ON o.unit_id = u.id "
                    f"WHERE o.value IS NOT NULL"
                )
                try:
                    obs_rows = conn.execute(text(obs_sql)).all()
                except Exception as exc:
                    conn.rollback()
                    obs_rows = []
                    query_errors.append(f"observation_join:{short_tbl}: {exc}")
                total_joined_obs += len(obs_rows)

                for r_name, prov_code, qc_val, param_name, unit_name, val_num in obs_rows:
                    try:
                        v_float = float(val_num)
                    except (TypeError, ValueError):
                        continue
                    r_str = str(r_name or "Unassigned")
                    p_str = str(param_name or "unknown").strip()
                    u_str = str(unit_name or "dimensionless").strip()
                    q_s = str(qc_val or "other").lower()
                    is_fail = q_s in ("fail", "false", "f", "0")

                    pk_tuple = (at_label, p_str.lower())
                    p_entry = param_buckets.setdefault(
                        pk_tuple,
                        {
                            "analysis_type": at_label,
                            "parameter_name": p_str.lower(),
                            "unit": u_str,
                            "qc_vals": [],
                            "raw_vals": [],
                        },
                    )
                    p_entry["raw_vals"].append(v_float)
                    if not is_fail:
                        p_entry["qc_vals"].append(v_float)

                    # Funnel accounting
                    cand_pool += 1
                    if is_fail:
                        rem_qc_fail += 1
                    elif r_str == "Unassigned":
                        unmapped_res += 1
                    elif r_str.lower() in excluded_resources:
                        rem_res_bl += 1
                    elif str(prov_code or "").lower() in excluded_providers:
                        rem_prov_bl += 1
                    elif short_tbl == "ultimate_record" and p_str.lower() not in ultimate_whitelist:
                        rem_ult_wl += 1
                    elif short_tbl == "ultimate_record" and v_float > 100.0:
                        rem_ult_gt100 += 1
                    elif short_tbl == "icp_record" and u_str.lower() not in ("ppm", "mg/kg"):
                        rem_icp_unit += 1

                for r_str, b_data in by_res.items():
                    res_cell = resource_matrix.setdefault(r_str, {})
                    sorted_ids = sorted(b_data["rec_keys"])
                    sorted_ps = sorted(b_data["ps_names"])
                    res_cell[at_label] = {
                        "count": b_data["count"],
                        "unique_record_count": len(sorted_ids),
                        "qc_pass": b_data["qc_pass"],
                        "qc_fail": b_data["qc_fail"],
                        "qc_other": b_data["qc_other"],
                        "record_ids_sample": sorted_ids[:8],
                        "prepared_samples": sorted_ps[:12],
                        "record_hash": _short_hash("|".join(sorted_ids)) if sorted_ids else "empty",
                        "last_updated": b_data["max_ts"],
                    }

            # Fill 0-cells for active resources across all 10 analysis types
            active_res_names = sorted(r for r in resource_matrix.keys() if r != "Unassigned")
            all_at_labels = sorted(set(ANALYTICAL_TABLE_LABELS.values()))
            for r_str in active_res_names:
                for at_lbl in all_at_labels:
                    resource_matrix[r_str].setdefault(
                        at_lbl,
                        {
                            "count": 0,
                            "unique_record_count": 0,
                            "qc_pass": 0,
                            "qc_fail": 0,
                            "qc_other": 0,
                            "record_ids_sample": [],
                            "prepared_samples": [],
                            "record_hash": "empty",
                            "last_updated": None,
                        },
                    )

            # Finalize parameter_stats
            param_stats_out: dict[str, Any] = {}
            for (at_lbl, p_name_low), p_data in sorted(param_buckets.items()):
                key_str = f"{at_lbl}::{p_name_low}"
                qc_s = _compute_stats_from_values(p_data["qc_vals"])
                raw_s = _compute_stats_from_values(p_data["raw_vals"])
                param_stats_out[key_str] = {
                    "analysis_type": at_lbl,
                    "parameter_name": p_name_low,
                    "unit": p_data["unit"],
                    **qc_s,
                    "raw_n": raw_s["n"],
                    "raw_mean": raw_s["mean"],
                }

            adv_final = max(view_counts.get("ca_biositing.analysis_data_view", 0), 0)
            mv_comp_final = max(view_counts.get("data_portal.mv_biomass_composition", 0), 0)
            aim1_aim2_total = sum(max(core_counts.get(t, 0), 0) for t in AIM1_AIM2_TABLES)
            active_at_count = sum(1 for t in AIM1_AIM2_TABLES if core_counts.get(t, 0) > 0)
            core_ent_total = sum(
                max(core_counts.get(t, 0), 0)
                for t, cat, _, _ in CORE_TABLE_METADATA
                if cat == "Core Lineage & Samples"
            )

            mig_idx, mig_name = _alembic_migration_index(alembic_ver)
            fp = {
                "environment": env_key,
                "label": cfg.get("label", env_key.title()),
                "is_measured": True,
                "captured_at": now_iso,
                "capture_mode": "live_db",
                "capture_badge": f"Live DB Extracted ({cfg['host']}:{cfg['port']}/{cfg['database']})",
                "query_errors": query_errors,
                "connection": {
                    "host": cfg["host"],
                    "port": cfg["port"],
                    "database": cfg["database"],
                    "user": cfg["user"],
                    "proxy_note": cfg.get("proxy_note", ""),
                },
                "layer1_schema": {
                    "alembic_head": f"{mig_name} ({alembic_ver})" if mig_name != alembic_ver else f"{alembic_ver} (live)",
                    "alembic_revision_id": alembic_ver,
                    "alembic_migration_name": mig_name,
                    "migration_index": int(mig_idx),
                    "missing_migrations": [],
                    "table_count": int(table_count),
                    "public_table_count": int(table_count),
                    "total_columns": int(total_cols),
                    "public_column_count": int(total_cols),
                    "tables": tables_schema,
                    "materialized_views": mvs_schema,
                    "mv_freshness_summary": {
                        "total_views": len(ALL_19_VIEWS),
                        "fresh_views": sum(1 for v in mvs_schema.values() if not v.get("is_stale")),
                        "stale_views": sum(1 for v in mvs_schema.values() if v.get("is_stale")),
                        "stale_view_names": [k for k, v in mvs_schema.items() if v.get("is_stale")],
                        "definition_drifted_views": [],
                    },
                },
                "layer2_row_counts": {
                    "core_tables": core_counts,
                    "views": view_counts,
                    "totals": {
                        "aim1_aim2_records": aim1_aim2_total,
                        "aim1_aim2_joined_observations": total_joined_obs,
                        "active_analytical_tables": active_at_count,
                        "core_entities": core_ent_total,
                        "observations": max(core_counts.get("observation", 0), 0),
                        "all_core_tables": sum(max(v, 0) for v in core_counts.values()),
                        "all_views": sum(max(v, 0) for v in view_counts.values()),
                    },
                },
                "layer3_coverage_and_lineage": {
                    "resource_analysis_matrix": resource_matrix,
                    "qc_pass_distribution": qc_enriched,
                    "lineage_sets": {
                        "resources": res_names,
                        "active_analytical_resources": active_res_names,
                        "field_samples": fs_list,
                        "prepared_samples": ps_list,
                        "experiments": exp_list,
                    },
                },
                "layer4_parameters_and_funnels": {
                    "parameter_stats": param_stats_out,
                    "analysis_data_view_funnel": {
                        "candidate_pool": cand_pool,
                        "removed_by_qc_fail": rem_qc_fail,
                        "removed_by_resource_blacklist": rem_res_bl,
                        "removed_by_provider_blacklist": rem_prov_bl,
                        "removed_by_ultimate_whitelist": rem_ult_wl,
                        "removed_by_ultimate_value_gt_100": rem_ult_gt100,
                        "removed_by_icp_non_ppm_unit": rem_icp_unit,
                        "unmapped_resource": unmapped_res,
                        "final_row_count": adv_final,
                        "expected_live_row_count": adv_final,
                        "retention_ratio": round(adv_final / cand_pool, 4) if cand_pool > 0 else 0.0,
                    },
                    "mv_biomass_composition_funnel": {
                        "candidate_pool_all_record_rows": aim1_aim2_total,
                        "final_row_count": mv_comp_final,
                        "expected_live_row_count": mv_comp_final,
                        "retention_ratio": round(mv_comp_final / aim1_aim2_total, 4)
                        if aim1_aim2_total > 0
                        else 0.0,
                    },
                },
            }
            out_path.write_text(json.dumps(fp, indent=2), encoding="utf-8")
            print(f"[extract-env] Wrote live fingerprint to {out_path} ({out_path.stat().st_size:,} bytes)")
            return fp
    except Exception as exc:
        print(f"[extract-env] WARNING: Could not connect to {env_key} ({exc}). Writing unmeasured fingerprint.")
        fp = _build_unmeasured_fingerprint(env_key, cfg, str(exc))
        out_path.write_text(json.dumps(fp, indent=2), encoding="utf-8")
        return fp


def compute_pair_comparison(fp_a: dict[str, Any], fp_b: dict[str, Any]) -> dict[str, Any]:
    """Compare two environment fingerprints (A = Reference/Source, B = Target/Comparison)."""
    env_a, env_b = fp_a["environment"], fp_b["environment"]
    meas_a = bool(fp_a.get("is_measured", fp_a.get("capture_mode") == "live_db"))
    meas_b = bool(fp_b.get("is_measured", fp_b.get("capture_mode") == "live_db"))
    both_measured = meas_a and meas_b

    s1_a, s1_b = fp_a["layer1_schema"], fp_b["layer1_schema"]
    r2_a, r2_b = fp_a["layer2_row_counts"], fp_b["layer2_row_counts"]
    c3_a, c3_b = fp_a["layer3_coverage_and_lineage"], fp_b["layer3_coverage_and_lineage"]
    p4_a, p4_b = fp_a["layer4_parameters_and_funnels"], fp_b["layer4_parameters_and_funnels"]

    rev_match = both_measured and (s1_a["alembic_revision_id"] == s1_b["alembic_revision_id"])
    rev_lag = (s1_a.get("migration_index") or 0) - (s1_b.get("migration_index") or 0) if both_measured else 0

    table_diffs = []
    synced_tables = 0
    for t_name, cat, _, _ in CORE_TABLE_METADATA:
        cnt_a = r2_a["core_tables"].get(t_name, 0)
        cnt_b = r2_b["core_tables"].get(t_name, 0)
        has_count_err = cnt_a < 0 or cnt_b < 0
        delta = (cnt_a - cnt_b) if (both_measured and not has_count_err) else 0
        pct = (
            round((delta / cnt_b) * 100.0, 2)
            if (both_measured and not has_count_err and cnt_b > 0)
            else (100.0 if (both_measured and not has_count_err and cnt_a > 0) else 0.0)
        )
        hash_a = s1_a["tables"].get(t_name, {}).get("schema_hash", "")
        hash_b = s1_b["tables"].get(t_name, {}).get("schema_hash", "")
        if not both_measured:
            status = "UNMEASURED"
        elif has_count_err:
            status = "QUERY ERROR"
        elif delta == 0 and hash_a == hash_b:
            status = "SYNCED"
            synced_tables += 1
        elif delta > 0:
            status = f"{env_a.upper()} AHEAD"
        elif delta < 0:
            status = f"{env_b.upper()} AHEAD"
        else:
            status = "SCHEMA DRIFT"
        table_diffs.append(
            {
                "object_type": "table",
                "schema": "public",
                "name": t_name,
                "category": cat,
                "count_a": cnt_a,
                "count_b": cnt_b,
                "delta": delta,
                "pct_diff": pct,
                "hash_match": both_measured and (hash_a == hash_b),
                "status": status,
            }
        )

    view_diffs = []
    synced_views = 0
    view_guard_items = []
    views_passing_guard = 0
    total_view_cols_checked = 0
    total_col_mismatches = 0

    for v_name, v_cat, _ in ALL_19_VIEWS:
        cnt_a = r2_a["views"].get(v_name, 0)
        cnt_b = r2_b["views"].get(v_name, 0)
        has_view_count_err = cnt_a < 0 or cnt_b < 0
        delta = (cnt_a - cnt_b) if (both_measured and not has_view_count_err) else 0
        pct = (
            round((delta / cnt_b) * 100.0, 2)
            if (both_measured and not has_view_count_err and cnt_b > 0)
            else (100.0 if (both_measured and not has_view_count_err and cnt_a > 0) else 0.0)
        )
        mv_a = s1_a["materialized_views"].get(v_name, {})
        mv_b = s1_b["materialized_views"].get(v_name, {})
        stale_b = bool(mv_b.get("is_stale", False)) if both_measured else False
        hash_match = both_measured and (mv_a.get("definition_hash") == mv_b.get("definition_hash"))

        canon_cols = [
            {"ordinal_position": idx + 1, "column_name": cn, "data_type": _normalize_pg_type(dt)}
            for idx, (cn, dt) in enumerate(CANONICAL_VIEW_SCHEMAS.get(v_name, []))
        ]
        cols_a = mv_a.get("columns") if meas_a else []
        cols_b = mv_b.get("columns") if meas_b else []
        map_canon = {c["column_name"]: c for c in canon_cols}
        map_a = {c["column_name"]: c for c in (cols_a or [])}
        map_b = {c["column_name"]: c for c in (cols_b or [])}

        all_col_names = list(
            dict.fromkeys(
                [c["column_name"] for c in canon_cols]
                + [c["column_name"] for c in (cols_a or [])]
                + [c["column_name"] for c in (cols_b or [])]
            )
        )
        col_details = []
        missing_in_a = []
        missing_in_b = []
        type_mismatches = []

        for idx_c, col_name in enumerate(all_col_names):
            ca = map_a.get(col_name)
            cb = map_b.get(col_name)
            cc = map_canon.get(col_name)
            ta = _normalize_pg_type(ca["data_type"]) if ca else ("UNMEASURED" if not meas_a else "MISSING")
            tb = _normalize_pg_type(cb["data_type"]) if cb else ("UNMEASURED" if not meas_b else "MISSING")
            tc = _normalize_pg_type(cc["data_type"]) if cc else ta
            pos_a = ca["ordinal_position"] if ca else None
            pos_b = cb["ordinal_position"] if cb else None
            pos_c = cc["ordinal_position"] if cc else (idx_c + 1)

            if not both_measured:
                col_status = "UNMEASURED"
            elif not ca:
                missing_in_a.append(col_name)
                col_status = f"MISSING IN {env_a.upper()}"
            elif not cb:
                missing_in_b.append(col_name)
                col_status = f"MISSING IN {env_b.upper()}"
            elif ta != tb or ta != tc or tb != tc:
                type_mismatches.append(
                    {
                        "column_name": col_name,
                        "canonical_type": tc,
                        "type_a": ta,
                        "type_b": tb,
                    }
                )
                col_status = "TYPE MISMATCH"
            elif pos_a != pos_b:
                col_status = "ORDINAL SHIFT"
            else:
                col_status = "EXACT MATCH"

            col_details.append(
                {
                    "ordinal_position": pos_c,
                    "column_name": col_name,
                    "canonical_type": tc,
                    "type_a": ta,
                    "type_b": tb,
                    "pos_a": pos_a,
                    "pos_b": pos_b,
                    "status": col_status,
                    "match": col_status == "EXACT MATCH",
                }
            )

        total_view_cols_checked += len(all_col_names)
        view_col_mismatch_cnt = sum(1 for cd in col_details if not cd["match"]) if both_measured else 0
        total_col_mismatches += view_col_mismatch_cnt
        col_schema_match = both_measured and (view_col_mismatch_cnt == 0)
        if col_schema_match:
            views_passing_guard += 1

        col_sig_a = "|".join(f"{c['column_name']}:{c['data_type']}" for c in (cols_a or []))
        col_sig_b = "|".join(f"{c['column_name']}:{c['data_type']}" for c in (cols_b or []))
        col_hash_a = (
            mv_a.get("column_schema_hash")
            or (_short_hash(f"{v_name}:cols:{col_sig_a}") if cols_a else "unmeasured")
        )
        col_hash_b = (
            mv_b.get("column_schema_hash")
            or (_short_hash(f"{v_name}:cols:{col_sig_b}") if cols_b else "unmeasured")
        )

        if not both_measured:
            status = "UNMEASURED"
        elif has_view_count_err:
            status = "QUERY ERROR"
        elif not col_schema_match:
            status = "VIEW SCHEMA MISMATCH"
        elif stale_b:
            status = "MV STALE"
        elif delta == 0 and hash_match:
            status = "SYNCED"
            synced_views += 1
        elif delta > 0:
            status = f"{env_b.upper()} BEHIND" if env_b == "production" else f"{env_a.upper()} AHEAD"
        elif delta < 0:
            status = f"{env_b.upper()} AHEAD"
        else:
            status = "DEF DRIFT"

        view_diffs.append(
            {
                "object_type": "view",
                "schema": v_name.split(".")[0],
                "name": v_name,
                "category": v_cat,
                "count_a": cnt_a,
                "count_b": cnt_b,
                "delta": delta,
                "pct_diff": pct,
                "hash_match": hash_match,
                "col_schema_match": col_schema_match,
                "col_count_a": len(cols_a or []),
                "col_count_b": len(cols_b or []),
                "col_schema_hash_a": col_hash_a,
                "col_schema_hash_b": col_hash_b,
                "is_stale_b": stale_b,
                "stale_reason": mv_b.get("stale_reason", ""),
                "status": status,
            }
        )

        view_guard_items.append(
            {
                "view_name": v_name,
                "schema": v_name.split(".")[0],
                "short_name": v_name.split(".", 1)[1],
                "category": v_cat,
                "col_count_canonical": len(canon_cols),
                "col_count_a": len(cols_a or []),
                "col_count_b": len(cols_b or []),
                "col_schema_hash_a": col_hash_a,
                "col_schema_hash_b": col_hash_b,
                "col_schema_match": col_schema_match,
                "mismatch_count": view_col_mismatch_cnt,
                "missing_in_a": missing_in_a,
                "missing_in_b": missing_in_b,
                "type_mismatches": type_mismatches,
                "columns": col_details,
                "guard_status": "UNMEASURED" if not both_measured else ("PASS" if col_schema_match else "FAIL"),
            }
        )

    view_schema_guard = {
        "total_views": len(ALL_19_VIEWS),
        "ca_biositing_views": sum(1 for v, _, _ in ALL_19_VIEWS if v.startswith("ca_biositing.")),
        "data_portal_views": sum(1 for v, _, _ in ALL_19_VIEWS if v.startswith("data_portal.")),
        "views_passing_guard": views_passing_guard if both_measured else 0,
        "views_failing_guard": (len(ALL_19_VIEWS) - views_passing_guard) if both_measured else 0,
        "total_columns_checked": total_view_cols_checked if both_measured else 0,
        "total_column_mismatches": total_col_mismatches if both_measured else 0,
        "all_views_match": both_measured and (views_passing_guard == len(ALL_19_VIEWS)),
        "guard_status": "UNMEASURED"
        if not both_measured
        else ("PASS" if views_passing_guard == len(ALL_19_VIEWS) else "FAIL"),
        "views": view_guard_items,
    }

    def _set_diff(list_a: list[Any], list_b: list[Any], key_fn=lambda x: x):
        map_a = {key_fn(x): x for x in list_a}
        map_b = {key_fn(x): x for x in list_b}
        keys_a, keys_b = set(map_a.keys()), set(map_b.keys())
        only_a = [map_a[k] for k in sorted(keys_a - keys_b)]
        only_b = [map_b[k] for k in sorted(keys_b - keys_a)]
        shared = sorted(keys_a & keys_b)
        return {
            "count_a": len(keys_a),
            "count_b": len(keys_b),
            "shared_count": len(shared),
            "only_in_a": only_a,
            "only_in_b": only_b,
        }

    lineage_diff = {
        "resources": _set_diff(c3_a["lineage_sets"]["resources"], c3_b["lineage_sets"]["resources"]),
        "field_samples": _set_diff(
            c3_a["lineage_sets"]["field_samples"],
            c3_b["lineage_sets"]["field_samples"],
            key_fn=lambda x: x["name"],
        ),
        "prepared_samples": _set_diff(
            c3_a["lineage_sets"]["prepared_samples"],
            c3_b["lineage_sets"]["prepared_samples"],
            key_fn=lambda x: x["name"],
        ),
        "experiments": _set_diff(
            c3_a["lineage_sets"]["experiments"], c3_b["lineage_sets"]["experiments"]
        ),
    }

    param_shifts = []
    all_param_keys = sorted(set(p4_a["parameter_stats"].keys()) | set(p4_b["parameter_stats"].keys()))
    flagged_5pct_count = 0
    for pk in all_param_keys:
        pa = p4_a["parameter_stats"].get(pk)
        pb = p4_b["parameter_stats"].get(pk)
        if not pa and not pb:
            continue
        at_name = (pa or pb)["analysis_type"]
        p_name = (pa or pb)["parameter_name"]
        unit_str = (pa or pb)["unit"]
        na = pa["n"] if pa else 0
        nb = pb["n"] if pb else 0
        ma = pa["mean"] if pa else 0.0
        mb = pb["mean"] if pb else 0.0
        med_a = pa["median"] if pa else 0.0
        med_b = pb["median"] if pb else 0.0
        if not both_measured:
            pct_shift = 0.0
            flagged = False
        elif nb == 0 and na > 0:
            pct_shift = 100.0
            flagged = True
        elif mb != 0:
            pct_shift = round(((ma - mb) / abs(mb)) * 100.0, 2)
            flagged = abs(pct_shift) > 5.0
        else:
            pct_shift = 0.0
            flagged = False
        if flagged:
            flagged_5pct_count += 1
        param_shifts.append(
            {
                "key": pk,
                "analysis_type": at_name,
                "parameter_name": p_name,
                "unit": unit_str,
                "n_a": na,
                "n_b": nb,
                "delta_n": (na - nb) if both_measured else 0,
                "mean_a": ma,
                "mean_b": mb,
                "median_a": med_a,
                "median_b": med_b,
                "pct_shift": pct_shift,
                "flagged_gt_5pct": flagged,
            }
        )

    if not both_measured:
        schema_score = None
        table_score = None
        view_score = None
        lineage_score = None
        sync_score = None
    else:
        schema_score = 25.0 if rev_match else max(5.0, 25.0 - abs(rev_lag) * 6.0)
        table_score = round((synced_tables / len(CORE_TABLE_METADATA)) * 25.0, 1)
        mv_penalty = len(s1_b["mv_freshness_summary"]["stale_view_names"]) * 2.5
        view_guard_penalty = (len(ALL_19_VIEWS) - views_passing_guard) * 4.0
        view_score = max(
            0.0,
            round((synced_views / len(ALL_19_VIEWS)) * 25.0 - mv_penalty - view_guard_penalty, 1),
        )
        param_ok_ratio = 1.0 - (flagged_5pct_count / max(1, len(param_shifts)))
        lineage_score = round(param_ok_ratio * 25.0, 1)
        sync_score = round(schema_score + table_score + view_score + lineage_score, 1)

    return {
        "pair_key": f"{env_a}_vs_{env_b}",
        "env_a": env_a,
        "env_b": env_b,
        "both_measured": both_measured,
        "sync_score": sync_score,
        "score_breakdown": {
            "schema_score": round(schema_score, 1) if schema_score is not None else None,
            "table_score": table_score,
            "view_score": view_score,
            "lineage_param_score": lineage_score,
        },
        "alembic_match": rev_match,
        "alembic_lag_migrations": rev_lag,
        "aim1_aim2_delta": (
            r2_a["totals"]["aim1_aim2_records"] - r2_b["totals"]["aim1_aim2_records"]
            if both_measured
            else 0
        ),
        "observation_delta": (
            r2_a["totals"]["observations"] - r2_b["totals"]["observations"]
            if both_measured
            else 0
        ),
        "table_diffs": table_diffs,
        "view_diffs": view_diffs,
        "view_schema_guard": view_schema_guard,
        "lineage_diff": lineage_diff,
        "param_shifts": param_shifts,
        "flagged_param_count": flagged_5pct_count,
    }


def generate_markdown_drift_report(
    fingerprints: dict[str, dict[str, Any]],
    comparisons: dict[str, dict[str, Any]],
    report_path: Path,
) -> None:
    """Write a comprehensive, human-readable Markdown drift report to `audit/output/drift_report.md`."""
    loc = fingerprints["local"]
    stg = fingerprints["staging"]
    prd = fingerprints["production"]
    c_ls = comparisons["local_vs_staging"]
    c_lp = comparisons["local_vs_production"]
    c_sp = comparisons["staging_vs_production"]

    loc_rec = loc["layer2_row_counts"]["totals"]["aim1_aim2_records"]
    stg_rec = stg["layer2_row_counts"]["totals"]["aim1_aim2_records"]
    prd_rec = prd["layer2_row_counts"]["totals"]["aim1_aim2_records"]
    loc_obs = loc["layer2_row_counts"]["totals"]["aim1_aim2_joined_observations"]

    loc_lin = loc["layer3_coverage_and_lineage"]["lineage_sets"]
    stg_lin = stg["layer3_coverage_and_lineage"]["lineage_sets"]
    prd_lin = prd["layer3_coverage_and_lineage"]["lineage_sets"]

    ls_score_str = f"{c_ls['sync_score']}%" if c_ls["sync_score"] is not None else "UNMEASURED"
    sp_score_str = f"{c_sp['sync_score']}%" if c_sp["sync_score"] is not None else "UNMEASURED"
    lp_score_str = f"{c_lp['sync_score']}%" if c_lp["sync_score"] is not None else "UNMEASURED"

    lines = [
        "# BioCirV — Multi-Environment Database Drift Assessment Report (`local` · `staging` · `production`)",
        "",
        f"**Generated UTC:** `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}`  ",
        "**Interactive Dashboard:** `exports/plots/audit/db_environment_drift_dashboard.html`  ",
        "**Generator CLI:** `pixi run python analysis/audit/db_environment_drift.py --extract-env local staging production --compare`",
        "",
        "---",
        "",
        "## 1. Executive Environment Summary & Sync Scorecard",
        "",
        "| Dimension | Local Dev (`:5432`) | Staging (`:5434` Proxy) | Production (`:5435` Proxy) | Drift Status |",
        "| :--- | :--- | :--- | :--- | :--- |",
        f"| **Database Name** | `{loc['connection']['database']}` | `{stg['connection']['database']}` | `{prd['connection']['database']}` | Canonical 3-tier topology |",
        f"| **Capture Mode** | `{loc['capture_mode']}` | `{stg['capture_mode']}` | `{prd['connection']['host']}:{prd['connection']['port']}` (`{prd['capture_mode']}`) | Live SQL extraction |",
        f"| **Alembic Revision Head** | `{loc['layer1_schema']['alembic_head']}` | `{stg['layer1_schema']['alembic_head']}` | `{prd['layer1_schema']['alembic_head']}` | **L vs S: `{c_ls['alembic_lag_migrations']:+d}` · L vs P: `{c_lp['alembic_lag_migrations']:+d}` migrations** |",
        f"| **Aim 1 / Aim 2 Record Rows** | **{loc_rec:,}** ({loc_obs:,} joined obs) | **{stg_rec:,}** (`Δ {loc_rec - stg_rec:+,}` vs Local) | **{prd_rec:,}** (`Δ {loc_rec - prd_rec:+,}` vs Local) | Live analytical record counts |",
        f"| **Resources / Field / Prep Samples** | `{len(loc_lin['resources'])} / {len(loc_lin['field_samples'])} / {len(loc_lin['prepared_samples'])}` | `{len(stg_lin['resources'])} / {len(stg_lin['field_samples'])} / {len(stg_lin['prepared_samples'])}` | `{len(prd_lin['resources'])} / {len(prd_lin['field_samples'])} / {len(prd_lin['prepared_samples'])}` | **`{len(loc_lin['prepared_samples']) - len(prd_lin['prepared_samples']):+,}` Prepared Samples in Local vs Prod** |",
        f"| **Public Tables / Columns** | `{loc['layer1_schema']['table_count']} tables / {loc['layer1_schema']['total_columns']} cols` | `{stg['layer1_schema']['table_count']} tables / {stg['layer1_schema']['total_columns']} cols` | `{prd['layer1_schema']['table_count']} tables / {prd['layer1_schema']['total_columns']} cols` | Public schema introspection |",
        f"| **Pairwise Sync Score** | **Local vs Staging: `{ls_score_str}`** | **Staging vs Prod: `{sp_score_str}`** | **Local vs Prod: `{lp_score_str}`** | Composite 4-layer parity index |",
        "",
        "---",
        "",
        "## 2. Key Environment Findings & Remediation",
        "",
        f"1. **Alembic Migration Revision Parity (`{loc['layer1_schema']['alembic_revision_id']}` Local vs `{stg['layer1_schema']['alembic_revision_id']}` Staging vs `{prd['layer1_schema']['alembic_revision_id']}` Production)**:",
        f"   - **Finding**: Local vs Staging migration delta is `{c_ls['alembic_lag_migrations']:+d}`; Local vs Production migration delta is `{c_lp['alembic_lag_migrations']:+d}`.",
        "   - **Remediation**: Promote pending Alembic migrations via `pixi run migrate` and refresh materialized views via `pixi run refresh-views`.",
        f"2. **View Schema Guard (`{c_lp['view_schema_guard']['views_passing_guard']}/{c_lp['view_schema_guard']['total_views']}` Views Verified Across Local vs Production)**:",
        f"   - **Finding**: Checked `{c_lp['view_schema_guard']['total_columns_checked']}` view columns across `ca_biositing` (8 views) and `data_portal` (11 views) with `{c_lp['view_schema_guard']['total_column_mismatches']}` column/type mismatches.",
        f"3. **Aim 1 / Aim 2 Analytical Record Delta (`Local - Staging = {c_ls['aim1_aim2_delta']:+,}` · `Local - Prod = {c_lp['aim1_aim2_delta']:+,}`)**:",
        f"   - **Finding**: Local holds `{loc_rec:,}` analytical records (`{loc['layer2_row_counts']['totals']['observations']:,}` observations), Staging holds `{stg_rec:,}` records (`{stg['layer2_row_counts']['totals']['observations']:,}` observations), and Production holds `{prd_rec:,}` records (`{prd['layer2_row_counts']['totals']['observations']:,}` observations).",
        f"4. **Parameter Mean Shift Audit (`>5%` Threshold)**:",
        f"   - **Finding**: `{c_ls['flagged_param_count']}` parameter slices exceed 5% mean shift between Local and Staging; `{c_lp['flagged_param_count']}` parameter slices exceed 5% mean shift between Local and Production.",
        "",
        "---",
        "",
        "## 3. Layer 2: Core Table & Materialized View Row-Count Waterfall",
        "",
        "### 3.1 Core Public Schema Tables (21 Tables)",
        "",
        "| Table Name | Category | Local (`:5432`) | Staging (`:5434`) | Production (`:5435`) | Δ (Local - Staging) | Δ (Local - Prod) | Status (Local vs Prod) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    for row in c_lp["table_diffs"]:
        t_name = row["name"]
        loc_c = loc["layer2_row_counts"]["core_tables"].get(t_name, 0)
        stg_c = stg["layer2_row_counts"]["core_tables"].get(t_name, 0)
        prd_c = prd["layer2_row_counts"]["core_tables"].get(t_name, 0)
        d_ls = loc_c - stg_c
        d_lp = loc_c - prd_c
        lines.append(
            f"| `public.{t_name}` | {row['category']} | {loc_c:,} | {stg_c:,} | {prd_c:,} | {d_ls:+,} | {d_lp:+,} | **{row['status']}** |"
        )

    lines.extend(
        [
            "",
            "### 3.2 `ca_biositing` & `data_portal` Materialized Views (19 Views)",
            "",
            "| Materialized View | Cols (`Guard`) | Local (`:5432`) | Staging (`:5434`) | Production (`:5435`) | Δ (Local - Staging) | Δ (Local - Prod) | Status (Local vs Prod) |",
            "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |",
        ]
    )

    guard_by_view = {v["view_name"]: v for v in c_lp["view_schema_guard"]["views"]}
    vdiff_by_view = {v["name"]: v for v in c_lp["view_diffs"]}
    for v_name, _, _ in ALL_19_VIEWS:
        loc_v = loc["layer2_row_counts"]["views"].get(v_name, 0)
        stg_v = stg["layer2_row_counts"]["views"].get(v_name, 0)
        prd_v = prd["layer2_row_counts"]["views"].get(v_name, 0)
        d_ls = loc_v - stg_v
        d_lp = loc_v - prd_v
        vg = guard_by_view.get(v_name, {})
        vd = vdiff_by_view.get(v_name, {})
        g_status = vg.get("guard_status", "PASS")
        col_badge = f"`{vg.get('col_count_canonical', 0)}` ({'✅ PASS' if g_status == 'PASS' else ('⚪ UNMEASURED' if g_status == 'UNMEASURED' else '❌ DRIFT')})"
        lines.append(
            f"| `{v_name}` | {col_badge} | {loc_v:,} | {stg_v:,} | {prd_v:,} | {d_ls:+,} | {d_lp:+,} | **{vd.get('status', 'SYNCED')}** |"
        )

    vsg_lp = c_lp["view_schema_guard"]
    lines.extend(
        [
            "",
            "### 3.3 View Schema Guard (`ca_biositing` & `data_portal` Column & Data-Type Parity)",
            "",
            f"- **Guard Summary:** `{vsg_lp['views_passing_guard']}/{vsg_lp['total_views']}` views verified (`{vsg_lp['ca_biositing_views']}` in `ca_biositing`, `{vsg_lp['data_portal_views']}` in `data_portal`) · `{vsg_lp['total_columns_checked'] - vsg_lp['total_column_mismatches']}/{vsg_lp['total_columns_checked']}` column definitions & data types match across environments.",
            "",
            "| Schema · View Name | Cols | Column Schema Hash (`L / S / P`) | Sample Verified Columns (`name: type`) | Guard Status |",
            "| :--- | ---: | :---: | :--- | :---: |",
        ]
    )
    for vg in vsg_lp["views"]:
        v_name = vg["view_name"]
        h_l = loc["layer1_schema"]["materialized_views"].get(v_name, {}).get("col_schema_hash", "—")[:8]
        h_s = stg["layer1_schema"]["materialized_views"].get(v_name, {}).get("col_schema_hash", "—")[:8]
        h_p = prd["layer1_schema"]["materialized_views"].get(v_name, {}).get("col_schema_hash", "—")[:8]
        sample_cols = ", ".join(
            f"`{c['column_name']}: {c['canonical_type']}`" for c in vg["columns"][:4]
        )
        if len(vg["columns"]) > 4:
            sample_cols += f", … (+{len(vg['columns']) - 4} more)"
        if vg["guard_status"] == "UNMEASURED":
            g_badge = "⚪ **UNMEASURED**"
        elif vg["col_schema_match"]:
            g_badge = "✅ **SCHEMA GUARD PASS**"
        else:
            g_badge = f"❌ **SCHEMA MISMATCH ({vg['mismatch_count']})**"
        lines.append(
            f"| `{v_name}` | {vg['col_count_canonical']} | `{h_l}` / `{h_s}` / `{h_p}` | {sample_cols} | {g_badge} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Layer 3: Lineage Set-Differences (`Local` vs `Staging` vs `Production`)",
            "",
            f"- **Resources in Local Only vs Production ({len(c_lp['lineage_diff']['resources']['only_in_a'])}):** "
            + (", ".join(f"`{r}`" for r in c_lp["lineage_diff"]["resources"]["only_in_a"]) or "None"),
            f"- **Field Samples in Local Only vs Staging ({len(c_ls['lineage_diff']['field_samples']['only_in_a'])}):** "
            + (", ".join(f"`{fs['name']}` ({fs['resource_name']})" for fs in c_ls["lineage_diff"]["field_samples"]["only_in_a"]) or "None"),
            f"- **Prepared Samples in Local Only vs Staging ({len(c_ls['lineage_diff']['prepared_samples']['only_in_a'])}):** "
            + (", ".join(f"`{ps['name']}`" for ps in c_ls["lineage_diff"]["prepared_samples"]["only_in_a"][:15]) or "None"),
            f"- **Prepared Samples in Local Only vs Production ({len(c_lp['lineage_diff']['prepared_samples']['only_in_a'])}):** "
            + (", ".join(f"`{ps['name']}`" for ps in c_lp["lineage_diff"]["prepared_samples"]["only_in_a"][:15]) or "None"),
            "",
            "---",
            "",
            "## 5. Layer 4: Filter Funnel Attrition & Parameter Value Shifts (`>5%`)",
            "",
            "### 5.1 `ca_biositing.analysis_data_view` Filter Funnel Comparison",
            "",
            "| Funnel Stage | Local (`:5432`) | Staging (`:5434`) | Production (`:5435`) |",
            "| :--- | ---: | ---: | ---: |",
            f"| **1. Raw Candidate Pool** | {loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['candidate_pool']:,} | {stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['candidate_pool']:,} | {prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['candidate_pool']:,} |",
            f"| **2. Removed by `qc_pass = 'fail'`** | -{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_qc_fail']:,} | -{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_qc_fail']:,} | -{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_qc_fail']:,} |",
            f"| **3. Removed by `EXCLUDED_RESOURCES`** | -{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_resource_blacklist']:,} | -{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_resource_blacklist']:,} | -{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_resource_blacklist']:,} |",
            f"| **4. Removed by `EXCLUDED_PROVIDERS`** | -{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_provider_blacklist']:,} | -{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_provider_blacklist']:,} | -{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_provider_blacklist']:,} |",
            f"| **5. Removed by `ULTIMATE_PARAMETERS`** | -{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_ultimate_whitelist']:,} | -{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_ultimate_whitelist']:,} | -{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['removed_by_ultimate_whitelist']:,} |",
            f"| **6. Unmapped Resource (`resource_id IS NULL`)** | -{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['unmapped_resource']:,} | -{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['unmapped_resource']:,} | -{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['unmapped_resource']:,} |",
            f"| **7. Final Materialized View Rows** | **{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['final_row_count']:,}** | **{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['final_row_count']:,}** | **{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['final_row_count']:,}** |",
            f"| **Retention Ratio** | **{loc['layer4_parameters_and_funnels']['analysis_data_view_funnel']['retention_ratio']*100:.2f}%** | **{stg['layer4_parameters_and_funnels']['analysis_data_view_funnel']['retention_ratio']*100:.2f}%** | **{prd['layer4_parameters_and_funnels']['analysis_data_view_funnel']['retention_ratio']*100:.2f}%** |",
            "",
            f"### 5.2 Flagged Parameter Mean Shifts (`>5%` Local vs Production — {c_lp['flagged_param_count']} Flagged Slices)",
            "",
            "| Analysis Type | Parameter (Unit) | Local Mean (`n`) | Staging Mean (`n`) | Prod Mean (`n`) | Mean % Shift (L vs P) | Flag |",
            "| :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
        ]
    )

    for ps in c_lp["param_shifts"]:
        if not ps["flagged_gt_5pct"]:
            continue
        pk = ps["key"]
        stg_p = stg["layer4_parameters_and_funnels"]["parameter_stats"].get(pk, {"mean": 0.0, "n": 0})
        unit_lbl = f" ({ps['unit']})" if ps["unit"] != "dimensionless" else ""
        lines.append(
            f"| {ps['analysis_type']} | `{ps['parameter_name']}`{unit_lbl} | {ps['mean_a']:,.2f} (`n={ps['n_a']}`) | {stg_p['mean']:,.2f} (`n={stg_p['n']}`) | {ps['mean_b']:,.2f} (`n={ps['n_b']}`) | **{ps['pct_shift']:+.2f}%** | ⚠️ `>5% SHIFT` |"
        )

    lines.append("")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[compare] Wrote Markdown drift report to {report_path}")


PRODUCT_5_SPEC = PageBuildSpec(
    page_id="db_drift",
    template_name="pages/db_drift.html.j2",
    output_rel_path="audit/db_environment_drift_dashboard.html",
    css_files=("css/pages/db_drift.css",),
    js_files=("js/pages/db_drift.js",),
    include_core_assets=True,
    include_plotly=True,
    data_bundle_rel_path="audit/drift_payload.json",
)

DRIFT_DASHBOARD_TITLE = (
    "BioCirV — Multi-Environment Database Drift Assessment "
    "(Local · Staging · Production)"
)


def _drift_template_ctx() -> dict[str, Any]:
    return {
        "page_title": DRIFT_DASHBOARD_TITLE,
    }


def build_drift_payload(
    fingerprints: dict[str, dict[str, Any]],
    comparisons: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the structured JSON payload for Product 5 Multi-Environment DB Drift."""
    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "fingerprints": fingerprints,
        "comparisons": comparisons,
        "canonical_view_schemas": {
            k: [
                {
                    "ordinal_position": idx + 1,
                    "column_name": c_name,
                    "data_type": _normalize_pg_type(c_type),
                }
                for idx, (c_name, c_type) in enumerate(cols)
            ]
            for k, cols in CANONICAL_VIEW_SCHEMAS.items()
        },
        "analysis_types": sorted(set(ANALYTICAL_TABLE_LABELS.values())),
    }


def render_drift_dashboard_html(
    payload: Mapping[str, Any],
    *,
    mode: str = "standalone",
) -> str:
    """Render Product 5 DB Environment Drift HTML from modular Jinja2 + CSS/JS sources."""
    if mode == "standalone":
        return render_standalone_html(
            PRODUCT_5_SPEC,
            payload=dict(payload),
            template_ctx=_drift_template_ctx(),
        )
    if mode == "portal":
        import tempfile

        with tempfile.TemporaryDirectory(prefix="biocirv_drift_portal_") as tmp_dir:
            emitted = emit_drift_portal_page(payload, portal_root=Path(tmp_dir))
            return emitted.read_text(encoding="utf-8")
    raise ValueError(f"Unsupported mode={mode!r}; expected 'standalone' or 'portal'.")


def emit_drift_portal_page(
    payload: Mapping[str, Any],
    *,
    portal_root: Path,
    shared_data_cache: dict[str, Path] | None = None,
) -> Path:
    """Emit Product 5 in portal mode with hashed assets and RBAC-gated audit/drift_payload.<sha8>.json."""
    return emit_portal_page(
        PRODUCT_5_SPEC,
        portal_root=Path(portal_root),
        payload=dict(payload),
        shared_data_cache=shared_data_cache,
        template_ctx=_drift_template_ctx(),
    )


def build_drift_dashboard_html(
    fingerprints: dict[str, dict[str, Any]],
    comparisons: dict[str, dict[str, Any]],
    output_path: Path,
    *,
    mode: str = "standalone",
    portal_root: Path | None = None,
) -> Path:
    """Generate the interactive Product 5 DB Environment Drift dashboard (standalone or portal mode)."""
    payload = build_drift_payload(fingerprints, comparisons)
    out = Path(output_path)
    if mode == "portal":
        resolved_portal_root = (
            Path(portal_root)
            if portal_root is not None
            else (out.parent.parent if out.parent.name == "audit" else out.parent)
        )
        written_path = emit_drift_portal_page(payload, portal_root=resolved_portal_root)
        print(
            f"[compare] Wrote portal HTML drift dashboard to {written_path} "
            f"({written_path.stat().st_size:,} bytes)"
        )
        return written_path
    if mode != "standalone":
        raise ValueError(f"Unsupported mode={mode!r}; expected 'standalone' or 'portal'.")

    final_html = render_drift_dashboard_html(payload, mode="standalone")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(final_html, encoding="utf-8")
    print(
        f"[compare] Wrote interactive HTML drift dashboard to {out} "
        f"({out.stat().st_size:,} bytes)"
    )
    return out


def run_compare(
    base_dir: Path,
    *,
    mode: str = "standalone",
    portal_root: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Load the 3 environment fingerprints, compute pairwise diffs, and write report + dashboard."""
    fp_dir = base_dir / "audit" / "output" / "env_fingerprints"
    required = ["local", "staging", "production"]
    fingerprints: dict[str, dict[str, Any]] = {}
    for env_key in required:
        p = fp_dir / f"{env_key}_fingerprint.json"
        if not p.exists():
            print(f"[compare] Missing {p}, extracting live fingerprint for {env_key}...")
            fingerprints[env_key] = extract_live_fingerprint(env_key=env_key, base_dir=base_dir)
        else:
            fingerprints[env_key] = json.loads(p.read_text(encoding="utf-8"))

    comparisons = {
        "local_vs_staging": compute_pair_comparison(fingerprints["local"], fingerprints["staging"]),
        "staging_vs_production": compute_pair_comparison(
            fingerprints["staging"], fingerprints["production"]
        ),
        "local_vs_production": compute_pair_comparison(
            fingerprints["local"], fingerprints["production"]
        ),
    }

    report_path = base_dir / "audit" / "output" / "drift_report.md"
    effective_portal_root = (
        Path(portal_root) if portal_root is not None else base_dir / "exports" / "plots"
    )
    dashboard_path = effective_portal_root / "audit" / "db_environment_drift_dashboard.html"
    generate_markdown_drift_report(fingerprints, comparisons, report_path)
    build_drift_dashboard_html(
        fingerprints,
        comparisons,
        dashboard_path,
        mode=mode,
        portal_root=effective_portal_root if mode == "portal" else None,
    )
    return fingerprints


def _check_readonly_grant_failures(fingerprints: dict[str, dict[str, Any]]) -> list[str]:
    """Inspect extracted fingerprints for missing SELECT privileges (cnt < 0) or query errors."""
    failures: list[str] = []
    expected_tables = [t_name for t_name, _, _, _ in CORE_TABLE_METADATA]
    for env_key, fp in fingerprints.items():
        if not fp.get("is_measured", False):
            err = fp.get("unmeasured_reason") or fp.get("connection_error") or "environment is unmeasured"
            failures.append(f"[{env_key}] unmeasured: {err}")
            continue
        q_errors = fp.get("query_errors") or []
        for q_err in q_errors:
            failures.append(f"[{env_key}] query_error: {q_err}")
        r2 = fp.get("layer2_row_counts") or {}
        core_tables = r2.get("core_tables") or {}
        views = r2.get("views") or {}
        for t_name in expected_tables:
            cnt = core_tables.get(t_name, -1)
            if cnt < 0:
                failures.append(f"[{env_key}] missing SELECT privilege or error on table public.{t_name} (count={cnt})")
        for v_name, _, _ in ALL_19_VIEWS:
            cnt = views.get(v_name, -1)
            if cnt < 0:
                failures.append(f"[{env_key}] missing SELECT privilege or error on view {v_name} (count={cnt})")
    return failures


def _enforce_cli_verification_gates(args: argparse.Namespace, evaluated_fps: dict[str, dict[str, Any]]) -> None:
    if not evaluated_fps:
        return
    if args.fail_on_unmeasured:
        unmeasured_envs = [
            env_k for env_k, fp in evaluated_fps.items() if not fp.get("is_measured", False)
        ]
        envs_with_errors = {
            env_k: fp.get("query_errors", [])
            for env_k, fp in evaluated_fps.items()
            if fp.get("query_errors")
        }
        if unmeasured_envs or envs_with_errors:
            if unmeasured_envs:
                print(
                    f"[fail-on-unmeasured] ERROR: Unmeasured environments detected: {', '.join(unmeasured_envs)}",
                    file=sys.stderr,
                )
            for env_k, errs in envs_with_errors.items():
                print(
                    f"[fail-on-unmeasured] ERROR: Environment '{env_k}' recorded {len(errs)} query error(s):",
                    file=sys.stderr,
                )
                for err in errs:
                    print(f"  - {err}", file=sys.stderr)
            sys.exit(2)

    if args.verify_readonly_grants:
        grant_failures = _check_readonly_grant_failures(evaluated_fps)
        if grant_failures:
            print(
                f"[verify-readonly-grants] ERROR: Readonly grant verification failed ({len(grant_failures)} issue(s)):",
                file=sys.stderr,
            )
            for failure in grant_failures:
                print(f"  - {failure}", file=sys.stderr)
            sys.exit(2)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="BioCirV Multi-Environment PostgreSQL Drift Assessment & Dashboard Generator"
    )
    parser.add_argument(
        "--extract-env",
        choices=["local", "staging", "production"],
        help="Connect to a live PostgreSQL environment and extract its 4-layer fingerprint JSON",
    )
    parser.add_argument(
        "--extract-envs",
        nargs="+",
        help="Connect to one or more live PostgreSQL environments (space- or comma-separated: local, staging, production)",
    )
    parser.add_argument(
        "--extract-all",
        action="store_true",
        help="Extract live 4-layer fingerprints from all 3 environments (local, staging, production)",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Compare environment fingerprints and generate drift_report.md + db_environment_drift_dashboard.html",
    )
    parser.add_argument(
        "--fail-on-unmeasured",
        action="store_true",
        help="Exit non-zero (code 2) if any evaluated environment is unmeasured or recorded query_errors",
    )
    parser.add_argument(
        "--verify-readonly-grants",
        action="store_true",
        help="Exit non-zero (code 2) if any expected table or view is missing SELECT privilege (cnt < 0) or produced a query error",
    )
    parser.add_argument("--host", help="Override PostgreSQL host for --extract-env")
    parser.add_argument("--port", type=int, help="Override PostgreSQL port for --extract-env")
    parser.add_argument("--dbname", help="Override PostgreSQL database name for --extract-env")
    parser.add_argument("--user", help="Override PostgreSQL user for --extract-env")
    parser.add_argument("--password", help="Override PostgreSQL password for --extract-env")
    parser.add_argument(
        "--base-dir",
        help="Optional root directory override for output files (defaults to repository root)",
    )
    parser.add_argument(
        "--mode",
        choices=["standalone", "portal"],
        default="standalone",
        help="Dashboard output mode: 'standalone' (self-contained HTML) or 'portal' (hashed assets + audit/drift_payload.<sha8>.json)",
    )
    parser.add_argument(
        "--portal-root",
        default=None,
        help="Portal root directory for --mode portal (defaults to <base-dir>/exports/plots)",
    )

    args = parser.parse_args(argv)
    base_dir = Path(args.base_dir).resolve() if args.base_dir else REPO_ROOT
    portal_root = Path(args.portal_root).resolve() if args.portal_root else None

    if not (args.extract_env or args.extract_envs or args.extract_all or args.compare):
        args.compare = True

    evaluated_fps: dict[str, dict[str, Any]] = {}

    if args.extract_all:
        for env_k in ("local", "staging", "production"):
            evaluated_fps[env_k] = extract_live_fingerprint(env_key=env_k, base_dir=base_dir)

    if args.extract_envs:
        target_envs = [
            e.strip()
            for raw_arg in args.extract_envs
            for e in raw_arg.split(",")
            if e.strip()
        ]
        for env_k in target_envs:
            if env_k not in ("local", "staging", "production"):
                parser.error(f"argument --extract-envs: invalid choice: '{env_k}' (choose from 'local', 'staging', 'production')")
            evaluated_fps[env_k] = extract_live_fingerprint(
                env_key=env_k,
                base_dir=base_dir,
                host=args.host,
                port=args.port,
                dbname=args.dbname,
                user=args.user,
                password=args.password,
            )

    if args.extract_env:
        evaluated_fps[args.extract_env] = extract_live_fingerprint(
            env_key=args.extract_env,
            base_dir=base_dir,
            host=args.host,
            port=args.port,
            dbname=args.dbname,
            user=args.user,
            password=args.password,
        )

    if evaluated_fps:
        _enforce_cli_verification_gates(args, evaluated_fps)

    if args.compare:
        compare_fps = run_compare(base_dir, mode=args.mode, portal_root=portal_root)
        evaluated_fps.update(compare_fps)
        _enforce_cli_verification_gates(args, evaluated_fps)


if __name__ == "__main__":
    main()
