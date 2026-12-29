"""Fail if the MCP database roles drift from their intended settings and grants (#602).

biocirv_mcp_ro must have its read-only and statement-timeout role defaults and
no per-database setting overriding them. It must read every relation in
data_portal and biocirv_public, and the allowlisted objects in public and
ca_biositing (with USAGE on those schemas). It must not be able to SELECT any
other relation in any non-system schema; the only exception is SELECT that
PUBLIC holds on a relation outside auth (e.g. PostGIS's spatial_ref_sys). It
holds no write privilege on any table in any non-system schema, including auth.

biocirv_test_cleanup must hold table-level DELETE on the auth tables and SELECT
on exactly the allowlisted columns of them: no other column (hashed_password,
key_hash, ...) and no table-level SELECT. It holds no other table privilege
anywhere, with the same PUBLIC exception outside auth. With --production it
must not be able to log in.

For both roles: no SUPERUSER, CREATEROLE, or CREATEDB; no membership, direct
or indirect, in any role other than pg_read_all_settings; no CREATE on any
non-system schema; no USAGE or UPDATE on any sequence in a non-system schema;
no per-database role settings; no column-level INSERT, UPDATE, or REFERENCES;
and no default privileges (pg_default_acl) except biocirv_mcp_ro's SELECT on
tables in data_portal and biocirv_public.

Exit codes: 0 OK, 1 violations, 2 setup error.

Usage:
    DATABASE_URL=postgresql+psycopg2://... python scripts/check_mcp_roles.py [--production]
"""

from __future__ import annotations

import argparse
import os
import sys

import sqlalchemy as sa

MCP_RO_ROLE = "biocirv_mcp_ro"
TEST_CLEANUP_ROLE = "biocirv_test_cleanup"
ROLES = (MCP_RO_ROLE, TEST_CLEANUP_ROLE)

MCP_RO_SETTINGS = ("default_transaction_read_only=on", "statement_timeout=10s")
# Keep these in sync with alembic/versions/0041_create_mcp_readonly_and_test_cleanup_roles.py
# 0042_add_google_sub_and_api_user_audit.py, and 0043_add_mcp_rate_window.py
# (the script cannot import migrations).
MCP_RO_SCHEMAS = ("data_portal", "biocirv_public")
MCP_RO_OBJECTS = (
    "public.resource",
    "public.resource_availability",
    "public.usda_commodity",
    "public.resource_usda_commodity_map",
    "ca_biositing.analysis_data_view",
    "ca_biositing.usda_census_view",
    "ca_biositing.usda_survey_view",
    "ca_biositing.usda_resource_commodity_view",
)
CLEANUP_COLUMNS = {
    "auth.api_user": ("id", "username", "email", "created_at"),
    "auth.api_key": ("id", "api_user_id", "name", "created_at"),
    "auth.api_user_audit": ("id", "actor_id", "target_id", "at"),
    "auth.mcp_rate_window": ("api_user_id", "window_start"),
}
CLEANUP_TABLES = tuple(CLEANUP_COLUMNS)
ALLOWED_MEMBERSHIPS = ("pg_read_all_settings",)
# The PUBLIC-SELECT exemption never applies here.
PRIVATE_SCHEMAS = ("auth",)
SYSTEM_SCHEMAS = ("pg_catalog", "information_schema")
TABLE_PRIVILEGES = (
    "SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER",
)
WRITE_PRIVILEGES = tuple(p for p in TABLE_PRIVILEGES if p != "SELECT")
SEQUENCE_PRIVILEGES = ("USAGE", "UPDATE")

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

HELD_SEQUENCE_PRIVILEGES = sa.text(
    "SELECT n.nspname || '.' || c.relname, p.priv "
    "FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "CROSS JOIN unnest(CAST(:privs AS text[])) AS p(priv) "
    "WHERE c.relkind = 'S' "
    "AND n.nspname <> ALL(:system) "
    "AND n.nspname NOT LIKE 'pg\\_toast%' "
    "AND has_sequence_privilege(:role, c.oid, p.priv) "
    "ORDER BY 1, 2"
)

