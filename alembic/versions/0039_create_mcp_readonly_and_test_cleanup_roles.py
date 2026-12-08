"""Create MCP read-only and test-cleanup roles (#602)

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-02

biocirv_mcp_ro reads data_portal and biocirv_public (all tables, plus default
privileges for new ones) and only an allowlist of objects in public and
ca_biositing. It has no access to the auth schema. Its role defaults are
default_transaction_read_only=on and statement_timeout=10s. These are session
defaults, not limits: the role can override them with SET, or remove them
with ALTER ROLE ... RESET on itself. Table grants are what block writes. PR 1
must also set both on the MCP engine's connections and enforce the deadline in
the tool runtime.
biocirv_test_cleanup may only DELETE the auth tables and SELECT the columns
needed to choose rows to delete.

Pulumi creates the Cloud SQL logins; this migration creates NOLOGIN roles only
where they are missing (production cleanup, local, CI). scripts/check_mcp_roles.py
verifies the result in CI and in the deploy migration job.

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0039"
down_revision: Union[str, Sequence[str], None] = "0038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MCP_RO_ROLE = "biocirv_mcp_ro"
TEST_CLEANUP_ROLE = "biocirv_test_cleanup"
MCP_RO_SCHEMAS = ("data_portal", "biocirv_public")
# The raw objects the REST services that PR 2/3 reuse for MCP read
# (availability/analysis/usda_* services). Widening this list means a new
# migration; scripts/check_mcp_roles.py keeps a copy.
MCP_RO_PUBLIC_OBJECTS = (
    "public.resource",
    "public.resource_availability",
    "public.usda_commodity",
    "public.resource_usda_commodity_map",
)
MCP_RO_CA_BIOSITING_OBJECTS = (
    "ca_biositing.analysis_data_view",
    "ca_biositing.usda_census_view",
    "ca_biositing.usda_survey_view",
    "ca_biositing.usda_resource_commodity_view",
)
MCP_RO_OBJECTS = MCP_RO_PUBLIC_OBJECTS + MCP_RO_CA_BIOSITING_OBJECTS
DEFAULT_PRIVILEGE_OWNERS = ("biocirv_user", "postgres")
CLEANUP_TABLES = ("auth.api_user", "auth.api_key")
# DELETE ... WHERE needs SELECT only on the columns it filters on.
CLEANUP_COLUMNS = {
    "auth.api_user": ("id", "username", "email", "created_at"),
    "auth.api_key": ("id", "api_user_id", "name", "created_at"),
}
# (rolconfig entry, ALTER ROLE ... SET clause); the clause is inside EXECUTE '...'.
MCP_RO_SETTINGS = (
    ("default_transaction_read_only=on", "default_transaction_read_only = on"),
    ("statement_timeout=10s", "statement_timeout = ''10s''"),
)


def _object_schemas() -> list[str]:
    return sorted({obj.split(".", 1)[0] for obj in MCP_RO_OBJECTS})


def upgrade() -> None:
    # db_reset used to grant ALL on schema public to PUBLIC, which let every
    # role, including these two, create tables there. Grant the migration
    # role its own USAGE and CREATE first so later migrations never depend on
    # the PUBLIC grant (a no-op if it already owns public or holds them).
    op.execute("GRANT USAGE, CREATE ON SCHEMA public TO CURRENT_USER")
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")

    for role in (MCP_RO_ROLE, TEST_CLEANUP_ROLE):
        op.execute(
            f"DO $$ BEGIN"
            f" CREATE ROLE {role} NOLOGIN;"
            f" EXCEPTION WHEN duplicate_object THEN NULL;"
            f" END $$"
        )

    for schema in MCP_RO_SCHEMAS:
        op.execute(f"GRANT USAGE ON SCHEMA {schema} TO {MCP_RO_ROLE}")
        op.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {MCP_RO_ROLE}")

        for owner in DEFAULT_PRIVILEGE_OWNERS:
            op.execute(
                f"DO $$ BEGIN "
                f"  EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA %I GRANT SELECT ON TABLES TO {MCP_RO_ROLE}', '{owner}', '{schema}'); "
                f"EXCEPTION "
                f"  WHEN undefined_object THEN NULL; "
                f"  WHEN insufficient_privilege THEN "
                f"    RAISE NOTICE 'Skipping ALTER DEFAULT PRIVILEGES for role % due to insufficient privileges', '{owner}'; "
                f"END $$"
            )

    # No default privileges in public or ca_biositing: new objects there stay
    # unreadable until a migration adds them to the allowlist.
    for schema in _object_schemas():
        op.execute(f"GRANT USAGE ON SCHEMA {schema} TO {MCP_RO_ROLE}")
    op.execute(f"GRANT SELECT ON {', '.join(MCP_RO_OBJECTS)} TO {MCP_RO_ROLE}")

    op.execute(f"REVOKE ALL ON SCHEMA auth FROM {MCP_RO_ROLE}")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA auth FROM {MCP_RO_ROLE}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA auth FROM {MCP_RO_ROLE}")

    # Session defaults only (see the module docstring). Deliberately not
    # wrapped in an exception handler: on Cloud SQL this needs ADMIN OPTION on
    # the role, and the migration should fail loudly rather than leave the
    # defaults missing. Skipped when the exact setting is already present, so
    # an operator can apply it as postgres and rerun the migration.
    for setting, sql in MCP_RO_SETTINGS:
        op.execute(
            f"DO $$ BEGIN"
            f" IF NOT EXISTS (SELECT 1 FROM pg_roles"
            f" WHERE rolname = '{MCP_RO_ROLE}'"
            f" AND rolconfig @> ARRAY['{setting}']) THEN"
            f" EXECUTE 'ALTER ROLE {MCP_RO_ROLE} SET {sql}';"
            f" END IF;"
            f" END $$"
        )

    op.execute(f"GRANT USAGE ON SCHEMA auth TO {TEST_CLEANUP_ROLE}")
    op.execute(f"GRANT DELETE ON {', '.join(CLEANUP_TABLES)} TO {TEST_CLEANUP_ROLE}")
    for table, columns in CLEANUP_COLUMNS.items():
        op.execute(f"GRANT SELECT ({', '.join(columns)}) ON {table} TO {TEST_CLEANUP_ROLE}")


def downgrade() -> None:
    # Roles are not dropped: Pulumi owns the Cloud SQL logins for them.
    # PUBLIC CREATE on schema public is not re-granted: the prior state is
    # unknown, and re-granting would reopen the hole.
    for table, columns in CLEANUP_COLUMNS.items():
        op.execute(f"REVOKE SELECT ({', '.join(columns)}) ON {table} FROM {TEST_CLEANUP_ROLE}")
    op.execute(f"REVOKE DELETE ON {', '.join(CLEANUP_TABLES)} FROM {TEST_CLEANUP_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA auth FROM {TEST_CLEANUP_ROLE}")

    # On Cloud SQL, biocirv_user may lack ADMIN OPTION on the role (the
    # upgrade's postgres fallback), so RESET would fail the whole downgrade.
    for setting in ("statement_timeout", "default_transaction_read_only"):
        op.execute(
            f"DO $$ BEGIN"
            f" ALTER ROLE {MCP_RO_ROLE} RESET {setting};"
            f" EXCEPTION WHEN insufficient_privilege THEN"
            f" RAISE NOTICE 'Cannot reset {setting} on {MCP_RO_ROLE}; the setting is left in place. Reset it as postgres if wanted.';"
            f" END $$"
        )

    op.execute(f"REVOKE SELECT ON {', '.join(MCP_RO_OBJECTS)} FROM {MCP_RO_ROLE}")
    for schema in _object_schemas():
        op.execute(f"REVOKE USAGE ON SCHEMA {schema} FROM {MCP_RO_ROLE}")

    for schema in MCP_RO_SCHEMAS:
        for owner in DEFAULT_PRIVILEGE_OWNERS:
            op.execute(
                f"DO $$ BEGIN "
                f"  ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA {schema} "
                f"  REVOKE SELECT ON TABLES FROM {MCP_RO_ROLE}; "
                f"EXCEPTION "
                f"  WHEN undefined_object THEN NULL; "
                f"  WHEN insufficient_privilege THEN "
                f"    RAISE NOTICE 'Skipping ALTER DEFAULT PRIVILEGES for role % due to insufficient privileges', '{owner}'; "
                f"END $$"
            )
        op.execute(f"REVOKE SELECT ON ALL TABLES IN SCHEMA {schema} FROM {MCP_RO_ROLE}")
        op.execute(f"REVOKE USAGE ON SCHEMA {schema} FROM {MCP_RO_ROLE}")
