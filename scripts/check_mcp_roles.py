"""Fail if the MCP database roles drift from their intended settings and grants (#602).

biocirv_mcp_ro must be read-only with a statement timeout, read the data
schemas (public, ca_biositing, data_portal, biocirv_public), and hold no
write privilege on any table in any non-system schema, including auth.
biocirv_test_cleanup may only SELECT and DELETE the auth tables and holds no
other table privilege anywhere. Neither role may hold superuser, CREATEROLE,
or CREATEDB, be a member of Cloud SQL's cloudsqlsuperuser, or have CREATE on
any non-system schema.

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
MCP_RO_READ_SCHEMAS = ("public", "ca_biositing", "data_portal", "biocirv_public")
CLEANUP_TABLES = ("auth.api_user", "auth.api_key")
SYSTEM_SCHEMAS = ("pg_catalog", "information_schema")
TABLE_PRIVILEGES = (
    "SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER",
)
CLEANUP_REQUIRED_PRIVILEGES = ("SELECT", "DELETE")
WRITE_PRIVILEGES = tuple(p for p in TABLE_PRIVILEGES if p != "SELECT")

# Every table privilege a role holds outside pg_catalog, information_schema,
# and pg_toast*, flagging privileges PUBLIC also holds (e.g. SELECT on
# PostGIS's spatial_ref_sys), which are not grants to the role itself.
HELD_PRIVILEGES = sa.text(
    "SELECT n.nspname || '.' || c.relname, p.priv, "
    "EXISTS (SELECT 1 FROM aclexplode(c.relacl) a "
    "  WHERE a.grantee = 0 AND a.privilege_type = p.priv) "
    "FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "CROSS JOIN unnest(CAST(:privs AS text[])) AS p(priv) "
    "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') "
    "AND n.nspname <> ALL(:system) "
    "AND n.nspname NOT LIKE 'pg\\_toast%' "
    "AND has_table_privilege(:role, c.oid, p.priv) "
    "ORDER BY 1, 2"
)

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


def _schema_create_violations(conn: sa.Connection) -> list[str]:
    rows = conn.execute(
        sa.text(
            "SELECT r.role, n.nspname FROM unnest(CAST(:roles AS text[])) AS r(role) "
            "CROSS JOIN pg_namespace n "
            "WHERE n.nspname <> ALL(:system) "
            "AND n.nspname NOT LIKE 'pg\\_toast%' "
            "AND has_schema_privilege(r.role, n.oid, 'CREATE') "
            "ORDER BY 1, 2"
        ),
        {"roles": list(ROLES), "system": list(SYSTEM_SCHEMAS)},
    )
    return [f"{role} has CREATE on schema {schema}" for role, schema in rows]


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
        if not conn.execute(
            sa.text("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = :s)"),
            {"s": schema},
        ).scalar():
            violations.append(f"read schema {schema} does not exist")
            continue
        if not conn.execute(
            sa.text("SELECT has_schema_privilege(:role, :s, 'USAGE')"),
            {"role": MCP_RO_ROLE, "s": schema},
        ).scalar():
            violations.append(f"{MCP_RO_ROLE} lacks USAGE on schema {schema}")
        for table in conn.execute(TABLES_IN_SCHEMA, {"schema": schema}).scalars():
            if not _has_table_privilege(conn, MCP_RO_ROLE, table, "SELECT"):
                violations.append(f"{MCP_RO_ROLE} lacks SELECT on {table}")

    writes = conn.execute(
        HELD_PRIVILEGES,
        {
            "role": MCP_RO_ROLE,
            "privs": list(WRITE_PRIVILEGES),
            "system": list(SYSTEM_SCHEMAS),
        },
    )
    violations.extend(f"{MCP_RO_ROLE} has {priv} on {table}" for table, priv, _ in writes)
    return violations


def _test_cleanup_violations(conn: sa.Connection) -> list[str]:
    held = conn.execute(
        HELD_PRIVILEGES,
        {
            "role": TEST_CLEANUP_ROLE,
            "privs": list(TABLE_PRIVILEGES),
            "system": list(SYSTEM_SCHEMAS),
        },
    ).all()
    held_set = {(table, priv) for table, priv, _ in held}

    violations = [
        f"{TEST_CLEANUP_ROLE} lacks USAGE on schema {schema}"
        for schema in sorted({t.split(".", 1)[0] for t in CLEANUP_TABLES})
        if not conn.execute(
            sa.text("SELECT has_schema_privilege(:role, :s, 'USAGE')"),
            {"role": TEST_CLEANUP_ROLE, "s": schema},
        ).scalar()
    ]
    violations += [
        f"{TEST_CLEANUP_ROLE} lacks {priv} on {table}"
        for table in CLEANUP_TABLES
        for priv in CLEANUP_REQUIRED_PRIVILEGES
        if (table, priv) not in held_set
    ]
    for table, priv, public_holds in held:
        if table in CLEANUP_TABLES and priv in CLEANUP_REQUIRED_PRIVILEGES:
            continue
        if priv == "SELECT" and public_holds:
            continue
        violations.append(f"{TEST_CLEANUP_ROLE} has {priv} on {table}")
    return violations


def find_violations(conn: sa.Connection) -> list[str]:
    return (
        _attribute_violations(conn)
        + _schema_create_violations(conn)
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
