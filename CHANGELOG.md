# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project uses [Calendar Versioning](https://calver.org/) (CalVer) with the
scheme `YYYY.M.D`.

## [Unreleased]

### Added

- `ca_biositing.datamodels.config` auto-detects Docker vs. local execution: the
  Postgres host defaults to `localhost` outside Docker, and a `DATABASE_URL`
  using the Compose host `db` is rewritten to `localhost:POSTGRES_PORT`.
- Admin user endpoints: `GET /v1/auth/users`, `PATCH /v1/auth/users/{id}`
  (audited in `auth.api_user_audit`), and
  `GET`/`DELETE /v1/auth/users/{id}/mcp-grants` (#603).
- MCP server at `/mcp` behind `MCP_ENABLED` (off by default): AuthKit, API JWT
  and API key bearer tokens, the `/mcp/login` Google sign-in bridge for WorkOS
  AuthKit, and a read-only `list_geoids` tool (#603).

### Changed

- API access tokens carry `token_use: "api"`, and portal tokens are signed with
  a separate `PORTAL_JWT_SECRET_KEY`. Tokens issued before this change are
  rejected, so every user has to sign in again once (#603).
- The webservice refuses to start outside `DEPLOYMENT_ENV=local` when required
  secrets are missing or set to known defaults (#603).
- The global error handlers return an opaque `ref` instead of exception text
  (except under `/v1/geospatial`, which returns no `ref`), and `/health` reports
  `"database": "unavailable"` without the underlying error (#603).
- Emails on `auth.api_user` are trimmed and lowercased (migration `0042`).
  Uniqueness is not enforced yet (#603).

[Unreleased]:
  https://github.com/sustainability-software-lab/ca-biositing/commits/main
