"""Create MCP read-only and test-cleanup roles (#602)

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-02

biocirv_mcp_ro mirrors biocirv_readonly (SELECT on public, ca_biositing,
data_portal, biocirv_public, plus default privileges) with no access to the
auth schema, and is pinned to read-only transactions with a 10s statement
timeout.
biocirv_test_cleanup may only SELECT and DELETE the auth tables.

Pulumi creates the Cloud SQL logins; this migration creates NOLOGIN roles only
where they are missing (production cleanup, local, CI). scripts/check_mcp_roles.py
verifies the result in CI.

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0037"
down_revision: Union[str, Sequence[str], None] = "0036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MCP_RO_ROLE = "biocirv_mcp_ro"
TEST_CLEANUP_ROLE = "biocirv_test_cleanup"
READ_SCHEMAS = ("public", "ca_biositing", "data_portal", "biocirv_public")
DEFAULT_PRIVILEGE_OWNERS = ("biocirv_user", "postgres")
CLEANUP_TABLES = ("auth.api_user", "auth.api_key")
# (rolconfig entry, ALTER ROLE ... SET clause); the clause is inside EXECUTE '...'.
MCP_RO_SETTINGS = (
    ("default_transaction_read_only=on", "default_transaction_read_only = on"),
    ("statement_timeout=10s", "statement_timeout = ''10s''"),
)


def upgrade() -> None:
    # db_reset used to grant ALL on schema public to PUBLIC, which let every
    # role, including these two, create tables there. Trusted writers keep
    # their explicit grants.
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")

    for role in (MCP_RO_ROLE, TEST_CLEANUP_ROLE):
        op.execute(
            f"DO $$ BEGIN"
            f" CREATE ROLE {role} NOLOGIN;"
            f" EXCEPTION WHEN duplicate_object THEN NULL;"
            f" END $$"
        )

    for schema in READ_SCHEMAS:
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

    op.execute(f"REVOKE ALL ON SCHEMA auth FROM {MCP_RO_ROLE}")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA auth FROM {MCP_RO_ROLE}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA auth FROM {MCP_RO_ROLE}")

    # Deliberately not wrapped in an exception handler: on Cloud SQL this needs
    # ADMIN OPTION on the role, and a silently missing statement_timeout would
    # be a security regression. Fail the migration instead. Skipped when the
    # exact setting is already present, so an operator can apply it as
    # postgres and rerun the migration.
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
    op.execute(f"GRANT SELECT, DELETE ON {', '.join(CLEANUP_TABLES)} TO {TEST_CLEANUP_ROLE}")


def downgrade() -> None:
    # Roles are not dropped: Pulumi owns the Cloud SQL logins for them.
    # PUBLIC CREATE on schema public is not re-granted: the prior state is
    # unknown, and re-granting would reopen the hole.
    op.execute(f"REVOKE ALL ON {', '.join(CLEANUP_TABLES)} FROM {TEST_CLEANUP_ROLE}")
    op.execute(f"REVOKE ALL ON SCHEMA auth FROM {TEST_CLEANUP_ROLE}")

    op.execute(f"ALTER ROLE {MCP_RO_ROLE} RESET statement_timeout")
    op.execute(f"ALTER ROLE {MCP_RO_ROLE} RESET default_transaction_read_only")

    for schema in READ_SCHEMAS:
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
        op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA {schema} FROM {MCP_RO_ROLE}")
        op.execute(f"REVOKE USAGE ON SCHEMA {schema} FROM {MCP_RO_ROLE}")