MEMBERSHIPS = sa.text(
    "WITH RECURSIVE m(roleid) AS ("
    "  SELECT am.roleid FROM pg_auth_members am "
    "  WHERE am.member = CAST(:role AS regrole) "
    "  UNION "
    "  SELECT am.roleid FROM pg_auth_members am JOIN m ON am.member = m.roleid"
    ") SELECT r.rolname FROM m JOIN pg_roles r ON r.oid = m.roleid ORDER BY 1"
)

# Relations where a role can SELECT at least one column but not the whole
# table. has_table_privilege misses these column-level grants.
COLUMN_ONLY_SELECT = sa.text(
    "SELECT n.nspname || '.' || c.relname FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') "
    "AND n.nspname <> ALL(:system) "
    "AND n.nspname NOT LIKE 'pg\\_toast%' "
    "AND has_any_column_privilege(:role, c.oid, 'SELECT') "
    "AND NOT has_table_privilege(:role, c.oid, 'SELECT') "
    "ORDER BY 1"
)

# Column-level write-capable grants. has_table_privilege misses these; neither
# MCP role may hold any.
COLUMN_WRITES = sa.text(
    "SELECT n.nspname || '.' || c.relname, p.priv FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "CROSS JOIN unnest(CAST(:privs AS text[])) AS p(priv) "
    "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') "
    "AND n.nspname <> ALL(:system) "
    "AND n.nspname NOT LIKE 'pg\\_toast%' "
    "AND has_any_column_privilege(:role, c.oid, p.priv) "
    "AND NOT has_table_privilege(:role, c.oid, p.priv) "
    "ORDER BY 1, 2"
)
COLUMN_WRITE_PRIVILEGES = ("INSERT", "UPDATE", "REFERENCES")

# Default privileges granted to a role (pg_default_acl), by schema (NULL for
# global defaults), object type, and privilege.
DEFAULT_ACLS = sa.text(
    "SELECT n.nspname, d.defaclobjtype, a.privilege_type "
    "FROM pg_default_acl d "
    "LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace "
    "CROSS JOIN aclexplode(d.defaclacl) a "
    "WHERE a.grantee = CAST(:role AS regrole) "
    "ORDER BY 1, 2, 3"
)

COLUMNS = sa.text(
    "SELECT attname FROM pg_attribute "
    "WHERE attrelid = CAST(:t AS regclass) AND attnum > 0 AND NOT attisdropped "
    "ORDER BY attnum"
)


def _schema(relation: str) -> str:
    return relation.split(".", 1)[0]


def _public_exempt(relation: str, priv: str, public_holds: bool) -> bool:
    return priv == "SELECT" and public_holds and _schema(relation) not in PRIVATE_SCHEMAS


def _has_table_privilege(conn: sa.Connection, role: str, table: str, priv: str) -> bool:
    return bool(
        conn.execute(
            sa.text("SELECT has_table_privilege(:role, :t, :p)"),
            {"role": role, "t": table, "p": priv},
        ).scalar()
    )


def _has_schema_usage(conn: sa.Connection, role: str, schema: str) -> bool:
    return bool(
        conn.execute(
            sa.text("SELECT has_schema_privilege(:role, :s, 'USAGE')"),
            {"role": role, "s": schema},
        ).scalar()
    )


def _relation_exists(conn: sa.Connection, relation: str) -> bool:
    return conn.execute(
        sa.text("SELECT to_regclass(:t) IS NOT NULL"), {"t": relation}
    ).scalar()


def _held(conn: sa.Connection, role: str, privs: tuple[str, ...]) -> list[tuple[str, str, bool]]:
    return conn.execute(
        HELD_PRIVILEGES,
        {"role": role, "privs": list(privs), "system": list(SYSTEM_SCHEMAS)},
    ).all()


def _column_only_select(conn: sa.Connection, role: str) -> list[str]:
    return list(
        conn.execute(
            COLUMN_ONLY_SELECT, {"role": role, "system": list(SYSTEM_SCHEMAS)}
        ).scalars()
    )


