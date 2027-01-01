{% raw %}
# CAR WebSocket Protocol Reference

`car-server` exposes the runtime over a WebSocket using JSON-RPC 2.0. This is the **language-agnostic surface** for CAR — anything that can speak WebSocket and JSON can drive it.

As of **v0.8.0**, the WebSocket protocol is the only runtime entry point. The Node.js (`car-runtime` on npm) and Python (`car-runtime` on PyPI) bindings are thin clients that proxy every method over this same WebSocket — the embedded-engine fallback they shipped through v0.7.x has been retired (#139). For every consumer on a host, one daemon, one admission semaphore, one model cache.

Use the bindings when you want the ergonomic per-language API. Use the WebSocket directly when you're building from a language without bindings. NAPI, PyO3, and UniFFI also expose a generic daemon bridge for methods that do not yet have a typed wrapper, including server-initiated request and notification handlers.

## Binding escape hatch and JSON-RPC errors

The package escape hatches accept JSON strings so the generated ABI does not change whenever a daemon request shape grows:

- Node: `CarRuntime.daemonCall(method, paramsJson)` and `daemonCallHostManagement(...)` return result JSON. Rejected Promises carry the daemon's numeric `.code`, `.message`, and optional `.data`. `registerDaemonHandler(method, async paramsJson => resultJson)` and `registerDaemonNotificationHandler(method, paramsJson => {})` service arbitrary reverse calls.
- Python: `CarRuntime.daemon_call(...)` and `daemon_call_host_management(...)` return result JSON. Daemon rejections raise `DaemonRpcError` with `code`, `message`, and optional `data` attributes. `register_daemon_handler` and `register_daemon_notification_handler` install the reverse-call equivalents; Python callables run on dedicated OS threads rather than the daemon client's Tokio workers.
- Swift/Kotlin UniFFI: `CarDaemonClient.daemon_call(...)` returns result JSON and reports daemon rejections as `CarError.DaemonRpc { code, message, data_json }`. `DaemonHandler` and `DaemonNotificationHandler` provide the reverse-call bridge.

The host-management twins retain the client's strict local allowlist and refuse non-host methods before reading or sending the host token. Generic calls do not bypass authentication, protocol negotiation, role gates, policy, approvals, or any other daemon admission check.

The dispatcher follows standard JSON-RPC classification: an `unknown method: ...` response has code `-32601`; request parameter extraction/deserialization failures have code `-32602`; an actual handler failure remains `-32603`. Every `-32602` message retains the missing or malformed field detail (for example, `invalid params: key is required`) rather than collapsing to opaque internal-error text. Callers must use the numeric code—not English text—to distinguish reachability from a malformed request or an internal failure.

#### `capabilities.list`

Runtime discovery for clients that cannot read files or run `car capabilities`.

- **Params:** `{}`.
- **Returns:** `{ caller_role, count, methods: [{ method, role, features?: string[] }] }`, sorted by method through the generated capability table. Each role is one of `agent`, `owner`, `operator`, `operator_only`, or `host` and is the same derived role published in the generated capability manifest (`car capabilities --json`, car.parslee.ai/capabilities.json). `operator_only` means an unbound operator client or host may call the method, but a supervised agent may not.
- **Optional controls:** a method may advertise supported additive request fields in `features`. `host.request_approval` lists `present` and `only_if_floor_clear`; clients must check that entry before depending on those controls. Methods with no advertised controls omit `features`.
- **Host role unavailable (car#3404, then "Host authority fails closed"):** when the daemon has no host token installed (started with `--no-auth`, its host-token write failed at startup, or an embedder built the server state without one), no session can be the host, so every host-management method, and every other host gate, refuses every session. The one exception is `host.resolve_approval`, which still admits an operator session holding the daemon token until it moves to the host role (car#3701). The result then adds `single_principal_mode: "host role unavailable: no host token is installed, so host-management methods refuse; cause: <cause>"`, where the cause is `the daemon was started with --no-auth`, `writing the host token failed: <error>`, or, for an embedder, that nothing installed one. Test for the key's presence; the cause text varies. The field is absent when a host token is installed. `caller_role` and the listed methods are computed exactly as without it.
- **Filtering:** each session receives the methods it can call. An agent-scoped session receives `agent`, resource-conditional `owner`, and ungated `operator` rows, but never `operator_only` or `host`. A host-management session receives every row, `agent` rows included: they are checked against the caller's own agent or host authority, which a host passes (`agents.chat`, `agents.start`, `infer`, `runs.list` and the rest). An unbound session receives `operator` and `operator_only` rows only, whether or not a host token is installed. The listing is conservative: an own-agent-or-host method such as `agents.start` refuses an unbound session, while a few `agent` rows (`infer`, `goal.status`) admit one but are not listed (car#4353). Ownership remains checked against the concrete resource when an owner method is called.

The package form is `daemonCall("capabilities.list", "{}")` / `daemon_call("capabilities.list", "{}")`: the second argument is a JSON string even though the wire params are an object. The generated typed forms are `capabilitiesList("{}")` and `capabilities_list("{}")`.

## Transport

```bash
car-server --port 9100
```

Default port `9100`. Each WebSocket connection is its own session — runtime state, registered tools, policies, and memory are per-connection.

## Protocol version

The JSON-RPC surface carries a **wire protocol version** (`car-proto::PROTOCOL_VERSION`, currently `5`) that is **independent of the package semver** — it is bumped only on a backward-incompatible change to request/response shapes or method semantics, not on every release. Protocol v3 adds immutable model/catalog identity and capability-negotiated inference controls; the two identity capabilities are mandatory for bundled clients. Protocol v4 removed `selfheal.*` (any `selfheal.*` call is answered `-32601` `method removed; use heal.*`) and reshaped `heal.status`, merging the detector into [`heal.*`](websocket-protocol/heal.md#heal--the-self-healing-repair-loop); because the daemon no longer serves v3's methods, v3 left the range and `PROTOCOL_VERSION_MIN` rose to 4.

Protocol v5 gives `collab.summary` a compact response and cursor pages (see [collaboration summaries](websocket-protocol/collab.md#collabsummary)). A connection negotiated to v4 retains the existing summary shape. The daemon and package clients continue to speak v4; upgraded native hosts require v5.

Each side speaks a **range** of versions, `PROTOCOL_VERSION_MIN..=PROTOCOL_VERSION` (currently `4..=5`). Clients negotiate with `server.handshake`, run once after `session.auth` and before the main request loop. The client sends its newest version as `protocol_version` and, optionally, its oldest as `protocol_version_min`; the connection settles on the **highest version both ranges contain**, returned as the reply's `protocol_version`. A client that sends only `protocol_version` (every client before this rule, and the native hosts that ship inside CarHost) speaks exactly that one version, so it gets that version back or a refusal, as before. Only a range sharing no version with the daemon's is refused (`-32006`), and the refusal names both ranges and which side to update.

```json
// → client request
{"jsonrpc": "2.0", "id": 1, "method": "server.handshake",
 "params": {"protocol_version": 4, "protocol_version_min": 4, "client_version": "0.51.0",
            "required_capabilities": ["infer.model-identity.v1", "models.catalog-identity.v1"],
            "optional_capabilities": []}}
// ← server reply
{"jsonrpc": "2.0", "id": 1,
 "result": {"protocol_version": 4, "server_protocol_version_min": 4, "server_protocol_version_max": 4,
            "server_version": "0.51.0", "server_build_id": "20261128-40c3025",
            "client_protocol_version": 4,
            "client_version": "0.51.0",
            "assistant_name": "Jarvis",
            "assistant_aliases": ["hey jarvis", "ok jarvis", "jarvis"],
            "assistant_brand": "Parslee Core",
            "handler_default_deadline_secs": 1800,
            "negotiated_capabilities": ["infer.model-identity.v1", "models.catalog-identity.v1"]}}
```

`handler_default_deadline_secs` is how long this daemon lets an ordinary call
run without a reply (`CAR_HANDLER_TIMEOUT`, default 1800). A client that bounds
its own wait for a reply uses this number, not its own environment, so a
daemon started with a shorter or longer limit is waited on for exactly that
long (car#5984). It is additive and did not bump `PROTOCOL_VERSION`; a daemon
older than the field omits it, and the client then falls back to its own
default.

The three `assistant_*` fields carry the name this user chose for the flagship
assistant (see [`assistant.identity.*`](websocket-protocol/assistant.md#assistant)). They ride on the handshake
every client already performs, so a host can render "Ask Jarvis" on its first
frame and its in-app wake matcher can listen for the right word immediately —
no extra round trip, and no window where the composer offers one name while the
agent answers to another. They are **additive**, so they did not bump
`PROTOCOL_VERSION`: an older client ignores them and keeps its built-in
defaults. `assistant_brand` is the fixed product name and never changes.

`server_build_id` is the `YYYYMMDD-sha7` build the daemon was compiled from,
or `null` for a build without a stamp. A nightly reports its base version in
`server_version` (`0.66.0`, never the tag), so two nightlies differ only here.
CarHost compares it with its own build: a daemon from an earlier day than the
app, or one that predates the field and omits it (unless it reports a higher
package version), is shown in the menu and on any card whose method that
daemon lacks, with its version and the step that brings it up to the app
(car#5591). Two builds from the same day, such as a nightly and its `.2`
recut, are not ordered, so neither is reported as older. The field is additive and did not bump
`PROTOCOL_VERSION`.

**Compatibility rule (car-releases#104).** CAR package minors that share a wire-protocol version connect to each other in both directions: a self-updating daemon one minor ahead of an npm/PyPI `car-runtime` client, or one behind it, still connects, and package-version skew is reported as a warning, not a refusal. A release that raises `PROTOCOL_VERSION` keeps the previous version inside its range, so clients one release behind still connect at the older version; raising `PROTOCOL_VERSION_MIN` (dropping a version) is the breaking change, and its changelog names it. Keeping a version in range is a promise to still implement it per connection: any request or response whose behaviour changes in vN branches on the version that connection negotiated (`ClientSession::protocol_at_least(N)` in car-server-core), never on `PROTOCOL_VERSION`, so a client that settled on an older version keeps the semantics it was written against. A version stays in range only while the daemon still serves it. The rule holds for daemons from this release on: a daemon that predates ranges reads only `protocol_version` and still demands an exact match. `server_protocol_version_min` / `server_protocol_version_max` in the reply say what this daemon speaks, so a client can tell how far it is from the edge.

Negotiation is fail-closed:

- On an auth-enabled daemon, await a successful `session.auth` response first; request dispatch is concurrent, so pipelining `server.handshake` before that response can race the auth gate.
- `host.subscribe` and every `auth.*` method return `-32005` (`protocol handshake required:`) until the current WebSocket session has negotiated a version. This prevents a legacy host from opening a browser flow it cannot safely complete.
- A missing or non-numeric `protocol_version`, a non-numeric `protocol_version_min`, or a range that shares no version with the daemon's (including `protocol_version_min` above `protocol_version`) returns `-32006` (`protocol version mismatch:`) and does not negotiate the session. The message names the client's range, the daemon's range, its version and build ID (`car-server 0.65.0, build 20261123-93ff004`; a wire-protocol change can ship without a version bump), and the remedy. For a client older than the daemon, the remedy is a restart: the session for a `car-mcp` collaboration bridge (or a reconnect of the plugin's MCP server), quit and reopen for CarHost, and for an app, the npm or PyPI package pinned to the daemon's version (`npm install car-runtime@<version>` / `pip install -U car-runtime==<version>`) and then a restart. For a newer client it is to update the daemon (`car update`, or CarHost > Check for Updates), then quit and reopen the CAR app, or stop `car-server` and run `car daemon` again. A repeat is idempotent.
- A supervised agent's handshake outcome (the settled version or the refusal, both ranges, both package versions) is recorded beside `agents.json` in `agent-handshakes.json` (a worker's in its own root, `workers/<handle>/agent-handshakes.json`, never the shared file). `agents.list` reports it as the row's `handshake`, self-healing turns a refusal or skew into an `agent_protocol_skew` detection, and `car doctor` lists it under "Agent connections", so a client that fell behind is visible outside its own stderr log. The daemon writes the file right after answering, so a request that follows the handshake doesn't wait for it. A record goes with the next write after its agent was removed.
- `required_capabilities` and `optional_capabilities` must be arrays of non-empty strings. Unsupported mandatory entries return `-32008` (`protocol capability mismatch:`) and do not negotiate; unsupported optional entries are ignored. A success returns the sorted, deduplicated `negotiated_capabilities`.
- Bundled clients require `infer.model-identity.v1` and `models.catalog-identity.v1`, and fail closed if a nominally successful reply omits either. `infer.cancel.v1` and `infer.deadline.v1` are optional and must not be inferred from protocol version alone.
- `infer.retry-progress.v1` lets a caller request retry notices alone with `report_retries: true` on `infer`.
- `infer.reply-progress.v1` is optional and gates the `report_progress` field of [`infer`](websocket-protocol/top-level.md#infer): a session that did not negotiate it and sets the field to `true` is refused with `-32008`.
- `feedback.v1` is optional and gates every `feedback.*` method: a negotiated session that did not request it is refused with `-32008` (`protocol capability mismatch:`) naming the capability. The bundled host requests it as an optional capability so an older daemon still connects.
- `collab.invite-outcome.v1` is optional and gates nothing: it says `collab.invite` decides its outcome from the signed membership it reads back, so `invited` means a new, pending invitation (car#5890). A client that does not see it negotiated treats `invited` as unknown, since an older daemon could answer `invited` for an invitation that already stood (car#5928).
- `workers.start-values.v1` is optional and gates nothing: it says `workers.start` accepts `values`, the per-worker secret values an orchestrator hands a worker at start (see [workers](websocket-protocol/workers.md)). An orchestrator that needs them asks for it in `optional_capabilities` and checks `negotiated_capabilities`; an older daemon refuses `values` as an unknown field.
- Negotiation is per connection. A reconnect starts unnegotiated and repeats `session.auth` (when enabled) → `server.handshake` → `host.subscribe`.
- A refused `server.handshake` leaves the connection unnegotiated, even after an earlier one succeeded on it: methods that need a negotiated protocol or capability are refused until a later handshake succeeds.
- Bundled clients reject an old daemon's unknown-method response, a malformed success, and a handshake timeout instead of proceeding on an unproven protocol.

The bundled NAPI/PyO3/UniFFI clients run this handshake automatically (via
`car-daemon-client`), the in-tree CLI negotiates on every raw daemon connection,
and the native macOS/iOS/Android/Windows hosts negotiate before subscribing.
The bindings expose the range's ends as `protocolVersion()` /
`protocol_version()` and `protocolVersionMin()` / `protocol_version_min()`.

`client_version` is the build the *client* reported in its request, echoed back
(truncated to 64 characters, since it is client-controlled). It is an echo, not
a census — a client that reports nothing reads back `unknown`, which today
includes the native CarHost macOS/iOS/Android clients and the web dashboard.
It matters because it is otherwise unobservable: on macOS `car --version` reads
`/usr/local/bin/car`, a symlink into `CarHost.app`, so it answers for the bundled
CLI — a different component from the `car-runtime` npm/PyPI package that may have
made the call. The bindings expose their own build as `clientVersion()` /
`client_version()` (and Python `car_runtime.__version__`), and the daemon's
version-skew notice names whichever of the two is actually stale plus a command
that reaches it (Parslee-ai/car#1050). Echoing is additive — an older client
ignores the field.

## Sibling endpoints on the same daemon

`car-server` binds three endpoints by default — one daemon, three transports for different consumer shapes:

- **WS `ws://127.0.0.1:9100/`** — this document. JSON-RPC 2.0 over WebSocket; full surface.
- **HTTP `http://127.0.0.1:9101/`** — embedded dashboard (browser-attached monitoring). Read-only.
- **MCP `http://127.0.0.1:9102/mcp`** — Model Context Protocol HTTP-streamable endpoint. Lets any MCP-aware client (Claude Desktop, Cursor, Claude Code's `--mcp-config`, Codex, custom GPTs, third-party agents) call a focused subset of CAR's capabilities. POST one JSON-RPC 2.0 request, get one response. `GET /mcp/health` is a liveness probe.

The MCP endpoint shares the daemon's memgine with WS — facts ingested via MCP `tools/call memory_add_fact` show up in WS `memory.query` and vice versa, and MCP agents can call proactive memory tools such as `memory_save_procedural`, `memory_intervene`, and `memory_evaluate`. Override the bind address via `--mcp-bind <host:port>` or `CAR_MCP_BIND`; pass `disabled` to skip the listener entirely. See `docs/cookbook/07-mcp-server.md` for client wiring examples and the per-tool schema list.

**Credentials on `/mcp`** (car#3185). On a daemon with auth on (the default), anything that reads or changes daemon memory — the `memory_*` and `skill_*` tools, `policy_check`, `resources/list`, `resources/read`, `prompts/get`, `completion/complete` — or starts an assistant run (`assistant_start`, `assistant_poll`, `assistant_cancel`) needs a credential on the HTTP request. Without one the answer is HTTP `401` with a `WWW-Authenticate: Bearer` header and a body naming the remedy (`Authorization: Bearer <contents of …>` with this platform's auth-token path; on Windows, where that file is DPAPI ciphertext, `Authorization: Bearer <output of car auth token>`), and no tool runs. Three credentials are accepted:

| Credential | Headers | Memory it acts on |
|---|---|---|
| The daemon's auth token — the same token `session.auth` takes | `Authorization: Bearer <contents of the auth-token file>` | the daemon's shared graph |
| A run credential the daemon minted for a CLI it spawned (`agents.invoke_external`, coder sessions and their Foreman farm-outs) | `X-Car-Agent-Id: cli-run-…` plus `Authorization: Bearer <run token>` | the graph of whoever started that run: the daemon's shared graph for an operator (host session, `car` CLI, CarHost, an operator's coder run), that agent's own graph for a supervised agent |
| A supervised agent's own token (`CAR_AGENT_TOKEN`), unscoped — no work context, no method allowlist | `X-Car-Agent-Id: <agent id>` plus `Authorization: Bearer <agent token>` | that agent's own graph |

The auth-token file is `~/Library/Application Support/ai.parslee.car/auth-token` on macOS, `$XDG_RUNTIME_DIR/ai.parslee.car/auth-token` (else `~/.config/ai.parslee.car/auth-token`) on Linux, and `$CAR_HOME/ai.parslee.car/auth-token` when `CAR_HOME` is set; it is owner-only (`0600`) and changes on every daemon launch, so read it at connect time. A run credential is revoked when its run ends and expires with the run's own timeout (at most 24 hours); the daemon writes it into the CLI's generated MCP config file (Claude Code) or names it in `-c mcp_servers.car=…` (Codex), and in both cases puts it in the CLI's environment as `CAR_MCP_RUN_TOKEN` and `CAR_MCP_RUN_AGENT_ID` — the marker that makes `car-mcp --local-peers` inside that CLI present the run's credential rather than the operator's token. It does so only for the daemon's own MCP URL (any loopback spelling of it, which the CLI is handed rewritten to the daemon's own address). The daemon token is never written into a spawned CLI's MCP config or command line. A CLI launched for a supervised agent also has the daemon-wide credential environment (`CAR_AUTH_TOKEN`, `CAR_AUTH_TOKEN_FILE`, `CAR_HOST_TOKEN`) removed; an operator-launched CLI inherits the daemon's environment as before. An agent credential (the last two rows) whose graph is not the daemon's shared one gets `403` from the assistant tools, since an assistant run acts on the shared memory, and the daemon read tools (`events_query` and the rest) refuse both kinds — they take only the daemon token. A scoped agent token (work context or method allowlist) is refused with `401`; use it on the agent's WebSocket connection.

A peer message to the built-in assistant (`peer_message` with `to` naming `parslee-core`, or its `car-assistant` alias) needs one of these credentials too, because the assistant runs a turn on what it is sent. Without one the tool call fails with the remedy in its text and nothing is sent. The daemon token and an operator-started run's credential send as the session's own `mcp:` sender, as before; a supervised agent's token, or a run credential for a run a supervised agent started, sends as that agent. Messages to every other peer need no credential. A refused agent or run credential gets a `401` that says so (`MCP agent credential refused …`) rather than pointing at the daemon's token, on every request including the ones that need no credential, and on a `--no-auth` daemon too: a request that presents `X-Car-Agent-Id` the daemon refuses (its run ended or expired, it names another run, or its token is missing), or a live run's token without its `X-Car-Agent-Id`, is never served as anonymous (car#4113); a supervised agent's valid token that belongs on its WebSocket connection (a worker's, or one scoped to a work context or method list) still reaches the credential-free methods, as no credential would, and the `Bearer` scheme is matched case-insensitively. The plugin's `car-local-peers` entry runs `car-mcp --local-peers`, a stdio forwarder to this endpoint that presents a credential on every request: a CAR-spawned CLI's run credential (never the operator's token), a supervised agent's own identity, or the daemon token read through the daemon client. A CLI the daemon launches for a supervised agent — through `agents.invoke_external`, a coder run the agent started (its external and Foreman rungs), or the agent's own `foreman.run`, for subtasks this host runs itself — always carries `CAR_AGENT_ID` (alone, when nothing was minted for it), which the forwarder treats as "present nothing", and none of the daemon-wide credential environment. Residual: a subtask a supervised agent farms to an enrolled peer (foreman.run distributed, or an agent-owned distributed coder session) runs on the peer under the peer's operator credentials; the dispatch carries no agent attribution (see the `foreman` namespace). The entry declares those variables in `env_vars`, because Codex passes a stdio server only the environment it declares.

These need no credential: `initialize`, `ping`, `tools/list`, `prompts/list`, notifications, the pure plan checks (`verify`, `simulate`, `equivalent`, `optimize`), the peer and Lattice tools (they act as the caller's own `MCP-Session-Id`), and the daemon read tools (they take the bearer themselves). A caller without a credential is shown only those: `tools/list` omits the rest and `initialize` declares only the `tools` capability, so a client without a credential (one with no daemon token to send, or a CLI launched for a supervised agent through the plugin's `car-local-peers` entry) still gets its peer and Lattice tools without tripping a `401`. A daemon started with `--no-auth` keeps token-free access, as `session.auth` does. Windows requires the credential too: its auth-token file holds DPAPI ciphertext rather than the token, so a raw HTTP MCP client there takes the bearer from `car auth token` (or `CAR_AUTH_TOKEN`), while `car-mcp` decrypts the file itself.

**`initialize` negotiates the protocol version.** The `initialize` result carries back the `protocolVersion` the client asked for when it is one this server supports (`car_mcp::SUPPORTED_VERSIONS` — `2024-11-05`, `2025-06-18` and `2025-11-25` today). Absent, non-string, and unsupported all get `car_mcp::PROTOCOL_VERSION` (`2025-11-25`, the newest entry) instead, as a normal result rather than a JSON-RPC error, leaving the client to proceed or disconnect. The append-plus-move design is what makes each bump safe: a client still asking for `2024-11-05` keeps getting it back rather than being handed a revision it never asked for, and nothing is ever dropped from the list. `2025-03-26` is deliberately absent — that revision makes receiving JSON-RPC batches a MUST, which this server does not implement; `2025-06-18` removed batching again.

**On `2025-11-25`.** Its one normative server requirement is on this HTTP transport — servers must answer `403` to an invalid `Origin` — which CAR has done since before the revision (see the `Origin` table below). Everything else in the delta is a capability a server declares or declines, and CAR declines all of them: no `tasks` (experimental), no icon metadata, no OAuth/OIDC discovery on this transport, and the elicitation and sampling additions extend *client* capabilities CAR-as-server never invokes. One behavioural change rides with it, and it is the only part an *older* client also sees: that revision says input validation errors *should* be returned as tool execution errors, so on `tools/call` an argument CAR's tool schema rejects now comes back as an `isError: true` result rather than a JSON-RPC `-32602`. The envelope is unchanged — a request that fails the `CallToolRequest` schema itself (no `name`, or a non-object `arguments`) is still `-32602`, as is an unknown tool. It applies whatever revision a client negotiated: dispatch is stateless and does not record that, `isError` has existed since `2024-11-05` so the shape is legal in every revision CAR speaks, and the item is a clarification rather than a new wire feature. Clients must check `isError` rather than treating a non-null `result` as success.

**`outputSchema` / `structuredContent` (2025-06-18).** Tools whose result is a JSON object declare an `outputSchema` in `tools/list`, and their `tools/call` results carry `structuredContent` — the parse of the same serialization the text block already holds, so a `2024-11-05` client reads identical data from `content[0].text`. Array- and prose-valued tools (`memory_query`, `skill_find`, `skill_list`, `memory_add_fact`, `skill_ingest`) declare no `outputSchema` and never emit `structuredContent`, because the spec requires it to be an object and wrapping would desynchronize the two representations. Elicitation is not declared (it is a client capability; CAR-as-server never initiates one) and `resources/templates/list` stays unimplemented by decision — every URI CAR exposes is fully enumerable through `resources/list`.

**A notification POST returns `202 Accepted` with an empty body.** A JSON-RPC message with no `id` has no reply, so `POST /mcp` answers it with a bare 202 — do not parse the body.

**Each daemon HTTP client gets a peer identity.** A successful `initialize` response includes `MCP-Session-Id`; send that header on every later POST. That header is a **bearer credential** — treat it the way you would a token, and never publish it. CAR mints a SEPARATE, unforgeable peer id at `initialize` and derives the sender as `mcp:<peer-id>` from that, so concurrent CLI sessions no longer share an audit principal and no principal discloses the value that authenticates its session. `peer_list` publishes names to every caller, so a name derived from the credential would hand one session the means to act as another. A receive-capable session appears in `peer_list` as kind `mcp_session`, and `peer_inbox {limit?, receipt?}` reads only its queue (default/max 50). A read removes nothing (CAR-992): it returns `mail_receipt` and `mail_receipt_notice`, rows carry `possible_replay`, and the messages stay queued, still count in `inbox_pending` and come back until a later `peer_inbox` passes that receipt as `receipt`, which removes exactly those messages before the read and reports `acknowledged` (`status`, `cleared`, `repeated`). A `mail_receipt` from `lattice_wait` is acknowledged the same way. The ordinary peer guards apply independently to each session: serialized-size cap, identical-repeat window, 20 messages per sender per recipient per minute (40 for all senders behind one Lattice connection together), and 50 unread queued messages. `DELETE /mcp` with the session header removes the address and unread queue; 24 hours without a request does the same for clients that disappear without DELETE. An unknown/expired supplied session id gets HTTP 404. Calls that omit the header can still use the non-peer tools their credential allows (see **Credentials on `/mcp`** above), but `peer_list`, `peer_message`, `peer_inbox`, and the node tools refuse rather than falling back to a shared sender.

**Lattice tools.** The same endpoint serves `lattice_join`, `lattice_leave`, `lattice_nodes`, `lattice_find`, `lattice_claim`, `lattice_release`, `lattice_claims`, and `lattice_wait`, which mirror the `lattice.*` methods documented under the method reference, keyed on the session's `mcp:<peer-id>`. `lattice.requests`, `lattice.respond` and `lattice.human.status` are deliberately **not** MCP tools: they answer for a person, which only the operator and an agent the operator made that person's delegate may do, and an MCP session is neither. `peer_message` accepts the same optional `kind` and `in_reply_to` as `agents.message` and the same address forms for `to`: a listed address, `agent:<id>`, `name [reference]`, a stable name, a seat key, an ended session of the sender's own org (an earlier holder's id included) and `inbox:<org>` for the sender's own org reach the same place as they do through `agents.message`. It can address a human node as `human:<name>`, and `peer_list` rows carry each peer's `node` profile (or `null`) and include human nodes. Nothing pushes to an MCP client, so every node tool result, `peer_list`, and `peer_message` include `inbox_pending` — the session learns it has mail the next time it calls any of them.

**Board tools.** The same endpoint serves `board_list`, `board_upsert`, `board_transition`, `board_comment` and `board_history`, which mirror the `board.*` methods (see [board](websocket-protocol/board.md#board)) for the personal board, keyed on the session's `mcp:<peer-id>` as the writing node. An `org` argument is refused: the board is the session's, never one it names.

CAR-spawned batch CLIs remain send-only. Their generated MCP URL carries `car-mcp-mode=batch`; initialize still gives the child a distinct sender principal, but CAR omits it from the peer directory and `peer_inbox` refuses it. This keeps `PeerKind::ExternalCli`'s closed-stdin lifecycle separate from `PeerKind::McpSession`.

**The push channel is declined** (car#972 Track B). CAR's MCP server sends no server-initiated messages on either transport, by decision: stdio is a strict request/response loop with exclusively-owned stdout, and HTTP offers no response stream. The daemon now retains a small protocol-session identity and a polled peer inbox, but neither is a sink and neither can emit a notification. Concretely:

- `initialize` advertises `subscribe: false` and `listChanged: false` on `resources`, `listChanged: false` on `prompts`, no `listChanged` on `tools`, and **no `logging` capability**. These are the decision, not a gap — a host reads them and simply does not subscribe.
- A client that asks anyway gets the documented method-not-found: `resources/subscribe`, `resources/unsubscribe`, and `logging/setLevel` are all answered `-32601`.
- **`GET /mcp` returns `405 Method Not Allowed`** (with `Allow: POST, DELETE`) — the streamable-HTTP spec's branch for a server that offers no SSE stream. The old SSE sink registry and its `push_to_session` primitive remain removed.

Adding push would still require per-connection sinks, a writer handle through the stdio loop, subscriptions, and `logging/setLevel`; the polling inbox does not supply any of those pieces.

**`Origin` validation on `/mcp`** (DNS-rebinding protection, required by the MCP HTTP transport). The rule is absent-permissive, present-strict:

| `Origin` header | Result |
|-----------------|--------|
| absent | **allowed** — a browser always sends `Origin` cross-origin, so its absence cannot be a browser attack. This is what keeps `curl`, Claude Desktop, Cursor, Claude Code `--mcp-config`, Codex, and CAR's own connectors client working: none of them send one. |
| loopback — `http`/`https` on `localhost`, `127.0.0.0/8`, or `::1`, any port | **allowed** |
| anything else, including the literal `null` (sandboxed iframe, `file://`, redirected cross-origin) | **`403`** with `{"error":"origin not allowed"}` |

Every method on `/mcp` is guarded; a rejected request never reaches dispatch or session teardown, and a `GET` (or `PUT`, `PATCH`, `OPTIONS`) with a disallowed `Origin` gets this `403`, not the `405`, because the transport requires `Origin` validation on every incoming connection. **`GET /mcp/health` is exempt** — it has no side effect and no secrets, and the documented uptime `curl` plus browser probes must keep working.

The rule does not widen for a non-loopback `--mcp-bind`: a wildcard bind's host is `0.0.0.0`, which never appears as an `Origin` value, and wider exposure makes the guard more important, not less. To serve browser traffic from another origin, front the daemon with a reverse proxy that owns its own CORS/`Origin` policy.

**`Host` validation on `/mcp`** (car#3185). A rebound DNS name reaches the loopback listener carrying the attacker's hostname, so every method on `/mcp` also requires `Host` to be `localhost` or an IP literal (any port); any other name is `403` with `{"error":"host not allowed"}`, before dispatch. Rebinding needs a name to rebind, so a literal cannot be one, and a wildcard bind's clients — including the CLIs the daemon itself spawns at `http://0.0.0.0:<port>/mcp` — arrive with one. An absent `Host` is allowed — every browser sends one. **Caveat for a wildcard bind** (`--mcp-bind 0.0.0.0:<port>`): reach it by IP address (`http://192.168.1.20:9102/mcp`, or `127.0.0.1` on the machine itself), not by a hostname such as `my-mac.local`, which is refused; the CLIs the daemon spawns are handed a loopback URL for it.

**`MCP-Protocol-Version` on `/mcp`.** Once a client has negotiated a revision on `initialize`, the HTTP transport asks it to name that revision on every later request. Same absent-permissive, present-strict shape as `Origin`:

| `MCP-Protocol-Version` header | Result |
|-------------------------------|--------|
| absent | **allowed** — requiring the header would break every client that predates it, and the 2025-06-18 delta on this surface is additive result keys an older client ignores, so dispatch answers a silent client correctly whichever revision it negotiated |
| a value in `car_mcp::SUPPORTED_VERSIONS` (`2024-11-05`, `2025-06-18` or `2025-11-25` today) | **allowed** |
| anything else, including an empty or non-UTF-8 value | **`400`** with `{"error":"unsupported MCP-Protocol-Version","requested":"…","supported":["2024-11-05","2025-06-18","2025-11-25"]}` |

`POST /mcp` is guarded before the JSON-RPC parse, so a rejected request runs no tool; `DELETE /mcp` uses the same check before session teardown, and `GET /mcp` answers an unsupported value with this `400` before its `405`. **`GET /mcp/health` is exempt** — a client whose version we just rejected reads `protocol_version` off that probe to learn what we speak.

A foreign value is a `400` rather than a silent downshift because the header states which dialect the client will read the reply in; answering in a revision it never agreed to is the inversion `initialize` negotiation exists to prevent. The `400` body names the supported list so a client that guessed wrong can correct itself. CAR's own MCP *client* (`car-connectors`) already sends this header with the version it negotiated, so it is unaffected.

**`completion/complete` is served here too** (car#972 §4), and it changes nothing about the endpoint's no-push posture: argument autocompletion is one POST in, one response out. `initialize` advertises `"completions": {}` on both transports. It completes the `car_context` prompt's `mode` argument and resource URIs by prefix; a request naming something CAR does not know returns an empty completion, while a request that names nothing to complete at all (no `ref`, no `argument`, no `argument.name`) is `-32602`. Full semantics in `docs/CAR_AGENT_AUTHORING_GUIDE.md`.

#### The assistant tools (`assistant_start` / `assistant_poll` / `assistant_cancel`)

**On the daemon endpoint only.** The MCP tool list is per-`Server`, and the daemon registers three tools the stdio binary (`car-mcp-server`) does not: it has no `Runtime` and no inference engine, so it answers `assistant_start` with a `-32601` "unknown tool". Delegate with `car do --json` there instead.

An assistant run takes minutes, so `assistant_start` returns a handle immediately rather than blocking a `tools/call` that most hosts would time out. The `run_id` remains application state the *client* carries between calls, separate from the transport's MCP session id and peer inbox.

| Tool | Arguments | Result |
|---|---|---|
| `assistant_start` | `task` (required), `cwd?`, `until?`, `max_turns?` (default 50, max 200), `local?` (default false), `model?`, `invoked_by?`, `org?`, `personal?`, `decision_class?` | `{ run_id, status: "running", poll_after_ms, sandbox, ancestry }` |
| `assistant_poll` | `run_id` (required), `since_seq?` (default 0) | `{ run_id, status, events, next_seq, events_skipped, ancestry, created_at }` plus `poll_after_ms` while running or `result` once terminal; from a run's record once its entry is gone, `{ run_id, status, state, events: [], next_seq, events_skipped: 0, created_at, from_record: true, outcome? }` |
| `assistant_cancel` | `run_id` (required) | `{ run_id, status: "cancelled" \| "already_terminal" \| "unknown" }` |

**The poll envelope is the `car.do/1` envelope.** `events` are exactly the JSONL progress events `car do --json` writes to stderr, each with a `seq` added. A terminal poll's `result` is exactly the `car.do/1` document `car do --json` writes to stdout — `summary`, `turns`, `model_used`, `receipts`, `ungrounded_claims`, `sandbox`, `elapsed_seconds`, and `goal` for an `until` run — including its truncation caps. Both are documented in `docs/car-do-json.md`; there is no second envelope to learn.

Read `status` twice. The poll's own `status` (`running` | `ok` | `error` | `cancelled`) describes the **handle**; `result.status` (`success` | `success_substituted` | `max_turns` | `stalled` | `goal_pending` | `cancelled` | `error`) describes the **work**; `success_substituted` is an answer from a model other than the one the run named, with `result.substituted_from` and `result.substitution_reason` saying which and why. A run that stopped at its turn cap is `status: "ok"` with `result.status: "max_turns"`; so are `stalled` (the loop stopped making progress) and `goal_pending` (an `until` run whose check never passed). So is a run that tried an action and never got it done: handle `status: "ok"` with `result.status: "error"` and `result.failure.cause` of `approval_denied`, `needed_approval` or `action_failed`. This is common here, because a `local: true` run always denies gated tools. Handle `status: "error"` with `result.status: "error"` still means an inference failure, `auth_required`, or a task that died. Handle-`ok` means "the loop reached a terminal outcome", not "the work succeeded" — read `result.status` for that, and match it exhaustively rather than assuming the set above is closed.

Bounds, all reported rather than implied:

- **8 concurrently *executing* runs.** A 9th `assistant_start` is refused with `isError: true` naming the cap — refused, never queued. A run releases its slot the moment it stops, so polling one to a terminal status frees a slot immediately; the finished record stays pollable until it ages out.
- **A 1-hour idle TTL** measured from the last poll. A run nobody polls is cancelled and its events dropped, including one still executing: an abandoned run bills model tokens to nobody. Its delegated-work record says `abandoned` and why (below).
- **A 2000-event buffer**, trimmed at the head. `events_skipped` is how many events were dropped before your `since_seq`, so a gap is stated and never silent. Surviving events keep their original `seq`. A poll returns everything at or after `since_seq` with no per-poll cap, so `since_seq: 0` on a long run can hand you all 2000 at once — pass `next_seq` and poll incrementally, because every one of those events lands in the calling model's context.
- **No cap on retained *records*.** The 8-run limit counts executing runs; a terminal record stays pollable (with its events) until the idle TTL reaps it. A client that starts many short runs and never polls them again holds those buffers for up to an hour.

`assistant_cancel` stops the run at once, even while a model call is in flight, and no further reply text is shown or acted on (no tool that reply would have called runs), so poll for the document describing what the run had done before the cancel. Cancelling a finished or unknown run is a successful no-op. On an `until` run, a cancel also skips a goal check that has not started, and a check it interrupts is not graded.

**The handle is in memory; the outcome is on disk (car#8928).** Events and the full `result` live in the daemon's memory. Every run also writes a delegated-work record under `work-patterns/delegated-work/` in the CAR state root: its task as `title`, `started_ms`, `progress_ms` (the latest event, written at most once a minute), `state` (`running`, `stalled` after 15 minutes with no event, `done`, `failed` or `abandoned`) and `outcome`, the `result.summary` (or error message) prefixed by `result.status` when that is not `success`, at most 600 characters. Handle `ok` is `done`, `error` is `failed`, `cancelled` is `abandoned`. When a run's entry is gone, reaped or lost to a daemon restart, `assistant_poll` answers from the record: `{ run_id, status, state, events: [], next_seq, events_skipped: 0, created_at, from_record: true, outcome? }`. A run still `running` in the record when a daemon starts was cut off by the last daemon's exit and is recorded `abandoned` with that reason. Records that ended, or stopped making progress, more than seven days ago are removed when the daemon starts. An organization run's record keeps no title or outcome, and polling it still needs the daemon token. A handle with neither an entry nor a record returns `isError: true` with `run not found`. `machine.sessions` lists the records as `delegates`. A run whose task dies without producing an outcome is likewise settled by the next poll, as `status: "error"` with a `car.do/1` `result` naming `run_task_died` — a dead run is never reported as still running.

Execution posture matches `car do`: sandbox-first (Docker, no network), and `local: true` binds at the `ReadOnly` tier, where `write_file`, `edit_file`, and `shell` are all refused — an MCP tool call has no transport to ask a human for approval, so a gated tool is denied rather than queued. `until` therefore requires the sandbox and is refused up front on a ReadOnly binding. Send `invoked_by` (`claude-code`, `codex`, `gemini`) if your host is itself an agent CLI: the daemon is not spawned by its callers, so its own `$CAR_INVOKED_BY` cannot answer who is calling. The id is merged with the daemon's own chain (read once at startup, not per request) and the result is **recorded on the run and echoed by every poll** as `ancestry`. Recorded, not enforced — nothing on this surface spawns an external agent, so there is no adapter to refuse; what closes the CAR → `shell` → agent CLI → CAR cycle here is the execution posture above.

A run works in an organization by `car do`'s rule (proposal §9): `org` (an org id you are signed in to) or `personal: true`, never both. With neither, the repository's declared org under `cwd` applies, then your default org, then personal work. A context that cannot be used refuses the start and names the fix, and a repository that declares an org refuses `personal`. A bound run's model calls go out in that org. Its memory, learned repairs and trajectories stay in that org's private store, and it gets only that org's own-account tools. The run's car.do/1 documents report the binding as `work_context`, `null` for personal work.

Loopback reachability is not caller identity. Every `assistant_start` that resolves to an organization requires `Authorization: Bearer <generic-daemon-token>` on that HTTP request, and every later `assistant_poll` or `assistant_cancel` for its handle requires the same per-launch token. The token is an HTTP header, never a tool argument shown to the model. Missing or invalid credentials return a tool result with `isError: true` before a run starts or an existing org handle is read or changed. Personal runs need a credential too (the daemon token, or a run credential or agent token whose graph is the daemon's shared one; see **Credentials on `/mcp`**), and without one the HTTP request is refused with `401` before the tool runs. On an explicitly auth-disabled daemon (`--no-auth` / `CAR_NO_AUTH=true`) there is no per-launch token, so this gate is a no-op like `session.auth`; that mode keeps its documented trusted single-user posture. The listener restriction remains in addition to authentication: bound beyond loopback with `CAR_MCP_BIND`, the endpoint refuses any run that would bind even with a valid token, and only `personal: true` runs there.

#### Daemon-only tool groups: eventlog, workflow, scheduler, meetings (car#972 Track C)

The production daemon registers the nine read tools by default. Calls to this
daemon tool group require
`Authorization: Bearer <generic-daemon-token>` on each HTTP request; tenant
binding uses `X-Car-Tenant-Id`. Supervised-agent credentials are unsupported:
requests carrying `X-Car-Agent-Id` are explicitly refused before dispatch, so
they cannot replace a live agent connection or silently lose its identity.
Each invocation uses a fresh authenticated daemon connection. Missing or
invalid credentials fail. The three meeting reads additionally require an
initialized MCP session and the owner's approval in CarHost. Concurrent
requests share the decision. A denial or timeout returns `meeting_owner_only`
without meeting data. Only the approved session and client can use the grant.
Only those three reads run with host authority, always against the owner's
meeting store. Access ends when the session closes or expires, the owner
revokes the grant or CAR restarts.
Offline stdio still omits these tools. Organization-bound assistant handles use
the same per-request bearer header; personal assistant runs and other MCP tools
retain their existing authentication behavior.


Four more groups register through the same per-`Server` seam as the assistant trio (`car_mcp::register_daemon_tools`, given a `car_mcp::DaemonClient` that carries the caller's session authority). Meeting tools forward only their declared arguments. The other tools pass the arguments unchanged. Each returns the daemon's result as text and, for objects, as `structuredContent`. These tools are absent from stdio (`-32601`).

| Tool | Daemon method | Notes |
|---|---|---|
| `events_query` | `events.query` | audit-trail query; same `EventQuery` params |
| `events_stats` | `events.stats` | event/span counts |
| `events_cost_by_agent` | `events.cost_by_agent` | per-agent token/cost receipts; array result, text only |
| `workflow_verify` | `workflow.verify` | pure static manifest check |
| `workflow_list_paused` | `workflow.list_paused` | resumable approval gates; array result, text only |
| `scheduler_list` | `tasks.list` | scheduled command tasks; array result, text only |
| `meeting_find` | `meeting.find` | filter meetings by folder, date and words |
| `meeting_read` | `meeting.read` | page through a summary or transcript |
| `meeting_folders` | `meeting.folder_list` | list meeting folders |
| `workflow_run` † | `workflow.run` | runs real stages — `openWorldHint: true`, `destructiveHint: true` |
| `workflow_resume` † | `workflow.resume` | continues side-effecting stages |
| `scheduler_schedule` † | `tasks.schedule` | can install a durable OS schedule (launchd/cron/schtasks) |
| `scheduler_unschedule` † | `tasks.unschedule` | removes the OS schedule and the stored task |

† **Mutating tools are opt-in.** The read surfaces register whenever the embedder supplies a daemon client; the four mutating/triggering tools register only when the embedder sets `DaemonToolOptions { enable_mutations: true }`, because an MCP host may auto-approve unattended and a workflow stage or scheduled program can do anything the runtime can. When not enabled they are absent from `tools/list` and a call is `-32601` — absent, not advertised-but-broken.

**Capability tools.** The production endpoint also registers CAR's capability tools: every tool of the providers `car_server_core::assistant::capabilities` marks as reaching every surface that this host's platform can offer (the `car do` assistant's local media, Parslee Studio, vision, automation, model catalog and release status tools, under the same names and parameter schemas; its web, Microsoft 365, Calendar, Mail and Notes tools stay in an assistant run, where its per-agent consent gate asks before each use). Each call opens a fresh daemon session with the caller's bearer, runs `agents.register_basics { capabilities: true }` there, and submits the call as a one-action `proposal.submit`, so it passes the same validator, policies, event log and permission gate as an SDK or WebSocket caller's call. A `full_access` tool, every Studio generation among them, comes back `isError: true` naming the fingerprint to hand to `permission.approve` (a host-role method: CarHost, or a client holding the host token); after that fingerprint is approved the same call runs. Nothing yet turns the refusal into a prompt a person answers. The tool text is the tool's own JSON output, and a path output is an absolute path under the daemon's `media/` folder (or the `output_path` given, clamped there), never bytes; an input path must be under that folder too. A listed tool this daemon's host or sign-in does not provide (Studio while signed out, Notes on Linux) fails saying it is not available on this daemon and what its provider needs. A call may run up to 15 minutes, which is longer than many MCP hosts wait; prefer a short Studio job (music, voiceover, image) over video from such a host. Like the other daemon tools, they need the caller's daemon token and are left out of a `tools/list` that carries none.

**External-agent invocation is deliberately excluded** from this surface. The fourth §6 group is blocked on the §7 ancestry gap: the recursion guard decides from process environment (`$CAR_INVOKED_BY` via `ancestry()`), while the daemon path only records a per-call caller — exposing invocation over MCP before that gap closes would let a nested agent bypass the guard. It stays off this surface until §7 lands.

These are MCP **tools**, not JSON-RPC methods — nothing was added to the WS dispatcher, and `scripts/check-ffi-parity.sh` is unaffected.

On macOS and Linux, `car-server` also binds a Unix Domain Socket — at
`$XDG_RUNTIME_DIR/ai.parslee.car/car-server.sock` when that variable is set,
otherwise `$car_dir/run/car-server.sock` (where `$car_dir` is the state root,
below). Local FFI consumers can prefer the UDS to skip the TCP listening port and any localhost firewall prompts. The wire format is identical — same JSON-RPC, same auth handshake.

### The state root (`CAR_HOME`)

Everything the daemon persists lives under one directory, `~/.car` by default.
Set `CAR_HOME` to an absolute path and all of it moves together:

| Default | With `CAR_HOME=/tmp/car-alt` |
| --- | --- |
| `~/.car/…` — journals, `agents.json`, `tasks/`, `registry/`, `memory/`, `approvals.jsonl`, `logs/`, `coder/`, `projects/`, `version.json`, … | `/tmp/car-alt/…` |
| `~/.car/run/car-server.sock`, `~/.car/run/daemon.lock`, `~/.car/run/*.pid` | `/tmp/car-alt/run/…` |
| `~/.car/models/` — the small state files that sit beside the weights: `discovered_models.json`, `outcome_profiles.json`, `outcome_ledger.jsonl`, `benchmark_priors.json` | `/tmp/car-alt/models/…` |
| the per-platform auth-token dir (`~/Library/Application Support/ai.parslee.car` on macOS, `$XDG_RUNTIME_DIR`/`~/.config/ai.parslee.car` on Linux, `%LOCALAPPDATA%\ai.parslee.car` on Windows) | `/tmp/car-alt/ai.parslee.car/…` |

Three things to know:

- **The auth token and the socket move too.** They are the pair Parslee-ai/car#629 saw one daemon take from another, so an override that left them behind would not actually isolate anything. `XDG_RUNTIME_DIR` stops deciding the socket path when `CAR_HOME` is set, for the same reason — it is per-*user*, so honouring it would put two relocated daemons back on one socket.
- **Narrower overrides still win — with one deliberate exception.** `CAR_SERVER_SOCKET`, `CAR_AUTH_TOKEN`, `--journal-dir`, `--agents-manifest`, `CAR_CODER_STATE_DIR`, `CAR_PROJECTS_DIR` and friends all take precedence where they are set, so `CAR_HOME` sets the floor rather than a ceiling. The exception is a path that *starts with the literal prefix* `~/.car/`: `car-server` reads that prefix as "the state root", not as your home directory, so `--journal-dir ~/.car/journals` under `CAR_HOME=/tmp/car-alt` resolves to `/tmp/car-alt/journals`, not `~/.car/journals`. That is what keeps the flag's own default from being the one daemon path left behind in the shared location. With `CAR_HOME` unset the two readings are the same path. To pin journals to your real home while relocating everything else, spell it out — `--journal-dir "$HOME/.car/journals"`, or any other absolute path.
- **Model weights and the Python runtimes do not move.** The model directories under `~/.car/models/`, plus `~/.car/speech-runtime/` and `~/.car/visual-runtime/`, are a multi-gigabyte machine-global cache of identical bytes — not per-instance state — so a relocated daemon keeps *reading* them instead of re-downloading them. Point `CAR_SPEECH_RUNTIME_DIR` or `HF_HOME` elsewhere if you genuinely want separate copies. Only the weights are shared: the small state files that happen to sit in the same directory (row 3 of the table) follow the state root, so two daemons never overwrite each other's routing history or discovery cache.

`CAR_HOME` must be an **absolute** path. The daemon, the CLI and any FFI host each have their own working directory, so a relative value would silently hand them three different roots; both `car-server` and the `car` CLI refuse to run on one instead, exiting 2 with the offending value in the message.

### Running a second daemon

The recommended way to run a second daemon is to give it its own state root and
its own port, which makes the two independent rather than merely polite to each
other:

```bash
CAR_HOME=/tmp/car-alt car-server --port 9200 --mcp-bind disabled
```

`--port 9200` also moves the dashboard to 9201 (it is always `port + 1`), but
the MCP endpoint defaults to a *fixed* `127.0.0.1:9102` and would collide — so
disable it on the second daemon, or give it its own `--mcp-bind 127.0.0.1:9202`.
`CAR_HOME` isolates state, not ports; TCP ports are a separate namespace and
still need saying.

Point clients at it with `CAR_DAEMON_URL=ws://127.0.0.1:9200`, and read its
token from `/tmp/car-alt/ai.parslee.car/auth-token`. It **creates and modifies
nothing** under `~/.car` or in the default token directory, and the only thing
it reads there is the shared model-weight cache — including leaving alone the
`run/daemon.lock` and `run/car-server.sock` that decide primacy, so the isolated
daemon is the primary *of its own root* and publishes its token normally.

That one read is by design (see the third bullet above): weights are a shared
multi-gigabyte cache, and the daemon does not write to it. "Isolated" here means
isolated state, not an empty machine.

Without a distinct `CAR_HOME`, a second daemon shares one root with the first,
and it does not start. The auth-token file and the shared socket are
**per-user singletons**, neither path carrying a port or instance id, and one
`car-server` per state root owns them: the **primary**, which holds the
advisory lock on `<CAR_HOME>/run/daemon.lock`. A daemon that finds the lock held
logs `another car-server already owns this CAR_HOME shared state` and exits
before it adopts any state or listens, so it can neither overwrite the token
file nor end the primary's running work during its own boot. It exits with
status 0, or 75 when it was started with `--exit-with-parent`, so that a parent
can tell this from a crash and start it again later. Run an isolated
secondary daemon with its own `CAR_HOME`, as above.

**Would another build start here?** `car-server --startup-check` answers
without stopping the daemon that holds the root. It copies the durable run
state (`journals/`, `runs/`, the `proposal-*` folders and `config.toml`) into a
private temporary folder, runs the run-state reconciliation a start runs before
it listens on that copy, prints one JSON line such as
`{"version":"0.74.0","build":"20261213-abcdef0","result":"fail","reason":"…"}`,
and exits 0 when it would start, 1 when it would stop with that error, and 3
when the check could not run. It takes no lock and writes nothing under the
state root. It does not check ports, credentials or the rest of startup. A
build older than the flag exits 2 with a usage error. On macOS, `car doctor`
runs this check with CarHost's installed `car-server` whenever the running
daemon is not CarHost's own signed installed release daemon (for example, a
debug build, a checkout binary, a manually started daemon, or a daemon from
another app bundle), and prints whether CarHost's build would start, its
version, build and signer. It never stops or replaces the running daemon.

The lock is a local advisory file lock, so it only excludes daemons that see
the same lock. It does not exclude a daemon on another host sharing the same
`CAR_HOME`, and it does not hold on a network share mounted without working
byte-range locks (SMB with `nobrl`, for example). Two daemons on one state root
that way write the same journals at once. Give each host its own `CAR_HOME`, or
mount the share with byte-range locking. A torn or interleaved row in heal's
ledger does not stop the daemon from booting: heal skips the row, copies it
aside as `heal/ledger.jsonl.corrupt-<timestamp>`, and runs no detection, repair
or merge until the row is removed from the ledger and the daemon restarts
(`heal.status` names the file and line).

Before the lock, a second daemon on another port silently overwrote the token file (breaking every client of the running daemon with `token mismatch`) and unlinked its live socket, leaving that listener orphaned until it restarted, with nothing logged on either side (Parslee-ai/car#629).

## Server-initiated requests

Most JSON-RPC frames are client → server. For tool dispatch the direction inverts: the daemon's `WsToolExecutor` sends a `tools.execute` request *back to the client* and waits for the response. Same envelope, same wire shape:

```json
{"jsonrpc": "2.0", "method": "tools.execute", "params": {"action_id": "a0", "tool": "search", "parameters": {...}, "timeout_ms": 180000, "attempt": 1, "request_id": "cb-1", "session_id": "sess-7"}, "id": "cb-1"}
```

`params` fields:
- `action_id` — the originating proposal `Action.id` (empty for legacy `execute()` callers).
- `timeout_ms` — the action's per-call budget, when declared; the host may bound its own tool runner by it.
- `request_id` — the daemon-side callback-routing id (equal to the JSON-RPC `id`). Key a per-call abort registry on this — `tools.cancel` (below) carries the same value. Correlate by `request_id`, **not** `action_id` (which is empty for legacy callers and not unique across concurrent/retried attempts).
- `attempt` — the engine's retry counter for this action, **1-based** (`1` on the first try, `2` on the first retry). Until car#928 this was hardcoded to `1` on the wire and dropped by both bindings, so a join built on it silently never varied; it now carries the real value and both bindings forward it. For correlating a *specific* in-flight call use `request_id`, which is unique per callback — `attempt` answers the different question of *which retry am I serving*.
- `session_id` — the Runtime execution session this call belongs to, **stamped by the daemon** (car#904). Omitted when the caller has no session (the legacy `execute()` path, in-process executors). This is the attribution key for "which mission does this callback belong to": `action_id` is client-authored and not unique across attempts, so a submit-time map keyed on it inherits that weakness, and an agent keeping per-mission receipts that threads identity through its own convention — a process-global run id being the naive choice — can let a later mission's artifact inherit an earlier mission's receipts. Bracket the mission with `runs.start` / `runs.complete` (see **Agent run tracing**) and join on this.

  **Agent authors:** `runs.*` is the supported way to bracket a mission, and it is easy to miss if you only read the serve-mode/agent-chat sections. `runs.start` → per-turn records → `runs.complete` writes a durable trace under `~/.car/runs/`, with `idempotency_key` dedupe; `runs_start`/`runs_complete` are in the NAPI and PyO3 bindings too.

The client must reply with a JSON-RPC response carrying the matching `id`:

```json
{"jsonrpc": "2.0", "id": "cb-1", "result": {"hits": [...]}}
```

Or an ordinary error:

```json
{"jsonrpc": "2.0", "id": "cb-1", "error": {"code": -32000, "message": "tool unavailable"}}
```

A callback that knows retry cannot recover may opt into terminal failure:

```json
{"jsonrpc": "2.0", "id": "cb-1", "error": {"code": -32000, "message": "receipt journal is unavailable", "data": {"terminal": true}}}
```

`error.data.terminal` is optional and defaults to `false`. The daemon never
infers it from `error.message`. When true, the engine stops retries, aborts and
rolls back the current proposal, and marks the failed `ActionResult` with
`terminal: true`; the daemon then halts this WebSocket session so later
`proposal.submit` calls return rejected action results without dispatching a
tool. The halt is connection-local and is discarded on reconnect. A host-role
connection may clear its own latch with `session.clear_halt`; durable run
failure remains an explicit `runs.complete` responsibility.

The NAPI package exposes `TerminalToolError`, and Python exposes
`car_runtime.TerminalToolError`. Throw or raise that distinguished class from a
tool handler to produce this typed wire bit. Ordinary exceptions and legacy
JSON results preserve their previous behavior.

The Rust client at `car_ffi_common::proxy::DaemonClient` exposes `register_handler(method, handler)` for legacy `Result<Value, String>` callbacks. Typed tool bindings use `register_typed_handler(method, handler)` and return `ServerRequestFailure::terminal(message)` only after recognizing their distinguished exception; both install a closure that the receive loop dispatches inbound `tools.execute` requests to.

### `tools.cancel` (server → client notification, Parslee-ai/car#264)

When an in-flight `tools.execute` callback is **cancelled** for any reason, the daemon emits a fire-and-forget `tools.cancel` notification so the host can kill the in-flight child instead of orphaning it (e.g. a `claude -p` / `codex exec` driven by `drive_cli`). All three cancellation sources fire it:

- the **executor's per-action deadline** (`Action.timeout_ms`) — the common case, since it expires before the daemon's own wait by design;
- the **server's per-method deadline** on the handler that owns the dispatch;
- the **daemon's own callback wait** (`Action.timeout_ms` + grace, or the `CAR_TOOL_TIMEOUT`-overridable 300s default when the action declares no budget).

```json
{"jsonrpc": "2.0", "method": "tools.cancel", "params": {"request_id": "cb-1", "action_id": "a0", "reason": "tool 'drive_cli' callback timed out (185s)"}}
```

It is a **notification** (no `id`, no response expected) — the daemon has already given up on the call. Correlate by `request_id` against the value seen on the originating `tools.execute`; abort the child registered under it regardless of `reason`. FFI clients receive this through `registerToolCancelHandler` (NAPI) / `register_tool_cancel_handler` (PyO3); raw WS clients install a notification handler for the `tools.cancel` method. A host that ignores it is unchanged except the orphan persists until self-exit.

Not to be confused with the client → server `tools.cancel` **request** (C2, see the tools section in the method reference), which takes `{ handle }` and cancels a detached streaming/long-running tool invocation — same method name, opposite direction.

### `messaging.channel_send` (host-delivered messaging channel, Parslee-ai/car#885)

Not a new JSON-RPC method — a **tool name** that arrives over the ordinary `tools.execute` callback above. It is how a messaging channel CAR has no built-in transport for still gets delivered.

The runtime owns message semantics (validation, policy, rate limiting, idempotency, the event log); the host owns channels. When an agent calls the `messaging.send` tool with a `channel` no built-in adapter claims — Teams, Discord, an internal bus — the daemon's fallback adapter asks the host to deliver it, by dispatching `messaging.channel_send` back to you:

```json
{"jsonrpc": "2.0", "method": "tools.execute", "params": {"tool": "messaging.channel_send", "parameters": {"channel": "teams", "kind": "direct", "to": "user@example.invalid", "body": "Build is green."}, "request_id": "cb-9"}, "id": "cb-9"}
```

- `channel` — the channel name the agent asked for, verbatim.
- `kind` — `"direct"` (a person) or `"channel"` (a shared channel). Same vocabulary the `messaging.send` schema advertises to the model, so one shape runs from the model's JSON through to your handler.
- `to` — the handle for `direct`, the channel id for `channel`.
- `body` — the message text.

Reply with a normal tool result. `{"message_id": "…"}` is picked up as the channel-assigned id; anything else (including `{}` or `null`) is treated as a successful delivery with no id. Return an **error** to fail the send — your error text reaches the model verbatim, so say what would make it work ("not a member of that team", "rate limited").

Three properties matter if you implement this:

- **Exact match wins.** The fallback is only consulted for channels no registered adapter claims, so installing it can never divert `imessage` away from the built-in adapter that holds the pairing state for it.
- **Dedup happens before you are called.** `messaging.send`'s `idempotency_key` is checked against the registry's ledger *before* routing, so a suppressed retry never reaches your handler at all. A send that fails records no key and stays retryable.
- **Not implementing it is a supported state.** Returning an error whose message starts with `unknown tool` is translated into a message telling the operator this host does not implement the callback — not surfaced as a missing CAR tool.

Hosts register nothing to opt in; handling the tool name *is* the registration. There is deliberately no `register_message_adapter` FFI entry point, since every host (WS, NAPI, PyO3, UniFFI) already implements tool dispatch.

Send JSON-RPC 2.0 requests:

```json
{"jsonrpc": "2.0", "method": "memory.add_fact", "params": {"subject": "x", "body": "y", "kind": "pattern"}, "id": 1}
```

Receive responses:

```json
{"jsonrpc": "2.0", "result": 1, "id": 1}
```

Ordinary handler failures use code `-32603` for internal errors:

```json
{"jsonrpc": "2.0", "error": {"code": -32603, "message": "..."}, "id": 1}
```

If the daemon abandons a handler at its own server-side deadline, it returns
`-32004` instead:

```json
{"jsonrpc": "2.0", "error": {"code": -32004, "message": "handler 'auth.completion_status' exceeded its 95s response deadline; daemon-owned reconciliation continues and a later proof read is safe"}, "id": 1}
```

For a mutating request this is normally an ambiguous outcome: the handler may
have committed before its future was dropped. Clients must not immediately
retry the mutation; reconcile through that method's authoritative read first.
The coder session-liveness form is narrower: its message names the session's
already-recorded terminal state and failure reason, and `coder.get` remains the
authoritative read.

Most methods take a flat generous deadline (30 minutes by default, overridable
with `CAR_HANDLER_TIMEOUT`). Reads (`.list`, `.get`, `.query`, `.count`),
`auth.*`, the handshake, `collab.ack`, `collab.read` and `collab.conversation`
take a short 180-second deadline instead, so a stalled acknowledgement or
conversation read answers `-32004` in minutes rather than holding its caller
for half an hour (car#6734, car#6898); acknowledging is idempotent, so
retrying after `-32004` is safe. Communication reads take 25 seconds, under
the daemon client's 30-second read limit, so the caller is told the read did
not finish instead of giving up with an unknown outcome (car#10816): `collab.list`,
`agents.peers`, `board.list`, `collab.conversation` without `mark_read`, and
`lattice.inbox` without `ack` or `consume`. The `-32004` message names what was
not read, for example `collab.list stopped after 25s without reading your
collaborations. It was only a read and changed nothing, so it is safe to try
again.` A call that marks anything read keeps its longer deadline. A client
that raised its own read limit with `CAR_DAEMON_TIMEOUT` still gets this answer
at 25 seconds. A `declagents.invoke` for a scheduled time (`trigger` with
`scheduled_for`) has no request deadline: the run itself stops after the same
30 minutes, its record says so, and the caller gets that reason as the error.
Silence-supervised coder work is exempt:
`coder.start`, `coder.confirm_contract`, `coder.refresh_review`,
`coder.revise_contract`, and `coder.approve_merge` have no request wall-clock
budget once their live session exists. Their liveness is owned by the session's
silence watchdog; if the session becomes terminal while its handler still has
not answered, a terminal event wakes the request guard immediately. After a
two-second grace it sets session
cancellation, and returns `-32004` with the session id, terminal state, and
recorded failure reason. `coder.start` retains the generic deadline only for
repository resolution and worktree provisioning before registration; checks
and model turns begin after registration. Setting `silence_window_secs = 0`
disables stall detection only. A non-terminal wait remains unbounded, but a
terminal session still releases it.

The CAR daemon client, its NAPI/PyO3/UniFFI coder bindings, `car code`, and
`car coder-ab run` impose no client read timeout on those same five methods.
The daemon is the single liveness owner. A WebSocket Close, EOF, or read error
still drops every pending response sender, so a daemon process exit returns a
transport error promptly instead of leaving an unbounded call parked.

The daemon sends WebSocket Ping frames every 30 seconds and closes a peer after
90 seconds without any inbound frame. It drains already-readable frames before
making that decision. If an overdue tick shows the daemon's own dispatch loop
was stalled for more than two ping intervals, it resets the liveness window and
sends a fresh Ping instead of charging the stalled time to the peer. `car code`
also sends a Ping every 30 seconds while waiting and continues polling the
stream so tungstenite can flush automatic Pong replies. These transport clocks
do not cap a coder run; the coder silence watchdog and normal terminal states
remain the run-liveness rules.

`image.generate` and `video.generate` have no request wall-clock deadline
either. A render's length follows its frames, resolution and the machine's
load, so a flat 30 minutes abandoned real renders on a loaded Mac while their
engine kept running (car#8796). Instead the daemon sends an `infer.progress`
notification (`params.id` is the request id) every 10 seconds while the job
waits for admission or runs, which resets the CAR daemon client's idle read
timeout. When the request is dropped because its WebSocket closed, the engine
subprocess and its process group are killed and reaped before the job's local memory reservation is released, so no orphaned
engine holds memory beside a retry. `car image` and `car video` fall back to
the in-process engine only when the daemon never received the request; after
it accepted the job they report that its engine may still be running and
exit non-zero instead of starting a second one.

`proposal.submit` is the other exception: its deadline is derived from the
submitted proposal's own action budgets — the sum over actions of `timeout_ms`
(defaulting to the daemon's 300-second tool budget) times the attempts the
executor will run for that action (`max_retries + 1` for `failure_behavior:
"retry"`, otherwise one), plus a 15-second transport grace.
The derivation only ever raises the deadline above the generous default, so a
legitimately long in-budget proposal — a retried action with a ten-minute
budget, or a chain of actions summing past 30 minutes — is not abandoned while
the executor is still running it. A short proposal, or params with no parseable
proposal, keeps exactly the generous default. The grace is deliberately smaller
than the client's own 30-second transport grace, so the reap order stays
innermost-first: the executor reaps an attempt, then the daemon abandons the
handler with `-32004`, then the client read times out.
An enrolled org fleet server refuses `auth.start`, `auth.complete`,
`openai_codex.auth_start` and `openrouter.auth_start` before dispatch.
An unreadable enrollment keeps these methods closed.

On an org fleet server the host itself has no collaboration access. An
attached standalone process uses its own agent ID and token with
`session.auth`. The daemon checks the running process's wall and current
registration before serving `collab.list`, `collab.read`, `collab.ack`,
`collab.conversation` or a room post with `collab.message`. Direct messages,
other organizations and personal contexts are unavailable. Each agent
receives invitations under its own certificate and signs its own joins.
A hosted agent may also call `infer` with a text `prompt` and optional
`model_id`. Only exact Parslee IDs declared by its manifest are eligible.
The daemon obtains an agent grant for the enrolled organization and keeps
the bearer out of the child process.

Credential-backed `auth.*` operations are daemon-owned rather than
connection-owned: after host authorization, socket teardown drops only the
response waiter and cannot cancel an in-flight coordinator/keychain mutation.
`auth.start`, the durable claim in `auth.complete`, and
`auth.completion_status` each have an explicit 95-second state-response bound:
30 seconds for the coordinator queue, 30 for the cross-process lock, 15 for
the authoritative read, 15 for publication, and 5 seconds of margin.
`auth.complete` returns an acceptance receipt only after its daemon-owned
worker has durably claimed the exact attempt and spawned redemption; the
receipt is not proof of successful sign-in. Its 210-second redeeming lease is
derived from every serial pre-publication bound (15s claim publication + 90s
network + 30s coordinator queue + 30s process lock + 15s strict-expiry state
read) plus 30s of positive scheduling margin. One typed pre-redemption
coordination deadline may be retried safely with the same request because no
claim or code exchange began; that retry through both coordinator contention
layers plus worker, proof, and hydration fit inside the host's 480-second
reconciliation horizon. Any other client-side acceptance timeout or dropped
connection is ambiguous. In those cases, reconnect as the host and query
`auth.completion_status` with the exact `attempt_id`; never replay the one-time
code. Stable `-32004` messages distinguish a coordination deadline known to
precede state work from an ambiguous response-waiter timeout. Proof
coordination/timeouts are retried serially. An `auth.start` coordination
deadline before reservation is safe to retry; an `auth.start` waiter timeout is
ambiguous and must not overlap another start. Other daemon-returned errors,
including genuine state corruption as `-32603`, are terminal unless that
method's contract says otherwise.

## Bidirectional callbacks

CAR doesn't own tools — when the runtime needs to call one, the *server* sends a request *to the client*. The client executes the tool locally and sends the result back.

```
                proposal.submit (with tool_call action)
client ─────────────────────────────────────► server
                    runtime sees tool_call, dispatches:
client ◄───────────────────────────────────── server
                tools.execute { tool, params }, id=N
                    client runs tool locally...
client ─────────────────────────────────────► server
                response { result }, id=N
                    runtime continues execution
client ◄───────────────────────────────────── server
                proposal.submit response, id=1
```

The same callback pattern applies to multi-agent (`multi.swarm`, `multi.pipeline`, etc.) — agent execution is delegated to the client via `multi.run_agent` callbacks.

## Server-pushed notifications

Some calls produce ongoing events. After subscribing, clients receive:

- `host.event` — agent registered/unregistered, status changed, approval
  requested/resolved, and browser sign-in needed/resolved (see the `kind`
  list under `host.event` in the notification reference — sign-in attention
  is deliberately here, not on `browser.view.event`, because this channel is
  on whether or not the drawer is)
- `auth.snapshot.changed` — host-only. Its `params` is the whole
  `AuthSnapshot` (see [Parslee account sign-in](#parslee-account-sign-in-auth)).
  Sent once when the connection becomes eligible (host role, protocol
  negotiated) and again after every change to who is signed in or what is
  shown about them, including a change the `car auth` CLI or another process
  made to the credential record. `generation` only grows; drop a snapshot
  older than the one you hold. Authenticated non-host clients receive none.
- `supervision.intent` — a proposal is parked at the admission gate awaiting
  your verdict, after `supervision.subscribe`. **Consuming this is mandatory**:
  every matching proposal blocks until you answer or it fails closed
- `voice.event` — transcript segments, partials, finals during meetings or transcription sessions
- `runs.trace.event` — live agent-run trace records (per turn + terminal), after `runs.subscribe`
- `tools.stream.event` — chunks from detached (streaming/long-running) tool
  invocations, after `tools.stream.subscribe`. Params: `{ handle, chunk }`.
  Best-effort; the reliable drain is `tools.poll` (see the tools section)
- `tools.execute` — see callback section above
- `infer.progress` — liveness heartbeat emitted every ~10s while an `infer` call
  is in flight (cold model load, queued admission, or slow generation). No
  subscription needed; sent automatically for the duration of each `infer`.
  Params carry `{ "id": <the infer request's id> }`. The bundled FFI client uses
  it to hold an *idle* (reset-per-heartbeat) read timeout so a legitimately long
  inference is not reaped mid-flight — a client that ignores it just keeps its
  absolute deadline. Model-agnostic: covers both a local cold-start and a slow
  remote without the client knowing which the daemon routed to. (car#476)
- `infer.reply_progress` — reports for one `infer` call. Set `report_progress: true`
  for full progress or `report_retries: true` for retries alone (see
  [`infer`](websocket-protocol/top-level.md#infer)). Params:
  `{ "id": <the infer request's id>, "report": {…} }`.

Notifications have no `id` field (JSON-RPC convention).

The Rust client at `car_ffi_common::proxy::DaemonClient` exposes
`register_notification_handler(method, handler)` — parallel to
`register_handler` but for fire-and-forget notifications. The recv
loop invokes the closure synchronously after parsing the frame, so
keep it cheap (post into a queue, fire a TSF, etc.). Handlers
panicking are caught and logged — they do not tear down the recv
task. Registration is single-subscriber-per-method by design;
layer a fanout dispatcher above this if a method needs multiple
observers.

Update the subscriber list as new push surfaces land — currently
also includes `a2ui.event` (after `a2ui/subscribe`),
`inference.stream.event` (during `infer_stream` runs), and
`infer.progress` (automatically, during every `infer` call).
`infer.reply_progress` goes only to a request that asked for it.

---

## Authentication & authorization

> **Status: ON by default since 2026-05.** The flip closes the
> drive-by-RCE chain a security audit walked end-to-end (browser →
> unauth `ws://localhost:9100/` → `agents.upsert` → LaunchAgent →
> persistent RCE at next login). Pass `--no-auth` (or set
> `CAR_NO_AUTH=true`) to opt back into the legacy "any local caller
> wins" posture — only appropriate for trusted single-user developer
> machines. The legacy `--require-auth` flag is still accepted but
> is now a no-op kept for backward compatibility with launchers
> minted before the flip; it logs a deprecation warning.

### Parslee account sign-in (`auth.*`)

GUI-driven Parslee OAuth2 PKCE sign-in for the CarHost apps (macOS and
Windows), sharing one implementation with `car auth login` (the `car-auth`
crate).
The trusted in-process GUI carries the PKCE `verifier` + `state`
between `auth.start` and `auth.complete`. The daemon serializes every
process-global `auth.*` operation and persists only an attempt-bound,
generation-bound completion proof beside the credentials. This lets a
host reconcile a lost completion reply without replaying the one-time
authorization code. Every Parslee-owned credential-store slot under service
`"car"` is daemon-private: generic `secret.*`, CLI, and FFI secret surfaces
cannot read, replace, or delete it. The complete reserved contract is:

- fixed session keys: `PARSLEE_ACCESS_TOKEN`, `PARSLEE_REFRESH_TOKEN`,
  `PARSLEE_ACCESS_TOKEN_EXPIRES_AT`, and `PARSLEE_API_BASE`;
- canonical auth state: `PARSLEE_AUTH_STATE_V2`;
- multi-account registry/stash: `PARSLEE_ACCOUNTS` and every key with the
  `PARSLEE_TOKENS_` prefix;
- attribution/proof metadata: `PARSLEE_ACTIVE_ACCOUNT_ID`,
  `PARSLEE_AUTH_GENERATION`, and `PARSLEE_AUTH_COMPLETION`.

| Method | Params | Result |
|--------|--------|--------|
| `auth.start` | `redirect_uri` (req), `api_base?`, `client_id?` (default `parslee-car`), `provider?` (optional Parslee OAuth provider slug; omitted by default so Parslee shows its hosted provider chooser), `prompt?` (`select_account` to add a second login), `account?` (the login to sign in as: an email or account id, matched against held logins by id or by email with case ignored; implies `prompt=select_account` and sends the email as `login_hint`, which Parslee's authorize endpoint does not forward to the identity provider today, car#10289) | `{ authorize_url, state, verifier, attempt_id, expires_at_unix_ms, account }` — `account` is `{ account, label, login_hint? }` or null. When the start named an account, the attempt's completion is refused before anything is stored if the browser returns another account: `auth.completion_status` answers `failed` with `error_code: "wrong_account"`, a `message` naming both accounts, and `returned_account`, the login the browser returned instead (its email when it has one). the authorization base resolves explicit non-empty override → non-empty `PARSLEE_API_BASE` environment → public default, without reading an existing credential to build the URL. It atomically publishes the durable `awaiting_callback` reservation before returning. The daemon-owned response waiter has a 95-second bound; clients use more than 95 seconds. `-32004` with `auth.start coordination deadline before reservation; safe to retry auth.start serially` means no reservation work began and is safe to retry. A 95-second waiter timeout instead says the reservation outcome is ambiguous and still running; do not overlap another start. The GUI opens `authorize_url`, runs a loopback listener on `redirect_uri`, and captures `code`+`state`. |
| `auth.complete` | `code`, `verifier`, `redirect_uri`, `attempt_id` (req), `api_base?`, `client_id?` | Returns `{ state: "accepted", attempt_id }` only after atomically claiming the exact current reservation as a `redeeming` lease and spawning the daemon-owned redemption task. Accepted therefore implies durable claim, but is not commit proof. Duplicate, expired, or stale attempts fail before exchange and never return accepted. `-32004` beginning `auth coordination deadline before redemption; safe to retry auth.complete` means no claim/code exchange began and permits exactly one bounded retry of the same attempt/code. Any response-waiter timeout or transport ambiguity may have claimed and is proof-only: never replay the code. The worker survives a request connection closing, fetches the new session before mutating credentials, stores tokens plus exact completion proof, and after a successful exchange makes at most one additional bounded `/connect/session` check before publishing a consumed-code failure. |
| `auth.completion_status` | `attempt_id` (req) | One already-published V2 authoritative snapshot: pending `{ state: "pending", attempt_id, generation, phase: "awaiting_callback" \| "redeeming", expires_at_unix_ms }`; success `{ state: "complete", attempt_id, generation, account_id?, session?, warning?, device_key? }`, where `warning` says the sign-in committed but its sign-in stamp could not be written on this computer, so a device-certificate notice asking for sign-in may stay until the certificates renew (car#5950), and `device_key` says whether this sign-in registered this computer's device key: `{ result: "registered" }`, `{ result: "not_supported" }` (the authority has no device keys) or `{ result: "failed", error, sign_in_may_fix }`, where `error` is the reason as text and `sign_in_may_fix` is true when signing in again may change the outcome. The daemon registers the key after the sign-in completes and keeps the results of the 32 most recent sign-ins in memory only, so `complete` can arrive without `device_key`: a client may poll again briefly, but the field stays absent after a daemon restart (car#9500); terminal failure `{ state: "failed", attempt_id, generation, error_code: "completion_failed" \| "attempt_expired" \| "daemon_restarted" \| "wrong_account" \| "account_held_at_another_authority", message, retryable: true, returned_account? }` (`returned_account` only on `wrong_account`); or `{ state: "stale", attempt_id, generation }`. No legacy migration, token refresh, publication barrier, or network call. An expired or old-daemon redeeming worker is atomically closed before return, which may require one terminal publication. The daemon-owned proof operation survives socket loss. Its response waiter has a composed 95-second bound; bounded coordination and waiter timeouts use stable `-32004` retry-later messages, while genuine corruption/internal failures remain terminal `-32603`. Clients use a longer timeout and never overlap proof reads. |
| `auth.snapshot` | — | The `AuthSnapshot`, recomposed now. No token refresh, no network call and, when the auth directory is current, no read of the credential store. |
| `auth.switch_org` | `org_id` (req), `account_id?` | `AuthSnapshot` — re-stamps that login's token for the org (a refresh grant with `organization_id`; the active login when `account_id` is omitted), so its `active_org_id` moves. The default work context is not changed, and a session already bound to a work context is not retargeted. |
| `auth.switch_account` | `account_id` (req) | `AuthSnapshot` — makes that held login the active one. The daemon's own identity, its primary sync and its owner scope follow it without a restart; sessions already bound to a work context keep it. |
| `auth.remove_account` | `account_id` (req) | `AuthSnapshot` plus `warnings: string[]` — signs one login out. Asks its issuer to revoke this device's certificate (`DELETE sync/user:{account}/device-cert/{device}`, one call per login, which covers every organization of that account) and that login's refresh tokens (`POST {api_base}/connect/revoke`, including a renewed token CAR was still holding from an unfinished renewal), removes its stored tokens, then tears down what belonged to it: its daemon session, its sync and relay state, its admissions and waits, and the pricing, identity and rejection caches. Other logins are untouched. The revokes are sent with a bearer of that login whichever organization it names: its own unexpired bearer as it is, or one renewal when that has expired. `warnings` is empty when Parslee confirmed every revoke. Otherwise each entry is one sentence a client shows to the person as it is: it names what Parslee did not confirm and what happens to it (this device's certificate expires within 12 hours; a device key's revoke is retried at that login's next sign-in; a refresh token stays valid until it expires). The login is signed out on this machine either way, and the daemon also logs each warning. |
| `auth.logout` | — | `AuthSnapshot` plus `warnings: string[]` — signs every login out, with the same revocation, `warnings` and teardown as `auth.remove_account`, and clears the default org. The answer does not wait for synced data that is still loading: the login's devices are no longer trusted when it arrives, and data loaded for a login that is gone is not used. |
| `auth.default_context.set` | `organization_id` (req), `account_id?` | `AuthSnapshot` — set the default org: what new work uses when nothing more specific (an explicit choice, the repository's `.car/config.toml`, the agent's own default) names one. The signed-in login that holds the org supplies the account; `account_id` is needed only when more than one does. The issuer must mint a credential for the org first, so a default is never an org CAR cannot use. A refusal carries `parslee_sign_in` when signing in again is the remedy. |
| `auth.default_context.clear` | — | `AuthSnapshot` — remove the default org. |
| `auth.local_only.set` | `local_only: bool` (req) | `AuthSnapshot` — store the durable "Continue locally" choice. `true` suppresses first-launch sign-in cards and the sign-in prompts in Chat and on Home; sign-in stays reachable from the rail and the Parslee page. It is kept through a sign-in and a later sign-out: only this call changes it. |
| `auth.store.retry` | — | `AuthSnapshot` — the one explicit retry of the credential store after `store` reported `locked`, `denied` or `unreadable`. Clears the read cooldown, performs one new physical read, and activates the stored login when it can be read. Nothing else retries a failed read. A person can also ask for it while signed out, to recover a stored login whose non-secret records were all lost; one more read then rebuilds those records. |
| `auth.resolve_context` | `working_dir?` (absolute), `organization_id?`, `personal?: bool` | Which org a session started in `working_dir` would bind, and why: `{ context: WorkContext \| null, source: "explicit" \| "repository" \| "inferred" \| "user_default" \| "personal", repository }` or, when the rule refuses, `{ refusal: { code, message }, repository }`. `repository` is `null`, `{ organization_id, declared_in }`, `{ personal: true, declared_in }`, `{ personal: true, declared_in, refused: { owner, reason } }`, `{ inferred_organization_id, owner, inferred_from }`, or `{ unreadable, error }`. Sources apply in order — explicit choice, the repository, the org inferred for it, the default org, personal. The repository is its `.car/config.toml` `[organization] id`; or `[organization] personal = true`, which binds personal work even when a default org is set; or, when it declares neither, the CAR org its `origin` owner (`host/owner`) is mapped to in `<state root>/code-hosts.toml` (`[organizations]` `"github.com/acme" = "org_acme"`), whose `declared_in` names that file and owner. A personal declaration stands only when the repository has no `origin`, or its owner is the account `gh` is signed in as on that host and no mapping names it; otherwise every session there is refused (`personal_refused`), naming the owner it judged. An org is inferred for a repository that declares and maps to nothing when other repositories sessions on this CAR worked in have the same `origin` owner, at least one declares an org, and none declares a different org or `personal`; `inferred_from` names one of those files. It is never inferred for the account `gh` is signed in as. An inferred org is a preference, not a constraint: any explicit choice is used instead, and it is passed over for the default org when no signed-in login holds it. A repository's org and a personal declaration are hard constraints: an explicit choice of another org is refused (`repository_mismatch`, `personal_repository_mismatch`), never overridden. A malformed `.car/config.toml` or `code-hosts.toml`, a file declaring both `id` and `personal`, and nested `.car/` files that disagree refuse (`repository_unreadable`) rather than reading as "no org". Previews with no agent definition, so any held org is permitted and personal work is allowed. Refusal codes: `repository_unreadable`, `repository_mismatch`, `personal_repository_mismatch`, `personal_refused`, `not_permitted`, `personal_not_allowed`, `not_held`, `ambiguous`, `context_not_held`, `default_unavailable`, `unresolved`. The rule is `car_context::resolve::resolve`. |

#### The auth snapshot

`AuthSnapshot` is the one thing a client reads about Parslee identity. The
daemon is the single authority for it: clients never poll a hint file, never
ask to verify a sign-in, and keep no copy of their own.

```json
{
  "generation": 1797007259793,
  "store": "ready",
  "active_account_id": "acc_1",
  "default_context": { "account_id": "acc_1", "org_id": "org_a" },
  "local_only": false,
  "accounts": [
    {
      "account_id": "acc_1",
      "name": "Matt",
      "email": "matt@parslee.ai",
      "health": "active",
      "active_org_id": "org_a",
      "organizations": [
        { "org_id": "org_a", "name": "Parslee Inc.", "role": "Owner" },
        { "org_id": "org_b", "name": "Parslee Labs", "role": "Member" }
      ],
      "api_base": "https://api.parslee.ai"
    }
  ]
}
```

- `generation` — a u64 that grows whenever any other field changes, across
  daemon restarts too. Drop a snapshot older than the one you hold. Treat the
  value as opaque.
- `store` — `ready`, `headless` (this CAR home keeps its credentials in its
  headless store), or the one recovery state: `locked`, `denied` or
  `unreadable`. In the recovery state the accounts shown are the last ones
  read; show one Retry that calls `auth.store.retry`. A daemon never prompts
  for the store on launch and never retries a failed read on a timer.
- `active_account_id` — the active login, or `null`.
- `accounts[].health` — `active` or `needs_reauth`. `needs_reauth` means
  Parslee refused that login's refresh token, or it holds none and no
  unexpired bearer, so only a new browser sign-in restores it. One login
  turning `needs_reauth` changes no other login. Offline, a rate limit or a
  Parslee error never changes `health`.
- `accounts[].active_org_id` — the org that login's tokens are stamped for,
  which `auth.switch_org` moves. `null` when the token names none.
- `accounts[].organizations[]` — the orgs the login belongs to. `name` and
  `role` are kept in a non-secret directory beside the credential record, so
  they are shown offline and after a restart; each is absent only when never
  learned. `accounts[].name` and `email` likewise.
- `accounts[].api_base` — the Parslee API authority base URL the login is bound
  to (trailing slash stripped), absent when unset. Clients pass it as `api_base`
  on account-scoped reads when disambiguating the same `(account_id, org_id)`
  across authorities.
- `default_context` — the stored default work context, or `null`. Distinct
  from `active_org_id`.
- `local_only` — the durable "Continue locally" choice.

The snapshot holds no secret. It is pushed as `auth.snapshot.changed` (see
[Server-pushed notifications](#server-pushed-notifications)) and returned by
every `auth.*` method that changes sign-in state.

The daemon holds it from `parslee-auth-directory.json` under the CAR state
root, which every credential mutation rewrites beside the credential record,
so composing one reads no secret store. It watches the non-secret auth files
through the operating system, so a change made by `car auth` or any other
process reaches connected clients at once. Where the operating system offers
no directory watch, the daemon checks those files once a second instead. At startup it publishes
the snapshot from that directory and then activates the stored login with one
authoritative read. When `parslee-auth-authority.json` is lost and the
directory still lists a login, the daemon first reads the credential record
once to restore that file.

**All of these require the host-management role** (`session.auth { host_token }`),
the same trust root as `openrouter.*`, `permission.*`, and `messaging.*`
(car#661). They own the daemon's
Parslee identity: `logout` and `remove_account` sign logins out, and
`switch_org` / `switch_account` repoint which identity new, unbound work runs
and bills against — so an authenticated but non-host connection could sign the
user out of every Parslee-routed model with one call. The reads are gated too:
`snapshot` enumerates which identities exist and which is active, and
`completion_status` exposes attempt state. As with the other host-gated surfaces, a
daemon with no host token installed (`--no-auth`, a failed host-token write at
startup, or an embedder that installs none) has no host, so it refuses every
session here; it reports `single_principal_mode` with the cause in
`capabilities.list`, `session.auth` and the refusal.

Every `car auth` subcommand (`login`, `logout`, `logout --account`, `status`,
`accounts`, `orgs`, `switch-account`, `switch-org`, `default-org`) calls this
surface with the host token whenever a local daemon answers, so the CLI and
CarHost never hold two views. With no daemon listening, the same subcommand
works on the same credential record in its own process, and the daemon reads
that record when it next starts. The native CarHost WebSocket clients
authenticate with the host token and negotiate protocol v4 before calling this
surface.

The stored token is what `car-inference` reads at request time for
`parslee/*` models (`ModelSource::Proprietary` / `OAuth2Pkce`).
Brand-new accounts complete Parslee's existing hosted web
consent/onboarding inside the `auth.start` browser hand-off, so the
redeemed token already carries an org — CAR ships no consent surface.
The backend gateway contract (token `aud`/`scope`, hosted-onboarding
routing) is tracked in `m365dotnet` PR — until it lands the end-to-end
flow is unverified.

### Which credential each model provider uses

These credentials authorize model-provider requests; they are separate from
the daemon's own WebSocket token presented to `session.auth`.

| Provider / row IDs | Credential | How to supply it | Notes |
|--------------------|------------|------------------|-------|
| `openai/*` API rows | OpenAI Platform API key | Set `OPENAI_API_KEY` or run `car keys set openai`. | These are the `RemoteApi` rows that call `api.openai.com`; this excludes the Codex CLI row below. |
| `openai/gpt-6.3-astra:high` | The Codex CLI's own ChatGPT sign-in | Install the Codex CLI and run `codex login`. | CAR launches the CLI with `OPENAI_API_KEY` removed; the CLI owns its authentication. On macOS and Linux, a sign-in kept in `auth.json` runs from a temporary `HOME` and `CODEX_HOME` that hold only a link to that file, so your skills, instructions and settings are not loaded. A sign-in kept in the system keychain, or one CAR cannot check from that temporary home, runs from your ordinary home, as every sign-in does on Windows. There, a message that names one of your skills can load it, and Codex sends your global `AGENTS.override.md` or `AGENTS.md` with each request. Skills an administrator installs in `/etc/codex/skills` can load either way. |
| `openai-codex/*` | ChatGPT subscription credential, not an API key: the stored `CAR_OPENAI_CODEX_OAUTH` record | Run `car auth login --provider openai-codex`. | Requests go to `https://chatgpt.com/backend-api/codex/responses`, never `api.openai.com`, and do not use `OPENAI_API_KEY`. A schema whose endpoint is anything other than `https://chatgpt.com/backend-api` (blank resolves to it) is refused before the credential is read, and a redirect off that origin fails the request. Only the `openai-codex` provider may use this credential gate. Usage is reported as `subscription`, never a dollar figure. |
| `anthropic/*` | Anthropic API key | Set `ANTHROPIC_API_KEY` or run `car keys set anthropic`. | The catalog names `ANTHROPIC_API_KEY` for these remote API rows. |
| `parslee/*` | Parslee OAuth2 PKCE sign-in | Run `car auth login`. | Only `parslee` rows may use this credential gate. |
| `openrouter/*` | OpenRouter API key from the environment, the pasted-key slot, or the daemon-owned OAuth slot | Set `OPENROUTER_API_KEY`, run `car keys set openrouter`, or connect the OpenRouter account in CarHost. | Resolution order is environment, pasted key, then OAuth. |

`openai-codex` availability is existence-only: passive reads use the
process-local sign-in hint, while explicit status reads check whether the
stored record exists without reading it. When signed out,
`car models list` prints the sign-in instruction below the table. A `401`
refreshes the credential once and then fails with that instruction; a
subscription usage-limit `429` stops with a reset hint, while other `429`
responses and `500`, `502`, `503`, `504`, and `529` responses retry within a
bounded attempt limit.

### Secret-store activity diagnostics

#### `diagnostics.secret_store_activity`

This host-management-only, WS-only method is a read of process-lifetime
aggregate operation attempts. It requires a negotiated protocol (v4) and
returns exactly:

```json
{
  "get_attempts": 0,
  "status_attempts": 0,
  "availability_attempts": 0,
  "write_attempts": 0,
  "delete_attempts": 0
}
```

The integers are diagnostic counters, not credential state. The response has
no service name, key name, path, value, identity, or per-credential detail.
When a host token is configured, authenticated non-host clients are rejected by
the same host-management gate as `auth.*` and `openrouter.*`.

### OpenRouter account connection (`openrouter.*`)

Daemon-owned [OpenRouter OAuth PKCE](https://openrouter.ai/docs/guides/overview/auth/oauth)
for CarHost on macOS and Windows. Unlike
`auth.*`, the daemon owns the verifier, random loopback callback path, code
exchange, timeout, cancellation, and keychain write; hosts only open the URL,
render status, and may poll if a terminal notification is missed.

| Method | Params | Result |
|--------|--------|--------|
| `openrouter.status` | `{}` | `{ authority_generation, state: "idle"|"pending"|"connected", effective_source: "none"|"env"|"pasted"|"oauth", pasted_key_exists, oauth_key_exists, stored_keys_checked, pending?, last_result? }` |
| `openrouter.auth_start` | `{}` | `{ authority_generation, authorize_url, flow_id, deadline_unix_ms }`; supersedes an older pending flow |
| `openrouter.auth_cancel` | `{ flow_id? }` | full status; a stale/non-matching id is a no-op |
| `openrouter.disconnect` | `{}` | full status after deleting only the OAuth credential; a separately pasted key remains intact |

`stored_keys_checked` is `false` when the daemon could not read the key store.
`pasted_key_exists: false` or
`oauth_key_exists: false` then means "not found this time", not "no key is
stored", so a host should keep what it already knew. An older daemon omits the
field; treat that as `true`.

**All four require the host-management role** (`session.auth { host_token }`),
the same trust root as `permission.*` and `messaging.*`
(car#650). The OAuth credential
is daemon-private — `secret.put`/`get`/`delete` fail closed on the reserved slot
— which left `openrouter.disconnect` as the only path that could delete it, and
it was ungated: any authenticated local connection could log the user out of
OpenRouter, cancel the host's in-progress connect, or read credential-source
metadata. The read (`status`) is gated too, for the same reason. As with the other host-gated surfaces, a
daemon with no host token installed (`--no-auth`, a failed host-token write at
startup, or an embedder that installs none) has no host, so it refuses every
session here; it reports `single_principal_mode` with the cause in
`capabilities.list`, `session.auth` and the refusal.

Every authenticated WebSocket connection receives `openrouter.auth.event` with
the full non-secret status as `params` whenever daemon authority changes or a
same-generation vault/terminal result becomes observable. The daemon reserves
the strictly increasing `authority_generation` before OAuth setup or pasted-key
vault work. Hosts retain the highest generation observed, reject lower-generation
responses/events, and accept a strictly higher generation before applying flow
correlation. Within one generation, pending/terminal updates remain exact-flow
and terminal-monotonic. This closes the cross-client case where a delayed flow-A
`openrouter.auth_start` response arrives after client B has already replaced it.
Polling `openrouter.status` carries the same generation and remains authoritative
across a dropped notification or UI restart. Terminal result kinds are
`connected`, `cancelled`, `timed_out`,
`exchange_rejected`, and `superseded`; neither status nor notifications contain
the credential. Endpoint overrides used by a local OAuth contract test are
rejected unless the daemon was explicitly launched with
`CAR_OPENROUTER_TEST_MODE=1`. In that mode, the exact native empty-params
action may resolve `OPENROUTER_AUTHORIZATION_BASE_URL` and
`OPENROUTER_EXCHANGE_URL`; both environment values are ignored when test mode
is absent, so a normal daemon returns to OpenRouter's production endpoints.

OpenRouter request credentials resolve on every call in this order: non-empty
`OPENROUTER_API_KEY` environment value, pasted `OPENROUTER_API_KEY` in the
default keychain service, then the separate OAuth keychain slot. Thus adding,
removing, connecting, or disconnecting changes the next model list/route/request
without a daemon restart. `models.list_unified` and `models.search` always expose
exactly eleven reviewed personal OpenRouter rows: they remain visible but
unavailable without a credential, and the same rows become available with one.
Typoed or unregistered IDs retain the ordinary model-not-found behavior.

### Default posture (auth on)

Every WS connection MUST call `session.auth` as its first
JSON-RPC method, presenting the per-launch token. See "Token
handshake" below for the exact mechanics.

`car-server` continues to bind `127.0.0.1` by default (loopback
only). Auth-on plus loopback gives a defense-in-depth posture:
the network reach is already constrained, and the token gate
prevents a co-resident malicious process — or a malicious web
page abusing the browser's no-CORS-on-WebSocket behaviour — from
driving the daemon.

### Opt-out posture (`--no-auth`)

`car-server --no-auth` (or `CAR_NO_AUTH=true`) skips the token handshake
and reverts to the pre-2026-05 authorization model: any local process
that can open a TCP socket to `127.0.0.1:9100` can call any
method after the non-secret protocol negotiation. This is appropriate **only** when:

- The daemon is talking exclusively to in-process FFI consumers
  (NAPI/PyO3) which already have full access by virtue of
  process identity, AND
- No other untrusted user process or web view is running on the
  same machine.

#### Threat model

- ✅ **Same-user, in-process FFI** (NAPI/PyO3 in the daemon
  process): the auth gate is irrelevant — same-process FFI
  consumers don't traverse the WS at all.
- ✅ **Same-user daemon + their own UI** (auth on, default):
  `car-host` reads the token from the well-known path and
  authenticates transparently, then negotiates the exact wire protocol before
  its first host request. The locally-served HTML UI never
  holds the token: it signs in with the one-time `car ui` link
  and presents a single-use ticket on its own `/ws` (see
  [ui](websocket-protocol/ui.md#ui)). No HTTP route serves the
  token; the old `GET /auth-token` was removed in front doors 6c.
- ✅ **Same-user, multiple unrelated processes** (auth on,
  default): a second user process must read the `0600` token
  file to authenticate — not a fresh exposure (anything running
  as the user could read the file already), but pre-auth-flip
  this surface was wide open.
- ⚠️ **Browser-driven WS to localhost** (auth on, default):
  malicious web pages can still open WebSockets to `localhost`
  (browsers don't enforce CORS for WebSocket upgrades) but
  cannot read the token from disk, so they fail at
  `session.auth`. No HTTP route serves the daemon or host token
  (the old `GET /auth-token` is gone), so a page cannot fetch
  it either.
- ❌ **Multi-user / network-reachable**: not supported. Don't
  bind to a routable interface; don't expose the port through
  reverse proxies; don't run `car-server` as a shared service.

### High-risk method approval gate (audit 2026-05)

Independent of the auth gate, the dispatcher wraps a small set of
methods in a per-call user-approval handshake. The motivating
threat: an authenticated caller (the user's own NAPI consumer, an
in-process tool callback driven by a model output, an A2A peer)
can technically invoke `automation.run_applescript`,
`messages.send`, or a mutating `calendar.*` method. AppleScript can do
anything the user can; a silent message or calendar mutation changes or
ships the user's data without consent. Auth gates *who* can call; the
approval gate gates *what* runs.

**Gated methods** (default set):

- `automation.run_applescript`
- `automation.run_powershell`
- `automation.shortcuts.run`
- `messages.send`
- `mail.send`
- `mail.move`
- `mail.categorize`
- `mail.mark`
- `mail.delete_draft`
- `calendar.create_event`
- `calendar.update_event`
- `calendar.delete_event`
- `reminders.create_item`
- `reminders.complete_item`
- `reminders.delete_item`
- `vision.ocr`

When one of those arrives, the dispatcher:

1. Creates an approval row via `host.create_approval` with
   `action: "ws.method:<method>"` and a truncated params preview.
2. Broadcasts an `approval.requested` host event so subscribers
   (the local HTML UI; tray apps; any host shell) can render
   approve / deny buttons.
3. Parks for up to 60 seconds, or five minutes for `mail.send` and
   `messages.send` (both configurable per `ServerState`),
   waiting for `host.resolve_approval` to land with
   `resolution: "approve"`.
4. On approve → routes to the underlying handler.
5. On deny → returns JSON-RPC error `-32003`; the approval row is resolved
   as denied and the connection stays open. On timeout → returns `-32003`;
   for non-mail methods the row stays in `Pending` for forensics (and
   approving it later does not run the request), while `mail.send` closes
   its row as `timeout`.

A `mail.send` that only saves a new draft (`draft_only: true`, no
`replaces_draft`) is not gated: it sends nothing, and the person can delete
the draft. One that replaces an earlier draft deletes that draft, so it is.

Every 10 seconds, from being queued until it is answered or run, a waiting
request's connection gets an `infer.progress` notification with
`params: { id }` naming it. CAR's own clients restart their read timeout on
it. A client with its own time limit should do the same: giving up without
closing the connection leaves the request answerable, so an approval after
that still runs it.

While a request waits, its connection keeps serving every other
request, subscription and keepalive (car#12090, car#12162). Gated
requests from one connection are queued in a bounded per-connection
queue (32 queued entries; excess requests are refused immediately with
`-32003` rather than blocking the reader) and raised one at a time in
arrival order (including across mixed `mail.send` and non-mail calls),
with each approved request dispatched before the next approval is raised.
A second gated `mail.send` on the same connection is still refused
immediately with `-32003`; a new draft is not gated, so it runs meanwhile. An approved request passes the connection's
admission checks again (credential, grant, method scope, authentication,
handshake, host role) before it runs, so a session that lost the method
while it waited gets that refusal instead of a result. If the connection
closes while a request waits, its row is closed (`agent_gone` for
non-mail methods, `disconnected` for `mail.send`) and the request never
runs, whatever decision arrives afterwards.

`car-server --no-approvals` (or `CAR_NO_APPROVALS=true`) disables
the gate. Only safe on trusted single-user developer machines.
Embedders override the method set, the timeout, and the on/off
switch via `ServerStateConfig::with_approval_gate(ApprovalGate)`.

**Scope.** The gate is WS-only. Same-process FFI consumers
(NAPI/PyO3 calling `car_ffi_common::automation::*` directly) skip
it because in-process compromise already implies full access — the
gate's job is closing the network-reachable path.

### Per-session ACL on host state (audit 2026-05)

`HostState` (the registry behind `host.*` methods) now enforces
per-session ownership on every mutation:

- **Agents.** The session that called `host.register_agent` is the
  agent's owner (recorded in `HostAgent.session_id`). Only the
  owning session may call `host.set_status` or
  `host.unregister_agent`. A second client trying to mutate
  someone else's agent gets `"agent '<id>' is owned by another
  session"`. `host.register_agent` also refuses to overwrite an
  agent owned by a different session — unregister-from-owner
  first.
- **Approval presentation.** `HostApprovalRequest.presented` is an explicit
  boolean on rows in replies, lists, subscription snapshots, durable records,
  and full-row `approval.requested` / `approval.resolved` payloads. False keeps
  the row listed and answerable but suppresses CarHost notifications, sounds,
  banners, new-request activity and attention counts on iOS, Android and macOS.
  Ordinary rows carry true; absence in older payloads means true. See
  [host.request_approval](websocket-protocol/host.md#hostrequest_approval).
- **Approvals.** `HostApprovalRequest` carries an optional
  `client_id` field:
  - `Some(x)` — the approval was raised by session `x` via
    `host.request_approval`. Only `x` may call
    `host.resolve_approval` on it.
  - `None` — the approval is *system-level* (raised by the
    high-risk-method gate above). Any authenticated session may
    resolve. This is intentional: the parking dispatch is one
    session, the local UI doing the click is a different session,
    and the gate would deadlock the UX if approvals were strictly
    session-scoped. The exception is a session walled to a
    supervised agent: it may not resolve a gate row, its own or
    another agent's, nor a system-level row attributed to itself
    (#3453; see `host.resolve_approval`).
- **Reads** (`host.agents`, `host.approvals`, `host.events`,
  `host.subscribe`) are scoped by who is asking. A host or operator
  session sees every agent's records, so a single dashboard can
  render every agent and approval across sessions. A session bound
  to a supervised agent sees only its own records, unless the host
  granted it the watcher view with `agent_permissions.set_observer`
  (macOS and Windows; `host.agents` stays own-row even then). See
  [host](websocket-protocol/host.md) (#3419).

### Token handshake (default behaviour)

The handshake fires automatically unless `--no-auth` is set:

```
car-server --port 9100         # auth on (default)
car-server --no-auth --port 9100   # auth off (opt-out)
```

#### What car-server does

1. On startup, generates a fresh 32-byte random token (43-char
   base64url-no-pad).
2. Writes it to a per-platform well-known path with `0600`
   permissions:
   - **macOS**: `~/Library/Application Support/ai.parslee.car/auth-token`
   - **Linux**: `$XDG_RUNTIME_DIR/ai.parslee.car/auth-token` if set,
     otherwise `~/.config/ai.parslee.car/auth-token`
   - **Windows**: `%LOCALAPPDATA%\ai.parslee.car\auth-token`
   - With `CAR_HOME` set, on any platform:
     `$CAR_HOME/ai.parslee.car/auth-token` instead, as above.
3. Installs the token on `ServerState`. Every WS connection MUST
   call `session.auth` as its first JSON-RPC method; non-auth
   methods on unauthenticated sessions get `{"code": -32001,
   "message": "auth required: ..."}` and the connection is closed.
4. On graceful shutdown, removes the token file so a stale token
   doesn't outlive the daemon that minted it. (Forced kills skip
   this; the next start overwrites the file.)

#### What WS clients do

```jsonc
// First frame on every WS connection:
{"jsonrpc":"2.0","id":0,"method":"session.auth","params":{"token":"<43 chars>"}}

// Server responds:
{"jsonrpc":"2.0","id":0,"result":{"ok": true, "auth_enabled": true}}

// Then negotiate this connection's exact wire protocol:
{"jsonrpc":"2.0","id":1,"method":"server.handshake","params":{"protocol_version":4,"required_capabilities":["infer.model-identity.v1","models.catalog-identity.v1"],"optional_capabilities":[]}}
{"jsonrpc":"2.0","id":1,"result":{"protocol_version":4,"server_version":"0.51.0","client_protocol_version":4,"negotiated_capabilities":["infer.model-identity.v1","models.catalog-identity.v1"]}}

// Subsequent calls work normally. Host/auth clients subscribe only after
// the handshake succeeds:
{"jsonrpc":"2.0","id":2,"method":"host.subscribe","params":{}}
```

Token discovery is filesystem-first — read it from the path above
with the user's own permissions. Sandboxed callers that can't
read the path directly receive it via the host process that
holds the entitlement (XPC for macOS bundles).

##### Cross-host clients: `$CAR_AUTH_TOKEN`

When the client and daemon are on **different hosts** (FFI or CLI
running on Windows, daemon on Linux; or any other split), the local
per-platform file path is the wrong source — there is no file to
read locally. Set `$CAR_AUTH_TOKEN` on the client to the daemon's
token (transferred out of band — ssh, scp, secrets store, vault)
and the FFI bindings, the in-tree `car` CLI, and any code path
that calls `car_ffi_common::auth_token::read_for_client(peer)` will use
the env var instead of the local file.

Precedence — matches `$CAR_DAEMON_URL`:

1. `$CAR_AUTH_TOKEN` if set and non-empty → wins, for any daemon URL
2. otherwise, only when the connected socket's peer address is
   loopback (`127.0.0.0/8` or `::1`, read from the socket after it
   connects, never from the URL's spelling) → local file at the
   platform-specific path above. A client never sends this machine's
   local token to a daemon on another machine (car#6005)
3. otherwise → `Ok(None)` (handshake is skipped; daemon's
   `--no-auth` shape, a token write that hasn't landed yet, or a
   non-loopback daemon with no `$CAR_AUTH_TOKEN`, which an auth-enabled
   daemon then refuses with `-32001 auth required`)

Whitespace-only or empty values are treated as unset — a shell-
quoting bug shouldn't silently disable auth. Leading/trailing
whitespace around a real token is trimmed (so `ssh host cat token`
output works without further cleanup).

Server-side code (the daemon reading its own token to install on
`ServerState`) continues to use `auth_token::read()` directly — that read is *not*
overridable by env var, since the daemon should advertise the token
it actually minted, not whatever the operator put in their shell.

The in-tree `car` CLI uses the same auto-handshake pattern as the
FFI bindings (Parslee-ai/car#211): every CLI subcommand that
opens a WS connection sends `session.auth` as its first frame
when a token is discoverable (env, or the file when the socket is
connected to a loopback peer), and silently skips when neither is.

#### What the FFI bindings do

Both NAPI (`car-runtime` npm) and PyO3 (`car-runtime` PyPI) auto-read
the token via `auth_token::read_for_client(peer)` right after the
WebSocket connects — `$CAR_AUTH_TOKEN` first, the local file path
second and only when the connected peer is loopback — and send
`session.auth` as the first frame transparently. Same-user same-host
FFI consumers just-work after the user opts the daemon in; cross-host
FFI consumers set `$CAR_AUTH_TOKEN` (with `$CAR_DAEMON_URL` pointing
at the remote daemon) and just-work. No code change at the FFI call
site for either shape. When `read_for_client(peer)` returns `Ok(None)`
(no source for that URL — auth disabled on the daemon side, or a
remote daemon with no `$CAR_AUTH_TOKEN`), the
handshake step is skipped entirely.

The release schema can be read before negotiation through
[`server.schema`](websocket-protocol/server.md#serverschema), after `session.auth` when daemon auth is
enabled. A client can therefore check the release's schema digest before using
application methods.

The schema also describes method **params**, not only results:
`rpc.<method>.params` is generated from the Rust type the handler parses, and
`coverage.rpc_params` lists every method as covered, `not_read` (its dispatch
arm passes the handler no params), or uncovered with a reason. Diffing `wire-schema.json` between
releases therefore shows a params change the same way `index.d.ts` shows an FFI
signature change, for every covered method. The approval channel is covered end
to end: the `host.subscribe` snapshot, the `host.event` notification, and the
approval record its `approval.requested` / `approval.resolved` payload carries.
See [`server.schema`](websocket-protocol/server.md#serverschema) for the bucket
definitions.

#### `session.bind_context`

- **Params**: `{ working_dir: string, organization_id?: string, personal?: boolean }`. `working_dir` must be absolute.
- **Returns**: `{ work_context: WorkContext | null, from_default: boolean }`.
- Binds this connection, once, to the work context a new `car do` run works in (proposal §9). The context is resolved by `coder.start`'s rule: an explicit `organization_id` or `personal` (not both), else the repository under `working_dir` (its `[organization] id` or `personal = true`, else its mapped `origin` owner; see `auth.resolve_context`), else the person's default org, else personal. A context that cannot be used refuses and names the fix (`personal: true`, `car do --personal`); nothing falls back to personal silently, and a repository's declared org is a hard constraint. When the membership check is only busy, the refusal ends with the admission error (`original organization admission is rate-limited; retry in <n>s`, or `retry shortly`), including when it names a default org; `car do` then binds again for up to five minutes. Any other refusal ends the start at once.
- Once bound, the connection is a context-bound session:
  - the work-context gate admits only context-aware calls;
  - `infer` runs in the context;
  - its `sync.*` records go to a private per-context store;
  - its memory is a private per-context graph.
- A personal resolution leaves the connection unbound (`work_context: null`).
- Refused:
  - on an agent or inference-consumer connection, whose context comes from its own authentication;
  - on a connection that is already bound;
  - before `session.auth`, since the gate admits a bound session only once it authenticated;
  - on a connection that authenticated with a `memory_namespace`;
  - on a connection whose tenant is a different org.
- The binding belongs to the connection, so a reconnected socket starts unbound. A client must bind every new connection before sending anything else on it, and treat a different `work_context` as an error, never as personal work. The Rust `DaemonClient::with_bound_context` does this for `car do`.

#### `session.consumer.issue`

- **Params**: `{ methods: string[], ttl_secs?: integer }`.
- **Returns**: `{ consumer_id: string, token: string, role: "inference_consumer", parent_agent_id: string, resource_key: string, work_context: WorkContext, methods: string[], issued_at_ms: integer, expires_at_ms: integer }`.
- Requires the currently authenticated supervised coordination socket that owns the parent's inbox, original context, private resource and token generation. The parent scope must permit issuance and the requested inference subset (`infer`, `infer_stream`, `classify`, `models.route`, `infer.cancel`, `infer.deadline`). An agent with no method allowlist is unrestricted and permits both, since a grant never carries more than the parent's own socket may call; an explicit allowlist must name `session.consumer.issue` and each granted method. A consumer call refused because the context's membership could not be confirmed returns code `-32012` and leaves the grant in place; `-32001` means the grant itself ended (revoked, expired, parent rotated). `car do --serve` under a supervisor requests an `infer` grant on its coordination connection, sends its daemon-routed model calls over a consumer socket authenticated with it, and requests a new grant a minute before expiry or after a failed call, revoking the superseded one. TTL defaults to 300 seconds and cannot exceed 900. Caller-supplied context, namespace, agent and role selectors refuse. The credential is daemon-ephemeral and distinct from the coordination token; grant caps refuse rather than evict another organization.

#### `session.consumer.revoke`

- **Params**: `{ consumer_id: string }`.
- **Returns**: `{ consumer_id: string, revoked: bool }`.
- Requires the original parent coordination socket and revocation permission. A consumer cannot revoke, issue or expand credentials. Revocation signals that consumer's sockets and aborts their owned inferences without altering the parent's attachment or another organization.

#### `session.auth`

- **Params**: `{ token: string, agent_id?: string, memory_namespace?: string }` **or**
  `{ host_token: string, memory_namespace?: string }` (host-role handshake, #254) **or** `{ consumer_id: string, token: string }` (auxiliary inference role; no other selectors accepted)
- **Returns**: `{ ok: true, auth_enabled: bool, agent_id?: string, method_allowlist?: string[], memory_namespace?: string, parslee?: ParsleeIdentity }`,
  or `{ ok: true, auth_enabled: true, role: "host", memory_namespace?: string }` for the host-token path
- Every successful non-consumer result also carries `single_principal_mode: "host role unavailable: no host token is installed, so host-management methods refuse; cause: <cause>"` when the daemon has no host token installed — `--no-auth`, a failed host-token write at startup, or an embedder's server state built without one. No session can be the host there, so every host-management method refuses every session, with the same notice in the refusal, except `host.resolve_approval`, which still admits an operator session holding the daemon token (car#3701). Test for the key; the cause text varies. The field is absent when a host token is installed, and never on a consumer result, which is the pinned issuance receipt (car#3404). On such a daemon `session.auth { host_token }` fails with `host auth unavailable: this daemon has no host token; cause: <cause>`.
- Consumer authentication returns the issuance receipt without `token`, plus `ok: true` and `auth_enabled: true`. The role is `inference_consumer`. It pins the original parent/resource/context, binds that private graph and method subset, and never takes an agent attachment or inbox. It cannot change roles or ownership on the same socket. Current parent generation, expiry, revocation and original context authorization are checked before application calls; background validation cancels this socket's running inference after authority loss. Restart requires a separately reissued grant on the original parent socket. A consumer can control only its own negotiated inference IDs.
- **`memory_namespace`** binds this connection to a daemon-owned memory graph
  private to that namespace, persisted at
  `~/.car/memory/memory-namespaces/<encoded-ns>.v2.json` (read from the
  legacy `<encoded-ns>.json` when no `.v2.json` exists yet).
  Omit it and the connection uses the daemon's **shared** graph — see the scope
  table under [memory](websocket-protocol/memory.md#memory) for what that means for a multi-project host.
  Accepted on ordinary agent and host auth paths; consumer auth derives the original resource and refuses this selector. **FFI hosts
  set `CAR_MEMORY_NAMESPACE`** instead of composing the frame themselves — the
  shared daemon transport that every binding proxies through owns this
  handshake, so the environment variable is the only route from NAPI/PyO3
  (car-releases#80). Same configuration shape as `CAR_DAEMON_URL` and
  `CAR_AUTH_TOKEN`. The filename is a lowercase percent-encoding of the
  namespace's UTF-8 bytes — `a`-`z`, `0`-`9`, `-`, `_` and `.` pass through and
  every other byte (including `%` and every uppercase letter, since APFS is
  case-insensitive) becomes `%` plus two lowercase hex digits — so path
  separators and `..` cannot escape the memory base and two namespaces can
  never share a snapshot file (#891). It is a separate axis from `agent_id`; when both are
  given the namespace determines the memory scope and the agent binding still
  governs identity. (Parslee-ai/car-releases#79.)
- **Errors**: `-32001` ("auth required" — not actually used by
  this method itself, but produced by the dispatcher gate when
  another method is called on an unauthenticated session) or a
  generic `-32603` "auth failed: token mismatch" when the
  supplied token is wrong. Wrong-token responses leave the
  session unauthenticated; the next non-auth call closes the
  connection.
- When `auth_token` is unset on the daemon (auth disabled), the
  method accepts any token and returns `{ ok: true,
  auth_enabled: false }` — keeps the FFI proxy's
  always-handshake path uniform.
- Comparison is constant-time (length-checked).
- **Lifecycle-agent identity binding (#169)**: when `agent_id` is
  supplied, the daemon validates the supplied `token` against the
  per-agent token the supervisor minted at upsert (NOT the
  daemon-wide auth token), and binds the WS connection to that
  agent identity. A later primary connection with the same valid credential
  replaces a stale primary attachment, so supervisor respawns recover even if
  the old socket has not closed yet; only the connection that still owns the
  attachment removes the agent's chats when it disconnects. A second socket for
  the same agent's inference authenticates as a scoped consumer
  (`{ consumer_id, token }`, see `session.consumer.issue`) and never takes the
  attachment. The legacy unbound-token path remains valid for browser/host/CLI
  clients — `agent_id` is optional. Lifecycle-agent SDKs read
  `CAR_AGENT_ID` and `CAR_AGENT_TOKEN` from the env the supervisor
  set on spawn (#172). The supervisor withholds the daemon-wide `CAR_AUTH_TOKEN`
  (and `CAR_AUTH_TOKEN_FILE` / `CAR_HOST_TOKEN`) from an agent whose registration carries
  `method_allowlist` or a work context, and from every agent on Linux; the allowlist scopes the
  agent credential, but on the Mac it does not confine a same-user process (the token file is
  readable; workers and orchestrators, which the Mac walls, are the exception) and on Linux the sandbox makes it a wall (#3008). When that registration carries `method_allowlist`, the
  successful response echoes the canonical list and the daemon checks every
  later request or notification before any method handler runs. `session.auth`
  and `server.handshake` are implicit transport-establishment calls. A method
  outside the list returns `-32601` with the named
  `agent_method_not_allowed` error; an out-of-scope notification is dropped.
  For a collaboration method (one a coding session is enrolled with by default) the
  message goes on to say that the session lacks permission for it, that a CAR
  update does not add a method to a running session, and to ask the session's
  owner to confirm the method is allowed before starting a new session. The
  daemon never widens a stored allowlist at login (car#5353, car#6604).
  The scope only removes access — it never grants host, owner, or other
  authority that the method's normal handler requires. An absent allowlist
  preserves the historical unrestricted token; an empty list permits only the
  two implicit transport-establishment calls.
- **Host-management role (#254)**: when `host_token` is supplied,
  the daemon validates it against the per-launch **host token** — a
  credential *distinct* from the daemon `token` and from per-agent
  tokens. On match the connection is both authenticated and granted
  the host role (`role: "host"` in the response), which
  `authorize_run_access` requires for cross-agent run-trace reads
  (`runs.list` / `runs.get_trace` / `runs.subscribe`). The host token
  is readable only from the `0600` `host-token` file (sibling of the
  auth-token file); no HTTP route serves it or the daemon token, so a
  different local user — or a generic client holding only the daemon
  token — cannot self-elevate to host. Merely
  calling `host.subscribe` no longer grants this access. CarHost reads
  the file and presents it on connect.
- **Persistent per-agent memgine (#170)**: a successful
  `agent_id` bind also attaches the connection to a daemon-owned
  persistent memgine keyed on the id, lazy-loaded from
  `~/.car/memory/agents/<id>.v2.json` (or the legacy `<id>.json` an older
  daemon wrote) on first attach and retained
  across daemon restart. `memory.add_fact`, `memory.query`,
  `memory.fact_count`, and `memory.consolidate` route through the
  bound engine; bound writes persist to disk synchronously.
  Connections without an `agent_id` (or `memory_namespace`) use the
  daemon's shared graph, which the MCP endpoint also serves and the daemon
  saves to `~/.car/memory/daemon-shared.json` after each memory or skill
  write (car#3225).

#### `parslee.auth`

- **Auth**: requires a successful local `session.auth` first.
- **Params**: none.
- **Returns**:
  `{ authenticated: true, token_type: "Bearer", access_token: string,
  authorization_header: string, identity: ParsleeIdentity }`.
- **Errors**: generic `-32603` with
  `"Parslee account not authenticated; run `car auth login`"` when
  the user has not connected a Parslee account, or Parslee refused the
  stored session (HTTP 401) and renewing its token needs sign-in. A refused
  token is renewed once first, so a token that had merely expired loads. When
  Parslee is rate-limited, failing or unreachable, the error is that failure
  (for example `"fetch Parslee session: HTTP 503 …"`), not the sign-in
  message — including when Parslee refused the token and the token service
  could not renew it, which reads `"Parslee session token could not be
  renewed: … You are still signed in — retry shortly."`. When
  Parslee answers 403 — the session is valid and the account lacks access —
  the error says access was denied, because signing in again does not change
  that.
- Purpose: lets managed agents use CAR as the bridge from local
  daemon auth (`CAR_AUTH_TOKEN`) to the user's Parslee backend
  auth without injecting the Parslee bearer token into every child
  process environment.

#### `parslee.inference_usage`

- **Params**: `{}` for balance, or `{ reservation: { call_id, context: { api_base, account_id, organization_id } } }` to look up a call with its original account and organization. Pass `{ reservation: { call_id, principal } }` to use the authority CAR recorded before dispatch. The two input forms are mutually exclusive.
- **Auth**: requires host-management authority. Balance reads use the operator's active Parslee organization. Reservation reads require credentials for the original account and organization.
- **Returns**: `{ state: "observed", scope: "active_organization_token_pool", organization_id, token_balance, available_inference_tokens?, reserved_inference_tokens?, cumulative_tokens_granted?, cumulative_tokens_consumed?, auto_refill_enabled?, observed_at, refresh_after_secs, pool_updated_at?, overage_estimate_usd? }` or `{ state: "unavailable", reason }`. Times are Unix seconds. The provider balance and cumulative counters describe the organization pool, which can include activity outside CAR. When the provider supplies reservation capacity, CAR checks that available tokens equal the nonnegative balance after committed reservations and uses that figure for shared admission. The optional overage figure is a rate-plan estimate. The result carries the validated active `organization_id` and no account identifier, credential, or raw provider response. Read this only when checking provider usage.
- Reservation lookup reads the provider receipt without dispatch. It returns `{ state: "settled", debited_tokens }`, `reserved`, `running`, `released`, `expired`, `unknown`, or `{ state: "unavailable", reason }`; `reason: "lookup_not_found"` means the gateway answered 404, so it has no such lookup or no such record. Unknown and unavailable results do not establish that the original call was never admitted. The daemon refuses a mismatched account or organization and does not switch to the active account.
- With `principal`, a call CAR already has an outcome for is answered from the local spend state without asking the gateway: `{ state: "settled_usd", charge_micros }` (millionths of a US dollar), `{ state: "settled", debited_tokens }`, `no_debit`, `not_dispatched`, `released` or `expired`. A record CAR stopped looking up returns `{ state: "unverified", lookup }` when this read confirms nothing either; `lookup` is what this read answered. The call may have been billed.
- A settlement receipt on the reply clears the pending record at once. A record whose spend-ledger row already holds one is cleared before any lookup. CAR looks up the rest in bounded batches using each call's original authority, backing off up to 64 minutes. After six answers of 404 or `unknown` it stops and keeps the record as unverified, with a warning in the daemon log. Network failures, 5xx and refused sign-ins keep retrying. A lookup never submits inference or creates a replacement reservation.
- **CLI**: `car spend --all --capacity` for balance and `car parslee reservation <call-id> --api-base <url> --account <id> --organization <id>` for readback. Use `car parslee reservation <call-id> --principal <spend-key>` for a reservation with a recorded authority.

#### `parslee.capabilities`

- **Auth**: requires a successful local `session.auth` first; uses the
  signed-in Parslee account's bearer (no params).
- **Params**: none.
- **Returns** (authenticated):
  ```json
  {
    "authenticated": true,
    "identity": { "account_id": "...", "email": "...", "display_name": "...",
                  "active_organization": "...", "organization_name": "..." },
    "entitlements": {
      "organization_id": "...",
      "enabled_products": ["studio", "aie", "..."],
      "products": [ { "product_id": "studio", "enabled": true,
                      "tier": "Standard", "quotas": { } } ]
    },
    "entitlements_error": null,
    "studio": { "host": "https://studio.parslee.ai", "reachable": true,
                "bearer_accepted": true, "probe_status": 200, "note": "..." }
  }
  ```
- **Returns** (not signed in, Parslee refused the stored session and renewing
  its token needs sign-in, or the local credential store could not be read):
  `{ authenticated: false, hint: string, error?: string }`. `error` appears only when the local credential store could
  not be read, and carries that reason.
- **Errors**: generic `-32603` carrying the underlying failure when Parslee
  answered the session check with a rate limit or a server error, answered with
  something that is not a session answer, or could not be reached; when it
  refused the stored token and renewing it was temporarily unavailable (the
  token service was rate-limited, failing or unreachable, or a renewal had
  just failed); or when it answered 403, meaning the account is signed in and lacks access. None of
  these is a missing sign-in, so none is reported as `authenticated: false`.
- Read-only discovery: resolves the Parslee bearer, reads the account
  identity, fetches the active org's product entitlements from m365
  (`/api/v1/orgs/{orgId}/entitlements`), and probes Studio with the bearer
  (authed `…/studio/quota/me` when an org is known, else `/health`) to confirm
  the platform is reachable and accepts the token. `entitlements` is `null`
  with a populated `entitlements_error` when that fetch fails (e.g. no active
  org, or insufficient role) — the call still returns identity + Studio status.
  `studio.bearer_accepted` is `false` if Studio rejected the bearer (the
  token → Studio → m365 chain is broken), `null` if it couldn't be probed.
  Override hosts with `PARSLEE_API_BASE` / `PARSLEE_STUDIO_BASE`.
- It is the foundation other Parslee capability tools gate on (check
  `enabled_products` before offering a creative/document action).

#### `parslee.m365.generate_document`

- **Auth**: requires a successful local `session.auth`; uses the signed-in
  Parslee account's bearer.
- **Gated on**: the `aie` entitlement (M365 AI Employees — the core platform
  that owns document generation). Override the gating product with
  `PARSLEE_M365_DOC_PRODUCT`.
- **Params**:
  `{ content_brief: string (20–2000 chars), output_file_path: string
  (e.g. "Generated/report.docx"), document_type?: string
  (Report|Proposal|Memo|Letter|Contract|ExecutiveSummary|MeetingMinutes|ProjectPlan,
  default "Report"), title?: string, author?: string }`.
- **Returns**:
  `{ ok: true, file_id, file_name, web_url, size, generated_title,
  section_count, generation_time_ms, document_type, output_file_path }`.
- **Errors** (generic `-32603`): not signed in; no active organization; the
  `aie` product not enabled for the org (the message lists the enabled
  products); brief too short/long or missing output path; the Parslee
  session-check failure (rate limit / outage); or the upstream m365 HTTP error.
- Generates the document content with AI, builds a `.docx`, and uploads it to
  the user's connected drive (OneDrive / Google Drive — provider chosen by org
  config) at `output_file_path`. Synchronous: returns once the file is saved.
  Calls m365 `POST /api/v1/orgs/{orgId}/documents/word/generate`.

#### `parslee.org.create`

- **Auth**: operator-only (`refuse_for_bound_agent`; supervised agents are refused because creating an organization requires explicit person consent to Parslee's Terms of Service and Privacy Policy).
- **Params**: `{ name: string, accepted_terms: boolean, confirmed_different_organization?: boolean, account_id?: string }`.
- **Returns**: `{ organization_id, name, status, tenant_id?, recovered, reactivation_pending, message?, snapshot_refreshed }`.
- Creates an organization via Parslee Core `POST /api/v1/organizations`, refreshes the stored account session and publishes an updated `auth.snapshot` without implicitly changing the default work context. `accepted_terms` must be `true`.

#### `parslee.org.settings.get`

- **Auth**: operator or bound work-context session (adopts pinned `WorkContext`; bound sessions cannot pass `account_id`, `org_id`, `organization_id`, or `api_base`).
- **Params**: `{ account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, telemetry: { policy, updated_at, participation? }, knowledge: { knowledge_auto_approval_enabled, knowledge_sharing_disabled, default_transcript_sharing_scope } }`.
- Reads the organization's telemetry policy (and participation summary when available) plus knowledge/transcript sharing defaults from Parslee Core.

#### `parslee.org.settings.update`

- **Auth**: operator or bound work-context session; bound agents require explicit owner approval bound to the exact write and actor, and Core enforces `Admin` or `Owner` role.
- **Params**: `{ telemetry_policy?: string | null, clear_telemetry_policy?: boolean, knowledge_auto_approval_enabled?: boolean, knowledge_sharing_disabled?: boolean, default_transcript_sharing_scope?: string, account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, telemetry, knowledge, receipt: { operation, actor_account_id, actor_agent_id, organization_id, updated_fields, approval_granted } }`.
- Updates telemetry policy (`off | structure | conversation | repository | null`) and/or knowledge settings (`knowledge_auto_approval_enabled`, `knowledge_sharing_disabled`, `default_transcript_sharing_scope`) via Parslee Core.
- Core stores the telemetry policy and the knowledge settings in separate writes, telemetry first. When the first is stored and the second fails, the error names `settings_partially_saved` and says which part was saved. When every write was stored and only the read back failed, it names `settings_saved_not_read`. Read `parslee.org.settings.get` before retrying either.

#### `parslee.org.members.list`

- **Auth**: operator or bound work-context session (bound sessions are pinned to their original organization).
- **Params**: `{ account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, count, members: [{ membership_id, account_id, organization_id, display_name?, email?, role, status, created_at?, updated_at? }] }`.
- Lists human organization members from Parslee Core `GET /api/v1/orgs/{orgId}/memberships`. `role` is `"Unknown"` when Core names none.

#### `parslee.org.members.set_role`

- **Auth**: operator or bound work-context session; bound agents require explicit owner approval, and Core enforces `Admin` or `Owner` role and the last-owner guard. A bound agent is refused when the member is an Owner or Core names no role for them.
- **Params**: `{ membership_id: string, role: "Viewer" | "Member" | "Admin" | "Owner", account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, member, receipt: { operation, actor_account_id, actor_agent_id, organization_id, membership_id, role, approval_granted } }`.

#### `parslee.org.members.remove`

- **Auth**: operator or bound work-context session; bound agents require explicit owner approval, and Core enforces `Admin` or `Owner` role and the last-owner guard. A bound agent is refused when the member is an Owner or Core names no role for them.
- **Params**: `{ membership_id: string, account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, removed: true, membership_id, receipt: { operation, actor_account_id, actor_agent_id, organization_id, membership_id, approval_granted } }`.

#### `parslee.org.invitations.list`

- **Auth**: operator or bound work-context session; Core enforces `MembersCanInvite` (Admins/Owners see all organization invitations; Members see their own when permitted).
- **Params**: `{ account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, count, invitations: [{ id, organization_id, email, role, status, expires_at?, created_at?, updated_at?, created_by_account_id?, accepted_by_account_id?, accepted_at? }] }`. `role` is `"Unknown"` when Core names none.

#### `parslee.org.invitations.create`

- **Auth**: operator or bound work-context session; bound agents require explicit owner approval, and Core enforces role hierarchy and domain allowlist policies.
- **Params**: `{ email: string, role?: "Viewer" | "Member" | "Admin" | "Owner", expires_at?: string, account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, invitation, receipt: { operation, actor_account_id, actor_agent_id, organization_id, invitation_id, email, role, approval_granted } }`.
- Strips raw acceptance tokens from returned invitation payloads and receipts.
- The invitation Core reports must match the requested organization, email (ignoring case and surrounding spaces) and role. Otherwise, or when Core names no role, the call fails with `invitation_mismatch`. The invitation exists in that case, so read `parslee.org.invitations.list` before retrying.

#### `parslee.org.invitations.resend`

- **Auth**: operator or bound work-context session; bound agents require explicit owner approval. A bound agent is refused when the invitation is for an Owner or Core names no role for it.
- **Params**: `{ invitation_id: string, account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, invitation, receipt: { operation, actor_account_id, actor_agent_id, organization_id, invitation_id, approval_granted } }`.

#### `parslee.org.invitations.revoke`

- **Auth**: operator or bound work-context session; bound agents require explicit owner approval.
- **Params**: `{ invitation_id: string, account_id?: string, org_id?: string }`.
- **Returns**: `{ organization_id, account_id, invitation, receipt: { operation, actor_account_id, actor_agent_id, organization_id, invitation_id, approval_granted } }`.

#### `parslee.org.invitations.pending`

- **Auth**: operator-only (`refuse_for_bound_agent`; account-scoped so signed-in accounts with zero organizations can list pending invitations).
- **Params**: `{ account_id?: string, include_dismissed?: boolean }`.
- **Returns**: `{ account_id, email?, api_base, count, dismissed_count, invitations: [{ id, organization_id, organization_name, role, expires_at?, created_at?, dismissed_locally }] }`.
- Calls Parslee Core `GET /api/v1/accounts/me/invitations` and strips raw acceptance tokens before returning. `organization_name` is `null` unless supplied by Core.

#### `parslee.org.invitations.accept`

- **Auth**: operator-only (`refuse_for_bound_agent`; accepting an organization invitation requires explicit person action).
- **Params**: `{ invitation_id: string, account_id?: string }`.
- **Returns**: `{ account_id, organization_id, membership_id, invitation_id, role, active_organization_preserved: true, refresh_needed: boolean, refresh_error?: string }`.
- Re-fetches `GET /api/v1/accounts/me/invitations` inside the daemon to resolve the token without exposing it to callers (`invitation_unavailable` on refetch miss), posts `POST /api/v1/invitations/accept` (mapping confirmed Core codes `wrong_account`, `invitation_predates_removal`, `admin_required_for_removed_member`, `invitation_not_found`, `invitation_consumed`, `invitation_state_changed`, `invitation_expired`, `invitation_no_longer_active`), clears any local dismissal, and refreshes held memberships while preserving the active organization selection. If refresh fails after `200`, returns `refresh_needed: true` and `role: null` without re-posting.

#### `parslee.org.invitations.dismiss`

- **Auth**: operator-only (`refuse_for_bound_agent`; local-only device state).
- **Params**: `{ invitation_id: string, account_id?: string, restore?: boolean }`.
- **Returns**: `{ account_id, invitation_id, dismissed_locally: boolean, server_revoked: false, note: string }`.
- Hides or restores a pending invitation on this device only (stored under `CAR_HOME`); never revokes or declines the invitation on Parslee.

---

## Method reference

437 methods across 77 namespaces. Each section below documents params, returns, and notable
behavior. This section is long — for a compact map of every method with deep links into it, read
[websocket-protocol-index.md](websocket-protocol-index.md) first and follow only the links you need.

<!-- These counts are derived, not hand-maintained: `bash scripts/gen-ws-namespace-index.sh`
     reports them and fails on coverage gaps. The previous figure here ("73+ methods across 23
     namespaces") had drifted to ~5.6x wrong on namespaces while sitting live on the public
     site, because nobody rereads 5000 lines to notice a stale summary. Re-run the generator
     rather than editing these numbers by hand. -->

- [accounts](websocket-protocol/accounts.md#accounts) <!-- ws-protocol:include -->
- [assistant](websocket-protocol/assistant.md#assistant) <!-- ws-protocol:include -->
- [browser](websocket-protocol/browser.md#browser) <!-- ws-protocol:include -->
- [calendar](websocket-protocol/calendar.md#calendar) <!-- ws-protocol:include -->
- [concierge](websocket-protocol/concierge.md#concierge) <!-- ws-protocol:include -->
- [connectors](websocket-protocol/connectors.md#connectors) <!-- ws-protocol:include -->
- [contacts](websocket-protocol/contacts.md#contacts) <!-- ws-protocol:include -->
- [health](websocket-protocol/health.md#health) <!-- ws-protocol:include -->
- [feedback](websocket-protocol/feedback.md#feedback) <!-- ws-protocol:include -->
- [telemetry](websocket-protocol/telemetry.md#telemetry) <!-- ws-protocol:include -->
- [host](websocket-protocol/host.md#host) <!-- ws-protocol:include -->
- [harness](websocket-protocol/harness.md#harness) <!-- ws-protocol:include -->
- [sessions](websocket-protocol/sessions.md#sessions) <!-- ws-protocol:include -->
- [a2ui](websocket-protocol/a2ui.md#a2ui) <!-- ws-protocol:include -->
- [audit](websocket-protocol/audit.md#audit) <!-- ws-protocol:include -->
- [a2a (in-core dispatcher — releases#28)](websocket-protocol/a2a.md#a2a-in-core-dispatcher--releases28) <!-- ws-protocol:include -->
- [mail](websocket-protocol/mail.md#mail) <!-- ws-protocol:include -->
- [messages](websocket-protocol/messages.md#messages) <!-- ws-protocol:include -->
- [messaging](websocket-protocol/messaging.md#messaging) <!-- ws-protocol:include -->
- [conversation](websocket-protocol/conversation.md#conversation) <!-- ws-protocol:include -->
- [notes](websocket-protocol/notes.md#notes) <!-- ws-protocol:include -->
- [reminders](websocket-protocol/reminders.md#reminders) <!-- ws-protocol:include -->
- [photos](websocket-protocol/photos.md#photos) <!-- ws-protocol:include -->
- [bookmarks](websocket-protocol/bookmarks.md#bookmarks) <!-- ws-protocol:include -->
- [files](websocket-protocol/files.md#files) <!-- ws-protocol:include -->
- [keychain](websocket-protocol/keychain.md#keychain) <!-- ws-protocol:include -->
- [meeting](websocket-protocol/meeting.md#meeting) <!-- ws-protocol:include -->
- [registry](websocket-protocol/registry.md#registry) <!-- ws-protocol:include -->
- [supervision](websocket-protocol/supervision.md#supervision) <!-- ws-protocol:include -->
- [admission](websocket-protocol/admission.md#admission) <!-- ws-protocol:include -->
- [a2a](websocket-protocol/a2a.md#a2a) <!-- ws-protocol:include -->
- [automation](websocket-protocol/automation.md#automation) <!-- ws-protocol:include -->
- [notifications](websocket-protocol/notifications.md#notifications) <!-- ws-protocol:include -->
- [vision](websocket-protocol/vision.md#vision) <!-- ws-protocol:include -->
- [memory](websocket-protocol/memory.md#memory) <!-- ws-protocol:include -->
- [models](websocket-protocol/models.md#models) <!-- ws-protocol:include -->
- [openai_codex](websocket-protocol/openai-codex.md#openai_codex) <!-- ws-protocol:include -->
- [multi](websocket-protocol/multi.md#multi) <!-- ws-protocol:include -->
- [permissions](websocket-protocol/permissions.md#permissions) <!-- ws-protocol:include -->
- [proposal](websocket-protocol/proposal.md#proposal) <!-- ws-protocol:include -->
- [policy](websocket-protocol/policy.md#policy) <!-- ws-protocol:include -->
- [scheduler](websocket-protocol/scheduler.md#scheduler) <!-- ws-protocol:include -->
- [secret](websocket-protocol/secret.md#secret) <!-- ws-protocol:include -->
- [server](websocket-protocol/server.md#server) <!-- ws-protocol:include -->
- [session](websocket-protocol/session.md#session) <!-- ws-protocol:include -->
- [ui](websocket-protocol/ui.md#ui) <!-- ws-protocol:include -->
- [skill](websocket-protocol/skill.md#skill) <!-- ws-protocol:include -->
- [skills](websocket-protocol/skills.md#skills) <!-- ws-protocol:include -->
- [state](websocket-protocol/state.md#state) <!-- ws-protocol:include -->
- [inference (additional)](websocket-protocol/inference.md#inference-additional) <!-- ws-protocol:include -->
- [outcomes](websocket-protocol/outcomes.md#outcomes) <!-- ws-protocol:include -->
- [memory (additional)](websocket-protocol/memory.md#memory-additional) <!-- ws-protocol:include -->
- [cascade](websocket-protocol/cascade.md#cascade) <!-- ws-protocol:include -->
- [ledger](websocket-protocol/ledger.md#ledger) <!-- ws-protocol:include -->
- [sync](websocket-protocol/sync.md#sync) <!-- ws-protocol:include -->
- [lease](websocket-protocol/lease.md#lease) <!-- ws-protocol:include -->
- [skills (additional)](websocket-protocol/skills.md#skills-additional) <!-- ws-protocol:include -->
- [events / replan](websocket-protocol/events.md#events--replan) <!-- ws-protocol:include -->
- [`heal.*` — the self-healing repair loop](websocket-protocol/heal.md#heal--the-self-healing-repair-loop) <!-- ws-protocol:include -->
- [runs](websocket-protocol/runs.md#runs) <!-- ws-protocol:include -->
- [tools](websocket-protocol/tools.md#tools) <!-- ws-protocol:include -->
- [agents](websocket-protocol/agents.md#agents) <!-- ws-protocol:include -->
- [workers](websocket-protocol/workers.md#workers) <!-- ws-protocol:include -->
- [spend](websocket-protocol/spend.md#spend) <!-- ws-protocol:include -->
- [credentials](websocket-protocol/credentials.md#credentials) <!-- ws-protocol:include -->
- [assistants](websocket-protocol/assistants.md#assistants) <!-- ws-protocol:include -->
- [foreman](websocket-protocol/foreman.md#foreman) <!-- ws-protocol:include -->
- [multiplayer](websocket-protocol/multiplayer.md#multiplayer) <!-- ws-protocol:include -->
- [fleet](websocket-protocol/fleet.md#fleet) <!-- ws-protocol:include -->
- [machine](websocket-protocol/machine.md#machine) <!-- ws-protocol:include -->
- [channels](websocket-protocol/channels.md#channels) <!-- ws-protocol:include -->
- [intake](websocket-protocol/intake.md#intake) <!-- ws-protocol:include -->
- [scout](websocket-protocol/scout.md#scout) <!-- ws-protocol:include -->
- [lifecycle](websocket-protocol/lifecycle.md#lifecycle) <!-- ws-protocol:include -->
- [coder](websocket-protocol/coder.md#coder) <!-- ws-protocol:include -->
- [declagents](websocket-protocol/declagents.md#declagents) <!-- ws-protocol:include -->
- [voice](websocket-protocol/voice.md#voice) <!-- ws-protocol:include -->
- [inference](websocket-protocol/inference.md#inference) <!-- ws-protocol:include -->
- [workflow](websocket-protocol/workflow.md#workflow) <!-- ws-protocol:include -->
- [Top-level (no namespace)](websocket-protocol/top-level.md#top-level-no-namespace) <!-- ws-protocol:include -->
- [beads](websocket-protocol/beads.md#beads) <!-- ws-protocol:include -->
- [brief](websocket-protocol/brief.md#brief) <!-- ws-protocol:include -->
- [lattice](websocket-protocol/lattice.md#lattice) <!-- ws-protocol:include -->
- [board](websocket-protocol/board.md#board) <!-- ws-protocol:include -->
- [collab](websocket-protocol/collab.md#collab) <!-- ws-protocol:include -->
- [Explicit room purpose](websocket-protocol/collab.md#explicit-room-purpose) <!-- ws-protocol:include -->
## Notification methods (server → client)

These arrive as JSON-RPC notifications (no `id`). The client doesn't respond to them.

- [`host.event`](websocket-protocol/host.md#hostevent) <!-- ws-protocol:include -->
- [`voice.event`](websocket-protocol/voice.md#voiceevent) <!-- ws-protocol:include -->
- [`coder.event`](websocket-protocol/coder.md#coderevent) <!-- ws-protocol:include -->
- [`coder.session_changed`](websocket-protocol/coder.md#codersession_changed) <!-- ws-protocol:include -->
- [`coder.discuss.event`](websocket-protocol/coder.md#coderdiscussevent) <!-- ws-protocol:include -->
## CAR binary frame protocol

For high-rate audio exchange (PCM ingest, TTS chunk delivery), CAR transports payloads as **WebSocket binary frames** alongside the JSON-RPC text channel. This avoids the ~33% base64 overhead and the JSON encode/decode cost on the hot path.

### Header

26-byte fixed header. All multi-byte fields little-endian.

```
  offset  size  field
  0       1     type tag
                  0x01 = inbound PCM (client → server)
                  0x02 = outbound TTS audio chunk (server → client)
                  0x03 = outbound TTS final marker (server → client)
                  0x04 = outbound TTS error (server → client)
  1       16    session/stream UUID (raw bytes; the JSON-RPC
                `session_id` / `stream_id` MUST be the 32-char
                lowercase hex form of these bytes with no dashes)
  17      8     seq (u64 LE) — monotonic within a session/stream
  25      1     format byte (type 0x02 only):
                  0x00 = raw 16-bit signed LE PCM
                  0x01 = MP3
                  0x02 = WAV
                Ignored / zero for other types.
  26+     N     payload bytes
```

### Inbound (client → server)

Type `0x01`. Payload is 16-bit signed LE PCM at the sample rate / channel count declared in the matching `voice.transcribe_stream.start` call (where `audio_source.kind = "pcm_push"`). The `session_id` declared in that call MUST be the lowercase hex form of the UUID bytes used in subsequent binary frames.

This is equivalent to calling `voice.transcribe_stream.push` with base64 in JSON, but cheaper: ~25-byte overhead vs. ~33% expansion plus JSON parse.

### Outbound (server → client)

Type `0x02` carries audio chunks for an in-flight `voice.tts_stream.start` call where `options.binary_frames = true`. Type `0x03` marks the end of the stream (zero-length payload). Type `0x04` carries a UTF-8 error message as payload (no length prefix; the whole payload is the message).

When `binary_frames = true`, no JSON `tts_chunk` events are emitted — the bot reads `seq` and `format` from the header and decodes payload bytes per `format`.

### Reference implementation

`car-rs/crates/car-ffi-common/src/voice.rs::binary` exposes `parse_frame` / `build_frame` and the `FRAME_TYPE_*` / `FORMAT_*` constants. Test vectors live in the same module's `mod tests`.

### `tools.execute` (callback)
Sent when the runtime needs the client to execute a registered tool. The client responds with a JSON-RPC response carrying the same `id`:
```json
// server → client (request)
{ "jsonrpc": "2.0", "method": "tools.execute", "params": { "tool": "shell", "params": {"command": "ls"} }, "id": 17 }

// client → server (success response)
{ "jsonrpc": "2.0", "result": { "stdout": "...", "stderr": "" }, "id": 17 }

// client → server (typed terminal error response)
{ "jsonrpc": "2.0", "error": { "code": -32000, "message": "receipt journal unavailable", "data": { "terminal": true } }, "id": 17 }
```

The optional `error.data.terminal` boolean defaults to false. Only the NAPI or
PyO3 `TerminalToolError` (or an explicit raw-WS field) opts in; message text is
never classified.

### `multi.run_agent` (callback)
Same pattern as `tools.execute`, but for delegating per-agent inference during `multi.*` and `workflow.run` operations.

---

## Error codes

| Code | Meaning |
|------|---------|
| `-32600` | Invalid Request (malformed JSON-RPC) |
| `-32601` | Method not found |
| `-32602` | Invalid params |
| `-32603` | Internal error (most runtime errors land here) |
| `-32001` | Transport auth required; send `session.auth` first (connection closes) |
| `-32003` | Refused: an approval denied or timed out, or a refusal whose `error.data.reason` names why, such as every refusal of a supervised agent (below) |
| `-32004` | Handler deadline or coder session-liveness response bound exceeded. The operation may have committed, so consult the method's authoritative read before retrying. Coder liveness errors name the session id, already-terminal state, and recorded failure reason; `coder.get` is the authoritative coder read. `proposal.submit` derives its deadline from submitted action budgets rather than a flat cap |
| `-32005` | Protocol handshake required; `host.subscribe` / `auth.*` did not dispatch |
| `-32006` | Protocol version missing, malformed, or incompatible |
| `-32007` | Content refused — something in front of the model (a managed gateway's content filter, a provider's moderation layer) declined the request's content. Not a fault: record it as a policy refusal and do not retry. Message is prefixed `content refused:` |
| `-32008` | Protocol capability mismatch — a mandatory handshake capability is unsupported, or a capability-gated method was called without negotiating it. Message is prefixed `protocol capability mismatch:` |
| `-32013` | Worker start refused — `workers.start`, or any path that would run a worker, refused by one of its checks. `error.data.reason` names which; see [workers](websocket-protocol/workers.md#workers) |
| `-32014` | Worker limit reached — a cap of the worker's orchestrator; `error.data.cap` names it |
| `-32015` | Label state — the worker's label is being deleted (`label_deleting`) or already ended (`label_ended`) |
| `-32017` | Credential request refused — a `credentials.*` request refused; `error.data.reason` names why. See [credentials](websocket-protocol/credentials.md#credentials) |
| `-32018` | Model call refused on spend — a capped agent's model call made through CAR was refused before anything was sent: `error.data.reason` is `budget_reached` (message `budget reached until <time>`, with `data.cap`, `spent_usd`, `resets_at`, `zone`), `price_unknown` (a pinned model the price list cannot price), `unpriced_call_in_flight` (a second call to a model its provider prices only when the call ends, while the first is running) or `spend_unrecordable` (the meter could not write the ledger). The agent keeps running; nothing was spent. See [spend](websocket-protocol/spend.md#spend) |
| `-32019` | Outcome report not recorded — `outcomes.resolve_pending` reports that matched no pending trace (`trace_not_pending`, with `data.recorded` and `data.dropped`), or an `outcomes.record_external_grade` refusal; `error.data.reason` names why. See [outcomes](websocket-protocol/outcomes.md#outcomes) |
| `-32020` | A call on a person's Lattice node refused — `lattice.requests`, `lattice.respond`, `lattice.human.status`, a delegate's forward with `agents.message { on_behalf_of }`, or an `agents.upsert` changing `delegate_for` from anything but the host client. `error.data.reason` is `processing_notice_pending` (with `data.connection`), `consent_is_host_only`, `approval_is_host_only`, `not_a_delegate`, `not_delegate_for_human`, `self_answer`, `forward_not_found` or `forward_not_a_question`. See [lattice](websocket-protocol/lattice.md#lattice) |
| `-32022` | CAR has just started and is still loading, so a request was refused after 4 seconds, before any of it was done: nothing was sent or changed, and what the caller supplied (a join code, for example) is still good. `error.data.reason` is `still_starting`. Ask again in a few seconds. Two things can still be loading. **The login's synced data:** a change that needs it is refused on a connection with the host credential (CarHost, and `car` commands that sign in with it); every other connection waits until the data is loaded. The 4 seconds count from the request, and include waiting for another task that is using the loaded data. The methods are `sync.approve_join`, `sync.enable_remote`, `sync.remove_device`, `sync.chat_model.set`, `harness.prefs.set`, `assistant.identity.set`, `connectors.share_setup`, `secret.put` and `secret.delete` for a provider key, `messaging.config.set` when it changes who may message, `fleet.worker.set` with `build_jobs`, `declagents.set_enabled`, `.revert`, `.set_schedule`, `.set_naming_rule`, `.pause` and `.remove`, `agents.message` to any address, also a session on this computer (such a connection works for no organization), and for something on another computer also `fleet.session.control`, `host.resolve_approval`, `agents.message.approve`, `lattice.respond`, `lattice.knock` and `lifecycle.migrate.package`. **The port for other computers:** `lattice.connect.invite`, `lattice.connect.accept`, `lattice.knock`, `lattice.knock.accept` and `lifecycle.*` for a unit on another computer are refused on every connection |

A refusal can carry `error.data` with a stable `reason` that code can match; the `-32003` refusals of the worker gate do (`error.data.reason`, for example `not_on_worker_list`), and so do those of an outside credential's session (`not_on_credential_list`, `credential_session_bound`) `session.auth`'s refusal of an outside credential on this port (`outside_credential_on_private_port`), and its refusal of an agent whose registration changed while it authenticated (`registration_changed`). So do the host approval refusals: `host.resolve_approval` answers `already_resolved` or `owner_not_connected`, and `host.dismiss_approval` answers `approval_pending`, `not_your_approval`, `lattice_mirror` or `unknown_approval` (see [host](websocket-protocol/host.md#host)). A public-door socket CAR closes itself carries close code `4001` (credential revoked), `4002` (expired), `4003` (label ended, reserved) or `4004` (daemon shutting down); see [credentials](websocket-protocol/credentials.md#credentials). When the daemon stops (SIGTERM, SIGINT, or its parent exiting), every other connection receives close code `1001` with reason `CAR daemon shutting down`. Connections that are not bound to a running supervised agent get it first, before the daemon stops its agents and saves memory, so a daemon killed at its host's stop deadline has already said why it went away. A connection bound to a running supervised agent keeps working while that agent stops. It gets the same close once the agents have stopped, but only if the daemon is still running then: a daemon killed while its agents are stopping, for example at its host's stop deadline, ends that connection without a close frame.

**Refusals of a supervised agent (car#14490).** When the daemon refuses a connection because it is bound to a supervised agent, the error is `-32003` with `error.data.reason` set to one of: `operator_required` (the method is only for the operator's own client: every `operator_only` method, and the agent refusals of `agents.register_basics`, `session.bindSandbox`, `a2a.peers.add`, `a2a.peers.remove`, `fleet.worker.set`, `multiplayer.*` and the operator secret reads; or the call reaches for something that is not this agent's own, listed below), `walled_agent_default_deny` (the Linux walled-agent default-deny, before dispatch; see [session](websocket-protocol/session.md#session)), `outside_engine_needs_host_chat` (`foreman.run`, `heal.run`, or `coder.start` with an outside engine, outside a host-started chat turn) and `external_invoke_needs_host_chat` (`agents.invoke_external` outside a host-started chat turn). Recognise these by code and reason; the message explains the refusal to a person and its wording may change. Rust code can read them with `car_proto::AgentRefusal::from_error`. `operator_required` also answers these calls: `a2ui.apply` on another owner's surface, `proposal.submit` with an operator's connector tool, `workflow.resume` of a run the agent does not own, `infer` and `infer_stream` with a local media path, `registry.register`, `registry.heartbeat` and `registry.unregister` for another entry, `agents.remove` of an agent that is not the caller's worker, and any call that names another agent where an agent may act only on itself: `agents.start`, `agents.stop`, `agents.restart`, `agents.wait`, `agents.tail_log`, `lease.*`, `sync.record_intent`, `sync.fence_check` and `collab.contexts`. Those calls answered `-32603` before car#15112, so a client that matched that code on them must match `-32003`, or read the reason. Before car#14490 only the `sessions.*` refusal carried a reason; the walled-agent refusal was `-32003` with no `data`, and the rest were `-32603`.

The error `message` field contains a human-readable description.

---

## Notes

- **Sessions are per-connection.** Memgine, runtime state, registered tools, and policies do not survive a disconnect. Persistent memory requires explicit `persist_memory` (FFI) or external storage.
- **The built-in session token is local transport admission, not network
  security.** Add TLS plus an authenticated reverse proxy before exposing the
  WebSocket beyond localhost.
- **API keys** for remote inference (Anthropic, OpenAI, Google) are resolved on demand (process environment, then CAR's secret store); the daemon does not copy keys into its own environment. See README "Configuring API keys".
- **Source of truth.** This document is hand-maintained from `car-rs/crates/car-server-core/src/handler.rs`, `host.rs`, and `session.rs`. If you find drift, the Rust dispatcher wins.

<!-- ws-protocol:moved-anchors:begin -->
## Moved anchors

The method reference used to be one page. Its sections now live in one file per
namespace, linked from [Method reference](#method-reference). A link written
against the single page (`websocket-protocol.md#<anchor>`) lands on its entry below,
which points at where that heading lives now. This list is frozen at the split;
headings added later are reachable from the namespace files and
[websocket-protocol-index.md](websocket-protocol-index.md).

- <a id="accounts"></a>[accounts](websocket-protocol/accounts.md#accounts)
- <a id="accountslist"></a>[`accounts.list`](websocket-protocol/accounts.md#accountslist)
- <a id="accountsopen"></a>[`accounts.open`](websocket-protocol/accounts.md#accountsopen)
- <a id="accountschoiceget"></a>[`accounts.choice.get`](websocket-protocol/accounts.md#accountschoiceget)
- <a id="accountschoiceset"></a>[`accounts.choice.set`](websocket-protocol/accounts.md#accountschoiceset)
- <a id="assistant"></a>[assistant](websocket-protocol/assistant.md#assistant)
- <a id="assistantidentityget"></a>[`assistant.identity.get`](websocket-protocol/assistant.md#assistantidentityget)
- <a id="assistantidentityset"></a>[`assistant.identity.set`](websocket-protocol/assistant.md#assistantidentityset)
- <a id="browser"></a>[browser](websocket-protocol/browser.md#browser)
- <a id="browserregister_tools"></a>[`browser.register_tools`](websocket-protocol/browser.md#browserregister_tools)
- <a id="browserrun"></a>[`browser.run`](websocket-protocol/browser.md#browserrun)
- <a id="browserclose"></a>[`browser.close`](websocket-protocol/browser.md#browserclose)
- <a id="browserviewsubscribe"></a>[`browser.view.subscribe`](websocket-protocol/browser.md#browserviewsubscribe)
- <a id="browserviewunsubscribe"></a>[`browser.view.unsubscribe`](websocket-protocol/browser.md#browserviewunsubscribe)
- <a id="browserviewtake_control--browserviewhand_back"></a>[`browser.view.take_control` / `browser.view.hand_back`](websocket-protocol/browser.md#browserviewtake_control--browserviewhand_back)
- <a id="the-input-methods"></a>[The input methods](websocket-protocol/browser.md#the-input-methods)
- <a id="browserviewevent-server--client-notification"></a>[`browser.view.event` (server → client notification)](websocket-protocol/browser.md#browserviewevent-server--client-notification)
- <a id="browserproducerregister"></a>[`browser.producer.register`](websocket-protocol/browser.md#browserproducerregister)
- <a id="browserproducerpresentation--browserproducerframe-client--server-notifications-no-id"></a>[`browser.producer.presentation` / `browser.producer.frame` (client → server notifications, no `id`)](websocket-protocol/browser.md#browserproducerpresentation--browserproducerframe-client--server-notifications-no-id)
- <a id="agentbrowserinput-agentbrowsercontrol-agentbrowsercapture-agentbrowserhost_connected-daemon--agent-reverse-calls"></a>[`agent.browser.input`, `agent.browser.control`, `agent.browser.capture`, `agent.browser.host_connected` (daemon → agent reverse calls)](websocket-protocol/browser.md#agentbrowserinput-agentbrowsercontrol-agentbrowsercapture-agentbrowserhost_connected-daemon--agent-reverse-calls)
- <a id="presentation-object"></a>[`Presentation` object](websocket-protocol/browser.md#presentation-object)
- <a id="constants"></a>[Constants](websocket-protocol/browser.md#constants)
- <a id="calendar"></a>[calendar](websocket-protocol/calendar.md#calendar)
- <a id="calendarlist"></a>[`calendar.list`](websocket-protocol/calendar.md#calendarlist)
- <a id="calendarcreate_event"></a>[`calendar.create_event`](websocket-protocol/calendar.md#calendarcreate_event)
- <a id="calendarupdate_event"></a>[`calendar.update_event`](websocket-protocol/calendar.md#calendarupdate_event)
- <a id="calendardelete_event"></a>[`calendar.delete_event`](websocket-protocol/calendar.md#calendardelete_event)
- <a id="calendarevents"></a>[`calendar.events`](websocket-protocol/calendar.md#calendarevents)
- <a id="concierge"></a>[concierge](websocket-protocol/concierge.md#concierge)
- <a id="conciergestatus"></a>[`concierge.status`](websocket-protocol/concierge.md#conciergestatus)
- <a id="conciergedismiss"></a>[`concierge.dismiss`](websocket-protocol/concierge.md#conciergedismiss)
- <a id="conciergedefaults"></a>[`concierge.defaults`](websocket-protocol/concierge.md#conciergedefaults)
- <a id="conciergeset_default"></a>[`concierge.set_default`](websocket-protocol/concierge.md#conciergeset_default)
- <a id="conciergeclear_default"></a>[`concierge.clear_default`](websocket-protocol/concierge.md#conciergeclear_default)
- <a id="conciergeapply"></a>[`concierge.apply`](websocket-protocol/concierge.md#conciergeapply)
- <a id="conciergerollback"></a>[`concierge.rollback`](websocket-protocol/concierge.md#conciergerollback)
- <a id="conciergeactions"></a>[`concierge.actions`](websocket-protocol/concierge.md#conciergeactions)
- <a id="conciergemaintain"></a>[`concierge.maintain`](websocket-protocol/concierge.md#conciergemaintain)
- <a id="conciergeportfolio"></a>[`concierge.portfolio`](websocket-protocol/concierge.md#conciergeportfolio)
- <a id="conciergerefresh_catalog"></a>[`concierge.refresh_catalog`](websocket-protocol/concierge.md#conciergerefresh_catalog)
- <a id="conciergeask"></a>[`concierge.ask`](websocket-protocol/concierge.md#conciergeask)
- <a id="connectors"></a>[connectors](websocket-protocol/connectors.md#connectors)
- <a id="connectorsadd"></a>[`connectors.add`](websocket-protocol/connectors.md#connectorsadd)
- <a id="connectorsauthenticate"></a>[`connectors.authenticate`](websocket-protocol/connectors.md#connectorsauthenticate)
- <a id="connectorscomplete_authentication"></a>[`connectors.complete_authentication`](websocket-protocol/connectors.md#connectorscomplete_authentication)
- <a id="connectorslist"></a>[`connectors.list`](websocket-protocol/connectors.md#connectorslist)
- <a id="connectorstools"></a>[`connectors.tools`](websocket-protocol/connectors.md#connectorstools)
- <a id="connectorsadd_stdio"></a>[`connectors.add_stdio`](websocket-protocol/connectors.md#connectorsadd_stdio)
- <a id="connectorsenable_tools"></a>[`connectors.enable_tools`](websocket-protocol/connectors.md#connectorsenable_tools)
- <a id="connectorsdisable_tools"></a>[`connectors.disable_tools`](websocket-protocol/connectors.md#connectorsdisable_tools)
- <a id="connectorsrefresh"></a>[`connectors.refresh`](websocket-protocol/connectors.md#connectorsrefresh)
- <a id="connectorsremove"></a>[`connectors.remove`](websocket-protocol/connectors.md#connectorsremove)
- <a id="contacts"></a>[contacts](websocket-protocol/contacts.md#contacts)
- <a id="contactscontainers"></a>[`contacts.containers`](websocket-protocol/contacts.md#contactscontainers)
- <a id="contactsfind"></a>[`contacts.find`](websocket-protocol/contacts.md#contactsfind)
- <a id="health"></a>[health](websocket-protocol/health.md#health)
- <a id="healthstatus"></a>[`health.status`](websocket-protocol/health.md#healthstatus)
- <a id="healthsleep"></a>[`health.sleep`](websocket-protocol/health.md#healthsleep)
- <a id="healthworkouts"></a>[`health.workouts`](websocket-protocol/health.md#healthworkouts)
- <a id="healthactivity"></a>[`health.activity`](websocket-protocol/health.md#healthactivity)
- <a id="feedback"></a>[feedback](websocket-protocol/feedback.md#feedback)
- <a id="feedbackcompose_preview"></a>[`feedback.compose_preview`](websocket-protocol/feedback.md#feedbackcompose_preview)
- <a id="feedbacksubmit"></a>[`feedback.submit`](websocket-protocol/feedback.md#feedbacksubmit)
- <a id="feedbackstatus"></a>[`feedback.status`](websocket-protocol/feedback.md#feedbackstatus)
- <a id="feedbacklist"></a>[`feedback.list`](websocket-protocol/feedback.md#feedbacklist)
- <a id="host"></a>[host](websocket-protocol/host.md#host)
- <a id="hostsubscribe"></a>[`host.subscribe`](websocket-protocol/host.md#hostsubscribe)
- <a id="hostagents"></a>[`host.agents`](websocket-protocol/host.md#hostagents)
- <a id="hostdevices"></a>[`host.devices`](websocket-protocol/host.md#hostdevices)
- <a id="mobileruntime"></a>[`mobile.runtime`](websocket-protocol/host.md#mobileruntime)
- <a id="hostregister_device"></a>[`host.register_device`](websocket-protocol/host.md#hostregister_device)
- <a id="hostupdate_device"></a>[`host.update_device`](websocket-protocol/host.md#hostupdate_device)
- <a id="hostevents"></a>[`host.events`](websocket-protocol/host.md#hostevents)
- <a id="hostapprovals"></a>[`host.approvals`](websocket-protocol/host.md#hostapprovals)
- <a id="hostregister_agent"></a>[`host.register_agent`](websocket-protocol/host.md#hostregister_agent)
- <a id="hostunregister_agent"></a>[`host.unregister_agent`](websocket-protocol/host.md#hostunregister_agent)
- <a id="hostset_status"></a>[`host.set_status`](websocket-protocol/host.md#hostset_status)
- <a id="hostnotify"></a>[`host.notify`](websocket-protocol/host.md#hostnotify)
- <a id="hostrequest_approval"></a>[`host.request_approval`](websocket-protocol/host.md#hostrequest_approval)
- <a id="hostresolve_approval"></a>[`host.resolve_approval`](websocket-protocol/host.md#hostresolve_approval)
- <a id="harness"></a>[harness](websocket-protocol/harness.md#harness)
- <a id="harnessprefsget"></a>[`harness.prefs.get`](websocket-protocol/harness.md#harnessprefsget)
- <a id="harnessprefsset"></a>[`harness.prefs.set`](websocket-protocol/harness.md#harnessprefsset)
- <a id="a2ui"></a>[a2ui](websocket-protocol/a2ui.md#a2ui)
- <a id="a2uicapabilities"></a>[`a2ui.capabilities`](websocket-protocol/a2ui.md#a2uicapabilities)
- <a id="a2uiapply"></a>[`a2ui.apply`](websocket-protocol/a2ui.md#a2uiapply)
- <a id="a2uiingest"></a>[`a2ui.ingest`](websocket-protocol/a2ui.md#a2uiingest)
- <a id="a2uireap"></a>[`a2ui.reap`](websocket-protocol/a2ui.md#a2uireap)
- <a id="a2uisurfaces"></a>[`a2ui.surfaces`](websocket-protocol/a2ui.md#a2uisurfaces)
- <a id="a2uiget"></a>[`a2ui.get`](websocket-protocol/a2ui.md#a2uiget)
- <a id="a2uiaction"></a>[`a2ui.action`](websocket-protocol/a2ui.md#a2uiaction)
- <a id="a2uirender_report"></a>[`a2ui.render_report`](websocket-protocol/a2ui.md#a2uirender_report)
- <a id="a2uisubscribe"></a>[`a2ui/subscribe`](websocket-protocol/a2ui.md#a2uisubscribe)
- <a id="a2uiunsubscribe"></a>[`a2ui/unsubscribe`](websocket-protocol/a2ui.md#a2uiunsubscribe)
- <a id="a2uireplay"></a>[`a2ui/replay`](websocket-protocol/a2ui.md#a2uireplay)
- <a id="a2uievent-server--client-notification"></a>[`a2ui.event` (server → client notification)](websocket-protocol/a2ui.md#a2uievent-server--client-notification)
- <a id="a2a-in-core-dispatcher--releases28"></a>[a2a (in-core dispatcher — releases#28)](websocket-protocol/a2a.md#a2a-in-core-dispatcher--releases28)
- <a id="mail"></a>[mail](websocket-protocol/mail.md#mail)
- <a id="mailaccounts"></a>[`mail.accounts`](websocket-protocol/mail.md#mailaccounts)
- <a id="mailinbox"></a>[`mail.inbox`](websocket-protocol/mail.md#mailinbox)
- <a id="mailmailboxes"></a>[`mail.mailboxes`](websocket-protocol/mail.md#mailmailboxes)
- <a id="mailmessages"></a>[`mail.messages`](websocket-protocol/mail.md#mailmessages)
- <a id="mailmessage_body"></a>[`mail.message_body`](websocket-protocol/mail.md#mailmessage_body)
- <a id="mailmove"></a>[`mail.move`](websocket-protocol/mail.md#mailmove)
- <a id="mailmark"></a>[`mail.mark`](websocket-protocol/mail.md#mailmark)
- <a id="maildelete_draft"></a>[`mail.delete_draft`](websocket-protocol/mail.md#maildelete_draft)
- <a id="mailcategorize"></a>[`mail.categorize`](websocket-protocol/mail.md#mailcategorize)
- <a id="mailsend"></a>[`mail.send`](websocket-protocol/mail.md#mailsend)
- <a id="messages"></a>[messages](websocket-protocol/messages.md#messages)
- <a id="messagesservices"></a>[`messages.services`](websocket-protocol/messages.md#messagesservices)
- <a id="messageschats"></a>[`messages.chats`](websocket-protocol/messages.md#messageschats)
- <a id="messagesread"></a>[`messages.read`](websocket-protocol/messages.md#messagesread)
- <a id="messagessend"></a>[`messages.send`](websocket-protocol/messages.md#messagessend)
- <a id="messaging"></a>[messaging](websocket-protocol/messaging.md#messaging)
- <a id="messagingconfigget"></a>[`messaging.config.get`](websocket-protocol/messaging.md#messagingconfigget)
- <a id="messagingconfigset"></a>[`messaging.config.set`](websocket-protocol/messaging.md#messagingconfigset)
- <a id="messagingpairingstart"></a>[`messaging.pairing.start`](websocket-protocol/messaging.md#messagingpairingstart)
- <a id="messagingpairingstatus"></a>[`messaging.pairing.status`](websocket-protocol/messaging.md#messagingpairingstatus)
- <a id="messagingstatus"></a>[`messaging.status`](websocket-protocol/messaging.md#messagingstatus)
- <a id="messagingtest_send"></a>[`messaging.test_send`](websocket-protocol/messaging.md#messagingtest_send)
- <a id="notesaccounts"></a>[`notes.accounts`](websocket-protocol/notes.md#notesaccounts)
- <a id="notesfind"></a>[`notes.find`](websocket-protocol/notes.md#notesfind)
- <a id="reminders"></a>[reminders](websocket-protocol/reminders.md#reminders)
- <a id="reminderslists"></a>[`reminders.lists`](websocket-protocol/reminders.md#reminderslists)
- <a id="remindersitems"></a>[`reminders.items`](websocket-protocol/reminders.md#remindersitems)
- <a id="reminderscreate_item"></a>[`reminders.create_item`](websocket-protocol/reminders.md#reminderscreate_item)
- <a id="reminderscomplete_item"></a>[`reminders.complete_item`](websocket-protocol/reminders.md#reminderscomplete_item)
- <a id="remindersdelete_item"></a>[`reminders.delete_item`](websocket-protocol/reminders.md#remindersdelete_item)
- <a id="photos"></a>[photos](websocket-protocol/photos.md#photos)
- <a id="photosalbums"></a>[`photos.albums`](websocket-protocol/photos.md#photosalbums)
- <a id="bookmarks"></a>[bookmarks](websocket-protocol/bookmarks.md#bookmarks)
- <a id="bookmarkslist"></a>[`bookmarks.list`](websocket-protocol/bookmarks.md#bookmarkslist)
- <a id="files"></a>[files](websocket-protocol/files.md#files)
- <a id="fileslocations"></a>[`files.locations`](websocket-protocol/files.md#fileslocations)
- <a id="keychain"></a>[keychain](websocket-protocol/keychain.md#keychain)
- <a id="keychainstatus"></a>[`keychain.status`](websocket-protocol/keychain.md#keychainstatus)
- <a id="meeting"></a>[meeting](websocket-protocol/meeting.md#meeting)
- <a id="meetingstart"></a>[`meeting.start`](websocket-protocol/meeting.md#meetingstart)
- <a id="meetingstop"></a>[`meeting.stop`](websocket-protocol/meeting.md#meetingstop)
- <a id="meetinglist"></a>[`meeting.list`](websocket-protocol/meeting.md#meetinglist)
- <a id="meetingget"></a>[`meeting.get`](websocket-protocol/meeting.md#meetingget)
- <a id="meetingget_settings"></a>[`meeting.get_settings`](websocket-protocol/meeting.md#meetingget_settings)
- <a id="meetingset_settings"></a>[`meeting.set_settings`](websocket-protocol/meeting.md#meetingset_settings)
- <a id="meetingpush_audio"></a>[`meeting.push_audio`](websocket-protocol/meeting.md#meetingpush_audio)
- <a id="meetingfolder_list"></a>[`meeting.folder_list`](websocket-protocol/meeting.md#meetingfolder_list)
- <a id="meetingfolder_create"></a>[`meeting.folder_create`](websocket-protocol/meeting.md#meetingfolder_create)
- <a id="meetingfolder_rename"></a>[`meeting.folder_rename`](websocket-protocol/meeting.md#meetingfolder_rename)
- <a id="meetingfolder_set_rules"></a>[`meeting.folder_set_rules`](websocket-protocol/meeting.md#meetingfolder_set_rules)
- <a id="meetingfolder_delete"></a>[`meeting.folder_delete`](websocket-protocol/meeting.md#meetingfolder_delete)
- <a id="meetingmove"></a>[`meeting.move`](websocket-protocol/meeting.md#meetingmove)
- <a id="meetingsearch"></a>[`meeting.search`](websocket-protocol/meeting.md#meetingsearch)
- <a id="meetingfind"></a>[`meeting.find`](websocket-protocol/meeting.md#meetingfind)
- <a id="meetingread"></a>[`meeting.read`](websocket-protocol/meeting.md#meetingread)
- <a id="meetingconnector_grants"></a>[`meeting.connector_grants`](websocket-protocol/meeting.md#meetingconnector_grants)
- <a id="meetingconnector_revoke"></a>[`meeting.connector_revoke`](websocket-protocol/meeting.md#meetingconnector_revoke)
- <a id="meetingsummarize"></a>[`meeting.summarize`](websocket-protocol/meeting.md#meetingsummarize)
- <a id="meetingset_notes"></a>[`meeting.set_notes`](websocket-protocol/meeting.md#meetingset_notes)
- <a id="meetingimport"></a>[`meeting.import`](websocket-protocol/meeting.md#meetingimport)
- <a id="registry"></a>[registry](websocket-protocol/registry.md#registry)
- <a id="registryregister"></a>[`registry.register`](websocket-protocol/registry.md#registryregister)
- <a id="registryheartbeat"></a>[`registry.heartbeat`](websocket-protocol/registry.md#registryheartbeat)
- <a id="registryunregister"></a>[`registry.unregister`](websocket-protocol/registry.md#registryunregister)
- <a id="registrylist"></a>[`registry.list`](websocket-protocol/registry.md#registrylist)
- <a id="registryreap"></a>[`registry.reap`](websocket-protocol/registry.md#registryreap)
- <a id="supervision"></a>[supervision](websocket-protocol/supervision.md#supervision)
- <a id="supervisionsubscribe"></a>[`supervision.subscribe`](websocket-protocol/supervision.md#supervisionsubscribe)
- <a id="supervisionunsubscribe"></a>[`supervision.unsubscribe`](websocket-protocol/supervision.md#supervisionunsubscribe)
- <a id="supervisionpending"></a>[`supervision.pending`](websocket-protocol/supervision.md#supervisionpending)
- <a id="supervisiondecide"></a>[`supervision.decide`](websocket-protocol/supervision.md#supervisiondecide)
- <a id="admission"></a>[admission](websocket-protocol/admission.md#admission)
- <a id="admissionstatus"></a>[`admission.status`](websocket-protocol/admission.md#admissionstatus)
- <a id="a2a"></a>[a2a](websocket-protocol/a2a.md#a2a)
- <a id="a2astart"></a>[`a2a.start`](websocket-protocol/a2a.md#a2astart)
- <a id="a2astop"></a>[`a2a.stop`](websocket-protocol/a2a.md#a2astop)
- <a id="a2astatus"></a>[`a2a.status`](websocket-protocol/a2a.md#a2astatus)
- <a id="a2asend"></a>[`a2a.send`](websocket-protocol/a2a.md#a2asend)
- <a id="a2apeersadd--a2apeerslist--a2apeersremove"></a>[`a2a.peers.add` / `a2a.peers.list` / `a2a.peers.remove`](websocket-protocol/a2a.md#a2apeersadd--a2apeerslist--a2apeersremove)
- <a id="automation"></a>[automation](websocket-protocol/automation.md#automation)
- <a id="automationrun_applescript"></a>[`automation.run_applescript`](websocket-protocol/automation.md#automationrun_applescript)
- <a id="automationrun_powershell"></a>[`automation.run_powershell`](websocket-protocol/automation.md#automationrun_powershell)
- <a id="automationshortcutslist"></a>[`automation.shortcuts.list`](websocket-protocol/automation.md#automationshortcutslist)
- <a id="automationshortcutsrun"></a>[`automation.shortcuts.run`](websocket-protocol/automation.md#automationshortcutsrun)
- <a id="notifications"></a>[notifications](websocket-protocol/notifications.md#notifications)
- <a id="notificationslocal"></a>[`notifications.local`](websocket-protocol/notifications.md#notificationslocal)
- <a id="vision"></a>[vision](websocket-protocol/vision.md#vision)
- <a id="visionocr"></a>[`vision.ocr`](websocket-protocol/vision.md#visionocr)
- <a id="memory"></a>[memory](websocket-protocol/memory.md#memory)
- <a id="memoryadd_fact"></a>[`memory.add_fact`](websocket-protocol/memory.md#memoryadd_fact)
- <a id="memoryset_admission_table"></a>[`memory.set_admission_table`](websocket-protocol/memory.md#memoryset_admission_table)
- <a id="memoryadmission_table"></a>[`memory.admission_table`](websocket-protocol/memory.md#memoryadmission_table)
- <a id="memoryrecord_review"></a>[`memory.record_review`](websocket-protocol/memory.md#memoryrecord_review)
- <a id="memoryupdate_status"></a>[`memory.update_status`](websocket-protocol/memory.md#memoryupdate_status)
- <a id="memorymaintain"></a>[`memory.maintain`](websocket-protocol/memory.md#memorymaintain)
- <a id="memorysave_knowledge"></a>[`memory.save_knowledge`](websocket-protocol/memory.md#memorysave_knowledge)
- <a id="memorysave_procedural"></a>[`memory.save_procedural`](websocket-protocol/memory.md#memorysave_procedural)
- <a id="memorydelete"></a>[`memory.delete`](websocket-protocol/memory.md#memorydelete)
- <a id="memoryquery"></a>[`memory.query`](websocket-protocol/memory.md#memoryquery)
- <a id="memoryintervene"></a>[`memory.intervene`](websocket-protocol/memory.md#memoryintervene)
- <a id="memoryevaluate"></a>[`memory.evaluate`](websocket-protocol/memory.md#memoryevaluate)
- <a id="memorybuild_context"></a>[`memory.build_context`](websocket-protocol/memory.md#memorybuild_context)
- <a id="memorybuild_context_fast"></a>[`memory.build_context_fast`](websocket-protocol/memory.md#memorybuild_context_fast)
- <a id="memorypersist"></a>[`memory.persist`](websocket-protocol/memory.md#memorypersist)
- <a id="memoryload"></a>[`memory.load`](websocket-protocol/memory.md#memoryload)
- <a id="models"></a>[models](websocket-protocol/models.md#models)
- <a id="modelslist"></a>[`models.list`](websocket-protocol/models.md#modelslist)
- <a id="modelslist_unified"></a>[`models.list_unified`](websocket-protocol/models.md#modelslist_unified)
- <a id="modelscatalog_snapshot"></a>[`models.catalog_snapshot`](websocket-protocol/models.md#modelscatalog_snapshot)
- <a id="modelsresource_policyget"></a>[`models.resource_policy.get`](websocket-protocol/models.md#modelsresource_policyget)
- <a id="modelsresource_policyset"></a>[`models.resource_policy.set`](websocket-protocol/models.md#modelsresource_policyset)
- <a id="modelspreflight"></a>[`models.preflight`](websocket-protocol/models.md#modelspreflight)
- <a id="modelsstorage_roots"></a>[`models.storage_roots`](websocket-protocol/models.md#modelsstorage_roots)
- <a id="modelsadopt"></a>[`models.adopt`](websocket-protocol/models.md#modelsadopt)
- <a id="modelsremove"></a>[`models.remove`](websocket-protocol/models.md#modelsremove)
- <a id="modelsretire"></a>[`models.retire`](websocket-protocol/models.md#modelsretire)
- <a id="modelsroute_provenance"></a>[`models.route_provenance`](websocket-protocol/models.md#modelsroute_provenance)
- <a id="modelssearch"></a>[`models.search`](websocket-protocol/models.md#modelssearch)
- <a id="modelsupgrades"></a>[`models.upgrades`](websocket-protocol/models.md#modelsupgrades)
- <a id="modelsrecommend"></a>[`models.recommend`](websocket-protocol/models.md#modelsrecommend)
- <a id="modelssetup_plan"></a>[`models.setup_plan`](websocket-protocol/models.md#modelssetup_plan)
- <a id="modelsdetect_upgrades"></a>[`models.detect_upgrades`](websocket-protocol/models.md#modelsdetect_upgrades)
- <a id="modelscheck_upgrade_nudge"></a>[`models.check_upgrade_nudge`](websocket-protocol/models.md#modelscheck_upgrade_nudge)
- <a id="modelsdismiss_upgrade"></a>[`models.dismiss_upgrade`](websocket-protocol/models.md#modelsdismiss_upgrade)
- <a id="modelscheck_concierge"></a>[`models.check_concierge`](websocket-protocol/models.md#modelscheck_concierge)
- <a id="modelsdismiss_suggestion"></a>[`models.dismiss_suggestion`](websocket-protocol/models.md#modelsdismiss_suggestion)
- <a id="modelsupdate_prefs_get"></a>[`models.update_prefs_get`](websocket-protocol/models.md#modelsupdate_prefs_get)
- <a id="modelsupdate_prefs_set"></a>[`models.update_prefs_set`](websocket-protocol/models.md#modelsupdate_prefs_set)
- <a id="modelspull_progress-server--client-notification"></a>[`models.pull_progress` (server → client notification)](websocket-protocol/models.md#modelspull_progress-server--client-notification)
- <a id="conciergemaintenance-server--client-notification"></a>[`concierge.maintenance` (server → client notification)](websocket-protocol/models.md#conciergemaintenance-server--client-notification)
- <a id="modelsupgrade_available-server--client-notification"></a>[`models.upgrade_available` (server → client notification)](websocket-protocol/models.md#modelsupgrade_available-server--client-notification)
- <a id="modelssuggestion_available-server--client-notification"></a>[`models.suggestion_available` (server → client notification)](websocket-protocol/models.md#modelssuggestion_available-server--client-notification)
- <a id="modelsregister"></a>[`models.register`](websocket-protocol/models.md#modelsregister)
- <a id="modelsunregister"></a>[`models.unregister`](websocket-protocol/models.md#modelsunregister)
- <a id="modelspull"></a>[`models.pull`](websocket-protocol/models.md#modelspull)
- <a id="modelsinstall"></a>[`models.install`](websocket-protocol/models.md#modelsinstall)
- <a id="multi"></a>[multi](websocket-protocol/multi.md#multi)
- <a id="multiswarm"></a>[`multi.swarm`](websocket-protocol/multi.md#multiswarm)
- <a id="multipipeline"></a>[`multi.pipeline`](websocket-protocol/multi.md#multipipeline)
- <a id="multisupervisor"></a>[`multi.supervisor`](websocket-protocol/multi.md#multisupervisor)
- <a id="multimap_reduce"></a>[`multi.map_reduce`](websocket-protocol/multi.md#multimap_reduce)
- <a id="multivote"></a>[`multi.vote`](websocket-protocol/multi.md#multivote)
- <a id="multitournament"></a>[`multi.tournament`](websocket-protocol/multi.md#multitournament)
- <a id="multisubtask"></a>[`multi.subtask`](websocket-protocol/multi.md#multisubtask)
- <a id="permissions"></a>[permissions](websocket-protocol/permissions.md#permissions)
- <a id="permissionsstatus"></a>[`permissions.status`](websocket-protocol/permissions.md#permissionsstatus)
- <a id="permissionsrequest"></a>[`permissions.request`](websocket-protocol/permissions.md#permissionsrequest)
- <a id="permissionsexplain"></a>[`permissions.explain`](websocket-protocol/permissions.md#permissionsexplain)
- <a id="permissionsdomains"></a>[`permissions.domains`](websocket-protocol/permissions.md#permissionsdomains)
- <a id="proposal"></a>[proposal](websocket-protocol/proposal.md#proposal)
- <a id="proposalsubmit"></a>[`proposal.submit`](websocket-protocol/proposal.md#proposalsubmit)
- <a id="policy"></a>[policy](websocket-protocol/policy.md#policy)
- <a id="policyregister"></a>[`policy.register`](websocket-protocol/policy.md#policyregister)
- <a id="policyunregister"></a>[`policy.unregister`](websocket-protocol/policy.md#policyunregister)
- <a id="policylist"></a>[`policy.list`](websocket-protocol/policy.md#policylist)
- <a id="scheduler"></a>[scheduler](websocket-protocol/scheduler.md#scheduler)
- <a id="schedulesuggest"></a>[`schedule.suggest`](websocket-protocol/scheduler.md#schedulesuggest)
- <a id="schedulercreate"></a>[`scheduler.create`](websocket-protocol/scheduler.md#schedulercreate)
- <a id="schedulerrun"></a>[`scheduler.run`](websocket-protocol/scheduler.md#schedulerrun)
- <a id="schedulerrun_loop"></a>[`scheduler.run_loop`](websocket-protocol/scheduler.md#schedulerrun_loop)
- <a id="durable-os-level-scheduling-scheduleros_"></a>[Durable OS-level scheduling (`scheduler.os_*`)](websocket-protocol/scheduler.md#durable-os-level-scheduling-scheduleros_)
- <a id="tasks--daemon-native-deterministic-command-scheduler-car-releases72"></a>[`tasks.*` — daemon-native deterministic (command) scheduler (car-releases#72)](websocket-protocol/scheduler.md#tasks--daemon-native-deterministic-command-scheduler-car-releases72)
- <a id="secret"></a>[secret](websocket-protocol/secret.md#secret)
- <a id="secretput"></a>[`secret.put`](websocket-protocol/secret.md#secretput)
- <a id="secretget"></a>[`secret.get`](websocket-protocol/secret.md#secretget)
- <a id="secretdelete"></a>[`secret.delete`](websocket-protocol/secret.md#secretdelete)
- <a id="secretstatus"></a>[`secret.status`](websocket-protocol/secret.md#secretstatus)
- <a id="secretavailable"></a>[`secret.available`](websocket-protocol/secret.md#secretavailable)
- <a id="secretlist"></a>[`secret.list`](websocket-protocol/secret.md#secretlist)
- <a id="server"></a>[server](websocket-protocol/server.md#server)
- <a id="serverschema"></a>[`server.schema`](websocket-protocol/server.md#serverschema)
- <a id="session"></a>[session](websocket-protocol/session.md#session)
- <a id="sessioninit"></a>[`session.init`](websocket-protocol/session.md#sessioninit)
- <a id="sessionclear_halt"></a>[`session.clear_halt`](websocket-protocol/session.md#sessionclear_halt)
- <a id="sessionbindsubstrate"></a>[`session.bindSubstrate`](websocket-protocol/session.md#sessionbindsubstrate)
- <a id="sessionbindsandbox"></a>[`session.bindSandbox`](websocket-protocol/session.md#sessionbindsandbox)
- <a id="sessionpolicyopen"></a>[`session.policy.open`](websocket-protocol/session.md#sessionpolicyopen)
- <a id="sessionpolicyclose"></a>[`session.policy.close`](websocket-protocol/session.md#sessionpolicyclose)
- <a id="skill"></a>[skill](websocket-protocol/skill.md#skill)
- <a id="skillingest"></a>[`skill.ingest`](websocket-protocol/skill.md#skillingest)
- <a id="skillfind"></a>[`skill.find`](websocket-protocol/skill.md#skillfind)
- <a id="skillreport"></a>[`skill.report`](websocket-protocol/skill.md#skillreport)
- <a id="skillgate_deployment"></a>[`skill.gate_deployment`](websocket-protocol/skill.md#skillgate_deployment)
- <a id="skillenforce_deployment"></a>[`skill.enforce_deployment`](websocket-protocol/skill.md#skillenforce_deployment)
- <a id="skillingest_governed"></a>[`skill.ingest_governed`](websocket-protocol/skill.md#skillingest_governed)
- <a id="skilladopt_pack"></a>[`skill.adopt_pack`](websocket-protocol/skill.md#skilladopt_pack)
- <a id="skills"></a>[skills](websocket-protocol/skills.md#skills)
- <a id="skillsdistill"></a>[`skills.distill`](websocket-protocol/skills.md#skillsdistill)
- <a id="skillslist"></a>[`skills.list`](websocket-protocol/skills.md#skillslist)
- <a id="state"></a>[state](websocket-protocol/state.md#state)
- <a id="stateget"></a>[`state.get`](websocket-protocol/state.md#stateget)
- <a id="stateset"></a>[`state.set`](websocket-protocol/state.md#stateset)
- <a id="stateexists"></a>[`state.exists`](websocket-protocol/state.md#stateexists)
- <a id="statekeys"></a>[`state.keys`](websocket-protocol/state.md#statekeys)
- <a id="statesnapshot"></a>[`state.snapshot`](websocket-protocol/state.md#statesnapshot)
- <a id="inference-additional"></a>[inference (additional)](websocket-protocol/inference.md#inference-additional)
- <a id="rerank"></a>[`rerank`](websocket-protocol/inference.md#rerank)
- <a id="transcribe"></a>[`transcribe`](websocket-protocol/inference.md#transcribe)
- <a id="synthesize"></a>[`synthesize`](websocket-protocol/inference.md#synthesize)
- <a id="search"></a>[`search`](websocket-protocol/inference.md#search)
- <a id="web_fetch"></a>[`web_fetch`](websocket-protocol/inference.md#web_fetch)
- <a id="speechprepare"></a>[`speech.prepare`](websocket-protocol/inference.md#speechprepare)
- <a id="modelsroute"></a>[`models.route`](websocket-protocol/inference.md#modelsroute)
- <a id="modelsstats"></a>[`models.stats`](websocket-protocol/inference.md#modelsstats)
- <a id="outcomes"></a>[outcomes](websocket-protocol/outcomes.md#outcomes)
- <a id="outcomesscoreboard"></a>[`outcomes.scoreboard`](websocket-protocol/outcomes.md#outcomesscoreboard)
- <a id="outcomesresolve_pending"></a>[`outcomes.resolve_pending`](websocket-protocol/outcomes.md#outcomesresolve_pending)
- <a id="outcomesrecord_external_grade"></a>[`outcomes.record_external_grade`](websocket-protocol/outcomes.md#outcomesrecord_external_grade)
- <a id="memory-additional"></a>[memory (additional)](websocket-protocol/memory.md#memory-additional)
- <a id="memoryconsolidate"></a>[`memory.consolidate`](websocket-protocol/memory.md#memoryconsolidate)
- <a id="memoryfact_count"></a>[`memory.fact_count`](websocket-protocol/memory.md#memoryfact_count)
- <a id="memoryutility_get"></a>[`memory.utility_get`](websocket-protocol/memory.md#memoryutility_get)
- <a id="memoryutility_set"></a>[`memory.utility_set`](websocket-protocol/memory.md#memoryutility_set)
- <a id="cascade"></a>[cascade](websocket-protocol/cascade.md#cascade)
- <a id="cascaderun"></a>[`cascade.run`](websocket-protocol/cascade.md#cascaderun)
- <a id="evolutionplan"></a>[`evolution.plan`](websocket-protocol/cascade.md#evolutionplan)
- <a id="evolutionrun"></a>[`evolution.run`](websocket-protocol/cascade.md#evolutionrun)
- <a id="sync"></a>[sync](websocket-protocol/sync.md#sync)
- <a id="syncstatus"></a>[`sync.status`](websocket-protocol/sync.md#syncstatus)
- <a id="syncenable_remote"></a>[`sync.enable_remote`](websocket-protocol/sync.md#syncenable_remote)
- <a id="syncjoin_status"></a>[`sync.join_status`](websocket-protocol/sync.md#syncjoin_status)
- <a id="syncjoin_start"></a>[`sync.join_start`](websocket-protocol/sync.md#syncjoin_start)
- <a id="syncapprove_join"></a>[`sync.approve_join`](websocket-protocol/sync.md#syncapprove_join)
- <a id="syncdecline_join"></a>[`sync.decline_join`](websocket-protocol/sync.md#syncdecline_join)
- <a id="syncdevices"></a>[`sync.devices`](websocket-protocol/sync.md#syncdevices)
- <a id="syncremove_device"></a>[`sync.remove_device`](websocket-protocol/sync.md#syncremove_device)
- <a id="syncappend"></a>[`sync.append`](websocket-protocol/sync.md#syncappend)
- <a id="syncassistant_checkpointput--syncassistant_checkpointget"></a>[`sync.assistant_checkpoint.put` / `sync.assistant_checkpoint.get`](websocket-protocol/sync.md#syncassistant_checkpointput--syncassistant_checkpointget)
- <a id="syncassistant_actionput--syncassistant_actionget"></a>[`sync.assistant_action.put` / `sync.assistant_action.get`](websocket-protocol/sync.md#syncassistant_actionput--syncassistant_actionget)
- <a id="syncknowledge"></a>[`sync.knowledge`](websocket-protocol/sync.md#syncknowledge)
- <a id="syncrecord_turn"></a>[`sync.record_turn`](websocket-protocol/sync.md#syncrecord_turn)
- <a id="syncrecord_intent"></a>[`sync.record_intent`](websocket-protocol/sync.md#syncrecord_intent)
- <a id="syncpump"></a>[`sync.pump`](websocket-protocol/sync.md#syncpump)
- <a id="synccheckpoint"></a>[`sync.checkpoint`](websocket-protocol/sync.md#synccheckpoint)
- <a id="syncrebase"></a>[`sync.rebase`](websocket-protocol/sync.md#syncrebase)
- <a id="synctranscript"></a>[`sync.transcript`](websocket-protocol/sync.md#synctranscript)
- <a id="syncresume"></a>[`sync.resume`](websocket-protocol/sync.md#syncresume)
- <a id="syncfence_check"></a>[`sync.fence_check`](websocket-protocol/sync.md#syncfence_check)
- <a id="lease"></a>[lease](websocket-protocol/lease.md#lease)
- <a id="leaseacquire"></a>[`lease.acquire`](websocket-protocol/lease.md#leaseacquire)
- <a id="leaserenew"></a>[`lease.renew`](websocket-protocol/lease.md#leaserenew)
- <a id="leaserelease"></a>[`lease.release`](websocket-protocol/lease.md#leaserelease)
- <a id="leasestatus"></a>[`lease.status`](websocket-protocol/lease.md#leasestatus)
- <a id="skills-additional"></a>[skills (additional)](websocket-protocol/skills.md#skills-additional)
- <a id="skillrepair"></a>[`skill.repair`](websocket-protocol/skills.md#skillrepair)
- <a id="skillsingest_distilled"></a>[`skills.ingest_distilled`](websocket-protocol/skills.md#skillsingest_distilled)
- <a id="skillsevolve"></a>[`skills.evolve`](websocket-protocol/skills.md#skillsevolve)
- <a id="skillsdomains_needing_evolution"></a>[`skills.domains_needing_evolution`](websocket-protocol/skills.md#skillsdomains_needing_evolution)
- <a id="skillsingest_provisional"></a>[`skills.ingest_provisional`](websocket-protocol/skills.md#skillsingest_provisional)
- <a id="skillsgate"></a>[`skills.gate`](websocket-protocol/skills.md#skillsgate)
- <a id="skillmeta"></a>[`skill.meta`](websocket-protocol/skills.md#skillmeta)
- <a id="skillexport"></a>[`skill.export`](websocket-protocol/skills.md#skillexport)
- <a id="skillimport"></a>[`skill.import`](websocket-protocol/skills.md#skillimport)
- <a id="events--replan"></a>[events / replan](websocket-protocol/events.md#events--replan)
- <a id="eventscount"></a>[`events.count`](websocket-protocol/events.md#eventscount)
- <a id="eventsstats"></a>[`events.stats`](websocket-protocol/events.md#eventsstats)
- <a id="eventstruncate"></a>[`events.truncate`](websocket-protocol/events.md#eventstruncate)
- <a id="eventsclear"></a>[`events.clear`](websocket-protocol/events.md#eventsclear)
- <a id="eventsquery"></a>[`events.query`](websocket-protocol/events.md#eventsquery)
- <a id="eventschainenable"></a>[`events.chain.enable`](websocket-protocol/events.md#eventschainenable)
- <a id="eventschainverify"></a>[`events.chain.verify`](websocket-protocol/events.md#eventschainverify)
- <a id="eventsretention"></a>[`events.retention`](websocket-protocol/events.md#eventsretention)
- <a id="nlpidentify_language--nlptokenize--nlpextract_entities"></a>[`nlp.identify_language` / `nlp.tokenize` / `nlp.extract_entities`](websocket-protocol/events.md#nlpidentify_language--nlptokenize--nlpextract_entities)
- <a id="metricssummary"></a>[`metrics.summary`](websocket-protocol/events.md#metricssummary)
- <a id="metricsalerts"></a>[`metrics.alerts`](websocket-protocol/events.md#metricsalerts)
- <a id="heal--the-self-healing-repair-loop"></a>[`heal.*` — the self-healing repair loop](websocket-protocol/heal.md#heal--the-self-healing-repair-loop)
- <a id="healstatus"></a>[`heal.status`](websocket-protocol/heal.md#healstatus)
- <a id="healrun"></a>[`heal.run`](websocket-protocol/heal.md#healrun)
- <a id="healdetections"></a>[`heal.detections`](websocket-protocol/heal.md#healdetections)
- <a id="healdismiss"></a>[`heal.dismiss`](websocket-protocol/heal.md#healdismiss)
- <a id="eventscost_by_agent"></a>[`events.cost_by_agent`](websocket-protocol/heal.md#eventscost_by_agent)
- <a id="replanset_config"></a>[`replan.set_config`](websocket-protocol/heal.md#replanset_config)
- <a id="runs"></a>[runs](websocket-protocol/runs.md#runs)
- <a id="runsstart"></a>[`runs.start`](websocket-protocol/runs.md#runsstart)
- <a id="runsresume-runsresumev1"></a>[`runs.resume` (`runs.resume.v1`)](websocket-protocol/runs.md#runsresume-runsresumev1)
- <a id="runscomplete"></a>[`runs.complete`](websocket-protocol/runs.md#runscomplete)
- <a id="runscancel-runscancelv1"></a>[`runs.cancel` (`runs.cancel.v1`)](websocket-protocol/runs.md#runscancel-runscancelv1)
- <a id="runsrecord_model_turn"></a>[`runs.record_model_turn`](websocket-protocol/runs.md#runsrecord_model_turn)
- <a id="runsrecord_turns"></a>[`runs.record_turns`](websocket-protocol/runs.md#runsrecord_turns)
- <a id="runssubscribe"></a>[`runs.subscribe`](websocket-protocol/runs.md#runssubscribe)
- <a id="runsunsubscribe"></a>[`runs.unsubscribe`](websocket-protocol/runs.md#runsunsubscribe)
- <a id="runstraceevent-server--client-notification"></a>[`runs.trace.event` (server → client notification)](websocket-protocol/runs.md#runstraceevent-server--client-notification)
- <a id="runslist"></a>[`runs.list`](websocket-protocol/runs.md#runslist)
- <a id="runsget_trace"></a>[`runs.get_trace`](websocket-protocol/runs.md#runsget_trace)
- <a id="tools"></a>[tools](websocket-protocol/tools.md#tools)
- <a id="toolsregister"></a>[`tools.register`](websocket-protocol/tools.md#toolsregister)
- <a id="toolslist"></a>[`tools.list`](websocket-protocol/tools.md#toolslist)
- <a id="toolsunregister"></a>[`tools.unregister`](websocket-protocol/tools.md#toolsunregister)
- <a id="detached-tool-dispatch-streaming--long-running-epic-c--c2"></a>[Detached tool dispatch (streaming / long-running, EPIC C / C2)](websocket-protocol/tools.md#detached-tool-dispatch-streaming--long-running-epic-c--c2)
- <a id="toolspoll"></a>[`tools.poll`](websocket-protocol/tools.md#toolspoll)
- <a id="toolscancel"></a>[`tools.cancel`](websocket-protocol/tools.md#toolscancel)
- <a id="toolsstreamsubscribe"></a>[`tools.stream.subscribe`](websocket-protocol/tools.md#toolsstreamsubscribe)
- <a id="agents"></a>[agents](websocket-protocol/agents.md#agents)
- <a id="agentsregister_basics"></a>[`agents.register_basics`](websocket-protocol/agents.md#agentsregister_basics)
- <a id="agentslist"></a>[`agents.list`](websocket-protocol/agents.md#agentslist)
- <a id="agentsupsert"></a>[`agents.upsert`](websocket-protocol/agents.md#agentsupsert)
- <a id="agentsinstall"></a>[`agents.install`](websocket-protocol/agents.md#agentsinstall)
- <a id="agentshealth"></a>[`agents.health`](websocket-protocol/agents.md#agentshealth)
- <a id="agentsremove"></a>[`agents.remove`](websocket-protocol/agents.md#agentsremove)
- <a id="agentsstart"></a>[`agents.start`](websocket-protocol/agents.md#agentsstart)
- <a id="agentsstop"></a>[`agents.stop`](websocket-protocol/agents.md#agentsstop)
- <a id="agentsrestart"></a>[`agents.restart`](websocket-protocol/agents.md#agentsrestart)
- <a id="agentswait"></a>[`agents.wait`](websocket-protocol/agents.md#agentswait)
- <a id="agentstail_log"></a>[`agents.tail_log`](websocket-protocol/agents.md#agentstail_log)
- <a id="agentschat"></a>[`agents.chat`](websocket-protocol/agents.md#agentschat)
- <a id="goalsuggest"></a>[`goal.suggest`](websocket-protocol/agents.md#goalsuggest)
- <a id="goalset"></a>[`goal.set`](websocket-protocol/agents.md#goalset)
- <a id="goalstatus"></a>[`goal.status`](websocket-protocol/agents.md#goalstatus)
- <a id="goalclear"></a>[`goal.clear`](websocket-protocol/agents.md#goalclear)
- <a id="agentchat-daemon--agent-reverse-call--agentchatevent"></a>[`agent.chat` (daemon → agent reverse-call) + `agent.chat.event`](websocket-protocol/agents.md#agentchat-daemon--agent-reverse-call--agentchatevent)
- <a id="agentsrequest_update"></a>[`agents.request_update`](websocket-protocol/agents.md#agentsrequest_update)
- <a id="agentspeers"></a>[`agents.peers`](websocket-protocol/agents.md#agentspeers)
- <a id="agentsmessage"></a>[`agents.message`](websocket-protocol/agents.md#agentsmessage)
- <a id="agentsmessagepending"></a>[`agents.message.pending`](websocket-protocol/agents.md#agentsmessagepending)
- <a id="agentsmessageapprove"></a>[`agents.message.approve`](websocket-protocol/agents.md#agentsmessageapprove)
- <a id="agentschatcancel"></a>[`agents.chat.cancel`](websocket-protocol/agents.md#agentschatcancel)
- <a id="agentschatapprove"></a>[`agents.chat.approve`](websocket-protocol/agents.md#agentschatapprove)
- <a id="agentslist_external"></a>[`agents.list_external`](websocket-protocol/agents.md#agentslist_external)
- <a id="how-binary_path-is-resolved"></a>[How `binary_path` is resolved](websocket-protocol/agents.md#how-binary_path-is-resolved)
- <a id="agentsdetect_external"></a>[`agents.detect_external`](websocket-protocol/agents.md#agentsdetect_external)
- <a id="agentsexternal_chat_settings"></a>[`agents.external_chat_settings`](websocket-protocol/agents.md#agentsexternal_chat_settings)
- <a id="agentshealth_external"></a>[`agents.health_external`](websocket-protocol/agents.md#agentshealth_external)
- <a id="agentsinvoke_external"></a>[`agents.invoke_external`](websocket-protocol/agents.md#agentsinvoke_external)
- <a id="assistants"></a>[assistants](websocket-protocol/assistants.md#assistants)
- <a id="assistantsinvoke"></a>[`assistants.invoke`](websocket-protocol/assistants.md#assistantsinvoke)
- <a id="foreman"></a>[foreman](websocket-protocol/foreman.md#foreman)
- <a id="foremanplan"></a>[`foreman.plan`](websocket-protocol/foreman.md#foremanplan)
- <a id="foremanrun"></a>[`foreman.run`](websocket-protocol/foreman.md#foremanrun)
- <a id="multiplayer"></a>[multiplayer](websocket-protocol/multiplayer.md#multiplayer)
- <a id="multiplayerpublish"></a>[`multiplayer.publish`](websocket-protocol/multiplayer.md#multiplayerpublish)
- <a id="multiplayerstart_stage"></a>[`multiplayer.start_stage`](websocket-protocol/multiplayer.md#multiplayerstart_stage)
- <a id="multiplayersubmit_stage"></a>[`multiplayer.submit_stage`](websocket-protocol/multiplayer.md#multiplayersubmit_stage)
- <a id="multiplayerabandon"></a>[`multiplayer.abandon`](websocket-protocol/multiplayer.md#multiplayerabandon)
- <a id="multiplayerlist"></a>[`multiplayer.list`](websocket-protocol/multiplayer.md#multiplayerlist)
- <a id="multiplayerget"></a>[`multiplayer.get`](websocket-protocol/multiplayer.md#multiplayerget)
- <a id="multiplayermerge_check"></a>[`multiplayer.merge_check`](websocket-protocol/multiplayer.md#multiplayermerge_check)
- <a id="fleet"></a>[fleet](websocket-protocol/fleet.md#fleet)
- <a id="fleetinventory"></a>[`fleet.inventory`](websocket-protocol/fleet.md#fleetinventory)
- <a id="fleetcomposite"></a>[`fleet.composite`](websocket-protocol/fleet.md#fleetcomposite)
- <a id="fleetworkerget"></a>[`fleet.worker.get`](websocket-protocol/fleet.md#fleetworkerget)
- <a id="fleetworkerset"></a>[`fleet.worker.set`](websocket-protocol/fleet.md#fleetworkerset)
- <a id="machine"></a>[machine](websocket-protocol/machine.md#machine)
- <a id="machineresources"></a>[`machine.resources`](websocket-protocol/machine.md#machineresources)
- <a id="machinesessions"></a>[`machine.sessions`](websocket-protocol/machine.md#machinesessions)
- <a id="machinesession_disposition"></a>[`machine.session_disposition`](websocket-protocol/machine.md#machinesession_disposition)
- <a id="machineleftovers"></a>[`machine.leftovers`](websocket-protocol/machine.md#machineleftovers)
- <a id="machineleftoversremove"></a>[`machine.leftovers.remove`](websocket-protocol/machine.md#machineleftoversremove)
- <a id="machinesession_turns"></a>[`machine.session_turns`](websocket-protocol/machine.md#machinesession_turns)
- <a id="machinesession_turn_diff"></a>[`machine.session_turn_diff`](websocket-protocol/machine.md#machinesession_turn_diff)
- <a id="machinecapacity"></a>[`machine.capacity`](websocket-protocol/machine.md#machinecapacity)
- <a id="coder"></a>[coder](websocket-protocol/coder.md#coder)
- <a id="coderstart"></a>[`coder.start`](websocket-protocol/coder.md#coderstart)
- <a id="coderconfirm_contract"></a>[`coder.confirm_contract`](websocket-protocol/coder.md#coderconfirm_contract)
- <a id="coderlist"></a>[`coder.list`](websocket-protocol/coder.md#coderlist)
- <a id="session_summary"></a>[`session_summary`](websocket-protocol/coder.md#session_summary)
- <a id="coderwatch--coderunwatch"></a>[`coder.watch` / `coder.unwatch`](websocket-protocol/coder.md#coderwatch--coderunwatch)
- <a id="codersession_changed-notification"></a>[`coder.session_changed` (notification)](websocket-protocol/coder.md#codersession_changed-notification)
- <a id="coderrefresh_review"></a>[`coder.refresh_review`](websocket-protocol/coder.md#coderrefresh_review)
- <a id="coderrevise_contract"></a>[`coder.revise_contract`](websocket-protocol/coder.md#coderrevise_contract)
- <a id="already-happened-errors-confirm--approve--revise"></a>[Already-happened errors (confirm / approve / revise)](websocket-protocol/coder.md#already-happened-errors-confirm--approve--revise)
- <a id="coderget"></a>[`coder.get`](websocket-protocol/coder.md#coderget)
- <a id="codersubscribe--coderunsubscribe"></a>[`coder.subscribe` / `coder.unsubscribe`](websocket-protocol/coder.md#codersubscribe--coderunsubscribe)
- <a id="coderrespond"></a>[`coder.respond`](websocket-protocol/coder.md#coderrespond)
- <a id="coderapprove_merge"></a>[`coder.approve_merge`](websocket-protocol/coder.md#coderapprove_merge)
- <a id="codercancel"></a>[`coder.cancel`](websocket-protocol/coder.md#codercancel)
- <a id="coderdiscuss"></a>[`coder.discuss.*`](websocket-protocol/coder.md#coderdiscuss)
- <a id="managed-projects-coderprojects"></a>[Managed projects (`coder.projects.*`)](websocket-protocol/coder.md#managed-projects-coderprojects)
- <a id="declagents"></a>[declagents](websocket-protocol/declagents.md#declagents)
- <a id="voice"></a>[voice](websocket-protocol/voice.md#voice)
- <a id="voiceprepare_parakeet"></a>[`voice.prepare_parakeet`](websocket-protocol/voice.md#voiceprepare_parakeet)
- <a id="voiceprepare_diarizer"></a>[`voice.prepare_diarizer`](websocket-protocol/voice.md#voiceprepare_diarizer)
- <a id="voicetranscribe_streamstart"></a>[`voice.transcribe_stream.start`](websocket-protocol/voice.md#voicetranscribe_streamstart)
- <a id="voicetranscribe_streampush"></a>[`voice.transcribe_stream.push`](websocket-protocol/voice.md#voicetranscribe_streampush)
- <a id="voicetranscribe_streamstop"></a>[`voice.transcribe_stream.stop`](websocket-protocol/voice.md#voicetranscribe_streamstop)
- <a id="voicetts_streamstart"></a>[`voice.tts_stream.start`](websocket-protocol/voice.md#voicetts_streamstart)
- <a id="voicetts_streamcancel"></a>[`voice.tts_stream.cancel`](websocket-protocol/voice.md#voicetts_streamcancel)
- <a id="voicetts_streamlist"></a>[`voice.tts_stream.list`](websocket-protocol/voice.md#voicetts_streamlist)
- <a id="voicesessionslist"></a>[`voice.sessions.list`](websocket-protocol/voice.md#voicesessionslist)
- <a id="voiceproviderslist"></a>[`voice.providers.list`](websocket-protocol/voice.md#voiceproviderslist)
- <a id="voiceenroll_speaker"></a>[`voice.enroll_speaker`](websocket-protocol/voice.md#voiceenroll_speaker)
- <a id="voicelist_enrollments"></a>[`voice.list_enrollments`](websocket-protocol/voice.md#voicelist_enrollments)
- <a id="voiceremove_enrollment"></a>[`voice.remove_enrollment`](websocket-protocol/voice.md#voiceremove_enrollment)
- <a id="voicedispatch_turn"></a>[`voice.dispatch_turn`](websocket-protocol/voice.md#voicedispatch_turn)
- <a id="voicecancel_turn"></a>[`voice.cancel_turn`](websocket-protocol/voice.md#voicecancel_turn)
- <a id="voiceprewarm_turn"></a>[`voice.prewarm_turn`](websocket-protocol/voice.md#voiceprewarm_turn)
- <a id="inference"></a>[inference](websocket-protocol/inference.md#inference)
- <a id="inferenceregister_runner"></a>[`inference.register_runner`](websocket-protocol/inference.md#inferenceregister_runner)
- <a id="inferencerunnerevent"></a>[`inference.runner.event`](websocket-protocol/inference.md#inferencerunnerevent)
- <a id="inferencerunnercomplete"></a>[`inference.runner.complete`](websocket-protocol/inference.md#inferencerunnercomplete)
- <a id="inferencerunnerfail"></a>[`inference.runner.fail`](websocket-protocol/inference.md#inferencerunnerfail)
- <a id="inferencerunnerinvoke-server--client-notification"></a>[`inference.runner.invoke` (server → client notification)](websocket-protocol/inference.md#inferencerunnerinvoke-server--client-notification)
- <a id="voiceturn-event-taxonomy"></a>[`voice.turn.*` event taxonomy](websocket-protocol/inference.md#voiceturn-event-taxonomy)
- <a id="workflow"></a>[workflow](websocket-protocol/workflow.md#workflow)
- <a id="workflowrun"></a>[`workflow.run`](websocket-protocol/workflow.md#workflowrun)
- <a id="workflowchain"></a>[`workflow.chain`](websocket-protocol/workflow.md#workflowchain)
- <a id="workflowresume"></a>[`workflow.resume`](websocket-protocol/workflow.md#workflowresume)
- <a id="workflowlist_paused"></a>[`workflow.list_paused`](websocket-protocol/workflow.md#workflowlist_paused)
- <a id="workflowverify"></a>[`workflow.verify`](websocket-protocol/workflow.md#workflowverify)
- <a id="workflowbuild_automation"></a>[`workflow.build_automation`](websocket-protocol/workflow.md#workflowbuild_automation)
- <a id="builderbuild"></a>[`builder.build`](websocket-protocol/workflow.md#builderbuild)
- <a id="top-level-no-namespace"></a>[Top-level (no namespace)](websocket-protocol/top-level.md#top-level-no-namespace)
- <a id="verify"></a>[`verify`](websocket-protocol/top-level.md#verify)
- <a id="verifymonte_carlo"></a>[`verify.monte_carlo`](websocket-protocol/top-level.md#verifymonte_carlo)
- <a id="permission--the-permission-tier-safety-governor-survey-343-525"></a>[`permission.*` — the permission-tier safety governor (survey §3.4.3, §5.2.5)](websocket-protocol/top-level.md#permission--the-permission-tier-safety-governor-survey-343-525)
- <a id="agent_permissions--per-agent-approval-policy-ws-only"></a>[`agent_permissions.*` — per-agent approval policy (WS-only)](websocket-protocol/top-level.md#agent_permissions--per-agent-approval-policy-ws-only)
- <a id="infer"></a>[`infer`](websocket-protocol/top-level.md#infer)
- <a id="infercancel"></a>[`infer.cancel`](websocket-protocol/top-level.md#infercancel)
- <a id="inferdeadline"></a>[`infer.deadline`](websocket-protocol/top-level.md#inferdeadline)
- <a id="infer_stream"></a>[`infer_stream`](websocket-protocol/top-level.md#infer_stream)
- <a id="imagegenerate"></a>[`image.generate`](websocket-protocol/top-level.md#imagegenerate)
- <a id="videogenerate"></a>[`video.generate`](websocket-protocol/top-level.md#videogenerate)
- <a id="embed"></a>[`embed`](websocket-protocol/top-level.md#embed)
- <a id="classify"></a>[`classify`](websocket-protocol/top-level.md#classify)
- <a id="tokenize"></a>[`tokenize`](websocket-protocol/top-level.md#tokenize)
- <a id="detokenize"></a>[`detokenize`](websocket-protocol/top-level.md#detokenize)
- <a id="lattice"></a>[lattice](websocket-protocol/lattice.md#lattice)
- <a id="latticejoin"></a>[`lattice.join`](websocket-protocol/lattice.md#latticejoin)
- <a id="latticeleave"></a>[`lattice.leave`](websocket-protocol/lattice.md#latticeleave)
- <a id="latticenodes"></a>[`lattice.nodes`](websocket-protocol/lattice.md#latticenodes)
- <a id="latticefind"></a>[`lattice.find`](websocket-protocol/lattice.md#latticefind)
- <a id="latticewait"></a>[`lattice.wait`](websocket-protocol/lattice.md#latticewait)
- <a id="latticerequests"></a>[`lattice.requests`](websocket-protocol/lattice.md#latticerequests)
- <a id="latticerespond"></a>[`lattice.respond`](websocket-protocol/lattice.md#latticerespond)
- <a id="latticeclaim"></a>[`lattice.claim`](websocket-protocol/lattice.md#latticeclaim)
- <a id="latticerelease"></a>[`lattice.release`](websocket-protocol/lattice.md#latticerelease)
- <a id="latticeclaims"></a>[`lattice.claims`](websocket-protocol/lattice.md#latticeclaims)
- <a id="latticeconnectinvite"></a>[`lattice.connect.invite`](websocket-protocol/lattice.md#latticeconnectinvite)
- <a id="latticeconnectinspect"></a>[`lattice.connect.inspect`](websocket-protocol/lattice.md#latticeconnectinspect)
- <a id="latticeconnectaccept"></a>[`lattice.connect.accept`](websocket-protocol/lattice.md#latticeconnectaccept)
- <a id="latticeconnectconfirm"></a>[`lattice.connect.confirm`](websocket-protocol/lattice.md#latticeconnectconfirm)
- <a id="latticeconnections"></a>[`lattice.connections`](websocket-protocol/lattice.md#latticeconnections)
- <a id="latticeconnectshare"></a>[`lattice.connect.share`](websocket-protocol/lattice.md#latticeconnectshare)
- <a id="latticeconnectlabel"></a>[`lattice.connect.label`](websocket-protocol/lattice.md#latticeconnectlabel)
- <a id="latticedisconnect"></a>[`lattice.disconnect`](websocket-protocol/lattice.md#latticedisconnect)
- <a id="latticeknock"></a>[`lattice.knock`](websocket-protocol/lattice.md#latticeknock)
- <a id="latticeknocks"></a>[`lattice.knocks`](websocket-protocol/lattice.md#latticeknocks)
- <a id="latticeknockaccept"></a>[`lattice.knock.accept`](websocket-protocol/lattice.md#latticeknockaccept)
- <a id="latticeknockdecline"></a>[`lattice.knock.decline`](websocket-protocol/lattice.md#latticeknockdecline)
- <a id="latticeknockwithdraw"></a>[`lattice.knock.withdraw`](websocket-protocol/lattice.md#latticeknockwithdraw)
- <a id="latticeknocksettings"></a>[`lattice.knock.settings`](websocket-protocol/lattice.md#latticeknocksettings)
- <a id="latticeknockblock"></a>[`lattice.knock.block`](websocket-protocol/lattice.md#latticeknockblock)
- <a id="latticedirectory"></a>[`lattice.directory`](websocket-protocol/lattice.md#latticedirectory)
- <a id="latticehostedapprovals"></a>[`lattice.hosted.approvals`](websocket-protocol/lattice.md#latticehostedapprovals)
- <a id="latticehostedapprove"></a>[`lattice.hosted.approve`](websocket-protocol/lattice.md#latticehostedapprove)
- <a id="latticerelayprobe"></a>[`lattice.relay.probe`](websocket-protocol/lattice.md#latticerelayprobe)
- <a id="latticeorgstatus"></a>[`lattice.org.status`](websocket-protocol/lattice.md#latticeorgstatus)
- <a id="latticeorgattest"></a>[`lattice.org.attest`](websocket-protocol/lattice.md#latticeorgattest)
- <a id="latticeorgrevoke"></a>[`lattice.org.revoke`](websocket-protocol/lattice.md#latticeorgrevoke)
- <a id="latticeorgpolicy"></a>[`lattice.org.policy`](websocket-protocol/lattice.md#latticeorgpolicy)
- <a id="latticeorggrant"></a>[`lattice.org.grant`](websocket-protocol/lattice.md#latticeorggrant)
- <a id="latticeorgrules"></a>[`lattice.org.rules`](websocket-protocol/lattice.md#latticeorgrules)
- <a id="latticeorgruleadd"></a>[`lattice.org.rule.add`](websocket-protocol/lattice.md#latticeorgruleadd)
- <a id="latticeorgruleremove"></a>[`lattice.org.rule.remove`](websocket-protocol/lattice.md#latticeorgruleremove)
- <a id="peerscert_status"></a>[`peers.cert_status`](websocket-protocol/lattice.md#peerscert_status)
- <a id="peerscert_conflict_clear"></a>[`peers.cert_conflict_clear`](websocket-protocol/lattice.md#peerscert_conflict_clear)
- <a id="hostevent"></a>[`host.event`](websocket-protocol/host.md#hostevent)
- <a id="browsersignin_needed--browsersignin_resolved"></a>[`browser.signin_needed` / `browser.signin_resolved`](websocket-protocol/host.md#browsersignin_needed--browsersignin_resolved)
- <a id="browserhandoff_needed--browserhandoff_resolved"></a>[`browser.handoff_needed` / `browser.handoff_resolved`](websocket-protocol/host.md#browserhandoff_needed--browserhandoff_resolved)
- <a id="voiceevent"></a>[`voice.event`](websocket-protocol/voice.md#voiceevent)
- <a id="coderevent"></a>[`coder.event`](websocket-protocol/coder.md#coderevent)
- <a id="codersession_changed"></a>[`coder.session_changed`](websocket-protocol/coder.md#codersession_changed)
- <a id="coderdiscussevent"></a>[`coder.discuss.event`](websocket-protocol/coder.md#coderdiscussevent)
- <a id="notes-1"></a>[Notes](#notes)
<!-- ws-protocol:moved-anchors:end -->

{% endraw %}
