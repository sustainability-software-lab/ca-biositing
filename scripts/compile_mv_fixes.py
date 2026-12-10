#!/usr/bin/env python3
"""
Compile materialized view definitions to raw SQL for manual Alembic migrations.

This script compiles the 9 SQLAlchemy view definitions to PostgreSQL SQL
and embeds them in an Alembic migration file. It supports creating new
revisions or updating existing ones for rapid iteration.

Usage:
    # Create a new migration for view fixes
    pixi run python scripts/compile_mv_fixes.py -m "Fix view search and stats"

    # Overwrite an existing migration (useful for iterative development)
    pixi run python scripts/compile_mv_fixes.py --revision 0009 --force
"""

import argparse
import datetime
import os
import sys
import re
from pathlib import Path
from typing import Optional, List, Dict, Any

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy.dialects import postgresql

# Import data_portal views
from ca_biositing.datamodels.data_portal_views import (
    mv_biomass_search,
    mv_biomass_pricing,
    mv_biomass_end_uses,
    mv_biomass_availability,
    mv_biomass_composition,
    mv_biomass_volume_estimate,
    mv_biomass_sample_stats,
    mv_biomass_fermentation,
    mv_biomass_gasification,
    mv_usda_county_production,
)

# Import ca_biositing views
from ca_biositing.datamodels import views as ca_views

# Import biocirv_public views
from ca_biositing.datamodels.biocirv_public_views import (
    mv_resources,
    mv_analytical_summary,
    mv_parameters,
    mv_landiq_biomass_hex,
)
from ca_biositing.datamodels.biocirv_public_views.mv_landiq_biomass_hex import (
    MV_LANDIQ_BIOMASS_HEX_INDEXES,
)

