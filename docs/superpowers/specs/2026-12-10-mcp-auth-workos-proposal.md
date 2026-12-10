# Proposal: Use WorkOS AuthKit as the MCP Authorization Server

- **Amends:** [2026-11-19-mcp-server-design.md](2026-11-19-mcp-server-design.md)
  (§2 "Auth" decision, §3 layout and configuration, §5, §6 rows 0.5 and 1, §7,
  §10)
- **Issues:** #494 (parent), #603 (MCP PR 1), #591 (CIMD)
- **Status:** Proposal — decision needed before the PR 1 plan is written
- **Date:** 2026-12-10
- **WorkOS facts below are from the WorkOS docs as of this date:**
  [MCP](https://workos.com/docs/authkit/mcp),
  [Standalone Connect](https://workos.com/docs/authkit/connect/standalone),
  [token claims](https://workos.com/docs/authkit/connect/token-claims),
  [pricing](https://workos.com/pricing)

## 1. Decision requested

The design spec has us run **our own OAuth 2.1 authorization server** for
`/mcp`. That means dynamic client registration (DCR), `/authorize`, our own
consent page, a Google OIDC proxy, the token lifecycle and `/revoke`, all inside
the webservice. The spec rejected an external vendor ("no new vendor").

This proposal asks the team to choose one of:

| Option | Summary                                                                                                                                                                 |
| ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **A**  | Keep the spec as is: native OAuth server, Google OIDC proxy, our own consent page                                                                                       |
| **B**  | **WorkOS AuthKit + Standalone Connect.** WorkOS is the authorization server. Users log in on our page with Google, we resolve their `ApiUser`, and WorkOS issues tokens |
| **C**  | WorkOS AuthKit, standard mode: users log in on AuthKit's hosted page, and we map the AuthKit user to an `ApiUser` when a token is verified                              |

**Recommendation: B**, provided the vendor and data-sharing review (§6) can be
done quickly. It removes the largest and riskiest part of PR 1. It also keeps
`ApiUser` as the only user list and keeps our Google `sub` identity binding
unchanged. If that review would take longer than building A, choose A. C is
listed for completeness and is not recommended (§4).

The WorkOS AI installer CLI (`npx workos integrate`) is **not** part of any
option. It wires up user login for web frameworks (Next.js, Django, …) and
writes credentials to `.env.local`, which does not fit a FastAPI resource server
or our Secret Manager setup. Only the hosted AuthKit authorization server is
used.

## 2. How Option B works

```mermaid
sequenceDiagram
    autonumber
    participant C as MCP client
    participant B as User's browser
    participant W as Webservice (/mcp)
    participant A as WorkOS AuthKit
    participant G as Google OIDC

    C->>W: POST /mcp (no token)
    W-->>C: 401, WWW-Authenticate resource_metadata
    C->>W: GET /.well-known/oauth-protected-resource/mcp
    W-->>C: resource = mcp_resource_url, authorization_servers = [AUTHKIT_DOMAIN]
    C->>A: CIMD or DCR client registration
    C->>B: open /oauth2/authorize (PKCE S256, resource)
    B->>A: GET /oauth2/authorize
    A-->>B: 302 to our Login URI /mcp/login?external_auth_id=...
    B->>W: GET /mcp/login
    W-->>B: 302 to Google (MCP Google client, PKCE, state, nonce)
    B->>G: sign in
    G-->>B: 302 to /mcp/login/google/callback
    B->>W: GET /mcp/login/google/callback
    Note over W: Verify ID token, resolve ApiUser by sub or verified email<br/>(spec §5 Identity binding, unchanged)
    W->>A: POST api.workos.com/authkit/oauth2/complete<br/>external_auth_id, user.id = api_user_id, email
    A-->>W: redirect_uri
    W-->>B: 302 to redirect_uri
    B->>A: AuthKit consent screen, user approves
    A-->>B: 302 to client redirect_uri with code
    B->>C: code
    C->>A: POST /oauth2/token (code, PKCE verifier)
    A-->>C: access token (JWT, sub = api_user_id, aud = mcp_resource_url)
    C->>W: POST /mcp, Bearer JWT
    Note over W: Verify against AuthKit JWKS, load ApiUser by id, reject if disabled
    W-->>C: MCP response
```

`ApiKey` and API JWT access to `/mcp` are unchanged from the spec.

### What WorkOS takes over (removed from PR 1)

| Spec item (§5)                                                                             | With B                                                                                                 |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------ |
| DCR (`/register`), public-client-only rule, redirect URI policy                            | AuthKit DCR, plus CIMD (the current MCP client-registration mechanism; closes #591 without extra work) |
| `/authorize` validation, PKCE S256, `resource` check, scope resolution                     | AuthKit `/oauth2/authorize`                                                                            |
| Consent page, binding cookie, remembered-consent cookie, `mcp_consent_signing_key`         | AuthKit consent screen                                                                                 |
| Passing the client's `state` back unchanged on every redirect                              | AuthKit                                                                                                |
| Authorization codes, access/refresh tokens, rotation, reuse detection, tombstones          | AuthKit (public clients rotate refresh tokens)                                                         |
| `/token`, `/revoke`, authorization-server metadata                                         | AuthKit (`/oauth2/token`, revocation endpoint, `/.well-known/oauth-authorization-server`)              |
| Tables `mcp_oauth_client`, `_pending_request`, `_consent`, `_authorization_code`, `_token` | Not needed                                                                                             |
| OAuth cleanup job                                                                          | Not needed                                                                                             |
| Concurrency tests on `/token` (same code / refresh token twice)                            | Not needed (WorkOS's responsibility)                                                                   |
| ChatGPT/Codex stable client IDs (RFC 9207 `iss`)                                           | Supported by AuthKit                                                                                   |

### What stays in PR 1 (unchanged or smaller)

- The `mcp` SDK dependency and `mcp_enabled` flag; the exact-path dispatcher and
  child lifespans; host and origin checks; the registry, runtime, read-only
  engine and error mapping; `list_geoids`.
- **Verifier**, three paths routed by token shape:
  - **AuthKit JWT** (new): verify against AuthKit's JWKS (cached), checking
    `iss = AUTHKIT_DOMAIN`, `aud = mcp_resource_url`, `exp`, and the RFC 9068
    `typ: at+jwt` header when present. Reject `sub_profile == "ai_agent"`. `sub`
    is our `api_user_id` (Standalone Connect puts the `external_id` in `sub`).
  - **API JWT**: unchanged.
  - **ApiKey**: unchanged.

  Routing: an AuthKit JWT and an API JWT are both three-part JWTs. Route by the
  unverified `iss` claim; then verify with the key for that issuer only (JWKS
  for AuthKit, HS256 `jwt_secret_key` for API JWTs). Never try one key and then
  the other.

- **Login bridge** (`auth/routes.py`, smaller than the spec's consent and
  callback routes): `/mcp/login` and `/mcp/login/google/callback`. This keeps
  the spec's Google flow with a separate MCP Google client: `state` bound to a
  browser cookie, PKCE, `nonce`, `audience = mcp_google_client_id`, and
  `email_verified is True`. It also keeps the full **Identity binding** rules
  (`google_sub`, refuse ambiguous or already-claimed emails, atomic link). The
  completion call sends `user.id = str(api_user_id)` and the normalized email.
- Per-tool scopes come from the **`ApiUser`, not the token** (see §3).
- `token_use` claim and split portal key; global error handler without
  `str(exc)`; admin user-list, user-update and MCP-grant endpoints with audit
  log; boot guard, `deployment_env`, `dev_mode`.
- Migration: `api_user.google_sub`, `api_user_audit`, and `mcp_rate_window`.
  These go in the existing `auth` schema, so the existing grant checks cover
  them.

### Estimated effect on PR 1

Roughly 40–50% less application code and tests, concentrated in the highest-risk
part. Of the 27 items in the spec §5 hardening checklist, 9 move entirely to
WorkOS:

- public PKCE clients
- S256 only
- the redirect URI policy
- scope resolution
- the consent page
- remembered consent
- passing the client's `state` back
- no redirect before the client and redirect URI are validated
- atomic code consumption and refresh rotation

These are the hardest items to get right and to test. Most of the rest stay but
get smaller: the auth tables shrink to three, and the verifier gains a JWKS
path.

## 3. New risks and differences under Option B

| Topic                        | Spec (A)                                            | Option B                                                                                                                                                                                                                    | Mitigation / spec change                                                                                                                                                                                              |
| ---------------------------- | --------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **WorkOS API key**           | n/a                                                 | Whoever holds `WORKOS_API_KEY` can call the completion API with any `user.id` and so get tokens for **any** `ApiUser` (given a pending `external_auth_id`). The key is as sensitive as `jwt_secret_key`                     | Secret Manager, webservice service account only; never mounted in other jobs; rotation runbook; separate WorkOS environments for staging and production                                                               |
| Scopes                       | `data:read` granted; `kb:query` reserved            | DCR/CIMD clients receive only `openid profile email offline_access`; scopes cannot be set per client                                                                                                                        | `runtime.py` derives scopes from the `ApiUser` (every active user gets `data:read`; `kb:query` later from an `ApiUser` flag). Token scopes are not used for authorization                                             |
| Refresh-token lifetime       | 30-day absolute family lifetime                     | No maximum or idle lifetime on Connect refresh tokens                                                                                                                                                                       | Access depends on the `ApiUser` check on every request (`disabled` stops everything immediately). Admin "revoke MCP grants" and `disabled=true` call WorkOS to delete the user's authorized applications              |
| Revocation latency           | Immediate (DB lookup per request)                   | Issued access tokens stay valid until `exp` (default 5 min) after WorkOS revocation                                                                                                                                         | The per-request `ApiUser` check still makes `disabled` immediate. Remaining window: only for a revoked grant on an _active_ user, at most the access-token lifetime. Accept it, or call introspection (adds latency)  |
| Email change on an `ApiUser` | Clears `google_sub` and revokes grants              | WorkOS keeps its own copy of the email, keyed by `external_id`; a new `id` with an email WorkOS already has fails                                                                                                           | The completion call updates the email for the same `id`. The admin email-change flow also deletes the user's WorkOS authorizations                                                                                    |
| Availability                 | Only our service and Google                         | MCP OAuth login and token refresh depend on WorkOS; token verification needs JWKS (cached)                                                                                                                                  | JWKS cached with a refresh-on-unknown-`kid` policy; JWKS fetch failure → 503 with opaque `ref` (as in the spec's verifier failure mode). ApiKey/API JWT access is unaffected by a WorkOS outage                       |
| Third-party data             | No user data leaves GCP                             | WorkOS stores `api_user_id`, email and name of every MCP OAuth user                                                                                                                                                         | Send only `id` and `email` (no name or metadata). Needs institutional (LBL/UC) review — see §6                                                                                                                        |
| Confused deputy              | Our consent page names the redirect host            | AuthKit's consent screen names the client. An attacker can send a victim to our Login URI with the attacker's `external_auth_id`; after Google login the victim lands on AuthKit's consent screen for the attacker's client | Same protection as the spec (the user must approve a named client). Keep the browser-bound Google `state`, so a victim's Google callback cannot be finished in a different browser. PR 1 manual walkthrough unchanged |
| Login URI                    | n/a                                                 | One Login URI per WorkOS environment                                                                                                                                                                                        | Separate WorkOS environments for staging (`mcp-staging.calbioscape.org`) and production (`mcp.calbioscape.org`); local dev uses a third, unclaimed or developer environment, or `dev_mode`                            |
| Issuer / branding            | Issuer is our MCP host                              | Issuer is the AuthKit domain (a WorkOS-hosted subdomain); users see it during login                                                                                                                                         | Optional AuthKit custom domain ($99/month) if branding matters                                                                                                                                                        |
| Cost                         | None                                                | AuthKit free up to 1M monthly active users; staging environments free                                                                                                                                                       | Expected cost is $0 at our scale                                                                                                                                                                                      |
| Testing                      | End-to-end with the SDK OAuth client, Google mocked | Full end-to-end needs a WorkOS environment. Unit tests mock JWKS and the completion API. Integration test: SDK OAuth client against a staging WorkOS environment, run manually or nightly, not on every PR                  | Tests run against our own JWKS fixture. Manual checks with MCP Inspector, claude.ai and ChatGPT remain a PR 1 requirement                                                                                             |

## 4. Why not Option C

C (users log in on AuthKit's hosted page) removes even more code, including the
Google login bridge, but:

- **Identity moves to WorkOS.** The token's `sub` is a WorkOS user ID. We would
  map it to an `ApiUser` by email on every request, which is exactly the "email
  decides identity" risk the spec's `google_sub` binding exists to prevent.
- AuthKit would offer whatever login methods it is configured with (email and
  password, magic link, …), not just Google. The email-ownership guarantee then
  depends on WorkOS's settings, not ours.
- It also needs WorkOS users kept in sync with `ApiUser`, which is a second user
  list.

## 5. Changes to the PR sequence if B is chosen

| PR                   | Change                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0.5 (#615, open)     | Merge as is. The MCP Google client and `portal_jwt_secret_key` are still needed. `mcp_consent_signing_key` becomes unused; remove it in 0.6                                                                                                                                                                                                                                                                                               |
| **0.6 (new, small)** | Pulumi: secrets `workos-api-key`, `workos-client-id` (created empty, filled by hand like the MCP Google secrets, and mounted only when a `WORKOS_CONFIGURED` flag is set). Env: `AUTHKIT_DOMAIN`; `MCP_ISSUER_URL` set to the AuthKit domain. Runbook: create WorkOS environments for staging and production; enable CIMD and DCR; set Login URI `https://<mcp host>/mcp/login`; add `mcp_resource_url` as the default Resource Indicator |
| 1                    | Scope as in §2 "What stays". Drops the native OAuth server, consent page, token tables and cleanup job                                                                                                                                                                                                                                                                                                                                    |
| 2–7                  | Unchanged. PR 6's unique email index is still wanted (identity binding still uses email for the first link)                                                                                                                                                                                                                                                                                                                               |

Boot guard changes when `mcp_enabled` is true: require `AUTHKIT_DOMAIN`
(`https`), `WORKOS_API_KEY`, and `WORKOS_CLIENT_ID`, and require that
`mcp_issuer_url == AUTHKIT_DOMAIN`. Drop the consent-key check.

## 6. Questions the team must answer to choose B

1. **Vendor approval and data sharing.** Can we send `api_user_id` and email of
   MCP OAuth users to WorkOS (a US SaaS)? Who signs off (LBL, UC, both)?
2. **Account ownership.** Which organizational account owns the WorkOS
   environments and the API keys, and who is the second administrator?
3. **Revocation window.** Is a revoked-but-active user keeping access for up to
   the access-token lifetime (default 5 min, configurable) acceptable, or must
   the verifier call introspection on every request?
4. **Branding.** Is the WorkOS-hosted AuthKit domain acceptable on the login and
   consent pages, or do we pay for a custom domain?

If any of these cannot be answered within about a week, go with A as specced.
