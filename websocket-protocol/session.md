{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### session

#### `session.prove`
- **Params**: `{ nonce: string, key: "host" | "daemon", port?: number }`. `nonce` is 32 to 128 hex characters the caller just generated. `port` is the loopback port the caller dialed directly; a caller behind a bridge, tunnel or remote endpoint leaves it out.
- **Returns**: `{ proof: string }`, the lowercase hex of `HMAC-SHA256(<that key>, "car-daemon-proof/v2\n" + port + "\n" + nonce)`, with `port` empty when none was sent.
- **Errors**: a bad `nonce`, `key` or `port`; a `port` this daemon isn't listening on; or a key this daemon doesn't hold (`--no-auth`, no host key).
- Answered before `session.auth` on an unauthenticated connection, which stays open. It grants nothing and does not authenticate. A host sends it on the connection it is about to authenticate, checks the proof against the key it read from disk (and the port, when it sent one), and sends `session.auth` with that key only on a match. A program squatting on the daemon port can't produce the proof itself. If it relays a port-bound challenge to a real daemon listening on another port, that daemon refuses it, and dropping or rewriting `port` makes the host's check fail (car#3658). CarHost binds the port on a direct `ws://` loopback connection, where a squatter would sit. Through a bridge or remote endpoint (`CAR_DAEMON_URL`) a relay looks like the bridge itself, so the proof binds the key only and that endpoint keeps working. A loopback port forward (`ssh -L`, `docker -p`, a socat bridge) that CarHost dials as `ws://127.0.0.1:<other port>`, `ws://localhost:…` or `ws://[::1]:…` is refused by design: on loopback it is indistinguishable from a squatter relaying to the real daemon. Dial such a forward by any other name for this Mac (its hostname, or an `/etc/hosts` alias), which CarHost treats as a bridge. The Windows tray does the same on every connection and reconnect. It dials only `ws://127.0.0.1:<port>`, so its proof is always bound to that port, and it sends no key when the reply is missing, an error, or the wrong proof (car#4064).

#### `session.init`
- **Params**: `SessionInitRequest` — `{ client_id: string, tools?: ToolDefinition[], policies?: PolicyDefinition[] }`
- **Returns**: `{ session_id: string, tools_registered: number, policies_registered: number }`
- `client_id` is **required** and was missing from this line in earlier
  revisions; a payload without it is rejected before any tool is registered.
  `tools` and `policies` both default to empty.
- A policy whose `rule` the daemon does not accept is skipped without an
  error: it is not registered and is not counted in `policies_registered`.
  Compare `policies_registered` with the number you sent to detect it, or
  register each one with `policy.register`, which refuses an unsupported rule.
- Initializes the per-session runtime. **Optional** — only required if the
  client wants to pre-declare tools or policies in a single batch.
  Connections that use only daemon-side capabilities (inference,
  memory, browser, A2UI, meeting, etc.) can skip `session.init`
  entirely and start calling those methods directly after
  `session.auth`. The first method that needs runtime state lazily
  creates an empty session.
- The required first frame is `session.auth` (auth handshake);
  `session.init` is the second frame *only when needed*. Lifecycle
  agents that don't expose tools through the daemon's executor
  typically skip this call.
- `session.auth { token, agent_id }` authenticates as a supervised agent. An agent may hold more than one session: the supervised process's own connection is its **attachment** (the one `agents.chat` reverse-calls route to), and a later valid attach takes it over. A process running inside the agent's shell, such as the `car` CLI, sends `attach: false` with the same credential and gets an ADDITIONAL session with the same scope and method allowlist. It never replaces the attachment, and closing it detaches nothing and ends none of the agent's chat sessions.
- **Memory at sign-in.** `session.auth` with an `agent_id` or a `memory_namespace` waits at most one second for the login's synced data, and not at all while CAR is still loading it after a start. If it is not ready by then, or adding it fails, the session begins with the memory saved on this machine. Synced facts and skills that are still on their way are added to the same memory once they are read (car#15353, car#16115). Requests that write to that memory still wait for them.
- A supervised agent receives a boolean `caller_proof_required` in its authenticated reply. CAR derives it from the registered launch command and host declaration. For supervised agents without a named coding-session enrollment, a true value requires a per-call hook voucher. A false value leaves locally observed proof requirements in force. If an older daemon omits the field, a recognized or declared session host keeps its caller policy. An unknown host requires a CAR update and restart or a declaration of the wrapper’s actual host. An unclassified supervised agent needs one successful authentication before it can read queued mail during an outage. A changed value on reconnect requires a fresh collaboration session.
- **Mail receipts.** A successful agent `session.auth` reply carries `mail_receipts: true` when every mail reader this daemon serves (collaboration posts, the session mailbox, live peer requests and replies) leaves mail unread until the reader acknowledges the receipt a read returned. A daemon that does not send it is older and may mark mail read, or remove it, on the read itself. The collaboration MCP server reads this field on every connect, and against a daemon without it refuses `peer_inbox`'s stored read, `collab_read`, `collab_conversation` with `mark_read: true` and `lattice_wait` with `reason: "daemon_needs_upgrade"`, reading and marking nothing (CAR-993). The field is additive and the wire version is unchanged.
- **A registration that changed while authenticating.** A connection attaches only as the registration of the agent its token named. When the agent is removed, or removed and enrolled again (for another account, the same account or another org), while its `session.auth` is still running (for an org work context, during Parslee's membership check, which can take seconds), the call is refused with `-32003`, `data.reason: "registration_changed"`, nothing is attached, and the connection is left as it was before the call. Reconnect with the agent's current token.
- **Supersession.** One connection per agent holds the attachment. A later `session.auth` with the same `agent_id` and token and without `attach: false` **supersedes** the earlier connection silently: the daemon logs "superseding stale agent attach claim", routes the agent's reverse calls (`agent.chat`, `agent.peer_message`) to the new connection only, and the old socket stays open but no longer owns the agent — its node calls (`lattice.join`, `.leave`, `.nodes`, `.find`, `.claim`, `.release`, `.claims`, `.wait`, `.inbox`) are refused with "this connection no longer owns agent `<id>`; a newer attach superseded it" (calls authorized by the agent's credential and spec alone, such as a delegate's `lattice.requests`, still work, as they do from an `attach: false` session), and handlers it registered receive nothing. This bites a supervised process that opens two clients with the inherited `CAR_AGENT_ID`/`CAR_AGENT_TOKEN`: in Node, constructing the native binding attaches as the agent, so a WebSocket client the process opened earlier with the same credentials stops receiving `agent.chat`, and CarHost chat then reports "no agent.chat handler registered on this agent". Keep one attached client per agent and register every handler on it (`registerChatHandler`, `registerDaemonHandler`), or open the other clients with `attach: false` (`new CarRuntime({ additional: true })` in Node, `CarRuntime(additional=True)` in Python, `DaemonClient::additional()` in Rust). A connection's own `agent_id` does not change when it is superseded, so a client that needs to know reads the refusal, or re-authenticates.
- `session.auth { agent_id: "contract-check-…", token }` authenticates with the credential a `car code` contract check is handed when its whole command is literal `car fleet test|build|check|clippy` invocations, optionally after a plain `cd <dir>` (the check runner sets `CAR_AGENT_ID`, `CAR_AGENT_TOKEN` and `CAR_DAEMON_URL` for that check only, and the check sandbox admits this daemon's WebSocket port for it). The credential is minted when the check starts and revoked when it ends. Its only method is `fleet.build_job`, for a `build`, `test`, `check` or `clippy` job whose `directory` is inside the check's own worktree; the daemon always runs it as a remote-only job, refuses `device: "local"`, and refuses any other request field (such as `sender_account` or `scheduled_work`). Every other method is refused with `agent_method_not_allowed`, and the connection cannot `session.auth` again (`-32003` `contract_check_session_bound`).
- An outside `orchestrator` credential (`car_oc_…`) is never accepted here: `session.auth` refuses any `car_oc_` value other than a live `tenant` credential presented as `{ token }` (without `host_token`, `agent_id`, `consumer_id`, `browser_ticket`, or `memory_namespace`) with `-32003` `outside_credential_on_private_port` (or `credential_revoked` / `credential_expired` for a revoked or expired `tenant` credential). Outside `orchestrator` credentials work only on the public door, where the session is bound to the credential before its first frame and `session.auth` is refused (`-32003` `credential_session_bound`); see [credentials](credentials.md#credentials).
- **`session.auth { token: "car_oc_…" }` — the tenant credential session (car#5037).** Presenting a live `CredentialKind::Tenant` token binds the session's tenant from the stored credential record (`{ ok: true, auth_enabled: true, role: "tenant", tenant_id }`), never setting host or operator authority. Passing a `tenant_id` that differs from the credential's tenant is refused (`tenant_mismatch`), passing `memory_namespace` is refused (`tenant_namespace_not_allowed`), and re-authenticating on the same connection is refused (`credential_session_bound`). Every subsequent frame checks credential liveness (closing on revocation or expiry) and admits only the closed `TENANT_METHODS` list (`server.handshake`, `server.schema`, tenant-scoped `memory.*`, `skill.find`, `skill.report`, and `state.*`); any other method is refused with `-32003` `not_on_credential_list`.
- **A tenant comes only from a tenant credential (car#5037).** No caller-stated tenant sets scope: a `tenant_id` on `session.auth` (unless an agent's work context already names that org), a per-request `tenant_id` or `tenant`, a `tenant_id` inside `memory.evaluate` cases, `memory.maintain` or `infer`'s `memory_intervention`, and an `X-Car-Tenant-Id` header on `/mcp` are each refused with `-32003` (`/mcp`: `-32602`) and `data.reason: "tenant_requires_credential"` on a connection whose tenant does not come from a credential. On a tenant-credential connection a value equal to its tenant is accepted and a different one is refused. A connection with the daemon token, the host token or no auth that states no tenant keeps the unscoped, all-tenant view.
- **`session.auth { browser_ticket }` — the dashboard session.** A browser signed in to the dashboard (see [ui](ui.md#ui)) opens `ws://127.0.0.1:<dashboard port>/ws` — the dashboard's own port, never the WebSocket port — gets a single-use ticket from `POST /sign-in`, and sends `session.auth { browser_ticket: "<ticket>" }` as its first credential. A ticket lives 30 seconds and works once. The reply is `{ ok: true, auth_enabled: true, role: "dashboard", key: "<browser key id>" }`. Refusals are all `-32003` with a `reason`:
  - `browser_ticket_off_dashboard` — sent on any listener other than the dashboard port's `/ws`.
  - `browser_ticket_invalid` — the params are not exactly `{ browser_ticket: string }`, the ticket is unknown, used, expired, or older than the last sign-out, or the daemon serves no dashboard sign-in.
  - `browser_ticket_after_auth` — the connection already authenticated another way.
  - `dashboard_session_bound` — a later `session.auth` on a connection already bound to a browser sign-in.

  A dashboard session is its own principal. It is never the host or the operator, it is bound to no agent, and it cannot re-authenticate. It may call only the methods on the generated dashboard list (`car-server-core/src/dashboard_methods.txt`, derived from the page) plus `server.handshake`; any other method is refused before dispatch with `-32003` reason `not_on_dashboard_list`. Binary frames (the PCM audio push) are never admitted for a dashboard session: they are dropped unread. When the browser signs out (`ui.sign_out`, `car ui --sign-out`, or the dashboard port moving), every live dashboard session is closed with WebSocket close code `4005`, including sessions held by a second daemon on the same `CAR_HOME` within about 5 seconds.

#### `session.clear_halt`
- **Params**: `{}`
- **Returns**: `{ cleared: boolean, halted: false }`
- **Packaged clients**: `HostClient.sessionClearHalt` / `session_clear_halt` uses the runtime's existing connection and never loads a host token or authenticates a new connection. It fails unless the caller has already explicitly authenticated that same connection as host. It cannot clear another runtime's latch; ordinary clients recover by reconnecting.
- Clears the terminal-tool-failure latch on this exact WebSocket connection. The caller must have authenticated this connection with `session.auth { host_token }`; ordinary authenticated clients are rejected. `cleared` is false when the latch was already clear. Reconnect is the ordinary client recovery path and starts with a fresh, clear latch; this method does not alter or synthesize a durable run outcome.

#### `session.cancel`
- **Params**: `{ id: number | string }`
- **Returns**: `{ cancelled: boolean }`
- Ends a request this same connection sent that is still waiting, so a client that gives up on a long wait does not leave it running on the daemon until its timeout. Only `collab.wait` and `lattice.wait` can be cancelled: they change nothing while they wait, so ending one early loses nothing. `cancelled` is false when no such request of this connection is waiting (it already answered, or it is another method). A cancelled request gets no reply. `id` is the `id` of the original request. A request from another connection can't be named. The Rust daemon client (`car-daemon-client`) sends it by itself when a `collab.wait` or `lattice.wait` call is dropped before its reply, which is how a cancelled `collab_wait` in `car-mcp --collaboration` reaches the daemon (car#5162). The Node and Python packages expose the generated `sessionCancel` / `session_cancel` wrapper, which can cancel only the runtime's own requests.

#### `session.bindSubstrate`
- **Params**: `{ connector: string }` — the slug of an already-connected MCP connector (see `connectors.add` / `connectors.list`).
- **Returns**: `{ bound: true, substrate: string }` — `substrate` is the bound environment's name (the connector slug).
- Binds **this** session's runtime to the *execution substrate* of an
  already-connected MCP connector (`docs/execution-substrate.md`, phase 3).
  After binding, the session's commodity built-ins
  (`read_file`/`write_file`/`edit_file`/`list_dir`/`find_files`/`grep_files`)
  execute on the **connector's environment** (e.g. a VM bridge) instead of
  the WS client/host, so they co-locate with that session's `mcp_{slug}_*`
  tools — one coherent environment, no host/VM split.
- The built-in file tools keep their standard contract on the bound substrate:
  `read_file` returns line-numbered (`cat -n`) content, and `edit_file`/
  `write_file`-over-existing require the session to have read the path first
  (read-before-edit + staleness guard). A paged read supports a unique targeted
  edit; replace-all edits and whole-file overwrite or append need a fresh
  unpaged read. Only *where* they act changes.
- **Opt-in and per-session.** A session that never calls this keeps the
  historic composition: a default `LocalSubstrate` plus the
  MCP-routes-then-WS-client fallback. Every existing consumer (GUI,
  A2A-over-WS, connectors-as-tools, coder) is unaffected by default. This
  method does **not** change connector `mcp_{slug}_*` routing or the WS tool
  callback for non-built-in names — only the six bare built-in names are
  redirected to the bound substrate.
- **Errors** with `connector '<slug>' is not connected` if the named
  connector has not been dialed; the session's substrate is left unchanged.

#### `session.bindSandbox`
- **Params**: `{ working_dir: string, image?: string, network?: string, memory?: string, cpus?: string, pids_limit?: number, command_timeout_secs?: number }` — `command_timeout_secs` must be ≥ 1; a command that reaches it is stopped inside the container with every process it started, then fails with `command timed out after <N>s`. When CAR cannot confirm the stop (Docker does not answer, or a process detached itself from the command), the error adds `it may still be running in the container`
- **Returns**: `{ bound: true, substrate: string }` — `substrate` is `docker:<image>`.
- Binds **this** session's runtime to a **Docker-sandboxed execution
  environment** (D1). After binding, the session's commodity built-ins
  (`shell`/`read_file`/`write_file`/`edit_file`/`list_dir`/`find_files`/
  `grep_files`) execute **inside a hardened container** whose `/workspace`
  is a bind-mount of `working_dir` — the mount namespace is the host
  boundary, so a path can never reach host files outside the workspace.
  The file built-ins keep their standard contract inside the container:
  line-numbered `read_file` output and the read-before-edit + staleness guard
  on `edit_file`/`write_file`, including the unpaged-read requirement for
  whole-file mutations and replace-all edits.
- **Default-secure posture (D3)**: `--network none` (no egress — opt in
  with `network: "bridge"` or a Docker network name, D2), memory `512m`,
  `pids_limit` 256, `cpus` 1.0, all Linux capabilities dropped,
  no-new-privileges. Every knob is overridable per bind; the DEFAULTS are
  the hardened ones. Default image `python:3.11-slim`.
- **Preflight-first, no silent fallback**: Docker and the image are
  preflighted before anything is bound. A host without a running Docker
  daemon (or an unpullable image) gets the preflight's actionable error —
  the daemon never silently substitutes unsandboxed host execution for the
  requested sandbox (that would be a security downgrade the caller can't
  see).
- **Not available to supervised agents** (agent-token sessions;
  Parslee-ai/car#480): `bindSandbox` mounts an arbitrary host `working_dir`
  read-write into a container the caller drives via shell. For an ordinary
  host/CLI client that's no escalation (its process already has user-level FS
  access), but a supervised, app-level-confined agent could use it to
  bind-mount any host directory (`/`, `~/.ssh`) — a confinement escape. Such a
  session is refused with a clear error.
- Same opt-in/per-session semantics as `session.bindSubstrate`: non-built-in
  tool names keep the WS callback path; only the substrate-owned built-ins
  are redirected into the container.

#### `session.policy.open`
- **Params**: `{}`
- **Returns**: `{ session_id: string }`
- Open a new in-runtime policy-scoping session and return its opaque id. Distinct from the WebSocket-connection session created by `session.init` — this is a sub-context within that connection's runtime, used to layer per-context deny rules on top of global policies. Hosts that drive multiple concurrent agent contexts (IDE per-project rules, multi-tenant servers) call this once per context. The id is consumed by `policy.register { ..., session_id }` and `proposal.submit { ..., session_id }`. See `docs/proposals/per-session-policy-scoping.md`.

#### `session.policy.close`
- **Params**: `{ session_id: string }`
- **Returns**: `{ closed: boolean }`
- Close a previously-opened policy session and drop every policy scoped to it. Returns `true` if the session existed; `false` if it didn't (already closed, never opened, etc.). Idempotent in effect.

- **Methods a walled agent may call (Linux).** A session bound to a supervised agent on Linux is default-denied. Of the `operator`-role methods (see `capabilities.list`) it may call only a short list that names no path, repo, command, output path or model name. `agent`- and `owner`-role methods stay callable except `agents.invoke_external`, `agents.chat`, `evolution.run`, `host.resolve_approval` and `sync.*` (a work context keeps its own private-store `sync.*` methods). The one exception: the owner assistant bound with `conversation.assistant.bind` may call `host.resolve_approval`, under the per-row walled refusals that method documents (car#7362). `host`-role methods get `this operation requires the host-management role` even when no host token is installed; `operator_only` methods keep their own refusal. Anything else, including a name the role table does not know, is refused before dispatch with `-32003`, `data.reason: "walled_agent_default_deny"` (`-32601` for an unknown name) and `<method> is not available to a supervised agent: …`, and the refusal is logged. A work context or a `method_allowlist` can only narrow this. Exempt: the Mac, host / operator / CLI sessions and CAR's own assistant, which is recognised by the binary the daemon registered for it, not by its id. `agents.invoke_external` is refused to a walled agent; a `dedup` stage in a walled agent's `workflow.run` / `workflow.chain` is refused, as is a `proposal.submit` that names an operator connector tool. `a2ui.apply` from a walled agent may only touch surfaces that agent created.

{% endraw %}
