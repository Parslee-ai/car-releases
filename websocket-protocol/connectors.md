{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### connectors

Remote MCP connectors — CAR as an MCP **client**. Adds remote MCP servers as
tool sources (like Claude/ChatGPT connectors). Process-wide and daemon-shared:
a connector enabled on one session is reachable from all. Tools discovered from
a connector are **disabled** until explicitly enabled — a disabled tool is
neither routed nor registered, so it is invisible to the model. Persisted to
`~/.car/connectors.json`; secret auth-header values live in the OS keychain,
never in the manifest. WS-only (no FFI surface in Phase 1). Phase 1 supports
unauthenticated and static-auth-header servers (`connectors.add`), OAuth 2.1
servers (`connectors.authenticate` / `connectors.complete_authentication`),
and local stdio servers (`connectors.add_stdio`). A remote (HTTP) connector
reply longer than 8 MiB is an error naming the cap, rather than being read
without end. A server that takes over 10 s to accept the connection, or does
not finish `initialize` or `tools/list` within 120 s, is an error too. A tool
call ends at the action's own `timeout_ms` when it has one, else after 600 s
with nothing sent, so a tool that works silently for minutes still answers. A remote connector follows a redirect only on the origin (scheme,
host and port) of the URL it was added with; a 307 or 308 that only upgrades it
from `http` to `https` on the same host is re-sent there with the same auth
headers, and any other cross-origin redirect is an error naming that origin, so
the call's body and the connector's auth headers never reach a host nobody
added. A server that really moved is added again at its new URL.

**Governance.** A connector's tools are denied wholesale by registering a
`policy.register { rule: "deny_connector", target: "<slug>", name: "…" }`
policy — connector tools are named `mcp_{slug}_{tool}`, so one rule governs
the whole connector (the policy-level counterpart to per-tool enablement).

**Team config.** A secret-free `.car/connectors.toml` (nearest one, walking up
from cwd to the git repository root, or only cwd's own outside a repository;
CAR's own `~/.car` is never read as a team file) seeds connector definitions at boot — `[[connector]]` entries with a
`name` and either a `url` (remote) or a `command`/`args` (stdio). Each member
authorizes interactively; tokens stay in their own keychain. These are not
written back to the user manifest until the user interacts with one.

See `docs/proposals/remote-mcp-connectors.md`.

#### `connectors.add`
- **Params**: `{ name: string, url: string, headers?: { [name: string]: string } }`
  — `headers` is an optional map of secret auth-header name → value (stored in
  the keychain, not the manifest).
- **Returns**: `ConnectorStatus` `{ slug, name, url, connected: bool, tool_count, enabled_count, last_error?: string, stdio?: { command, args?: string[], arg_count, env_keys: string[] } }`. `stdio` is present only for a local stdio connector and names what it launches; environment values are never returned, only their names. Only a CAR host session gets `args` from `connectors.list`; any other caller gets `command`, `arg_count` and `env_keys` with no argument values, since an argument can carry a secret in any form. `car connectors list` presents the host credential when this machine has one.
- For unauthenticated or static-token servers. Registers the connector,
  connects, and discovers tools. No tools are enabled by the add itself — call
  `connectors.enable_tools` next.
- **Refuses when the saved connectors can't be read.** If `connectors.json`
  can't be read or parsed, every call that adds, changes or removes a connector
  or its enabled tools fails with an error that names the file and the place in
  it, never what it holds. The file is left as it is. If disabling a tool
  fails to save, the tool stays enabled and callable. Repair or move the file
  and try again. The next load connects saved entries even if an edit read
  the repaired file first. No restart is needed.
- The slug comes from `name`, with `_2`, `_3`, … appended when a connector
  already has it. That includes another add of the same name still in
  progress, so two adds at once get two connectors rather than one replacing
  the other. The same holds for `connectors.add_stdio` and
  `connectors.complete_authentication`.

- Setting `url` to `github-cli://github.com` connects the GitHub account
  active in the daemon owner's installed GitHub CLI. This option requires a
  CarHost-authenticated session and accepts no headers. The only tool is
  `get_me`, a fixed read of `GET /user` that returns the account ID and login.
  The connector starts with the tool disabled. If `gh` is not signed in, use
  `gh auth login --web` and refresh the connector. Project manifests cannot
  enable this option.

#### `connectors.authenticate`
- **Params**: `{ name: string, url: string, redirect_uri: string }`
- **Returns**: `{ authorize_url: string, state: string }`
- Begins an OAuth 2.1 flow: runs Protected Resource + Authorization Server
  metadata discovery, Dynamic Client Registration, and builds a PKCE authorize
  URL bound to the RFC 8707 resource. `redirect_uri` is the GUI's own callback
  (e.g. an `ASWebAuthenticationSession` scheme or a loopback it listens on).
  The daemon holds the pending flow under `state`; secrets never round-trip
  through the client.
- The GUI opens `authorize_url`, captures `code` (verifying `state`), then
  calls `connectors.complete_authentication`.
- CarHost for macOS supports `car://oauth/callback` for providers that register that exact redirect. In the OAuth connector setup, enable **Return to CAR with car://** after the provider confirms support. CarHost accepts callbacks only for a sign-in it started and routes each response once by state. Agents use the resulting CAR connector without hosting a callback or receiving tokens.

#### `connectors.complete_authentication`
- **Params**: `{ state: string, code: string }`
- **Returns**: `ConnectorStatus`
- Exchanges the authorization `code` for tokens (stored, with the refresh
  token, in the keychain — never the manifest), saves the connector config,
  connects, and discovers tools. Access tokens auto-refresh on use.

#### `connectors.list`
- **Params**: `{ include_provider_clis?: bool }`
- **Returns**: `ConnectorStatus[]` by default. A CarHost-authenticated caller
  that requests `include_provider_clis: true` receives
  `{ connectors: ConnectorStatus[], provider_clis: [{ provider, command }] }`.
  Discovery only checks for executables from the reviewed CLI list. It neither
  runs the CLI nor probes authentication. GitHub CLI (`gh`) is the first entry.
- Saved connectors are listed as soon as the daemon has read them, with
  `connected: false` until each one's own connection finishes. A saved
  connector whose server never answers holds up nothing else: it stays
  listed as not connected and can still be removed.

#### `connectors.tools`
- **Params**: `{ slug: string }`
- **Returns**: `ToolView[]` — `{ name, canonical, description, enabled: bool, input_schema: object | null }`
  where `name` is the bare server-side tool name, `canonical` is the
  model-visible `mcp_{slug}_{name}`, and `input_schema` is the argument
  schema the server reported (its `inputSchema`).

#### `connectors.add_stdio`
- **Params**: `{ name: string, command: string, args?: string[], env?: { [k: string]: string }, upsert?: bool }`
- **Returns**: `ConnectorStatus`, plus `change: "added"|"unchanged"|"updated"` when `upsert` is true.
- Registers a **local** MCP server launched as a subprocess over stdio
  (reusing the engine's stdio transport), connects, and discovers tools. No
  tools are enabled by the add itself.
- The server never inherits the daemon's own credentials: `CAR_AUTH_TOKEN`,
  `CAR_AUTH_TOKEN_FILE`, `CAR_HOST_TOKEN`, `CAR_AGENT_TOKEN` and every other
  `CAR_*` variable whose name contains TOKEN, KEY, SECRET, PASSWORD or AUTH
  are removed from its environment. The rest of the daemon's environment is
  inherited as before, and every `env` value is passed whatever its name.
- `upsert: true` (what `car connectors add-stdio` sends) registers by `name`
  at most once. With no connector of that name it adds one (`added`). A stdio
  connector of that name already launching the same `command`, `args` and
  `env` is left alone (`unchanged`). One launching anything else is changed in
  place and reconnected (`updated`): it keeps its slug and its enabled tools,
  and open sessions get the new server's tools. A remote connector with that
  name, or several connectors with it, are refused and nothing changes.
  Without `upsert`, a second add of a name makes a second connector, as
  described under `connectors.add`.
- **Linux, supervised agents.** The daemon starts the named program as itself, outside any agent's Landlock wall, so a session bound to a supervised agent (`session.auth { agent_id, token }`) is refused with `connectors.add_stdio is not available to a supervised agent: it makes the daemon start a program outside the agent's wall`, and the refusal is logged. On the Mac (no agent wall) nothing changes. Host sessions, the daemon-token operator and the CLI are unchanged on every platform.

#### `connectors.enable_tools`
- **Params**: `{ slug: string, tools: string[] }` — bare server-side tool names.
- **Returns**: `{ enabled: number }`
- Routes the named tools and registers their schemas into every open session's
  runtime; persists the choice.

#### `connectors.disable_tools`
- **Params**: `{ slug: string, tools: string[] }` — bare server-side tool names.
- **Returns**: `{ disabled: number }`
- Drops the named tools' routes and unregisters their schemas from every open
  session's runtime, so the model no longer sees them; persists the choice.

#### `connectors.refresh`
- **Params**: `{ slug: string }`
- **Returns**: `ToolView[]` — re-runs `tools/list` and re-registers any
  still-enabled tools.
- Tools enabled or disabled while the refresh is connecting stay that way.
  If the connector is removed meanwhile, the refresh fails with
  `connector not found: <slug>`, even if a new connector has taken the slug; the
  new connector is left as it is, and its stored header secrets and OAuth
  tokens are never read for, or sent to, the removed connector's server.
- The connector's stored header secrets and tokens are read under the same
  per-connector lock a token refresh, a removal, or another refresh of the same
  connector hold, so a refresh of a connector with either can wait for those,
  at most 60 s.

#### `connectors.remove`
- **Params**: `{ slug: string }`
- **Returns**: `{ removed: string }`
- Disconnects, drops routes, deletes keychain secrets, and removes the
  connector from the manifest. When an OAuth token refresh for the connector
  is in flight, the removal waits for it to finish and then deletes, so the
  refresh cannot save its tokens back. Refreshes queued behind it give up
  rather than each making its own request. A refresh's request is bounded at
  30 s, and the removal's whole wait at 60 s. The connector leaves the list,
  the manifest and the tool routes together before the call returns. A tool
  call still running on its session finishes in the background. The slug is
  free for a new connector as soon as the call returns. By then the removed
  connector's keychain secrets are already deleted, and nothing left over from
  it (its session's closing, its tools' unregistering from open sessions, or a
  `connectors.refresh` of it still connecting) disconnects the new one, takes
  its tools away, deletes its secrets or sends them to the removed connector's
  server.
- **Errors**: `connector <slug> is busy (credential refresh or removal) after
  60s; try again` when that wait runs out. The connector is then left exactly as it
  was.


#### `connectors.share_setup`
- **Params** `{slug: string}` shares a configured HTTPS connector’s name and endpoint. `{remove: string}` stops sharing a setup by its shared entry ID. This method requires a host and personal sync.
- **Returns** `{id, shared}`. The receiving CAR can prefill its usual setup using `sync.status.shared_connectors`. Each device handles authorization and tool enablement locally.

{% endraw %}
