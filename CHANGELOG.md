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

[Unreleased]:
  https://github.com/sustainability-software-lab/ca-biositing/commits/main
