{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### fleet

One composite view of every CAR instance this daemon can reach — their agents,
capabilities, and models — plus the enrollment that lets `foreman.run` farm
subtasks across them.

`agents.peers` answers *who* is out there; `discovery.resolve` ranks services
against a need. `fleet.*` answers what the reachable machines can actually do,
folded so one row names every instance that offers it. That is the input a
placement decision needs, and it is what was missing when "farm this subtask
out" could only ever mean "to this machine".

Transport and trust are unchanged: remote reads and dispatches ride the existing
peer-signature-authenticated A2A listener (`--a2a-bind`), a LAN-discovered host
stays a visible candidate until an operator promotes it with `a2a.peers.add`,
and the merge-verify gate never leaves the orchestrating host.

#### `fleet.inventory`
- **Params**: none.
- **Returns**: `InstanceInventory { schema_version, instance: { name, kind: "local", source, version, platform }, fidelity: "full", error?, agents: [{ id, kind, display_name?, status?, capability?, addressable }], capabilities: [{ name, kind, description?, tags }], models: [{ id, kind: "local"|"cloud", provider?, available, context_window?, capabilities }], worker?: WorkerProfile, capacity?: { rating: "plenty"|"tight"|"overloaded", sampled_at_ms }, collected_at_ms }`.
  - `capacity` is this instance's own load rating (see [`machine.capacity`](machine.md#machinecapacity)): the rating and when it was sampled, never the raw numbers. Absent when the instance does not report one (an older CAR, a card-only or unreachable peer, a sampler that has not run or has gone stale) — unknown, never `overloaded`.
  - `agents[].kind` is one of `assistant`, `attached`, `supervised`, `declarative`, `external_cli`. `addressable` mirrors `agents.peers`' rule that an external CLI can message CAR while it runs but has no inbox.
  - `capabilities[].kind` is one of `tool`, `skill`, `connector`, `a2a_skill`. Tools come from the calling session's runtime (so a client's own `tools.register`ed tools appear); skills come from its memory graph and are capped at 200 rows.
  - `error` is present when this instance's `declagents.json` cannot be read or parsed (an empty or whitespace-only file is an empty registry, not an error): the declarative agents are left out, the rest of the report is real, and the message names the file only, never its local path.
- This is the same report peers receive over A2A, plus the session's own tools and skills.
- **Refused to a supervised agent.** The report lists every agent on this CAR, so there are no "own rows" to give: a session bound to a supervised agent (`session.auth { agent_id, token }`) gets `fleet.inventory is not available to a supervised agent: …`, on every platform, and the refusal is logged. Host sessions, the daemon-token operator and the CLI are unchanged.
- **FFI**: `fleetInventory()` (Node) / `fleet_inventory()` (Python).