# Define views with their metadata and index requirements
# Schema and name mapping
VIEWS = [
    # data_portal schema views
    {
        "name": "mv_biomass_search",
        "schema": "data_portal",
        "expr": mv_biomass_search,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_search_id ON data_portal.mv_biomass_search (id)",
            "CREATE INDEX idx_mv_biomass_search_search_vector ON data_portal.mv_biomass_search USING GIN (search_vector)",
            "CREATE INDEX idx_mv_biomass_search_resource_class ON data_portal.mv_biomass_search (resource_class)",
            "CREATE INDEX idx_mv_biomass_search_resource_subclass ON data_portal.mv_biomass_search (resource_subclass)",
            "CREATE INDEX idx_mv_biomass_search_primary_product ON data_portal.mv_biomass_search (primary_product)",
        ],
    },
    {
        "name": "mv_biomass_composition",
        "schema": "data_portal",
        "expr": mv_biomass_composition,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_composition_id ON data_portal.mv_biomass_composition (id)",
            "CREATE INDEX idx_mv_biomass_composition_resource_id ON data_portal.mv_biomass_composition (resource_id)",
            "CREATE INDEX idx_mv_biomass_composition_geoid_county ON data_portal.mv_biomass_composition (geoid, county)",
            "CREATE INDEX idx_mv_biomass_composition_analysis_type ON data_portal.mv_biomass_composition (analysis_type)",
            "CREATE INDEX idx_mv_biomass_composition_parameter_name ON data_portal.mv_biomass_composition (parameter_name)",
            "CREATE INDEX idx_mv_biomass_composition_resource_analysis ON data_portal.mv_biomass_composition (resource_id, analysis_type)",
            "CREATE INDEX idx_mv_biomass_composition_resource_geoid_analysis ON data_portal.mv_biomass_composition (resource_id, geoid, analysis_type)",
            "CREATE INDEX idx_mv_biomass_composition_resource_parameter ON data_portal.mv_biomass_composition (resource_id, parameter_name)",
        ],
    },
    {
        "name": "mv_biomass_volume_estimate",
        "schema": "data_portal",
        "expr": mv_biomass_volume_estimate,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_volume_estimate_id ON data_portal.mv_biomass_volume_estimate (id)",
            "CREATE INDEX idx_mv_biomass_volume_estimate_resource_id ON data_portal.mv_biomass_volume_estimate (resource_id)",
            "CREATE INDEX idx_mv_biomass_volume_estimate_geoid ON data_portal.mv_biomass_volume_estimate (geoid)",
            "CREATE INDEX idx_mv_biomass_volume_estimate_resource_year ON data_portal.mv_biomass_volume_estimate (resource_id, dataset_year)",
        ],
    },
    {
        "name": "mv_biomass_availability",
        "schema": "data_portal",
        "expr": mv_biomass_availability,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_availability_resource_id ON data_portal.mv_biomass_availability (resource_id)",
        ],
    },
    {
        "name": "mv_biomass_sample_stats",
        "schema": "data_portal",
        "expr": mv_biomass_sample_stats,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_sample_stats_resource_id ON data_portal.mv_biomass_sample_stats (resource_id)",
        ],
    },
    {
        "name": "mv_biomass_fermentation",
        "schema": "data_portal",
        "expr": mv_biomass_fermentation,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_fermentation_id ON data_portal.mv_biomass_fermentation (id)",
            "CREATE INDEX idx_mv_biomass_fermentation_resource_id ON data_portal.mv_biomass_fermentation (resource_id)",
            "CREATE INDEX idx_mv_biomass_fermentation_geoid ON data_portal.mv_biomass_fermentation (geoid)",
            "CREATE INDEX idx_mv_biomass_fermentation_county ON data_portal.mv_biomass_fermentation (county)",
            "CREATE INDEX idx_mv_biomass_fermentation_strain_name ON data_portal.mv_biomass_fermentation (strain_name)",
            "CREATE INDEX idx_mv_biomass_fermentation_product_name ON data_portal.mv_biomass_fermentation (product_name)",
        ],
    },
    {
        "name": "mv_biomass_gasification",
        "schema": "data_portal",
        "expr": mv_biomass_gasification,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_gasification_id ON data_portal.mv_biomass_gasification (id)",
            "CREATE INDEX idx_mv_biomass_gasification_resource_id ON data_portal.mv_biomass_gasification (resource_id)",
            "CREATE INDEX idx_mv_biomass_gasification_reactor_type ON data_portal.mv_biomass_gasification (reactor_type)",
            "CREATE INDEX idx_mv_biomass_gasification_parameter_name ON data_portal.mv_biomass_gasification (parameter_name)",
            "CREATE INDEX idx_mv_biomass_gasification_resource_reactor_param ON data_portal.mv_biomass_gasification (resource_id, reactor_type, parameter_name)",
        ],
    },
    {
        "name": "mv_biomass_pricing",
        "schema": "data_portal",
        "expr": mv_biomass_pricing,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_pricing_id ON data_portal.mv_biomass_pricing (id)",
            "CREATE INDEX idx_mv_biomass_pricing_resource_id ON data_portal.mv_biomass_pricing (resource_id)",
            "CREATE INDEX idx_mv_biomass_pricing_geoid_county ON data_portal.mv_biomass_pricing (geoid, county)",
            "CREATE INDEX idx_mv_biomass_pricing_report_source_date ON data_portal.mv_biomass_pricing (report_source, report_date)",
            "CREATE INDEX idx_mv_biomass_pricing_resource_date ON data_portal.mv_biomass_pricing (resource_id, report_date)",
        ],
    },
    {
        "name": "mv_biomass_end_uses",
        "schema": "data_portal",
        "expr": mv_biomass_end_uses,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biomass_end_uses_resource_use_case ON data_portal.mv_biomass_end_uses (resource_id, use_case)",
            "CREATE INDEX idx_mv_biomass_end_uses_resource_id ON data_portal.mv_biomass_end_uses (resource_id)",
        ],
    },
    {
        "name": "mv_usda_county_production",
        "schema": "data_portal",
        "expr": mv_usda_county_production,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_usda_county_production_id ON data_portal.mv_usda_county_production (id)",
            "CREATE INDEX idx_mv_usda_county_production_resource_id ON data_portal.mv_usda_county_production (resource_id)",
            "CREATE INDEX idx_mv_usda_county_production_geoid ON data_portal.mv_usda_county_production (geoid)",
        ],
    },
    # ca_biositing schema views
    {
        "name": "analysis_data_view",
        "schema": "ca_biositing",
        "expr": ca_views.ANALYSIS_DATA_VIEW,
        "indexes": [
            "CREATE UNIQUE INDEX idx_analysis_data_view_id ON ca_biositing.analysis_data_view (id)",
            "CREATE INDEX idx_analysis_data_view_resource ON ca_biositing.analysis_data_view (resource)",
            "CREATE INDEX idx_analysis_data_view_geoid ON ca_biositing.analysis_data_view (geoid)",
            "CREATE INDEX idx_analysis_data_view_parameter ON ca_biositing.analysis_data_view (parameter)",
        ],
    },
    {
        "name": "analysis_average_view",
        "schema": "ca_biositing",
        "expr": ca_views.ANALYSIS_AVERAGE_VIEW,
        "indexes": [
            "CREATE UNIQUE INDEX idx_analysis_average_view_res_geo_param ON ca_biositing.analysis_average_view (resource, geoid, parameter, unit)",
        ],
    },
    {
        "name": "usda_census_view",
        "schema": "ca_biositing",
        "expr": ca_views.USDA_CENSUS_VIEW,
        "indexes": [
            "CREATE UNIQUE INDEX idx_usda_census_view_id ON ca_biositing.usda_census_view (id)",
            "CREATE INDEX idx_usda_census_view_commodity_geoid ON ca_biositing.usda_census_view (commodity_id, geoid)",
            "CREATE INDEX idx_usda_census_view_commodity_geoid_record ON ca_biositing.usda_census_view (commodity_id, geoid, source_record_id)",
            "CREATE INDEX idx_usda_census_view_commodity_geoid_year ON ca_biositing.usda_census_view (commodity_id, geoid, record_year DESC NULLS LAST, source_record_id DESC)",
            "CREATE INDEX idx_usda_census_view_usda_crop ON ca_biositing.usda_census_view (usda_crop)",
            "CREATE INDEX idx_usda_census_view_geoid ON ca_biositing.usda_census_view (geoid)",
        ],
    },
    # biocirv_public schema views (Stage 1 Zenodo release: 3 views)
    {
        "name": "mv_resources",
        "schema": "biocirv_public",
        "expr": mv_resources,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biocirv_resources_name ON biocirv_public.mv_resources (resource_name)",
            "CREATE INDEX idx_mv_biocirv_resources_class ON biocirv_public.mv_resources (resource_class)",
        ],
    },
    {
        "name": "mv_analytical_summary",
        "schema": "biocirv_public",
        "expr": mv_analytical_summary,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biocirv_summary_key ON biocirv_public.mv_analytical_summary (resource_name, analysis_type, parameter_name, unit_name)",
            "CREATE INDEX idx_mv_biocirv_summary_res_type ON biocirv_public.mv_analytical_summary (resource_name, analysis_type)",
            "CREATE INDEX idx_mv_biocirv_summary_parameter ON biocirv_public.mv_analytical_summary (parameter_name)",
        ],
    },
    {
        "name": "mv_parameters",
        "schema": "biocirv_public",
        "expr": mv_parameters,
        "indexes": [
            "CREATE UNIQUE INDEX idx_mv_biocirv_parameters_key ON biocirv_public.mv_parameters (analysis_type, parameter_name, unit_name)",
            "CREATE INDEX idx_mv_biocirv_parameters_analysis_type ON biocirv_public.mv_parameters (analysis_type)",
        ],
    },
    {
        "name": "mv_landiq_biomass_hex",
        "schema": "biocirv_public",
        "expr": mv_landiq_biomass_hex,
        "indexes": list(MV_LANDIQ_BIOMASS_HEX_INDEXES),
        "depends_on": [("data_portal", "mv_biomass_volume_estimate")],
    },
]


