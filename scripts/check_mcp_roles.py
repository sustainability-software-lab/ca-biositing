"""Fail if the MCP database roles drift from their intended settings and grants (#602).

biocirv_mcp_ro must be read-only with a statement timeout, read the data
schemas, and write nothing. biocirv_test_cleanup may only SELECT and DELETE
the auth tables. Neither role may hold superuser, CREATEROLE, or CREATEDB, or
be a member of Cloud SQL's cloudsqlsuperuser.

Usage:
    DATABASE_URL=postgresql+psycopg2://... python scripts/check_mcp_roles.py
"""

from __future__ import annotations

import os
import sys

import sqlalchemy as sa

MCP_RO_ROLE = "biocirv_mcp_ro"
TEST_CLEANUP_ROLE = "biocirv_test_cleanup"
ROLES = (MCP_RO_ROLE, TEST_CLEANUP_ROLE)

MCP_RO_SETTINGS = ("default_transaction_read_only=on", "statement_timeout=10s")
MCP_RO_READ_SCHEMAS = ("ca_biositing", "data_portal")
MCP_RO_NO_WRITE_SCHEMAS = ("public", "ca_biositing", "data_portal")
CLEANUP_TABLES = ("auth.api_user", "auth.api_key")
SYSTEM_SCHEMAS = ("pg_catalog", "information_schema")

TABLES_IN_SCHEMA = sa.text(
    "SELECT n.nspname || '.' || c.relname FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') AND n.nspname = :schema "
    "ORDER BY 1"
)


def _has_table_privilege(conn: sa.Connection, role: str, table: str, priv: str) -> bool:
    return bool(
        conn.execute(
            sa.text("SELECT has_table_privilege(:role, :t, :p)"),
            {"role": role, "t": table, "p": priv},
        ).scalar()
    )


def _attribute_violations(conn: sa.Connection) -> list[str]:
    violations = []
    rows = conn.execute(
        sa.text(
            "SELECT rolname, rolsuper, rolcreaterole, rolcreatedb "
            "FROM pg_roles WHERE rolname = ANY(:roles)"
        ),
        {"roles": list(ROLES)},
    )
    for name, is_super, create_role, create_db in rows:
        for flag, value in (
            ("SUPERUSER", is_super),
            ("CREATEROLE", create_role),
            ("CREATEDB", create_db),
        ):
            if value:
                violations.append(f"{name} has {flag}")

    has_cloudsqlsuperuser = conn.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cloudsqlsuperuser')")
    ).scalar()
    if has_cloudsqlsuperuser:
        for role in ROLES:
            if conn.execute(
                sa.text("SELECT pg_has_role(:role, 'cloudsqlsuperuser', 'MEMBER')"),
                {"role": role},
            ).scalar():
                violations.append(f"{role} is a member of cloudsqlsuperuser")
    return violations


def _mcp_ro_violations(conn: sa.Connection) -> list[str]:
    violations = []
    config = conn.execute(
        sa.text("SELECT rolconfig FROM pg_roles WHERE rolname = :role"),
        {"role": MCP_RO_ROLE},
    ).scalar() or []
    for setting in MCP_RO_SETTINGS:
        if setting not in config:
            violations.append(f"{MCP_RO_ROLE} rolconfig missing {setting} (has {config})")

    for schema in MCP_RO_READ_SCHEMAS:
        tables = conn.execute(TABLES_IN_SCHEMA, {"schema": schema}).scalars().all()
        if not any(_has_table_privilege(conn, MCP_RO_ROLE, t, "SELECT") for t in tables):
            violations.append(f"{MCP_RO_ROLE} cannot SELECT any table in {schema}")

    for schema in MCP_RO_NO_WRITE_SCHEMAS:
        for table in conn.execute(TABLES_IN_SCHEMA, {"schema": schema}).scalars():
            for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "TRIGGER", "REFERENCES"):
                if _has_table_privilege(conn, MCP_RO_ROLE, table, priv):
                    violations.append(f"{MCP_RO_ROLE} has {priv} on {table}")
    return violations


def _test_cleanup_violations(conn: sa.Connection) -> list[str]:
    violations = []
    for table in CLEANUP_TABLES:
        for priv in ("SELECT", "DELETE"):
            if not _has_table_privilege(conn, TEST_CLEANUP_ROLE, table, priv):
                violations.append(f"{TEST_CLEANUP_ROLE} lacks {priv} on {table}")
        for priv in ("INSERT", "UPDATE", "TRUNCATE"):
            if _has_table_privilege(conn, TEST_CLEANUP_ROLE, table, priv):
                violations.append(f"{TEST_CLEANUP_ROLE} has {priv} on {table}")

    # Grants to PUBLIC (e.g. PostGIS's spatial_ref_sys) are not grants to this role.
    readable = conn.execute(
        sa.text(
            "SELECT n.nspname || '.' || c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') "
            "AND n.nspname <> 'auth' AND n.nspname <> ALL(:system) "
            "AND n.nspname NOT LIKE 'pg\\_toast%' "
            "AND has_table_privilege(:role, c.oid, 'SELECT') "
            "AND NOT EXISTS (SELECT 1 FROM aclexplode(c.relacl) a "
            "  WHERE a.grantee = 0 AND a.privilege_type = 'SELECT') "
            "ORDER BY 1"
        ),
        {"role": TEST_CLEANUP_ROLE, "system": list(SYSTEM_SCHEMAS)},
    ).scalars()
    violations.extend(f"{TEST_CLEANUP_ROLE} can SELECT {t}" for t in readable)
    return violations


def find_violations(conn: sa.Connection) -> list[str]:
    return (
        _attribute_violations(conn)
        + _mcp_ro_violations(conn)
        + _test_cleanup_violations(conn)
    )


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2

    engine = sa.create_engine(url)
    with engine.connect() as conn:
        existing = set(
            conn.execute(
                sa.text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:roles)"),
                {"roles": list(ROLES)},
            ).scalars()
        )
        missing = [r for r in ROLES if r not in existing]
        if missing:
            print(
                f"Roles {', '.join(missing)} do not exist; nothing was verified",
                file=sys.stderr,
            )
            return 2
        violations = find_violations(conn)

    if violations:
        print("MCP role violations:", file=sys.stderr)
        for v in violations:
            print(f"  - {v}", file=sys.stderr)
        return 1

    print(f"OK: {', '.join(ROLES)} have the expected settings and grants")
    return 0


if __name__ == "__main__":
    sys.exit(main())
