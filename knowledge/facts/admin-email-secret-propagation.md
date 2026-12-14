---
type: Fact
title: "ADMIN_EMAIL secret: how it reaches the seed-admin job and why changing it does not update the database"
description: "ADMIN_EMAIL flows GitHub secret to Pulumi to the seed-admin job env; seeding only fills an empty admin email, so changing the secret later never updates auth.api_user."
tags: [admin, auth, seed-admin, pulumi, github-actions, secrets, deploy]
generated: { by: "copilot-sdk-vscode:claude-opus-5-5", at: "2026-12-14T18:30:51Z" }
status: stable
governance: context
code_refs: [scripts/create_admin.py, scripts/cloud-seed-admin.sh, deployment/cloud/gcp/infrastructure/config.py, deployment/cloud/gcp/infrastructure/deploy.py, .github/workflows/deploy-staging.yml, .github/workflows/deploy-production.yml, tests/test_create_admin.py]
---

## Summary
`ADMIN_EMAIL` is a GitHub Actions secret (repository level, plus a Dependabot copy) that the deploy workflows export to Pulumi. Pulumi copies it into the env of the `biocirv-<env>-seed-admin` Cloud Run job, which runs `scripts/create_admin.py --username admin --email "$ADMIN_EMAIL"`. The value in the database is `auth.api_user.email` for `username = 'admin'`.

## What a later change to the secret does
1. **Nothing immediately.** Editing a GitHub secret does not trigger a workflow; the value is read on the next run of `deploy-staging.yml` / `deploy-production.yml`.
2. **That deploy updates only the seed-admin job definition.** Pulumi sees a changed env value on the job and rewrites it. No other resource reads `ADMIN_EMAIL`.
3. **The database is filled, never overwritten.** Seeding is manual (`DEPLOY_ENV=<env> pixi run -e deployment cloud-seed-admin`). `create_admin.py` sets the email on an existing admin only when that admin has no email; an existing email is kept (`tests/test_create_admin.py::test_keeps_existing_email`). Values are trimmed and lowercased; a blank value counts as absent.

So after the first successful seed, changing the secret does not change `auth.api_user.email`.

## Changing the admin email for real
Update the row directly over the Cloud SQL Auth Proxy (staging :5434, production :5435), and update the secret too so a future seed of a fresh database uses the new address:

```sql
UPDATE auth.api_user SET email = lower(trim('new@example.org')) WHERE username = 'admin';
```

This is a data change, not a schema change, so no migration is needed.

## Checking current state
- Secret exists: `gh secret list -R sustainability-software-lab/ca-biositing` (and `--app dependabot`). Values are never shown.
- Value Pulumi uses: `DEPLOY_ENV=<env> pixi run -e deployment cloud-outputs-direct`.
- Value in the database: `SELECT username, email FROM auth.api_user WHERE username = 'admin';`

## Failure mode
`pulumi_program()` raises if `ADMIN_EMAIL` is unset or blank, so preview and deploy jobs (including Dependabot-triggered previews, which only see Dependabot secrets) fail without it. Local `cloud-plan` / `cloud-deploy` runs need it exported too.

## Design note
Fill-only behavior is deliberate in PR #615 (#602). Making the secret the source of truth would require `create_admin.py` to overwrite an existing admin email, which is a design change to discuss first.

# Related Concepts
- [Pulumi Automation API program: modules, stacks, naming, and commands](../architecture/infra-pulumi-program.md): ADMIN_EMAIL path and seed-admin fill-only semantics
- [GitHub Actions deploy chain: docker-build, staging/production deploy, migrations, ETL trigger](../architecture/infra-ci-cd-pipelines.md): ADMIN_EMAIL path and seed-admin fill-only semantics
- [Auth tables: api_user (JWT login) and api_key (hashed keys with DB rate limit)](../architecture/datamodels-auth.md): ADMIN_EMAIL path and seed-admin fill-only semantics