def _column_write_violations(conn: sa.Connection) -> list[str]:
    violations = []
    for role in ROLES:
        rows = conn.execute(
            COLUMN_WRITES,
            {
                "role": role,
                "privs": list(COLUMN_WRITE_PRIVILEGES),
                "system": list(SYSTEM_SCHEMAS),
            },
        )
        violations.extend(
            f"{role} has column-level {priv} on {table}" for table, priv in rows
        )
    return violations


def _default_acl_violations(conn: sa.Connection) -> list[str]:
    """Only biocirv_mcp_ro's SELECT-on-tables defaults in its read schemas are allowed."""
    violations = []
    for role in ROLES:
        for schema, objtype, priv in conn.execute(DEFAULT_ACLS, {"role": role}):
            allowed = (
                role == MCP_RO_ROLE
                and schema in MCP_RO_SCHEMAS
                and objtype == "r"
                and priv == "SELECT"
            )
            if not allowed:
                where = f"schema {schema}" if schema else "all schemas"
                violations.append(
                    f"{role} has default {priv} privileges "
                    f"(object type {objtype}) in {where}"
                )
    return violations


def _attribute_violations(conn: sa.Connection, production: bool) -> list[str]:
    violations = []
    rows = conn.execute(
        sa.text(
            "SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolcanlogin "
            "FROM pg_roles WHERE rolname = ANY(:roles) ORDER BY 1"
        ),
        {"roles": list(ROLES)},
    )
    for name, is_super, create_role, create_db, can_login in rows:
        for flag, value in (
            ("SUPERUSER", is_super),
            ("CREATEROLE", create_role),
            ("CREATEDB", create_db),
        ):
            if value:
                violations.append(f"{name} has {flag}")
        if production and name == TEST_CLEANUP_ROLE and can_login:
            violations.append(f"{name} can log in (LOGIN) on production")
    return violations


def _membership_violations(conn: sa.Connection) -> list[str]:
    return [
        f"{role} is a member of {parent}"
        for role in ROLES
        for parent in conn.execute(MEMBERSHIPS, {"role": role}).scalars()
        if parent not in ALLOWED_MEMBERSHIPS
    ]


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


def _sequence_violations(conn: sa.Connection) -> list[str]:
    return [
        f"{role} has {priv} on sequence {seq}"
        for role in ROLES
        for seq, priv in conn.execute(
            HELD_SEQUENCE_PRIVILEGES,
            {"role": role, "privs": list(SEQUENCE_PRIVILEGES), "system": list(SYSTEM_SCHEMAS)},
        )
    ]


def _db_setting_violations(conn: sa.Connection) -> list[str]:
    rows = conn.execute(
        sa.text(
            "SELECT r.rolname, d.datname, s.setconfig FROM pg_db_role_setting s "
            "JOIN pg_roles r ON r.oid = s.setrole "
            "LEFT JOIN pg_database d ON d.oid = s.setdatabase "
            "WHERE r.rolname = ANY(:roles) AND s.setdatabase <> 0 "
            "ORDER BY 1, 2"
        ),
        {"roles": list(ROLES)},
    )
    return [
        f"{role} has per-database settings in {database}: {config}"
        for role, database, config in rows
    ]