def compile_view(select_expr):
    """Compile SQLAlchemy select() to PostgreSQL SQL."""
    compiled = select_expr.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True}
    )
    return str(compiled)


def get_latest_revision() -> Optional[str]:
    """Find the latest revision ID in alembic/versions/."""
    versions_dir = Path("alembic/versions")
    if not versions_dir.exists():
        return None

    revisions = []
    for f in versions_dir.glob("*.py"):
        match = re.match(r"^(\d+)_", f.name)
        if match:
            revisions.append(match.group(1))

    return sorted(revisions)[-1] if revisions else None


def generate_migration_content(
    revision_id: str,
    down_revision: str,
    message: str,
    schema_filter: str = "all",
    drop_biocirv_schema_on_downgrade: bool = False,
) -> str:
    """Generate the complete migration file content."""

    selected_views = (
        list(VIEWS)
        if schema_filter == "all"
        else [v for v in VIEWS if v["schema"] == schema_filter]
    )
    if not selected_views:
        raise ValueError(f"No views matched schema filter: {schema_filter}")

    # Expand selected_views with any cross-schema dependent views that would be
    # dropped by `DROP MATERIALIZED VIEW ... CASCADE`, then topologically sort
    # so upstream dependencies are always created before (and dropped after)
    # their dependents regardless of declaration order in VIEWS.
    selected_keys = {(v["schema"], v["name"]) for v in selected_views}
    added = True
    while added:
        added = False
        for v in VIEWS:
            key = (v["schema"], v["name"])
            if key in selected_keys:
                continue
            deps = v.get("depends_on", [])
            if any(dep in selected_keys for dep in deps):
                selected_views.append(v)
                selected_keys.add(key)
                added = True

    ordered_views: List[Dict[str, Any]] = []
    placed: set[tuple[str, str]] = set()
    remaining = list(selected_views)
    while remaining:
        progressed = False
        next_remaining = []
        for v in remaining:
            deps_in_scope = [d for d in v.get("depends_on", []) if d in selected_keys]
            if all(d in placed for d in deps_in_scope):
                ordered_views.append(v)
                placed.add((v["schema"], v["name"]))
                progressed = True
            else:
                next_remaining.append(v)
        if not progressed:
            cycle_keys = [(v["schema"], v["name"]) for v in next_remaining]
            raise ValueError(f"Circular view dependency detected: {cycle_keys}")
        remaining = next_remaining
    selected_views = ordered_views

    target_schemas = list(dict.fromkeys(v["schema"] for v in selected_views))

    # Compile all view SQL
    view_sqls = {}
    print(f"Compiling views (schema={schema_filter})...")
    for view_config in selected_views:
        view_name = view_config["name"]
        try:
            sql = compile_view(view_config["expr"])
            view_sqls[view_name] = sql
            print(f"  ✓ {view_name}")
        except Exception as e:
            print(f"  ✗ {view_name}: {e}")
            raise

    # Build DROP_INDEX_STATEMENTS
    drop_index_statements = []
    for view_config in selected_views:
        schema = view_config["schema"]
        for index in view_config["indexes"]:
            parts = index.split()
            idx_name = parts[3] if "UNIQUE" in index else parts[2]
            drop_index_statements.append(f'    "DROP INDEX IF EXISTS {schema}.{idx_name}",')

    # Build DROP_VIEW_STATEMENTS
    drop_view_statements = []
    # Drop in reverse order to handle dependencies (analysis_average depends on analysis_data)
    for view_config in reversed(selected_views):
        view_name = view_config["name"]
        schema = view_config["schema"]
        drop_view_statements.append(f'    "DROP MATERIALIZED VIEW IF EXISTS {schema}.{view_name} CASCADE",')

    # Build view SQL definitions section
    view_sql_defs = []
    # Create in original order (respecting dependencies)
    for view_config in selected_views:
        view_name = view_config["name"]
        schema = view_config["schema"]
        sql = "\n".join(line.rstrip() for line in view_sqls[view_name].splitlines())
        view_sql_defs.append(f'''{view_name.upper()}_SQL = """
CREATE MATERIALIZED VIEW {schema}.{view_name} AS
{sql}
"""''')

    # Build CREATE_INDEX_STATEMENTS
    create_index_statements = []
    for view_config in selected_views:
        for index in view_config["indexes"]:
            create_index_statements.append(f'    "{index}",')

    date_str = datetime.date.today().isoformat()

    grant_lines = []
    for schema in target_schemas:
        grant_lines.append(f'    op.execute("GRANT USAGE ON SCHEMA {schema} TO biocirv_readonly")')
        grant_lines.append(f'    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO biocirv_readonly")')

    default_priv_block = ""
    if "biocirv_public" in target_schemas:
        default_priv_block = """
    # NOTE: On Cloud SQL, migrations run as non-superuser `biocirv_user`, so
    # ALTER DEFAULT PRIVILEGES FOR ROLE postgres is skipped with a NOTICE.
    # The explicit GRANT SELECT ON ALL TABLES above is what is load-bearing
    # for materialized views created in migrations.
    for owner in ["biocirv_user", "postgres"]:
        op.execute(f\"\"\"
            DO $$
            BEGIN
                EXECUTE format(
                    'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA biocirv_public GRANT SELECT ON TABLES TO biocirv_readonly',
                    '{owner}'
                );
            EXCEPTION
                WHEN undefined_object THEN NULL;
                WHEN insufficient_privilege THEN
                    RAISE NOTICE 'Skipping ALTER DEFAULT PRIVILEGES for role % due to insufficient privileges', '{owner}';
            END
            $$;
        \"\"\")"""

    downgrade_schema_line = (
        '\n    op.execute("DROP SCHEMA IF EXISTS biocirv_public CASCADE")'
        if drop_biocirv_schema_on_downgrade
        else ""
    )

    schema_create_block = (
        '    # Ensure schema exists\n    op.execute("CREATE SCHEMA IF NOT EXISTS biocirv_public")\n'
        if "biocirv_public" in target_schemas
        else ""
    )

    content = f'''"""{message}

Revision ID: {revision_id}
Revises: {down_revision}
Create Date: {date_str}

This migration (auto-generated by compile_mv_fixes.py):
1. Drops existing indexes on the materialized views
2. Drops materialized views in CASCADE mode
3. Recreates views with updated SQL compiled from SQLAlchemy expressions
4. Creates required indexes for concurrent refresh and query performance
5. Grants schema access to the readonly role

"""
from typing import Sequence, Union
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "{revision_id}"
down_revision: Union[str, Sequence[str], None] = "{down_revision}"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Drop indexes (in reverse order)
DROP_INDEX_STATEMENTS = [
{chr(10).join(drop_index_statements)}
]

# Drop views
DROP_VIEW_STATEMENTS = [
{chr(10).join(drop_view_statements)}
]

# View SQL definitions (compiled from SQLAlchemy)
{chr(10).join(view_sql_defs)}

# Create indexes
CREATE_INDEX_STATEMENTS = [
{chr(10).join(create_index_statements)}
]


def upgrade() -> None:
    """Recreate materialized views."""

{schema_create_block}    # Drop existing indexes
    for statement in DROP_INDEX_STATEMENTS:
        op.execute(statement)

    # Drop existing views
    for statement in DROP_VIEW_STATEMENTS:
        op.execute(statement)

    # Create views with new SQL (in order of definition)
{chr(10).join([f'    op.execute({v["name"].upper()}_SQL)' for v in selected_views])}

    # Create indexes
    for statement in CREATE_INDEX_STATEMENTS:
        op.execute(statement)

    # Grant permissions to readonly role
{chr(10).join(grant_lines)}{default_priv_block}


def downgrade() -> None:
    """Drop materialized views and their indexes."""

    # Drop indexes
    for statement in DROP_INDEX_STATEMENTS:
        op.execute(statement)

    # Drop views
    for statement in DROP_VIEW_STATEMENTS:
        op.execute(statement){downgrade_schema_line}
'''
    return content


