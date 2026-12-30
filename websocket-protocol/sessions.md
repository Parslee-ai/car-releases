{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### sessions

Sessions of CAR's consolidated agent harness, in the durable store every door shares (`harness` under the CAR state root; `car acp serve` keeps its sessions there too, and so does `car do --serve` for its chats). The caller runs the turn loop, its model steps and its own tools, and hands each finished step to the harness; the harness persists the user turn with the reply or the gate it suspends on, atomically, under the session's cross-process writer lease. A call that fails persists nothing.

The native SDKs drive this namespace: `require('car-runtime/sessions')` in Node and `car_runtime.sessions` in Python run the loop with typed callback tools and call these methods on the daemon (`runtime` option) or on an in-process store through `harnessSessionsCall` / `harness_sessions_call`, which take the same params and return the same results.

Shared shapes:

- `ToolCallRecord`: `{ id: string, name: string, arguments?: any, result?: any, error?: string, round?: number }`. One tool call made while generating an assistant turn, with its arguments, either its `result` or `error` (never both), and the zero-based model-step `round` in which it was issued so multi-round causal order survives resume.
- `Turn`: `{ id: string, role: "user" | "assistant", text: string, tool_calls?: ToolCallRecord[] }`. `tool_calls` is omitted when empty; the active history leaves out turns a rollback hid.
- `TurnOutcome`: `{ turn: string, status: { status: "completed", reply: string } | { status: "suspended", gate: string } }`.
- `Generation`, the step the caller produced: `{ reply: string, tool_calls?: ToolCallRecord[] }`, or `{ suspend: { payload: GatePayload, continuation?: any, expires_at_ms?: number } }`. `GatePayload` is `{ kind: "structured_question", question: string, options: string[] }`, `{ kind: "tool_approval", tool: string, summary: string }`, `{ kind: "contract_confirm", contract: string }` or `{ kind: "merge_approval", branch: string, summary: string }`.
- `GateEntry`: `{ gate: PendingGate, answerable: boolean, continuation: any }`, where `PendingGate` carries `id`, `session`, `turn`, `payload`, `created_at_ms`, `expires_at_ms`, `live_only` and `state` (`{ state: "pending" }`, `{ state: "resolved", resolution, at_ms }` or `{ state: "expired", at_ms, reason }`).
- `SessionEvent`: `{ seq: integer, stream_id: string, session_id: string, kind: string, payload: any, at_ms: integer }`. Delivered live as a JSON-RPC notification `sessions.event` to subscribers registered through `sessions.subscribe`. When a slow subscriber is shed, it receives a final `sessions.event` with `kind: "shed"` and `payload: { resync_required: true, dropped_from_seq, latest_cursor, reason: "slow_subscriber" }` on its own socket. The notice repeats the last queued event’s `seq`. Resubscribe with that `seq` as `cursor` and the same `stream_id` to replay from `dropped_from_seq` if the event is still retained.

Errors read `<code>: <message>`. `code` is `invalid_params`, `unknown_method`, or a harness code: `lease_conflict` (another process holds the session; the message names it), `confined_session` (the session once ran with `car do --local-confined`, so only `car do --resume <session> --local-confined` may continue or fork it), `session_not_found`, `gate_not_found`, `gate_not_answerable` (the gate belongs to a turn CAR runs itself), `gate_expired`, `permission_settings_unreadable`, `invalid_resolution`, `invalid_id`, `turn_not_found`, `dirty_workspace`, `ceiling_exceeded`, `io`.

The daemon holds the writer lease of every session it starts or resumes until `sessions.release`. Its role is `operator_only`: only the operator's own client may call it, meaning a connection authenticated with the daemon token or the host token that carries no agent, worker, outside-credential, consumer or work-context binding. Every other caller (a supervised agent, walled or not, a worker, a coding-assistant session, a session bound to a work context) gets a refusal before the store is touched, so it reads no transcript or gate and writes nothing: `{ code: -32003, message, data: { reason: "operator_required" } }`.

#### `sessions.start`
- **Params**: `{ goal: string, model?: string, harness?: string, tier?: "read_only" | "sandbox_edit" | "full_access", workspace?: string, ceilings?: { admin: Tier, link?: Tier } }`. `harness` defaults to `"car"`, `tier` to `"read_only"`. `workspace` is the folder the session works in; when it is in a Git repository, a checkpoint of its files is taken. `ceilings` narrows the permission ceiling below; it never widens it.
- **Returns**: `{ session_id: string }`. The new session is stored and its writer lease held.
- **Permission ceiling**: a `tier` above the `[permissions]` `ceiling` in the person's `config.toml`, or in the `.car/config.toml` of `workspace`'s project, is refused with `ceiling_exceeded` and nothing is stored. The daemon does not know which folder its caller runs in, so without `workspace` only the person's ceiling applies. An in-process call without `workspace` uses the project of the folder the process runs in. The session keeps the ceiling it started under until `sessions.reconfigure` gives it a new `tier` or `workspace`. Settings that cannot be read refuse the start with `permission_settings_unreadable`.

#### `sessions.run`
- **Params**: `{ session_id?: string, goal?: string, text: string, model?: string, harness?: string, tier?: "read_only" | "sandbox_edit" | "full_access", workspace?: string, ceilings?: { admin: Tier, link?: Tier }, generation: Generation, chunks?: string[] }`. Starts a new session when `session_id` is omitted, held to the same permission ceiling as `sessions.start`, then runs one turn; when `chunks` is supplied, streams `sessions.event` (`kind: "delta"`) frames before persisting and emitting `turn_completed` or `gate_opened`. An existing session is refused with `gate_not_answerable` in the same case as `sessions.turn`. Call `sessions.resume` before the work of each later turn, as for `sessions.turn`.
- **Returns**: `{ session_id: string, turn: string, status: TurnStatus, chunks_emitted: integer }`.

#### `sessions.turn`
- **Files**: in a Git repository, the turn's file changes are those made since the session was last started, resumed, forked, rolled back or given a new `workspace`. Call `sessions.resume` before each turn's work, and before the work that follows a gate's answer. It covers one turn and ends at `sessions.release`. Without it CAR cannot tell the turn's edits from a person's, so a rollback past that turn is refused with `dirty_workspace` and changes nothing.
- **Params**: `{ session_id: string, text: string, generation: Generation }`. `text` is what the person said; `generation` is the reply or the gate the caller's loop produced for it.
- **Returns**: `TurnOutcome`. Takes the writer lease first when the daemon does not hold it yet. A session whose last turn waits on a gate CAR's own turn loop must finish is refused with `gate_not_answerable`, so `generation` is never recorded as that turn's reply.

#### `sessions.resume`
- **Params**: `{ session_id: string }`
- **Returns**: `{ session_id: string, goal: string, config: { harness, model, tier }, ceilings?: Ceilings, workspace?: string, checkpoints: CheckpointMark[], subagents: SubagentLink[], pending_steering: string[], transcript: Turn[], gates: GateEntry[] }`. Takes the writer lease. When the session was last written by another process, its live-only gates (tool approvals) expire with reason `host_restarted`; durable questions stay answerable.

#### `sessions.release`
- **Params**: `{ session_id: string }`
- **Returns**: `{ released: true }`. Gives up the writer lease so another process can take the session.

#### `sessions.gates`
- **Params**: `{ session_id: string }`
- **Returns**: `{ gates: GateEntry[] }`, the gates on active turns, with the continuation the caller saved. Reads without the lease. A tool approval that CAR's own turn loop is waiting on, such as a prompt left by a `car do` terminal that was killed, is listed with `answerable: false` and `continuation: null` until it is answered where that turn runs or with `car do --resume <session_id>`.

#### `sessions.answer`
- **Params**: `{ session_id: string, gate_id: string, resolution: { resolution: "approve" } | { resolution: "deny" } | { resolution: "answer", text: string }, generation: Generation }`. `generation` is the step that finishes the suspended turn after the answer. A gate CAR's own turn loop waits on is refused with `gate_not_answerable` and nothing changes: the caller's `generation` cannot stand in for the tool that turn has yet to run.
- **Returns**: `TurnOutcome`. Answering again with the same resolution returns the stored outcome and persists nothing new.

#### `sessions.transcript`
- **Params**: `{ session_id: string }`
- **Returns**: `{ transcript: Turn[] }`. Reads without the lease.

#### `sessions.list`
- **Params**: `{}`
- **Returns**: `{ sessions: string[] }`, every stored session id.

#### `sessions.steer`
- **Params**: `{ session_id: string, text: string }`. Persists a steering note for delivery into the session's next turn.
- **Returns**: `{ session_id: string, queued: true, steering_depth: integer }`.

#### `sessions.rollback`
- **Params**: `{ session_id: string, to_turn_id: string }` (`turn_id` is also accepted as an alias for `to_turn_id`). Hides the turns after `to_turn_id` from active context, keeping them for audit. In a Git workspace it first puts back the files those turns changed. Which changes belong to a turn is described under `sessions.turn`. A file edited after the turn is kept and named. Refused with `lease_conflict` while a turn is running, and with `dirty_workspace`, changing nothing, when a later turn has no snapshot to restore from.
- **Returns**: `{ session_id: string, to_turn_id: string, rolled_back_to: string, restored_checkpoint?: string, restored_checkpoint_id?: string, undone: { started_ms: integer, restored: string[], kept: { path: string, reason: string }[], commits_kept: boolean }[], skipped_untracked: string[], hidden_turns: string[], active_turns: integer, transcript: Turn[] }`.

#### `sessions.fork`
- **Params**: `{ session_id: string, at_turn_id?: string, worktree_path?: string }`. Forks a new child session from the parent's history through `at_turn_id` (or the latest finished turn), works live even while a parent turn runs or waits for approval (that turn is left out of the child, and naming it in `at_turn_id` returns `turn_not_found`), and optionally checks out an isolated linked Git worktree at `worktree_path`. The child is a new session, so it is held to the `[permissions]` `ceiling` settings as they are now, which can start it at a lower tier than its parent; settings that cannot be read refuse the fork with `permission_settings_unreadable`.
- **Returns**: `{ session_id: string, parent_session_id: string, at_turn_id?: string, workspace?: string, active_turns: integer, transcript: Turn[] }`.

#### `sessions.subagents`
- **Params**: `{ session_id: string, action?: "list" | "spawn" | "inspect" | "cancel", turn_id?: string, goal?: string, model?: string, tier?: Tier, subagent_session_id?: string }`. Lists, spawns (inheriting monotonic ceilings and working while parent turns run), inspects, or interrupts durable subagent child sessions linked to `session_id`. A spawned subagent is a new session: it is held to the `[permissions]` `ceiling` settings as they are now, a `tier` above them is refused with `ceiling_exceeded`, and settings that cannot be read refuse the spawn, storing nothing.
- **Returns**: action-specific payload (`{ session_id, subagents }` for `list`, `{ session_id, parent_session_id, turn_id, goal, config }` for `spawn`, transcript + gates for `inspect`, `{ session_id, parent_session_id, cancelled: true }` for `cancel`).

#### `sessions.reconfigure`
- **Params**: `{ session_id: string, model?: string, tier?: Tier, mode?: Tier, ceilings?: { admin: Tier, link?: Tier }, workspace?: string }`. Applies monotonic ceilings (refusing widening with `ceiling_exceeded`), workspace binding, live model switches, and live permission switches via `PermissionLattice`, deriving Git worktree and contract-confirmation graduation state solely from the session's workspace and stored contract. A new `tier` or `workspace` is also held to the `[permissions]` `ceiling` settings as they are now, so a ceiling lowered since the session started applies, and binding a stricter project lowers the session. An empty `workspace` is ignored. The parts apply together: when one is refused, none is saved.
- **Returns**: `{ session_id: string, config: SessionConfig, ceilings?: Ceilings, workspace?: string, outcome?: ModeChange }`.

#### `sessions.subscribe`
- **Params**: `{ session_id: string, cursor?: integer, stream_id?: string, queue_capacity?: integer }`. Registers this connection for live `sessions.event` notifications with a per-subscriber bounded queue (default 64, max 512) and atomically replays retained events. Passing the previously observed `stream_id` detects daemon restarts even after sequence numbers catch up (`resync_required: true`). If a slow subscriber fills its bounded queue, the daemon sheds that subscriber immediately without delaying producers or sibling subscribers and sends a final `sessions.event` (`kind: "shed"`, `payload.resync_required: true`) on its socket so the client knows to resubscribe from its last observed `cursor` and `stream_id`.
- **Returns**: `{ subscribed: true, session_id: string, stream_id: string, cursor: integer, earliest_cursor: integer, resync_required: boolean, queue_capacity: integer, shed_total: integer, events: SessionEvent[] }`.

#### `sessions.unsubscribe`
- **Params**: `{ session_id: string }`. Removes this connection from live `sessions.event` delivery for `session_id`.
- **Returns**: `{ subscribed: false, session_id: string, was_subscribed: boolean, shed_total: integer }`.

{% endraw %}