#### `fleet.composite`
- **Params**: `{ include_remote?: boolean, timeout_ms?: number }` — `include_remote` defaults to `true`; `timeout_ms` (default `10000`) bounds **each peer individually**.
- **Returns**: `FleetComposite { schema_version, generated_at_ms, self_name, instances: [InstanceInventory], agents: [{ id, kind, instances: [string], capability? }], capabilities: [{ name, kind, instances: [string], description? }], models: [{ id, kind, provider?, instances: [string], available_on: [string], max_context_window? }], workers: [{ instance, kind, adapters: [string], max_parallel, repo_root_commits: [string], capacity?: "plenty"|"tight"|"overloaded" }], totals: { instances, reachable_instances, full_instances, agents, capabilities, models, workers, worker_slots } }`.
  - Rollups are **by identity across instances**: the same tool on four machines is one capability row naming four instances, and `totals` counts distinct things, not the sum of the per-instance counts.
  - A model served from local weights on one host and through a hosted API on another stays **two rows** (`kind` is part of the key) — different cost, latency, and failure modes, and a router picks between them. `available_on` is the subset that can serve it now; listed-but-unavailable says where a download or a login would unlock capacity.
  - A CAR discovered on the local network and not otherwise known is a row with `source: "lan"` and `fidelity: "unreachable"`; its `error` says anyone can advertise any name and how to knock or promote it. When its advertised name matches one of your own devices that is unreachable at its known address, `error` instead says it may be that device at a new address and is listed once the new address syncs: the advertisement never moves a known device's address and grants nothing.
  - An instance that could not be read is still a row, with `fidelity: "unreachable"` and an `error` naming the reason. A peer that answered only its public agent card is `fidelity: "card_only"`: its capabilities are real, and its empty agent/model lists mean **unknown, not none**. An instance that answered itself but could not read part of its own inventory (a damaged `declagents.json`, say) is `fidelity: "partial"`, with `error` naming what was unreadable: the rows present are real, and an empty list is unknown, not none (car#2666). A LAN host that has not been promoted appears as unreachable with the promotion instruction as its reason. A `fidelity: "full"` report can still carry `error` when that instance's declarative agent registry could not be read; its built agents are then missing from the row, not absent.
  - **Stale device-identity alias retirement** (#6443): `instances[].instance` carries `device_fingerprint` when the peer's device key is known. Across sync accounts and adopted history, older or adopted endpoint announcements sharing the same device key are retired in favor of the newest self-authored announcement before fleet inventory fan-out so dead addresses are not dialled on every read, and `compose` drops any remaining unreachable remote row whose `device_fingerprint` matches a reachable instance. Distinct device fingerprints (even with matching hostname prefixes) and unkeyed manual entries are never suppressed.
  - `roster` says whether this daemon knows its account's own devices: `ready` (a personal sync pump with the current login completed), `pending` (signed in, no pump completed yet; `roster_error` carries the last pump error), `no_passphrase` (no sync passphrase set, so personal sync never opens), `local_journal` (personal sync is the local journal; restart the daemon, then `car fleet show`), `passphrase_mismatch` (the last personal sync pump met records from another device on the account that this device cannot decrypt: that device uses a different sync passphrase and is not listed; `roster_error` carries the pump error) or `no_session` (no Parslee session here). Reading it reads no credential.
  - `roster_warning` (only while `roster` is `ready`) says personal sync completed but is missing ops: it names each other device and the seq below which the Parslee relay no longer holds its ops and no checkpoint covers them (`sync.status` `truncation_gaps`, car#5426). `car fleet show` prints it under OWN DEVICES.
  - `own_certificate: { state, reason? }` is this daemon's device certificate for its current peer key: `bound`, `unbound` (with `reason` naming the recorded certificate problem and remedy when issuance already failed, else null so an armed pass can issue one: `peers.cert_status { refresh: true }`) or `n/a` with why (no peer identity, no pinned roots, a revoked key, or no signed-in organization).
  - `own_devices: [{ name, fingerprint, reachable, error?, facts: [string] }]` (with `include_remote`) is one row per own device on the sync roster, this daemon excluded. `reachable` is `direct`, `via relay`, `no`, or `not attributed` when another roster device announces the same URL (the answer from a shared URL is not attributed to either). `facts` says what this daemon holds about it: whether its listing was fetched directly, whether a Parslee relay route exists or mail was heard, "no eligible certificate route seen here", and "no Parslee session here".
  - `capacity_stale_after_ms` gives the sampler's maximum age for `instances[].capacity`. Compare each rating's own `sampled_at_ms` to the current time. A future or expired sample carries historical information only.
  - `workers[].capacity` is that worker's own rating. A distributed `foreman.run` places subtasks on workers with the most room first (`plenty`, then unreported, then `tight`, fewer declines in the last hour first within a tier), leaves `overloaded` peers out of the pool with the reason `overloaded`, and still uses a busier worker's free slot rather than queueing behind a full preferred one. This host is always in the pool and is ranked by its own rating like any other worker.
  - `workers[].repo_root_commits` is how an orchestrator tells, before dispatching, whether a machine can reproduce a base tree. Root commits only — a repository path is local detail a peer has no business learning.
- **Refused to a supervised agent.** The composite lists every agent, model and peer machine, so there are no "own rows" to give: a session bound to a supervised agent (`session.auth { agent_id, token }`) gets `fleet.composite is not available to a supervised agent: …`, on every platform, and the refusal is logged. Host sessions, the daemon-token operator and the CLI are unchanged.
- **FFI**: `fleetComposite(includeRemote?, timeoutMs?)` (Node) / `fleet_composite(include_remote=None, timeout_ms=None)` (Python).

#### `fleet.worker.get`
- **Params**: none.
- **Returns**: `{ config: { accepts_work, accepts_build_jobs, repos: [string], max_parallel, local_parallel, dispatches_per_hour, max_subtask_secs, fetch_missing_base, fetch_remote, allowed_tools? }, profile: WorkerProfile { accepts_work, adapters: [string], max_parallel, repo_root_commits: [string] } }`.
- `config` is what an operator set (`~/.car/fleet-worker.json`); `profile` is what peers see — paths never leave this host.
- **FFI**: `fleetWorkerGet()` (Node) / `fleet_worker_get()` (Python).

#### `fleet.worker.set`
- **Params**: `{ accepts_work?: boolean, repos?: [string], max_parallel?: number, local_parallel?: number, dispatches_per_hour?: number, max_subtask_secs?: number, allowed_tools?: [string], fetch_missing_base?: boolean, fetch_remote?: string }` — only the fields supplied change. Replacing `repos` also clears the build-job grant unless `accepts_build_jobs: true` is supplied.
- **Returns**: the same `{ config, profile }` shape as `fleet.worker.get`.
- **Operator-only, and a real grant.** Enrolling lets a trusted peer run a coding CLI against the checkouts named in `repos`, so it is refused for any session bound to an agent id — an agent cannot enroll the machine, least of all the one that would benefit. Deliberately *not* `is_host` (which the peer-approval surfaces use): this is a configuration change, and the operator's own CLI already holds the daemon's auth token. Off by default, and a malformed config file reads as *declining*, never as accepting under half-read limits.
- Each entry in `repos` is validated as a git repository at set time, so a typo surfaces here rather than as a peer's subtask being declined for reasons that look like the peer's fault. A dispatch is matched to one of them by **root commit**; a peer that names a repository this host does not have, or a base commit it has never seen, is declined with the specific reason (`repo_unavailable` vs `commit_unavailable`) so the orchestrator can place the subtask elsewhere.
- **The limits are this machine's, not the caller's.** Three of them exist because the dispatch itself is written by the sender:
  - `dispatches_per_hour` (default 60) budgets the **payer's** spend. Deliberately *not* keyed by device fingerprint: a person with a laptop, a desktop and a CI box would then draw three separate allowances and the limit would scale with the caller's hardware instead of bounding it. Every caller that passes peer auth is provably a device of one account (`refresh_peer_trust` trusts only this login's roster, and installs an empty set without sync), so they share one bucket. When org attestation lands the key becomes the attested member id. `max_parallel` bounds *concurrency*, which is not a bound on spend — a peer that dispatches one subtask, waits, and dispatches the next never exceeds it and can still drain this machine's coding-CLI quota. The budget is charged **last**, immediately before the CLI runs, so declines that cost this machine nothing (wrong repo, no adapter) do not spend the caller's allowance. Over budget returns `outcome: "declined", reason: "rate_limited"`, whose detail says when capacity frees.
  - `max_subtask_secs` (default 1800) is the ceiling a sender's `timeout_secs` is clamped to; an omitted one means this ceiling, not "unbounded".
  - `allowed_tools` is **intersected** with whatever the dispatch requests — whichever side is stricter wins, and a sender naming nothing does not thereby get everything. Unset (the default) adds no restriction beyond the CLI's own, because a coding subtask needs to read, edit and usually build, and too narrow a list just fails every dispatch for reasons the sender cannot see.
- `fetch_missing_base` (default `false`) makes this machine a **runner**: rather than decline a base commit it does not hold, it fetches from `fetch_remote` (default `origin`) and serves the subtask. This is what turns an idle pool into a working one — a runner tracking `origin` always has the commit, where a laptop on an unpushed branch declines every dispatch. It adds **no trust**: the fetch targets the remote this checkout is already configured with, never anything the dispatch supplied, and a commit that is not on that remote still declines. Off by default because on a person's machine a peer's dispatch should not cause a fetch in a repository they are working in.
- `local_parallel` is this host's own share when *it* orchestrates a distributed run.
- Every dispatch — accepted or declined — appends a record to `~/.car/fleet-work.jsonl` (owner-only `0600`: a looser file is tightened in place at daemon startup for the default state root and on each write, never deleted; a symlink at the path is refused; the first write makes the state root `0700`, and a symlinked `CAR_HOME` is refused for this file, as it already is for session journals; a failed write is logged with its reason), carrying the **peer's verified public key** (`peer_key`) and its short label (`peer`, which two keys can share), the run and subtask ids, the repository root commit, the outcome and its reason. The key comes from the request signature, never from anything the dispatch body claims about itself; a dispatch the transport cannot attribute is refused outright rather than run anonymously.
- **FFI**: `fleetWorkerSet(acceptsWork?, repos?, maxParallel?, localParallel?)` (Node) / `fleet_worker_set(accepts_work=None, repos=None, max_parallel=None, local_parallel=None)` (Python).


#### `fleet.build_job`
- **Params**: `{ action: "build" | "test", directory: string }`. The directory is an absolute path in a Git checkout. CAR uses the closest Cargo project directory up to the Git root.
- **Returns**: `{ job_id, action, device, remote, commit, working_tree, skipped_devices, result: { success, exit_code, timed_out, stdout, stderr } }`. The commit identifies the starting revision. `working_tree: true` means the run included local changes. Output is limited to the end of each stream.
- **Operator-only**: `car fleet build` and `car fleet test` use this method. Personal sessions started with `car do --local` can request the same work through the assistant tool. The CAR plugin shares the CLI workflow with Claude Code and Codex.
- To accept jobs on a worker, sign into the same primary Parslee account, confirm both devices appear in `car fleet show`, and run `car fleet enroll --build-jobs --repo /path/to/checkout` on the worker. This enrollment accepts builds and tests. The worker needs a reachable A2A endpoint and Cargo on its toolchain path. Use `--runner` to allow fetching an exact missing commit from the worker's configured remote. The opt-in allows repository build scripts and tests to execute under the worker operator's account. Only enroll repositories whose code you trust to run there.
- CAR offers clean snapshots to the enrolled devices in rotation and falls back locally on a definite refusal or an unreachable endpoint. A dirty checkout runs locally. Each peer applies its current concurrency, dispatch and timeout limits, and checks out the exact commit in a temporary worktree. A failed build or test is returned as a result. If the remote outcome is uncertain, CAR returns the device and job ID for investigation.

#### `fleet.sessions`
- **Params**: `{ include_remote?: boolean, timeout_ms?: number }`. `include_remote` defaults to `true`. `timeout_ms` (default `4000`, clamped to 250–30000) bounds **each device individually**.
- **Returns**: `{ generated_at_ms, devices: [{ device, name, local, reachable, error?, sessions: [SessionRow], read_only, relayed_at_ms? }], totals: { devices, reachable, sessions, running, attention } }`.
  - `SessionRow` is `{ id, name, status: "stopped" | "starting" | "running" | "backoff" | "errored", pid?, restart_count, started_at?, last_exit_code?, status_reason?, worker, attention }`. `attention` is `true` for a session that is `errored` or in `backoff`.
  - `device` is `"local"` for the device answering the call and the sync roster's device id for every other device. Pass it back unchanged to `fleet.session.control` and `fleet.session.log`.
  - This device comes first, then the reachable devices by name, then the others. A device that could not be read is still a row, with `reachable: false` and an `error` saying why (not reachable directly, did not answer in time, or runs a CAR version without fleet sessions).
- Lists every supervised session (agents and workers) on this device and on every other device on this owner's personal-sync roster, the same roster `fleet.composite` reports as `own_devices`. Devices are reached directly at their roster address over the peer-signature-authenticated A2A listener (`car/fleetSession`).
  - A device that cannot be reached directly, but has pushed its fleet inventory over the Parslee relay within the relay's freshness window, is listed with `reachable: false`, `read_only: true`, `relayed_at_ms` and its supervised agents' last relayed status. The relay is mail, not a connection, so it carries no controls or logs: `fleet.session.control` and `fleet.session.log` for that device fail as unreachable until it can be reached directly.
- **Who may call it**: the person, from a person's surface: the host client, the operator CLI (`car fleet sessions`) or a signed-in dashboard. A session bound to a supervised agent, a session acting for an agent and an outside credential are refused, read included: an agent acts for the person but is not the person, so it cannot see or control the sessions on the person's other devices.

**CarHost Sync verification**

A local host client requests a fresh observation with
`{carhost_sync:{op:"read",device?}}`.
Without a device it checks this Mac. A device name or roster ID selects a
directly reachable paired Mac through the signed fleet connection. The remote
CAR checks same-owner routing and current personal credential enrollment.
It checks enrollment again before sealing and signing its response.

Each daemon asks its running native CarHost to load the same data used by
Settings → Sync. CarHost answers with
`{carhost_sync:{op:"report",request,observation}}` on its host session.
The daemon accepts the challenge once and requires the app and
daemon build IDs to agree. It fails if the app is closed or cannot answer.
The result contains build IDs, sync health, a digest of the selected model ID,
and counts of shared and locally stored provider keys and credential progress.
It carries no passphrase, credential value, account label, or connector name.

Run `car fleet verify-sync --device Cache-Flow --build YYYYMMDD-sha7` from one of
the Macs. Both apps must be running the specified build. The command exits
successfully when every requested Mac delivered an observation on that build.
Check the status and progress fields to determine whether sync worked.

For a two-Mac release check, use a disposable login and a synthetic provider
key. Observe each Mac locally before enrollment and request the paired
observation after the credential enrollment has synced. Change the shared model and rotate
the key while the recipient is offline, then compare the model digest and
credential progress after reconnecting. After deleting the key, check that the
stored-key count returns to zero. Confirm the remote observation is refused
after revocation and from an unrelated account. Use the local-only form without
`--device` to collect evidence when the remote call is expected to fail.

#### `fleet.session.control`
- **Params**: `{ device: string, id: string, action: "start" | "stop" | "restart", signal?: "term" | "kill" }`. `device` is a value `fleet.sessions` returned. `signal` applies to `stop` only, as in `agents.stop`.
- **Returns**: `{ device, action, session: SessionRow }`, the session as the supervisor left it.
- Runs `agents.start`, `agents.stop` or `agents.restart` on that device, with the same semantics and errors. A worker stopped this way records "the server owner" as who stopped it.
- **On the far device**: `car/fleetSession` is answered only for a `full`-scope peer signature whose key is on that device's own Parslee roster, the same rule `car/fleetBuildJob` applies. A supervised agent cannot sign one: on macOS an agent that runs without its own wall runs inside a profile that denies the device key (`peer-identity.key`, the files beside it and `identity-copied/`) as it denies the host token, and a walled agent (every agent but CAR's own assistant on Linux; workers and orchestrators on macOS) is granted only its own folder inside the state folder, never the key. Windows has no agent sandbox, so there a supervised agent running as the same user can read the key. The device never trusts what the request says about its sender. After handling a control, the device attempts to append its outcome to `~/.car/fleet-work.jsonl` with the caller's verified key (`peer_key`), its short label (`peer`), the session, the action and whether it succeeded. Audit writes are best effort. If an append fails, the daemon logs a warning and returns the control result.
- **Who may call it**: as for `fleet.sessions`. Being signed in to the same Parslee account with both devices on the sync roster is the whole grant; nothing else is asked of the person.
- **CLI**: `car fleet start|stop|restart <session> [--device <name or id>] [--kill]`. `--device` is needed only when the session exists on more than one device.

#### `fleet.session.log`
- **Params**: `{ device: string, id: string, n?: number, stream?: "combined" | "stdout" | "stderr" }`. `n` is lines per stream (default `200`, clamped to 1–2000).
- **Returns**: `{ device, id, lines: [string], stdout: [string], stderr: [string], more: boolean }`, read from that device the way `agents.tail_log` reads it, with every value handed to the agent redacted. Each stream preserves its own line order. The supervisor writes separate files and records no ordering between streams.
- **Who may call it**: as for `fleet.sessions`. **CLI**: `car fleet logs <session> [--device <name or id>] [-n <lines>]`.
- **A log never crosses the network in clear.** Devices reach each other over plain HTTP on the LAN, so a log read from another device is sealed end to end. The asking device puts a fresh X25519 public key in its signed `car/fleetSession` request; the far device seals the log to it (X25519 with an ephemeral key, HKDF-SHA256, ChaCha20-Poly1305) and signs the sealed bytes with its device key, and the asking device opens only a reply that key signed. The asking key lives for one call and is never stored. A far device refuses a log request that carries no key, so a device on an older CAR version gets an error naming the update rather than the log. The session list and control replies are not sealed: they carry status, not output.
- The dashboard's **Sessions on your devices** panel and CarHost's **Settings ▸ Devices** pane use these three methods. It shows every device as a card with start, stop (click twice to confirm) and restart controls, and opens up to six live log panes side by side, refreshed every two seconds.

{% endraw %}