def main():
    parser = argparse.ArgumentParser(description="Compile SQLAlchemy views to Alembic migration.")
    parser.add_argument("-m", "--message", help="Migration message (required if creating new revision)")
    parser.add_argument("--revision", help="Specific revision ID to overwrite (e.g. 0009)")
    parser.add_argument(
        "--schema",
        choices=["all", "data_portal", "ca_biositing", "biocirv_public"],
        default="all",
        help="Scope migration to a specific schema (default: all)",
    )
    parser.add_argument(
        "--drop-schema-on-downgrade",
        action="store_true",
        help="Drop biocirv_public schema in downgrade() (for initial schema creation migration)",
    )
    parser.add_argument("--force", action="store_true", help="Force overwrite of existing revision file")

    args = parser.parse_args()

    versions_dir = Path("alembic/versions")

    if args.revision:
        # Overwrite existing revision
        revision_id = args.revision
        existing_files = list(versions_dir.glob(f"{revision_id}_*.py"))

        if not existing_files:
            print(f"Error: No migration found for revision {revision_id}")
            sys.exit(1)

        migration_path = existing_files[0]

        if not args.force:
            print(f"Error: Migration file {migration_path} already exists. Use --force to overwrite.")
            sys.exit(1)

        # Parse existing down_revision and message from file if possible
        with open(migration_path, "r") as f:
            old_content = f.read()
            dr_match = re.search(r'down_revision: Union\[str, Sequence\[str\], None\] = "([^"]+)"', old_content)
            down_revision = dr_match.group(1) if dr_match else "None"
            msg_match = re.search(r'"""(.*)', old_content)
            message = msg_match.group(1).strip() if msg_match else "Update materialized views"

        print(f"Overwriting revision {revision_id} ({migration_path.name})...")
    else:
        # Create new revision
        if not args.message:
            print("Error: -m/--message is required when creating a new revision.")
            sys.exit(1)

        down_revision = get_latest_revision() or "None"
        try:
            next_rev_int = int(down_revision) + 1
            revision_id = f"{next_rev_int:04d}"
        except ValueError:
            print(f"Error: Could not determine next revision number from latest: {down_revision}")
            sys.exit(1)

        safe_message = re.sub(r'[^a-z0-9]+', '_', args.message.lower()).strip('_')
        migration_path = versions_dir / f"{revision_id}_{safe_message}.py"
        message = args.message

        print(f"Creating new revision {revision_id} -> {migration_path.name}...")

    # Generate content
    content = generate_migration_content(
        revision_id,
        down_revision,
        message,
        schema_filter=args.schema,
        drop_biocirv_schema_on_downgrade=args.drop_schema_on_downgrade,
    )

    # Write file
    with open(migration_path, "w") as f:
        f.write(content)

    print(f"\n✓ Migration file updated: {migration_path}")
    print("\nNext steps:")
    print(f"1. Run: POSTGRES_HOST=localhost pixi run alembic downgrade -1")
    print(f"2. Run: POSTGRES_HOST=localhost pixi run migrate")


if __name__ == "__main__":
    main()
