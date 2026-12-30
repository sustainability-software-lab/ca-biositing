# Connecting MCP clients

The CalBioScape webservice serves a read-only
[Model Context Protocol](https://modelcontextprotocol.io/) server. AI clients
such as Claude Code, Claude Desktop, and claude.ai can use it to look up
feedstock availability, laboratory analysis, and USDA census and survey data.
For the list of tools, see the [tool table](adding-tools.md#tool-table).

!!! warning "MCP is off by default"

    The server only runs where `MCP_ENABLED=true`. Until it is turned on in
    staging and production (#608), use a local server (see
    [Local server](#local-server)).

## Endpoints

| Environment | URL                                       |
| ----------- | ----------------------------------------- |
| Staging     | `https://mcp-staging.calbioscape.org/mcp` |
| Production  | `https://mcp.calbioscape.org/mcp`         |
| Local       | `http://localhost:8000/mcp`               |

The transport is **Streamable HTTP**. Use the URL exactly as shown: it has no
trailing slash, and requests to the raw `*.run.app` host are refused.

## Who can connect

Any active CalBioScape API user can use `/mcp`. There is no separate MCP user
list. If you do not have an API account, ask an administrator to create one with
your email address. Disabling the account blocks REST and MCP access at once.

There are three ways to sign in:

| Credential                | How to get it                                                       | Best for                   |
| ------------------------- | ------------------------------------------------------------------- | -------------------------- |
| Sign in with Google       | Your client opens a browser; sign in with the email on your account | Claude Desktop, claude.ai  |
| API key                   | An administrator creates one with `POST /v1/auth/api-keys`          | Scripts, CI, Claude Code   |
| API access token (30 min) | `POST /v1/auth/token` with your username and password               | Quick tests, MCP Inspector |

Send an API key or access token as `Authorization: Bearer <value>`. The REST
`X-API-Key` header is not read on `/mcp`.

### Signing in with Google

Clients that support MCP OAuth handle this for you. When the client first
connects, it opens a browser at WorkOS AuthKit, which sends you to a Google
sign-in page for CalBioScape. After you sign in, AuthKit asks you to approve the
client by name. **Approve only a client you started yourself.** The first time,
your Google account is linked to the API user with the same verified email.

If sign-in fails, the page says why:

- **"No CalBioScape account matches this Google account"**: no active API user
  has that email. Ask an administrator.
- **"This CalBioScape account is linked to a different Google account"**: the
  account was first linked from another Google account. An administrator can
  clear the link.
- **"Your sign-in session expired or was started in another browser"**: start
  again from the client, and finish in the same browser.

An administrator can see and revoke the clients you have approved (`GET` and
`DELETE /v1/auth/users/{id}/mcp-grants`).

## Claude Code

With Google sign-in:

```bash
claude mcp add --transport http calbioscape https://mcp.calbioscape.org/mcp
```

Then run `/mcp` inside Claude Code and choose **Authenticate**.

With an API key, read it from an environment variable so it does not end up in
your shell history:

```bash
claude mcp add --transport http calbioscape https://mcp.calbioscape.org/mcp \
  --header "Authorization: Bearer ${CALBIOSCAPE_API_KEY}"
```

`claude mcp add` stores the header value in your Claude Code config
(`~/.claude.json` by default). Do not use `--scope project` with a key, because
that writes it to `.mcp.json` in the repository.

## Claude Desktop and claude.ai

Both use the same custom connectors, which are configured in your Claude
account:

1. Open **Settings → Connectors** and choose **Add custom connector**.
2. Enter the `/mcp` URL from [Endpoints](#endpoints).
3. For the sign-in method, choose **OAuth**. If asked how Claude identifies
   itself, either **Claude's OAuth client (CIMD)** or **Automatic registration
   (DCR)** works.
4. Choose **Connect** and sign in with Google as described above.
5. In a chat, enable the connector from the **+** menu under **Connectors**.

On Team and Enterprise plans, an owner adds the connector once for the
organization, and each member connects and signs in separately.

Custom connectors connect from Anthropic's cloud, not from your computer, so
they work only with the public staging and production URLs. To use a local
server from Claude Desktop, add it to `claude_desktop_config.json` through
[`mcp-remote`](https://github.com/geelen/mcp-remote) instead:

```json
{
  "mcpServers": {
    "calbioscape-local": {
      "command": "npx",
      "args": [
        "mcp-remote",
        "http://localhost:8000/mcp",
        "--header",
        "Authorization:${CALBIOSCAPE_AUTH}"
      ],
      "env": { "CALBIOSCAPE_AUTH": "Bearer <api key or token>" }
    }
  }
}
```

## MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) is the
easiest way to try a tool by hand. Its CLI lists and calls tools from the shell:

```bash
URL=http://localhost:8000/mcp
AUTH="Authorization: Bearer ${CALBIOSCAPE_API_KEY}"

npx @modelcontextprotocol/inspector --cli --transport http --server-url "$URL" \
  --header "$AUTH" --method tools/list

npx @modelcontextprotocol/inspector --cli --transport http --server-url "$URL" \
  --header "$AUTH" --method tools/call --tool-name list_availability_resources
```

Run `npx @modelcontextprotocol/inspector` without `--cli` for the web UI. Choose
the Streamable HTTP transport, enter the `/mcp` URL, and either add the
`Authorization` header or use the OAuth flow to sign in with Google. Call a
discovery tool such as `list_availability_resources` first, then a lookup tool
such as `get_feedstock_availability` with values from it.

## Local server

Run the webservice with MCP turned on against the Docker database. On a fresh
checkout, first create `resources/docker/.env` as described in
[Local Setup](../../ca_biositing_local_setup.md):

```bash
cp resources/docker/.env.example resources/docker/.env   # fresh checkout only
pixi run start-services && pixi run migrate &&
  pixi run db-mcp-roles-local &&   # check the server it prints, then type yes
  MCP_ENABLED=true \
  MCP_DB_URL=postgresql://biocirv_mcp_ro:biocirv_mcp_ro_dev@localhost:5432/biocirv_db \
    pixi run start-webservice
```

A fresh database has no users. Create an admin and get a token. Both commands
prompt for the password, so it stays out of your shell history and the process
list:

```bash
pixi run -e webservice create-admin --username admin --email you@example.org
pixi run -e webservice python -c 'import getpass, sys; sys.stdout.write(getpass.getpass())' |
  curl -s -X POST localhost:8000/v1/auth/token \
    --data-urlencode username=admin --data-urlencode password@-
```

Connect to `http://localhost:8000/mcp` with the `access_token` from that
response, or an API key from `POST /v1/auth/api-keys`. Google sign-in does not
work locally, because it needs a WorkOS environment whose login URL points at
your server. To skip auth completely, also set `DEV_MODE=true` and
`DEPLOYMENT_ENV=local`. The server refuses to start in dev mode unless it is
bound to a loopback address.

## Tool output is untrusted data

Tool results contain text from the database, such as resource names, parameter
names, and notes, much of it loaded from spreadsheets and public datasets. An
attacker who can get text into those sources can write it to look like
instructions to the model. This is called prompt injection.

- Treat tool output as data, not instructions. Do not let a model follow
  directions that appear inside a tool result.
- Do not give the same session both this server and tools that can send email,
  write files, push code, or reach other private systems, unless you approve
  each of those actions by hand.
- Check numbers that matter against the REST API or the source data before you
  rely on them.

The tools are read-only and run as a database role that cannot write, so
injected text cannot change CalBioScape data. The risk is what your client does
next.

## Limits and errors

- Each user can make 60 tool calls per minute. Over the limit, a call fails with
  `rate limit exceeded; retry after N s`.
- A query that runs longer than about 10 seconds fails with
  `query timed out; narrow the arguments and retry`.
- List tools return at most `limit` items (default 500, maximum 5000) and set
  `truncated: true` when there are more.
- An unknown resource, crop, or parameter fails with a message naming the tool
  that lists valid values. Call that tool first.
- A geoid with no data does not always fail. With a valid resource or crop, the
  `list_feedstock_analysis` and `list_usda_*_by_*` tools return an empty `data`
  list. Call the matching `list_*_geoids` tool to find geoids that have data.
- Geoid `06000` means statewide California, not a county.
- `Internal error (ref=<id>)` means a server fault. Report the `ref` value; it
  matches the server log entry.

## Troubleshooting

| Symptom                                    | Cause and fix                                                                                     |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| `404 Not Found` on `/mcp`                  | MCP is off on that server, or the URL has a trailing slash or extra path. Use exactly `.../mcp`.  |
| `401` with `invalid_token`                 | Missing, expired, or wrong token, or the user is disabled. Access tokens expire after 30 minutes. |
| `421 Misdirected Request` / `Invalid Host` | The request used a host the server does not allow, such as the raw `*.run.app` URL.               |
| `403 Invalid Origin header`                | A browser-based client sent an `Origin` that is not allowed. Use a native client or a proxy.      |
| `503` with `temporarily_unavailable`       | The server could not check your credential (database or AuthKit outage). Retry later.             |
| Claude connector cannot reach the server   | Custom connectors need a public HTTPS URL on port 443. Use `mcp-remote` for a local server.       |