def _mcp_ro_violations(conn: sa.Connection) -> list[str]:
    violations = []
    config = conn.execute(
        sa.text("SELECT rolconfig FROM pg_roles WHERE rolname = :role"),
        {"role": MCP_RO_ROLE},
    ).scalar() or []
    for setting in MCP_RO_SETTINGS:
        if setting not in config:
            violations.append(f"{MCP_RO_ROLE} rolconfig missing {setting} (has {config})")

    for schema in MCP_RO_SCHEMAS:
        if not conn.execute(
            sa.text("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = :s)"),
            {"s": schema},
        ).scalar():
            violations.append(f"read schema {schema} does not exist")
            continue
        if not _has_schema_usage(conn, MCP_RO_ROLE, schema):
            violations.append(f"{MCP_RO_ROLE} lacks USAGE on schema {schema}")
        for table in conn.execute(TABLES_IN_SCHEMA, {"schema": schema}).scalars():
            if not _has_table_privilege(conn, MCP_RO_ROLE, table, "SELECT"):
                violations.append(f"{MCP_RO_ROLE} lacks SELECT on {table}")

    for schema in sorted({_schema(obj) for obj in MCP_RO_OBJECTS}):
        if not _has_schema_usage(conn, MCP_RO_ROLE, schema):
            violations.append(f"{MCP_RO_ROLE} lacks USAGE on schema {schema}")
    for obj in MCP_RO_OBJECTS:
        if not _relation_exists(conn, obj):
            violations.append(f"allowlisted object {obj} does not exist")
        elif not _has_table_privilege(conn, MCP_RO_ROLE, obj, "SELECT"):
            violations.append(f"{MCP_RO_ROLE} lacks SELECT on {obj}")

    for table, _, public_holds in _held(conn, MCP_RO_ROLE, ("SELECT",)):
        if _schema(table) in MCP_RO_SCHEMAS or table in MCP_RO_OBJECTS:
            continue
        if _public_exempt(table, "SELECT", public_holds):
            continue
        violations.append(f"{MCP_RO_ROLE} can SELECT {table}")
    violations.extend(
        f"{MCP_RO_ROLE} can SELECT columns of {table}"
        for table in _column_only_select(conn, MCP_RO_ROLE)
        if _schema(table) not in MCP_RO_SCHEMAS and table not in MCP_RO_OBJECTS
    )

    violations.extend(
        f"{MCP_RO_ROLE} has {priv} on {table}"
        for table, priv, _ in _held(conn, MCP_RO_ROLE, WRITE_PRIVILEGES)
    )
    return violations


def _test_cleanup_violations(conn: sa.Connection) -> list[str]:
    held = _held(conn, TEST_CLEANUP_ROLE, TABLE_PRIVILEGES)
    held_set = {(table, priv) for table, priv, _ in held}

    violations = [
        f"{TEST_CLEANUP_ROLE} lacks USAGE on schema {schema}"
        for schema in sorted({_schema(t) for t in CLEANUP_TABLES})
        if not _has_schema_usage(conn, TEST_CLEANUP_ROLE, schema)
    ]
    violations += [
        f"{TEST_CLEANUP_ROLE} lacks DELETE on {table}"
        for table in CLEANUP_TABLES
        if (table, "DELETE") not in held_set
    ]
    for table, allowed in CLEANUP_COLUMNS.items():
        for column in conn.execute(COLUMNS, {"t": table}).scalars():
            readable = conn.execute(
                sa.text("SELECT has_column_privilege(:role, :t, :c, 'SELECT')"),
                {"role": TEST_CLEANUP_ROLE, "t": table, "c": column},
            ).scalar()
            if column in allowed and not readable:
                violations.append(f"{TEST_CLEANUP_ROLE} lacks SELECT on {table}.{column}")
            elif column not in allowed and readable:
                violations.append(f"{TEST_CLEANUP_ROLE} can SELECT {table}.{column}")

    violations.extend(
        f"{TEST_CLEANUP_ROLE} can SELECT columns of {table}"
        for table in _column_only_select(conn, TEST_CLEANUP_ROLE)
        if table not in CLEANUP_TABLES
    )

    for table, priv, public_holds in held:
        if table in CLEANUP_TABLES and priv == "DELETE":
            continue
        if _public_exempt(table, priv, public_holds):
            continue
        violations.append(f"{TEST_CLEANUP_ROLE} has {priv} on {table}")
    return violations


def find_violations(conn: sa.Connection, production: bool = False) -> list[str]:
    return (
        _attribute_violations(conn, production)
        + _membership_violations(conn)
        + _schema_create_violations(conn)
        + _sequence_violations(conn)
        + _db_setting_violations(conn)
        + _column_write_violations(conn)
        + _default_acl_violations(conn)
        + _mcp_ro_violations(conn)
        + _test_cleanup_violations(conn)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--production",
        action="store_true",
        help=f"also fail if {TEST_CLEANUP_ROLE} can log in",
    )
    args = parser.parse_args(argv)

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
        violations = find_violations(conn, production=args.production)

    if violations:
        print("MCP role violations:", file=sys.stderr)
        for v in violations:
            print(f"  - {v}", file=sys.stderr)
        return 1

    print(f"OK: {', '.join(ROLES)} have the expected settings and grants")
    return 0


if __name__ == "__main__":
    sys.exit(main())
