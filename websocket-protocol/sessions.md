{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### sessions

Sessions of CAR's consolidated agent harness, in the durable store every door shares (`harness` under the CAR state root; `car acp serve` keeps its sessions there too). The caller runs the turn loop, its model steps and its own tools, and hands each finished step to the harness; the harness persists the user turn with the reply or the gate it suspends on, atomically, under the session's cross-process writer lease. A call that fails persists nothing.

The native SDKs drive this namespace: `require('car-runtime/sessions')` in Node and `car_runtime.sessions` in Python run the loop with typed callback tools and call these methods on the daemon (`runtime` option) or on an in-process store through `harnessSessionsCall` / `harness_sessions_call`, which take the same params and return the same results.

Shared shapes:

- `ToolCallRecord`: `{ id: string, name: string, arguments?: any, result?: any, error?: string, round?: number }`. One tool call made while generating an assistant turn, with its arguments, either its `result` or `error` (never both), and the zero-based model-step `round` in which it was issued so multi-round causal order survives resume.
- `Turn`: `{ id: string, role: "user" | "assistant", text: string, tool_calls?: ToolCallRecord[] }`. `tool_calls` is omitted when empty; the active history leaves out turns a rollback hid.
- `TurnOutcome`: `{ turn: string, status: { status: "completed", reply: string } | { status: "suspended", gate: string } }`.
- `Generation`, the step the caller produced: `{ reply: string, tool_calls?: ToolCallRecord[] }`, or `{ suspend: { payload: GatePayload, continuation?: any, expires_at_ms?: number } }`. `GatePayload` is `{ kind: "structured_question", question: string, options: string[] }`, `{ kind: "tool_approval", tool: string, summary: string }`, `{ kind: "contract_confirm", contract: string }` or `{ kind: "merge_approval", branch: string, summary: string }`.
- `GateEntry`: `{ gate: PendingGate, answerable: boolean, continuation: any }`, where `PendingGate` carries `id`, `session`, `turn`, `payload`, `created_at_ms`, `expires_at_ms`, `live_only` and `state` (`{ state: "pending" }`, `{ state: "resolved", resolution, at_ms }` or `{ state: "expired", at_ms, reason }`).

Errors read `<code>: <message>`. `code` is `invalid_params`, `unknown_method`, or a harness code: `lease_conflict` (another process holds the session; the message names it), `session_not_found`, `gate_not_found`, `gate_expired`, `invalid_resolution`, `invalid_id`, `io`.

The daemon holds the writer lease of every session it starts or resumes until `sessions.release`. Its role is `operator_only`: only the operator's own client may call it, meaning a connection authenticated with the daemon token or the host token that carries no agent, worker, outside-credential, consumer or work-context binding. Every other caller (a supervised agent, walled or not, a worker, a coding-assistant session, a session bound to a work context) gets a refusal before the store is touched, so it reads no transcript or gate and writes nothing: `{ code: -32003, message, data: { reason: "operator_required" } }`.

#### `sessions.start`
- **Params**: `{ goal: string, model?: string, harness?: string, tier?: "read_only" | "sandbox_edit" | "full_access" }`. `harness` defaults to `"car"`, `tier` to `"read_only"`.
- **Returns**: `{ session_id: string }`. The new session is stored and its writer lease held.

#### `sessions.turn`
- **Params**: `{ session_id: string, text: string, generation: Generation }`. `text` is what the person said; `generation` is the reply or the gate the caller's loop produced for it.
- **Returns**: `TurnOutcome`. Takes the writer lease first when the daemon does not hold it yet.

#### `sessions.resume`
- **Params**: `{ session_id: string }`
- **Returns**: `{ session_id: string, goal: string, config: { harness, model, tier }, transcript: Turn[], gates: GateEntry[] }`. Takes the writer lease. When the session was last written by another process, its live-only gates (tool approvals) expire with reason `host_restarted`; durable questions stay answerable.

#### `sessions.release`
- **Params**: `{ session_id: string }`
- **Returns**: `{ released: true }`. Gives up the writer lease so another process can take the session.

#### `sessions.gates`
- **Params**: `{ session_id: string }`
- **Returns**: `{ gates: GateEntry[] }`, the gates on active turns, with the continuation the caller saved. Reads without the lease.

#### `sessions.answer`
- **Params**: `{ session_id: string, gate_id: string, resolution: { resolution: "approve" } | { resolution: "deny" } | { resolution: "answer", text: string }, generation: Generation }`. `generation` is the step that finishes the suspended turn after the answer.
- **Returns**: `TurnOutcome`. Answering again with the same resolution returns the stored outcome and persists nothing new.

#### `sessions.transcript`
- **Params**: `{ session_id: string }`
- **Returns**: `{ transcript: Turn[] }`. Reads without the lease.

#### `sessions.list`
- **Params**: `{}`
- **Returns**: `{ sessions: string[] }`, every stored session id.

{% endraw %}
