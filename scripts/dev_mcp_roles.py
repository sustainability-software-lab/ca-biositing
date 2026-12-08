"""Give the local MCP database roles LOGIN and dev passwords (#602).

Migration 0039 creates biocirv_mcp_ro and biocirv_test_cleanup as NOLOGIN.
This script enables login with publicly known dev passwords, so it is meant
for a local database only. Its guards reduce the risk of hitting anything else
but cannot prove the server is local: it refuses any host other than
localhost, 127.0.0.1, or the Compose service `db`, and the Cloud SQL proxy
ports used for staging (5434) and production (5435). Because a Cloud SQL proxy
can listen on any local port, it also refuses servers that have the
cloudsqlsuperuser role or whose current database is not biocirv_db. A tunnel
to some other Postgres would still pass, so before changing anything it prints
the server's address, port, database, and version and asks you to type `yes`.
--yes skips the prompt; without it, a non-interactive stdin is refused.

Usage:
    pixi run db-mcp-roles-local
    python scripts/dev_mcp_roles.py --yes
"""

from __future__ import annotations

import argparse
import os
import sys

import sqlalchemy as sa
from sqlalchemy.engine import URL, make_url

LOCAL_DATABASE = "biocirv_db"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "db")
PROXY_PORTS = (5434, 5435)
# libpq lets these URL query parameters override the host, port, or database.
TARGET_QUERY_KEYS = ("host", "hostaddr", "port", "service", "servicefile", "dbname", "options")
TARGET_ENV_VARS = (
    "PGSERVICE", "PGHOST", "PGHOSTADDR", "PGSERVICEFILE", "PGPORT", "PGDATABASE",
)
DEV_PASSWORDS = {
    "biocirv_mcp_ro": "biocirv_mcp_ro_dev",
    "biocirv_test_cleanup": "biocirv_test_cleanup_dev",
}


def assert_local(url: URL) -> None:
    if url.host not in LOCAL_HOSTS or url.port in PROXY_PORTS:
        raise SystemExit(
            f"Refusing to set dev passwords on {url.host}:{url.port}; "
            "this script only targets a local database"
        )
    overrides = sorted(k for k in url.query if k.lower() in TARGET_QUERY_KEYS)
    if overrides:
        raise SystemExit(
            f"Refusing to set dev passwords: URL query overrides the target ({', '.join(overrides)})"
        )


def assert_local_server(conn: sa.Connection) -> None:
    database, is_cloud_sql = conn.execute(
        sa.text(
            "SELECT current_database(), "
            "EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cloudsqlsuperuser')"
        )
    ).one()
    if is_cloud_sql:
        raise SystemExit(
            "Refusing to set dev passwords: server has the cloudsqlsuperuser role, "
            "so it is Cloud SQL, not a local database"
        )
    if database != LOCAL_DATABASE:
        raise SystemExit(
            f"Refusing to set dev passwords: connected to database {database!r}, "
            f"expected {LOCAL_DATABASE!r}"
        )


def confirm_server(conn: sa.Connection, assume_yes: bool) -> bool:
    address, port, database, version = conn.execute(
        sa.text(
            "SELECT inet_server_addr(), inet_server_port(), current_database(), version()"
        )
    ).one()
    print(
        "About to set dev passwords on:\n"
        f"  address:  {address or 'unix socket'}\n"
        f"  port:     {port}\n"
        f"  database: {database}\n"
        f"  version:  {version}"
    )
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(
            "Refusing to set dev passwords: stdin is not a terminal; "
            "rerun with --yes to confirm",
            file=sys.stderr,
        )
        return False
    if input("Type yes to continue: ").strip() != "yes":
        print("Aborted; no changes made", file=sys.stderr)
        return False
    return True


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    from ca_biositing.datamodels.config import settings

    return settings.database_url


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--yes", action="store_true", help="skip the confirmation prompt"
    )
    args = parser.parse_args(argv)

    target_env = [v for v in TARGET_ENV_VARS if os.environ.get(v)]
    if target_env:
        raise SystemExit(
            f"Refusing to set dev passwords: {', '.join(target_env)} is set; unset it first"
        )
    url = make_url(_database_url())
    assert_local(url)

    engine = sa.create_engine(url)
    with engine.begin() as conn:
        assert_local_server(conn)
        if not confirm_server(conn, args.yes):
            return 1
        existing = set(
            conn.execute(
                sa.text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:roles)"),
                {"roles": list(DEV_PASSWORDS)},
            ).scalars()
        )
        missing = [r for r in DEV_PASSWORDS if r not in existing]
        if missing:
            print(
                f"Roles {', '.join(missing)} do not exist; run `pixi run migrate` first",
                file=sys.stderr,
            )
            return 2
        for role, password in DEV_PASSWORDS.items():
            conn.execute(sa.text(f"ALTER ROLE {role} LOGIN PASSWORD '{password}'"))

    print(f"OK: {', '.join(DEV_PASSWORDS)} can log in locally with dev passwords")
    return 0


if __name__ == "__main__":
    sys.exit(main())
